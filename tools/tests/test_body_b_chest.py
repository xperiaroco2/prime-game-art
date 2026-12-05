"""Body B's chest, round 3 and its profile fix (art#415): the settings body_b_chest.py reads
(`body_dims/chest_b.toml`: every key it needs, the variants growing from a to c, b the tipped hull, nothing moved
within the neck ring's normal blend) and the chest grid's
shots in alien_beside_run.py (one row per variant at the game distance and close up, the shape rows, the concept's
crops inside its panels). Plain Python: no Blender, no Godot, no raw files."""

from __future__ import annotations

import sys
import tomllib
import unittest

from runner import common

sys.path.insert(0, str(common.ROOT / "tools" / "blender"))
import alien_beside_run as BESIDE  # noqa: E402

CHEST = common.ROOT / "tools" / "blender" / "body_dims" / "chest_b.toml"
B_TABLE = common.ROOT / "tools" / "blender" / "body_dims" / "B.toml"
RING_BLEND_MM = 30.0  # body_b_axolotl.RING_BLEND_M: her own normals blend in under the ring


class ChestSettings(unittest.TestCase):
    def setUp(self):
        self.cfg = tomllib.loads(CHEST.read_text(encoding="utf-8"))
        self.ring = tomllib.loads(B_TABLE.read_text(encoding="utf-8"))["keys"]["ring_z"]

    def test_keys(self):
        for key in ("z0", "z1", "x1", "ease", "sigma", "taubin", "axis_y", "face_min", "face_full", "level_min",
                    "level_full", "arm_free", "arm_fixed"):
            self.assertIn(key, self.cfg["smooth"])
        for key in ("z_lo", "z_hi", "delta", "sigma", "ease", "fill_only"):
            self.assertIn(key, self.cfg["bridge"])
        for key in ("x0", "x1", "z0", "z1", "y_back", "ease", "sigma", "rounds", "lam", "mu"):
            self.assertIn(key, self.cfg["collar"])
        self.assertEqual(sorted(self.cfg["variants"]), ["a", "b", "c"])
        for v in self.cfg["variants"].values():
            for key in ("cx", "cz", "rx", "rz_up", "rz_dn", "depth", "soften", "weight_core"):
                self.assertIn(key, v)
            if v.get("profile", "bell") == "bell":
                for key in ("p_up", "p_dn"):
                    self.assertIn(key, v)
            else:
                self.assertEqual(v["profile"], "hull")
                for key in ("ay", "fillet", "hull_in", "hull_out", "aim", "tilt", "w_in", "w_out"):
                    self.assertIn(key, v)

    def test_b_is_the_hull(self):
        """The engineer kept B (2026-12-04) with its profile fixed: an ellipsoid the body is brought forward to,
        tipped up for Idle, the same 26 mm."""
        b = self.cfg["variants"]["b"]
        self.assertEqual(b.get("profile"), "hull")
        self.assertEqual(b["depth"], 26.0)
        self.assertGreater(b["ay"], b["depth"], "the ellipsoid's rim must sit behind the centre point")
        self.assertGreater(b["fillet"], 0.0)
        self.assertLess(b["hull_in"], b["hull_out"])
        self.assertTrue(0.0 <= b["aim"] <= 1.0)
        self.assertTrue(0.0 < b["tilt"] < 30.0)
        self.assertLess(b["w_in"], b["w_out"])

    def test_variants_grow(self):
        v = self.cfg["variants"]
        self.assertLess(v["a"]["depth"], v["b"]["depth"])
        self.assertLess(v["b"]["depth"], v["c"]["depth"])
        for x in v.values():
            self.assertGreater(x["cx"], x["rx"] * 0.5, "the rounds must not merge into one at the middle")
            self.assertLessEqual(x["weight_core"], 1.0)

    def test_below_the_ring(self):
        top = self.ring - RING_BLEND_MM
        self.assertLessEqual(self.cfg["smooth"]["z1"], top)
        self.assertLessEqual(self.cfg["collar"]["z1"], top)
        self.assertLess(self.cfg["bridge"]["z_hi"], self.cfg["smooth"]["z1"])
        self.assertTrue(self.cfg["bridge"]["fill_only"], "taking the old mass away folded its flanks")
        for x in self.cfg["variants"].values():
            self.assertLess(x["cz"] + x["rz_up"], top)
            # the lean toward UpperChest reaches up to w_out x rz_dn
            if x.get("profile") == "hull":
                self.assertLess(x["cz"] + x["w_out"] * x["rz_dn"], top)


class ChestShots(unittest.TestCase):
    def test_rows(self):
        shots = BESIDE.shots("chest", True, 3, "C:/x/ref.png")
        names = [s["name"] for s in shots]
        self.assertEqual(names, ["chest_0", "chest_0_shape", "chest_1", "chest_1_shape", "chest_2", "chest_2_shape",
                                 "chest_c3s"])
        row = shots[0]["cells"]
        self.assertEqual(len(row), 6)
        self.assertEqual([c["yaw"] for c in row], [0, 0, 35, 35, 90, 90])
        self.assertTrue(all(c["clip"] == "Idle" for c in row))
        self.assertEqual([("dist" in c) for c in row], [True, False] * 3)
        self.assertTrue(all(s.get("cells_out") for s in shots))
        shape = shots[1]["cells"]
        self.assertEqual({c["clip"] for c in shape}, {"Idle", "rest", "Walk", "Sprint_Fwd"})
        self.assertTrue(all(c["debug"] in (1, 2) for c in shape))

    def test_concept_crops(self):
        ref = BESIDE.shots("chest", False, 1, "C:/x/ref.png")[-1]["cells"]
        self.assertEqual(len(ref), 6)
        for cell in ref:
            x, y, w, h = cell["rect"]
            inside = [p for p in BESIDE.C3S_PANELS.values()
                      if p[0] <= x and x + w <= p[0] + p[2] and p[1] <= y and y + h <= p[1] + p[3]]
            self.assertTrue(inside, f"{cell['rect']} leaves the concept's panels")
            self.assertGreater(cell["scale"], 0.0)

    def test_no_ref_no_concept(self):
        self.assertNotIn("chest_c3s", [s["name"] for s in BESIDE.shots("chest", False, 1, "")])


if __name__ == "__main__":
    unittest.main()
