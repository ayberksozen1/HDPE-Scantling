"""Regression cases for low-load equilibrium, field integrity and job isolation."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import custom_run
import engine
import fieldexport
import numpy as np


class SolverRegressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def case(self, kind, pressure):
        return engine.compute(400., 12., pressure, 1, kind, 5, self.folder)

    def test_sub_newton_pressure_ramp(self):
        linear = self.case('LIN', 1e-8)
        for model in ('NL', 'QLV'):
            with self.subTest(model=model):
                row = self.case(model, 1e-8)
                self.assertGreater(row['w_mid_mm'], 0)
                self.assertGreaterEqual(row['iterations'], 5)
                self.assertLess(row['max_imbalance_N'], row['force_N']*.01)
                if model == 'NL':
                    # The finite-strain elastic model tends to its linearization.
                    self.assertAlmostEqual(row['w_mid_mm']/linear['w_mid_mm'], 1, delta=1e-3)

    def test_linear_fields_scale_below_machine_epsilon_strain(self):
        ref = self.case('LIN', 1.)
        tiny = self.case('LIN', 1e-14)
        for k in ('max_von_mises_MPa', 'max_abs_bx_MPa', 'max_abs_by_MPa',
                  'max_principal_strain_pct'):
            with self.subTest(k=k):
                self.assertAlmostEqual(tiny[k]/(1e-14*ref[k]), 1., delta=1e-8)

    def test_engine_leaves_other_solvers_unchanged(self):
        before = engine.solve.spsolve
        stats = engine.fast_panel.stats[:]
        self.case('NL', 1.)
        self.assertIs(engine.solve.spsolve, before)
        self.assertEqual(engine.fast_panel.stats, stats)

    def test_reject_inconsistent_gauss_and_midplane_indices(self):
        meta = self.case('LIN', 1.)
        with np.load(self.folder/'field.npz', allow_pickle=False) as archive:
            data = dict(archive)
        for key in ('gp_order','mid'):
            for corrupt in ('negative', 'duplicate', 'swap', 'out_of_bounds'):
                with self.subTest(key=key, corrupt=corrupt):
                    idx = data[key].copy()
                    if corrupt == 'swap':
                        idx.flat[1],idx.flat[2] = idx.flat[2],idx.flat[1]
                    else:
                        idx.flat[1] = {'negative':-1, 'duplicate':idx.flat[2],
                                       'out_of_bounds':10000000}[corrupt]
                    with self.assertRaises(ValueError):
                        fieldexport._maps({**data, key:idx}, meta)

    def test_reject_mismatched_results_before_export(self):
        meta = self.case('LIN', 1.)
        meta['max_von_mises_MPa'] *= 10
        (self.folder/'summary.json').write_text(json.dumps(meta),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'max_von_mises_MPa'):
            fieldexport.export(self.folder)
        self.assertFalse((self.folder/'panel_fields.vtk').exists())

    def test_non_json_numbers_fail_during_validation(self):
        for key, value in (('mesh_nx',float('nan')), ('fem_E_mpa',10**400),
                           ('iso_mass_kg',float('inf'))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                custom_run.check({key:value})
        with self.assertRaises(ValueError):
            engine.material_values(dict(fem_E_mpa=10**400))

    def test_zip_contains_only_outputs_from_current_worker_run(self):
        custom_run.writej(self.folder/'input.json', dict(model='LIN', level=7,
                          mesh_nx=12, mesh_ny=8, mesh_nz=2))
        stale = ('mesh.csv','mesh.pdf','iso_factors.csv','local.csv',
                 'manual_NL_M3/summary.json','manual_LIN_M7/other.csv')
        for name in stale:
            path = self.folder/name
            path.parent.mkdir(exist_ok=True)
            path.write_text('unrelated',encoding='utf-8')
        custom_run.solve(self.folder)
        with zipfile.ZipFile(self.folder/'PANEL_RESULTS.zip') as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn('manual_LIN_M7/summary.json', archive.namelist())
            self.assertIn('material.csv', archive.namelist())
            for name in stale:
                self.assertNotIn(name, archive.namelist())
                self.assertTrue((self.folder/name).is_file())


if __name__ == '__main__':
    unittest.main()
