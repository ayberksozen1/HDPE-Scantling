"""Run a private local panel workspace. Python standard library HTTP, no external assets."""
import json, os, re, secrets, shutil, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from custom_run import ROOT, WORK, NOTICE, DEFAULTS, check, newdir, writej
from contextlib import suppress
from desktop import Desktop
import projects
import tempfile, zipfile, io, zlib
from custom_run import check_scope, review_mesh

desktop = Desktop()
_transfers = {}
_transfer_lock = threading.Lock()
_stopping = threading.Event()

def add_identity(archive, name, day, selection):
    entry = dict(software='HDPE Scantling', year=2026, project=name, project_date=day, selected_result=selection,
                 scope='Local panels on 6–24 m sheet-built HDPE monohulls. Excludes rotationally moulded boats and whole-hull analysis.',
                 research_notice=NOTICE)
    archive.writestr('project_info.json',json.dumps(entry,indent=2,ensure_ascii=False))


def export_fem_archive(archive, output, name, day, selection):
    """Always export one current identity, even when reusing an earlier export."""
    with archive.open('rb') as original, zipfile.ZipFile(original, 'r') as source:
        if 'project_info.json' in source.namelist():
            # ZIP append cannot replace a member. Stream this uncommon case
            # through a fresh archive so the old project's name is not leaked.
            with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as target:
                for member in source.infolist():
                    if member.filename != 'project_info.json':
                        with source.open(member) as src, target.open(member.filename, 'w') as dst:
                            shutil.copyfileobj(src, dst)
                add_identity(target, name, day, selection)
            return
        if source.testzip() is not None:
            raise ValueError('The FEM archive is damaged. Run the analysis again.')
        original.seek(0)
        shutil.copyfileobj(original, output)
    with zipfile.ZipFile(output, 'a', compression=zipfile.ZIP_DEFLATED) as target:
        add_identity(target, name, day, selection)


def issue_transfer(payload):
    """Transfer only the current workspace between local app and browser sessions."""
    if not isinstance(payload,dict) or not isinstance(payload.get('a'),dict):
        raise ValueError('The current workspace cannot be transferred.')
    with _transfer_lock:
        now = time.monotonic()
        for key in list(_transfers):
            if now > _transfers[key][0]:
                _transfers.pop(key)
        if len(_transfers) >= 16:
            raise ValueError('Too many pending browser tabs. Try again shortly.')
        key = secrets.token_hex(18)
        _transfers[key] = (now+120, payload)
        return key

def receive_transfer(key):
    if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{36}',key):
        raise ValueError('Invalid transfer.')
    with _transfer_lock:
        until,payload = _transfers.pop(key, (0,None))
        if time.monotonic() > until or not payload:
            raise ValueError('This transfer has expired. Use Open to recover a saved project.')
        return payload

def class_calculation(arg):
    import panel_rules
    if not isinstance(arg,dict):raise ValueError('Enter the case parameters.')
    fields={k:v for k,v in DEFAULTS.items() if k not in ('level','mesh_study','model')}
    clean={k:arg.get(k,v) for k,v in fields.items()}
    if any(type(x) not in (int,float,str,type(None)) for x in clean.values()):
        raise ValueError('Enter numeric panel and vessel parameters.')
    check_scope(clean)
    return panel_rules.preview(clean)


_PDF_LOCK=threading.Lock()
_LOCK=threading.Lock()
WORK.mkdir(exist_ok=True)
TOKEN=secrets.token_urlsafe(27)
PREFIX='/'+TOKEN+'/'
STATIC=ROOT/'web'
DEMO=ROOT/'example'
JOB=r'(?:demo|[0-9]{8}_[0-9]{6}_[0-9a-f]{8})'
LOAD=r'(?:manual|rina|bv|iso|tl|lr)_(?:LIN|NL|QLV)_M[12347]'
active=None
checking=None
def folder(j):
    if not re.fullmatch(JOB,j):raise ValueError('Unknown result ID')
    return projects._plain(DEMO if j=='demo' else projects._plain(WORK)/j)


def ready(d):
    """Only completed jobs with all top-level files can appear in Recent."""
    try:
        return (projects._read(projects._plain(d)/'status.json').get('status')=='done'
                and all(projects._plain(d/k).is_file() for k in ('input.json','result.json','PANEL_RESULTS.zip')))
    except (OSError,ValueError):
        return False


def finish_status(d,status,message):
    # The worker may finish between the client's poll and its cancel request.
    # An already published final status takes precedence over that request.
    path=projects._plain(d/'status.json')
    try:
        state=projects._read(path)
    except (OSError, ValueError):
        state={}
    if state.get('status') in ('failed','cancelled') or ready(d):
        return
    writej(path,dict(status=status,message=message))


def run_worker(d):
    """Keep live jobs distinguishable from abandoned jobs across app restarts."""
    from custom_run import solve
    with projects.file_lock(d/'.worker.lock') as owner:
        # A nonempty marker means the child has acquired the lock at least once.
        owner.write(b'1')
        owner.flush()
        solve(d)


def run_status(d):
    """Check a detached job without assuming another local window has exited."""
    path=d/'status.json'
    try:
        state=projects._read(path)
    except (OSError,ValueError):
        state={}
    status=state.get('status')
    if status in ('cancelled','failed') or (status=='done' and ready(d)):
        return state
    if status!='running':
        return dict(status='failed',message='The saved run is incomplete or unreadable. Run FEM again.')
    with _LOCK:
        if active and active[0]==d:
            return state
        marker=projects._plain(d/'.worker.lock')
        if not marker.is_file() or not marker.stat().st_size:
            # A CLI worker or a previous release cannot prove ownership. Never
            # alter its files, and never leave this window polling indefinitely.
            return dict(status='failed',message='This window cannot track the run. Check the original session.')
        with projects.file_lock(marker,wait=False) as owner:
            if owner is not None:
                # The worker may also have finished normally since the read.
                finish_status(d,'failed','Solver interrupted. Check worker.log and run FEM again.')
                return projects._read(path)
    return state


def recent_runs():
    recent=[]
    for d in projects._plain(WORK).iterdir():
        if d.name=='demo' or not re.fullmatch(JOB,d.name):
            continue
        try:
            if run_status(projects._plain(d)).get('status')=='done':
                recent.append(d.name)
        except (OSError,ValueError):
            continue
    return sorted(recent,reverse=True)[:12]


def monitor():
    global active
    with _LOCK:
        if active and active[1].poll() is not None:
            d,_=active
            active=None
            # A normal exit code does not guarantee a completed result.
            finish_status(d,'failed','Solver stopped before completing the result. See worker.log in this panel run.')
        return active[0].name if active else None


def verify_folder():
    return projects._plain(projects._plain(WORK)/'verification')


def verify_monitor():
    """Release a finished verification process and close an unfinished status."""
    global checking
    with _LOCK:
        if checking and checking[1].poll() is not None:
            d=checking[0]
            checking=None
            try:
                state=projects._read(d/'status.json')
            except (OSError,ValueError):
                state={}
            if state.get('status') not in ('done','failed','cancelled'):
                writej(d/'status.json',dict(status='failed',message='The checks stopped before completing. See worker.log in panel_runs/verification.'))
        return bool(checking)


def verification_view():
    """Stored record of this release, the last local recomputation and its progress."""
    import verification
    running=verify_monitor()
    d=verify_folder()
    status=local=None
    with suppress(OSError,ValueError):
        status=projects._read(d/'status.json')
    if status and status.get('status')=='running' and not running:
        status=dict(status='failed',message='An earlier recomputation did not finish. Run it again.')
    if not running:
        with suppress(OSError,ValueError,KeyError,TypeError):
            local=verification._load(projects._plain(d/'verification.json'))
    return dict(stored=verification.stored(),local=local,status=status,
                steps=dict(quick=verification.total_steps(True),full=verification.total_steps(False)))


def verify_launch(quick):
    global checking
    if type(quick) is not bool:raise ValueError('Choose the quick or the full set of checks.')
    monitor()
    verify_monitor()
    import verification
    with _LOCK:
        if _stopping.is_set():raise ValueError('HDPE Scantling is shutting down.')
        if active:raise ValueError('Wait for the panel solve to finish before recomputing the checks.')
        if checking:raise ValueError('The checks are already running.')
        d=verify_folder()
        d.mkdir(exist_ok=True)
        writej(d/'status.json',dict(status='running',message='Starting the checks',completed=0,
                                    total=verification.total_steps(quick)))
        try:
            with projects._plain(d/'worker.log').open('wb') as log:
                proc=subprocess.Popen([sys.executable,'-u',str(ROOT/'studio.py'),'--verify',str(d),'quick' if quick else 'full'],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT)
        except OSError:
            writej(d/'status.json',dict(status='failed',message='Could not start the checks. Check Python and folder permissions.'))
            raise
        checking=(d,proc)


def verify_cancel():
    global checking
    with _LOCK:
        if not checking:return
        d,proc=checking
        if proc.poll() is None:
            with suppress(ProcessLookupError):proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        checking=None
        with suppress(OSError,ValueError):
            if projects._read(d/'status.json').get('status')=='running':
                writej(d/'status.json',dict(status='cancelled',message='Cancelled by the user.'))


def launch(a):
    global active
    check(a)
    monitor()
    verify_monitor()
    with _LOCK:
        if _stopping.is_set():raise ValueError('HDPE Scantling is shutting down.')
        if active:raise ValueError('A solve is already in progress. Wait for it or cancel it first.')
        if checking:raise ValueError('The verification checks are running. Wait for them or cancel them first.')
        projects._plain(WORK)
        d=newdir()
        writej(d/'input.json',{**DEFAULTS,**a})
        writej(d/'status.json',dict(status='running',message='Starting the panel solver',completed=0,total=1))
        try:
            with (d/'worker.log').open('wb') as log:
                proc=subprocess.Popen([sys.executable,'-u',str(ROOT/'studio.py'),'--worker',str(d)],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT)
        except OSError:
            finish_status(d,'failed','Could not start the solver. Check Python and folder permissions.')
            raise
        active=(d,proc)
        return d.name


def cancel(j):
    global active
    with _LOCK:
        if not active or active[0].name!=j:
            return
        d,proc=active
        if proc.poll() is None and not ready(d):
            with suppress(ProcessLookupError):proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if proc.poll() is not None:
            active=None
            finish_status(d,'cancelled','Cancelled by the user.')


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def headers_out(self,code,kind,n,download=None):
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(n))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")
        if download:self.send_header('Content-Disposition','attachment; filename="'+download+'"')
        self.end_headers()
    def response(self,obj,code=200):
        b=json.dumps(obj,allow_nan=False).encode()
        self.headers_out(code,'application/json; charset=utf-8',len(b))
        self.wfile.write(b)
    def file(self,p,name=None):
        if not projects._plain(p).is_file():return self.response({'error':'File unavailable.'},404)
        kind={'.svg':'image/svg+xml','.js':'text/javascript','.css':'text/css','.html':'text/html','.json':'application/json','.zip':'application/zip'}.get(p.suffix,'application/octet-stream')
        with p.open('rb') as src:
            # A worker may atomically replace status.json during this read.
            # Report the size of the already-open file, never its successor.
            self.headers_out(200,kind,os.fstat(src.fileno()).st_size,name)
            shutil.copyfileobj(src,self.wfile)
    def path_local(self):
        host='127.0.0.1:'+str(self.server.server_address[1])
        if self.headers.get('Host')!=host or self.headers.get('Origin','http://'+host)!='http://'+host:
            raise ValueError('Local access only.')
        url=urlsplit(self.path).path
        if not url.startswith(PREFIX):raise ValueError('Use the URL shown in the HDPE Scantling console.')
        return url[len(PREFIX):]
    def do_GET(self):
        try:
            p=self.path_local()
            if p=='':return self.file(STATIC/'index.html')
            if p in ('style.css','app.js','view.js','classes.js','settings.js','settings.css','shared.js','pressure.js','pressure.css','help.js','help.css','desk.js','desk.css','theme.css','verify.js','verify.css','cases.js'):return self.file(STATIC/p)
            if p=='api/projects':return self.response(projects.list_projects())
            if p=='api/window':return self.response(desktop.status())
            if p=='api/verification':return self.response(verification_view())
            if p=='api/cases':
                import study_cases
                return self.response(study_cases.listing())
            if p=='api/start':
                running=monitor()
                return self.response(dict(defaults=DEFAULTS,has_demo=ready(DEMO),recent=recent_runs(),running=running))
            m=re.fullmatch(r'api/('+JOB+')/(status|result|zip|input)',p)
            if m:
                j,k=m.groups();d=folder(j)
                if k=='status':
                    monitor()
                    if (d/'status.json').is_file():
                        return self.response(run_status(d))
                if k in ('result','zip'):projects.verified_result(d)
                if k=='result':
                    return self.response(review_mesh(json.loads((d/'result.json').read_text(encoding='utf-8-sig'))))
                if k=='zip':return self.file(d/'PANEL_RESULTS.zip','HDPE_Scantling_'+j+'.zip')
                return self.file(d/(k+'.json'))
            m=re.fullmatch(r'api/('+JOB+')/('+LOAD+')/fields',p)
            if m:
                d=folder(m[1])
                # The summary may have been opened long before this selection.
                projects.verified_result(d,m[2],selected_map_only=True)
                return self.file(projects._plain(d/m[2])/'field_maps.json')
            self.response({'error':'Unknown resource.'},404)
        except (BrokenPipeError,ConnectionResetError):pass
        except (OSError,ValueError,TypeError) as e:self.response({'error':str(e)},400)
    def do_POST(self):
        try:
            p=self.path_local();n=int(self.headers.get('Content-Length','0'))
            if not (0<n<=65536) or self.headers.get_content_type()!='application/json':
                raise ValueError('Send a small JSON object.')
            arg=json.loads(self.rfile.read(n))
            if not isinstance(arg,dict):raise ValueError('Expected an object.')
            json.dumps(arg,allow_nan=False)
            if p=='api/preview':return self.response(check(arg))
            if p=='api/class':return self.response(class_calculation(arg))
            if p=='api/project/save':return self.response(projects.save(arg))
            if p=='api/project/open':return self.response(projects.open_project(arg.get('id')))
            if p=='api/project/import':return self.response(projects.validate(arg))
            if p=='api/transfer':return self.response(receive_transfer(arg.get('token')))
            if p=='api/verification/run':
                verify_launch(arg.get('quick'));return self.response(verification_view())
            if p=='api/verification/cancel':
                verify_cancel();return self.response(verification_view())
            if p=='api/window':
                command=arg.get('command')
                if command=='tab':
                    if monitor():raise ValueError('Finish or cancel the analysis before moving to a tab.')
                    target=''
                    token=issue_transfer(arg.get('state'))
                    fragment='#handoff='+token
                    if desktop.status()['native']:
                        url=self.server.start_url+target+fragment
                        try:return self.response(desktop.action('tab',url=url))
                        except (OSError,ValueError):
                            with _transfer_lock:_transfers.pop(token,None)
                            raise
                    return self.response({'native':False,'target':target+fragment})
                if command not in ('maximize','restore','minimize','left','right'):
                    raise ValueError('Choose an available window command.')
                return self.response(desktop.action(command))
            if p=='api/quit':
                if arg.get('confirm') is not True:raise ValueError('Confirm exit first.')
                monitor()
                with _LOCK:
                    if active:raise ValueError('Finish or cancel the solve before quitting.')
                    _stopping.set()
                verify_cancel()
                def quit_later():
                    time.sleep(.28)
                    if desktop.status()['native']:
                        with suppress(Exception):desktop.action('close')
                    self.server.shutdown()
                threading.Thread(target=quit_later,daemon=True).start()
                return self.response({'ok':True})
            if p in ('api/report','api/class/pdf','api/fem/pdf','api/fem/zip'):
                project=arg.get('project','')
                if not isinstance(project,str) or len(project)>96:
                    raise ValueError('Use a project name of up to 96 characters.')
                name=' '.join(project.split())
                day=projects.project_date(arg)
                if p in ('api/fem/pdf','api/fem/zip'):
                    import fem_report
                    j,selection=arg.get('run',''),arg.get('selection','')
                    if not isinstance(j,str) or not isinstance(selection,str) or not re.fullmatch(LOAD,selection):
                        raise ValueError('Choose a solved dataset to export.')
                    directory=folder(j)
                    if not (directory/'result.json').is_file():raise ValueError('Run a FEM analysis before exporting.')
                    projects.verified_result(directory,selection)
                    if p=='api/fem/zip':
                        archive=directory/'PANEL_RESULTS.zip'
                        if not (directory/selection/'field_maps.json').is_file():raise ValueError('This solution is not available.')
                        # Keep the source archive immutable and stream a self-contained export.
                        with tempfile.SpooledTemporaryFile(max_size=16*1024*1024) as output:
                            export_fem_archive(archive,output,name,day,selection)
                            output.seek(0,2)
                            self.headers_out(200,'application/zip',output.tell(),'HDPE_Scantling_FEM.zip')
                            output.seek(0)
                            return shutil.copyfileobj(output,self.wfile)
                    from panel_rules import KPA_PER_UNIT
                    unit=arg.get('pressure_unit')
                    if unit is not None and (not isinstance(unit,str) or unit not in KPA_PER_UNIT):
                        raise ValueError('Select a supported pressure unit.')
                    with _PDF_LOCK:
                        report=fem_report.render_report(directory,selection,project=name,
                                                       project_date=day,pressure_unit=unit)
                    self.headers_out(200,'application/pdf',len(report),'HDPE_Scantling_FEM_'+selection+'.pdf')
                else:
                    import rule_export
                    calc=class_calculation(arg.get('a',arg))
                    if p=='api/class/pdf':
                        with _PDF_LOCK:report=rule_export.render_report(calc,project=name,project_date=day)
                        self.headers_out(200,'application/pdf',len(report),'HDPE_Scantling_Class_Rules.pdf')
                    else:
                        with _PDF_LOCK:report=rule_export.export_bundle(calc,project=name,project_date=day)
                        with io.BytesIO(report) as output:
                            with zipfile.ZipFile(output,'a',compression=zipfile.ZIP_DEFLATED) as z:
                                add_identity(z,name,day,'Class Rules')
                            report=output.getvalue()
                        self.headers_out(200,'application/zip',len(report),'HDPE_Scantling_Class_Rules.zip')
                return self.wfile.write(report)
            if p=='api/solve':return self.response({'id':launch(arg)})
            if p=='api/cancel':
                cancel(arg.get('id'));return self.response({'ok':True})
            self.response({'error':'Unknown action.'},404)
        except (BrokenPipeError,ConnectionResetError):pass
        except (ValueError,TypeError,KeyError,ArithmeticError,OSError,RuntimeError,ImportError,zipfile.BadZipFile,zlib.error,EOFError) as exc:self.response({'error':str(exc)},400)
def main():
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        server.start_url='http://127.0.0.1:'+str(server.server_address[1])+PREFIX
        url=server.start_url
        print(NOTICE)
        print('HDPE Scantling | 2026 | running locally\n'+url+'\nKeep this window open. Ctrl+C stops the workspace.',flush=True)
        if '--no-browser' not in sys.argv:
            if '--browser' in sys.argv:
                with suppress(Exception):webbrowser.open(url,new=2)
            else:
                try:desktop.launch(url)
                except OSError:
                    with suppress(Exception):webbrowser.open(url,new=2)
        def watch_window():
            desktop.closed.wait()
            while monitor() and not _stopping.wait(1):
                pass
            if not _stopping.is_set():server.shutdown()
        threading.Thread(target=watch_window,daemon=True).start()
        try:server.serve_forever(poll_interval=.25)
        except KeyboardInterrupt:pass
        finally:
            _stopping.set()
            if active:cancel(active[0].name)
            verify_cancel()
            desktop.shutdown()
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--worker':
        run_worker(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--verify' and sys.argv[3] in ('quick','full'):
        import verification
        verification.worker(Path(sys.argv[2]),quick=sys.argv[3]=='quick')
    else:
        main()
