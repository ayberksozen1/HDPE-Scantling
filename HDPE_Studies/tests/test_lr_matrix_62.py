"""Cross-check every shipped LR combination independently of the pressure module."""
from collections import Counter
import math
import unittest
import study, research


class LRMatrix(unittest.TestCase):
    def test_lr_loads_and_aliases(self):
        plan = study.Plan(study.cases(),'all')
        audit = research.lr_audit(plan.rows)
        self.assertEqual(len(audit),240)
        by_zone = Counter()
        for r in plan.main:
            if r['pressure_source'] != 'LR':
                continue
            by_zone[r['zone']] += 1
            L = r['L_m']
            self.assertEqual(r['LR_edition'],'2026-07')
            # Pp controls throughout this fixed grid. Workboat and HSC factors.
            self.assertAlmostEqual(r['p_kPa'],1.25*(10*(.5-.1)*L/9 + 6*math.sqrt(L)))
            self.assertEqual(r['LR_PBP_kPa'],r['LR_PSP_kPa'])
            self.assertEqual(r['LR_wave_governing'],'Pp')
            self.assertNotIn('LR_2019_EDITION',r['flags'])
            self.assertEqual('LR_PSP_EQUALS_PBP' in r['flags'],r['zone']=='side')
            if r['zone']=='side':
                self.assertAlmostEqual(r['LR_local_factored_kPa'],7.5*math.sqrt(L))
        self.assertEqual(by_zone,{'bottom':300,'side':300})
        self.assertEqual(sum('LR_MOTION_SPECIAL_REVIEW' in r['LR_flags'] for r in audit),48)
        self.assertEqual(plan.describe()['lr_edition'],'2026-07')
        self.assertIn('LR 2026',study.preview('matrix')['pressures'])
        self.assertNotIn('LR 2019',study.preview('matrix')['pressures'])

    def test_audit_catches_inconsistent_plate_rows(self):
        plan = study.Plan(study.cases(),'matrix')
        r = next(r for r in plan.rows if r['pressure_source']=='LR')
        with self.assertRaises(ValueError):
            research.lr_audit([r,dict(r,LR_omega=1.2)])
        with self.assertRaises(ValueError):
            research.lr_audit([dict(r,p_kPa=r['p_kPa']+1.)])
