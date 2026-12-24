"""HDPE Studies. Use python run.py mesh for a standalone mesh study."""
from pathlib import Path
import argparse, csv, json, os, sys, time, traceback, multiprocessing as mp, tempfile
import execution as ex
from study import ROOT, Plan, cases, rules, fingerprint
import reporting

WORK=ROOT/'work'
CACHE=WORK/'cache'
LAST=WORK/'last.json'
ARCHIVES={'smoke':'SMOKE_TEST.zip','all':'RESULTS.zip','mesh':'MESH_RESULTS.zip',
          'matrix':'MATRIX_RESULTS.zip','validation':'VALIDATION_RESULTS.zip','mini':'MINI_RESULTS.zip'}
def worker_count(s):
    if s=='auto':return 46
    num=int(s)
    if not 1<=num<=46:raise argparse.ArgumentTypeError('1 to 46 workers')
    return num

class Lock:
    """OS lock releases automatically if terminated. No stale lock-file cleanup."""
    def __init__(self):self.h=None
    def __enter__(self):
        self.h=(WORK/'run.lock').open('a+b')
        self.h.seek(0,2)
        if self.h.tell()==0:self.h.write(b'X');self.h.flush()
        self.h.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.h.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.h.close()
            raise RuntimeError('Another batch is active in this folder. Wait for it to finish or interrupt it before starting a new one.')
        return self
    def __exit__(self,*args):self.h.close()

def _event(phase, **data):
    """Write one ASCII-safe event per line. Ordinary CLI output stays human-readable."""
    if 'message' in data:
        data['message']=' '.join(data['message'].split())[:300]
    print('@HDPE '+json.dumps(dict(phase=phase,**data),allow_nan=False),flush=True)

def main():
    if '--monitored' not in sys.argv[1:]:
        return _run(None)
    # Do not touch the cache or launch any workers until the monitor owns this process tree.
    if sys.stdin is None or sys.stdin.readline()!='GO\n':
        return 2
    try:
        return _run(_event)
    except KeyboardInterrupt:
        _event('failed',active=0,message='Interrupted. Restart this study to resume.')
        return 130
    except SystemExit as exc:
        if exc.code:_event('failed',active=0,message='Check the study options. Set workers to auto or 1 to 46.')
        return exc.code
    except Exception as exc:
        traceback.print_exc()
        _event('failed',active=0,message=str(exc) or type(exc).__name__)
        return 2

def _run(progress):
    if not __debug__:raise RuntimeError('Use regular Python without -O')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',nargs='?',default='plan',choices=['all','matrix','mesh','validation','plan','smoke','collect','mini','sensitivity'])
    cli.add_argument('--workers',type=worker_count,default=46,help='Upper limit, auto/1-46. CPU and available RAM also limit jobs.')
    cli.add_argument('--no-pin',action='store_true',help='Leave CPU scheduling to the OS')
    cli.add_argument('--support',choices=['clamped','simple'],default='clamped',
                     help='Outer edges of every panel. simple writes *_SIMPLE.zip archives.')
    # Keep the private handshake switch out of regular argparse option matching.
    args=cli.parse_args([arg for arg in sys.argv[1:] if arg!='--monitored'])
    args.mesh='sample'
    if progress:
        progress('planning',mode=args.mode,mesh=args.mesh,requested=args.workers,
                 message='Preparing the study and checking input data.')
    WORK.mkdir(exist_ok=True)
    if args.mode=='sensitivity':
        # Separate module and cache. The main matrix and its archives are untouched.
        with Lock():
            import sensitivity
            return sensitivity.run(args.workers,progress)
    with Lock():
        collecting=args.mode=='collect'
        if collecting:
            if not LAST.exists():raise RuntimeError('No previous run in this folder')
            record=ex.read_json(LAST)
            mode=record['mode'];stride=record['mesh'];support=record.get('edge_support','clamped')
            if mode not in ARCHIVES or stride!='sample' or support not in ('clamped','simple'):
                raise ValueError('Invalid run identifiers in work/last.json')
        else:
            mode=args.mode;stride=args.mesh;support=args.support
        expected=fingerprint(mode)
        if collecting and record['data_sha256']!=expected:
            raise RuntimeError('Inputs or code changed. Restart the original command to resume.')
        # Standalone mesh checks use the matrix guards without any validation fixtures.
        if mode not in ('mesh','validation'):rules.self_test(ROOT)
        data=[] if mode=='validation' else cases()
        plan=Plan(data,mode,stride,support)
        spec=plan.describe()
        if collecting and any(record.get(k)!=value for k,value in spec.items()):
            raise RuntimeError('Saved study plan does not match the resolved jobs. Re-run the original command.')
        if spec['data_sha256']!=expected:
            raise RuntimeError('Inputs or code changed while preparing the study. Re-run with unchanged inputs.')
        if mode=='validation':
            print('PE100 | RESEARCH ONLY | numerical solver verification and pipe coupon comparison',flush=True)
        else:
            print('PE100 | RESEARCH ONLY | assumed midship | quasi-static | no slamming',flush=True)
            print(f"Mode {mode} / {stride} | rows {len(plan.main)} | unique jobs {len(plan.jobs)} including sensitivity runs",flush=True)
        if progress:
            progress('planning',mode=mode,mesh=stride,rows=len(plan.main),total=len(plan.jobs),
                     cached=0,done=0,failed=0,active=0,workers=0,
                     message='Preparing the reference checks.' if mode=='validation' else
                             'Study prepared. Identical numerical inputs share one solve.')
        if mode=='plan':
            reporting.csvwrite(WORK/'inputs_resolved.csv',plan.rows)
            import research
            reporting.csvwrite(WORK/'lr_audit.csv',research.lr_audit(plan.rows))
            ex.atomic(WORK/'plan.json',dict(spec,hardware=ex.resources(args.workers,len(plan.jobs))))
            print((WORK/'plan.json').read_text(encoding='utf-8'))
            if progress:progress('complete',message='Plan saved. No solves were requested.')
            return 0
        # Keep the independent mesh archive separate from the full grid.
        smoke=mode=='smoke'
        zipname=ROOT/ARCHIVES[mode]
        if support!='clamped':
            zipname=zipname.with_name(zipname.stem+'_SIMPLE.zip')
        statefile=WORK/'last_smoke.json' if smoke else LAST
        tag=spec['data_sha256'][:12]+'_'+mode+'_'+stride+('' if support=='clamped' else '_'+support)
        folder=WORK/tag
        folder.mkdir(exist_ok=True)
        hardware=folder/'parallel.json';verification=folder/'verification'
        rc=0;message=''
        if not collecting:
            record=dict(spec,started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                        verification_status='SKIPPED_BY_DESIGN' if mode in ('mesh','matrix','smoke') else 'NOT_RUN',
                        workers_requested=args.workers)
            ex.atomic(statefile,record)
            hardware.unlink(missing_ok=True)
            for k in reporting.CHECK_FILES+reporting.CHECK_FIGURES+reporting.CHECK_RAW:(verification/k).unlink(missing_ok=True)
            try:
                if mode not in ('mesh','matrix','smoke'):
                    if progress:
                        progress('verifying',message='Running seven solver checks and the coupon comparison.')
                    import verify
                    print('Analytical patch, QLV integration and two CalculiX reference checks...',flush=True)
                    def report_check(done,total,label,passed):
                        result='passed' if passed else 'failed'
                        progress('verifying',checks_done=done,checks_total=total,
                                 message=f'Check {done} of {total} / {label} {result}.')
                    v=verify.run(ROOT,verification,progress=report_check if progress else None)
                    import validation
                    if progress:
                        progress('verifying',message='Preparing the numerical and coupon comparison report.')
                    validation.render(verification,v)
                    refs=[ROOT/'fe/fit23.json',ROOT/'reference/validation/yan23.csv',
                          ROOT/'reference/ccx/linear.dat',ROOT/'reference/ccx/nonlinear_p2.dat']
                    ex.atomic(verification/'input_sha256.json',
                              {q.relative_to(ROOT).as_posix():reporting.digest(q) for q in refs})
                    record['figure_sha256']={name:reporting.digest(verification/name)
                                             for name in reporting.CHECK_FIGURES+reporting.CHECK_RAW}
                    record['verification_sha256']={name:reporting.digest(verification/name)
                                                   for name in reporting.CHECK_FILES}
                    record['verification_status']='PASS' if v['passed'] else 'FAIL'
                    ex.atomic(statefile,record)
                    if not v['passed']:raise ArithmeticError('Solver self-check failed. Check verification.json')
                    print('Solver checks passed.',flush=True)
                # Give users the pilot maps first, including on an interrupted large run.
                priority={l['job_id'] for l in plan.links if l['role']=='M4' and l['case_id'] in plan.representatives}
                ordered=dict(sorted(plan.jobs.items(),key=lambda item:item[0] not in priority))
                if ordered and not ex.run_jobs(CACHE,ordered,args.workers,hardware,pin=not args.no_pin,progress=progress):rc=2
            except KeyboardInterrupt:
                rc=130;record['interrupted']=True;message='Interrupted by user. Re-run to resume.'
            except Exception as exc:
                traceback.print_exc()
                rc=2;message=type(exc).__name__+': '+str(exc)
            record['end_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
            record['run_error']=message
            ex.atomic(statefile,record)
        else:
            # Pool shutdown may finish every outstanding job before a Ctrl+C returns.
            # Preserve the interruption in run.json without declaring checked results invalid.
            if record.get('interrupted') is True:
                record['recovered_after_interrupt']=True
            else:
                message=record.get('run_error','')
        print('Checking cached files and creating result archive...',flush=True)
        if progress:
            progress('packaging',active=0,message='Checking result files and preparing the ZIP archive.')
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            complete=reporting.make(Path(temp),plan,CACHE,record,verification,hardware,zipname,message)
            if progress:
                # Final counts come from the same verified evidence as the published archive.
                report=ex.read_json(Path(temp)/'run.json')
                states=report['job_states']
                solved=report['completed_unique_jobs']
                errors=states.get('ERROR',0)+states.get('CORRUPT',0)
        if message:print(message)
        print('Archive:',zipname,flush=True)
        if not complete:print("Partial archive. See SUMMARY.txt and run.json before using these results.")
        result=rc or (0 if complete else 2)
        if progress:
            final=dict(archive=zipname.name,done=solved,failed=errors,active=0)
            if collecting:final['cached']=solved
            if result==0:
                progress('complete',**final,message='Study complete. ZIP archive saved.')
            else:
                reason=message or next(iter(report['errors']),'Review SUMMARY.txt in the archive.')
                progress('failed',**final,message='Partial archive saved. '+reason)
        return result

if __name__=='__main__':
    mp.freeze_support()
    try:sys.exit(main())
    except KeyboardInterrupt:print('Stopped. Run collect to recover completed jobs.');sys.exit(130)
    except Exception:
        traceback.print_exc()
        print('Run interrupted. The job cache will be kept.')
        sys.exit(2)
