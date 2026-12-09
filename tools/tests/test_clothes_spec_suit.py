"""The suit's spec and drawing helpers (art #439, Gate 1): specs/suit_dims.toml, garment_spec's extra landmarks,
AxisSections and piece_box, and suit_drawing.zone_at. Plain Python; no Blender; the probe-based test skips when the
raw probe is missing."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))

import garment_spec as S  # noqa: E402
import suit_drawing as SD  # noqa: E402

SPEC = ROOT / "specs" / "suit_dims.toml"


def box_mesh(x0, x1, y0, y1, z0, z1, name="m"):
    """A closed box as a probe mesh (metres)."""
    v = [[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = [t for a, b, c, d in q for t in ([a, b, c, 0], [a, c, d, 0])]
    return {"name": name, "materials": [""], "vertices": v, "tris": tris}


class SuitSpec(unittest.TestCase):
    def setUp(self):
        self.spec = S.load_spec(SPEC)

    def test_consistent(self):
        self.assertEqual(S.check_spec(self.spec), [])

    def test_ring_clears_both_necks(self):
        d, h = SD.dims(self.spec), self.spec["heads"]
        for head in ("chameleon", "axolotl"):
            self.assertGreaterEqual(d["ring_inner_w"] - h[head]["neck_w"], 0.8, head)
            self.assertGreaterEqual(d["ring_inner_d"] - h[head]["neck_d"], 0.8, head)
        ax = h["axolotl"]
        self.assertGreaterEqual(d["ring_inner_w"] / 2 - max(abs(v) for v in ax["x_run"]), 0.3)
        self.assertGreaterEqual(d["ring_inner_d"] / 2 - (ax["y_run"][1] - h["ring_centre_y"]), 0.3)
        self.assertGreaterEqual(d["ring_inner_d"] / 2 - (h["ring_centre_y"] - ax["y_run"][0]), 0.3)

    def test_ring_hides_the_cut(self):
        d, lm = SD.dims(self.spec), self.spec["body"]["landmarks_cm"]
        self.assertGreater(d["ring_top_z"], lm["head_cut"])
        self.assertLess(d["ring_bottom_z"], lm["head_cut"])
        self.assertLess(d["ring_bottom_z"], d["collar_top_z"])
        self.assertLess(d["chest_plate_top_z"], d["ring_bottom_z"])

    def test_order_down_the_body(self):
        d = SD.dims(self.spec)
        z = ["ring_top_z", "ring_bottom_z", "chest_plate_top_z", "chest_plate_bottom_z", "belt_top_z", "belt_bottom_z",
             "guard_hem_z", "hip_band_bottom_z", "knee_band_top_z", "knee_pad_top_z", "knee_pad_bottom_z",
             "knee_band_bottom_z", "boot_top_z"]
        for a, b in zip(z, z[1:]):
            self.assertGreater(d[a], d[b], f"{a} over {b}")
        x = ["shoulder_band_in_x", "shoulder_band_out_x", "elbow_band_in_x", "elbow_band_out_x", "glove_cuff_x",
             "wrist_ring_x"]
        for a, b in zip(x, x[1:]):
            self.assertLess(d[a], d[b], f"{a} before {b}")
        self.assertLess(d["glove_cuff_x"], d["wrist_ring_x"] - d["wrist_ring_len"] / 2)

    def test_extra_landmarks_allowed(self):
        text = SPEC.read_text(encoding="utf-8").replace('of = "neck_w"', 'of = "no_such_size"', 1)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.toml"
            p.write_text(text, encoding="utf-8")
            with self.assertRaises(S.SpecError):
                S.load_spec(p)

    def test_zone_rules(self):
        spec = self.spec
        d = SD.dims(spec)

        class Flat:
            def hw(self, z):
                return 12.0

            def mid_y(self, z):
                return 0.0
        t = Flat()
        self.assertEqual(SD.zone_at(spec, t, (0, -8, 120), False), "tint")           # chest
        self.assertEqual(SD.zone_at(spec, t, (11, -2, 115), False), "dark")          # side insert
        self.assertEqual(SD.zone_at(spec, t, (11, -2, 115), False, 0.2), "tint")     # ... not where it faces forward
        self.assertEqual(SD.zone_at(spec, t, (0, -8, 105.7), False), "dark")         # belt
        self.assertEqual(SD.zone_at(spec, t, (0, -8, 90), False), "tint")            # guard
        self.assertEqual(SD.zone_at(spec, t, (11, -6, 83), False), "dark")           # hip band
        self.assertEqual(SD.zone_at(spec, t, (11, -6, 70), False), "tint")           # thigh
        self.assertEqual(SD.zone_at(spec, t, (11, -4, 53), False), "dark")           # knee
        self.assertEqual(SD.zone_at(spec, t, (11, 4, 30), False), "tint")            # shin
        self.assertEqual(SD.zone_at(spec, t, (11, 0, 5), False), "dark")             # boot
        self.assertEqual(SD.zone_at(spec, t, (30, 6, 129), False), "tint")           # upper arm
        self.assertEqual(SD.zone_at(spec, t, (41, 6, 129), False), "dark")           # elbow band
        self.assertEqual(SD.zone_at(spec, t, (d["wrist_ring_x"], 6, 129), False), "glow")
        self.assertEqual(SD.zone_at(spec, t, (70, 6, 129), False), "dark")           # glove
        self.assertEqual(SD.zone_at(spec, t, (0, 4.9, d["ring_top_z"] - 0.2), True), "glow")
        self.assertEqual(SD.zone_at(spec, t, (0, 4.9, 160), True), "head")


class AxisSectionsTest(unittest.TestCase):
    def test_cut_across_x(self):
        probe = {"meshes": [box_mesh(0.1, 0.5, -0.02, 0.04, 1.2, 1.3), box_mesh(-0.5, -0.1, -0.02, 0.04, 1.2, 1.3)]}
        ax = S.AxisSections(probe, None, 0)
        self.assertEqual(len(ax.pieces(0.3)), 1)
        box = S.piece_box(ax, 0.3, (0, 0.01, 1.25))
        self.assertAlmostEqual(box[0][0], 0.3, places=4)   # the plane sits 12 microns over the cut
        self.assertAlmostEqual(box[1][1] - box[1][0], 0.06, places=6)
        self.assertAlmostEqual(box[2][1] - box[2][0], 0.10, places=6)
        self.assertIsNone(S.piece_box(ax, 0.0, (0, 0, 0)))

    def test_nearest_piece(self):
        probe = {"meshes": [box_mesh(0.05, 0.15, 0, 0.1, 0, 1), box_mesh(-0.15, -0.05, 0, 0.1, 0, 1)]}
        sec = S.Sections(probe)
        box = S.piece_box(sec, 0.5, (-0.1, 0.05, 0))
        self.assertLess(box[0][1], 0)


@unittest.skipUnless(Path("C:/prime-art-raw/439-suit/probe/alien_chameleon_rest.json").exists(), "no raw probe")
class BodyA(unittest.TestCase):
    def test_landmarks_match_the_spec(self):
        spec = S.load_spec(SPEC)
        lm = spec["body"]["landmarks_cm"]
        probe = S.load_probe(spec["body"]["probe"])
        ex = S.limb_landmarks(probe, spec["body"]["mesh"])
        for k in ("head_cut", "neck_w", "neck_d", "elbow_x", "wrist_x", "upper_arm_d", "forearm_h", "calf_w",
                  "foot_l", "foot_w"):
            self.assertAlmostEqual(ex[k], lm[k], delta=0.02, msg=k)


if __name__ == "__main__":
    unittest.main()
