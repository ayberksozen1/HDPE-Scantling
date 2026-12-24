"""Independent check of the clamped-panel model against thin-plate theory.

Timoshenko & Woinowsky-Krieger, Theory of Plates and Shells (1959), Table 35:
uniformly loaded rectangular plate with all edges built in,
w_max = alpha * q * b**4 / D, b the shorter side, D = E t**3 / (12 (1 - nu**2)).
The solid model includes transverse shear, so a small difference is expected
for thick plates. A 1.5% band catches load, unit, symmetry or boundary errors.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine

ALPHA = {1.0: 0.00126, 1.2: 0.00172, 1.5: 0.00220}


class Kirchhoff(unittest.TestCase):
    def test_linear_centre_deflection_matches_plate_theory(self):
        E, nu, p, t = 950., .45, 10., 10.
        with tempfile.TemporaryDirectory() as tmp:
            for s, ratio in ((600, 1.0), (500, 1.2), (400, 1.5)):
                info = engine.compute(s, t, p, 3, 'LIN', 1, Path(tmp) / str(s))
                D = E * t**3 / (12 * (1 - nu**2))
                plate = ALPHA[ratio] * p * 1e-3 * s**4 / D
                self.assertLess(abs(info['w_mid_mm'] / plate - 1), .015, (s, info['w_mid_mm'], plate))


if __name__ == '__main__':
    unittest.main()
