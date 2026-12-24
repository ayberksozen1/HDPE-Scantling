"""Cross-installation result matching, field retrieval and export identity."""
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import projects
import studio


class ResultIntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / 'example'
        self.archive = self.run / 'PANEL_RESULTS.zip'
        self.selection = 'manual_NL_M3'
        shutil.copytree(ROOT / 'example', self.run)
        for obj, attr, val in ((studio, 'DEMO', self.run), (projects, 'ROOT', self.root)):
            fix = patch.object(obj, attr, val)
            fix.start()
            self.addCleanup(fix.stop)

    def test_sizing_changes_detach_saved_results_but_keep_the_project(self):
        saved = projects.save(dict(name='Project', workspace='rules', a=studio.DEFAULTS, run='demo'))
        preview = studio.check(studio.DEFAULTS)
        preview['rules'][0]['note'] = 'Reworded by another release.'
        with patch.object(projects.custom_run, 'check', return_value=preview):
            self.assertEqual(projects.open_project(saved['id'])['run'], 'demo')
            preview['rules'][0]['thickness_mm'] += 2
            opened = projects.open_project(saved['id'])
            self.assertEqual(opened['a'], studio.DEFAULTS)
            self.assertEqual(opened['run'], '')
            self.assertIn('warning', opened)
            with self.assertRaises(ValueError):
                projects.verified_result(self.run, self.selection)
        self.assertEqual(projects.open_project(saved['id']), saved)

    def test_previously_accepted_zero_response_is_not_reused(self):
        # The summary and the archived summary agree. Checksums alone cannot
        # detect a bad solution produced by a previous version of the solver.
        result = projects._read(self.run / 'result.json')
        result['sets'][0]['w_mid_mm'] = 0.
        studio.writej(self.run / 'result.json', result)
        temp = self.run / 'old.zip'
        with ZipFile(self.archive) as source, ZipFile(temp, 'w', compression=ZIP_DEFLATED) as out:
            for name in source.namelist():
                if name == 'result.json':
                    out.write(self.run / name, name)
                else:
                    out.writestr(name, source.read(name))
        temp.replace(self.archive)
        with self.assertRaises(ValueError):
            projects.verified_result(self.run, self.selection)

    def test_reexport_removes_previous_project_identity_without_modifying_source(self):
        with ZipFile(self.archive, 'a') as z:
            studio.add_identity(z, 'Previous owner', '2025-03-15', 'other')
        before = self.archive.read_bytes()
        output = io.BytesIO()
        studio.export_fem_archive(self.archive, output, 'Kıyıköy', '2026-03-16', self.selection)
        with ZipFile(output) as exported, ZipFile(self.archive) as original:
            self.assertEqual(exported.namelist().count('project_info.json'), 1)
            info = json.loads(exported.read('project_info.json'))
            self.assertEqual(info['project'], 'Kıyıköy')
            self.assertEqual(info['project_date'], '2026-03-16')
            self.assertEqual(info['selected_result'], self.selection)
            for name in original.namelist():
                if name != 'project_info.json':
                    self.assertEqual(original.read(name), exported.read(name))
        self.assertEqual(self.archive.read_bytes(), before)

    def test_map_changed_between_summary_and_selection(self):
        from unittest.mock import Mock
        handler = Mock()
        handler.path_local.return_value = 'api/demo/' + self.selection + '/fields'
        projects.verified_result(self.run)
        studio.Handler.do_GET(handler)
        handler.file.assert_called_once()
        # Simulate a partially synced data directory after opening the run.
        path = self.run / self.selection / 'field_maps.json'
        path.write_bytes(path.read_bytes().replace(b'0.', b'1.', 1))
        handler.reset_mock()
        studio.Handler.do_GET(handler)
        handler.file.assert_not_called()
        self.assertEqual(handler.response.call_args.args[1], 400)


if __name__ == '__main__':
    unittest.main()
