"""Simply supported batch jobs: keys, worker output checks and cache reuse."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import execution as ex
import study


class SupportBatch(unittest.TestCase):
    def test_job_forms(self):
        r = dict(s_mm=400, t_mm=10, p_kPa=12.5)
        clamped = study.spec(r, 'NL', 4, 10)
        simple = study.spec(r, 'NL', 4, 10, 'simple')
        self.assertEqual(len(clamped), 6)
        self.assertEqual(simple, clamped + ('simple',))
        self.assertNotEqual(study.key(clamped), study.key(simple))
        with self.assertRaises(ValueError):
            study.spec(r, 'NL', 4, 10, 'pinned')
        with self.assertRaises(ValueError):
            study.Plan([], 'validation', support='simple')

    def test_worker_and_load(self):
        ex.placement = 'TEST'
        job = (400, 10., 12.5, 1, 'NL', 4, 'simple')
        clamped = job[:6]
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            for j in (job, clamped):
                ok, elapsed, _ = ex.worker(cache, j)
                self.assertTrue(ok, elapsed)
            hinged, fixed = ex.load(cache, job), ex.load(cache, clamped)
            self.assertEqual(hinged['fem_support'], 'simple')
            self.assertNotIn('fem_E_mpa', fixed)
            self.assertGreater(hinged['w_mid_mm'], 1.3 * fixed['w_mid_mm'])
            # A summary from one support never satisfies the other job.
            folder = cache / study.key(job)
            info = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
            self.assertFalse(ex._matches(clamped, info, None))
            self.assertFalse(ex._matches(job, dict(info, fem_temp_c=40.), None))
            self.assertTrue(ex._matches(job, info, folder / 'history.csv'))


if __name__ == '__main__':
    unittest.main()
