"""LR-RU-005 July 2026. Independent checks of a restricted research model."""
import math
import unittest
import lr_pressure as lr


class Shell2026(unittest.TestCase):
    def calc(self, zone='side', L=9, V=20, **options):
        h = dict(T_m=.5, z0_m=.1, z_bottom_m=.1, z_side_m=.5)
        return lr.calculate(L,V,zone,{**h,**options},'inshore',400)

    def test_midship_unsimplified_motion_and_pitch_floor(self):
        for L, V, cb in [(6,15,.36),(9,20,.45),(18,40,.5),(24,30,.63)]:
            r = self.calc(L=L,V=V,block_coefficient=cb,z_bottom_m=.24)
            fn = .515*(2*V/3)/math.sqrt(9.81*L)
            xm = max(.2,.45-.6*fn)
            km = 1+2.25*(.5-xm)**2/(cb+.2)
            cw_min = .0771*L*(cb+.2)**.3*math.exp(-.0044*L)/km
            hrm = cw_min*(1+2.25/(cb+.2)*(.5-xm)**2)
            fz = 1-(.5-.24)/.4*(1-math.exp(-math.tau*.4/L))
            self.assertAlmostEqual(r['LR_Hrm_m'],hrm)
            self.assertAlmostEqual(r['LR_Pm_kPa'],10*fz*hrm)
            self.assertAlmostEqual(r['LR_Pw_kPa'],6*math.sqrt(L))
            self.assertAlmostEqual(r['LR_Ps_kPa'],2.6+6*math.sqrt(L))
            self.assertAlmostEqual(r['LR_p_kPa'],1.25*(2.6+6*math.sqrt(L)))

    def test_paired_bottom_and_distinct_local_diagnostic(self):
        bottom = self.calc('bottom')
        for z, local in [(.5,22.5),(.3,25.),(.1,27.5)]:
            r = self.calc(z_side_m=z)
            self.assertEqual(r['LR_PSP_kPa'], bottom['LR_PBP_kPa'])
            self.assertAlmostEqual(r['LR_p_kPa'], 27.5)
            self.assertAlmostEqual(r['LR_local_factored_kPa'],local)
            self.assertIn('LR_PSP_EQUALS_PBP',r['LR_flags'])
        self.assertAlmostEqual(self.calc(z_bottom_m=.2)['LR_p_kPa'],26.25)
        self.assertNotIn('LR_PSP_EQUALS_PBP',bottom['LR_flags'])

    def test_all_service_and_hull_factors(self):
        factors={'cargo_a':1,'passenger':1,'passenger_a':1,'patrol':1.2,'crew_boat':1.1,
                 'passenger_b':1.1,'cargo_b':1.1,'yacht':1.1,'pilot':1.25,'workboat':1.25}
        self.assertEqual(set(factors),set(lr.SERVICE))
        for service,omega in factors.items():
            for hull,hf in [('hsc',1),('ldc',.95),('both',1),('neither',1)]:
                r = self.calc(lr_hull=hull,lr_service=service)
                self.assertEqual(r['LR_edition'],'2026-07')
                self.assertEqual(r['LR_delta_f'],1.)
                self.assertIn('ASSUMED',r['LR_flags'])
                self.assertEqual(r['LR_omega'],omega)
                self.assertAlmostEqual(r['LR_p_kPa'],22*hf*omega)

    def test_service_group_is_audit_only(self):
        for name,gf,hs in [('g1',.6,(.6,1)),('g2a',.8,(1.5,2.5)),('g6',1.25,(5.5,5.5)),
                           ('zone1',.8,(None,None)),('zone2',.75,(None,None))]:
            r = self.calc(lr_navigation=name)
            self.assertEqual(r['LR_Gf'],gf)
            self.assertEqual((r['LR_Hs_min_m'],r['LR_Hs_limit_m']),hs)
            self.assertAlmostEqual(r['LR_p_kPa'],27.5)
        self.assertIsNone(self.calc()['LR_Gf'])

    def test_reject_invalid_paired_bottom(self):
        for val in [None,True,.05,.5,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):
                self.calc(z_bottom_m=val)

    def test_motion_review_threshold(self):
        self.assertNotIn('LR_MOTION_SPECIAL_REVIEW',self.calc(V=32.4)['LR_flags'])
        self.assertIn('LR_MOTION_SPECIAL_REVIEW',self.calc(V=32.41)['LR_flags'])
