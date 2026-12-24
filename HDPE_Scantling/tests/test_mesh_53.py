"""Protect the distinction between bending targets and peak-field diagnostics."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import custom_run



class MeshReviewTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(load_id='manual',model='NL',mesh=m,
                       w_mid_mm=1.02 if m==3 else 1.,
                       max_abs_bx_MPa=.95 if m==3 else 1.,
                       max_abs_by_MPa=1.05 if m==3 else 1.,
                       max_von_mises_MPa=8. if m==3 else 10.,
                       final_max_r_pct=.45 if m==3 else .5)
                   for m in (2,3,4)]

    def test_limit_rounding_and_field_diagnostics(self):
        s=custom_run.mesh_summary(self.rows)[0]
        self.assertEqual(s['screen'],'WITHIN_TARGET')
        self.assertAlmostEqual(s['vm_delta_pct'],20.)
        self.assertAlmostEqual(s['r_delta_pct'],10.)
        self.rows[1]['max_abs_by_MPa']+=.000001
        self.assertEqual(custom_run.mesh_summary(self.rows)[0]['screen'],'CHECK')

    def test_old_summaries_rebuilt_per_load_without_altering_case_data(self):
        sets=self.rows+[dict(row,load_id='iso',max_von_mises_MPa=2.) for row in self.rows]
        old=copy.deepcopy(sets)
        job=custom_run.review_mesh(dict(mesh=[{'screen':'CHECK'}],sets=sets))
        self.assertEqual(sets,old)
        self.assertEqual([(r['load_id'],r['vm_delta_pct']) for r in job['mesh']],
                         [('manual',20.),('iso',0.)])
        self.assertEqual(custom_run.mesh_summary(sets[:2]),[])

    def test_missing_and_near_zero_diagnostics_stay_blank(self):
        del self.rows[1]['max_von_mises_MPa']
        self.rows[-1]['final_max_r_pct']=1e-13
        s=custom_run.mesh_summary(self.rows)[0]
        self.assertIsNone(s['vm_delta_pct'])
        self.assertIsNone(s['r_delta_pct'])
        self.rows[-1]['w_mid_mm']=0.
        self.assertEqual(custom_run.mesh_summary(self.rows)[0]['screen'],'CHECK')

    @unittest.skipUnless((Path(__file__).resolve().parents[1]/'study.py').exists(),
                         "Cross-package check requires both source trees.")
    def test_interactive_and_batch_agree(self):
        import reporting, study
        case=study.cases()[0]
        data={study.key(study.spec(case,'NL',r['mesh'])):r for r in self.rows}
        summary=reporting.comparison(case,'NL',data,'in_plane')
        for k,v in custom_run.mesh_summary(self.rows)[0].items():
            if k!='load_id':
                self.assertEqual(v,summary[k],k)


if __name__=='__main__':
    unittest.main()
