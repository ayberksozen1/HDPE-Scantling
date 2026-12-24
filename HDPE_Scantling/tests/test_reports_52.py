"""Accuracy at pressure, thickness and numerical screening boundaries."""
from itertools import product
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import custom_run
import fem_report
import panel_rules
import rule_export


def labels(page):
    result=[t.get_text() for t in page.ax.texts]
    page.fig.clear()
    return result


class Reports52(unittest.TestCase):
    def test_bv_station_remains_on_correct_side_of_boundary(self):
        for station,display,band in ((.69999,'0.69999','middle'),(.70,'0.700','transition')):
            c=custom_run.check(dict(pressure_mode='bv',station_ratio=station))
            text=labels(rule_export._basis(c))
            self.assertIn(display,text)
            self.assertIn(band,text)
            self.assertIn('Station x/LWL '+display,' '.join(fem_report._basis(c)))

    def test_entered_thickness_and_near_limit_deflection(self):
        c=custom_run.check(dict(thickness_mm=9.9999))
        text=labels(rule_export._comparison(c))
        self.assertIn('9.9999',text)
        self.assertIn('Entered thickness   9.9999 mm',text)
        self.assertIn('-1.00e-04',text)
        self.assertIn('RINA thickness by deflection, mm',labels(rule_export._basis(c)))
        c=custom_run.check(dict(thickness_mm=10.08))
        row=c['rules'][0]
        self.assertGreater(row['deflection_mm'],row['limit_mm'])
        p=rule_export._comparison(c)
        figures=[t.get_text() for t in p.ax.texts if t.get_position()[1]==611]
        p.fig.clear()
        self.assertGreater(float(figures[1]),float(figures[2]))
        self.assertLess(float(figures[3]),0)

    def test_iso_just_under_planing_threshold_and_negative_chine(self):
        c=custom_run.check(dict(pressure_mode='iso',zone='side',speed_kn=14.9996,iso_zc_m=-.15))
        self.assertEqual(c['iso']['details']['ISO_craft'],'displacement')
        text=labels(rule_export._iso(c))
        self.assertIn('14.9996',text)
        self.assertIn('Chine ZC relative to WL, m',text)
        basis=' '.join(fem_report._basis(c))
        self.assertIn('14.9996 kn',basis)
        self.assertIn('ZC -0.150 m relative to the waterline',basis)

    def test_equal_side_pressures_have_no_higher_candidate(self):
        c=custom_run.check(dict(pressure_mode='iso',zone='side',vessel_m=24,speed_kn=30,
                                width_mm=500,length_mm=1000))
        data=c['iso']['details']
        self.assertEqual(data['ISO_PSMD_kPa'],data['ISO_PSMP_kPa'])
        self.assertTrue(data['ISO_equal_candidates'])
        self.assertEqual(data['ISO_selection'],'Equal side pressures')
        self.assertIn('Equal side pressures',' '.join(labels(rule_export._iso(c))))
        self.assertIn('Equal pressures',' '.join(fem_report._basis(c)))
        # A displacement craft can use only the displacement side candidate.
        c=custom_run.check(dict(pressure_mode='iso',zone='side',vessel_m=24,speed_kn=15,
                                width_mm=500,length_mm=1000))
        self.assertFalse(c['iso']['details']['ISO_equal_candidates'])
        self.assertIn('displacement side only',' '.join(labels(rule_export._iso(c))))

    def test_craft_mode_and_pressure_branch_are_independent(self):
        a=json.loads((ROOT/'inputs/panel.json').read_text(encoding='utf-8-sig'))
        different=0
        for lh,v,z in product((6,9,12,15,18,21,24),(15,20,30,40),('bottom','side')):
            c=panel_rules.preview(dict(a,vessel_m=lh,speed_kn=v,zone=z,pressure_mode='all'))
            iso=c['iso']['details']
            basis=' '.join(fem_report._basis(c))
            self.assertIn(iso['ISO_craft'].capitalize()+' craft',basis)
            if iso['ISO_craft']!=iso['ISO_governing']:
                different+=1
                self.assertIn(iso['ISO_governing'].capitalize()+' branch',basis)
        self.assertGreater(different,0)

    def test_near_target_mesh_changes_and_nested_warning(self):
        job,case,_=fem_report._read(ROOT/'example','manual_NL_M3')
        job['mesh']=[dict(load_id='manual',model='NL',w_delta_pct=2.00001,
                          bx_delta_pct=5.00001,by_delta_pct=None,screen='CHECK')]
        pages=fem_report._study(job,case,'test')
        content=[item for page in pages for item in labels(page)]
        self.assertIn('2.00001',content)
        self.assertIn('5.00001',content)
        self.assertIn('Check',content)
        job['calculation']=custom_run.check(dict(pressure_mode='iso'))
        job['calculation']['warnings']=[]
        for warning in job['calculation']['iso']['warnings']:
            self.assertIn(warning,fem_report._remarks(job))


if __name__=='__main__':
    unittest.main()
