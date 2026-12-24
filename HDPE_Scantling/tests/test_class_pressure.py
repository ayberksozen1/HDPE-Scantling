"""Section pressure checks. These are regression and arithmetic tests."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import class_pressure as cp
import rules


def case(**changes):
    x = dict(vessel_m=9, speed_kn=20, zone='bottom', draft_m=.5, bwl_m=2.5,
             z_bottom_m=.10, z0_m=.10, z_side_m=.5)
    return cp.calculate({**x, **changes})


class ClassPressureTests(unittest.TestCase):
    def test_batch_unchanged(self):
        rows = [r for r in rules.generate(ROOT) if r['pair'] == 'RR']
        self.assertEqual(len(rows), 120)
        for r in rows:
            h = {k: r[k] for k in ('T_m', 'BWL_m', 'z_bottom_m', 'z0_m', 'z_side_m')}
            old = rules._loads(r['L_m'], r['speed_kn'], r['zone'], h)
            new = case(vessel_m=r['L_m'], speed_kn=r['speed_kn'], zone=r['zone'],
                       draft_m=r['T_m'], bwl_m=r['BWL_m'], z_bottom_m=r['z_bottom_m'],
                       z0_m=r['z0_m'], z_side_m=r['z_side_m'])
            json.dumps(new, allow_nan=False)
            with self.subTest(case=r['case_id']):
                self.assertEqual({k: new[k] for k in old}, old)

    def test_rina_transition_after_endpoint_floors(self):
        # At T = 0.5 and z = 0.1, the fore pressure floor controls, the mid floor does not.
        for station, expected in [(0, 14), (.50, 14), (.60, 15.5), (.70, 17), (.9, 20), (1, 20)]:
            p = case(station_ratio=station)
            self.assertAlmostEqual(p['RINA_p_kPa'], expected)
        p = case(station_ratio=.7)
        self.assertGreater(p['RINA_p_kPa'], max(p['RINA_raw_kPa'],p['RINA_floor_kPa']))
        p = case(station_ratio=.7, zone='side', z_side_m=.85)
        self.assertAlmostEqual(p['RINA_p_kPa'],15.)

    def test_block_coefficient_formulae(self):
        x = dict(station_ratio=.90, draft_m=1., speed_kn=8.)
        slender, full = case(**x, block_coefficient=.36), case(**x, block_coefficient=.72)
        self.assertAlmostEqual(slender['RINA_S_fore_m'], 2.4)
        self.assertAlmostEqual(slender['RINA_p_kPa'], 27.6)
        self.assertAlmostEqual(full['RINA_S_fore_m'], 1.728)
        self.assertAlmostEqual(full['RINA_p_kPa'], 22.392)
        self.assertAlmostEqual(full['BV_h1_fore_m'], 1.07815549499, places=9)
        self.assertAlmostEqual(full['RINA_CB'], .5)
        self.assertFalse(full['RINA_S_capped'])

    def test_design_acceleration_and_independent_bv(self):
        x = dict(station_ratio=.7, draft_m=1., speed_kn=8., block_coefficient=.72)
        nominal, higher, reduced = case(**x), case(**x,rina_acg_g=2.1), case(**x,rina_acg_g=.2)
        self.assertAlmostEqual(higher['RINA_p_kPa'],32.25)
        self.assertAlmostEqual(nominal['RINA_p_kPa'],21.276)
        self.assertEqual(higher['BV_p_kPa'],nominal['BV_p_kPa'])
        self.assertEqual(nominal['RINA_p_kPa'],reduced['RINA_p_kPa'])
        self.assertIn('RINA_ACG_RAISED',reduced['flags'])
        self.assertIn('RINA_ACG_GT_2G',higher['flags'])
        self.assertTrue(higher['RINA_S_capped'])

    def test_lengths_navigation_and_station(self):
        p = case(lwl_m=8,bv_navigation='sheltered')
        self.assertAlmostEqual(p['BV_Lw_m'],8.5)
        self.assertAlmostEqual(p['BV_Cw'],.61061875)
        self.assertAlmostEqual(p['BV_p_kPa'],7.499435023926562)
        self.assertAlmostEqual(p['RINA_aCG_g'],6/8**.5)
        for station, band, expected in [
            (.25,'aft',8.84724806169),(.2501,'middle',8.4085982379),
            (.70,'transition',11.87346315306),(.85,'forward',17.68156967580)]:
            p = case(station_ratio=station)
            self.assertEqual(p['BV_band'],band)
            self.assertAlmostEqual(p['BV_p_kPa'],expected)
        for nav, expected in [('unrestricted',1.),('summer',.9),('tropical',.8),
                              ('coastal',.8),('sheltered',.65)]:
            p = case(bv_navigation=nav)
            self.assertEqual(p['BV_navigation_n'],expected)
            self.assertEqual(p['RINA_p_kPa'],14.)

    def test_bv_side(self):
        p = case(zone='side')
        self.assertEqual(p['BV_side_governing'],'deck_min')
        self.assertAlmostEqual(p['BV_p_kPa'],5.88)
        p = case(zone='side',station_ratio=.83,z_side_m=2.)
        self.assertAlmostEqual(p['BV_p_kPa'],7.)
        p = case(zone='side',bwl_m=3.5)
        self.assertEqual(p['BV_side_governing'],'roll')
        p = case(zone='side',bwl_m=7.)
        self.assertEqual(p['BV_side_governing'],'bottom_cap')
        self.assertEqual(p['BV_bottom_kPa'],p['BV_p_kPa'])
        self.assertEqual(case(zone='side',station_ratio=.9)['BV_side_governing'],'wave')

    def test_invalid_inputs(self):
        for k, v in [('lwl_m',10), ('lwl_m',0), ('station_ratio', -1.), ('station_ratio',1.001),
                     ('rina_acg_g',0.), ('rina_acg_g', 'NaN'), ('rina_acg_g',True),
                     ('bv_navigation', 'custom'),('bv_navigation',{}),('station_ratio',None),
                     ('block_coefficient',0.),('block_coefficient',1.05),('draft_m',float('inf')),
                     ('speed_kn',0),('speed_kn',48),('z0_m',.20),('zone','deck')]:
            with self.subTest(k=k,v=v), self.assertRaises(ValueError):
                case(**{k:v})
        self.assertEqual(case(),case(lwl_m='',rina_acg_g=''))


if __name__ == '__main__':
    unittest.main()
