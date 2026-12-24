"""Isolated batch regression tests. No production cache, network, or matrix solve."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import execution as ex
import reporting
import run


class BatchFixes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / 'out'
        self.out.mkdir()

    def test_partial_retries_retain_the_last_complete_archive(self):
        target = self.root / 'RESULTS.zip'
        backup = self.root / 'work/RESULTS_previous.zip'
        other = self.root / 'RESULTS.tmp'
        other.write_bytes(b'other work')
        for n in range(3):
            (self.out / 'run.json').write_text(json.dumps(dict(complete=n == 0, attempt=n)))
            reporting._publish(self.out, target)
            with zipfile.ZipFile(target) as z:
                self.assertEqual(json.loads(z.read('run.json'))['attempt'], n)
        with zipfile.ZipFile(backup) as z:
            self.assertEqual(json.loads(z.read('run.json'))['attempt'], 0)
        self.assertEqual(other.read_bytes(), b'other work')
        old = target.read_bytes()
        with patch.object(zipfile.ZipFile, 'testzip', return_value='broken'), self.assertRaises(OSError):
            reporting._publish(self.out, target)
        self.assertEqual(target.read_bytes(), old)

    def test_no_pass_without_matching_verification_files(self):
        checks = dict(passed=True, yan23_data={'curve': {'n_points': 1}})
        for k in ('patch','qlv_integration','LIN','NL'):
            checks[k] = {'passed': True}
        (self.root / 'verification.json').write_text(json.dumps(checks))
        curve = self.root / 'relaxation.csv'
        curve.write_text('group,value\ncurve,1\n')
        record = dict(verification_status='PASS',
                      verification_sha256={k: reporting.digest(self.root/k) for k in reporting.CHECK_FILES})
        errors = []
        self.assertEqual(reporting._copy_checks(self.root,self.out,record,errors), record)
        self.assertFalse(errors)
        curve.write_text('group,value\ncurve,2\n')
        self.assertEqual(reporting._copy_checks(self.root,self.out,record,errors)['verification_status'],
                         'MISSING_OR_INVALID')
        self.assertTrue(errors)
        curve.unlink()
        (self.out / curve.name).unlink()
        self.assertEqual(reporting._copy_checks(self.root,self.out,record,errors)['verification_status'],
                         'MISSING_OR_INVALID')
        self.assertEqual(record['verification_status'], 'PASS')

    def test_collect_reports_partial_and_recovers_invalid_error_json(self):
        work = self.root / 'work'
        work.mkdir()
        state = work / 'last.json'
        plan = run.Plan(run.cases(),'mesh','sample')
        ex.atomic(state, dict(plan.describe(), verification_status='SKIPPED_BY_DESIGN'))
        cache = work / 'cache'
        failed = cache / next(iter(plan.jobs))
        failed.mkdir(parents=True)
        (failed / 'error.json').write_text('null')
        with patch.multiple(run,ROOT=self.root,WORK=work,LAST=state,CACHE=cache), \
             patch.object(sys,'argv',['run.py','collect']), redirect_stdout(io.StringIO()):
            self.assertEqual(run.main(), 2)
        with zipfile.ZipFile(self.root/'MESH_RESULTS.zip') as archive:
            summary = json.loads(archive.read('run.json'))
            self.assertFalse(summary['complete'])
            self.assertEqual(summary['job_states']['ERROR'], 1)
            self.assertEqual(summary['completed_unique_jobs'], 0)

    def test_process_cpu_limit_beats_host_topology(self):
        with patch.object(ex.os,'process_cpu_count',return_value=2,create=True), \
             patch.object(ex.os,'sched_getaffinity',return_value=set(range(96)),create=True), \
             patch.object(ex.cpu_map,'capacity',return_value=48), \
             patch.object(ex,'memory_gib',return_value=100):
            self.assertEqual(ex.resources(40,100)['worker_cap'], 2)

    def test_windows_probe_rejects_outdated_venv(self):
        setup = (ROOT / 'PE100_SETUP.cmd').read_bytes()
        self.assertNotIn(b'\n',setup.replace(b'\r\n',b''))
        probe = next(line for line in setup.decode('ascii').splitlines() if 'from packaging.requirements' in line)
        code = probe.split('-c "',1)[1].rstrip('"')
        for bounds, status in (('numpy>=1',0),('numpy>=9000',1)):
            (self.root / 'requirements.txt').write_text(bounds+'\n')
            result = subprocess.run([sys.executable,'-c',code],cwd=self.root,capture_output=True)
            self.assertEqual(result.returncode, status, result.stderr)


if __name__ == '__main__':
    unittest.main()
