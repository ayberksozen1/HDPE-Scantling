"""Test the shipped 2,160-row design without scheduling its expensive solves."""
import csv
import json
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import execution
import reporting
import run
import study


class Matrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed=study.cases()
        cls.mat=study.Plan(cls.seed,'matrix')
        cls.mesh=study.Plan(cls.seed,'mesh')
        cls.all=study.Plan(cls.seed,'all')
        cls.cols={r['case_id']:r for r in cls.mat.rows}

    def test_batch_height_assumption(self):
        for r in self.mat.rows:
            self.assertEqual(r['TL_H_source'],'synthetic_freeboard')
            self.assertEqual(r['TL_H_m'],r['H_m'])
            self.assertIn('TL_ASSUMED_DECK',r['TL_flags'])
            if r['pressure_source']=='TL':
                self.assertIn('TL_ASSUMED_DECK',r['flags'])

    def test_exact_matrix(self):
        self.assertEqual(len(set(self.cols)),2160)
        self.assertEqual(self.mat.area_counts,dict(inshore=1440,offshore=720))
        self.assertEqual(set(self.all.jobs),set(self.mat.jobs)|set(self.mesh.jobs))
        self.assertEqual(len(set(self.mat.jobs)&set(self.mesh.jobs)),68)
        self.assertEqual({j[3] for j in self.mat.jobs.values()},{4})
        self.assertEqual({j[-1] for j in self.mat.jobs.values()},{10})
        self.assertEqual({j[4] for j in self.mat.jobs.values()},{'NL','QLV'})
        self.assertEqual(self.mat.time_ids,[])
        self.assertEqual(len(self.mat.series),0)
        self.assertEqual(len(self.mesh.z_ids),6)
        self.assertEqual(len(self.mesh.time_ids),6)
        self.assertEqual(len(self.mesh.series),34)
        self.assertEqual(len({(r['area'],r['zone'],r['s_mm']) for r in self.mesh.main}),12)
        self.assertEqual(set(self.mesh.jobs),{l['job_id'] for l in self.mesh.links})
        self.assertEqual(len(self.mesh.links),len(self.mesh.jobs))
        self.assertEqual(len(study.Plan([], 'validation').jobs),0)
        for r in self.mat.rows:
            self.assertNotIn('TL_t_mm',r);self.assertNotIn('LR_t_mm',r)
            self.assertEqual(r['t_mm'],r[r['thickness_source']+'_t_mm'])
            self.assertEqual(r['p_kPa'],r[r['pressure_source']+'_p_kPa'])
            self.assertEqual(r['station_ratio'],.5)
            if r['area']=='offshore':
                self.assertNotIn('R',r['pair'])
                self.assertNotIn('RINA_p_kPa',r)
                self.assertNotIn('RINA_t_mm',r)
                self.assertEqual(r['BV_navigation_n'],1)
            else:
                self.assertEqual(r['BV_navigation_n'],.8)
        self.assertEqual(Counter(r['pressure_source'] for r in self.mat.rows),
                         dict(BV=600,TL=600,LR=600,RINA=360))
        for r in self.seed:
            for k in ('t_mm','p_kPa'):
                self.assertEqual(self.cols[r['case_id']][k],r[k])

    def test_cross_pairs_change_only_load(self):
        for prefix in ('','O-'):
            for suffix in 'BI':
                rows=[self.cols[prefix+'20-09D400-'+p+suffix] for p in 'BTL']
                self.assertEqual(len({r['t_mm'] for r in rows}),1)
                self.assertAlmostEqual(rows[1]['p_kPa'],11.75)
                self.assertAlmostEqual(rows[2]['p_kPa'],27.5)
                self.assertAlmostEqual(rows[0]['p_kPa'],9.049725 if prefix else 8.4085982379)

    def test_capacity_and_preview(self):
        self.assertEqual(run.worker_count('auto'),46)
        self.assertEqual(execution.limits(46,1818,48,96,128)['worker_cap'],46)
        self.assertEqual(execution.limits(46,1818,6,12,128)['worker_cap'],6)
        with self.assertRaises(ValueError):execution.limits(47,1818,48,96,128)
        with patch.object(execution,'run_jobs',side_effect=Exception('Unexpected solve')),\
             patch.object(execution,'load',return_value=None):
            self.assertEqual(study.preview('matrix')['total'],1614)
            self.assertEqual(study.preview('mesh')['total'],240)
            self.assertEqual(study.preview('all')['total'],1786)
            self.assertEqual(study.preview('validation')['total'],0)

    def test_time_check_screens_production_10_against_40(self):
        row=self.cols['20-09D400-RR']
        stats={study.key(study.spec(row,'QLV',4,n)):dict(w_mid_mm=w,max_abs_by_MPa=10.,max_abs_bx_MPa=11.)
               for n,w in [(10,10.12),(20,10.02),(40,10.)]}
        check=reporting.comparison(row,'QLV',stats,'time')
        self.assertEqual(check['screen'],'CHECK')
        self.assertAlmostEqual(check['w_matrix_vs_n40_pct'],1.2)
        self.assertAlmostEqual(check['w_delta_pct'],.2)

    def test_real_mesh_links_do_not_mix_area_or_pressure(self):
        rows=[dict(r,model=m,job_id=study.key(study.spec(r,m,4)),
                   w_mid_mm=r['p_kPa']/r['t_mm']) for r in self.mat.rows for m in ('NL','QLV')]
        with tempfile.TemporaryDirectory() as d:
            reporting._comparisons(Path(d),rows)
            def read(name):
                with (Path(d)/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
            p=read('pressure_effect_vs_BV.csv')
            self.assertEqual(len(p),3120)
            self.assertTrue(all(x['same_plate']=='True' for x in p))
            a=read('offshore_vs_inshore.csv')
            self.assertEqual(len(a),1440)
            self.assertTrue(all(x['case_id']=='O-'+x['reference_id'] for x in a))
            self.assertTrue(any(x['same_solve']=='True' for x in a))
            self.assertTrue(any(x['same_plate']=='False' for x in a))


if __name__=='__main__':unittest.main()
