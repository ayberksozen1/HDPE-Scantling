"""Numerical and scope checks for the ISO reference load. No external files required."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import iso_pressure as iso

CASE = dict(length_mm=600, width_mm=400, vessel_m=9., lwl_m=9., station_ratio=.5,
            speed_kn=20., zone='bottom', iso_mass_kg=3500., iso_chine_m=2.2,
            iso_beta_deg=18., iso_category='B', iso_duty='standard',
            iso_tc_m=.5, iso_zc_m=0., iso_zq_m=.25)


def result(**changes):
    return iso.calculate({**CASE, **changes})


def details(**changes):
    return result(**changes)['details']


class ISOPlatingTests(unittest.TestCase):
    def test_annex_j_profiles(self):
        for cat in 'ABCD':
            base=result(iso_category=cat)['pressure_kpa']
            self.assertEqual(result(iso_category=cat,iso_duty="charter")['pressure_kpa'],base)
            if cat in 'CD':
                self.assertEqual(result(iso_category=cat,iso_duty="light")['pressure_kpa'],base)
            else:
                with self.assertRaises(ValueError):
                    result(iso_category=cat,iso_duty="light")
        for duty in ('standard','light','charter'):
            with self.assertRaises(ValueError):
                result(iso_category='C',iso_duty=duty,speed_kn=51)

    def test_worked_case(self):
        # Independent decimal evaluation of the example in ISO_PRESSURE.md.
        d = details()
        expected = dict(ISO_kDC=.8, ISO_area_m2=.24, ISO_kDYN1=2.792957074285714,
                        ISO_kL_D=.8995, ISO_kL_P=.8995, ISO_kR_D=1.38,
                        ISO_kAR_D=.7201549008720618, ISO_kAR_P=.5218513774435230,
                        ISO_PBMD_base_kPa=55.46122191504469, ISO_PBMP_base_kPa=61.83504357009344,
                        ISO_PBMD_kPa=28.74130668643196, ISO_PBMP_kPa=29.02569804386951,
                        ISO_p_kPa=29.02569804386951, ISO_ZSDT_m=.9291)
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertAlmostEqual(d[key], value, places=11)
        self.assertIsNone(d['ISO_kDYN2'])
        self.assertIsNone(d['ISO_PSMD_kPa'])
        self.assertEqual(d['ISO_governing'], 'planing')
        s = details(zone='side')
        self.assertAlmostEqual(s['ISO_PSMD_kPa'], 19.118142506512335)
        self.assertAlmostEqual(s['ISO_PSMP_raw_kPa'], 5.918476608713737)
        self.assertAlmostEqual(s['ISO_PSMP_kPa'], 6.48)
        self.assertEqual(s['ISO_governing'], 'displacement')
        self.assertEqual(s['ISO_p_kPa'], s['ISO_PSMD_kPa'])

    def test_side_mode_selection(self):
        for cat in 'ABCD':
            d = details(zone='side', iso_category=cat, speed_kn=30)
            self.assertGreater(d['ISO_PBMP_kPa'], d['ISO_PBMD_kPa'])
            self.assertLess(d['ISO_PSMP_kPa'], d['ISO_PSMD_kPa'])
            self.assertEqual(d['ISO_governing'], 'displacement' if cat in 'AB' else 'planing')
        d = details(zone='side', iso_category='C', speed_kn=15)
        self.assertEqual(d['ISO_governing'], 'displacement')
        tied = details(zone='side', iso_category='C', iso_tc_m=3.)
        self.assertEqual(tied['ISO_PBMP_kPa'], tied['ISO_PBMD_kPa'])
        self.assertEqual(tied['ISO_p_kPa'], max(tied['ISO_PSMD_kPa'], tied['ISO_PSMP_kPa']))

    def test_heavy_planing_side_with_submerged_chine(self):
        # Independent decimal evaluation with a 0.350/1.00025 height fraction.
        d = details(vessel_m=10, lwl_m=10, speed_kn=45, zone='side', iso_mass_kg=12000,
                    iso_duty='heavy', iso_zc_m=-.1, iso_chine_m=2.8,
                    iso_category='A', station_ratio=.25)
        self.assertAlmostEqual(d['ISO_kDYN'], 5.97639168)
        self.assertAlmostEqual(d['ISO_kL_P'], .8799203552)
        self.assertAlmostEqual(d['ISO_kAR_P'], .6277891627511612)
        self.assertAlmostEqual(d['ISO_PBMP_base_kPa'], 298.98821485714286)
        self.assertAlmostEqual(d['ISO_p_kPa'], 30.491585533886277)
        self.assertEqual(d['ISO_governing'], 'planing')

    def test_threshold_distinguishes_craft_and_mode(self):
        low = result(speed_kn=14.999, iso_category='D')
        self.assertEqual(low['details']['ISO_craft'], 'displacement')
        self.assertEqual(low['details']['ISO_governing'], 'planing')
        self.assertIn('extrapolation', ' '.join(low['warnings']))
        self.assertIn('governs', ' '.join(low['warnings']))
        side = details(zone='side', speed_kn=14.999, iso_category='D')
        self.assertEqual(side['ISO_governing'], 'displacement')
        boundary = details(zone='side', speed_kn=15., iso_category='D')
        self.assertEqual(boundary['ISO_craft'], 'planing')
        self.assertEqual(boundary['ISO_governing'], 'planing')

    def test_load_limits(self):
        d = details(speed_kn=21)
        self.assertGreater(d['ISO_kDYN1'], 3.)
        self.assertEqual(d['ISO_kDYN'], 3.)
        d = details(speed_kn=30)
        self.assertAlmostEqual(d['ISO_kDYN'], 3.746275322421517)
        self.assertEqual(d['ISO_kDYN'], d['ISO_kDYN2'])
        heavy = details(speed_kn=30, iso_duty='heavy')
        self.assertAlmostEqual(heavy['ISO_kDYN'], 6.28415341714286)
        self.assertIsNone(heavy['ISO_kDYN2'])
        self.assertEqual(details(speed_kn=50)['ISO_kDYN'], 6.)
        for station in (0., .6, 1.):
            heavy = details(speed_kn=55, iso_duty='heavy', station_ratio=station)
            self.assertEqual(heavy['ISO_kDYN'], 8.)
            self.assertEqual(heavy['ISO_kL_P'], 1.)
        self.assertEqual(details(iso_beta_deg=0)['ISO_kDYN'], details(iso_beta_deg=10)['ISO_kDYN'])
        self.assertEqual(details(iso_beta_deg=32)['ISO_kDYN'], details(iso_beta_deg=30)['ISO_kDYN'])

    def test_height_and_station(self):
        # Signed ZC below the waterline shifts only the planing interpolation.
        d = details(zone='side', iso_zc_m=-.15)
        self.assertAlmostEqual(d['ISO_side_fraction_P'], .4 / 1.0791)
        self.assertAlmostEqual(d['ISO_side_fraction_D'], .25 / .9291)
        at_deck = details(zone='side', iso_zc_m=-.15, iso_zq_m=d['ISO_ZSDT_m'])
        self.assertEqual(at_deck['ISO_side_fraction_P'], 1.)
        self.assertEqual(at_deck['ISO_side_fraction_D'], 1.)
        at_chine = details(zone='side', iso_zc_m=.15, iso_zq_m=.15)
        self.assertEqual(at_chine['ISO_side_fraction_P'], 0.)
        aft = details(lwl_m=8., station_ratio=0)
        self.assertAlmostEqual(aft['ISO_kL_D'], .399)
        self.assertAlmostEqual(aft['ISO_ZSDT_m'], .6858)
        self.assertEqual(details(station_ratio=1)['ISO_kL_D'], 1.)

    def test_plating_area_and_floors(self):
        self.assertEqual(details(), details(length_mm=400, width_mm=600, thickness_mm=40))
        self.assertEqual(details(), details(iso_zc_m=None, iso_zq_m=None, draft_m=.7))
        small = details(width_mm=50, length_mm=100)
        self.assertEqual(small['ISO_kAR_P'], 1.)
        self.assertEqual(small['ISO_kAR_D'], 1.)
        self.assertEqual(details(iso_tc_m=3.2)['ISO_p_kPa'], 32.)
        base = dict(vessel_m=6, lwl_m=6, iso_mass_kg=700, station_ratio=0,
                    iso_category='D', speed_kn=10, length_mm=1800, width_mm=1000)
        self.assertEqual(details(**base)['ISO_p_kPa'], 7.)
        self.assertAlmostEqual(details(**base, zone='side', iso_zq_m=.4)['ISO_p_kPa'],
                               5.6 - .6 * .4 / .5716)
        deck = details(**base)['ISO_ZSDT_m']
        self.assertEqual(details(**base, zone='side', iso_zq_m=deck)['ISO_p_kPa'], 5.)

    def test_scope_and_serialization(self):
        for length in (5.99, 6, 9, 12, 15, 18, 24):
            for v in (15, 20, 30, 40):
                for zone in ('side', 'bottom'):
                    r = result(vessel_m=length, lwl_m=length, speed_kn=v, zone=zone)
                    json.dumps(r, allow_nan=False)
                    self.assertGreater(r['pressure_kpa'], 0.)
                    self.assertEqual(r['pressure_kpa'], r['details']['ISO_p_kPa'])
                    self.assertEqual('outside' in ' '.join(r['warnings']), length >= 6)
        self.assertEqual(result(lwl_m=None)['pressure_kpa'], result()['pressure_kpa'])
        self.assertIn('blank', ' '.join(result(lwl_m=None)['warnings']))

    def test_invalid_inputs(self):
        for key, value in (('speed_kn', 50.1), ('speed_kn', 0), ('station_ratio', 1.1),
                           ('station_ratio', -.1), ('iso_duty', 'light'), ('zone', 'deck'),
                           ('iso_category', 'E'), ('iso_category', []), ('iso_chine_m', 0),
                           ('length_mm', -2), ('width_mm', 0), ('iso_tc_m', -1),
                           ('iso_beta_deg', -1), ('iso_beta_deg', 90), ('iso_mass_kg', True),
                           ('iso_mass_kg', float('nan')), ('iso_mass_kg', float('inf')),
                           ('lwl_m', 10), ('vessel_m', 25), ('lwl_m', 0)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                result(**{key: value})
        for q, c in ((-.1, -.2), (.3, .4), (.3, -.51), (.93, 0), (.9291, .9291)):
            with self.subTest(q=q, c=c), self.assertRaises(ValueError):
                result(zone='side', iso_zq_m=q, iso_zc_m=c)
        with self.assertRaises(ValueError):
            result(iso_duty='heavy', iso_category='D')


if __name__ == '__main__':
    unittest.main()
