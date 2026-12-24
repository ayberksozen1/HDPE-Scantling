"""Independent checks of the interactive monohull service and area selectors."""
import json
from math import sqrt
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import class_pressure as cp


def load(only=None, **overrides):
    # T and speed keep the two RINA midship sea parameters between their caps.
    data = dict(vessel_m=12., lwl_m=9., speed_kn=8., zone='bottom',
                draft_m=1., bwl_m=2.5, z_bottom_m=.1, z0_m=.1, z_side_m=.5)
    return cp.calculate({**data, **overrides}, only=only)


class MonohullProfiles(unittest.TestCase):
    def test_defaults_remain_moderate_and_coastal(self):
        old = load()
        self.assertEqual(old, load(rina_navigation='moderate', rina_notation='nav30',
                                   rina_category='C', rina_service='workboat',
                                   bv_navigation='coastal', bv_service='general'))
        self.assertEqual(old['flags'], 'OK')
        self.assertAlmostEqual(old['RINA_aCG_g'], .8)
        self.assertEqual(old['BV_navigation_n'], .8)

    def test_each_notation_category_combination(self):
        table = dict(unrestricted='A', nav150='A', nav60='AB', nav30='ABC', nav3='ABCD')
        self.assertEqual(set(cp.RINA_NOTATION), set(table))
        for notation, allowed in table.items():
            for category in 'ABCD':
                kwargs = dict(rina_notation=notation, rina_category=category)
                with self.subTest(**kwargs):
                    if category in allowed:
                        result = load(**kwargs)
                        self.assertEqual(result['RINA_notation'], notation)
                        self.assertEqual(result['RINA_category'], category)
                        self.assertEqual(result['RINA_p_kPa'], load()['RINA_p_kPa'])
                    else:
                        with self.assertRaisesRegex(ValueError, 'design category'):
                            load(**kwargs)

    def test_service_cannot_silently_reduce_hdpe_basis(self):
        self.assertEqual(set(cp.RINA_SERVICE), {
            'workboat', 'aquaculture', 'ctv', 'dsv', 'multicat', 'patrol', 'pilot',
            'sgsv', 'small_tug', 'taxi', 'wsv', 'rescue'})
        for service in set(cp.RINA_SERVICE) - {'rescue'}:
            with self.subTest(service=service):
                actual = load(rina_service=service)
                self.assertEqual(actual['RINA_service'], service)
                self.assertEqual(actual['RINA_service_effective'], 'pilot')
                self.assertEqual(actual['RINA_service_S'], .30)
                self.assertEqual(actual['RINA_p_kPa'], load()['RINA_p_kPa'])
                if service not in ('workboat', 'pilot'):
                    self.assertIn('RINA_HDPE_PILOT_BASIS', actual['flags'])

    def test_small_tug_intersection(self):
        for notation, category in [('nav30', 'C'), ('nav3', 'C'), ('nav3', 'D')]:
            result = load(rina_service='small_tug', rina_category=category,
                          rina_notation=notation)
            self.assertIn('RINA_SMALL_TUG_REVIEW', result['flags'])
        for notation, category in [('nav60', 'B'), ('nav150', 'A'), ('nav3', 'B')]:
            with self.assertRaisesRegex(ValueError, 'small tug'):
                load(rina_service='small_tug', rina_category=category, rina_notation=notation)

    def test_restricted_open_sea_is_a_flagged_sensitivity_only(self):
        result = load(rina_navigation='restricted', rina_category='B',
                      rina_service='taxi', rina_acg_g=.75)
        self.assertEqual(result['RINA_service_S'], .4)
        self.assertAlmostEqual(result['RINA_aCG_g'], .4 * 8 / sqrt(9))
        self.assertAlmostEqual(result['RINA_S_mid_m'], 1.92)
        self.assertAlmostEqual(result['RINA_p_kPa'], 10 * (.9 + .775 * 1.92))
        self.assertGreater(result['RINA_p_kPa'], load()['RINA_p_kPa'])
        self.assertIn('RINA_RESEARCH_ONLY', result['flags'])
        self.assertIn('RINA_ACG_RAISED', result['flags'])

    def test_no_automatic_or_borrowed_factor(self):
        for kwargs in (dict(rina_navigation='smooth', rina_service='taxi'),
                       dict(rina_navigation='open', rina_category='A'),
                       dict(rina_service='rescue'),
                       dict(rina_service='rescue', rina_navigation='restricted')):
            with self.subTest(**kwargs):
                with self.assertRaisesRegex(ValueError, 'No automatic'):
                    load(**kwargs)
                data = load(rina_acg_g=.87, **kwargs)
                self.assertEqual(data['RINA_aCG_g'], .87)
                self.assertIsNone(data['RINA_aCG_min_g'])
                self.assertIsNone(data['RINA_service_S'])
                self.assertIn('RINA_ACG_USER_ONLY', data['flags'])
                self.assertIn('RINA_RESEARCH_ONLY', data['flags'])
                json.dumps(data, allow_nan=False)

    def test_launch_override_uses_mean_length_and_cap(self):
        for nav in cp.NAVIGATION:
            with self.subTest(nav=nav):
                launch = load(bv_service='launch', bv_navigation=nav)
                self.assertEqual(launch['BV_navigation_n'], .65)
                self.assertEqual(launch['BV_p_kPa'], load(bv_navigation='sheltered')['BV_p_kPa'])
                sea = load(bv_service='seagoing_launch', bv_navigation=nav)
                self.assertAlmostEqual(sea['BV_navigation_n'], .65 + .008 * 10.5)
                self.assertIn('BV_SERVICE_OVERRIDES_NAVIGATION', sea['flags'])
                large = load(bv_service='seagoing_launch', bv_navigation=nav,
                             vessel_m=24, lwl_m=22)
                self.assertEqual(large['BV_navigation_n'], .8)

    def test_non_cargo_services_keep_general_table(self):
        for service in set(cp.BV_SERVICE) - {'launch', 'seagoing_launch'}:
            result = load(bv_service=service, bv_navigation='summer')
            self.assertEqual(result['BV_navigation_n'], .90)
            self.assertEqual(result['BV_service'], service)
            if service != 'general':
                self.assertIn('BV_SERVICE_REVIEW', result['flags'])

    def test_no_silent_fallback_for_invalid_choices(self):
        for key in ('rina_service', 'rina_category', 'rina_navigation', 'rina_notation',
                    'bv_service', 'bv_navigation'):
            for bad in ('', None, [], {}, True, 'cargo'):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    load(**{key: bad})
        self.assertEqual(load('rina', bv_service='wrong'), load('rina'))
        self.assertEqual(load('bv', rina_navigation='open'), load('bv'))


if __name__ == '__main__':
    unittest.main()
