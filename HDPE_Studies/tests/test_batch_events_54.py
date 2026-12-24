"""Progress protocol, scheduler accounting and ZIP reporting in isolated folders."""
from concurrent.futures import Future
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import execution as ex
import run


def snapshots(output):
    """Apply the incremental event stream as the progress window does."""
    state={}
    for line in output.splitlines():
        if line.startswith('@HDPE '):
            state.update(json.loads(line[6:]))
            yield state.copy()


class ProgressTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_requires_gate_before_lock_or_output(self):
        for text in ('','START\n','GO'):
            with patch.object(run,'WORK',self.root/'work'),patch.object(sys,'stdin',io.StringIO(text)), \
                 patch.object(sys,'argv',['run.py','smoke','--monitored']),redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run.main(),2)
                self.assertEqual(out.getvalue(),'')
                self.assertFalse((self.root/'work').exists())

    def test_locked_folder_produces_error_and_does_not_run(self):
        with patch.object(run,'WORK',self.root),patch.object(sys,'stdin',io.StringIO('GO\n')), \
             patch.object(sys,'argv',['run.py','mesh','--monitored']),redirect_stdout(io.StringIO()) as out, \
             redirect_stderr(io.StringIO()),patch.object(ex,'run_jobs') as jobs, \
             patch.object(run.Lock,'__enter__',side_effect=RuntimeError('Another batch is active.\nWait.')):
            self.assertEqual(run.main(),2)
            jobs.assert_not_called()
        last=list(snapshots(out.getvalue()))[-1]
        self.assertEqual(last['phase'],'failed')
        self.assertEqual(last['message'],'Another batch is active. Wait.')
        self.assertNotIn('archive',last)

    def test_bad_worker_setting_is_shown_before_start(self):
        with patch.object(run,'WORK',self.root/'work'),patch.object(sys,'stdin',io.StringIO('GO\n')), \
             patch.object(sys,'argv',['run.py','all','--workers','47','--monitored']), \
             redirect_stdout(io.StringIO()) as out,redirect_stderr(io.StringIO()):
            self.assertEqual(run.main(),2)
        event=list(snapshots(out.getvalue()))[-1]
        self.assertEqual(event['phase'],'failed')
        self.assertIn('workers',event['message'])
        self.assertFalse((self.root/'work').exists())

    def run_scheduler(self,results,workers=2):
        jobs={n:(400,10.+n,14.,3,'NL',10) for n in range(3)}
        iterator=iter(results)
        def submit(*a):
            outcome=next(iterator)
            future=Future()
            if isinstance(outcome,Exception):future.set_exception(outcome)
            else:future.set_result((outcome,'test','test'))
            return future
        with patch.object(ex,'resources',return_value=ex.limits(workers,3,4,8,12)), \
             patch.object(ex,'load',side_effect=lambda cache,j:{} if j==jobs[0] else None), \
             patch.object(ex,'ProcessPoolExecutor') as pool,redirect_stdout(io.StringIO()) as events:
            pool.return_value.submit.side_effect=submit
            success=ex.run_jobs(self.root,jobs,workers,self.root/'stats.json',pin=False,progress=run._event)
        return success,list(snapshots(events.getvalue()))

    def test_cached_hit_and_failure_counted_separately(self):
        success,events=self.run_scheduler([True,False])
        self.assertFalse(success)
        self.assertEqual((events[-1]['cached'],events[-1]['done'],events[-1]['failed']),(1,2,1))
        self.assertEqual(events[-1]['active'],0)
        self.assertIn('NL',events[-1]['last'])
        for state in events:
            self.assertLessEqual(state['done']+state['failed']+state['active'],state['total'])
            self.assertLess(state['done'],state['total'])

    def test_broken_pool_rechecks_cache_and_reports_reduced_cap(self):
        success,events=self.run_scheduler([ex.BrokenProcessPool(),ex.BrokenProcessPool(),True,True])
        self.assertTrue(success)
        self.assertTrue(any(e.get('workers')==2 for e in events))
        self.assertEqual((events[-1]['workers'],events[-1]['active'],events[-1]['done']),(1,0,3))

    def test_real_smoke_archive_then_reuse_and_plain_cli(self):
        package=self.root/'with spaces'
        package.mkdir()
        for p in ROOT.glob('*.py'):
            shutil.copyfile(p,package/p.name)
        for directory in ('inputs','fe','reference'):
            shutil.copytree(ROOT/directory,package/directory,ignore=shutil.ignore_patterns('__pycache__'))
        args=[sys.executable,'-B','run.py','smoke','--workers','2','--no-pin']
        for cached in (0,4):
            task=subprocess.run(args+['--monitored'],cwd=package,input='GO\n',capture_output=True,
                                encoding='utf-8',errors='replace',timeout=120)
            self.assertEqual(task.returncode,0,task.stdout+task.stderr)
            steps=list(snapshots(task.stdout))
            self.assertEqual(steps[0]['phase'],'planning')
            self.assertIn('checking',[s['phase'] for s in steps])
            self.assertEqual(steps[-2]['phase'],'packaging')
            final=steps[-1]
            self.assertEqual((final['phase'],final['total'],final['cached'],final['done'],final['failed']),
                             ('complete',4,cached,4,0))
            if not cached:
                self.assertEqual({s['done'] for s in steps if s['phase']=='solving'},{0,1,2,3,4})
                self.assertTrue(any(s.get('active')==2 for s in steps) or final['workers']==1)
            else:
                self.assertEqual(final['workers'],0)
            with zipfile.ZipFile(package/final['archive']) as z:
                self.assertIsNone(z.testzip())
                self.assertTrue(json.loads(z.read('run.json'))['complete'])
        plain=subprocess.run(args,cwd=package,capture_output=True,encoding='utf-8',errors='replace',timeout=120)
        self.assertEqual(plain.returncode,0,plain.stdout+plain.stderr)
        self.assertNotIn('@HDPE ',plain.stdout)

    def test_collect_missing_jobs_never_reports_completion(self):
        work=self.root/'work'
        work.mkdir()
        record=run.Plan(run.cases(),'mesh','sample').describe()
        ex.atomic(work/'last.json',dict(record,verification_status='SKIPPED_BY_DESIGN'))
        with patch.multiple(run,ROOT=self.root,WORK=work,LAST=work/'last.json',CACHE=work/'cache'), \
             patch.object(sys,'argv',['run.py','collect','--monitored']), \
             patch.object(sys,'stdin',io.StringIO('GO\n')),redirect_stdout(io.StringIO()) as out:
            self.assertEqual(run.main(),2)
        final=list(snapshots(out.getvalue()))[-1]
        self.assertEqual((final['phase'],final['total'],final['done']),('failed',record['all_unique_jobs'],0))
        self.assertTrue((self.root/final['archive']).is_file())


if __name__=='__main__':unittest.main()
