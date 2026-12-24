"""Portable, bounded process pool. Only the parent assembles the final archive."""
import csv, ctypes, json, os, sys, time, traceback, math, tempfile
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
import cpu_map
from study import ENGINE, key, digest, signature, S_FILES

for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS',
            'VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS','OMP_THREAD_LIMIT'):
    os.environ[var]='1'
GIB=1024**3
placement='OS_SCHEDULED'
CACHE_FILES=('summary.json','field.npz','history.csv')

def read_json(path):
    """Treat ambiguous or non-finite local data as invalid, even with matching hashes."""
    def unique(items):
        data=dict(items)
        if len(data)!=len(items):raise ValueError('Duplicate JSON key')
        return data
    def number(token):
        value=float(token)
        if not math.isfinite(value):raise ValueError('Non-finite JSON value')
        return value
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,
                      parse_float=number,parse_constant=number)

def memory_gib():
    try:
        if sys.platform=='win32':
            class Stats(ctypes.Structure):
                _fields_=[('size',ctypes.c_uint32),('load',ctypes.c_uint32)]+[(s,ctypes.c_uint64) for s in
                    ('total','free','swap','swapfree','virt','virtfree','ext')]
            st=Stats(); st.size=ctypes.sizeof(st)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return min(st.free,st.swapfree)/GIB
        elif sys.platform.startswith('linux'):
            available=next(float(line.split()[1])/1048576 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
            for folder,a,b in [('/sys/fs/cgroup','memory.max','memory.current'),('/sys/fs/cgroup/memory','memory.limit_in_bytes','memory.usage_in_bytes')]:
                try:
                    free=int((Path(folder)/a).read_text())-int((Path(folder)/b).read_text())
                    available=min(available,max(free/GIB,.01))
                except (OSError,ValueError):pass
            return available
    except Exception:pass
    return None

def limits(requested,njobs,physical,logical,free):
    if requested<1 or requested>46:raise ValueError('Workers must be between 1 and 46.')
    # Physical topology takes priority where detected. Leave room for OS + main process.
    cpu=max(1,min((int(n) for n in (physical,logical) if n),default=1))
    budget=max(0.,free-max(1.25,free*.12)) if free is not None else 0.
    byram=max(1,int(budget/1.35))
    count=max(1,min(njobs,requested,cpu,byram))
    return dict(requested=requested,physical_usable=physical,logical_visible=logical,
                available_GiB=round(free,2) if free is not None else None,
                working_GiB=round(budget,2),memory_worker_cap=byram,worker_cap=count)
def resources(requested,njobs):
    n=getattr(os,'process_cpu_count',os.cpu_count)() or 1
    if hasattr(os,'sched_getaffinity'):
        try:n=min(n,len(os.sched_getaffinity(0)))
        except OSError:pass
    return limits(requested,njobs,cpu_map.capacity(),n,memory_gib())

def atomic(path,d):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(d,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    tmp.replace(path)

def memory_weight(job):
    # GiB planning allowances, including the dense band workspace.
    m=job[3]
    return {1:.45,2:.88,3:1.35,4:2.55,5:2.3,6:.9}[m]
def init_worker(sequence,targets,expected_engine):
    global placement
    with sequence.get_lock():
        i=sequence.value; sequence.value+=1
    placement=cpu_map.pin(targets[i]) if i<len(targets) else 'OS_SCHEDULED'
    # Defer heavy imports until after optional per-worker pinning.
    import engine
    if ENGINE!=expected_engine or signature(S_FILES)!=expected_engine:
        raise RuntimeError('Solver code or material coefficients changed during startup.')
def worker(cache,job):
    uid=key(job); d=cache/uid
    try:
        from engine import compute
        d.mkdir(exist_ok=True,parents=True)
        (d/'done.json').unlink(missing_ok=True)
        (d/'error.json').unlink(missing_ok=True)
        # A retry cannot accidentally sign a stale field or history from an interrupted job.
        with tempfile.TemporaryDirectory(dir=d) as stage:
            path=Path(stage)
            # A seventh field selects the edge support. Material defaults are unchanged.
            material=dict(fem_support=job[6]) if len(job)==7 else None
            stats=compute(*job[:6],path,material=material)
            if not _matches(job,read_json(path/'summary.json'),path/'history.csv'):
                raise ArithmeticError('Solver output does not match the batch inputs.')
            files={name:digest(path/name) for name in CACHE_FILES}
            for name in CACHE_FILES:(path/name).replace(d/name)
        atomic(d/'done.json',dict(job=job,engine=ENGINE,files=files,pid=os.getpid(),affinity=placement))
        return True,stats['elapsed_sec'],placement
    except Exception as e:
        msg=type(e).__name__+': '+str(e)
        try:
            atomic(d/'error.json',dict(message=msg,trace=traceback.format_exc(),job=job))
        except OSError:pass
        return False,msg,placement
def _matches(job,info,history):
    """Check independent identities that the per-file SHA256 digests cannot establish."""
    s,h,p,m,law,steps=job[:6]
    support=job[6] if len(job)==7 else 'clamped'
    if len(job) not in (6,7) or (len(job)==7 and support!='simple'):return False
    if not isinstance(info,dict) or any(k in info for k in ('job_id','status','case_id')):
        return False
    if support=='clamped':
        # Clamped batch summaries never carry material records.
        if 'fem_E_mpa' in info:return False
    elif any(info.get(k)!=v for k,v in dict(fem_support='simple',fem_temp_c=23.,fem_E_mpa=950.,
                                            fem_nu=.45,fem_qlv_scale=1.,fem_yield_mpa=22.).items()):
        return False
    if info['model']!=law or not isinstance(info['peak_gp_r_band'],str):return False
    for k in ('spacing_mm','t_mm','p_kPa','length_mm','force_N','w_mid_mm','w_over_s_pct',
              'max_abs_by_MPa','max_abs_bx_MPa','max_residual_N','max_imbalance_N','r_max_pct'):
        if type(info[k]) not in (int,float) or not math.isfinite(info[k]) or info[k]<0:return False
    if any(type(info[k])!=int for k in ('mesh','steps_nominal','steps_accepted')):return False
    if (info['spacing_mm'],info['t_mm'],info['p_kPa'],info['mesh'],info['steps_nominal'])!=(s,h,p,m,steps):
        return False
    w=info['w_mid_mm']
    if (info['length_mm']!=600 or w<=0 or info['steps_accepted']<steps
            or info['max_residual_N']>1.01e-4 or info['max_imbalance_N']>.01
            or not math.isclose(info['w_over_s_pct'],100*w/s,rel_tol=1e-10)
            or not math.isclose(info['force_N'],600*s*p*.001,rel_tol=1e-10)):
        return False
    if history is None:return True
    count=0;last=0.
    with history.open(encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f,strict=True):
            t=float(row['t_s'])
            if (None in row or not last<t<=5 or row['kind'] not in ('ramp','sub')
                    or not math.isclose(float(row['load']),p*t/5,rel_tol=1e-9,abs_tol=1e-14)):
                return False
            last=t;count+=1
    if not (last==5 and count==info['steps_accepted'] and math.isclose(float(row['w_mm']),w,rel_tol=1e-10)):
        return False
    if support=='clamped':
        return math.isclose(float(row['F_N']),info['force_N'],rel_tol=1e-9,abs_tol=1.e-5)
    # Hinged edges let the loaded face pull in, so its vertical resultant is
    # p times the deformed projected area, slightly below the nominal force.
    return 0<float(row['F_N'])<=info['force_N']*(1+1e-9) and float(row['projected_error_N'])<1e-5

def load(cache,job,check=True):
    uid=key(job);d=cache/uid
    try:
        done=read_json(d/'done.json')
        if done['job']!=list(job) or done['engine']!=ENGINE:return None
        if type(done['pid'])!=int or done['pid']<1 or not isinstance(done['affinity'],str):return None
        for name in CACHE_FILES:
            if not (d/name).is_file() or ((check or name=='summary.json') and digest(d/name)!=done['files'][name]):return None
        info=read_json(d/'summary.json')
        if not _matches(job,info,d/'history.csv' if check else None):return None
        info.update(worker_pid=done['pid'],placement=done['affinity'])
        return info
    except (OSError,KeyError,ValueError,TypeError,ArithmeticError,csv.Error,RecursionError):return None
def _job_label(job):
    width, thickness, pressure, mesh, model, steps = job[:6]
    return (f"{model} · M{mesh} · 600 × {width:g} mm · "
            f"t {thickness:.4g} mm · {pressure:.4g} kPa · {steps} steps"
            + (' · simply supported' if len(job) == 7 else ''))

def run_jobs(cache,jobs,requested,stats_path,pin=True,*,progress=None):
    """Only the scheduler reports progress. Count successful unique jobs including validated hits."""
    started=time.perf_counter()
    cache.mkdir(exist_ok=True,parents=True)
    total=len(jobs);queue=[]
    if progress:
        progress('checking',checked=0,total=total,done=0,failed=0,cached=0,active=0,
                 message='Checking previously completed solves against the current study.')
    for checked,job in enumerate(jobs.values(),1):
        if load(cache,job) is None:queue.append(job)
        if progress and (checked%10==0 or checked==total):
            valid=checked-len(queue)
            progress('checking',checked=checked,done=valid,cached=valid)
    res=resources(requested,len(queue)); w=res['worker_cap']
    res.update(total=total,cached=total-len(queue),pending_at_start=len(queue),failures=0,processed=total-len(queue))
    print(f"CPU target {requested} | physical {res['physical_usable'] or 'unknown'} | visible threads {res['logical_visible']} | free RAM {res['available_GiB']} GiB | workers {w}",flush=True)
    print(f"Concurrency = min(request, CPU, estimated RAM cap {res['memory_worker_cap']}, pending jobs); heavy jobs may use fewer slots.",flush=True)
    print(f"{total} unique jobs, {res['cached']} already checked, {len(queue)} to run.",flush=True)
    atomic(stats_path,res)
    if not queue:
        if progress:progress('checking',workers=0,message='All requested solves are already available.')
        return True
    # Keep a share of the budget for idle worker overhead.
    ctx=mp.get_context('spawn')
    retry=0;seen=set();peak=0
    while queue:
        budget=max(0,res['working_GiB']-.22*w)
        used=0.
        jobs_inflight={}
        try:
            targets=cpu_map.plan(w) if pin else [None]*w
            pool=ProcessPoolExecutor(max_workers=w,mp_context=ctx,initializer=init_worker,
                                      initargs=(ctx.Value('i',0),targets,ENGINE))
            try:
                while queue or jobs_inflight:
                    before=len(jobs_inflight)
                    while queue and len(jobs_inflight)<w:
                        index=next((i for i,j in enumerate(queue) if not jobs_inflight or used+memory_weight(j)-.22<=budget),None)
                        if index is None:break
                        job=queue.pop(index)
                        fu=pool.submit(worker,cache,job)
                        jobs_inflight[fu]=job;used+=memory_weight(job)-.22
                    peak=max(peak,len(jobs_inflight))
                    if progress and len(jobs_inflight)!=before:
                        progress('solving',workers=w,active=len(jobs_inflight),
                                 running=[_job_label(j) for j in jobs_inflight.values()],
                                 message='Running finite element analyses.')
                    done,_=wait(jobs_inflight,timeout=30,return_when=FIRST_COMPLETED)
                    if not done:
                        print(f"Running {len(jobs_inflight)} | queued {len(queue)}",flush=True)
                    for fu in done:
                        job=jobs_inflight.pop(fu);used-=memory_weight(job)-.22
                        ok,msg,place=fu.result()
                        seen.add(place)
                        if not ok:
                            res['failures']+=1
                            print('ERROR',key(job),msg,flush=True)
                        finished=total-len(queue)-len(jobs_inflight)
                        if progress:
                            details=({'last':_job_label(job)} if ok else
                                     {'message':'A solve failed. Continuing with the remaining jobs.'})
                            progress('solving',done=finished-res['failures'],failed=res['failures'],
                                     active=len(jobs_inflight),running=[_job_label(j) for j in jobs_inflight.values()],
                                     **details)
                        res.update(processed=finished,peak_parallel=max(res.get('peak_parallel',0),peak),
                                   elapsed_sec=round(time.perf_counter()-started,2),placement_types=sorted(seen))
                        if finished%5==0 or finished<=3 or finished==total or not ok:
                            print(f"[{finished}/{total}] {job[4]} M{job[3]} | {len(jobs_inflight)} active | {res['elapsed_sec']:.0f} s | errors {res['failures']}",flush=True)
                            atomic(stats_path,res)
            finally:pool.shutdown(wait=True,cancel_futures=True)
        except BrokenProcessPool:
            if w<=1 or retry>=3:raise
            retry+=1
            w=max(1,w//2); res['reduced_workers']=w;res['failures']=0
            if progress:
                progress('checking',active=0,workers=w,
                         message='A worker stopped unexpectedly. Checking saved results before retrying.')
            queue=[j for j in jobs.values() if load(cache,j) is None]
            if progress:
                progress('checking',checked=total,done=total-len(queue),failed=0)
            print('Worker process ended unexpectedly. Restarting with',w,'workers.',flush=True)
    res['processed']=total
    atomic(stats_path,res)
    return res['failures']==0
