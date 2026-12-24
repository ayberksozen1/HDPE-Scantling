"""Geometry and field export checks on real, small meshes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine
import numpy as np


class GeometryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_reference_and_slender_counts(self):
        for m, n in [(2, 12), (3, 18), (4, 24)]:
            for width in (400, 500, 600):
                self.assertEqual(engine.mesh_counts(600, width, m), (n, round(n*width/600), 4))
            for ratio in (1, 1.22, 1.8, 2., 2.8, 3.92, 40., 500.):
                x, y, z = engine.mesh_counts(400*ratio, 400, m)
                self.assertLessEqual(x*y, n*n)
                self.assertGreaterEqual(y, n//2)
                self.assertLessEqual(x, 2*n)
        r = engine.compute(140., 14., 2., 1, 'LIN', 1, self.root, length=750.)
        self.assertIn('aspect ratio',r['mesh_warning'])

    def test_input_guards(self):
        for length,width in [(399.,400.),(0,200.),(600,-1),(np.nan,20),(600,np.inf)]:
            with self.assertRaises(ValueError):
                engine.compute(width,10.,14.,1,'NL',5,self.root,length=length)
        for setting in [(-1,14,1,'NL',5),(10,0,1,'QLV',5),(10,2,7,'NL',1),
                        (10,2,3,'bad',5),(10,2,1,'NL',0)]:
            with self.assertRaises(ValueError):
                engine.compute(400.,*setting,self.root)

    def test_custom_field(self):
        L, s, h, p = 756.9, 425.3, 10.080059098016706, 14.
        a = engine.compute(s,h,p,1,'NL',5,self.root,length=L)
        self.assertAlmostEqual(a['force_N'], L*s*p/1000., places=9)
        self.assertLess(a['max_imbalance_N'],.01)
        self.assertTrue(a['w_mid_mm']>0)
        nx,ny,nz = a['nx'],a['ny'],a['nz']
        with np.load(self.root/'field.npz',allow_pickle=False) as d:
            ii=d['mid_ids']
            self.assertEqual(ii.shape,(2*nx+1,2*ny+1))
            self.assertEqual((ii<0).sum(),nx*ny)
            self.assertTrue((ii[1::2,1::2]==-1).all())
            np.testing.assert_array_equal(d['mid'],ii[::2,::2])
            for key in ('X','U'):
                np.testing.assert_allclose(d[key+'_mid_dense'][ii>=0],d[key][ii[ii>=0]])
            xs,ys=np.meshgrid(np.linspace(0,L/2,2*nx+1),np.linspace(0,s/2,2*ny+1),indexing='ij')
            np.testing.assert_allclose(d['X_mid_dense'][:,:,0],xs)
            np.testing.assert_allclose(d['X_mid_dense'][:,:,1],ys)
            np.testing.assert_allclose(d['X_mid_dense'][:,:,2],h/2)
            np.testing.assert_allclose(d['U_mid_dense'][-1,:,:],0)
            np.testing.assert_allclose(d['U_mid_dense'][:,-1,:],0)
            self.assertAlmostEqual(-d['U_mid_dense'][0,0,2],a['w_mid_mm'],places=9)
            # Directly reconstruct each face centre using the quadratic
            # serendipity shape evaluated on the midplane of the upper half.
            N,_=engine.fem.shape([0.,0.,-1.])
            u=d['U'][d['conn'].reshape(nx,ny,nz,20)[:,:,nz//2,:]]
            np.testing.assert_allclose(d['U_mid_dense'][1::2,1::2],np.einsum('e,ijea->ija',N,u),atol=1.e-11)
            gp=d['gp'][d['gp_order']]
            np.testing.assert_allclose(gp,np.stack(np.meshgrid(d['x_gp'],d['y_gp'],d['z_gp'],indexing='ij'),axis=-1))
            for name in ('x_gp','y_gp','z_gp'):
                self.assertTrue((np.diff(d[name])>0).all())
            sigma=d['sigma']
            dev=sigma-np.trace(sigma,axis1=1,axis2=2)[:,None,None]*np.eye(3)/3.
            np.testing.assert_allclose(d['von_mises'],np.sqrt(1.5*np.sum(dev*dev,axis=(1,2))),atol=1.e-9)
            np.testing.assert_allclose(d['principal_stress'].sum(axis=1),np.trace(sigma,axis1=1,axis2=2),atol=1.e-9)
            np.testing.assert_allclose(d['principal_strain'],d['stretches']-1.)
            self.assertAlmostEqual(a['max_von_mises_MPa'],d['von_mises'].max(),places=9)
            self.assertAlmostEqual(a['final_max_r_pct'],100*d['r'].max(),places=9)

    def test_reference_fields(self):
        for kind, expected in [('LIN',7.11652919127),('NL',5.94479765558),('QLV',6.33217274630)]:
            out=self.root/kind
            a=engine.compute(400,10.080059098016706,14,1,kind,10,out)
            self.assertAlmostEqual(a['w_mid_mm'],expected,places=5)
            self.assertEqual(a['force_N'],3360.)
            self.assertEqual(a['length_mm'],600.)
            self.assertAlmostEqual(json.loads((out/'summary.json').read_text())['w_mid_mm'],expected,places=5)

    def test_geometric_scaling(self):
        # Linear similarity at fixed pressure: displacements scale with size.
        runs=[engine.compute(380.4*k,12.7*k,6.,1,'LIN',1,self.root/str(k),length=704.9*k) for k in (1.,2.)]
        self.assertAlmostEqual(runs[0]['w_mid_mm']*2,runs[1]['w_mid_mm'],places=6)
        self.assertAlmostEqual(runs[0]['max_von_mises_MPa'],runs[1]['max_von_mises_MPa'],places=6)


if __name__=='__main__':
    unittest.main()
