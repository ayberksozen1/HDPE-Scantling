"""Regression cases for pressure selection, inclusive limits and sizing inputs."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bv
import class_pressure
import iso_pressure
import panel_rules
import rina


CASE = dict(length_mm=600, width_mm=400, thickness_mm=12, zone='bottom',
            pressure_mode='all', vessel_m=9, speed_kn=20, draft_m=.5,
            bwl_m=2.5, z_bottom_m=.1, z0_m=.1, z_side_m=.5)


class PressureLimits(unittest.TestCase):
    def test_explicit_iso_speed_wins_only_for_iso(self):
        data = dict(CASE, iso_speed_kn='30')
        result = iso_pressure.calculate(data)
        self.assertEqual(result['details']['ISO_speed_kn'], 30.)
        self.assertEqual(result, iso_pressure.calculate(dict(CASE, speed_kn=30)))
        self.assertEqual(result, iso_pressure.calculate(dict(data, speed_kn=None)))
        preview = panel_rules.preview(data)
        self.assertEqual(result, preview['iso'])
        self.assertEqual(preview['loads'][:2], panel_rules.preview(CASE)['loads'][:2])
        self.assertEqual(preview['details']['IRS_BKI_PF'], 66)

    def test_iso_speed_fallback_requires_a_blank(self):
        for speed in (None, ''):
            self.assertEqual(iso_pressure.calculate(dict(CASE, iso_speed_kn=speed)),
                             iso_pressure.calculate(CASE))
        for speed in (0, False, 'invalid', 51):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                iso_pressure.calculate(dict(CASE, iso_speed_kn=speed))

    def test_assumed_waterline_length_is_reported(self):
        explicit = panel_rules.preview(dict(CASE, lwl_m=9))
        self.assertNotIn('LWL was left blank', ' '.join(explicit['warnings']))
        for lwl in (None, ''):
            data = panel_rules.preview(dict(CASE, lwl_m=lwl))
            self.assertIn('LWL was left blank', ' '.join(data['warnings']))
            self.assertEqual(data['inputs']['lwl_m'], 9.)
            self.assertEqual(data['loads'], explicit['loads'])

    def test_decimal_speed_thresholds(self):
        # sqrt(6.8644) = 2.62. Binary rounding used to drop both equality cases.
        case = dict(CASE, zone='side', lwl_m=6.8644, speed_kn=13.1, iso_category='D')
        at = iso_pressure.calculate(case)['details']
        self.assertEqual(at['ISO_craft'], 'planing')
        self.assertEqual(at['ISO_p_kPa'], at['ISO_PSMP_kPa'])
        below = iso_pressure.calculate(dict(case, speed_kn=13.099999))['details']
        self.assertEqual(below['ISO_craft'], 'displacement')
        self.assertEqual(below['ISO_p_kPa'], below['ISO_PSMD_kPa'])
        self.assertNotEqual(at['ISO_p_kPa'], below['ISO_p_kPa'])
        for speed, review in ((26.199999, False), (26.2, True)):
            flags = class_pressure.calculate(dict(case, speed_kn=speed))['flags']
            self.assertEqual('BV_PLANING_REVIEW' in flags, review)

    def test_decimal_deck_limit(self):
        case = dict(CASE, zone='side', vessel_m=10, station_ratio=0, iso_zq_m=.8)
        d = iso_pressure.calculate(case)['details']
        self.assertEqual(d['ISO_side_fraction_D'], 1.)
        self.assertEqual(d['ISO_side_fraction_P'], 1.)
        for change in (dict(iso_zq_m=.800001), dict(iso_zc_m=.8)):
            with self.assertRaises(ValueError):
                iso_pressure.calculate({**case, **change})


class SizingInputs(unittest.TestCase):
    def test_impossible_magnitudes_are_input_errors(self):
        for method in (rina, bv):
            for args in ((1.e-323, 1.e-323, 1.), (1.e308, 1.e307, 1.e308),
                         (600, None, 20), (600, True, 20), (600, 400, 10**400)):
                with self.subTest(method=method.__name__, args=args), self.assertRaises(ValueError):
                    method.calculate('bottom', *args)

    def test_sizing_inputs_are_consistent(self):
        for method in (rina, bv):
            self.assertEqual(method.calculate('bottom', '600', '400', '20'),
                             method.calculate('bottom', 600, 400, 20))


if __name__ == '__main__':
    unittest.main()
