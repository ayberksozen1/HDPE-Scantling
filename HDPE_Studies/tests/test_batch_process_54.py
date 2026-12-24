"""Integration checks for the batch window's private process tree."""
import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from batch_process import BatchProcess, _WinJob


# A worker writes to a heartbeat file, with neither output nor a console window.
WORKER = """
from pathlib import Path
import time
while True:
    with Path('heartbeat').open('ab') as stream:
        stream.write(b'*')
    time.sleep(.025)
"""
COORDINATOR = """
import subprocess, sys, time
from pathlib import Path
if sys.stdin.readline() != 'GO\\n' or sys.stdin.read():
    sys.exit(12)
subprocess.Popen([sys.executable, '-u', '-c', %r])
print('Worker launched')
time.sleep(30)
""" % WORKER


class BatchProcessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='HDPE test & ')
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    @staticmethod
    def wait_for(heartbeat):
        deadline = time.monotonic() + 8
        while not heartbeat.exists() or heartbeat.stat().st_size < 3:
            if time.monotonic() > deadline:
                raise AssertionError('The test worker did not start.')
            time.sleep(.03)

    def start(self, command, folder):
        run = BatchProcess([sys.executable, '-u', '-c', command], folder)
        def finish():
            run.stop()
            run.proc.wait(timeout=6)
            run.close()
            run.proc.stdout.close()
        self.addCleanup(finish)
        return run

    def test_gate_utf8_and_nonzero_exit(self):
        run = self.start("""import sys
print(repr(sys.stdin.readline()), sys.stdin.read() == '')
print('Ölçüm × 2', file=sys.stderr)
sys.exit(17)""", self.folder)
        self.assertEqual(run.proc.wait(timeout=6), 17)
        run.close()
        self.assertEqual(run.proc.stdout.read().splitlines(), ["'GO\\n' True", 'Ölçüm × 2'])

    def test_stop_with_parallel_runs(self):
        other = self.folder / 'independent'
        other.mkdir()
        a = self.start(COORDINATOR, self.folder)
        self.start(COORDINATOR, other)
        first, second = self.folder / 'heartbeat', other / 'heartbeat'
        self.wait_for(first)
        self.wait_for(second)
        a.stop()
        a.stop()
        self.assertNotEqual(a.proc.wait(timeout=6), 0)
        a.close()
        time.sleep(.1)
        n1, n2 = first.stat().st_size, second.stat().st_size
        time.sleep(.3)
        self.assertEqual(n1, first.stat().st_size)
        self.assertGreater(second.stat().st_size, n2)

    def test_unexpected_monitor_exit(self):
        # The owner exits immediately without a finally block or an explicit stop.
        command = """import os, sys, time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from batch_process import BatchProcess
r=BatchProcess([sys.executable,'-u','-c',sys.argv[2]], Path.cwd())
deadline=time.monotonic()+7
while not Path('heartbeat').exists():
    if time.monotonic()>deadline or r.proc.poll() is not None:
        os._exit(5)
    time.sleep(.02)
os._exit(0)"""
        outer = subprocess.run([sys.executable, '-c', command, str(ROOT), COORDINATOR],
                               cwd=self.folder, timeout=12)
        self.assertEqual(outer.returncode, 0)
        time.sleep(.4)
        beat = self.folder / 'heartbeat'
        size = beat.stat().st_size
        time.sleep(.3)
        self.assertEqual(size, beat.stat().st_size)

    def test_stop_before_startup(self):
        run = self.start(COORDINATOR, self.folder)
        run.stop()
        self.assertNotEqual(run.proc.wait(timeout=6), 0)

    def test_windows_job_has_no_worker_breakaway(self):
        api = Mock()
        api.CreateJobObjectW.return_value = 901
        api.OpenJobObjectW.return_value = 902
        api.GetCurrentProcess.return_value = 906
        with patch.object(ctypes, 'WinDLL', return_value=api, create=True), \
             patch.object(ctypes, 'set_last_error', create=True), \
             patch.object(ctypes, 'get_last_error', return_value=0, create=True):
            job = _WinJob()
            limits = api.SetInformationJobObject.call_args.args[2]._obj
            self.assertEqual(limits.basic.flags, 0x2000)
            _WinJob.join(job.name)
            api.AssignProcessToJobObject.assert_called_once_with(902, 906)
            api.CloseHandle.assert_called_once_with(902)
            job.close(stop=True)
            job.close()
            api.TerminateJobObject.assert_called_once_with(901, 130)
            self.assertEqual(api.CloseHandle.call_count, 2)
            api.CloseHandle.assert_called_with(901)

    def test_windows_managed_desktop_refusing_assignment_fails_closed(self):
        api = Mock()
        api.OpenJobObjectW.return_value = 256
        api.AssignProcessToJobObject.return_value = False
        with patch.object(ctypes, 'WinDLL', return_value=api, create=True), \
             patch.object(ctypes, 'WinError', return_value=OSError('Job assignment denied'), create=True), \
             patch.object(ctypes, 'get_last_error', return_value=5, create=True):
            with self.assertRaisesRegex(OSError, 'Job assignment denied'):
                _WinJob.join('demo')
            api.CloseHandle.assert_called_once_with(256)


if __name__ == '__main__':
    unittest.main()
