"""Regression tests for linked FEM rows, convergence diagnostics and verification evidence."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import reporting
import study
import viz


class Batch53Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.row=study.cases()[0]

    @staticmethod
    def response(level):
        return dict(w_mid_mm=102. if level==3 else 100.,
                    max_abs_by_MPa=105. if level==3 else 100.,
                    max_abs_bx_MPa=95. if level==3 else 100.,
                    max_von_mises_MPa=108. if level==3 else 100.,
                    final_max_r_pct=1.5 if level==3 else 2.)

    def test_exact_limits_pass_and_local_diagnostics_do_not_gate(self):
        for mode,configs,reference in [('in_plane',[(2,10),(3,10),(4,10)],'M4'),
                                      ('z',[(6,10),(3,10),(5,10)],'Z6'),
                                      ('time',[(3,10),(3,20)],'n20')]:
            jobs={study.key(study.spec(self.row,'QLV',m,n)):self.response(3 if (m,n)==(3,10) else 4)
                  for m,n in configs}
            base=jobs[study.key(study.spec(self.row,'QLV'))]
            if mode=='time':base.update(w_mid_mm=101.,max_abs_by_MPa=102.,max_abs_bx_MPa=98.)
            result=reporting.comparison(self.row,'QLV',jobs,mode)
            self.assertEqual(result['screen'],'WITHIN_TARGET')
            self.assertEqual(result['vm_'+reference],100.)
            self.assertEqual(result['r_'+reference],2.)
            self.assertAlmostEqual(result['vm_delta_pct'],8.)
            self.assertAlmostEqual(result['r_delta_pct'],25.)
            base['w_mid_mm']+=.0001
            self.assertEqual(reporting.comparison(self.row,'QLV',jobs,mode)['screen'],'CHECK')
            del jobs[study.key(study.spec(self.row,'QLV',*configs[-1]))]
            missing=reporting.comparison(self.row,'QLV',jobs,mode)
            self.assertEqual(missing['screen'],'INCOMPLETE')
            self.assertIsNone(missing['vm_delta_pct'])

    def test_plot_counts_distinct_series_once(self):
        def series(uid,a):
            return dict(m3_job_id=uid,w_M2=a,w_M3=a,w_M4=100,by_M2=a,by_M3=a,by_M4=100)
        rows=[series('A',101)]*12+[series('B',105), series('C',110)]
        def observe(fig,path):
            try:
                self.assertIn('3 DISTINCT COMPLETE SERIES',[t.get_text() for t in fig.texts])
                line=next(l for l in fig.axes[0].lines if l.get_label()=='Median')
                self.assertAlmostEqual(line.get_ydata()[1],5.)
            finally:
                viz.plt.close(fig)
        with patch.object(viz,'_save',side_effect=observe) as save:
            viz._convergence(self.root,rows)
            save.assert_called_once()

    def test_partial_full_grid_separates_links_from_unique_jobs(self):
        # Exercise the entire mapping with one simulated series. No FEM computations.
        plan=study.Plan(study.cases(),'all','sample')
        chosen=study.spec(next(r for r in plan.rows if r['case_id']==plan.focus),'QLV',4)
        cache=self.root/'cache'
        def load(path,job):
            if job[:3]!=chosen[:3] or job[4:]!=chosen[4:] or job[3] not in (2,3,4):
                return None
            folder=path/study.key(job)
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'history.csv').write_text('time,value\n0,0\n')
            return dict(self.response(job[3]),model='QLV',w_over_s_pct=.1,r_max_pct=2.,
                        peak_gp_r_band='peak_in_1_to_4pct',max_imbalance_N=0.)
        output=self.root/'out'
        with patch.object(reporting.ex,'load',side_effect=load),patch.object(viz,'generate'),redirect_stdout(io.StringIO()):
            complete=reporting.make(output,plan,cache,dict(plan.describe(),verification_status='NOT_RUN'),
                                    self.root/'verification',self.root/'hw',self.root/'part.zip')
        info=json.loads((output/'run.json').read_text())
        self.assertFalse(complete)
        self.assertEqual(info['in_plane']['total'],68)
        self.assertEqual(info['unique_series']['in_plane']['total'],68)
        self.assertEqual(info['unique_series']['in_plane']['within'],1)
        self.assertEqual(info['unique_series']['in_plane']['max_changes_pct']['vm'],8.)
        self.assertEqual(info['unique_series']['in_plane']['max_changes_pct']['r'],25.)
        self.assertEqual(info['completed_unique_m4'],1)
        self.assertGreater(info['completed_model_outputs'],1)
        self.assertEqual(sum(info['peak_band_QLV_unique'].values()),1)
        self.assertIn('diagnostic only',(output/'SUMMARY.txt').read_text(encoding='utf-8-sig'))

    def test_no_stale_solver_pass_when_interrupted_before_verification(self):
        out=self.root/'out'
        out.mkdir()
        (self.root/'verification.json').write_text('{"passed":true}')
        record=dict(verification_status='NOT_RUN')
        reporting._copy_checks(self.root,out,record,[])
        self.assertFalse((out/'verification.json').exists())


if __name__=='__main__':unittest.main()
