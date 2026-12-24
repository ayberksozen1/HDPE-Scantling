"""Focused checks for the verification suite. The large panel solve is mocked."""
import csv
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import verify


class Verification6(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def test_prism_under_held_pressure_creeps(self):
        results = verify._creep(ROOT)
        self.assertTrue(results['passed'])
        h = results['history']
        self.assertEqual(len(h), 16)
        self.assertEqual(h[9]['t_s'], 5)
        self.assertTrue(all(r['p_MPa']==4 for r in h[9:]))
        self.assertGreater(h[-1]['w_fe_mm'], h[9]['w_fe_mm'])

    def test_rotation_and_bending(self):
        r = verify._rotation()
        self.assertTrue(r['passed'])
        self.assertEqual(len(r['errors_MPa']), 4)
        b = verify._bending()
        self.assertTrue(b['passed'])
        self.assertEqual(b['n_gauss_points'], 768)
        self.assertEqual(set(b['errors_MPa']), {'stress','von_mises','bx','by'})

    def test_holdout_phase_bias(self):
        check, curves = verify._relax(ROOT, self.out)
        self.assertTrue(check['passed'])
        with (self.out/'relaxation.csv').open(newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),84)
        holdout = curves['holdout_120s']
        metrics = holdout['by_phase']
        self.assertEqual(metrics['loading']['n_points'],7)
        self.assertEqual(metrics['hold']['n_points'],12)
        self.assertAlmostEqual(metrics['loading']['MAPE_pct'],11.38118,places=4)
        self.assertAlmostEqual(metrics['hold']['MAPE_pct'],2.63184,places=4)
        self.assertLess(metrics['loading']['bias_MPa'],0)
        rmse2 = sum(m['n_points']*m['RMSE_MPa']**2 for m in metrics.values())/19
        self.assertAlmostEqual(rmse2,holdout['RMSE_MPa']**2)

    def test_duplicate_coupon_time_rejected(self):
        for folder in ('fe','reference/validation'):
            (self.out/folder).mkdir(parents=True)
        shutil.copyfile(ROOT/'fe/fit23.json',self.out/'fe/fit23.json')
        name = 'reference/validation/yan23.csv'
        rows = (ROOT/name).read_text().splitlines()
        rows[2] = rows[1]
        (self.out/name).write_text('\n'.join(rows))
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            verify._relax(self.out,self.out)

    def test_ccx_check_catches_mid_ramp_mismatch(self):
        refs = verify._ccx_readings(ROOT/'reference/ccx/nonlinear_p2.dat')
        self.assertEqual(set(refs),{.25,.5,.75,1.})
        def mimic(s,h,p,m,kind,steps,path):
            with (path/'history.csv').open('w',newline='') as f:
                w = csv.writer(f)
                w.writerow(['load','w_mm'])
                for a,r in refs.items():
                    w.writerow([p*a,r['mid']+(.001 if a==.5 else 0)])
            return {'w_'+k+'_mm':v for k,v in refs[1.].items()}
        with patch('engine.compute',side_effect=mimic):
            answer = verify._crosscheck(ROOT,self.out,'NL','nonlinear_p2',12)
        self.assertEqual(len(answer['comparisons']),6)
        self.assertEqual(answer['abs_error_mm'],0.)
        self.assertAlmostEqual(answer['max_abs_error_mm'],.001)
        self.assertFalse(answer['passed'])


if __name__ == '__main__':
    unittest.main()
