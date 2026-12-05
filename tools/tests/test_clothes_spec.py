"""The garment spec's loader and ratio maths (art #196, Gate 1): tools/blender/garment_spec.py and
specs/dungarees_dims.toml. Plain Python; no Blender, no raw files."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))

import garment_spec as S  # noqa: E402

SPEC = ROOT / "specs" / "dungarees_dims.toml"
LM = {"waist": 100.0, "collarbone": 125.0, "crotch": 70.0, "bust_w": 26.0}


class RatioMaths(unittest.TestCase):
    def test_height_between_landmarks(self):
        d = {"between": ["waist", "collarbone"], "ratio": 0.78, "cm": 0}
        self.assertAlmostEqual(S.at_ratio(LM, d), 119.5)
        self.assertAlmostEqual(S.ratio_of(LM, d, 119.5), 0.78)

    def test_height_past_a_landmark(self):
        d = {"between": ["crotch", "waist"], "ratio": 1.1, "cm": 0}
        self.assertAlmostEqual(S.at_ratio(LM, d), 103.0)

    def test_size_of_a_landmark(self):
        d = {"of": "bust_w", "ratio": 0.5, "cm": 0}
        self.assertEqual(S.kind(d), "size")
        self.assertAlmostEqual(S.at_ratio(LM, d), 13.0)
        self.assertAlmostEqual(S.ratio_of(LM, d, 6.5), 0.25)

    def test_fixed(self):
        d = {"cm": 3.8}
        self.assertEqual(S.kind(d), "fixed")
        self.assertEqual(S.at_ratio(LM, d), 3.8)

    def test_coinciding_landmarks_refused(self):
        with self.assertRaises(S.SpecError):
            S.ratio_of({"a": 1.0, "b": 1.0}, {"between": ["a", "b"], "ratio": 0.5}, 1.0)

    def test_within(self):
        d = {"cm": 10.0, "tol_cm": 0.5}
        self.assertTrue(S.within(d, 10.4))
        self.assertFalse(S.within(d, 10.6))
        self.assertIsNone(S.within(d, None))

    def test_lean(self):
        self.assertAlmostEqual(S.lean_deg(-0.11, 1.0, -0.11, 0.9), 0.0)
        self.assertGreater(S.lean_deg(-0.16, 1.1, -0.12, 0.93), 10)     # top forward


class Sections(unittest.TestCase):
    def probe(self):
        # a 1 x 1 m square tube, x and y in [-0.5, 0.5], z 0..1 (four quads as eight triangles)
        v = [[-.5, -.5, 0], [.5, -.5, 0], [.5, .5, 0], [-.5, .5, 0], [-.5, -.5, 1], [.5, -.5, 1], [.5, .5, 1], [-.5, .5, 1]]
        t = []
        for a in range(4):
            b = (a + 1) % 4
            t += [[a, b, b + 4, 0], [a, b + 4, a + 4, 0]]
        return {"bones": {}, "meshes": [{"name": "m", "materials": [""], "vertices": v, "tris": t}]}

    def test_one_closed_piece(self):
        sec = S.Sections(self.probe(), ["m"])
        pieces = sec.pieces(0.5)
        self.assertEqual(len(pieces), 1)
        lo, hi = S.trunk_x(sec, 0.5)
        self.assertAlmostEqual(lo, -0.5)
        self.assertAlmostEqual(hi, 0.5)

    def test_leg_x_splits_legs_touching_at_the_inseam(self):
        # r12 E: the 1 m tube as two trouser legs merged at the inseam: no leg without split, its own half with it
        sec = S.Sections(self.probe(), ["m"])
        self.assertIsNone(S.leg_x(sec, 0.5))
        lo, hi = S.leg_x(sec, 0.5, split=True)
        self.assertAlmostEqual(lo, 0.0, places=3)
        self.assertAlmostEqual(hi, 0.5)
        lo, hi = S.leg_x(sec, 0.5, side=-1.0, split=True)
        self.assertAlmostEqual(lo, -0.5)

    def test_trunk_x_outer_takes_the_band_strips_not_the_buttons(self):
        # r12 F: the 1 m tube (the trousers' top) with a side strip over it out to x 0.6 (the band) and a 2 cm
        # piece at x 0.7 (a button): the trunk piece alone, or its outer span with the strip and without the button
        pr = self.probe()
        m = pr["meshes"][0]

        def strip(xy):
            base = len(m["vertices"])
            for x, y in xy:
                m["vertices"] += [[x, y, 0], [x, y, 1]]
            for k in range(len(xy) - 1):
                a, b = base + 2 * k, base + 2 * k + 2
                m["tris"] += [[a, b, b + 1, 0], [a, b + 1, a + 1, 0]]
        strip([(0.4, -0.55), (0.6, 0.0), (0.4, 0.55)])
        strip([(0.69, -0.01), (0.71, 0.01)])
        sec = S.Sections(pr, ["m"])
        self.assertAlmostEqual(S.trunk_x(sec, 0.5)[1], 0.5)
        lo, hi = S.trunk_x(sec, 0.5, outer=True)
        self.assertAlmostEqual(lo, -0.5)
        self.assertAlmostEqual(hi, 0.6)

    def test_plane_on_a_vertex_row(self):
        sec = S.Sections(self.probe(), ["m"])       # z = 1.0 lies on the top vertices: moved up, no crossing
        self.assertEqual(sec.pieces(1.0), [])

    def test_top_on_x_reads_the_crossing_not_an_edge_beside_it(self):
        # two straps crossing at x = 0 in an X over y = 0.1 (slope 3, 4 cm tall across): their union's top on the
        # line x = 0 is the crossing's notch at 1.02, while a strap's upper edge 1 cm off the centre is at 1.05
        v, t = [], []
        for sg in (1, -1):
            xs = [-0.1, -0.05, -0.01, 0.01, 0.05, 0.1]
            k = len(v)
            for x in xs:
                v += [[x, 0.1, 1.0 + sg * 3 * x - 0.02], [x, 0.1, 1.0 + sg * 3 * x + 0.02]]
            for i in range(len(xs) - 1):
                a = k + 2 * i
                t += [[a, a + 2, a + 3, 0], [a, a + 3, a + 1, 0]]
        sec = S.Sections({"bones": {}, "meshes": [{"name": "m", "materials": [""], "vertices": v, "tris": t}]}, ["m"])
        near = max(q[2] for q in sec.pts if abs(q[0]) < 0.01 + 1e-9)
        self.assertAlmostEqual(near, 1.05)
        self.assertAlmostEqual(sec.top_on_x(0.0, 0.03, 0.5, 1.5), 1.02, places=3)
        self.assertIsNone(sec.top_on_x(0.0, 0.2, 0.5, 1.5))     # nothing behind y 0.2


class SpecFile(unittest.TestCase):
    def test_dungarees_spec_is_consistent(self):
        spec = S.load_spec(SPEC)
        self.assertEqual(S.check_spec(spec), [])
        self.assertEqual(spec["dims"]["bib_lean_deg"]["choice"], "B")
        for name in S.HEIGHTS:
            self.assertIn(name, spec["concept"]["rows"])

    def test_heights_ordered(self):
        spec = S.load_spec(SPEC)
        d = {k: v["cm"] for k, v in spec["dims"].items()}
        self.assertGreater(d["bib_top_z"], d["pocket_top_z"])
        self.assertGreater(d["pocket_bottom_z"], d["waistband_top_z"])
        self.assertGreater(d["waistband_top_z"], d["side_button_z"])
        self.assertGreater(d["hem_z"] - d["ankle_strip_h"], 10.0)

    def broken(self, text: str, extra: str = ""):
        good = SPEC.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.toml"
            assert not text or text in good, f"the spec has no {text!r} to break"
            p.write_text(good.replace(text, extra) if text else good + extra, encoding="utf-8")
            return S.load_spec(p)

    def test_cm_and_ratio_disagree(self):
        spec = S.load_spec(SPEC)
        spec["dims"]["bib_top_z"]["cm"] += 0.5
        self.assertEqual(len(S.check_spec(spec)), 1)

    def test_unknown_landmark_refused(self):
        with self.assertRaises(S.SpecError):
            self.broken('between = ["bust", "collarbone"]\nratio = 0.5455',
                        'between = ["bust", "elbow"]\nratio = 0.5455')

    def test_missing_tolerance_refused(self):
        with self.assertRaises(S.SpecError):
            self.broken("", '\n[dims.extra]\nwhat = "x"\ncm = 1.0\n')

    def test_missing_landmark_refused(self):
        with self.assertRaises(S.SpecError):
            self.broken("knee_w = 11.11\n")


if __name__ == "__main__":
    unittest.main()
