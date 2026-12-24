"""Small end-to-end checks for full-panel reconstruction and file exports."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import fieldexport
import numpy as np


class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.job = engine.compute(400., 10., 14., 1, "NL", 5, cls.folder, length=620.)
        cls.maps = fieldexport.export(cls.folder)

    def test_reflection(self):
        full = self.maps
        for key, field in full["fields"].items():
            with self.subTest(key=key):
                grid = full["grids"][field["grid"]]
                z = np.asarray(field["values"])
                self.assertEqual(z.shape, (len(grid["y"]), len(grid["x"])))
                self.assertTrue(np.all(np.diff(grid["x"]) > 0))
                self.assertTrue(np.all(np.diff(grid["y"]) > 0))
                np.testing.assert_allclose(z[:, ::-1], -z if key in ("ux", "txy") else z)
                np.testing.assert_allclose(z[::-1], -z if key in ("uy", "txy") else z)
        ids = full["grids"]["nodes"]
        self.assertEqual([ids["x"][0], ids["x"][-1]], [-310., 310.])
        self.assertEqual([ids["y"][0], ids["y"][-1]], [-200., 200.])
        gp = full["grids"]["gauss"]
        self.assertLess(gp["x"][-1], 310.)
        self.assertLess(gp["y"][-1], 200.)
        f = full["fields"]
        nx, ny = self.job["nx"], self.job["ny"]
        self.assertAlmostEqual(f["w"]["values"][ny][nx], self.job["w_mid_mm"])
        np.testing.assert_allclose(f["w"]["values"], -np.array(f["uz"]["values"]))
        with np.load(self.folder/"field.npz", allow_pickle=False) as d:
            top = d["sigma"][d["gp_order"][:, :, -1], 0, 1]
            np.testing.assert_allclose(np.array(f["txy"]["values"])[2*ny:, 2*nx:], top.T)

    def test_extremes(self):
        for key, stat, source in (
            ("vm", "max", "max_von_mises_MPa"), ("s1", "max", "max_principal_MPa"),
            ("s3", "min", "min_principal_MPa"), ("r", "max", "final_max_r_pct"),
            ("e1", "max", "max_principal_strain_pct"), ("e3", "min", "min_principal_strain_pct")
        ):
            self.assertAlmostEqual(self.maps["fields"][key][stat], self.job[source])
        for key in ("bx", "by"):
            z = self.maps["fields"][key]["values"]
            self.assertAlmostEqual(np.max(np.abs(z)), self.job["max_abs_" + key + "_MPa"])

    def test_saved_files(self):
        root = self.folder
        self.assertEqual(json.loads((root/"field_maps.json").read_text(encoding="utf-8")), self.maps)
        for key in ("nodes", "gauss"):
            rows = np.loadtxt(root/f"fields_{key}.csv", delimiter=",", skiprows=1)
            grid = self.maps["grids"][key]
            x, y = np.meshgrid(grid["x"], grid["y"])
            np.testing.assert_allclose(rows[:, 0], x.ravel())
            np.testing.assert_allclose(rows[:, 1], y.ravel())
        for ext, signature in (("png", b"\x89PNG"), ("pdf", b"%PDF")):
            self.assertTrue((root/("panel_maps." + ext)).read_bytes().startswith(signature))
        # The VTK grid contains unique corners and all three sets of edge nodes.
        nx, ny, nz = 2*self.job["nx"], 2*self.job["ny"], self.job["nz"]
        nn = ((nx+1)*(ny+1)*(nz+1) + nx*(ny+1)*(nz+1) +
              (nx+1)*ny*(nz+1) + (nx+1)*(ny+1)*nz)
        nc = nx*ny*nz
        vtk = (root/"panel_fields.vtk").read_bytes()
        self.assertIn(f"POINTS {nn} double\n".encode(), vtk)
        self.assertIn(f"CELLS {nc} {nc*21}\n".encode(), vtk)
        data = vtk.split(b"SCALARS peak_von_Mises_MPa double 1\nLOOKUP_TABLE default\n")[1]
        vm = np.frombuffer(data, ">f8", count=nc)
        self.assertAlmostEqual(vm.max(), self.job["max_von_mises_MPa"])


if __name__ == "__main__":
    unittest.main()
