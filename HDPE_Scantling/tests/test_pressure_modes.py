"""Integration checks from pressure source selection to class sizing and FEM loads."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from panel_rules import preview

PANEL = dict(length_mm=600, width_mm=400, thickness_mm=10)
# The class side height and ISO ZQ both represent 0.25 m above the waterline.
CASE = dict(PANEL, vessel_m=9, speed_kn=20, draft_m=.5, bwl_m=2.5,
            z_bottom_m=.10, z0_m=.10, z_side_m=.75, zone='bottom',
            pressure_kpa=32.75, iso_zq_m=.25)

ORDERS = dict(manual=['manual'], rina=['rina'], bv=['bv'], both=['rina', 'bv'],
              iso=['iso'], all=['rina', 'bv', 'iso'])


def calculate(mode, **changes):
    return preview({**CASE, 'pressure_mode': mode, **changes})


class PressureModesTests(unittest.TestCase):
    def test_six_modes_in_both_shell_zones(self):
        for zone, refs in (
            ('bottom', dict(rina=14., bv=8.4085982379, iso=29.02569804386951)),
            ('side', dict(rina=10., bv=5.88, iso=19.118142506512335)),
        ):
            refs['manual'] = CASE['pressure_kpa']
            for mode, sources in ORDERS.items():
                with self.subTest(zone=zone, mode=mode):
                    data = calculate(mode, zone=zone)
                    json.dumps(data, allow_nan=False)
                    self.assertEqual([x['id'] for x in data['loads']], sources)
                    for load in data['loads']:
                        self.assertAlmostEqual(load['pressure_kpa'], refs[load['id']], places=9)
                    r, b, i = data['rules']
                    self.assertAlmostEqual(r['pressure_kpa'], refs[sources[0]])
                    self.assertAlmostEqual(b['pressure_kpa'], refs['bv' if len(sources) > 1 else sources[0]])
                    self.assertIsNone(i['pressure_kpa'])
                    self.assertEqual(data['details']['IRS_BKI_PF'], 66 if zone == 'bottom' else 40)
                    self.assertEqual(bool(data.get('iso')), 'iso' in sources)
                    self.assertEqual(len(data.get('iso_cross', [])), 2 if mode == 'all' else 0)

    def test_cross_sizing_keeps_both_native_pressures(self):
        for zone in ('bottom', 'side'):
            with self.subTest(zone=zone):
                opts = dict(zone=zone, lwl_m=8.5, station_ratio=.73, block_coefficient=.57,
                            rina_acg_g=2.4, bv_navigation='sheltered', iso_duty='heavy',
                            iso_chine_m=2.1, iso_zc_m=-.15, iso_speed_kn=30)
                native = calculate('both', **opts)
                iso = calculate('iso', **opts)
                combined = calculate('all', **opts)
                self.assertEqual(combined['loads'], native['loads'] + iso['loads'])
                self.assertEqual(combined['rules'], native['rules'])
                self.assertEqual(combined['iso_cross'], iso['rules'][:2])
                self.assertEqual(combined['iso']['details'], iso['iso']['details'])
                self.assertEqual(combined['empirical']['iso'], iso['loads'][0]['pressure_kpa'])
                self.assertEqual(len({case['pressure_kpa'] for case in combined['loads']}), 3)
                for rule in combined['iso_cross']:
                    self.assertEqual(rule['pressure_kpa'], combined['iso']['pressure_kpa'])

    def test_single_source_matches_common_manual_load(self):
        for zone in ('bottom', 'side'):
            for mode in ('rina', 'bv', 'iso'):
                with self.subTest(mode=mode, zone=zone):
                    single = calculate(mode, zone=zone)
                    manual = calculate('manual', zone=zone,
                                       pressure_kpa=single['loads'][0]['pressure_kpa'])
                    for calculated, replay in zip(single['rules'], manual['rules']):
                        # Source names in the explanatory notes can differ.
                        for key, value in replay.items():
                            if key != 'note':
                                self.assertEqual(calculated[key], value, key)

    def test_iso_override_changes_only_reference_pressure(self):
        base = calculate('all')
        changed = calculate('all', iso_speed_kn=40.)
        self.assertEqual(changed['inputs']['speed_kn'], 20.)
        self.assertEqual(changed['iso']['details']['ISO_speed_kn'], 40.)
        self.assertEqual(changed['rules'], base['rules'])
        self.assertEqual(changed['loads'][:2], base['loads'][:2])
        self.assertAlmostEqual(changed['empirical']['iso'], 47.58230771142412)
        self.assertNotEqual(base['iso_cross'], changed['iso_cross'])
        self.assertIn('differs', ' '.join(changed['warnings']))
        # An ISO maximum cannot move an off-grid service speed onto an IRS node.
        off_grid = calculate('all', speed_kn=19.5, iso_speed_kn=20)
        self.assertIsNone(off_grid['details']['IRS_BKI_PF'])
        self.assertIsNone(off_grid['rules'][2]['thickness_mm'])

    def test_equivalent_and_blank_optional_speeds(self):
        expected = calculate('all')
        for speed in (None, '', 20., '20'):
            with self.subTest(speed=speed):
                data = calculate('all', iso_speed_kn=speed, lwl_m='', rina_acg_g='')
                self.assertEqual(data['loads'], expected['loads'])
                self.assertEqual(data['iso']['details']['ISO_speed_kn'], 20.)
                self.assertNotIn('differs', ' '.join(data['warnings']))

    def test_manual_and_iso_need_no_class_geometry(self):
        old = preview(dict(PANEL, pressure_kpa=15))
        self.assertEqual(old['loads'][0]['id'], 'manual')
        self.assertIsNone(old['rules'][2]['thickness_mm'])
        case = dict(PANEL, pressure_mode='iso', vessel_m=9, iso_speed_kn=20)
        iso = preview(case)
        self.assertEqual(iso['loads'], calculate('iso')['loads'])
        self.assertIsNone(iso['empirical']['rina'])
        self.assertIsNone(iso['empirical']['bv'])
        self.assertIsNone(iso['rules'][2]['thickness_mm'])
        with self.assertRaises(ValueError):
            preview(dict(case, pressure_mode='all'))

    def test_legacy_modes_ignore_unselected_iso_inputs(self):
        for mode in ('manual', 'rina', 'bv', 'both'):
            with self.subTest(mode=mode):
                payload = dict(CASE, pressure_mode=mode, z_side_m=.5)
                payload.pop('iso_zq_m')
                saved = dict(payload)
                original = preview(payload)
                self.assertEqual(payload, saved)
                noisy = preview(dict(payload, iso_mass_kg=-1, iso_category='invalid',
                                     iso_zq_m='invalid', iso_speed_kn=0))
                self.assertEqual(original['loads'], noisy['loads'])
                self.assertEqual(original['rules'], noisy['rules'])
                self.assertNotIn('iso', noisy['empirical'])
                self.assertFalse(noisy.get('iso_cross'))

    def test_validation_follows_selected_inputs(self):
        for mode in ('iso', 'all'):
            with self.subTest(mode=mode):
                bottom = calculate(mode, iso_zq_m=None, iso_zc_m=None, pressure_kpa='invalid')
                self.assertEqual(bottom['loads'], calculate(mode)['loads'])
                with self.assertRaises(ValueError):
                    calculate(mode, zone='side', iso_zq_m=-.01)
                with self.assertRaises(ValueError):
                    calculate(mode, iso_mass_kg=0)
                with self.assertRaises(ValueError):
                    calculate(mode, iso_speed_kn=0)
        with self.assertRaises(ValueError):
            calculate('manual', pressure_kpa=0)


    def test_single_method_accepts_its_own_geometry(self):
        for zone in ('bottom','side'):
            raw = dict(PANEL,zone=zone,vessel_m=9,speed_kn=20,draft_m=.5)
            rina = dict(raw, pressure_mode='rina', **({'z_bottom_m':.1} if zone=='bottom' else {'z_side_m':.75}))
            bv = dict(raw,pressure_mode='bv',z0_m=.1)
            if zone=='side':
                bv.update(bwl_m=2.5,z_side_m=.75)
            for x in (rina,bv):
                mode=x['pressure_mode']
                self.assertEqual(preview(x)['loads'],calculate(mode,zone=zone)['loads'])
                with self.assertRaises(ValueError):
                    preview(dict(x,draft_m=None))
                with self.assertRaises(ValueError):
                    preview(dict(x,pressure_mode='both'))
            self.assertEqual(preview(dict(rina,bwl_m=-1,bv_navigation='invalid'))['loads'],preview(rina)['loads'])
            self.assertEqual(preview(dict(bv,rina_acg_g=-1))['loads'],preview(bv)['loads'])

    def test_side_heights_flagged(self):
        self.assertIn('Class lower edge',' '.join(calculate('all',zone='side',z_side_m=.5)['warnings']))
        self.assertNotIn('Class lower edge',' '.join(calculate('all',zone='side',z_side_m=.75)['warnings']))


if __name__ == '__main__':
    unittest.main()
