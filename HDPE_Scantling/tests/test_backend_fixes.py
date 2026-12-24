"""Backend regression checks against private temporary panel runs."""
from http.client import HTTPConnection
from pathlib import Path
import io
import json
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import projects
import studio


class BackendFixes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / 'panel_runs'
        self.work.mkdir()
        self.demo = self.root / 'example'
        self.run_id = '20261220_190000_f17e2000'
        self.run = self.work / self.run_id
        for obj,key,value in ((studio,'WORK',self.work),(studio,'DEMO',self.demo),
                              (projects,'ROOT',self.root),(studio,'active',None),
                              (studio,'_stopping',threading.Event())):
            fixture = patch.object(obj,key,value)
            fixture.start()
            self.addCleanup(fixture.stop)

    def serve(self):
        srv = studio.ThreadingHTTPServer(('127.0.0.1',0), studio.Handler)
        t = threading.Thread(target=srv.serve_forever,args=(.01,),daemon=True)
        t.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(t.join,1)
        self.addCleanup(srv.shutdown)
        self.addr=srv.server_address

    def request(self,endpoint,data=None):
        client=HTTPConnection(*self.addr,timeout=10)
        try:
            client.request('GET' if data is None else 'POST',studio.PREFIX+'api/'+endpoint,
                           None if data is None else json.dumps(data),{'Content-Type':'application/json'})
            response=client.getresponse()
            body=response.read()
            if response.headers['Content-Type'].startswith('application/json'):
                body=json.loads(body)
            return response.status,body
        finally:
            client.close()

    def test_status_length_tracks_open_stream_when_worker_replaces_file(self):
        class StatusFile:
            suffix='.json'
            def is_symlink(self):return False
            def is_file(self):return True
            def open(self,mode):return old.open(mode)
            def stat(self):return new.stat()
        old,new=self.root/'running.json',self.root/'done.json'
        old.write_bytes(b'{"status":"running","message":"Working"}')
        new.write_bytes(b'{"status":"done"}')
        handler=Mock(wfile=io.BytesIO())
        studio.Handler.file(handler,StatusFile())
        self.assertEqual(handler.headers_out.call_args.args[2],len(handler.wfile.getvalue()))

    def test_dead_worker_does_not_leave_permanent_running_status(self):
        self.run.mkdir()
        for code,status in ((0,'{"status":"running"}'), (1,'{}'), (1,'[broken')):
            with self.subTest(code=code,status=status):
                path=self.run/'status.json'
                path.write_text(status,encoding='utf-8')
                proc=Mock()
                proc.poll.return_value=code
                studio.active=(self.run,proc)
                self.assertIsNone(studio.monitor())
                self.assertEqual(json.loads(path.read_text())['status'],'failed')

    def test_failed_launch_records_failure(self):
        self.run.mkdir()
        with patch.object(studio,'newdir',return_value=self.run), \
             patch.object(studio.subprocess,'Popen',side_effect=OSError('cannot start')):
            with self.assertRaises(OSError):
                studio.launch({})
        self.assertEqual(projects._read(self.run/'status.json')['status'],'failed')
        self.assertEqual(projects._read(self.run/'input.json'),studio.DEFAULTS)
        self.assertIsNone(studio.active)

    def test_late_cancel_preserves_completed_run(self):
        shutil.copytree(ROOT/'example',self.run)
        proc=Mock()
        proc.poll.return_value=None
        studio.active=(self.run,proc)
        studio.cancel(self.run_id)
        proc.terminate.assert_not_called()
        self.assertTrue(studio.ready(self.run))
        proc.poll.return_value=0
        self.assertIsNone(studio.monitor())

    def test_damaged_calculation_returns_project_inputs_without_result(self):
        shutil.copytree(ROOT/'example',self.demo)
        saved=projects.save(dict(a=studio.DEFAULTS,workspace='rules',run='demo',name='Test'))
        self.assertEqual(saved['run'],'demo')
        studio.writej(self.demo/'result.json',dict(calculation=None,sets=[]))
        reopened=projects.open_project(saved['id'])
        self.assertEqual(reopened['a'],studio.DEFAULTS)
        self.assertFalse(reopened['run'])
        self.assertIn('warning',reopened)

    def test_only_complete_runs_are_recent(self):
        shutil.copytree(ROOT/'example',self.run)
        self.serve()
        self.assertEqual(self.request('start')[1]['recent'],[self.run_id])
        for state in ('running','failed','cancelled'):
            studio.writej(self.run/'status.json',dict(status=state))
            self.assertEqual(self.request('start')[1]['recent'],[])
        self.assertEqual(self.request(self.run_id+'/result')[0],400)

    def test_zip_export_checks_source_and_preserves_original(self):
        shutil.copytree(ROOT/'example',self.demo)
        self.serve()
        api='fem/zip'
        arg=dict(run='demo',selection='manual_NL_M3',project='İzmir')
        archive=self.demo/'PANEL_RESULTS.zip'
        before=archive.read_bytes()
        code,body=self.request(api,arg)
        self.assertEqual(code,200)
        with ZipFile(io.BytesIO(body)) as z:
            self.assertEqual(json.loads(z.read('project_info.json'))['project'],'İzmir')
        self.assertEqual(archive.read_bytes(),before)
        archive.write_bytes(b'damaged')
        self.assertEqual(self.request(api,arg)[0],400)
        self.assertEqual(self.request('demo/result')[0],400)

    def test_result_summary_rejected_after_input_change(self):
        shutil.copytree(ROOT/'example',self.demo)
        self.serve()
        self.assertEqual(self.request('demo/result')[0],200)
        studio.writej(self.demo/'input.json',dict(studio.DEFAULTS,fem_E_mpa=720.))
        self.assertEqual(self.request('demo/result')[0],400)
        self.assertEqual(self.request('fem/pdf',dict(run='demo',selection='manual_NL_M3'))[0],400)

    def test_redirected_results_omitted(self):
        shutil.copytree(ROOT/'example',self.demo)
        try:
            self.run.symlink_to(self.demo,target_is_directory=True)
        except (NotImplementedError,OSError):
            self.skipTest('Host does not support local directory symlinks.')
        self.serve()
        self.assertEqual(self.request('start')[1]['recent'],[])
        self.assertEqual(self.request(self.run_id+'/result')[0],400)


if __name__=='__main__':
    unittest.main()
