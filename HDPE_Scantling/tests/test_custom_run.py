"""Regression tests for the standalone study and its precomputed example."""
from pathlib import Path
import json
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import custom_run as module


class StudyTests(unittest.TestCase):
    def test_exact_width_and_two_pressures(self):
        r=module.check(dict(length_mm=755.25,width_mm=430,thickness_mm=18.4,zone='side',vessel_m=12,
                            speed_kn=30,pressure_mode='both',model='both',mesh_study=True))
        self.assertEqual(len(r['loads']),2)
        self.assertEqual(r['settings']['model'],'both')
        self.assertTrue(r['settings']['mesh_study'])
        self.assertEqual(r['inputs']['thickness_mm'],18.4)
        self.assertNotEqual(r['loads'][0]['pressure_kpa'],r['loads'][1]['pressure_kpa'])

    def test_guards(self):
        for arg in [dict(level=0),dict(level=True),dict(model='X'),dict(mesh_study=1),
                    dict(length_mm=399),dict(pressure_kpa=0),dict(unrecognised=10)]:
            with self.assertRaises(ValueError):
                module.check(arg)

    def test_refinement(self):
        rows=[dict(load_id='manual',model='NL',mesh=n,w_mid_mm=w,
                   max_abs_by_MPa=3,max_abs_bx_MPa=4) for n,w in [(2,9),(3,9.9),(4,10)]]
        self.assertEqual(module.mesh_summary(rows[:2]),[])
        r=module.mesh_summary(rows)[0]
        self.assertAlmostEqual(r['w_delta_pct'],1)
        self.assertEqual(r['screen'],'WITHIN_TARGET')
        rows[-1]['max_abs_by_MPa']=3.2
        self.assertEqual(module.mesh_summary(rows)[0]['screen'],'CHECK')

    def test_example_provenance(self):
        folder=ROOT/'example'
        info=json.loads((folder/'result.json').read_text('utf-8'))
        case=info['sets'][0]
        maps=json.loads((folder/case['id']/'field_maps.json').read_text('utf-8'))
        self.assertEqual(len(maps['fields']),18)
        for key,metric in [('vm','max_von_mises_MPa'),('r','final_max_r_pct'),('w','w_mid_mm')]:
            self.assertAlmostEqual(maps['fields'][key]['max'],case[metric])
        with zipfile.ZipFile(folder/'PANEL_RESULTS.zip') as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(json.loads(z.read('result.json')),info)
            self.assertEqual(json.loads(z.read(case['id']+'/field_maps.json')),maps)


if __name__=='__main__':
    unittest.main()
