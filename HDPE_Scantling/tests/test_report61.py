"""Display choices must not alter design loads or the archived solution."""
from contextlib import redirect_stdout
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import custom_run
import fem_report
import rule_export


class Report61Tests(unittest.TestCase):
    def check_pdf(self, pdf, *required):
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertNotIn(b'/Author ', pdf)
        reader = shutil.which('pdftotext')
        if reader:
            text = subprocess.run([reader,'-enc','UTF-8','-layout','-','-'],
                                  input=pdf,check=True,capture_output=True).stdout.decode('utf-8')
            flat = ' '.join(text.split())
            for token in (rule_export.NOTICE, '2026', *required):
                self.assertIn(token,flat)

    def test_all_display_units_and_original_precision(self):
        expected = {'kPa': 14., 'Pa': 14000., 'MPa': .014, 'bar': .14, 'mbar': 140.,
                    'psi': 2.03052833, 'kgf/cm2': .14276027, 'N/mm2': .014}
        for code, number in expected.items():
            with self.subTest(code=code):
                fmt = rule_export._Pressure({'pressure_unit':code})
                self.assertAlmostEqual(float(fmt(14)), number, delta=.00005)
                self.assertIn(code.replace('m2','m²'),fmt.label(14))
                self.assertNotEqual(fmt(13.9999999,14.),fmt(14.,13.9999999))
        self.assertEqual(rule_export._Pressure().label(14.),'14.000 kPa')
        for unit in ('atm', '', ['kPa']):
            with self.assertRaises(ValueError):
                rule_export._Pressure({'pressure_unit':unit})

    def test_warning_and_monohull_scope(self):
        calc = custom_run.check(dict(pressure_mode='all',pressure_unit='N/mm2'))
        pages = rule_export._report_pages(calc)
        labels = []
        for page in pages:
            texts = page.ax.texts
            warning = [t for t in texts if t.get_position()[1]==801]
            self.assertEqual(' '.join(t.get_text() for t in warning),rule_export.NOTICE)
            self.assertTrue(all(t.get_color()=='#b91c1c' for t in warning))
            self.assertEqual([t.get_weight() for t in warning],['bold','normal','bold'])
            self.assertTrue(any('monohulls' in t.get_text() for t in texts))
            labels.extend(t.get_text() for t in texts)
            page.fig.clear()
        self.assertIn('p (N/mm²)',labels)
        self.assertIn('Bottom pressure, N/mm²',labels)
        self.assertIn('RINA station pressure, N/mm²',labels)
        self.assertFalse(any('kPa' in label for label in labels))
        self.assertTrue(any('NAV 30' in label for label in labels))
        self.assertTrue(any('BV service' in label for label in labels))

    def test_navigation_service_and_user_acceleration(self):
        tl = custom_run.check(dict(pressure_mode='tl',tl_service='motor_yacht',
                                   tl_navigation='ln_c',tl_depth_m=1.2))
        lr = custom_run.check(dict(pressure_mode='lr',lr_service='patrol',
                                   lr_navigation='g1',lr_hull='ldc'))
        rina = custom_run.check(dict(pressure_mode='rina',rina_navigation='smooth',
                                     rina_service='rescue',rina_acg_g=1.5))
        for case, fragments in [(tl,['motor yacht','LN-C','user input']),
                                (lr,['LDC','patrol','G1','Gf 0.600 recorded only']),
                                (rina,['Smooth sea','Rescue operation','S —'])]:
            basis = ' '.join(fem_report._basis(case))
            page = rule_export._basis(case)
            labels = ' '.join(t.get_text() for t in page.ax.texts)
            page.fig.clear()
            for fragment in fragments:
                self.assertIn(fragment, basis)
                self.assertIn(fragment, labels)

    def test_midship_reports_preserve_raw_loads(self):
        for mode, source in [('tl','Türk Loydu'),('lr','Lloyd’s Register')]:
            with self.subTest(mode=mode):
                calc = custom_run.check(dict(pressure_mode=mode,pressure_unit='kgf/cm2'))
                kpa = calc['details'][mode.upper()+'_p_kPa']
                with ZipFile(BytesIO(rule_export.export_bundle(calc))) as archive:
                    info = json.loads(archive.read('report_metadata.json'))
                    self.assertEqual(info['credit'],'2026')
                    self.assertEqual(info['pressure_mode'],mode)
                    self.assertEqual(info['pressure_unit'],'kgf/cm2')
                    self.assertEqual(info['stored_pressure_unit'],'kPa')
                    rows = list(csv.DictReader(StringIO(archive.read('loads.csv').decode('utf-8-sig'))))
                    self.assertEqual(float(rows[0]['pressure_kpa']),kpa)
                    self.check_pdf(archive.read('rule_report.pdf'),source,'kgf/cm²',
                                   f'{kpa/98.0665:.5f}','monohulls','2019' if mode=='tl' else 'LR-RU-005 (July 2026)')
                calc['details'][mode.upper()+'_p_kPa'] += 1.
                with self.assertRaises(ValueError):
                    rule_export._check_pressures(calc)

    def test_reference_fem_and_map_pdfs_in_different_units(self):
        for mode, source in [('tl','Türk Loydu'),('lr','Lloyd’s Register')]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                custom_run.writej(root/'input.json',dict(pressure_mode=mode,pressure_unit='MPa',
                                                         model='LIN',level=1))
                with redirect_stdout(StringIO()):
                    result=custom_run.solve(root)
                key=mode+'_LIN_M1'
                kpa=result['sets'][0]['p_kPa']
                archived=(root/'PANEL_RESULTS.zip').read_bytes()
                with ZipFile(BytesIO(archived)) as bundle:
                    maps=json.loads(bundle.read(key+'/field_maps.json'))
                    self.assertEqual(maps['pressure_unit'],'MPa')
                    self.assertEqual(maps['p_kPa'],kpa)
                    self.check_pdf(bundle.read(key+'/panel_maps.pdf'),f'{kpa/1000:.6f} MPa','MONOHULL')
                pdf=fem_report.render_report(root,key,pressure_unit='bar')
                self.check_pdf(pdf,source,f'{kpa/100:.5f} bar','monohulls','2019' if mode=='tl' else 'LR-RU-005 (July 2026)')
                self.assertEqual(archived,(root/'PANEL_RESULTS.zip').read_bytes())
                self.assertEqual(json.loads((root/'result.json').read_text(encoding='utf-8'))
                                 ['calculation']['inputs']['pressure_unit'],'MPa')


if __name__=='__main__':
    unittest.main()
