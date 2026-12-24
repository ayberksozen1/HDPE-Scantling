"""Temperature law, edge-support option and the sensitivity tables."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine


class Temperature(unittest.TestCase):
    def test_reference_temperature_is_exactly_neutral(self):
        self.assertEqual(engine.temperature_factor(23.), 1.)
        self.assertEqual(engine.yield_factor(23.), 1.)

    def test_factor_follows_yan_constants(self):
        # Yan et al. (2025) Eq. (7), PE100: exp(-C T/Tg), C = 3.213, Tg = 153 K.
        expected = math.exp(-3.213 * (333.15 - 296.15) / 153.)
        self.assertAlmostEqual(engine.temperature_factor(60.), expected, places=12)

    def test_factor_against_independent_tensile_moduli(self):
        # Shahin et al. (2020) Table 1 averages, 10 mm/min.
        shahin = {23: 1002., 40: 746., 60: 490., 80: 268.}
        for T, E in shahin.items():
            self.assertLess(abs(engine.temperature_factor(T) - E / shahin[23]), .05, T)

    def test_yield_line(self):
        # Least-squares line through the Table 1 averages of Shahin et al. (2020); the paper's Eq. (1) is 30.689 - 0.2539 T.
        shahin_yield = {23: 25.1, 40: 20.4, 60: 14.7, 80: 10.8}
        a, b = engine.SHAHIN_YIELD
        self.assertLess(abs(a - 30.689), .06)
        self.assertLess(abs(b + .2539), .001)
        for T, sy in shahin_yield.items():
            self.assertLess(abs(engine.yield_factor(T) - sy / 25.1), .05, T)

    def test_range_is_enforced(self):
        for bad in (-5., 85., float('nan'), True, '40'):
            with self.assertRaises(ValueError):
                engine.material_values(dict(fem_temp_c=bad))
        with self.assertRaises(ValueError):
            engine.material_values(dict(fem_support='pinned'))

    def test_linear_deflection_scales_with_inverse_factor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = engine.compute(400, 10, 10, 2, 'LIN', 1, Path(tmp) / 'a')
            same = engine.compute(400, 10, 10, 2, 'LIN', 1, Path(tmp) / 'b',
                                  material=dict(fem_temp_c=23., fem_support='clamped'))
            hot = engine.compute(400, 10, 10, 2, 'LIN', 1, Path(tmp) / 'c', material=dict(fem_temp_c=60.))
        self.assertEqual(base['w_mid_mm'], same['w_mid_mm'])
        # Equal to 1/f(T) up to the solver's own residual tolerance.
        self.assertLess(abs(hot['w_mid_mm'] / base['w_mid_mm'] * engine.temperature_factor(60.) - 1), 1e-7)
        self.assertAlmostEqual(hot['fem_yield_at_T_mpa'], 22 * engine.yield_factor(60.), places=12)


class Support(unittest.TestCase):
    def test_simply_supported_plate_theory(self):
        # Timoshenko & Woinowsky-Krieger (1959) Table 8, b/a = 1.5: alpha = 0.00772.
        E, nu, p, t, s = 950., .45, 10., 10., 400
        with tempfile.TemporaryDirectory() as tmp:
            info = engine.compute(s, t, p, 3, 'LIN', 1, Path(tmp) / 'ss', material=dict(fem_support='simple'))
        D = E * t**3 / (12 * (1 - nu**2))
        plate = .00772 * p * 1e-3 * s**4 / D
        self.assertLess(abs(info['w_mid_mm'] / plate - 1), .02)
        self.assertEqual(info['fem_support'], 'simple')

    def test_levy_large_deflection_point(self):
        # Levy & Greenman (1942) NACA TN-853 Table 6: P = 53.2 gives w/h = 0.864 (nu = 0.316).
        E, nu, a, h = 950., .316, 400., 4.
        p = 53.2 * E * h**4 / a**4 * 1000.
        with tempfile.TemporaryDirectory() as tmp:
            info = engine.compute(a, h, p, 3, 'NL', 10, Path(tmp) / 'levy', material=dict(fem_E_mpa=E, fem_nu=nu))
        self.assertLess(abs(info['w_mid_mm'] / h / .864 - 1), .025)


class SensitivityTables(unittest.TestCase):
    def test_ratios_and_summary(self):
        import sensitivity
        rows = []
        for temp, factor in ((23., 1.), (40., 1.5)):
            for support, mult in (('clamped', 1.), ('simple', 3.)):
                rows.append(dict(case_id='c1', model='NL', fem_temp_c=temp, fem_support=support,
                                 w_mid_mm=2. * factor * mult, w_over_RINA_limit=.2 * factor * mult))
        ratios, summary = sensitivity.tables(rows)
        lookup = {(q['fem_temp_c'], q['fem_support']): q for q in ratios}
        self.assertAlmostEqual(lookup[(40., 'simple')]['w_over_reference'], 4.5)
        self.assertAlmostEqual(lookup[(40., 'simple')]['w_over_clamped_same_T'], 3.)
        self.assertEqual(len(summary), 4)
        self.assertEqual(sum(q['exceed_RINA_limit'] for q in summary), 0)


if __name__ == '__main__':
    unittest.main()
