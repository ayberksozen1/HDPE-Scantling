"""Regression cases for A4 rendering using the shipped solution and mock layout rows."""
import json
from pathlib import Path
import re
import sys
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import custom_run
import fem_report
import rule_export


class PanelReportTests(unittest.TestCase):
    def setUp(self):
        self.example=ROOT/'example'
        self.id='manual_NL_M3'
        self.project='Şile study · İzmir, İğneada & Gölcük $P$'

    def test_solved_example_is_a4(self):
        pdf=fem_report.render_report(self.example,self.id,project=self.project,project_date='2026-12-20')
        reader=shutil.which('pdftotext')
        if reader:
            text=subprocess.run([reader,'-enc','UTF-8','-layout','-','-'],
                                input=pdf,check=True,capture_output=True).stdout.decode('utf-8')
            pages=[p for p in text.split('\f') if p.strip()]
            self.assertEqual(len(pages),3)
            for page in pages:
                flat=' '.join(page.split())
                for required in ('HDPE Scantling',self.project,'2026-12-20',
                                 rule_export._CREDIT,rule_export._SCOPE,rule_export.NOTICE):
                    self.assertIn(required,flat)
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertEqual(len(re.findall(rb'/Type\s*/Page\b',pdf)),3)
        media=re.findall(rb'/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]',pdf)
        self.assertTrue(media)
        for width,height in media:
            self.assertAlmostEqual(float(width)*25.4/72,210,places=3)
            self.assertAlmostEqual(float(height)*25.4/72,297,places=3)

    def test_require_exact_solution(self):
        for what in (None, '', 'not-a-case', '../manual_NL_M3', 'manual_NL_M3\n',
                     self.id+'/field_maps.json','rina_LIN_M4'):
            with self.subTest(what=what), self.assertRaises(ValueError):
                fem_report.render_report(self.example,what)

    def test_reject_missing_or_mismatched_results(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path)
            job=json.loads((self.example/'result.json').read_text('utf-8'))
            case=job['sets'][0]
            def check():
                (folder/'result.json').write_text(json.dumps(job),encoding='utf-8')
                with self.assertRaises(ValueError):
                    fem_report.render_report(folder,self.id)
            check()  # Fields pending
            (folder/self.id).mkdir()
            (folder/self.id/'field_maps.json').write_bytes((self.example/self.id/'field_maps.json').read_bytes())
            case['p_kPa']+=.1
            check()
            case['p_kPa']-=.1
            case['w_mid_mm']+=.1
            check()
            case['w_mid_mm']-=.1
            case['nx']+=1
            check()
            case['nx']-=1
            job['sets'].append(dict(case))
            check()

    def layout(self,pages):
        text=[]
        for page in pages:
            labels=[obj.get_text() for obj in page.ax.texts]
            warning=[t for t in page.ax.texts if t.get_position()[1]==801]
            self.assertEqual(' '.join(t.get_text() for t in warning),rule_export.NOTICE)
            self.assertEqual([t.get_weight() for t in warning],['bold','normal','bold'])
            self.assertIn(self.project,labels)
            for label in page.ax.texts:
                x,y=label.get_position()
                if y>=124 and y<790:
                    self.assertLessEqual(y,779)
                self.assertGreaterEqual(x,36)
                self.assertLessEqual(x,559)
            text+=labels
            page.fig.clear()
        return '\n'.join(text)

    def test_map_labels_and_legacy_mesh_counts(self):
        job,case,data=fem_report._read(self.example,self.id)
        job['calculation'].pop('meshes',None)
        text=self.layout([fem_report._summary(job,case,self.project),
                          fem_report._maps(case,data,self.project)])
        for label in ('17,265','4.269','Element grid','Downward deflection',
                      'Von Mises stress','Effective strain','Centreline deflection'):
            self.assertIn(label,text)

    def test_solved_material_and_custom_grid(self):
        job,case,data=fem_report._read(self.example,self.id)
        custom=dict(fem_E_mpa=812.5,fem_nu=.42,fem_yield_mpa=19.,fem_qlv_scale=1.2)
        case.update(custom,mesh=7,model='NL',fem_effective_E_mpa=812.5)
        job['calculation']['material']=custom
        page=fem_report._summary(job,case,self.project,'2025-10-12')
        content=self.layout([page])
        for item in ('Custom M7','812.5 MPa','ν = 0.42','19 MPa','2025-10-12'):
            self.assertIn(item,content)
        self.assertNotIn('950 MPa',content)
        case.update(model='QLV',fem_effective_E_mpa=fem_report._QLV_E0*1.2)
        content=self.layout([fem_report._summary(job,case,self.project)])
        for item in ('QLV amplitude scale ×1.2',f"{case['fem_effective_E_mpa']:.7g} MPa",'ν = 0.42'):
            self.assertIn(item,content)
        self.assertNotIn('812.5 MPa',content)
        case['fem_nu']=.46
        with self.assertRaises(ValueError):
            fem_report._properties(job['calculation'],case)

    def test_accept_saved_m7_data(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path)
            job=json.loads((self.example/'result.json').read_text('utf-8'))
            case=job['sets'][0]
            key='manual_NL_M7'
            case.update(id=key,mesh=7)
            (folder/'result.json').write_text(json.dumps(job),encoding='utf-8')
            (folder/key).mkdir()
            (folder/key/'field_maps.json').write_bytes((self.example/self.id/'field_maps.json').read_bytes())
            self.assertEqual(fem_report._read(folder,key)[1]['mesh'],7)

    def test_long_multicase_study_layout(self):
        # Synthetic rows exercise pagination only. No synthetic results are shipped.
        job,source,_=fem_report._read(self.example,self.id)
        source.pop('fem_effective_E_mpa',None)
        calc=custom_run.check(dict(pressure_mode='all',zone='side',model='both',mesh_study=True))
        job['calculation']=calc
        cases=[]
        for load in calc['loads']:
            for model in ('NL','QLV'):
                for level in (2,3,4):
                    cases.append(dict(source,id=f"{load['id']}_{model}_M{level}",load_id=load['id'],
                                      model=model,mesh=level,load_label=load['label'],
                                      p_kPa=load['pressure_kpa']))
        job['sets']=cases
        job['mesh']=custom_run.mesh_summary(cases)
        job['calculation']['warnings'].extend(['Review this value. '*16+'flag'+str(i) for i in range(16)])
        selected=cases[-1]
        text=self.layout([fem_report._summary(job,selected,self.project),
                          *fem_report._study(job,selected,self.project)])
        for label in ('Bureau Veritas at ISO load','QLV','ISO 12215-5','M4','Mesh sensitivity',
                      'Within target','flag15','displacement branch','ISO side centre'):
            self.assertIn(label.lower(),text.lower())


if __name__=='__main__':
    unittest.main()
