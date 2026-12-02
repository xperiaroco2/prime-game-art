"""sneaker_profile (art #199 r12 L): the concept's traced side profile, normalised; the silhouette masks and their
overlap; the profile-driven sneaker (sneaker_geom with Params.profile) follows the trace. No Blender."""
import dataclasses
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sneaker_geom as G  # noqa: E402
import sneaker_profile as SP  # noqa: E402
from test_sneaker_geom import synth_foot  # noqa: E402

SPEC = ROOT / "specs" / "dungarees_m8_dims.toml"


def box(w=1.0, h=0.3):
    """A rectangle as px chains (y down): top toe to heel, bottom toe to heel."""
    return {"top": [[0, 0], [w * 100, 0]], "bottom": [[0, h * 100], [w * 100, h * 100]], "sole": [[0, 20], [100, 20]]}


class TraceTest(unittest.TestCase):
    def test_from_px_normalises_by_length_from_the_toe_and_the_bottom(self):
        prof = SP.from_px(box(), 5.0)
        self.assertEqual(prof["length_px"], 100)
        self.assertEqual(prof["top"][0], (0.0, 0.3))
        self.assertEqual(prof["bottom"][-1], (1.0, 0.0))
        self.assertAlmostEqual(SP.height(prof, "top", 0.5), 0.3)
        self.assertAlmostEqual(SP.height(prof, "sole", 0.5), 0.1)
        self.assertEqual(prof["elev_deg"], 5.0)

    def test_the_specs_trace(self):
        prof = SP.load(SPEC)
        self.assertGreater(prof["length_px"], 140)
        xs = [p[0] for p in prof["poly"]]
        self.assertAlmostEqual(min(xs), 0.0)
        self.assertAlmostEqual(max(xs), 1.0)
        # the concept's low-top: the toe low, the lacing rising to the collar's front corner, the collar dipping under
        # the ankle and rising to the heel tab; the rubber about a third of the height at the instep
        toe, vamp, corner = (SP.height(prof, "top", x) for x in (0.05, 0.33, 0.66))
        dip, heel = SP.height(prof, "top", 0.8), SP.height(prof, "top", 0.97)
        self.assertLess(toe, vamp)
        self.assertLess(vamp, corner)
        self.assertLess(dip, corner)
        self.assertLess(dip, heel)
        self.assertTrue(0.25 < SP.height(prof, "sole", 0.5) / SP.height(prof, "top", 0.5) < 0.4)

    def test_drive_top_drops_the_heels_back(self):
        prof = SP.load(SPEC)
        top = SP.drive_top(prof)
        self.assertTrue(all(b[0] > a[0] for a, b in zip(top, top[1:])))
        self.assertLessEqual(top[-1][0], 0.985)


class MaskTest(unittest.TestCase):
    def test_masks_and_iou(self):
        sq = [(0.1, 0.0), (0.5, 0.0), (0.5, 0.2), (0.1, 0.2)]
        a = SP.mask_poly(sq, 0.01)
        self.assertEqual(len(a), 40 * 20)
        tris = [(sq[0], sq[1], sq[2]), (sq[0], sq[2], sq[3])]
        self.assertEqual(SP.mask_tris(tris, 0.01), a)
        half = SP.mask_poly([(0.3, 0.0), (0.7, 0.0), (0.7, 0.2), (0.3, 0.2)], 0.01)
        self.assertAlmostEqual(SP.iou(a, half), 1 / 3, places=6)

    def test_side_tris_box_the_shoe_toe_left(self):
        verts = [(0.0, 0.0, 0.0), (0.3, 0.0, 0.0), (0.3, 0.0, 0.1), (0.0, 0.0, 0.05)]
        tris = SP.side_tris(verts, [(0, 1, 2, 3)], 0.0)
        pts = {(round(p[0], 6), round(p[1], 6)) for t in tris for p in t}
        self.assertIn((0.0, 0.0), pts)  # the tip (u 0.3) at x 0
        self.assertIn((0.0, 0.333333), pts)
        self.assertIn((1.0, 0.0), pts)

    def test_overlap_of_the_trace_with_itself(self):
        prof = SP.from_px(box(), 0.0)
        verts = [(1.0 - x, 0.0, z) for x, z in prof["poly"]]
        faces = [tuple(range(len(verts)))]
        ov = SP.overlap(verts, faces, prof, cell=0.01)
        self.assertGreater(ov["iou"], 0.97)
        self.assertEqual(ov["top_diff_bands"], [0.0] * 5)


class DriveTest(unittest.TestCase):
    """The profile-driven sneaker on the synthetic foot: its rim, rubber and toe box follow the trace."""

    def setUp(self):
        self.foot = synth_foot()
        self.prof = SP.load(SPEC)
        self.p = dataclasses.replace(G.Params(), profile=self.prof)

    def test_rim_and_rubber_follow_the_trace(self):
        tip, L = G.span(self.foot, self.p)
        for u in (tip - 0.5 * L, tip - 0.8 * L):
            self.assertAlmostEqual(G.rim_prof_z(self.foot, self.p, u),
                                   SP.height(self.prof, "top", (tip - u) / L) * L - self.p.prof_collar
                                   if u < G.slot_rear(self.foot, self.p) - 0.03 else G.stay_z(self.foot, self.p, u),
                                   places=6)
        self.assertAlmostEqual(G.stay_z(self.foot, self.p, tip - 0.5 * L),
                               SP.height(self.prof, "top", 0.5) * L - self.p.prof_lace, places=6)

    def test_the_build_overlaps_the_trace_better_than_the_settings(self):
        plain = G.build(self.foot, G.Params())
        driven = G.build(self.foot, self.p)
        a = SP.overlap(plain.verts, plain.faces, self.prof)["iou"]
        b = SP.overlap(driven.verts, driven.faces, self.prof)["iou"]
        self.assertGreater(b, a)
        self.assertGreater(b, 0.75)
        self.assertLess(driven.tris, 3000)

    def test_dome_column_starts_on_the_rubber_and_ends_on_the_rim(self):
        out = G.outline(self.foot, self.p)
        tip_i = max(range(len(out)), key=lambda i: out[i][0])
        b = out[tip_i]
        o = (G.throat_u(self.foot, self.p) + self.p.gap / 2, 0.0)
        rows = G.dome_column(self.foot, self.p, out, b, o, 0.04, 0.07, 0.0)
        self.assertEqual(len(rows), self.p.upper_rows)
        self.assertAlmostEqual(rows[-1][2], 0.07, places=6)
        self.assertTrue(all(r[2] > 0.04 for r in rows))
        # no ridge: the crown's rows rise smoothly (no row above the next one's height plus the step)
        zs = [r[2] for r in rows]
        self.assertTrue(all(b_ >= a_ - 0.01 for a_, b_ in zip(zs, zs[1:])))


if __name__ == "__main__":
    unittest.main()
