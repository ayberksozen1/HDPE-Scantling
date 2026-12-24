"""Independent arithmetic checks of the TL midship p1 branches."""
import itertools
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tl_pressure


def case(L=9, V=20, zone="bottom", area="inshore", s=400, **params):
    hull = dict(T_m=.5, z_bottom_m=.1, z_side_m=.5, H_m=1.175)
    return tl_pressure.calculate(L, V, zone, {**hull, **params}, area, s)


class TestTLMidship(unittest.TestCase):
    def test_nine_metre_reference(self):
        a, b = case(), case(zone="side")
        self.assertAlmostEqual(a["TL_h0_m"], .4)
        self.assertAlmostEqual(a["TL_raw_kPa"], 7.672)
        self.assertAlmostEqual(a["TL_p_kPa"], 11.75)
        self.assertAlmostEqual(b["TL_h0_m"], 0.)
        self.assertAlmostEqual(b["TL_h1_m"], .675)
        self.assertAlmostEqual(b["TL_raw_kPa"], 5.36625)
        self.assertAlmostEqual(b["TL_p_kPa"], 6.75)
        self.assertEqual(a["TL_governing"], "floor")
        self.assertEqual(b["TL_governing"], "floor")
        self.assertIn("TL_PLANING_P2_NOT_CHECKED", a["TL_flags"])
        self.assertNotIn("TL_PLANING_P2_NOT_CHECKED", b["TL_flags"])

    def test_alternate_hull_formula_control(self):
        # At L = 16, T = .5, z = .1 the load head is .4.
        # Bottom pressure = .96 * .6 + 9.76, lower bound = 10.
        a = case(L=16, V=15, H_m=1.)
        self.assertAlmostEqual(a["TL_p_kPa"], 10.336)
        self.assertEqual(a["TL_governing"], "formula")
        self.assertNotIn("TL_PLANING_P2_NOT_CHECKED", a["TL_flags"])
        # Side reference .2 m above waterline, .3 m below deck.
        b = case(L=16, zone="side", H_m=1., z_side_m=.7)
        self.assertAlmostEqual(b["TL_floor_kPa"], 3.)
        self.assertAlmostEqual(b["TL_p_kPa"], 8.745)
        self.assertEqual(b["TL_governing"], "formula")

    def test_speed_screen_and_area(self):
        self.assertNotIn("HIGH_SPEED", case(V=30)["TL_flags"])
        self.assertIn("HIGH_SPEED", case(V=30.01)["TL_flags"])
        ref = case(V=10)
        for v, area, s in itertools.product((15, 20, 30, 40), ("Inshore", "OFFSHORE"), (400, 500, 600)):
            self.assertEqual(case(V=v, area=area, s=s)["TL_p_kPa"], ref["TL_p_kPa"])

    def test_reference_grid(self):
        keys = set(case())
        for L, V, zone, area, s in itertools.product((6,9,12,15,18), (15,20,30,40),
                                                    ("bottom","side"), ("inshore","offshore"),
                                                    (400,500,600)):
            T = L / 18.
            h = dict(T_m=T, z_bottom_m=T / 5, z_side_m=T)
            a = tl_pressure.calculate(L,V,zone,h,area,s)
            self.assertEqual(set(a), keys)
            self.assertTrue(all(k.startswith("TL_") for k in a))
            self.assertNotIn("TL_t_mm", a)
            json.dumps(a, allow_nan=False)
            depth = T + {6:.6, 9:.675, 12:.75, 15:.825, 18:.90}[L]
            self.assertAlmostEqual(a["TL_H_m"], depth)
            p_ref = 10 * depth if zone == "bottom" else {
                6:6., 9:6.75, 12:7.5, 15:8.94375, 18:10.7325}[L]
            self.assertAlmostEqual(a["TL_p_kPa"], p_ref)
            fixed = tl_pressure.calculate(L,V,zone,dict(h,H_m=depth),area,s)
            self.assertAlmostEqual(fixed["TL_p_kPa"], p_ref)

    def test_invalid(self):
        for x in (dict(L=5.99),dict(V=45.01),dict(V=0),dict(zone="deck"),
                  dict(H_m=.5),dict(z_bottom_m=.5),dict(station_ratio=.6),
                  dict(area="unrecognized"),dict(s=0),dict(s=False),
                  dict(zone="side",z_side_m=.49),dict(zone="side",z_side_m=1.175),
                  dict(T_m=float("nan")),dict(H_m=float("inf")),dict(T_m=True)):
            with self.subTest(x=x), self.assertRaises(ValueError):
                case(**x)


if __name__ == "__main__":
    unittest.main()
