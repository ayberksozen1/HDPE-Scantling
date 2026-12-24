"""Portable input, project persistence and interrupted-worker regressions."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import projects
import studio


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / 'panel_runs' / '20261220_190000_f17e2000'
        self.run.mkdir(parents=True)
        for obj, key, value in ((projects, 'ROOT', self.root), (studio, 'active', None),
                                (studio, 'WORK', self.run.parent)):
            p = patch.object(obj, key, value)
            p.start()
            self.addCleanup(p.stop)

    def form(self):
        a = {k: str(v) if type(v) in (float, int) else v
             for k, v in studio.DEFAULTS.items() if v is not None}
        return dict(a=a, name='Example', workspace='rules', schema=projects.SCHEMA)

    def test_numeric_strings_and_omitted_automatic_overrides(self):
        shutil.copytree(ROOT / 'example', self.root / 'example')
        form = self.form()
        form['a'].update(length_mm=' 6e2 ', level='3.0', fem_nu='.45')
        restored = projects.validate(form)
        self.assertEqual(restored['a'], studio.DEFAULTS)
        self.assertIs(type(restored['a']['level']), int)
        self.assertIs(type(restored['a']['mesh_nx']), int)
        saved = projects.save(dict(form, run='demo'))
        self.assertEqual(saved['run'], 'demo')
        self.assertEqual(projects.open_project(saved['id']), saved)

    def test_numeric_upgrade_preserves_validation(self):
        form = self.form()
        form['a'].update(level='7', mesh_ny='16.0')
        self.assertEqual(projects.validate(form)['a']['mesh_ny'], 16)
        for key, value in (('level', '3.2'), ('mesh_ny', '12.3'), ('mesh_ny', True),
                           ('fem_nu', 'nan'), ('fem_E_mpa', '1e500'), ('mesh_study', 'false')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                projects.validate(dict(form, a=dict(form['a'], **{key: value})))
        del form['a']['width_mm']
        with self.assertRaises(ValueError):
            projects.validate(form)

    def test_legacy_local_date_is_stable(self):
        old = self.form()
        for key in projects._V4_ADDITIONS:
            old['a'].pop(key)
        old.update(schema='karina.project.v1', id='f'*24, revision=2, run='',
                   updated='2024-02-29T03:04:05Z')
        path = self.root / 'projects' / (old['id']+'.karina.json')
        path.parent.mkdir()
        path.write_text(json.dumps(old), encoding='utf-8')
        self.assertEqual(projects.list_projects()[0]['project_date'], '2024-02-29')
        reopened = projects.open_project(old['id'])
        self.assertEqual(reopened['a'], studio.DEFAULTS)
        self.assertEqual(projects.save(reopened)['project_date'], '2024-02-29')
        self.assertEqual(json.loads(path.read_text('utf-8')), old)

    def test_windows_sharing_violation_retries_atomic_update(self):
        record = projects.save(self.form())
        replace = os.replace
        errors = [32, 33]

        def transient(src, dst):
            if errors:
                exc = OSError('File in use')
                exc.winerror = errors.pop()
                raise exc
            return replace(src, dst)

        with patch.object(projects.os, 'replace', side_effect=transient):
            revision = projects.save(dict(record, name='Second revision'))
        self.assertEqual(revision['revision'], 2)
        self.assertEqual(projects.open_project(record['id']), revision)
        self.assertFalse(list((self.root / 'projects').glob('*.tmp')))

    def test_other_session_live_then_interrupted(self):
        # Simulate a separate app process. The worker must own the OS lock
        # while solving, even after its original server has disappeared.
        script = ("import custom_run, studio, sys, time; from pathlib import Path; "
                  "custom_run.solve=lambda d: (studio.writej(d/'status.json',"
                  "dict(status='running')),time.sleep(30)); studio.run_worker(Path(sys.argv[1]))")
        worker = subprocess.Popen([sys.executable, '-B', '-c', script, str(self.run)], cwd=ROOT)
        path = self.run / 'status.json'
        try:
            until = time.monotonic() + 8
            while not path.exists() and worker.poll() is None and time.monotonic() < until:
                time.sleep(.025)
            self.assertTrue(path.exists())
            self.assertEqual(studio.recent_runs(), [])
            self.assertEqual(studio.run_status(self.run)['status'], 'running')
        finally:
            if worker.poll() is None:
                worker.terminate()
            worker.wait(timeout=5)
        self.assertEqual(studio.recent_runs(), [])
        self.assertEqual(projects._read(path)['status'], 'failed')
        self.assertIn('interrupted', studio.run_status(self.run)['message'])

    def test_untracked_or_malformed_status_never_loops_or_modifies_old_files(self):
        path = self.run / 'status.json'
        for raw in ('[broken', '{}', '{"status":"running"}', '{"status":"done"}'):
            path.write_text(raw, encoding='utf-8')
            self.assertEqual(studio.run_status(self.run)['status'], 'failed')
            self.assertEqual(studio.recent_runs(), [])
            self.assertEqual(path.read_text('utf-8'), raw)


if __name__ == '__main__':
    unittest.main()
