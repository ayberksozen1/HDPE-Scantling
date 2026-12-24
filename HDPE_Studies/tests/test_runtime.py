"""Non-destructive desktop and cache checks."""
import json, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import execution as ex
from study import key, ENGINE
class RuntimeTests(unittest.TestCase):
    def test_epyc_46(self):
        self.assertEqual(ex.limits(46,1818,48,96,128)['worker_cap'],46)
        self.assertEqual(ex.limits(46,1818,48,96,65)['worker_cap'],42)
        self.assertEqual(ex.limits(46,3,48,96,128)['worker_cap'],3)
        self.assertEqual(ex.limits(40,744,48,96,108)['worker_cap'],40)
        self.assertEqual(ex.limits(40,744,48,96,65)['worker_cap'],40)
    def test_small_pc(self):
        for physical,logical,free,expected in [(2,4,12,2),(4,8,11,4),(1,2,7,1),(8,16,6,3),(16,32,1,1),(0,3,21,3),(0,2,None,1)]:
            self.assertEqual(ex.limits(40,744,physical,logical,free)['worker_cap'],expected)
        self.assertEqual(ex.limits(2,744,48,96,100)['worker_cap'],2)
        self.assertEqual(ex.limits(40,1,48,96,100)['worker_cap'],1)
        for n in (0,-1,47,50):
            with self.assertRaises(ValueError):ex.limits(n,1,48,96,100)
    def test_resume_and_corrupt_entry(self):
        with tempfile.TemporaryDirectory() as d:
            cache=Path(d); job=(400,10.,8.,1,'NL',2)
            ex.placement='TEST'
            ok,_,_=ex.worker(cache,job);self.assertTrue(ok)
            self.assertIsNotNone(ex.load(cache,job))
            self.assertIsNone(ex.load(cache,(400,11.,8.,1,'NL',2)))
            self.assertTrue(ex.run_jobs(cache,{key(job):job},40,cache/'stats.json'))
            self.assertEqual(json.loads((cache/'stats.json').read_text())['cached'],1)
            (cache/key(job)/'field.npz').write_bytes(b'truncated')
            self.assertIsNone(ex.load(cache,job))
if __name__=='__main__':unittest.main()
