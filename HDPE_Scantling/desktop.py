"""Optional Windows desktop window for HDPE Scantling. Requires no extra Python packages.

Only a browser instance started here with its own throwaway profile may be
controlled. Regular browser tabs are never enumerated by title, moved or closed.
The host owns the local HTTP server and should call shutdown() in a finally block.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit
import ctypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser


def _session(url):
    """Allow only this application's loopback URLs and an optional handoff token."""
    if not isinstance(url, str) or not re.fullmatch(
            r'http://127\.0\.0\.1:[0-9]{1,5}/[A-Za-z0-9_-]+/'
            r'(?:#handoff=[A-Za-z0-9_-]{1,128})?', url):
        raise ValueError('Use the current local HDPE Scantling address.')
    if not urlsplit(url).port:
        raise ValueError('Missing local server port.')
    return url.partition('#')[0]


def _installed_browser():
    # Resolve known installed binaries. Do not execute a browser found in the
    # working directory or a bare command found by shell lookup.
    if os.name != "nt":
        return None
    for vendor, name in (('Microsoft/Edge', 'msedge.exe'), ('Google/Chrome', 'chrome.exe')):
        for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
            root = os.environ.get(key)
            if root:
                path = Path(root) / vendor / 'Application' / name
                if path.is_absolute() and path.is_file():
                    return path
    return None


def _half(rect, side):
    left, top, right, bottom = rect
    middle = (left + right) // 2
    return ((left, top, middle, bottom) if side == 'left'
            else (middle, top, right, bottom))


def _rectangle(r):
    return r.left, r.top, r.right, r.bottom


def _tab(url):
    try:
        return bool(webbrowser.open(url, new=2))
    except (OSError, webbrowser.Error):
        return False


def _remove_profile(directory):
    # Chromium can hold cache files briefly while exiting.
    for pause in (0, .08, .2, .4, .8):
        time.sleep(pause)
        try:
            shutil.rmtree(directory)
            return
        except FileNotFoundError:
            return
        except OSError:
            pass
    print('HDPE Scantling could not finish removing its temporary browser directory:', directory)


def _bind_lifetime(proc):
    """Where allowed, also close the dedicated app if the host exits abruptly.

    Use the handle from this exact Popen. No PID-based process lookup. The
    silent-breakaway flag keeps external viewers and other children outside
    the job. The regular shutdown path requests WM_CLOSE and waits first.
    """
    handle = getattr(proc, '_handle', None)
    if os.name != 'nt' or not isinstance(handle, int):
        return None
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

    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.CloseHandle.argtypes = [w.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if job:
        attached = False
        try:
            limits = Extended()
            limits.basic.flags = 0x2000 | 0x1000  # KILL_ON_JOB_CLOSE | SILENT_BREAKAWAY_OK
            if (k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
                    and k.AssignProcessToJobObject(job, handle)):
                attached = True
                return lambda: k.CloseHandle(job)
        finally:
            if not attached:
                k.CloseHandle(job)
    return None


class _Windows:
    """Typed user32 bindings. HWND, LPARAM and handles must be pointer sized."""

    def __init__(self):
        from ctypes import wintypes as w

        self.ui = ctypes.WinDLL('user32', use_last_error=True)
        self.callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        self.rect = w.RECT

        class MonitorInfo(ctypes.Structure):
            _fields_ = [('size', w.DWORD), ('monitor', w.RECT),
                        ('work', w.RECT), ('flags', w.DWORD)]
        self.info = MonitorInfo
        self.saved_rect = None

        def api(name, result, *args):
            f = getattr(self.ui, name)
            f.restype, f.argtypes = result, args
            return f

        self.enumerate = api('EnumWindows', w.BOOL, self.callback, w.LPARAM)
        self.pid = api('GetWindowThreadProcessId', w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
        self.owner = api('GetWindow', w.HWND, w.HWND, w.UINT)
        self.visible = api('IsWindowVisible', w.BOOL, w.HWND)
        self.iconic = api('IsIconic', w.BOOL, w.HWND)
        self.zoomed = api('IsZoomed', w.BOOL, w.HWND)
        self.window_class = api('GetClassNameW', ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
        self.title = api('GetWindowTextW', ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
        self.monitor = api('MonitorFromWindow', w.HANDLE, w.HWND, w.DWORD)
        self.monitor_info = api('GetMonitorInfoW', w.BOOL, w.HANDLE, ctypes.POINTER(MonitorInfo))
        self.bounds = api('GetWindowRect', w.BOOL, w.HWND, ctypes.POINTER(w.RECT))
        self.show = api('ShowWindowAsync', w.BOOL, w.HWND, ctypes.c_int)
        self.position = api('SetWindowPos', w.BOOL, w.HWND, w.HWND, *([ctypes.c_int]*4), w.UINT)
        self.post = api('PostMessageW', w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.dpi = (api('SetThreadDpiAwarenessContext', w.HANDLE, w.HANDLE)
                    if hasattr(self.ui, 'SetThreadDpiAwarenessContext') else None)

    @contextmanager
    def pixels(self):
        # Windows 10+ per-monitor awareness, scoped to this request thread.
        old = self.dpi(-4) if self.dpi else None
        try:
            yield
        finally:
            if old:
                self.dpi(old)

    def owned(self, proc, hwnd):
        if not hwnd or proc.poll() is not None:
            return False
        pid = ctypes.c_ulong()
        self.pid(hwnd, ctypes.byref(pid))
        if pid.value != proc.pid or self.owner(hwnd, 4):  # GW_OWNER
            return False
        buf = ctypes.create_unicode_buffer(128)
        self.window_class(hwnd, buf, len(buf))
        return buf.value in ('Chrome_WidgetWin_0', 'Chrome_WidgetWin_1')

    def find(self, proc):
        found = []

        @self.callback
        def visit(hwnd, data):
            if self.owned(proc, hwnd) and self.visible(hwnd):
                title = ctypes.create_unicode_buffer(512)
                self.title(hwnd, title, len(title))
                if re.search(r'\bHDPE\s+Scantling\b', title.value, re.IGNORECASE):
                    found.append(hwnd)
                    return False
            return True

        self.enumerate(visit, 0)
        return found[0] if found else None

    def geometry(self, hwnd):
        info, rect = self.info(), self.rect()
        info.size = ctypes.sizeof(info)
        monitor = self.monitor(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not (monitor and self.monitor_info(monitor, ctypes.byref(info))
                and self.bounds(hwnd, ctypes.byref(rect))):
            raise ValueError('Windows could not read the current display area.')
        return _rectangle(rect), _rectangle(info.work)

    def mode(self, hwnd):
        if self.iconic(hwnd):
            return 'minimized'
        if self.zoomed(hwnd):
            return 'maximized'
        with self.pixels():
            rect, area = self.geometry(hwnd)
        for side in ('left', 'right'):
            if all(abs(a-b) <= 12 for a,b in zip(rect, _half(area, side))):
                return side
        return 'window'

    def command(self, proc, hwnd, cmd):
        if not self.owned(proc, hwnd):
            raise ValueError('The HDPE Scantling window is unavailable.')
        if cmd == 'close':
            if not self.post(hwnd, 0x0010, 0, 0):  # WM_CLOSE, respects leave prompts
                raise ValueError('Close HDPE Scantling with the Windows title bar.')
            return
        if cmd in ('maximize', 'minimize'):
            if not self.show(hwnd, 3 if cmd == 'maximize' else 6):
                raise ValueError('Use the Windows title bar to resize HDPE Scantling.')
            return
        if cmd not in ('left', 'right', 'restore'):
            raise ValueError('Unsupported window action.')
        original = self.mode(hwnd)
        if original in ('maximized', 'minimized'):
            if not self.show(hwnd, 9):  # SW_RESTORE
                raise ValueError('Restore HDPE Scantling with the Windows title bar.')
            for _ in range(40):
                if not self.zoomed(hwnd) and not self.iconic(hwnd):
                    break
                time.sleep(.015)
        with self.pixels():
            rect, area = self.geometry(hwnd)
            if cmd == 'restore':
                target, self.saved_rect = self.saved_rect, None
                if target is None:
                    return
                # A monitor may have been unplugged between snap and restore.
                if (min(target[2], area[2]) <= max(target[0], area[0]) or
                        min(target[3], area[3]) <= max(target[1], area[1])):
                    target = (area[0]+40,area[1]+40,area[2]-40,area[3]-40)
            else:
                if original == 'window' or self.saved_rect is None:
                    self.saved_rect = rect
                target = _half(area, cmd)
            l,t,r,b = target
            # SWP_ASYNCWINDOWPOS | SWP_NOZORDER | SWP_NOACTIVATE.
            if not self.owned(proc, hwnd) or not self.position(hwnd, None, l,t,r-l,b-t,0x4014):
                raise ValueError('Use Windows Snap to position HDPE Scantling.')


class Desktop:
    """One local session. Watch closed only for exit of the dedicated window."""

    def __init__(self):
        self.closed = threading.Event()
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._mode, self._message = 'browser', ''
        self._session = self._proc = self._hwnd = self._win = self._thread = None
        self._profile = self._release_job = None

    def _browser(self, url, message):
        self._mode, self._message = 'browser', message
        if not _tab(url):
            self._message = 'Open the local address printed in the console.'
            print(self._message, flush=True)

    def launch(self, url):
        """Call before serve_forever. Window discovery must not block HTTP startup."""
        with self._lock:
            if self._session or self._stop.is_set():
                raise ValueError('This desktop session was already started or stopped.')
            self._session = _session(url)
            exe = _installed_browser()
            if exe is None:
                self._browser(url, 'Browser mode. Use the operating system window controls.')
                return
            try:
                self._win = _Windows()
                self._profile = tempfile.mkdtemp(prefix='HDPE_Scantling-')
                args = [str(exe), '--user-data-dir='+self._profile, '--app='+url,
                        '--no-first-run', '--no-default-browser-check',
                        '--disable-background-mode', '--disable-sync']
                self._proc = subprocess.Popen(args, shell=False, stdin=subprocess.DEVNULL,
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, AttributeError):
                if self._profile:
                    _remove_profile(self._profile)
                self._browser(url, 'Desktop window unavailable. Opened in your browser.')
                return
            # Some managed desktops disallow a second job object. Keep the
            # regular graceful shutdown and cleanup path in either case.
            with suppress(OSError, AttributeError, ctypes.ArgumentError):
                self._release_job = _bind_lifetime(self._proc)
            self._mode = 'starting'
            self._thread = threading.Thread(target=self._watch, args=(url,),
                                            name='HDPE Scantling window', daemon=True)
            try:
                self._thread.start()
            except RuntimeError:
                self._thread = None
                self._release()
                self._browser(url, 'Desktop monitoring unavailable. Using your browser.')

    def status(self):
        with self._lock:
            mode = self._mode
            if self._hwnd and mode == 'window':
                if self._win.owned(self._proc, self._hwnd):
                    with suppress(OSError, ValueError):
                        mode = self._win.mode(self._hwnd)
                else:
                    mode = 'closed'
            return dict(native=mode not in ('browser','starting','closed'),
                        mode=mode, message=self._message)

    def action(self, command, url=None):
        """The caller supplies a trusted, same-session destination for tab transfer."""
        with self._lock:
            if command not in ('maximize','minimize','restore','left','right','close','tab'):
                raise ValueError('Unknown HDPE Scantling window action.')
            if self._mode != 'window' or not self._win.owned(self._proc, self._hwnd):
                raise ValueError('Use the operating system window controls in browser mode.')
            if command == 'tab':
                destination = self._session if url is None else url
                if _session(destination) != self._session:
                    raise ValueError('The destination must be in this HDPE Scantling session.')
                if not _tab(destination):
                    raise ValueError('The default browser could not open the project.')
                self._mode = 'browser'
                self._message = 'The project is open in your browser. Keep the console running.'
                with suppress(ValueError, OSError):
                    self._win.command(self._proc, self._hwnd, 'close')
            else:
                self._win.command(self._proc, self._hwnd, command)
                # Win32 posts these operations to Chromium's UI thread.
                if command in ('left','right','maximize','minimize'):
                    target = command + 'd' if command in ('maximize','minimize') else command
                    for _ in range(10):
                        if self.status()['mode'] == target:
                            break
                        time.sleep(.015)
            return self.status()

    def _watch(self, url):
        found = False
        deadline = time.monotonic() + 30
        try:
            while not self._stop.wait(.2) and self._proc.poll() is None:
                if found:
                    if not self._win.owned(self._proc, self._hwnd):
                        break
                else:
                    hwnd = self._win.find(self._proc)
                    if hwnd:
                        with self._lock:
                            self._hwnd, self._mode = hwnd, 'window'
                            found = True
                    elif time.monotonic() >= deadline:
                        break
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                if found and self._mode != 'browser':
                    self._mode = 'closed'
                    self.closed.set()
                elif not found and not self._stop.is_set():
                    self._browser(url, 'Desktop launch unavailable. Using your browser.')
            self._release()

    def _release(self):
        proc = self._proc
        try:
            if proc.poll() is None:
                if self._hwnd:
                    with suppress(ValueError, OSError):
                        self._win.command(proc, self._hwnd, 'close')
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    # Only the dedicated temporary-profile process belongs to us.
                    with suppress(OSError):
                        proc.terminate()
                    with suppress(subprocess.TimeoutExpired, OSError):
                        proc.wait(timeout=2)
        finally:
            if self._release_job:
                self._release_job()
                self._release_job = None
            _remove_profile(self._profile)

    def shutdown(self):
        """Called from the hosting server's finally block, including on Ctrl+C."""
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=7)
