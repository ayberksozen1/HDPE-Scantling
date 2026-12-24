"""Portable ZIP and report regression tests using the application's dependencies."""
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import panel_rules
from rule_export import export_bundle, render_report, NOTICE, _report_pages, _width, _project_name, _project_date, _CREDIT, _SCOPE


class RuleExportTests(unittest.TestCase):
    def setUp(self):
        self.base=json.loads((ROOT/'inputs/panel.json').read_text('utf-8-sig'))

    def assert_a4(self, pdf, count):
        boxes = re.findall(rb'/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]',pdf)
        self.assertEqual(len(boxes),count)
        for width,height in boxes:
            self.assertAlmostEqual(float(width)*25.4/72,210.,places=3)
            self.assertAlmostEqual(float(height)*25.4/72,297.,places=3)

    def test_project_name_and_direct_a4_report(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='all',zone='side'))
        original=json.dumps(calc,ensure_ascii=False)
        project='İzmir Çeşme - Iğdır sample'
        pdf=render_report(calc,project=project,project_date='2026-12-20')
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assert_a4(pdf,4)
        with ZipFile(BytesIO(export_bundle(calc,project=project,project_date='2026-12-20'))) as z:
            self.assertEqual(json.loads(z.read('calculation.json'))['project_date'],'2026-12-20')
            info=json.loads(z.read('report_metadata.json'))
            self.assertEqual(info['project_date'],'2026-12-20')
            self.assertEqual(info['credit'],_CREDIT)
            self.assertEqual(info['scope'],_SCOPE)
            self.assert_a4(z.read('rule_report.pdf'),4)
            self.assertEqual(json.loads(z.read('calculation.json'))['project'],project)
        self.assertEqual(json.dumps(calc,ensure_ascii=False),original)
        # Optional text check on machines with Poppler. No runtime dependency.
        reader=shutil.which('pdftotext')
        if reader:
            text=subprocess.run([reader,'-enc','UTF-8','-layout','-','-'],
                                input=pdf,check=True,capture_output=True).stdout.decode('utf-8')
            pages=[p for p in text.split('\f') if p.strip()]
            self.assertEqual(len(pages),4)
            for page in pages:
                flat=' '.join(page.split())
                self.assertIn('HDPE Scantling',flat)
                self.assertIn('2026-12-20',flat)
                self.assertIn(_CREDIT,flat)
                self.assertIn(_SCOPE,flat)
                self.assertIn(project,flat)
                self.assertIn(NOTICE,flat)

    def test_project_date(self):
        for day in ('',None):
            self.assertEqual(_project_date(day),'')
        self.assertEqual(_project_date('2024-02-29'),'2024-02-29')
        for bad in ('2026-02-29', '20260101', '2026-13-31','26/12/2026','2026-12-21T00:00',False,0,[]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _project_date(bad)

    def test_name_layout_and_long_name(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='both'))
        self.assertEqual(_project_name('  I\u0307zmir\n\tÖland\x00$1$ '),'İzmir Öland $1$')
        self.assertEqual(_project_name('W'*100),'W'*96)
        pages=_report_pages(calc,project='W'*96)
        for page in pages:
            project_labels=[t for t in page.ax.texts if t.get_position()[0]==94]
            self.assertEqual(''.join(t.get_text() for t in project_labels),'W'*96)
            for label in project_labels:
                self.assertLessEqual(_width(label.get_text(),label.get_size(),True),460.001)
                self.assertGreaterEqual(label.get_size(),8)
            page.fig.clear()

    def check_bundle(self, calc):
        expected=json.dumps(calc,ensure_ascii=False)
        z=ZipFile(BytesIO(export_bundle(calc)))
        self.addCleanup(z.close)
        self.assertIsNone(z.testzip())
        self.assertEqual(json.dumps(calc,ensure_ascii=False),expected)
        self.assertEqual(json.loads(z.read('calculation.json')),dict(calc,notice=NOTICE))
        self.assertEqual(z.read('NOTICE.txt').decode().strip(),NOTICE)
        pdf=z.read('rule_report.pdf')
        self.assertTrue(pdf.startswith(b'%PDF-'))
        minimum=4 if calc.get('iso') else 3
        self.assertGreaterEqual(len(re.findall(rb'/Type\s*/Page\b',pdf)),minimum)
        def rows(table):
            csvstr=z.read(table+'.csv').decode('utf-8-sig')
            return list(csv.DictReader(StringIO(csvstr)))
        for key in ('rules','inputs','loads','details','warnings'):
            self.assertIn(key+'.csv',z.namelist())
        warnings=list(calc['warnings'])
        for warning in (calc.get('iso') or {}).get('warnings',[]):
            if warning not in warnings:
                warnings.append(warning)
        self.assertEqual([row['warning'] for row in rows('warnings')],warnings)
        def strings(row):
            return {k:'' if v is None else str(v) for k,v in row.items()}
        self.assertEqual(rows('loads'),[strings(q) for q in calc['loads']])
        self.assertEqual(rows('inputs'),[strings(calc['inputs'])])
        self.assertEqual(rows('details'),[strings(calc['details'])])
        self.assertEqual('iso.csv' in z.namelist(),bool(calc.get('iso')))
        self.assertEqual('iso_cross.csv' in z.namelist(),bool(calc.get('iso_cross')))
        if calc.get('iso'):
            iso=calc['iso']
            self.assertEqual(rows('iso'),[strings(dict(iso['details'],pressure_kpa=iso['pressure_kpa']))])
        if calc.get('iso_cross'):
            self.assertEqual(rows('iso_cross'),[strings(row) for row in calc['iso_cross']])
        self.assertEqual(len(rows('rules')),3)
        return rows('rules')

    def test_manual_without_hull(self):
        calc=panel_rules.preview(dict(length_mm=600,width_mm=400,thickness_mm=12,pressure_kpa=14))
        rows=self.check_bundle(calc)
        self.assertEqual(rows[2]['thickness_mm'],'')
        self.assertEqual(rows[2]['pressure_kpa'],'')
        self.assertAlmostEqual(float(rows[0]['deflection_mm']),5.92714424951267)
        self.assertAlmostEqual(float(rows[1]['margin_mm']),2)

    def test_empirical_with_warnings(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='both',vessel_m=18,
                                       speed_kn=45,thickness_mm=101))
        calc['settings']={'model':'NL','level':3}
        calc['meshes']=[{'nx':18}]
        rows=self.check_bundle(calc)
        self.assertTrue(calc['warnings'])
        self.assertNotEqual(float(rows[0]['pressure_kpa']),float(rows[1]['pressure_kpa']))
        self.assertEqual(rows[2]['pressure_kpa'],'')
        self.assertGreater(float(rows[2]['thickness_mm']),0)

    def test_off_grid_and_long_dimensions(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='bv',vessel_m=13.75,
                                       speed_kn=22.201865259, length_mm=7531346942.67554))
        rows=self.check_bundle(calc)
        self.assertEqual(rows[0]['pressure_kpa'],rows[1]['pressure_kpa'])
        self.assertEqual(rows[2]['thickness_mm'],'')

    def test_rina_common(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='rina',zone='side',vessel_m=9))
        rows=self.check_bundle(calc)
        self.assertEqual(rows[0]['pressure_kpa'],rows[1]['pressure_kpa'])
        self.assertEqual(rows[1]['deflection_mm'],'')

    def test_iso_common(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='iso',zone='side',iso_speed_kn=30))
        rows=self.check_bundle(calc)
        self.assertEqual([r['id'] for r in calc['loads']],['iso'])
        self.assertEqual(calc['iso']['details']['ISO_speed_kn'],30)
        self.assertEqual([r['name'] for r in rows],['RINA','Bureau Veritas','IRS'])
        for row in rows[:2]:
            self.assertEqual(float(row['pressure_kpa']),calc['iso']['pressure_kpa'])
        self.assertEqual(rows[2]['pressure_kpa'],'')

    def test_all_keeps_native_and_iso_cases_separate(self):
        case=dict(self.base,pressure_mode='all',station_ratio=.72,bv_navigation='summer',
                  lwl_m=8.5,block_coefficient=.56,rina_acg_g=2.1,iso_duty='heavy')
        calc=panel_rules.preview(case)
        rows=self.check_bundle(calc)
        self.assertEqual([r['id'] for r in calc['loads']],['rina','bv','iso'])
        self.assertEqual(calc['iso']['details']['ISO_speed_kn'],case['speed_kn'])
        for key,row in zip(('rina','bv'),rows[:2]):
            self.assertEqual(float(row['pressure_kpa']),calc['empirical'][key])
        peer=panel_rules.preview(dict(case,pressure_mode='iso'))
        self.assertEqual(calc['iso_cross'],peer['rules'][:2])
        self.assertEqual(rows[2]['pressure_kpa'],'')

    def test_report_paginates_long_warnings_without_loss(self):
        calc=panel_rules.preview(dict(self.base,pressure_mode='all'))
        calc['warnings']=['Inspect the panel data. '*14+'marker'+str(i) for i in range(14)]
        calc['iso']['warnings']=['W'*167+' endofnotes']
        pages=_report_pages(calc)
        self.assertGreater(len(pages),4)
        lines=[]
        for page in pages:
            labels=[obj.get_text() for obj in page.ax.texts]
            warning=[t for t in page.ax.texts if t.get_position()[1]==801]
            self.assertEqual(' '.join(t.get_text() for t in warning),NOTICE)
            self.assertEqual([t.get_weight() for t in warning],['bold','normal','bold'])
            for obj in page.ax.texts:
                x,y=obj.get_position()
                if x==49:
                    self.assertLessEqual(y,779)
                    self.assertLessEqual(_width(obj.get_text(),obj.get_size()),502)
                    lines.append(obj.get_text())
            page.fig.clear()
        self.assertEqual(''.join(''.join(lines).split()),
                         ''.join(''.join(calc['warnings']+calc['iso']['warnings']).split()))


if __name__=='__main__':
    unittest.main()
