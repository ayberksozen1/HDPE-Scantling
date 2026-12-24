"""Small cache and recovery regressions. No full-size FEM runs."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import execution as ex
import run


class ResumeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.job=(400,10.,8.,1,'NL',2)
        self.folder=self.root/ex.key(self.job)

    def resign(self,name):
        marker=self.folder/'done.json'
        data=ex.read_json(marker)
        data['files'][name]=ex.digest(self.folder/name)
        ex.atomic(marker,data)

    def test_hashes_alone_do_not_establish_a_matching_calculation(self):
        self.assertTrue(ex.worker(self.root,self.job)[0])
        self.assertIsNotNone(ex.load(self.root,self.job))
        path=self.folder/'summary.json'
        original=ex.read_json(path)
        for key,value in [('length_mm',800),('w_mid_mm',0),('max_residual_N',1),
                          ('force_N',99),('w_over_s_pct',False),('steps_accepted',3)]:
            with self.subTest(key=key):
                ex.atomic(path,{**original,key:value})
                self.resign(path.name)
                self.assertIsNone(ex.load(self.root,self.job))
        incomplete=original.copy()
        del incomplete['peak_gp_r_band']
        ex.atomic(path,incomplete)
        self.resign(path.name)
        self.assertIsNone(ex.load(self.root,self.job))
        ex.atomic(path,original)
        self.resign(path.name)
        history=self.folder/'history.csv'
        history.write_text(history.read_text().splitlines()[0]+'\n')
        self.resign(history.name)
        self.assertIsNone(ex.load(self.root,self.job))

    def test_retry_cannot_bless_a_leftover_field(self):
        self.assertTrue(ex.worker(self.root,self.job)[0])
        def missing_field(*inputs):
            dest=inputs[-1]
            for name in ('history.csv','summary.json'):
                (dest/name).write_bytes((self.folder/name).read_bytes())
            return ex.read_json(dest/'summary.json')
        with patch('engine.compute',side_effect=missing_field):
            self.assertFalse(ex.worker(self.root,self.job)[0])
        self.assertFalse((self.folder/'done.json').exists())
        self.assertIsNone(ex.load(self.root,self.job))
        self.assertTrue(ex.worker(self.root,self.job)[0])
        self.assertFalse((self.folder/'error.json').exists())

    def test_metadata_rejects_ambiguous_numbers_and_duplicates(self):
        path=self.root/'record.json'
        for data in ('{"s":1,"s":2}','{"s":1e9999}','{"s":NaN}'):
            path.write_text(data)
            with self.assertRaises(ValueError):ex.read_json(path)

    def test_verify_does_not_schedule_a_full_matrix(self):
        with patch.object(sys,'argv',['run.py','verify','--mesh','all']), \
             patch.object(run,'WORK',self.root), patch.object(ex,'run_jobs') as jobs, \
             redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            run.main()
        self.assertEqual(caught.exception.code,2)
        jobs.assert_not_called()

    def test_collect_detects_a_changed_saved_plan(self):
        state=self.root/'last.json'
        spec=run.Plan(run.cases(),'mesh','sample').describe()
        ex.atomic(state,dict(spec,all_unique_jobs=999))
        with patch.multiple(run,ROOT=self.root,WORK=self.root,LAST=state), \
             patch.object(sys,'argv',['run.py','collect']),self.assertRaisesRegex(RuntimeError,'plan'):
            run.main()

    def test_collect_rechecks_finished_work_after_interrupt(self):
        state=self.root/'last.json'
        spec=run.Plan(run.cases(),'mesh','sample').describe()
        ex.atomic(state,dict(spec,interrupted=True,run_error='Interrupted by user. Re-run to resume.'))
        with patch.multiple(run,ROOT=self.root,WORK=self.root,LAST=state), \
             patch.object(sys,'argv',['run.py','collect']),redirect_stdout(io.StringIO()), \
             patch.object(run.reporting,'make',side_effect=[False,True]) as make:
            self.assertEqual(run.main(),2)
            self.assertEqual(run.main(),0)
        self.assertEqual(make.call_args.args[-1],'')
        self.assertTrue(make.call_args.args[3]['recovered_after_interrupt'])
        self.assertTrue(make.call_args.args[3]['run_error'])


if __name__=='__main__':unittest.main()
