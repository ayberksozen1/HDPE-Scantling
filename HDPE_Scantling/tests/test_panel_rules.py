"""Instant pressure comparison tests, independent of the FE solver and browser."""
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from panel_rules import preview
import rules

PILOT = dict(length_mm=600, width_mm=400, thickness_mm=10, pressure_mode='both',
             vessel_m=9, speed_kn=20, zone='bottom', draft_m=.5, bwl_m=2.5,
             z_bottom_m=.10, z0_m=.10, z_side_m=.5)


class PanelRulesTests(unittest.TestCase):
    def test_pilot(self):
        result = preview(PILOT)
        json.dumps(result, allow_nan=False)
        self.assertEqual([x['id'] for x in result['loads']], ['rina', 'bv'])
        self.assertEqual([x['name'] for x in result['rules']], ['RINA', 'Bureau Veritas', 'IRS'])
        r, b, i = result['rules']
        self.assertEqual(r['pressure_kpa'], 14.)
        self.assertAlmostEqual(b['pressure_kpa'], 8.4085982379)
        self.assertAlmostEqual(r['thickness_mm'], 10.080059098016706)
        self.assertEqual(b['thickness_mm'], 10.)
        self.assertAlmostEqual(i['thickness_mm'], 13.980534643546466)
        self.assertAlmostEqual(i['margin_mm'], -3.980534643546466)
        self.assertEqual(r['limit_mm'], 10.)
        self.assertAlmostEqual(r['deflection_mm'], 10.242105263157894)
        self.assertAlmostEqual(r['allowable_mpa'], 13.75)
        self.assertAlmostEqual(b['allowable_mpa'], 9.9)
        self.assertIsNone(b['deflection_mm'])
        self.assertIsNone(i['pressure_kpa'])
        twice = preview(dict(PILOT, thickness_mm=20))['rules'][0]
        self.assertAlmostEqual(twice['deflection_mm'], r['deflection_mm'] / 8.)
        self.assertEqual(twice['thickness_mm'], r['thickness_mm'])

    def test_all_original_pilot_load_and_plate_pairs(self):
        with (ROOT / 'reference/comparison.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 18)
        for row in rows:
            load, plate = row['case']
            with self.subTest(case=row['case'], width=row['spacing_mm']):
                data = preview(dict(PILOT, width_mm=row['spacing_mm']))
                p = data['loads']['RB'.index(load)]['pressure_kpa']
                t = data['rules']['RBI'.index(plate)]['thickness_mm']
                self.assertAlmostEqual(p, float(row['p_kPa']), places=9)
                self.assertAlmostEqual(t, float(row['t_mm']), places=9)

    def test_all_matrix_geometries(self):
        rows = [r for r in rules.generate(ROOT) if r['pair'] == 'RR']
        self.assertEqual(len(rows), 120)
        for row in rows:
            with self.subTest(case=row['case_id']):
                data = preview(dict(PILOT, vessel_m=row['L_m'], speed_kn=row['speed_kn'],
                                    zone=row['zone'], width_mm=row['s_mm'], draft_m=row['T_m'],
                                    bwl_m=row['BWL_m'], z_bottom_m=row['z_bottom_m'],
                                    z0_m=row['z0_m'], z_side_m=row['z_side_m']))
                for k, item in zip(('RINA', 'BV', 'IRS_BKI'), data['rules']):
                    self.assertAlmostEqual(item['thickness_mm'], row[k + '_t_mm'])
                    if k != 'IRS_BKI':
                        self.assertAlmostEqual(item['pressure_kpa'], row[k + '_p_kPa'])
                self.assertEqual(data['details']['IRS_BKI_PF'], row['IRS_BKI_PF'])

    def test_common_empirical_and_manual_pressures(self):
        for mode, value in (('rina', 12.5), ('bv', 5.88), ('manual', 29.5)):
            calc = preview(dict(PILOT, zone='side', pressure_mode=mode, pressure_kpa=29.5))
            self.assertEqual([x['id'] for x in calc['loads']], [mode])
            self.assertAlmostEqual(calc['loads'][0]['pressure_kpa'], value)
            for rec in calc['rules'][:2]:
                self.assertAlmostEqual(rec['pressure_kpa'], value)
            self.assertEqual(calc['details']['IRS_BKI_PF'], 40)
            self.assertAlmostEqual(calc['empirical']['rina'], 12.5)
            self.assertAlmostEqual(calc['empirical']['bv'], 5.88)

    def test_manual_without_hull(self):
        data = preview(dict(length_mm=850.4, width_mm=350.7, thickness_mm=8.1,
                            pressure_mode='manual', pressure_kpa='22'))
        self.assertEqual(data['loads'][0]['pressure_kpa'], 22.)
        self.assertIsNone(data['empirical']['rina'])
        self.assertIsNone(data['rules'][2]['thickness_mm'])
        outside = preview(dict(PILOT, pressure_mode='manual', pressure_kpa=15, vessel_m=50))
        self.assertTrue(outside['warnings'])
        self.assertIsNone(outside['rules'][2]['thickness_mm'])
        self.assertEqual(outside['rules'][1]['pressure_kpa'], 15.)

    def test_factor_nodes(self):
        for length, speed, bottom, side in ((6, 10, 28, 25), (21, 25, 150, 118),
                                             (24, 45, 342, 171), (12, 35, 166, 72),
                                             (10.5, 20, None, None), (6, 22.5, None, None)):
            for zone, pf in (('bottom', bottom), ('side', side)):
                r = preview(dict(PILOT, vessel_m=length, speed_kn=speed, zone=zone))
                self.assertEqual(r['details']['IRS_BKI_PF'], pf)
                if pf is None:
                    self.assertIsNone(r['rules'][2]['margin_mm'])
                    self.assertIsNone(r['rules'][2]['thickness_mm'])
        high = preview(dict(PILOT, speed_kn=40))
        self.assertIn('BV_PLANING_REVIEW', high['details']['flags'])
        self.assertTrue(high['warnings'])

    def test_input_guards(self):
        for invalid in (None, [], {}, dict(PILOT, width_mm=700), dict(PILOT, width_mm=0),
                        dict(PILOT, zone='other'), dict(PILOT, speed_kn=46),
                        dict(PILOT, pressure_mode='invalid'), dict(PILOT, vessel_m=25),
                        dict(PILOT, z0_m=.2), dict(PILOT, draft_m=.1), dict(PILOT, z_side_m=0),
                        dict(PILOT, width_mm=1e200, length_mm=1e200)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                preview(invalid)
        for key in ('pressure_kpa', 'thickness_mm', 'width_mm', 'length_mm'):
            for value in (None, 'nan', float('inf'), True, {}, -1, 0):
                data = dict(PILOT, pressure_mode='manual', pressure_kpa=20)
                data[key] = value
                with self.subTest(key=key, bad=value), self.assertRaises(ValueError):
                    preview(data)


if __name__ == '__main__':
    unittest.main()
