"""Cross-check interactive load cases against the rule matrix and endpoint cases."""
from decimal import Decimal
from itertools import product
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import class_pressure
import iso_pressure
import panel_rules
import rules


CASE = json.loads((ROOT / 'inputs' / 'panel.json').read_text(encoding='utf-8-sig'))


class PressureSweep(unittest.TestCase):
    def test_six_modes_all_integer_hull_lengths(self):
        # 19 lengths × 4 speeds × 2 zones × 3 widths × 6 modes.
        for lh, speed, zone, width in product(range(6, 25), (15, 20, 30, 40),
                                             ('bottom', 'side'), (400, 500, 600)):
            with self.subTest(lh=lh, speed=speed, zone=zone, width=width):
                x = dict(CASE, vessel_m=lh, speed_kn=speed, zone=zone, width_mm=width,
                         station_ratio=(lh - 6) / 18, lwl_m=lh - 1)
                c = {m: panel_rules.preview(dict(x, pressure_mode=m))
                     for m in ('rina', 'bv', 'iso', 'all', 'both', 'manual')}
                for i, method in enumerate(('rina', 'bv', 'iso')):
                    self.assertEqual(c['all']['loads'][i], c[method]['loads'][0])
                    for rec in c[method]['rules'][:2]:
                        self.assertEqual(rec['pressure_kpa'], c[method]['loads'][0]['pressure_kpa'])
                self.assertEqual(c['all']['loads'][:2], c['both']['loads'])
                self.assertEqual(c['all']['rules'], c['both']['rules'])
                self.assertEqual(c['all']['iso_cross'], c['iso']['rules'][:2])
                for i, method in enumerate(('rina', 'bv')):
                    self.assertEqual(c['both']['rules'][i]['thickness_mm'],
                                     c[method]['rules'][i]['thickness_mm'])
                for rec in c['manual']['rules'][:2]:
                    self.assertEqual(rec['pressure_kpa'], CASE['pressure_kpa'])
                for case in c.values():
                    self.assertEqual(case['rules'][2], c['manual']['rules'][2])

    def test_matrix_pressure_and_thickness_for_all_pairs(self):
        rows = rules.generate(ROOT)
        self.assertEqual(len(rows), 720)
        for row in rows:
            x = dict(CASE, pressure_mode='both', vessel_m=row['L_m'], speed_kn=row['speed_kn'],
                     zone=row['zone'], width_mm=row['s_mm'], draft_m=row['T_m'],
                     z_bottom_m=row['z_bottom_m'], z0_m=row['z0_m'], z_side_m=row['z_side_m'],
                     bwl_m=row['BWL_m'])
            c = panel_rules.preview(x)
            load, plate = row['pair']
            self.assertEqual(row['p_kPa'], c['loads']['RB'.index(load)]['pressure_kpa'])
            self.assertEqual(row['t_mm'], c['rules']['RBI'.index(plate)]['thickness_mm'])

    def test_heavy_dynamic_endpoint(self):
        x = dict(CASE, vessel_m=12, speed_kn=25, station_ratio=1., iso_mass_kg=2820,
                 iso_chine_m=2.5, iso_beta_deg=18., iso_duty='heavy')
        at = iso_pressure.calculate(x)
        self.assertAlmostEqual(at['pressure_kpa'], 38.730049102637594, places=10)
        self.assertEqual(at['details']['ISO_kL_P'], 1.)
        below = iso_pressure.calculate(dict(x, iso_mass_kg=2820.001))['details']
        self.assertLess(below['ISO_kDYN'], 8.)
        self.assertLess(below['ISO_kL_P'], 1.)
        # Derive the exact boundary mass in decimal arithmetic.
        for lh, speed, beam in product(range(6, 25, 3), range(15, 46, 5),
                                       ('2', '2.2', '2.5', '3', '3.2', '4', '4.2')):
            b = Decimal(beam)
            mass = Decimal('.32') * (lh / (10*b) + Decimal('.084')) * 32 * speed**2 * b**2 / 8
            y = dict(x, vessel_m=lh, speed_kn=speed, iso_chine_m=beam, iso_mass_kg=float(mass))
            d = iso_pressure.calculate(y)['details']
            self.assertEqual(d['ISO_kDYN'], 8.)
            self.assertEqual(d['ISO_kL_P'], 1.)

    def test_rina_cap_at_decimal_draft(self):
        x = dict(CASE, vessel_m=6, speed_kn=15, draft_m=1.08)
        self.assertTrue(class_pressure.calculate(x)['RINA_S_capped'])
        self.assertFalse(class_pressure.calculate(dict(x, draft_m=1.08001))['RINA_S_capped'])

    def test_saved_numeric_inputs_use_one_representation(self):
        x = dict(CASE, pressure_mode='all', zone='side', lwl_m=8.5, rina_acg_g=1.6)
        strings = {k: str(v) if type(v) in (float, int) else v for k, v in x.items()}
        self.assertEqual(panel_rules.preview(x), panel_rules.preview(strings))

    def test_unselected_settings_cannot_block_serialization(self):
        for mode, field, active in [('bv', 'rina_acg_g', 'rina'), ('rina', 'bv_navigation', 'bv'),
                                    ('iso', 'block_coefficient', 'both'),
                                    ('manual', 'station_ratio', 'all'),
                                    ('all', 'iso_zq_m', 'all'), ('iso', 'iso_zc_m', 'iso')]:
            x = dict(CASE, pressure_mode=mode)
            with self.subTest(mode=mode, field=field):
                for invalid in (float('nan'), {}, 'broken' if field != 'bv_navigation' else []):
                    noisy = dict(x, **{field: invalid})
                    result = panel_rules.preview(noisy)
                    self.assertEqual(result['loads'], panel_rules.preview(x)['loads'])
                    self.assertIsNone(result['inputs'][field])
                    json.dumps(result, allow_nan=False)
                    with self.assertRaises(ValueError):
                        panel_rules.preview(dict(noisy, zone='side', pressure_mode=active))


if __name__ == '__main__':
    unittest.main()
