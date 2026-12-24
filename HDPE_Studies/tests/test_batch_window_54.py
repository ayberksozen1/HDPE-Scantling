"""Checks that do not require a display. See batch_window_desktop.py for a live test."""
import io
from pathlib import Path
import queue
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import time
import contextlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import batch_window as ui


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.archive=Path(temp.name)/'RESULTS.zip'

    def test_completion_requires_new_confirmation_and_file(self):
        for code,phase,exists,name in ((0,'packaging',True,self.archive.name),
                                      (2,'complete',True,self.archive.name),
                                      (0,'complete',False,self.archive.name),
                                      (0,'complete',True,'other.zip')):
            if exists:self.archive.touch()
            else:self.archive.unlink(missing_ok=True)
            state=ui.Progress(phase=phase,done=4,total=4,archive=name)
            self.assertLess(state.percent,100)
            self.assertNotEqual(state.finish(code,self.archive),0)
            self.assertFalse(state.success)
            self.assertLess(state.percent,100)
        self.archive.touch()
        state=ui.Progress(phase='complete',done=4,total=4,archive=self.archive.name)
        self.assertEqual(state.finish(0,self.archive),0)
        self.assertEqual(state.percent,100)

    def test_validation_progress_requires_a_completed_archive(self):
        state=ui.Progress()
        for i in range(1,8):
            state.update(dict(phase='verifying',checks_done=i,checks_total=7))
            self.assertAlmostEqual(state.percent,100*i/9)
        state.update(dict(phase='packaging'))
        self.assertAlmostEqual(state.percent,100*8/9)
        archive=self.archive.with_name('VALIDATION_RESULTS.zip')
        archive.touch()
        state.update(dict(phase='complete',archive=archive.name))
        self.assertLess(state.percent,100.)
        self.assertEqual(state.finish(0,archive),0)
        self.assertEqual(state.percent,100.)

    def test_fraction_and_cached_jobs(self):
        state=ui.Progress()
        self.assertEqual(state.percent,0)
        state.update(dict(phase='checking',total=744,done=186,cached=186))
        self.assertEqual(state.percent,25.)
        state.update(dict(phase='solving',active=2,failed=3,running=['A','B']))
        self.assertEqual((state.percent,state.cached,state.running),(25.,186,('A','B')))
        state.update(dict(phase='solving',done=372,failed=3,active=0))
        self.assertEqual((state.percent,state.running),(50.,()))
        self.assertEqual(ui.elapsed(36*3600+2*60+17),'36:02:17')

    def test_estimate_ignores_cache_and_non_solver_phases(self):
        s=ui.Progress(phase='solving',done=125,total=175,cached=100,active=15)
        self.assertEqual(ui.estimate_remaining(s,40),'00:01:20')
        self.assertEqual(ui.estimate_remaining(s,5),'')
        s.phase='checking'
        self.assertEqual(ui.estimate_remaining(s,40),'')
        s.phase='solving'
        s.done=s.cached
        self.assertEqual(ui.estimate_remaining(s,40),'')

    def test_stop_wins_race_with_completion(self):
        self.archive.touch()
        state=ui.Progress(phase='stopping',stopping=True,total=78)
        state.update(dict(phase='complete',done=78,archive='RESULTS.zip'))
        self.assertEqual(state.phase,'stopping')
        self.assertEqual(state.finish(0,self.archive),130)
        self.assertEqual(state.phase,'stopped')
        self.assertLess(state.percent,100)
        state.update(dict(phase='solving',done=42))
        self.assertEqual(state.done,78)

    def test_text_reader_distinguishes_events_and_logs(self):
        stream=io.StringIO('One line\n@HDPE {"phase":"checking"}\n@HDPE invalid\n')
        items=queue.SimpleQueue()
        ui.read_output(stream,items)
        self.assertEqual([items.get_nowait() for _ in range(4)],
                         [('log','One line'),('update',dict(phase='checking')),('log','@HDPE invalid'),('eof',None)])

    def test_stop_keeps_window_and_close_waits_for_worker_exit(self):
        app=object.__new__(ui.BatchWindow)
        app.root=Mock()
        app.state=ui.Progress(phase='solving',total=4,done=2)
        app.proc=Mock()
        app.proc.proc.poll.return_value=None
        app.closing=False
        app.exit_btn=Mock()
        app.stop_btn=Mock()
        app.show=Mock()
        app.note=Mock()
        app.folder=self.archive.parent
        app.target=self.archive.name
        app.stop()
        self.assertFalse(app.closing)
        self.assertTrue(app.state.stopping)
        app.close()
        self.assertTrue(app.closing)
        app.proc.stop.assert_called_once()
        app.root.destroy.assert_not_called()
        app.finish(130)
        app.root.destroy.assert_called_once()

    def test_single_manual_launcher(self):
        scripts = [p for p in ROOT.glob('*.bat') if b'batch_window.py' in p.read_bytes()]
        self.assertEqual([p.name for p in scripts],['HDPE_STUDIES.bat'])
        data=scripts[0].read_bytes()
        self.assertNotIn(b'studio.py',data)
        self.assertNotIn(b'desktop.py',data)
        self.assertNotIn(b'index.html',data)
        self.assertNotIn('open_studio',vars(ui.BatchWindow))
        self.assertNotIn(b'\n',data.replace(b'\r\n',b''))
        self.assertEqual([line for line in data.decode('ascii').splitlines() if line.startswith('"%PE100_PY%"')],
                         ['"%PE100_PY%" -u "batch_window.py"'])
        self.assertNotIn(b'PE100_HEADLESS',data)
        self.assertEqual(ui.parse_args([]).mode,'all')
        self.assertEqual(set(ui.STUDIES),{'all','all-simple','matrix','mesh','validation','sensitivity'})
        for mode in ui.STUDIES:
            base,_,support=mode.partition('-')
            self.assertEqual(ui.command(ui.parse_args([mode]))[3:],[base,'--monitored','--workers','auto',
                                                                     *(['--support',support] if support else [])])
        self.assertEqual(ui.parse_args(['--workers','46']).workers,46)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            ui.parse_args(['--workers','47'])

    def test_zero_panel_jobs_is_valid_only_for_validation(self):
        for archive,expected in [('VALIDATION_RESULTS.zip',True),('MATRIX_RESULTS.zip',False)]:
            path=self.archive.parent/archive
            path.touch()
            p=ui.Progress(phase='complete',archive=archive)
            self.assertEqual(p.finish(0,path)==0,expected)
            self.assertEqual(p.success,expected)

    def test_window_delays_start_and_ignores_obsolete_previews(self):
        root=Mock()
        root.winfo_screenwidth.return_value=1366
        root.winfo_screenheight.return_value=768
        root.winfo_fpixels.return_value=96
        root.winfo_reqwidth.return_value=824
        root.winfo_reqheight.return_value=653
        factory=Mock()
        factory.return_value.proc.stdout=io.StringIO('')
        factory.return_value.proc.poll.return_value=None
        work=[]
        def preview(mode):
            work.append(mode)
            return dict(outputs=10,total=7,cached=2,pressures='BV',note='Selected '+mode)
        tk=Mock()
        for key in ('Button','Label','Canvas','Frame'):
            getattr(tk,key).side_effect=lambda *a,**k:Mock()
        with patch.dict(sys.modules,{'tkinter':tk}):
            app=ui.BatchWindow(root,ui.parse_args([]),factory=factory,previewer=preview)
            app.select('mesh')
            app.select('matrix')
            app.start()
            factory.assert_not_called()
            for _ in range(150):
                if app.state.phase=='ready':break
                app.check_preview()
                time.sleep(.005)
            self.assertEqual(work,['all','matrix'])
            self.assertEqual(app.plan['note'],'Selected matrix')
            self.assertEqual(app.state.phase,'ready')
            factory.assert_not_called()
            app.start()
            app.start()
            app.select('validation')
            factory.assert_called_once()
            self.assertEqual(factory.call_args.args[0][3:],
                             ['matrix','--monitored','--workers','auto'])
            self.assertEqual(app.args.mode,'matrix')
            app.close()
            app.proc.stop.assert_called_once()
            app.cleanup()


if __name__=='__main__':unittest.main()
