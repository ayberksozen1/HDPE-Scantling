"""Small regression suite. No full panel analysis and no edits to user inputs."""
import csv
import contextlib
import io
import json
import zipfile
from collections import Counter
import itertools
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rules
import study
import verify

HULLS = [[L, .5*L/9, .1*L/9, .1*L/9, 2.5*L/9, .5*L/9] for L in (6, 9, 12, 15, 18)]
HEADER = ['scenario', 'RINA_kPa', 'BV_kPa', 'RINA_mm', 'BV_mm', 'IRS_BKI_mm', 'source_id']
PILOT = '20-09D400'


class PlanTests(unittest.TestCase):
    def setUp(self):
        # Build a canonical fixture so edited hulls.csv and overrides.csv can stay in place.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root/'inputs'
        self.folder.mkdir()
        shutil.copyfile(ROOT/'inputs'/'matrix.csv', self.folder/'matrix.csv')
        self.write('hulls.csv', [rules.HULL_HEADER, *HULLS])
        self.write('overrides.csv', [HEADER])

    def write(self, name, rows):
        with (self.folder/name).open('w', newline='', encoding='utf-8') as f:
            csv.writer(f).writerows(rows)

    def cases(self, *overrides):
        self.write('overrides.csv', [HEADER, *overrides])
        with patch.object(study, 'ROOT', self.root):
            return study.cases()

    def test_patch_and_reference_reader(self):
        self.assertTrue(verify._patch()['passed'])
        for name, mm in [('linear', 7.706006), ('nonlinear_p2', 6.274051)]:
            file = ROOT/'reference'/'ccx'/(name+'.dat')
            self.assertAlmostEqual(verify._ccx_mid(file), mm, places=6)
        broken = self.root/'unfinished.dat'
        broken.write_text('displacements (vx,vy,vz) for set CTR and time 0.75\n1913 0 0 -4.5\n')
        with self.assertRaises(ValueError):
            verify._ccx_mid(broken)

    def test_full_grid_and_governing_limits(self):
        rows = self.cases()
        expected = set(itertools.product((6,9,12,15,18), (15,20,30,40), ('bottom','side'),
                                         (400,500,600), ('RR','BB','RB','BR','RI','BI')))
        self.assertEqual(len(rows), 720)
        self.assertEqual(len({r['case_id'] for r in rows}), 720)
        self.assertEqual({(r['L_m'], r['speed_kn'], r['zone'], r['s_mm'], r['pair'])
                          for r in rows}, expected)
        self.assertEqual(Counter(r['BV_governing'] for r in rows if r['pair']=='BB'),
                         {'minimum':100, 'strength':20})
        self.assertEqual({r['RINA_governing'] for r in rows if r['pair']=='RR'}, {'deflection'})
        for flag, n in [('RINA_ACG_EQ_2G',36), ('RINA_ACG_GT_2G',396),
                        ('BV_PLANING_REVIEW',216), ('BV_GLOBAL_IF_PLANING',144)]:
            self.assertEqual(sum(flag in r['flags'] for r in rows), n)
        self.assertEqual(len({study.spec(r, 'NL') for r in rows}), 345)
        # Even the 40 kn pilot is screened above 2g, not truncated to 2g.
        by_id = {r['case_id']:r for r in rows}
        self.assertEqual(by_id['40-09D400-RR']['RINA_aCG_g'], 4.)
        self.assertAlmostEqual(by_id['20-09B400-BB']['p_kPa'], 5.88)

    def test_pilot_regression_all_pairs(self):
        rows = {r['case_id']:r for r in self.cases()}
        for pair in ('RR','BB','RB','BR','RI','BI'):
            q = rows[PILOT+'-'+pair]
            self.assertAlmostEqual(q['p_kPa'], {'R':14., 'B':8.4085982379}[pair[0]], places=10)
            self.assertAlmostEqual(q['t_mm'], {'R':10.080059098016706, 'B':10.,
                                              'I':13.980534643546466}[pair[1]], places=10)
            self.assertEqual(q['IRS_BKI_PF'], 66)
            self.assertEqual(q['RINA_limit_mm'], 10.)
            self.assertEqual(q['override_id'], '')

    def test_no_stale_pilot_after_hull_edit(self):
        before = {q['case_id']:q for q in self.cases()}
        hulls = [row.copy() for row in HULLS]
        hulls[1][1] = .60
        self.write('hulls.csv', [rules.HULL_HEADER, *hulls])
        after = {q['case_id']:q for q in self.cases()}
        p = PILOT+'-RR'
        self.assertAlmostEqual(after[p]['p_kPa'], 16.875)
        self.assertNotEqual(before[p]['t_mm'], after[p]['t_mm'])
        self.assertNotEqual(study.key(study.spec(before[p], 'NL')), study.key(study.spec(after[p], 'NL')))
        self.assertAlmostEqual(after[PILOT+'-BB']['p_kPa'], 8.4085982379+1.025*9.81*.1)
        self.assertEqual(before['20-12D400-RR'], after['20-12D400-RR'])
        self.assertEqual(before[PILOT+'-RI']['t_mm'], after[PILOT+'-RI']['t_mm'])
        # Previously computed FEM displacements must never enter a new job specification.
        self.assertFalse(any(k.startswith('w_') or k=='job_id' for k in after[p]))

    def test_matrix_rejects_stale_or_misplaced_inputs(self):
        with (self.folder/'matrix.csv').open(encoding='utf-8-sig', newline='') as f:
            saved = list(csv.reader(f))
        loc = {r[0]:i for i,r in enumerate(saved)}
        for code, col, bad in [(PILOT+'-RR',8,'13'), (PILOT+'-BB',9,'11'),
                               ('15-06D400-RI',9,'99'), ('15-06D400-BB',10,'7.7'),
                               ('15-06D400-RR',8,'14'), ('15-06D400-RR',0,'15-06D400-BB')]:
            with self.subTest(case=code, column=col):
                matrix = [r.copy() for r in saved]
                matrix[loc[code]][col] = bad
                self.write('matrix.csv', matrix)
                with self.assertRaises(ValueError):
                    rules.generate(self.root)

    def test_manual_pressures_recompute_both_thicknesses(self):
        rows = self.cases([PILOT,28,40,'','','','load-file-1'])
        affected = [r for r in rows if r['override_id']]
        self.assertEqual(len(affected),6)
        for q in affected:
            self.assertEqual(q['case_id'][:-3], PILOT)
            self.assertIn('USER_INPUT',q['flags'])
            self.assertEqual(q['override_id'], 'load-file-1')
            self.assertEqual(q['p_kPa'], {'R':28.,'B':40.}[q['pair'][0]])
            # Under doubled pressure RINA deflection thickness scales with the cube root.
            t = {'R':10.080059098016706*2**(1/3),
                 'B':7.2458801790860745*(40/8.4085982379)**.5, 'I':13.980534643546466}
            self.assertAlmostEqual(q['t_mm'], t[q['pair'][1]], places=10)
            self.assertEqual(q['BV_governing'], 'strength')

    def test_manual_plate_values_take_precedence(self):
        old = {r['case_id']:r for r in self.cases()}
        changed = self.cases([PILOT,28,40,18,19,21,'review-Q'])
        for q in changed:
            if q['case_id'][:-3] != PILOT:
                self.assertEqual(q, old[q['case_id']])
                continue
            self.assertEqual(q['RINA_governing'], 'manual')
            self.assertEqual(q['BV_governing'], 'manual')
            self.assertEqual(q['t_mm'], {'R':18.,'B':19.,'I':21.}[q['pair'][1]])
            self.assertEqual(q['p_kPa'], {'R':28.,'B':40.}[q['pair'][0]])

    def test_reject_bad_hull_data(self):
        for col, value in [(0,6), (1,'nan'), (1,0), (2,.5), (3,.2), (4,-1), (5,.01)]:
            with self.subTest(col=col,value=value):
                changed = [r.copy() for r in HULLS]
                changed[1][col] = value
                self.write('hulls.csv', [rules.HULL_HEADER, *changed])
                with self.assertRaises(ValueError):
                    rules.generate(self.root)

    def test_bad_overrides(self):
        good = [PILOT, 14, '', '', '', '', 'ref-1']
        for field, value in [(0,'20-09D300'), (1,0), (1,'nan'), (1,'not a number'),
                             (2,'inf'), (3,-1), (4,0), (5,'-inf'), (6,''), (6,'=1+2')]:
            bad = good.copy()
            bad[field] = value
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                self.cases(bad)
        for item in [[good,good], [good[:-1]], [good+['extra']], [[PILOT,'','','','','','ref']]]:
            with self.subTest(rows=item), self.assertRaises(ValueError):
                self.cases(*item)

    def test_standalone_mesh_archive(self):
        """Check scheduler and reporting with temporary test doubles, without solving."""
        import run
        import reporting
        import types
        work = self.root/'work'
        cache = work/'cache'
        rows = self.cases()

        def mock_jobs(path, jobs, *args, **kwargs):
            self.assertEqual(len(jobs), 240)
            for uid in jobs:
                target = path/uid
                target.mkdir(parents=True)
                (target/'history.csv').write_text('time,displacement\n0,0\n')
            return True

        # A nonzero value in each response field exercises all ratio calculations.
        sample = dict(w_mid_mm=1., w_over_s_pct=.25, max_abs_by_MPa=1.,
                      max_abs_bx_MPa=1., r_max_pct=.01, peak_gp_r_band='fixture',
                      max_imbalance_N=0.)
        with contextlib.ExitStack() as stack:
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(patch.multiple(run, ROOT=self.root, WORK=work, CACHE=cache,
                                              LAST=work/'last.json', cases=lambda: rows))
            stack.enter_context(patch.object(reporting, 'ROOT', self.root))
            stack.enter_context(patch.object(run.ex, 'run_jobs', side_effect=mock_jobs))
            stack.enter_context(patch.object(run.ex, 'load', side_effect=lambda path, job: dict(sample, model=job[4])))
            stack.enter_context(patch.dict(sys.modules, {'viz':types.SimpleNamespace(generate=lambda *a: None)}))
            guard = stack.enter_context(patch.object(verify, 'run', side_effect=AssertionError('unexpected validation')))
            for action in ['mesh', 'collect']:
                with patch.object(sys, 'argv', ['run.py', action]):
                    self.assertEqual(run.main(), 0)
                guard.assert_not_called()
                with zipfile.ZipFile(self.root/'MESH_RESULTS.zip') as archive:
                    info = json.loads(archive.read('run.json').decode('utf-8-sig'))
                    self.assertTrue(info['complete'])
                    self.assertEqual(info['verification_status'], 'SKIPPED_BY_DESIGN')
                    self.assertEqual(info['in_plane']['total'], 68)
                    self.assertEqual(info['through_thickness']['total'], 12)
                    self.assertEqual(info['time_step']['total'], 6)
                    self.assertNotIn('verification.json', archive.namelist())
            self.assertFalse((self.root/'RESULTS.zip').exists())

    def test_job_counts_and_deduplication(self):
        rows = self.cases()
        by_id = {r['case_id']:r for r in rows}
        # Main rows, unique M4 jobs at 10 steps, all links, all physical jobs.
        for mode,mesh,counts in [('smoke','sample',(0,0,4,4)), ('mini','sample',(1,2,12,12)),
                                 ('validation','sample',(0,0,0,0)), ('mesh','sample',(34,68,240,240)),
                                 ('matrix','sample',(2160,1614,4320,1614)),
                                 ('all','sample',(2160,1614,4492,1786))]:
            with self.subTest(mode=mode,mesh=mesh):
                plan = study.Plan(rows,mode,mesh)
                by_id = {r['case_id']:r for r in plan.rows}
                info = plan.describe()
                self.assertEqual((info['main_rows'],info['unique_m4'],len(plan.links),
                                  info['all_unique_jobs']), counts)
                self.assertEqual(info['model_outputs'],2*len(plan.main))
                self.assertEqual(set(plan.jobs), {link['job_id'] for link in plan.links})
                self.assertEqual(len(plan.jobs), len(set(plan.jobs.values())))
                for link in plan.links:
                    row = by_id[link['case_id']]
                    self.assertEqual(plan.jobs[link['job_id']],
                                     (row['s_mm'],row['t_mm'],row['p_kPa'],
                                      link['mesh'],link['model'],link['steps']))
                self.assertEqual(Counter(l['model'] for l in plan.links if l['role']=='M4'),
                                 Counter({m:len(plan.main) for m in ['NL','QLV']}))


if __name__ == '__main__':
    unittest.main()
