"""Portable regression checks for the optional Windows desktop controller.

These tests mock the OS and never launch a process or move a real window.
"""
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop

URL = 'http://127.0.0.1:39531/hello_world-01/'


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.api = object.__new__(desktop._Windows)
        self.api.dpi = None
        self.api.saved_rect = None
        self.proc = Mock(pid=144, poll=Mock(return_value=None))

    def test_lifetime_guard_uses_only_launched_handle(self):
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                kernel = Mock()
                kernel.CreateJobObjectW.return_value = 120
                kernel.AssignProcessToJobObject.return_value = allowed
                with patch.object(desktop.os,'name','nt'), patch.object(
                        desktop.ctypes, 'WinDLL',return_value=kernel,create=True):
                    finish = desktop._bind_lifetime(Mock(_handle=442))
                kernel.AssignProcessToJobObject.assert_called_once_with(120,442)
                self.assertEqual(kernel.SetInformationJobObject.call_args.args[2]._obj.basic.flags,0x3000)
                if allowed:
                    kernel.CloseHandle.assert_not_called()
                    finish()
                else:
                    self.assertIsNone(finish)
                kernel.CloseHandle.assert_called_once_with(120)

    def test_only_our_process_class_and_unowned_window(self):
        w = self.api
        w.pid = lambda handle, ptr: setattr(ptr._obj, 'value', handle)
        w.owner = lambda handle, flag: 0
        w.window_class = lambda handle, buf, size: setattr(buf, 'value', 'Chrome_WidgetWin_1')
        self.assertTrue(w.owned(self.proc, 144))
        self.assertFalse(w.owned(self.proc, 37))
        w.owner = lambda handle, flag: 9
        self.assertFalse(w.owned(self.proc, 144))
        w.owner = lambda handle, flag: 0
        w.window_class = lambda handle, buf, size: setattr(buf, 'value', 'OtherWindow')
        self.assertFalse(w.owned(self.proc, 144))
        self.proc.poll.return_value = 0
        self.assertFalse(w.owned(self.proc, 144))

    def test_window_search_does_not_read_other_process_titles(self):
        w = self.api
        w.owned = lambda proc, h: h > 10
        w.visible = lambda h: h != 11
        w.callback = lambda f: f
        w.enumerate = lambda visit, data: all(visit(h, data) for h in range(10,15))
        seen = []
        def title(h, buf, size):
            seen.append(h)
            buf.value = '* HDPE Scantling · 9 m workboat | Panel FEM' if h == 13 else 'PE100'
        w.title = title
        self.assertEqual(w.find(self.proc), 13)
        self.assertEqual(seen, [12, 13])

    def test_odd_split_negative_coordinates_and_taskbar(self):
        work = (-1775,-83,0,904)
        self.assertEqual(desktop._half(work,'left'),(-1775,-83,-888,904))
        self.assertEqual(desktop._half(work,'right'),(-888,-83,0,904))

    def test_window_commands_and_original_size_after_both_snaps(self):
        w, proc = self.api, self.proc
        w.owned = lambda p, h: p is proc and h == 28
        w.show = Mock(return_value=1)
        w.post = Mock(return_value=1)
        w.iconic = w.zoomed = lambda h: False
        work, original = (-1700,24,0,1010), (-1410,60,-240,881)
        rect = list(original)
        w.geometry = lambda h: (tuple(rect), work)
        def move(h, insert_after, x, y, width, height, flags):
            rect[:] = x, y, x + width, y + height
            return True
        w.position = move
        for action in ('left','right','restore','maximize','minimize','close'):
            w.command(proc, 28, action)
            if action in ('left','right'):
                self.assertEqual(w.mode(28), action)
        self.assertEqual(tuple(rect), original)
        self.assertEqual([x.args for x in w.show.call_args_list], [(28,3),(28,6)])
        w.post.assert_called_once_with(28,16,0,0)
        with self.assertRaises(ValueError):
            w.command(proc, 29, 'close')
        with self.assertRaises(ValueError):
            w.command(proc, 28, 'bad')
        self.assertEqual(w.post.call_count, 1)


class LauncherTests(unittest.TestCase):
    def test_graphical_launcher_uses_shared_setup_and_unified_entry(self):
        root = Path(__file__).resolve().parents[1]
        graphical = [p for p in root.glob('*.bat') if b'studio.py' in p.read_bytes()]
        self.assertEqual([p.name for p in graphical], ['HDPE_SCANTLING.bat'])
        scripts = [graphical[0],root/'PE100_SETUP.cmd']
        for script in scripts:
            data = script.read_bytes()
            self.assertTrue(data.isascii())
            self.assertTrue(data.endswith(b'\r\n'))
            self.assertNotIn(b'\n',data.replace(b'\r\n', b''))
        bat, setup = [p.read_text(encoding='ascii') for p in scripts]
        self.assertIn('set "PE100_LAUNCHER=HDPE_SCANTLING"', bat)
        self.assertIn('pushd "%~dp0"', bat)
        self.assertIn('call ".\\PE100_SETUP.cmd"', bat)
        self.assertIn('if not defined PE100_LAUNCHER goto manual', setup)
        self.assertIn('set "PE100_PY=.venv\\Scripts\\python.exe"', setup)
        self.assertEqual([line for line in bat.splitlines() if line.startswith('"%PE100_PY%"')],
                         ['"%PE100_PY%" -u "studio.py"'])
        self.assertNotIn('batch_window.py',bat)
        self.assertNotIn('batch_process.py',bat)
        self.assertNotIn('study.py',bat)
        self.assertIn('Research use only.',bat)
        self.assertIn('6-24 m',bat)
        for rel in ('engine.py','fe/fem.py','studio.py','web/index.html','requirements.txt'):
            self.assertTrue((root/rel).is_file(),rel)


class DesktopTests(unittest.TestCase):
    def test_local_session_only(self):
        self.assertEqual(desktop._session(URL), URL)
        self.assertEqual(desktop._session(URL+'#handoff=x_00-1'),URL)
        for url in ('https://example.com', 'file:///path', 'http://127.0.0.1:70000/id/',
                    URL+'other.html',URL+'?redirect=example',URL+'../new/',URL+'api/test',
                    URL+'#handoff=', URL+'#handoff=A&b=2', URL+'#project=abc',
                    URL+'#javascript:bad', URL+'#abc\n', URL.replace('127.0.0.1','localhost'),
                    URL.replace('127.0.0.1','127.0.0.1@not-local'), None):
            with self.subTest(url=url), self.assertRaises(ValueError):
                desktop._session(url)

    def test_normal_browser_uncontrolled(self):
        d = desktop.Desktop()
        with patch.object(desktop,'_installed_browser',return_value=None), \
                patch.object(desktop.webbrowser,'open',return_value=True) as launch:
            d.launch(URL)
            launch.assert_called_once_with(URL, new=2)
            self.assertFalse(d.status()['native'])
            self.assertEqual(d.status()['mode'],'browser')
            for cmd in ('maximize','minimize','restore','left','right','close','tab','invalid'):
                with self.assertRaises(ValueError):
                    d.action(cmd)
            with self.assertRaises(ValueError):
                d.launch(URL)
            self.assertFalse(d.closed.is_set())
            d.shutdown()

    def setUp(self):
        self.d = desktop.Desktop()
        self.addCleanup(self.d.shutdown)

    def start_window(self, found=True, exited=False):
        api = Mock()
        alive = threading.Event()
        if not exited:
            alive.set()
        api.owned.side_effect = lambda p,h: alive.is_set() and h==45
        api.find.return_value = 45 if found else None
        api.mode.return_value = 'window'
        api.command.side_effect = lambda p,h,c: alive.clear() if c=='close' else None
        proc = Mock()
        proc.poll.side_effect = lambda: None if alive.is_set() else 0
        proc.terminate.side_effect = alive.clear
        def wait(timeout):
            if alive.is_set():
                raise subprocess.TimeoutExpired('mock browser',timeout)
        proc.wait.side_effect = wait
        with patch.object(desktop,'_installed_browser',return_value='edge.exe'), \
                patch.object(desktop,'_Windows',return_value=api), \
                patch.object(subprocess,'Popen',return_value=proc) as start:
            self.d.launch(URL)
            args = start.call_args.args[0]
            self.assertIn('--user-data-dir='+self.d._profile,args)
            self.assertIn('--app='+URL,args)
            self.assertFalse(start.call_args.kwargs['shell'])
        if found and not exited:
            end = time.monotonic() + 3
            while self.d.status()['mode'] == 'starting' and time.monotonic() < end:
                time.sleep(.025)
            self.assertTrue(self.d.status()['native'])
        return api, proc

    def test_close_event_and_profile_cleanup(self):
        api, proc = self.start_window()
        dest = self.d._profile
        self.assertTrue(os.path.isdir(dest))
        self.d.action('left')
        api.command.assert_called_once_with(proc,45,'left')
        self.d.action('close')
        self.assertTrue(self.d.closed.wait(2))
        self.d.shutdown()
        self.assertFalse(os.path.exists(dest))
        self.assertFalse(self.d.status()['native'])

    def test_successful_handoff_retains_server(self):
        api, proc = self.start_window()
        dest = URL+'#handoff=abc_123'
        with patch.object(desktop,'_tab',return_value=True) as opener:
            for other in (dest.replace('39531','29531'),dest.replace('hello','other')):
                with self.assertRaises(ValueError):
                    self.d.action('tab',url=other)
            opener.assert_not_called()
            self.assertEqual(self.d.action('tab',url=dest)['mode'],'browser')
            opener.assert_called_once_with(dest)
            api.command.assert_called_once_with(proc,45,'close')
        self.d.shutdown()
        self.assertFalse(self.d.closed.is_set())
        self.assertFalse(os.path.exists(self.d._profile))

    def test_failed_handoff_preserves_window(self):
        api, proc = self.start_window()
        with patch.object(desktop,'_tab',return_value=False):
            with self.assertRaises(ValueError):
                self.d.action('tab',url=URL)
            self.assertTrue(self.d.status()['native'])
            api.command.assert_not_called()
        self.d.shutdown()
        self.assertFalse(os.path.exists(self.d._profile))

    def test_startup_process_exits_fallback(self):
        with patch.object(desktop,'_tab',return_value=True) as opener:
            self.start_window(found=False,exited=True)
            self.d._thread.join(timeout=3)
            opener.assert_called_once_with(URL)
            self.assertEqual(self.d.status()['mode'],'browser')
            self.assertFalse(self.d.closed.is_set())
            self.assertFalse(os.path.exists(self.d._profile))

    def test_failed_browser_start_cleans_up(self):
        with patch.object(desktop, '_installed_browser', return_value='chrome.exe'), \
                patch.object(desktop, '_Windows'), \
                patch.object(subprocess,'Popen',side_effect=OSError('unavailable')), \
                patch.object(desktop, '_tab', return_value=True) as launch:
            self.d.launch(URL)
            self.assertEqual(self.d.status()['mode'],'browser')
            launch.assert_called_once_with(URL)
            self.assertFalse(os.path.exists(self.d._profile))
            self.assertFalse(self.d.closed.is_set())

    def test_shutdown_during_window_discovery(self):
        with patch.object(desktop,'_tab') as opener:
            api,proc = self.start_window(found=False)
            self.d.shutdown()
            opener.assert_not_called()
            self.assertFalse(os.path.exists(self.d._profile))
            proc.terminate.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
