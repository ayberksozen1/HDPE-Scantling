"""The verification window shows records, never typed numbers. Check the records and their guards."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
import fem_report
import study_cases
import studio
import verification
import verify
import version


class StoredRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = verification.stored()

    def test_release_record_is_complete_and_current(self):
        record = self.record
        self.assertEqual(record['version'], version.VERSION)
        self.assertEqual(record['mode'], 'full')
        self.assertEqual([g['id'] for g in record['groups']],
                         ['numerical', 'plates', 'levy', 'coupon', 'temperature'])
        sizes = {g['id']: len(g['rows']) for g in record['groups']}
        self.assertEqual(sizes, dict(numerical=7, plates=6, levy=10, coupon=3, temperature=7))
        self.assertEqual(record['summary'], dict(criteria=23, within=23, descriptive=10))
        self.assertTrue(record['passed'])
        self.assertEqual(record['structural_panel_validation'], 'NOT_ESTABLISHED')

    def test_every_judged_row_meets_the_criterion_it_states(self):
        for group in self.record['groups'] + self.record['external']['groups']:
            for row in group['rows']:
                if group['kind'] != 'criterion':
                    self.assertIsNone(row['passed'])
                    self.assertIsNone(row['criterion'])
                elif row['limit_kind'] == 'pct':
                    self.assertLessEqual(abs(row['difference_pct']), row['limit'])
                    self.assertAlmostEqual(row['difference_pct'], 100 * (row['value'] / row['reference'] - 1), places=9)
                elif row['limit_kind'] == 'abs_diff':
                    self.assertLessEqual(abs(row['value'] - row['reference']), row['limit'])
                else:
                    self.assertLessEqual(row['value'], row['limit'])
                if group['kind'] == 'criterion':
                    self.assertTrue(row['passed'])
                    self.assertTrue(row['criterion'])

    def test_plate_references_follow_the_published_coefficients(self):
        plates = next(g for g in self.record['groups'] if g['id'] == 'plates')['rows']
        D = 950. * 10.**3 / (12 * (1 - .45**2))
        expected = [alpha * .01 * round(600 / ratio)**4 / D
                    for table in verification.PLATE.values() for ratio, alpha in table.items()]
        for row, reference in zip(plates, expected):
            self.assertAlmostEqual(row['reference'], reference, places=9)

    def test_levy_rows_carry_the_published_points(self):
        levy = next(g for g in self.record['groups'] if g['id'] == 'levy')['rows']
        self.assertEqual([(r['load'], r['reference']) for r in levy], list(verification.LEVY))

    def test_criterion_text(self):
        numerical = next(g for g in self.record['groups'] if g['id'] == 'numerical')['rows']
        self.assertEqual(numerical[0]['criterion'], '< 10⁻¹⁰ mm')
        self.assertEqual(numerical[1]['criterion'], '≤ 10⁻⁴ mm')
        external = self.record['external']['groups'][0]['rows']
        self.assertEqual(external[0]['criterion'], 'difference ≤ 10⁻⁴ mm')
        self.assertEqual(len(external), 12)

    def test_commercial_solver_records(self):
        groups = self.record['external']['groups']
        self.assertEqual([g['id'] for g in groups], ['external', 'abaqus', 'nastran'])
        for group in groups[1:]:
            self.assertEqual(len(group['rows']), 12)
            for row, base in zip(group['rows'], groups[0]['rows']):
                self.assertEqual((row['case'], row['value']), (base['case'], base['value']))
                self.assertAlmostEqual(row['difference_pct'], 100 * (row['value'] / row['reference'] - 1), places=9)
                self.assertEqual(row['criterion'], 'within ± 2 %')

    def test_an_edited_record_is_rejected(self):
        raw = json.loads(verification.STORED.read_text(encoding='utf-8'))
        for change in ('flag', 'value', 'summary', 'group'):
            damaged = copy.deepcopy(raw)
            row = damaged['groups'][1]['rows'][0]
            if change == 'flag':
                row['passed'] = False
            elif change == 'value':
                row['value'] = float('nan')
            elif change == 'summary':
                damaged['summary']['within'] -= 1
            else:
                damaged['groups'][0]['rows'] = []
            with self.assertRaises(ValueError, msg=change):
                verification.check_record(damaged)

    def test_table_lists_every_row(self):
        rows = verification.table(self.record)
        self.assertEqual(len(rows), 23 + 10 + 36)
        self.assertTrue(all(r['source'] for r in rows))


class LiveChecks(unittest.TestCase):
    def test_fast_numerical_checks_pass_here(self):
        for check in (verify._patch, verify._bending, verify._rotation):
            self.assertTrue(check()['passed'], check.__name__)

    def test_stored_centre_deflections_are_the_calculix_values(self):
        folder = ROOT / 'reference' / 'ccx'
        self.assertAlmostEqual(verify._ccx_mid(folder / 'linear.dat'), 7.706006, places=6)
        self.assertAlmostEqual(verify._ccx_mid(folder / 'nonlinear_p2.dat'), 6.274051, places=6)

    def test_temperature_rows_use_the_engine_factor(self):
        rows = verification.temperature_rows()
        self.assertEqual(len(rows), 7)
        self.assertAlmostEqual(rows[0]['value'], engine.temperature_factor(40), places=12)
        self.assertAlmostEqual(rows[0]['reference'], 746. / 1002., places=12)
        self.assertTrue(all(r['passed'] is None for r in rows))

    def test_step_counts(self):
        self.assertEqual(verification.total_steps(False), 23)
        self.assertEqual(verification.total_steps(True), 16)

    def test_rows_hold_plain_json_types(self):
        import numpy as np
        row = verification._row('a', 'b', 'c', np.float64(1.5), 'mm', reference=np.float64(1.), limit=2.,
                                limit_kind='pct', passed=np.bool_(True))
        self.assertIs(type(row['passed']), bool)
        self.assertIs(type(row['value']), float)
        json.dumps(row, allow_nan=False)


class Workspace(unittest.TestCase):
    def test_view_without_a_local_run(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio, 'WORK', Path(tmp)):
            view = studio.verification_view()
        self.assertIsNone(view['local'])
        self.assertIsNone(view['status'])
        self.assertEqual(view['steps'], dict(quick=16, full=23))
        self.assertEqual(view['stored']['summary']['criteria'], 23)
        json.dumps(view, allow_nan=False)

    def test_view_shows_a_finished_local_run(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio, 'WORK', Path(tmp)):
            folder = Path(tmp) / 'verification'
            folder.mkdir()
            shutil.copy(verification.STORED, folder / 'verification.json')
            studio.writej(folder / 'status.json', dict(status='done', message='Verification complete', completed=23, total=23))
            view = studio.verification_view()
            self.assertEqual(view['local']['summary']['within'], 23)
            (folder / 'verification.json').write_text('{"groups": []}', encoding='utf-8')
            self.assertIsNone(studio.verification_view()['local'])

    def test_an_abandoned_run_is_reported_as_failed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio, 'WORK', Path(tmp)):
            folder = Path(tmp) / 'verification'
            folder.mkdir()
            studio.writej(folder / 'status.json', dict(status='running', message='x', completed=1, total=23))
            self.assertEqual(studio.verification_view()['status']['status'], 'failed')

    def test_a_solve_and_the_checks_exclude_each_other(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(studio, 'WORK', Path(tmp)):
            with patch.object(studio, 'active', (Path(tmp), None)), patch.object(studio, 'monitor', lambda: None):
                with self.assertRaisesRegex(ValueError, 'panel solve'):
                    studio.verify_launch(True)
            with self.assertRaisesRegex(ValueError, 'quick or the full'):
                studio.verify_launch('yes')

            class Running:
                def poll(self):
                    return None
            with patch.object(studio, 'checking', (Path(tmp), Running())):
                with self.assertRaisesRegex(ValueError, 'verification checks are running'):
                    studio.launch(dict(studio.DEFAULTS))


class StudyCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = study_cases.listing()

    def test_twelve_cases_with_complete_inputs(self):
        cases = self.book['cases']
        self.assertEqual(len(cases), 12)
        for case in cases:
            self.assertEqual(set(case['inputs']), set(studio.DEFAULTS))
            self.assertEqual((case['inputs']['model'], case['inputs']['level'], case['inputs']['pressure_mode']),
                             ('NL', 4, 'manual'))
            self.assertIn(case['inputs']['fem_support'], ('clamped', 'simple'))
            self.assertEqual(set(case['expected']), set(study_cases.EXPECTED))

    def test_study_values_agree_with_the_stored_calculix_comparison(self):
        external = verification.stored()['external']['groups'][0]['rows']
        for case, row in zip(self.book['cases'], external):
            self.assertTrue(row['case'].startswith(case['id'].split('_')[0] + ' · '))
            self.assertAlmostEqual(row['value'], case['expected']['w_mid_mm'], places=12)

    def test_a_case_with_a_rule_pressure_is_refused(self):
        raw = json.loads(study_cases.SOURCE.read_text(encoding='utf-8'))
        raw['cases'][0]['inputs']['pressure_mode'] = 'rina'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cases.json'
            path.write_text(json.dumps(raw), encoding='utf-8')
            with patch.object(study_cases, 'SOURCE', path), self.assertRaises(ValueError):
                study_cases.listing()


class ReportLimits(unittest.TestCase):
    def setUp(self):
        self.job = json.loads((ROOT / 'example' / 'result.json').read_text(encoding='utf-8-sig'))
        self.case = self.job['sets'][0]

    def test_rows_use_the_rule_records(self):
        rows = fem_report.reference_limits(self.job['calculation'], self.case)
        rules = {r['name']: r for r in self.job['calculation']['rules']}
        bend = max(self.case['max_abs_bx_MPa'], self.case['max_abs_by_MPa'])
        self.assertEqual(rows, [
            ('Deflection', 'RINA guide, 2.5% of width', self.case['w_mid_mm'], rules['RINA']['limit_mm'], 'mm'),
            ('Bending stress', 'RINA allowable', bend, rules['RINA']['allowable_mpa'], 'MPa'),
            ('Bending stress', 'Bureau Veritas allowable', bend, rules['Bureau Veritas']['allowable_mpa'], 'MPa')])
        self.assertAlmostEqual(rules['RINA']['allowable_mpa'], 13.75)
        self.assertAlmostEqual(rules['Bureau Veritas']['allowable_mpa'], 9.9)

    def test_report_prints_the_same_ratios(self):
        reader = shutil.which('pdftotext')
        if not reader:
            self.skipTest('pdftotext is not installed')
        pdf = fem_report.render_report(ROOT / 'example', 'manual_NL_M3')
        text = subprocess.run([reader, '-enc', 'UTF-8', '-layout', '-', '-'], input=pdf, check=True,
                              capture_output=True).stdout.decode('utf-8')
        self.assertIn('Reference limits', text)
        self.assertIn('Comparison only, no acceptance decision', text)
        for _, _, value, bound, _ in fem_report.reference_limits(self.job['calculation'], self.case):
            self.assertIn(f'{value / bound:.3f}', text)

    def test_notes_follow_temperature_and_support(self):
        calc = copy.deepcopy(self.job['calculation'])
        base = ' '.join(fem_report._limit_notes(calc, self.case))
        self.assertNotIn('not adjusted for temperature', base)
        calc['material'].update(fem_temp_c=40., fem_support='simple')
        case = dict(self.case, fem_temp_c=40., fem_support='simple')
        case.pop('fem_effective_E_mpa', None)          # stiffness at 23 °C, not part of this check
        text = ' '.join(fem_report._limit_notes(calc, case))
        self.assertIn('40 °C', text)
        self.assertIn('simply supported', text)


if __name__ == '__main__':
    unittest.main()
