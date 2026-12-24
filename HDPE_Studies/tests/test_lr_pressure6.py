"""Independent pressure arithmetic and checks for the fixed LR comparator."""
from math import sqrt
import unittest

import lr_pressure


class LRPressureTests(unittest.TestCase):
    def sample(self, **changes):
        args = dict(L=9, V=20, zone="bottom",
                    h=dict(T_m=.5, z0_m=.1, z_bottom_m=.1, z_side_m=.5),
                    area="inshore", s=400)
        return lr_pressure.calculate(**dict(args, **changes))

    def test_published_unfactored_midship_calculation(self):
        # Elliott Bay Design Group, NCDOT Pedestrian Ferry, 3 March 2017,
        # pp. 7, 10–13. Figures use rounded hull inputs. No service, hull or
        # impact factors are imported from this different vessel type.
        for z, pm, ps in ((.34, 13.09, 39.42), (.61, 14.03, 36.68), (1.22, 16.10, 30.58)):
            with self.subTest(z=z):
                p = lr_pressure._midship(25.98, 1.22, .08, z, .51)
                self.assertAlmostEqual(p["LR_Hrm_m"], 1.61, delta=.005)
                self.assertAlmostEqual(p["LR_Pp_kPa"], 30.58, delta=.005)
                self.assertAlmostEqual(p["LR_Pm_kPa"], pm, delta=.05)
                self.assertAlmostEqual(p["LR_Ps_kPa"], ps, delta=.05)

    def test_9m_workboat(self):
        p = self.sample()
        self.assertEqual(p["LR_Ph_kPa"], 4.)
        self.assertEqual(p["LR_wave_governing"], "Pp")
        self.assertAlmostEqual(p["LR_Pp_kPa"], 18.)
        self.assertAlmostEqual(p["LR_Ps_kPa"], 22.)
        self.assertAlmostEqual(p["LR_p_kPa"], 27.5)
        side = self.sample(zone="side")
        self.assertAlmostEqual(side["LR_p_kPa"], 27.5)
        self.assertAlmostEqual(side["LR_local_Ps_kPa"], 18.)
        self.assertEqual(side["LR_local_Ph_kPa"], 0)
        self.assertNotIn("LR_t_mm", p)

    def test_branch_independence_and_speed_review(self):
        base = self.sample()
        self.assertNotIn("LR_MOTION_SPECIAL_REVIEW", base["LR_flags"])
        for area in ("inshore", "offshore"):
            r = self.sample(area=area, V=40, s=600)
            self.assertEqual(r["LR_p_kPa"], base["LR_p_kPa"])
            self.assertIn("LR_MOTION_SPECIAL_REVIEW", r["LR_flags"])
            self.assertIn("LR_NO_AREA_MULTIPLIER", r["LR_flags"])
        for L in (6, 9, 12, 15, 18):
            for V in (15, 20, 30, 40):
                r = self.sample(L=L, V=V, zone="side")
                self.assertAlmostEqual(r["LR_p_kPa"], 5 + 7.5 * sqrt(L))
                self.assertEqual(r["LR_wave_governing"], "Pp")

    def test_reject_out_of_scope(self):
        for arg in (dict(V=8), dict(V=True), dict(zone="unknown"), dict(area="unknown"),
                    dict(s=float("nan")), dict(h=dict(station_ratio=.8)),
                    dict(h=dict(T_m=.5, z0_m=.1, z_side_m=.6), zone="side"),
                    dict(h=dict(T_m=.5, z0_m=.2, z_bottom_m=.1))):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                self.sample(**arg)


if __name__ == "__main__":
    unittest.main()
