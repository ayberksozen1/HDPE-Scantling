"""Interactive pressure, shared FEM inputs and historical project tests."""
from pathlib import Path
import json
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import custom_run
import panel_rules
import projects
import studio


class ReferencePressures(unittest.TestCase):
    def test_reference_load_matches_both_views_and_common_sizing(self):
        for mode, bottom, side in [('tl', 11.75, 6.75), ('lr', 27.5, 27.5)]:
            for zone, expected in [('bottom', bottom), ('side', side)]:
                with self.subTest(mode=mode, zone=zone):
                    case = dict(pressure_mode=mode, zone=zone, pressure_unit='bar')
                    calc = studio.class_calculation(case)
                    job = custom_run.check(case)
                    self.assertEqual(calc['loads'], job['loads'])
                    self.assertEqual(calc['rules'], job['rules'])
                    self.assertEqual(len(job['loads']), 1)
                    self.assertEqual(job['loads'][0]['id'], mode)
                    self.assertAlmostEqual(job['loads'][0]['pressure_kpa'], expected)
                    self.assertAlmostEqual(job['details'][mode.upper() + '_p_kPa'], expected)
                    self.assertAlmostEqual(job['empirical'][mode], expected)
                    self.assertTrue(job['warnings'])
                    self.assertIsNone(job['iso'])
                    self.assertEqual(job['iso_cross'], [])
                    manual = custom_run.check(dict(zone=zone, pressure_kpa=expected))
                    for source, match in zip(job['rules'], manual['rules']):
                        for key in ('name', 'pressure_kpa', 'thickness_mm', 'deflection_mm'):
                            if isinstance(match[key], float):
                                self.assertAlmostEqual(source[key], match[key])
                            else:
                                self.assertEqual(source[key], match[key])
                    for model in ('LIN', 'NL', 'QLV'):
                        for mesh in (1, 2, 3, 4, 7):
                            self.assertIsNotNone(re.fullmatch(studio.LOAD, f'{mode}_{model}_M{mesh}'))
        self.assertEqual([load['id'] for load in custom_run.check({'pressure_mode': 'all'})['loads']],
                         ['rina', 'bv', 'iso'])

    def test_tl_depth_input_and_audit(self):
        case = dict(pressure_mode='tl')
        for blank in (None, ''):
            result = custom_run.check(dict(case, tl_depth_m=blank))
            self.assertEqual(result['details']['TL_H_source'], 'synthetic_freeboard')
            self.assertIn('TL_ASSUMED_DECK', result['details']['TL_flags'])
            self.assertAlmostEqual(result['details']['TL_H_m'], 1.175)
        result = custom_run.check(dict(case, tl_depth_m='1.7', bwl_m=None, z0_m=None))
        self.assertEqual(result['details']['TL_H_source'], 'entered')
        self.assertNotIn('TL_ASSUMED_DECK', result['details']['TL_flags'])
        self.assertEqual(result['inputs']['tl_depth_m'], 1.7)
        self.assertEqual(result['loads'][0]['pressure_kpa'], 17.)

    def test_reference_domains_do_not_fall_back_to_manual_pressure(self):
        common = [dict(station_ratio=.501), dict(lwl_m=9.1), dict(lwl_m=5.99),
                  dict(speed_kn=0), dict(speed_kn=45.1), dict(z_bottom_m=.5),
                  dict(draft_m=0), dict(draft_m=None)]
        invalid = {'tl': [dict(zone='side', z_side_m=.499), dict(tl_depth_m=.5),
                          dict(tl_depth_m='unknown'), dict(zone='side', z_side_m=1.4)],
                   'lr': [dict(zone='side', z_side_m=.51), dict(speed_kn=8.99),
                          dict(z0_m=.11), dict(block_coefficient=0)]}
        for mode, extra in invalid.items():
            for changes in common + extra:
                with self.subTest(mode=mode, changes=changes):
                    for view in (studio.class_calculation, custom_run.check):
                        with self.assertRaises(ValueError):
                            view(dict(pressure_mode=mode, **changes))

    def test_service_and_navigation_inputs_reach_the_selected_formulas(self):
        tl = custom_run.check(dict(pressure_mode='tl', tl_navigation='ln_c', tl_service='motor_yacht'))
        self.assertEqual(tl['details']['TL_service'], 'motor_yacht')
        self.assertEqual(tl['details']['TL_navigation'], 'ln_c')
        self.assertEqual(tl['loads'][0]['pressure_kpa'], 11.75)
        lr = custom_run.check(dict(pressure_mode='lr', lr_navigation='g1', lr_service='patrol', lr_hull='ldc'))
        self.assertEqual(lr['details']['LR_Gf'], .6)
        self.assertAlmostEqual(lr['loads'][0]['pressure_kpa'], 22. * .95 * 1.2)
        joint = custom_run.check(dict(pressure_mode='both', rina_navigation='restricted',
                                      rina_service='taxi', rina_category='A', rina_notation='nav60',
                                      bv_service='launch', bv_navigation='unrestricted'))
        self.assertEqual(joint['details']['RINA_service_S'], .40)
        self.assertEqual(joint['details']['RINA_service_effective'], 'pilot')
        self.assertEqual(joint['details']['BV_navigation_n'], .65)
        self.assertIn('BV_SERVICE_OVERRIDES_NAVIGATION', joint['details']['flags'])
        self.assertIn('pilot', ' '.join(joint['warnings']))
        for mode, key in [('tl', 'tl_service'), ('tl', 'tl_navigation'), ('lr', 'lr_navigation'),
                          ('lr', 'lr_hull'), ('lr', 'lr_service'), ('bv', 'bv_service'),
                          ('rina', 'rina_service'), ('rina', 'rina_notation'), ('rina', 'rina_category')]:
            with self.subTest(mode=mode, key=key), self.assertRaises(ValueError):
                custom_run.check({'pressure_mode': mode, key: 'unsupported'})

    def test_display_units_leave_solver_pressure_unchanged(self):
        self.assertEqual(set(panel_rules.KPA_PER_UNIT),
                         {'kPa', 'Pa', 'MPa', 'bar', 'mbar', 'psi', 'kgf/cm2', 'N/mm2'})
        for mode in ('manual', 'all', 'tl', 'lr'):
            base = custom_run.check(dict(pressure_mode=mode))
            for unit in panel_rules.KPA_PER_UNIT:
                with self.subTest(mode=mode, unit=unit):
                    case = custom_run.check(dict(pressure_mode=mode, pressure_unit=unit))
                    self.assertEqual(case['inputs']['pressure_unit'], unit)
                    self.assertEqual(case['loads'], base['loads'])
                    self.assertEqual(case['rules'], base['rules'])
                    self.assertEqual(case['details'], base['details'])
        for invalid in ('', 'bars', 'unknown', None, 12):
            with self.assertRaises(ValueError):
                custom_run.check(dict(pressure_unit=invalid))

    def test_old_and_new_portable_projects(self):
        old = {k: v for k, v in custom_run.DEFAULTS.items() if k not in projects._V61_ADDITIONS}
        for workspace in ('fem', 'rules'):
            portable = dict(schema=projects.SCHEMA, name='9 m monohull', a=old, workspace=workspace)
            upgraded = projects.validate(portable)
            self.assertEqual(upgraded['a'], custom_run.DEFAULTS)
            self.assertTrue(old.keys().isdisjoint(projects._V61_ADDITIONS))
            for mode in ('tl', 'lr'):
                with tempfile.TemporaryDirectory() as root, patch.object(projects, 'ROOT', Path(root)):
                    case = dict(upgraded['a'], pressure_mode=mode, pressure_unit='psi',
                                tl_depth_m=1.5, lr_navigation='g4', tl_navigation='un')
                    saved = projects.save(dict(portable, a=case))
                    self.assertEqual(projects.open_project(saved['id'])['a'], case)

    def test_changing_only_units_preserves_a_completed_run(self):
        case = dict(custom_run.DEFAULTS, pressure_unit='MPa')
        self.assertTrue(projects._matches('demo', case, custom_run.check(case)))
        changed = dict(case, pressure_kpa=case['pressure_kpa'] / 1000.)
        self.assertFalse(projects._matches('demo', changed, custom_run.check(changed)))

    def test_all_input_files_accept_new_settings(self):
        for file in (ROOT / 'inputs').glob('*.json'):
            data = json.loads(file.read_text(encoding='utf-8-sig'))
            self.assertEqual(data.keys(), custom_run.DEFAULTS.keys())
            self.assertTrue(custom_run.check(data)['loads'])


if __name__ == '__main__':
    unittest.main()
