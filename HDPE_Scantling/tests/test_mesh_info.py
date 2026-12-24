"""Cross-check interactive grid descriptions against real finite-element meshes."""
import itertools
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
from mesh_info import describe
import numpy as np


class MeshInfoTests(unittest.TestCase):
    def assert_mesh_matches(self, length, width, thickness, level):
        info = describe(length, width, thickness, level)
        self.assertEqual(info, json.loads(json.dumps(info, allow_nan=False)))
        body = engine.mesh(width, thickness, level, 'LIN', length=length)
        np.testing.assert_array_equal(body.n, [info[k] for k in ('nx', 'ny', 'nz')])
        self.assertEqual(body.con.shape, (info['quarter_elements'], info['nodes_per_element']))
        self.assertEqual(len(body.X), info['nodes_quarter'])
        self.assertEqual(len(body.fid), info['free_dof'])
        self.assertEqual(int(body.fixed.sum()), info['constrained_dof'])
        self.assertEqual(body.ng, info['integration_points_per_element'])
        self.assertEqual((info['element_type'], body.ng, body.con.shape[1]), ('C3D20R', 8, 20))

        # Build the entire reflected geometry from the quarter's physical node
        # coordinates, merging duplicates at x=0 and y=0.
        signs = [(x, y, 1) for x, y in itertools.product([-1, 1], repeat=2)]
        full = np.unique(np.vstack([body.X * s for s in signs]), axis=0)
        self.assertEqual(len(full), info['nodes_full'])
        self.assertLess(info['nodes_full'], 4 * len(body.X))
        np.testing.assert_allclose(np.ptp(full, axis=0), [length, width, thickness])
        self.assertEqual(info['full_elements'], len(signs) * len(body.con))
        sizes = np.ptp(body.X[body.con], axis=1)
        np.testing.assert_allclose(sizes, np.broadcast_to(
            [info[k] for k in ('dx_mm', 'dy_mm', 'dz_mm')], sizes.shape))
        self.assertAlmostEqual(info['element_ratio'], sizes.max() / sizes.min())
        np.testing.assert_allclose(sizes[0] * np.array(
            [info[k] for k in ('nx_full', 'ny_full', 'nz_full')]), [length, width, thickness])

    def test_interactive_levels(self):
        for level in (2, 3, 4):
            with self.subTest(level=level):
                self.assert_mesh_matches(600., 400., 12., level)

    def test_square_and_slender(self):
        for dims in [(400., 400., 9.5), (1333.75, 414.5, 15.)]:
            with self.subTest(dims=dims):
                self.assert_mesh_matches(*dims, 2)

    def test_saved_solution(self):
        root = Path(__file__).resolve().parents[1]
        stored = json.loads((root / 'example' / 'result.json').read_text('utf-8'))['sets'][0]
        info = describe(stored['length_mm'], stored['spacing_mm'], stored['t_mm'], stored['mesh'])
        for key in ('nx', 'ny', 'nz', 'nodes_quarter', 'quarter_elements', 'full_elements', 'free_dof'):
            self.assertEqual(stored[key], info[key])
        self.assertEqual(stored['mesh_warning'], info['warning'])
        self.assertEqual(stored['element_dimension_ratio'], info['element_ratio'])

    def test_warnings_and_invalid_input(self):
        self.assertEqual(describe(600, 400, 12, 3)['warning'], '')
        self.assertIn('aspect ratio', describe(2100, 400, 10, 4)['warning'])
        self.assertIn('dimension ratio', describe(600, 400, 1, 2)['warning'])
        self.assertIn('Thickness', describe(600, 400, 400, 2)['warning'])
        for args in [(200, 400, 12, 3), (600, 400, 0, 3), (600, 400, np.nan, 3),
                     (600, 400, 12, True), (600, 400, 12, 7), (600, 400, 1e-323, 2)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                describe(*args)


if __name__ == '__main__':
    unittest.main()
