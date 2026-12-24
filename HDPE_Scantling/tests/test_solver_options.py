"""Numerical checks for user-selected properties and the full-panel M7 input."""
from contextlib import redirect_stdout
import csv
import io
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
import mesh_info
import numpy as np


class InputChecks(unittest.TestCase):
    def test_domain_and_old_input_defaults(self):
        for lh in (6, 9.5, 24):
            c = custom_run.check(dict(vessel_m=lh))
            self.assertEqual(c['material'], engine.MATERIAL_DEFAULTS)
            self.assertEqual([x['level'] for x in c['meshes']], [2,3,4])
        for lh in (None, '', 5.99, 24.01, float('nan'), False, -1):
            with self.subTest(lh=lh), self.assertRaises(ValueError):
                custom_run.check(dict(pressure_mode='manual', vessel_m=lh))
        base = custom_run.check(dict(pressure_mode='all'))
        modified = custom_run.check(dict(pressure_mode='all', fem_E_mpa=500.,
            fem_nu=.33, fem_qlv_scale=1.2, fem_yield_mpa=18.))
        for key in ('rules','inputs','loads','iso_cross','settings'):
            self.assertEqual(base[key], modified[key])
        self.assertNotEqual(base['material'], modified['material'])

    def test_domain_of_material_parameters(self):
        for key in ('fem_E_mpa','fem_yield_mpa','fem_qlv_scale','fem_nu'):
            for value in (None, -1, True, 1j, 'abc', np.nan, np.inf, {}):
                with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                    custom_run.check({key:value})
            if key != 'fem_nu':
                with self.assertRaises(ValueError):
                    custom_run.check({key:0.})
        for nu in (0, .49):
            self.assertEqual(custom_run.check(dict(fem_nu=nu))['material']['fem_nu'],nu)
        with self.assertRaises(ValueError):
            custom_run.check(dict(fem_nu=.491))

    def test_full_dimensions_and_conservative_budget(self):
        for nx,ny,nz in ((8,8,2),(96,24,4),(48,48,4),(24,48,8)):
            cfg = custom_run.check(dict(level=7,mesh_nx=nx,mesh_ny=ny,mesh_nz=nz))
            grid = cfg['meshes'][-1]
            self.assertEqual(grid['level'],7)
            self.assertEqual([grid[x] for x in ('nx','ny','nz')],[nx//2, ny//2, nz])
            self.assertEqual(grid['full_elements'], nx*ny*nz)
            self.assertLessEqual(grid['full_elements'], 9216)
        for xyz in ((8,6,2),(6,8,2),(8,8,1),(98,8,2),(8,50,2),(8,8,10),
                    (9,8,2),(8,9,2),(8,8,3),(8,None,2),(True,8,2),(8,8,2.1),(96,26,4)):
            with self.subTest(counts=xyz), self.assertRaises(ValueError):
                custom_run.check(dict(level=7, mesh_nx=xyz[0],mesh_ny=xyz[1],mesh_nz=xyz[2]))
        a = custom_run.check(dict(level=7, mesh_study=True, mesh_nx=None))
        self.assertEqual([g['level'] for g in a['meshes']], [2,3,4])
        self.assertEqual(custom_run.check(dict(mesh_nx=7))['meshes'],a['meshes'])

    def test_non_default_nodes_and_symmetry(self):
        xyz=(16,10,6)
        mesh=engine.mesh(408.,12.,7,'NL',length=717.,custom=xyz)
        grid=mesh_info.describe(717.,408.,12.,7,custom=xyz)
        self.assertEqual((len(mesh.X),len(mesh.fid)),(grid['nodes_quarter'],grid['free_dof']))
        self.assertAlmostEqual(mesh.X[mesh.center//3][2],6.)
        self.assertEqual(tuple(mesh.n),(8,5,6))
        self.assertEqual((grid['dx_mm'],grid['dy_mm'],grid['dz_mm']),(717./16,40.8,2.))


class NumericalChecks(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)

    def case(self,model,**settings):
        return engine.compute(400.,12.,1.,7,model,3,self.folder,custom=(12,8,2),
                              material=settings)

    def test_linear_scaling_and_force_equilibrium(self):
        ref = self.case('LIN')
        soft = self.case('LIN',fem_E_mpa=475.)
        self.assertAlmostEqual(soft['w_mid_mm'],2*ref['w_mid_mm'],places=7)
        self.assertAlmostEqual(soft['max_von_mises_MPa'],ref['max_von_mises_MPa'],places=7)
        self.assertEqual(soft['fem_effective_E_mpa'],475.)
        self.assertLess(soft['max_imbalance_N'],1e-4)
        self.assertAlmostEqual(soft['force_N'],240.)
        marker = self.case('LIN',fem_yield_mpa=11.,fem_qlv_scale=3.)
        self.assertAlmostEqual(ref['w_mid_mm'],marker['w_mid_mm'],places=9)
        self.assertAlmostEqual(2*ref['peak_vm_over_yield'],marker['peak_vm_over_yield'])
        self.assertGreater(self.case('LIN',fem_nu=.3)['w_mid_mm'],ref['w_mid_mm'])

    def test_nonlinear_constitutive_properties(self):
        for name,key in (('NL','fem_E_mpa'),('QLV','fem_qlv_scale')):
            ref=self.case(name)
            soft=self.case(name,**{key:ref[key]/2})
            self.assertAlmostEqual(soft['fem_effective_E_mpa'],ref['fem_effective_E_mpa']/2)
            self.assertGreater(soft['w_mid_mm'],ref['w_mid_mm']*1.9)
            self.assertLess(soft['max_imbalance_N'],1e-4)
            self.assertGreater(self.case(name,fem_nu=.3)['w_mid_mm'],ref['w_mid_mm'])
            unused = self.case(name,**({'fem_E_mpa':400.} if name=='QLV' else {'fem_qlv_scale':3.}))
            self.assertAlmostEqual(ref['w_mid_mm'],unused['w_mid_mm'],places=9)

    def test_relaxation_shape_is_invariant_and_state_is_local(self):
        base,other=engine.law.Material(),engine.law.Material(scale=1.2)
        rng=np.random.default_rng(42)
        state=(rng.normal(size=(5,9)),rng.normal(size=(5,3,9)))
        for dt in (0.,5.,3600.):
            a,x=base.prior(state,dt)
            b,y=other.prior(state,dt)
            self.assertAlmostEqual(1.2*a,b)
            np.testing.assert_allclose(1.2*x,y)
            for u,v in zip(base.factors(dt)[1:],other.factors(dt)[1:]):
                np.testing.assert_array_equal(u,v)
        np.testing.assert_array_equal(engine.law.cs,base.cs)
        np.testing.assert_array_equal(base.cs,engine.law.Material().cs)

    def test_zip_contains_settings_and_solved_custom_mesh(self):
        source=dict(custom_run.DEFAULTS,model='LIN',level=7,mesh_nx=12,mesh_ny=8,mesh_nz=2,
                    fem_E_mpa=735.,fem_nu=.4,fem_yield_mpa=17.)
        custom_run.writej(self.folder/'input.json',source)
        with redirect_stdout(io.StringIO()):
            result=custom_run.solve(self.folder)
        case=result['sets'][0]
        self.assertEqual(case['id'],'manual_LIN_M7')
        self.assertEqual(case['full_elements'],12*8*2)
        self.assertEqual(case['fem_effective_E_mpa'],735.)
        self.assertAlmostEqual(case['peak_vm_over_yield'],case['max_von_mises_MPa']/17.)
        with zipfile.ZipFile(self.folder/'PANEL_RESULTS.zip') as archive:
            self.assertIsNone(archive.testzip())
            def rows(name):
                return list(csv.DictReader(io.StringIO(archive.read(name).decode('utf-8-sig'))))
            self.assertEqual(json.loads(archive.read('result.json')),result)
            self.assertIn('manual_LIN_M7/field_maps.json',archive.namelist())
            self.assertEqual(float(rows('material.csv')[0]['fem_E_mpa']),735.)
            grids = [row for row in rows('mesh_parameters.csv') if row['solved']=='True']
            self.assertEqual(len(grids),1)
            self.assertEqual(tuple(int(grids[0][x]) for x in ('nx_full','ny_full','nz_full')),(12,8,2))
            self.assertIn('whole-hull',archive.read('NOTICE.txt').decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
