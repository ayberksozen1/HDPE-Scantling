"""Contain a single parametric run and its descendants for the progress window.

The short-lived supervisor is the real interpreter behind any venv redirector.
It establishes containment before opening the batch command's stdin gate.
No shell, process-name search, PID files or machine-wide cancellation.
"""
import ctypes
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys


class _WinJob:
    """The monitor owns the only persistent handle. The supervisor joins by name."""

    def __init__(self):
        from ctypes import wintypes as w

        class Limits(ctypes.Structure):
            _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64),
                        ('flags', w.DWORD), ('min_size', ctypes.c_size_t),
                        ('max_size', ctypes.c_size_t), ('process_count', w.DWORD),
                        ('affinity', ctypes.c_size_t), ('priority', w.DWORD),
                        ('scheduling', w.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [('basic', Limits), ('io_counters', ctypes.c_uint64 * 6),
                        ('memory_limits_and_peaks', ctypes.c_size_t * 4)]

        self.kernel = api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateJobObjectW.restype = w.HANDLE
        api.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
        api.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
        api.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        api.CloseHandle.argtypes = [w.HANDLE]
        self.name = 'Local\\HDPE-Scantling-' + secrets.token_hex(24)
        ctypes.set_last_error(0)
        self.handle = api.CreateJobObjectW(None, self.name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                raise RuntimeError('Cannot reserve a private batch job.')
            limits = Extended()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, no breakaway
            if not api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def close(self, stop=False):
        if self.handle is not None:
            handle, self.handle = self.handle, None
            try:
                if stop:
                    self.kernel.TerminateJobObject(handle, 130)
            finally:
                # Also covers a stop before the supervisor joins, or termination failure.
                self.kernel.CloseHandle(handle)

    @staticmethod
    def join(name):
        from ctypes import wintypes as w
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenJobObjectW.restype = api.GetCurrentProcess.restype = w.HANDLE
        api.OpenJobObjectW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
        api.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        api.CloseHandle.argtypes = [w.HANDLE]
        job = api.OpenJobObjectW(1, False, name)  # JOB_OBJECT_ASSIGN_PROCESS
        if not job:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not api.AssignProcessToJobObject(job, api.GetCurrentProcess()):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            # Release before starting any children. Losing the monitor now ends the job.
            api.CloseHandle(job)


class BatchProcess:
    """Use proc.stdout for lines and proc.poll()/wait() for the final exit code.

    The desktop owns the read end of stdout. Keep stdin for stop notifications.
    """

    def __init__(self, argv, cwd):
        if not argv or isinstance(argv, (str, bytes)):
            raise ValueError('A batch command must be a non-empty argument list.')
        self._job = _WinJob() if os.name == 'nt' else None
        try:
            command = [sys.executable, '-I', '-S', '-u', str(Path(__file__).resolve()),
                       self._job.name if self._job else '-', *argv]
            self.proc = subprocess.Popen(
                command, cwd=cwd, shell=False, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', bufsize=1,
                env=dict(os.environ, PYTHONIOENCODING='utf-8'),
                creationflags=subprocess.CREATE_NO_WINDOW if self._job else 0,
                start_new_session=not self._job)
        except BaseException:
            if self._job:
                self._job.close()
            raise

    def stop(self):
        """Signal only this run, without waiting on the UI thread."""
        if self._job:
            self._job.close(stop=True)
        self.proc.stdin.close()

    def close(self):
        """Release containment after completion. The caller owns proc.stdout."""
        if self._job:
            self._job.close()
        self.proc.stdin.close()


def _supervise(name, command):
    windows = os.name == 'nt'
    if windows:
        _WinJob.join(name)
    else:
        import select
        # The monitor holds the only write end. EOF means Stop or monitor exit.
        def stopped(timeout):
            return bool(select.select([0], [], [], timeout)[0])
        if stopped(0):
            return 130

    child = subprocess.Popen(command, stdin=subprocess.PIPE, shell=False,
                             start_new_session=not windows)
    try:
        # Windows descendants inherit the job. The POSIX process group already exists.
        with child.stdin:
            child.stdin.write(b'GO\n')
        if windows:
            return child.wait()
        peek = hasattr(os, 'waitid') and hasattr(os, 'WNOWAIT')
        while True:
            if stopped(.08):
                return 130
            if peek:
                # Reserve the group leader PID until its workers have been signalled.
                status = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if status is None or not status.si_pid:
                    continue
                code = status.si_status
                return code if status.si_code == os.CLD_EXITED else 128 + code
            code = child.poll()
            if code is not None:
                return code if code >= 0 else 128 - code
    finally:
        if not windows and child.returncode is None:
            # A failed coordinator may leave workers behind with open stdout handles.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()


if __name__ == '__main__':
    sys.exit(_supervise(sys.argv[1], sys.argv[2:]))
