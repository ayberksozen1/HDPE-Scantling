"""Regression cases for A4 reports and re-exporting completed studies."""
import copy
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import custom_run
import fem_report
import rule_export


class ReportFixes(unittest.TestCase):
    def test_numeric_strings_from_saved_projects(self):
        for mode in ('rina','bv','all','iso'):
            with self.subTest(mode=mode):
                saved=custom_run.check(dict(pressure_mode=mode,station_ratio='0.74',
                                            lwl_m='8.5',block_coefficient='0.46'))
                numeric=custom_run.check(dict(pressure_mode=mode,station_ratio=.74,
                                              lwl_m=8.5,block_coefficient=.46))
                self.assertEqual(fem_report._basis(saved),fem_report._basis(numeric))

    def test_reexport_preserves_or_clears_identity_consistently(self):
        saved=custom_run.check({})
        saved.update(project='İzmir Çeşme',project_date='2024-02-29')
        for options,name,day in (({},'İzmir Çeşme','2024-02-29'),
                                 (dict(project=' ',project_date=''),'','')):
            with ZipFile(BytesIO(rule_export.export_bundle(saved,**options))) as bundle:
                for key in ('calculation.json','report_metadata.json'):
                    record=json.loads(bundle.read(key))
                    self.assertEqual((record.get('project',''),record.get('project_date','')),(name,day))
                self.assertTrue(bundle.read('rule_report.pdf').startswith(b'%PDF-'))
        self.assertEqual(saved['project'],'İzmir Çeşme')
        self.assertEqual(saved['project_date'],'2024-02-29')

    def test_small_response_legend_has_distinct_readings(self):
        for scale in (.002,.003,.0015):
            readings=[fem_report._field_value(scale*i/4) for i in range(5)]
            self.assertEqual(len(set(readings)),5)
            for i,v in enumerate(readings):
                self.assertAlmostEqual(float(v),scale*i/4,places=12)

    def test_separate_native_and_iso_loads(self):
        for mode in ('manual','rina','bv','both','iso','all'):
            rule_export._check_pressures(custom_run.check(dict(pressure_mode=mode)))
        calc=custom_run.check(dict(pressure_mode='all'))
        for table,i in (('rules',1),('iso_cross',0)):
            corrupt=copy.deepcopy(calc)
            corrupt[table][i]['pressure_kpa']=calc['loads'][0]['pressure_kpa']
            with self.assertRaises(ValueError):
                rule_export.render_report(corrupt)

    def test_mismatched_map_units_coordinates_and_summary(self):
        example=ROOT/'example'
        key='manual_NL_M3'
        source,_,maps=fem_report._read(example,key)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            (folder/key).mkdir()
            def reject(job,fields):
                (folder/'result.json').write_text(json.dumps(job),encoding='utf-8')
                (folder/key/'field_maps.json').write_text(json.dumps(fields),encoding='utf-8')
                with self.assertRaises(ValueError):
                    fem_report._read(folder,key)
            for grid in ('nodes','gauss'):
                changed=copy.deepcopy(maps)
                changed['grids'][grid]['x'][3]+=.4
                reject(source,changed)
            changed=copy.deepcopy(maps)
            changed['fields']['vm']['unit']='Pa'
            reject(source,changed)
            for k,v in (('load_label','RINA'),('nz_full',6),('force_N',3.36)):
                job=copy.deepcopy(source)
                job['sets'][0][k]=v
                reject(job,maps)
            job=copy.deepcopy(source)
            job['sets'].append(dict(job['sets'][0],id='manual_LIN_M3'))
            reject(job,maps)


if __name__=='__main__':
    unittest.main()
