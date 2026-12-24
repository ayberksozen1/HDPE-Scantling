"""Portable and local project checks using temporary application folders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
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
import projects


def form(**changes):
    return dict(name='Kıyıköy boat — 9 m', workspace='fem', notes='İzmir\nPE100',
                a=dict(projects.custom_run.DEFAULTS), view={'scale': 'auto', 'plan': False,
                'camera': 'iso', 'angle': 35.25}) | changes


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / 'projects'
        fixture = patch.object(projects, 'ROOT', self.root)
        fixture.start()
        self.addCleanup(fixture.stop)

    def test_persistence_restart_and_metadata(self):
        self.assertEqual(projects.list_projects(), [])
        p = form()
        p['a'].update(pressure_mode='all', lwl_m=None, rina_acg_g='', iso_speed_kn=None)
        saved = projects.save(p)
        self.assertNotIn('id', p)
        self.assertEqual(saved['a'], p['a'])
        self.assertEqual(saved['revision'], 1)
        self.assertEqual(saved['schema'], 'hdpe-scantling.project.v1')
        self.assertEqual(saved['project_date'], date.today().isoformat())
        # A fresh process must find the project without any browser session or running server.
        script = ('import json,sys,projects; from pathlib import Path; '
                  'projects.ROOT=Path(sys.argv[1]); '
                  'print(json.dumps(projects.open_project(sys.argv[2])))')
        reopened = subprocess.check_output([sys.executable, '-B', '-c', script,
                                            str(self.root), saved['id']], cwd=ROOT)
        self.assertEqual(json.loads(reopened), saved)
        other = projects.save(form())
        self.assertNotEqual(other['id'], saved['id'])
        items = projects.list_projects()
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]['id'], other['id'])
        self.assertEqual(items[0]['project_date'], other['project_date'])
        self.assertNotIn('a', items[0])
        self.assertNotIn('view', items[0])

    def test_both_views_use_the_same_solver_and_material_check(self):
        a = dict(projects.custom_run.DEFAULTS, pressure_mode='iso', zone='side',
                 level=7, mesh_nx=30, mesh_ny=20, mesh_nz=4, fem_E_mpa=810.)
        for workspace in ('rules', 'fem'):
            with self.subTest(workspace=workspace):
                saved = projects.save(form(workspace=workspace, a=a))
                self.assertEqual(saved, projects.open_project(saved['id']))
                self.assertEqual(saved['a'], a)
                for bad in (dict(iso_mass_kg=0), dict(mesh_nx=31), dict(fem_E_mpa=-1)):
                    with self.assertRaises(ValueError):
                        projects.save(form(workspace=workspace, a=dict(a, **bad)))

    def test_user_project_date_is_independent_of_revision_time(self):
        saved = projects.save(form(project_date='2024-02-29'))
        self.assertEqual(saved['project_date'], '2024-02-29')
        self.assertNotIn('project_date', saved['a'])
        self.assertEqual(projects.open_project(saved['id']), saved)
        updated = projects.save(dict(saved, project_date='2026-01-03'))
        self.assertEqual(updated['project_date'], '2026-01-03')
        self.assertEqual(projects.validate(updated)['project_date'], '2026-01-03')
        self.assertEqual(projects.list_projects()[0]['project_date'], '2026-01-03')
        for invalid in ('2026-02-29', '2026-1-2', '20260102', '2026-12-20T13:00',
                        '2026-12-20\n', '0000-01-01', '', None, 1, True):
            with self.subTest(value=invalid):
                for fn in (projects.validate, projects.save):
                    with self.assertRaisesRegex(ValueError, 'YYYY-MM-DD'):
                        fn(dict(updated, project_date=invalid))
        self.assertEqual(projects.open_project(saved['id']), updated)

    def test_scope_applies_to_manual_cases_and_legacy_records(self):
        for length in (6., 24., 13.6):
            a = dict(projects.custom_run.DEFAULTS, vessel_m=length)
            saved = projects.save(form(a=a))
            self.assertEqual(projects.open_project(saved['id']), saved)
        for length in (5.99, 24.01, None, 'x', 'inf'):
            obj = dict(saved, a=dict(saved['a'],vessel_m=length))
            for fn in (projects.save, projects.validate):
                with self.subTest(length=length), self.assertRaisesRegex(ValueError, '6.*24 m'):
                    fn(obj)
        obj = self._legacy(vessel_m=5)
        self._legacy_file(obj)
        with self.assertRaisesRegex(ValueError, '6.*24 m'):
            projects.open_project(obj['id'])

    def _legacy(self, **overrides):
        old_inputs = {k:v for k,v in projects.custom_run.DEFAULTS.items()
                      if k not in projects._V4_ADDITIONS}
        old_inputs.update(overrides)
        return form(schema='karina.project.v1', a=old_inputs, revision=3, id='a'*24,
                    run='', updated='2026-12-10T12:06:00+00:00')

    def _legacy_file(self, obj):
        self.directory.mkdir(exist_ok=True)
        old = self.directory / (obj['id']+'.karina.json')
        old.write_text(json.dumps(obj),encoding='utf-8')
        return old

    def test_read_only_legacy_upgrade_and_independent_save(self):
        old = self._legacy()
        portable = projects.validate(old)
        self.assertEqual(portable['schema'],projects.SCHEMA)
        self.assertEqual(portable['a'],projects.custom_run.DEFAULTS)
        self.assertEqual(portable['id'],'')
        self.assertEqual(portable['project_date'], date.today().isoformat())
        self.assertNotIn('mesh_nx', old['a'])
        self.assertFalse(self.directory.exists())
        with self.assertRaises(ValueError):
            projects.validate(dict(old,schema=projects.SCHEMA))
        file = self._legacy_file(old)
        before = file.read_bytes()
        self.assertEqual(projects.list_projects()[0]['id'], old['id'])
        upgraded = projects.open_project(old['id'])
        self.assertEqual(upgraded['schema'], projects.SCHEMA)
        self.assertEqual(upgraded['a'], portable['a'])
        self.assertEqual(list(self.directory.iterdir()),[file])
        revised = projects.save(dict(upgraded, project_date='2026-06-07'))
        self.assertEqual(revised['revision'],4)
        self.assertTrue((self.directory / (old['id']+'.hdpe.json')).exists())
        self.assertEqual(file.read_bytes(), before)
        self.assertEqual(len(projects.list_projects()),1)
        self.assertEqual(projects.open_project(old['id']), revised)
        with self.assertRaises(ValueError):
            projects.save(upgraded)

    def test_changed_material_cannot_reuse_saved_fields(self):
        shutil.copytree(ROOT / 'example', self.root / 'example')
        a = dict(projects.custom_run.DEFAULTS)
        saved = projects.save(form(run='demo', a=a, workspace='rules'))
        self.assertEqual(saved['run'], 'demo')
        preview = projects.custom_run.check(a)
        preview['material']['fem_E_mpa'] = 999.
        self.assertFalse(projects._matches('demo', a, preview))
        other = projects.save(form(run='demo', a=dict(a, fem_E_mpa=795.)))
        self.assertEqual(other['run'], '')
        self.assertIn('warning',other)

    def test_portable_import_is_detached_and_has_no_side_effects(self):
        original = form(schema=projects.SCHEMA, id='a' * 24, run='demo', revision=6,
                        updated='2024-01-01', randomData='ignored')
        record = projects.validate(original)
        self.assertEqual((record['id'], record['revision'], record['run'], record['updated']),
                         ('', 0, '', ''))
        self.assertNotIn('randomData', record)
        self.assertFalse(self.directory.exists())
        self.assertEqual(record['view'], original['view'])
        self.assertEqual(record['a'], original['a'])
        self.assertEqual(projects.save(record)['revision'], 1)
        for obj in (form(), form(schema='karina.project.v100'), {'schema': projects.SCHEMA}):
            with self.assertRaises(ValueError):
                projects.validate(obj)

    def test_stale_revisions_and_concurrent_writers(self):
        initial = projects.save(form())
        with ThreadPoolExecutor(max_workers=2) as pool:
            writers = [pool.submit(projects.save, dict(initial, notes=s)) for s in ('A', 'B')]
        self.assertEqual(sum(f.exception() is None for f in writers), 1)
        self.assertTrue(any(isinstance(f.exception(), ValueError) for f in writers))
        updated = projects.open_project(initial['id'])
        self.assertEqual(updated['revision'], 2)
        self.assertIn(updated['notes'], ('A', 'B'))
        for p in (initial, dict(updated, revision=0), dict(updated, revision=True),
                  dict(updated, id=''), dict(updated, id='0' * 24)):
            with self.assertRaises(ValueError):
                projects.save(p)
        self.assertEqual(projects.open_project(initial['id']), updated)

    def test_atomic_save_failure_preserves_previous_data(self):
        initial = projects.save(form())
        with patch.object(projects.os, 'replace', side_effect=OSError('disk error')):
            with self.assertRaises(ValueError):
                projects.save(dict(initial, notes='changed'))
        self.assertEqual(projects.open_project(initial['id']), initial)
        self.assertFalse(list(self.directory.glob('*.tmp')))
        with patch.object(projects.secrets, 'token_hex', return_value=initial['id']):
            with self.assertRaises(ValueError):
                projects.save(form())
        self.assertEqual(projects.open_project(initial['id']), initial)

    def test_bad_metadata_paths_and_corrupt_files(self):
        for bad in ('../outside', '/tmp/project', r'D:\other', ['x'], 1, None):
            with self.assertRaises(ValueError):
                projects.open_project(bad)
            with self.assertRaises(ValueError):
                projects.save(form(run=bad if bad else '../example'))
            with self.assertRaises(ValueError):
                projects.save(form(id=bad, revision=1))
        saved = projects.save(form(name='.. / Save as / İstanbul'))
        self.assertTrue((self.directory / (saved['id'] + '.hdpe.json')).is_file())
        broken = self.directory / ('d' * 24 + '.hdpe.json')
        broken.write_text('broken', encoding='utf-8')
        self.assertEqual([x['id'] for x in projects.list_projects()], [saved['id']])
        with self.assertRaises(ValueError):
            projects.save(form(id='d' * 24, revision=1))
        self.assertEqual(broken.read_text('utf-8'), 'broken')

    def test_redirected_project_paths_are_refused(self):
        target = self.root / 'unrelated'
        target.mkdir()
        try:
            self.directory.symlink_to(target, target_is_directory=True)
        except (NotImplementedError, OSError):
            self.skipTest('Creating directory links is not permitted on this host.')
        with self.assertRaises(ValueError):
            projects.save(form())
        self.assertEqual(list(target.iterdir()), [])

    def test_input_limits(self):
        self.assertTrue(projects.save(form(name='Ç' * 96, notes='記' * 1500)))
        a = dict(projects.custom_run.DEFAULTS)
        for key, value in [
            ('name', ' '), ('name', 'x' * 97), ('notes', 'x' * 1501), ('name', 'A\nB'),
            ('notes', '\ud800'), ('notes', {}), ('workspace', 'unknown'), ('view', {'a': []}),
            ('view', {'__proto__': 'x'}), ('view', {'title': 'x' * 257}),
            ('view', {'a' + str(i): 1 for i in range(26)}), ('view', {'angle': float('nan')}),
            ('a', {}), ('a', dict(a, model='bad')), ('a', dict(a, pressure_kpa=None)),
            ('a', dict(a, level=True)), ('a', dict(a, mesh_study=1)),
            ('a', dict(a, station_ratio=float('inf'))), ('a', dict(a, anything=1)),
            ('a', dict(a, width_mm=601)), ('a', dict(a, width_mm=10**400)),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                projects.save(form(**{key: value}))

    def test_result_links_and_graceful_missing_files(self):
        shutil.copytree(ROOT / 'example', self.root / 'example')
        saved = projects.save(form(run='demo'))
        self.assertEqual(saved['run'], 'demo')
        self.assertEqual(projects.open_project(saved['id']), saved)
        other = projects.save(form(run='demo', a=dict(saved['a'], thickness_mm=20)))
        self.assertEqual(other['run'], '')
        self.assertIn('warning', other)
        (self.root / 'example' / 'PANEL_RESULTS.zip').unlink()
        reopened = projects.open_project(saved['id'])
        self.assertEqual(reopened['a'], saved['a'])
        self.assertEqual(reopened['run'], '')
        self.assertIn('warning', reopened)

    def test_real_job_integrity(self):
        run = '20261220_184059_21bc009a'
        folder = self.root / 'panel_runs' / run
        shutil.copytree(ROOT / 'example', folder)
        saved = projects.save(form(run=run, workspace='rules'))
        self.assertEqual(saved['run'], run)
        for path in ('input.json', 'result.json', 'status.json', 'PANEL_RESULTS.zip',
                     'manual_NL_M3/field_maps.json'):
            f = folder / path
            original = f.read_bytes()
            # Same length, intentionally different content.
            f.write_bytes(b'!' + original[1:] if path != 'PANEL_RESULTS.zip' else b'broken')
            self.assertEqual(projects.open_project(saved['id'])['run'], '')
            f.write_bytes(original)
        self.assertEqual(projects.open_project(saved['id']), saved)


class EarlierLabel(unittest.TestCase):
    def test_results_saved_with_the_former_irs_label_still_match(self):
        old=[{'name':'RINA'},{'name':'IRS / BKI','thickness_mm':13.9}]
        self.assertEqual([r['name'] for r in projects._current_names(old)],['RINA','IRS'])
        self.assertEqual(old[1]['name'],'IRS / BKI')
        self.assertIsNone(projects._current_names(None))


if __name__ == '__main__':
    unittest.main()
