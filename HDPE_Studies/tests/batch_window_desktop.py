"""Optional live test: python tests/batch_window_desktop.py from an interactive desktop.

Uses an isolated temporary installation. The published matrix and project folders are untouched.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile


def stage():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='HDPE batch desktop ') as tmp:
        target=Path(tmp)
        for f in root.glob('*.py'):
            shutil.copyfile(f,target/f.name)
        shutil.copyfile(root/'VERIFICATION.md',target/'VERIFICATION.md')
        for d in ('inputs','fe','reference'):
            shutil.copytree(root/d,target/d,ignore=shutil.ignore_patterns('__pycache__'))
        subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--isolated',tmp],
                       cwd=tmp,check=True,timeout=420)


def run_isolated(folder):
    import tkinter as tk
    sys.path.insert(0,str(folder))
    import batch_window as ui
    assert Path.cwd().resolve()==folder.resolve()==ui.ROOT.resolve()
    root=tk.Tk()
    errors=[]
    def on_error(*error):
        errors.append(error)
    root.report_callback_exception=on_error
    app=ui.BatchWindow(root,ui.parse_args(['mesh','--workers','2']))
    def wait_for(condition,timeout=160):
        deadline=time.monotonic()+timeout
        while not condition():
            if errors:raise errors[0][1]
            if time.monotonic()>=deadline:raise RuntimeError('Monitor timeout '+str(app.state))
            root.update()
            time.sleep(.025)
    def title_close():
        root.tk.call(root.protocol('WM_DELETE_WINDOW'))
    try:
        wait_for(lambda:app.state.phase=='ready')
        assert app.proc is None
        app.start_btn.invoke()
        wait_for(lambda:app.state.phase=='solving' and app.state.done>0 and app.state.active>0)
        app.jobs_btn.invoke()
        # The active-solve list is a Treeview with one row per running job.
        assert len(app.job_list.get_children())==app.state.active
        app.job_dialog.tk.call(app.job_dialog.protocol('WM_DELETE_WINDOW'))
        app.stop_btn.invoke()
        wait_for(lambda:app.state.finished)
        assert app.returncode==130 and app.state.phase=='stopped'
        assert app.start_btn.cget('text')=='Resume'
        app.start_btn.invoke()
        wait_for(lambda:app.state.phase=='solving' and app.state.active>0)
        assert app.state.cached>=1
        title_close()
        wait_for(lambda:app.state.finished)
        assert app.returncode==130
    finally:
        app.cleanup()
    print('Stop / Resume / title-bar close passed.')
    root=tk.Tk()
    root.report_callback_exception=on_error
    app=ui.BatchWindow(root,ui.parse_args([]))
    try:
        app.tabs['validation'].invoke()
        wait_for(lambda:app.state.phase=='ready')
        assert app.proc is None and app.args.mode=='validation'
        app.start_btn.invoke()
        wait_for(lambda:app.state.finished)
        assert app.returncode==0 and app.state.success and app.state.percent==100,app.log
        with zipfile.ZipFile(folder/'VALIDATION_RESULTS.zip') as archive:
            assert archive.testzip() is None
            assert app.state.checks_done == app.state.checks_total == 7
            verification=json.loads(archive.read('verification.json'))
            assert verification['passed'] and len(verification['numerical_checks']) == 7
            assert all(verification[k]['passed'] for k in verification['numerical_checks'])
            assert verification['structural_panel_validation']=='NOT_ESTABLISHED'
            assert sum(g['n_points'] for g in verification['yan23_data'].values())==84
            assert archive.read('verification_report.pdf').startswith(b'%PDF')
        app.close_btn.invoke()
    finally:
        app.cleanup()
    if errors:raise errors[0][1]
    print('Manual selection, validation and archive verification passed.')


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--isolated':
        run_isolated(Path(sys.argv[2]))
    else:stage()
