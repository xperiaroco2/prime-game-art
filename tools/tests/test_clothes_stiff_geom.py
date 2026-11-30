"""The stiff parts' skin weights, the plain maths (tools/blender/clothes_stiff_geom.py; art #199, r6)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import clothes_stiff_geom as S  # noqa: E402

CFG = ("bib=Chest:0.6+UpperChest:0.4;back=Chest:1;band=Hips:0.8+Spine:0.2;peak=UpperChest:0.7+@Shoulder:0.3;"
       "hinge=1.054,1.064;legs=0.95,1.0;strap_end=1.246,1.287;strap_top=1.40")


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
        self.assertEqual(S.plan("strap", 0.11, 0.05, 1.42, self.own, cfg), S.plan("strap", 0.11, 0.05, 1.42, self.own, self.cfg))
        self.assertEqual(S.plan("strap", 0.07, -0.05, 1.30, self.own, cfg), S.plan("strap", 0.07, -0.05, 1.30, self.own, self.cfg))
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


if __name__ == "__main__":
    unittest.main()
