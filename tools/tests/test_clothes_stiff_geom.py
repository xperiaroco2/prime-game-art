"""The stiff parts' skin weights, the plain maths (tools/blender/clothes_stiff_geom.py; art #199, r6)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import clothes_stiff_geom as S  # noqa: E402

CFG = ("bib=Chest:0.6+UpperChest:0.4;back=Chest:1;band=Hips:0.8+Spine:0.2;peak=UpperChest:0.7+@Shoulder:0.3;"
       "hinge=1.054,1.064;legs=0.95,1.0;strap_end=1.246,1.287;strap_top=1.40")


class Islands(unittest.TestCase):
    def test_parts(self):
        self.assertEqual(S.island_part(0, (0, 0, 0.2), (0, 0, 1.1), 0.5), "legs")
        self.assertEqual(S.island_part(3, (0, 0, 0.1), (0, 0, 0.25), 0.01), "cuff")
        self.assertEqual(S.island_part(3, (0, 0, 1.2), (0, 0, 1.25), 0.002), "patch")
        self.assertEqual(S.island_part(3, (0, 0, 1.28), (0, 0, 1.45), 0.01), "strap")
        self.assertEqual(S.island_part(3, (0, 0, 1.0), (0, 0, 1.06), 0.02), "band")
        self.assertEqual(S.island_part(3, (0, -0.09, 1.05), (0, 0.02, 1.29), 0.06), "bib_front")
        self.assertEqual(S.island_part(3, (0, 0.05, 1.05), (0, 0.12, 1.22), 0.05), "bib_back")

    def test_seat_pocket(self):
        # r12 G: a seat pocket (behind, under the band's strips) is its own part; a band strip round the back is not
        self.assertEqual(S.island_part(5, (0.04, 0.08, 0.835), (0.13, 0.12, 0.955), 0.012), "seat_pocket")
        self.assertEqual(S.island_part(5, (0.02, 0.01, 1.01), (0.13, 0.12, 1.06), 0.012), "band")

    def test_side_close(self):
        # r12 AB: the small panel bridging the bibs round a flank, either side; the band's side piece and a patch are not
        self.assertEqual(S.island_part(6, (0.10, -0.03, 1.045), (0.13, 0.02, 1.07), 0.0011), "side")
        self.assertEqual(S.island_part(6, (-0.13, -0.03, 1.045), (-0.10, 0.02, 1.07), 0.0011), "side")
        # up under the arm, to the back panel's side tops (the concept's side view: denim to the armpit behind the arm)
        self.assertEqual(S.island_part(6, (0.10, -0.04, 1.045), (0.14, 0.04, 1.18), 0.004), "side")
        # the back panel spans x = 0, a strap rises over 1.22, a seat pocket sits under the band: none is a side
        self.assertNotEqual(S.island_part(4, (-0.12, 0.05, 1.01), (0.12, 0.13, 1.24), 0.05), "side")
        self.assertNotEqual(S.island_part(7, (0.08, -0.06, 1.05), (0.14, 0.12, 1.42), 0.01), "side")
        self.assertNotEqual(S.island_part(9, (0.04, 0.10, 0.86), (0.12, 0.15, 0.98), 0.012), "side")
        self.assertEqual(S.island_part(6, (0.10, -0.03, 1.01), (0.13, 0.02, 1.06), 0.02), "band")
        self.assertEqual(S.island_part(6, (0.02, 0.05, 1.12), (0.06, 0.10, 1.2), 0.0011), "patch")

    def test_pocket_by_height_or_area(self):
        # r3-r11's pocket (top 1.184) and r12's re-read one (top 1.219, 0.16 x 0.14 m): both the pocket
        self.assertEqual(S.island_part(4, (-0.075, -0.1, 1.073), (0.075, -0.08, 1.184), 0.0165), "pocket")
        self.assertEqual(S.island_part(4, (-0.08, -0.1, 1.077), (0.08, -0.08, 1.219), 0.0227), "pocket")
        # a front island as big as a bib reaching over 1.2 stays the bib
        self.assertEqual(S.island_part(4, (-0.13, -0.1, 1.06), (0.13, -0.05, 1.29), 0.06), "bib_front")


class Sets(unittest.TestCase):
    def test_parse_normalises(self):
        self.assertEqual(S.parse_set("Chest:3+Spine:1"), {"Chest": 0.75, "Spine": 0.25})
        self.assertEqual(S.parse_set("Hips"), {"Hips": 1.0})

    def test_bad_sets(self):
        for bad in ("", "Chest:-1", "Chest:0"):
            with self.assertRaises(ValueError):
                S.parse_set(bad)

    def test_sided(self):
        self.assertEqual(S.sided({"@Shoulder": 0.3, "UpperChest": 0.7}, 0.1), {"LeftShoulder": 0.3, "UpperChest": 0.7})
        self.assertEqual(S.sided({"@Shoulder": 1.0}, -0.1), {"RightShoulder": 1.0})

    def test_top_keeps_four(self):
        w = S.top({"a": 0.1, "b": 0.2, "c": 0.3, "d": 0.25, "e": 0.15})
        self.assertEqual(set(w), {"b", "c", "d", "e"})
        self.assertAlmostEqual(sum(w.values()), 1.0)

    def test_config_requires_every_key(self):
        with self.assertRaises(ValueError):
            S.parse_config("bib=Chest")
        cfg = S.parse_config(CFG)
        self.assertEqual(cfg["hinge"], (1.054, 1.064))
        self.assertEqual(cfg["strap_top"], 1.40)


class Plan(unittest.TestCase):
    cfg = S.parse_config(CFG)
    own = {"LeftUpperLeg": 0.5, "Hips": 0.5}

    def test_plates_share_one_set(self):
        # every bib vertex over the hinge has the same weights: the plate moves as one
        a = S.plan("bib", 0.05, -0.1, 1.10, self.own, self.cfg)
        b = S.plan("bib", -0.10, -0.06, 1.23, self.own, self.cfg)
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["Chest"], 0.6)
        self.assertEqual(S.plan("back", 0.0, 0.1, 1.2, self.own, self.cfg), {"Chest": 1.0})

    def test_hinge_takes_the_band_under_its_top(self):
        self.assertEqual(S.plan("bib", 0.0, -0.1, 1.050, self.own, self.cfg), {"Hips": 0.8, "Spine": 0.2})
        mid = S.plan("bib", 0.0, -0.1, 1.059, self.own, self.cfg)
        self.assertTrue(0 < mid["Hips"] < 0.8 and 0 < mid["Chest"] < 0.6)

    def test_band_and_legs(self):
        self.assertEqual(S.plan("band", 0.1, 0.0, 1.03, self.own, self.cfg), {"Hips": 0.8, "Spine": 0.2})
        self.assertIsNone(S.plan("legs", 0.1, 0.0, 0.90, self.own, self.cfg))
        self.assertEqual(S.plan("legs", 0.1, 0.0, 1.01, self.own, self.cfg), {"Hips": 0.8, "Spine": 0.2})
        half = S.plan("legs", 0.1, 0.0, 0.975, self.own, self.cfg)
        self.assertAlmostEqual(half["LeftUpperLeg"], 0.25)

    def test_straps_ride_their_plate_then_the_shoulder(self):
        self.assertEqual(S.plan("strap", 0.1, -0.07, 1.23, self.own, self.cfg), S.plan("bib", 0.1, -0.1, 1.2, {}, self.cfg))
        self.assertEqual(S.plan("strap", -0.1, 0.1, 1.28, self.own, self.cfg), {"Chest": 1.0})
        self.assertEqual(S.plan("strap", 0.1, 0.0, 1.41, self.own, self.cfg), {"UpperChest": 0.7, "LeftShoulder": 0.3})
        self.assertIn("RightShoulder", S.plan("strap", -0.1, 0.05, 1.35, self.own, self.cfg))

    def test_strap_peak_own(self):
        cfg = S.parse_config(CFG.replace("peak=UpperChest:0.7+@Shoulder:0.3", "peak=own"))
        own = {"LeftShoulder": 0.6, "Neck": 0.4}
        self.assertEqual(S.plan("strap", 0.08, 0.0, 1.41, own, cfg), own)
        mid = S.plan("strap", 0.08, -0.05, 1.32, own, cfg)
        self.assertTrue(0 < mid["Chest"] < 0.6 and 0 < mid["Neck"] < 0.4)

    def test_smooth_weights_spreads_a_step(self):
        # a strip of 6: the ends pinned on two bones, a sharp step in the middle smoothed into a ramp
        ws = [{"A": 1.0}] * 3 + [{"B": 1.0}] * 3
        nb = [[1], [0, 2], [1, 3], [2, 4], [3, 5], [4]]
        out = S.smooth_weights(ws, nb, [False, True, True, True, True, False], 200)
        self.assertEqual(out[0], {"A": 1.0})
        self.assertEqual(out[5], {"B": 1.0})
        a = [w.get("A", 0.0) for w in out]
        self.assertTrue(all(x > y for x, y in zip(a, a[1:])))
        self.assertAlmostEqual(a[1], 0.8, places=2)   # linear between the pins
        self.assertAlmostEqual(sum(out[2].values()), 1.0)
        self.assertEqual(S.parse_config(CFG)["strap_smooth"], 0)

    def test_other_parts_keep_their_weights(self):
        self.assertIsNone(S.plan("cuff", 0.1, 0.0, 0.2, self.own, self.cfg))

    def test_strap_neck_keeps_the_body_weights_inside(self):
        cfg = S.parse_config(CFG + ";neck=0.08,0.10,1.36")
        self.assertEqual(cfg["neck"], (0.08, 0.10, 1.36))
        self.assertEqual(S.plan("strap", 0.07, 0.05, 1.42, self.own, cfg), S.top(self.own))
        for x, y, z in ((0.11, 0.05, 1.42), (0.07, -0.05, 1.30)):   # outside x1, under z0: as without neck=
            self.assertEqual(S.plan("strap", x, y, z, self.own, cfg), S.plan("strap", x, y, z, self.own, self.cfg))
        with self.assertRaises(ValueError):
            S.parse_config(CFG + ";neck=0.08,0.10")

    def test_solve_affine_inverts(self):
        m = [[0.0, -2.0, 0.0, 1.0], [1.0, 0.0, 0.0, -3.0], [0.0, 0.0, 0.5, 2.0]]
        p = (0.3, -1.2, 4.0)
        q = S.apply_affine(m, p)
        for a, b in zip(S.solve_affine(m, q), p):
            self.assertAlmostEqual(a, b)
        with self.assertRaises(ValueError):
            S.solve_affine([[1, 0, 0, 0], [2, 0, 0, 0], [0, 0, 1, 0]], (0, 0, 0))

    def test_rest_at_pose_lands_where_the_old_weights_did(self):
        # A: identity; B: a quarter turn about z and a shift. A vertex moved from A/B 0.5/0.5 to B alone keeps its
        # posed place; unchanged weights keep the rest.
        mats = {"A": [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0]],
                "B": [[0.0, -1.0, 0, 0.1], [1.0, 0.0, 0, 0], [0, 0, 1.0, 0.2]]}
        p, old, new = (0.2, 0.1, 1.0), {"A": 0.5, "B": 0.5}, {"B": 1.0}
        r = S.rest_at_pose(p, old, new, mats)
        want = S.apply_affine(S.blend_affine(mats, old), p)
        for a, b in zip(S.apply_affine(mats["B"], r), want):
            self.assertAlmostEqual(a, b)
        for a, b in zip(S.rest_at_pose(p, old, old, mats), p):
            self.assertAlmostEqual(a, b)



class PosedFix(unittest.TestCase):
    MATS = {"A": [[1, 0, 0, 0.1], [0, 1, 0, 0], [0, 0, 1, 0]],
            "B": [[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0.2]]}

    def test_rest_from_posed_round_trip(self):
        w = {"A": 3.0, "B": 1.0}
        rest = (0.3, -0.2, 1.1)
        q = S.apply_affine(S.blend_affine(self.MATS, S.normalise(w)), rest)
        for a, b in zip(S.rest_from_posed(q, w, self.MATS), rest):
            self.assertAlmostEqual(a, b, places=9)

    def test_relax_moves_only_the_moving(self):
        pts = [(0, 0, 0), (1, 0, 0), (2, 1, 0), (3, 0, 0), (4, 0, 0)]
        nbrs = [[1], [0, 2], [1, 3], [2, 4], [3]]
        out = S.relax_moving(pts, nbrs, {2}, 0.5)
        self.assertEqual(out[2], (2.0, 0.5, 0.0))  # halfway to its neighbours' mean (2, 0, 0)
        self.assertEqual(out[:2] + out[3:], pts[:2] + pts[3:])
        self.assertEqual(S.relax_moving(pts, nbrs, {2}, 1.0)[2], (2.0, 0.0, 0.0))


class BackFill(unittest.TestCase):
    """r12 AB: the back fill's knots and its fade around the trunk."""

    def test_bad_knots_named(self):
        # the fresh review: a missing colon, an empty d and non-finite values are refused naming the knot
        for bad in ("1.0", "1.0:", "nan:0.01", "1.0:inf", "0.9:0.01,x:0.02"):
            with self.assertRaises(ValueError) as cm:
                S.parse_knots(bad)
            self.assertIn("bad knot", str(cm.exception))

    def test_parse_knots(self):
        self.assertEqual(S.parse_knots("1.1:0.02, 0.9:0,1.0:0.03"), [(0.9, 0.0), (1.0, 0.03), (1.1, 0.02)])
        for bad in ("", "1.0:-0.01", "1.0:0.01,1.0:0.02"):
            with self.assertRaises(ValueError):
                S.parse_knots(bad)

    def test_knot_value_is_zero_outside(self):
        k = [(0.9, 0.0), (1.0, 0.04), (1.1, 0.0)]
        self.assertEqual(S.knot_value(0.85, k), 0.0)
        self.assertEqual(S.knot_value(1.15, k), 0.0)
        self.assertAlmostEqual(S.knot_value(0.95, k), 0.02)
        self.assertAlmostEqual(S.knot_value(1.0, k), 0.04)

    def test_full_at_the_back_none_at_the_sides_or_front(self):
        k = [(0.9, 0.0), (1.0, 0.04), (1.1, 0.0)]
        self.assertAlmostEqual(S.back_fill_dy(0.0, 0.10, 1.0, k, 0.02, 1.5), 0.04)
        self.assertEqual(S.back_fill_dy(0.12, 0.02, 1.0, k, 0.02, 1.5), 0.0)   # the side seam
        self.assertEqual(S.back_fill_dy(0.0, -0.08, 1.0, k, 0.02, 1.5), 0.0)   # the front
        # 45 degrees round: sin^1.5
        self.assertAlmostEqual(S.back_fill_dy(0.05, 0.07, 1.0, k, 0.02, 1.5), 0.04 * (0.5 ** 0.5) ** 1.5)
        self.assertEqual(S.back_fill_dy(0.0, 0.10, 1.2, k, 0.02, 1.5), 0.0)    # over the knots


class BandLevel(unittest.TestCase):
    """art #199 r12 AC: the band's centre back laid on the curve its flanks give."""

    def band(self):
        pts, lo, up, k = {}, set(), set(), 0
        for xi in range(-20, 21):
            x = xi * 0.005
            bump = max(0.0, 1 - abs(x) / 0.03)
            for r in range(5):
                z = 1.0 + 0.01 * r + 0.008 * bump * (1 - r / 4)
                pts[k] = (x, 0.1 - 2 * x * x + 0.02 * bump, z)
                (lo if r == 0 else up if r == 4 else set()).add(k)
                k += 1
        return pts, lo, up

    def test_the_v_and_the_ridge_go(self):
        pts, lo, up = self.band()
        m = S.band_level_moves(pts, lo, up, 0.035, 0.09)
        for i, (x, y, z) in pts.items():
            dy, dz = m.get(i, (0.0, 0.0))
            self.assertAlmostEqual(y + dy, 0.1 - 2 * x * x, places=6)
            self.assertAlmostEqual(z + dz, 1.0 + 0.01 * round((z + dz - 1.0) / 0.01), places=6)

    def test_flanks_untouched_and_one_sided_refused(self):
        pts, lo, up = self.band()
        m = S.band_level_moves(pts, lo, up, 0.035, 0.09)
        self.assertTrue(all(abs(pts[i][0]) < 0.05 for i in m))
        right = {i: p for i, p in pts.items() if p[0] >= 0}
        self.assertEqual(S.band_level_moves(right, lo & set(right), up & set(right), 0.035, 0.09), {})


if __name__ == "__main__":
    unittest.main()
