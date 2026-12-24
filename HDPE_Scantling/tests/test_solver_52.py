"""Numerical range and reconstruction tests on a non-square, odd quarter mesh."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import fieldexport
import numpy as np


class OddGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.meta = engine.compute(401.5, 12.1, 14.1, 7, 'NL', 5, cls.root,
                                  length=831.7, custom=(14, 10, 2))
        with np.load(cls.root/'field.npz', allow_pickle=False) as archive:
            cls.data = dict(archive)
        maps = fieldexport._maps(cls.data, cls.meta)
        fieldexport._csv(cls.root, maps)
        fieldexport._vtk(cls.root, cls.data)

    def test_csv_signed_shear_at_every_off_axis_coordinate(self):
        d = self.data
        csv = np.genfromtxt(self.root/'fields_gauss.csv', names=True, delimiter=',')
        ix = np.abs(np.abs(csv['x_mm'][:,None])-d['x_gp']).argmin(axis=1)
        iy = np.abs(np.abs(csv['y_mm'][:,None])-d['y_gp']).argmin(axis=1)
        ids = d['gp_order'][ix,iy,-1]
        np.testing.assert_allclose(np.abs(csv['x_mm']), d['gp'][ids,0])
        np.testing.assert_allclose(np.abs(csv['y_mm']), d['gp'][ids,1])
        reference = d['sigma'][ids,0,1] * np.sign(csv['x_mm']*csv['y_mm'])
        self.assertGreater(np.max(abs(reference)), 1e-4)
        np.testing.assert_allclose(csv['txy_MPa'], reference, rtol=1e-10)
        np.testing.assert_allclose(csv['sxx_MPa'], d['sigma'][ids,0,0], rtol=1e-10)

    def test_vtk_tensor_signs_using_physical_cell_positions(self):
        d = self.data
        blob = (self.root/'panel_fields.vtk').read_bytes()
        n = self.meta['quarter_elements']*4
        def read(marker, dtype, shape):
            tail = blob.split(marker,1)[1]
            return np.frombuffer(tail, dtype=dtype, count=np.prod(shape)).reshape(shape)
        nodes = int(blob.split(b'POINTS ')[1].split()[0])
        x = read(f'POINTS {nodes} double\n'.encode(), '>f8', (nodes,3))
        conn = read(f'CELLS {n} {21*n}\n'.encode(), '>i4', (n,21))[:,1:]
        means = x[conn[:,:8]].mean(axis=1)
        sigma = read(b'TENSORS mean_sigma_MPa double\n', '>f8', (n,3,3))
        # Locate the source quarter cell geometrically, independent of file order.
        base = d['X'][d['conn']].mean(axis=1)
        idx = np.linalg.norm(np.abs(means[:,None])-base,axis=2).argmin(axis=1)
        np.testing.assert_allclose(abs(means), base[idx], atol=1e-10)
        ref = d['sigma'].reshape(-1,8,3,3).mean(axis=1)[idx]
        for i,j in [(0,1),(0,2),(1,2)]:
            self.assertGreater(np.max(abs(ref[:,i,j])),1.e-6)
            ref[:,i,j] *= np.sign(means[:,i]*means[:,j])
            ref[:,j,i] *= np.sign(means[:,i]*means[:,j])
        np.testing.assert_allclose(sigma, ref, rtol=1.e-10, atol=1.e-13)

    def test_vtk_rejects_bad_element_mapping_and_hidden_stress_errors(self):
        for key in ('conn','sigma'):
            with self.subTest(key=key):
                bad = self.data[key].copy()
                if key == 'conn':
                    bad[[0,-1]] = bad[[-1,0]]
                else:
                    bad[0,1,2] = np.nan
                with self.assertRaises(ValueError):
                    fieldexport._vtk(self.root, {**self.data, key:bad})


class RangeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_reject_imbalance_exceeding_tiny_load(self):
        for kind in ('QLV','NL'):
            with self.subTest(kind=kind), self.assertRaises(ArithmeticError):
                engine.compute(400.,12.,1.e-14,7,kind,4,self.root,custom=(14,10,2))
            self.assertFalse((self.root/'summary.json').exists())

    def test_finite_input_overflow(self):
        for material in [dict(fem_E_mpa=1.e308), dict(fem_qlv_scale=1.e305)]:
            with self.subTest(material=material), self.assertRaisesRegex(ValueError,'stiffness'):
                engine.material_values(material)
        with self.assertRaisesRegex(ValueError,'force'):
            engine.compute(400.,12.,1.e305,1,'LIN',1,self.root)
        with self.assertRaisesRegex(ValueError,'yield stress'):
            engine.compute(400.,12.,14.,1,'LIN',1,self.root,material={'fem_yield_mpa':1.e-320})

    def test_high_linear_response_is_flagged_while_retaining_solution(self):
        row = engine.compute(400.,12.,500.,1,'LIN',1,self.root)
        self.assertGreater(row['w_mid_mm'], row['t_mm'])
        self.assertIn('large-displacement', row['mesh_warning'])


if __name__ == '__main__':
    unittest.main()
