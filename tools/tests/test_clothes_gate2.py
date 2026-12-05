"""Gate 2's plain maths (tools/blender/garment_gate2_geom.py, art #196): expressions, masks, raster, overlap, edges."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import body_drawing as D  # noqa: E402
import garment_drawing as GD  # noqa: E402
import garment_gate2 as GG  # noqa: E402
import garment_gate2_geom as G  # noqa: E402
import garment_spec as S  # noqa: E402

SPEC = Path(__file__).resolve().parents[2] / "specs" / "dungarees_dims.toml"
M8_SPEC = Path(__file__).resolve().parents[2] / "specs" / "dungarees_m8_dims.toml"

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def square(w, h, x0, y0, x1, y1):
    m = bytearray(w * h)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            m[y * w + x] = 1
    return m


class ResolveTest(unittest.TestCase):
    dims = {"bib_top_z": {"cm": 119.95}, "waistband_h": {"cm": 4.0}, "waistband_top_z": {"cm": 99.82}}
    lm = {"crotch": 70.8, "waist": 100.5}

    def test_build_first_then_spec_then_landmark(self):
        build = {"waistband_top_z": {"cm": 93.3}, "waistband_h": {"cm": None}}
        self.assertAlmostEqual(G.resolve("waistband_top_z+1", build, self.dims, self.lm), 94.3)
        self.assertAlmostEqual(G.resolve("waistband_top_z-waistband_h", build, self.dims, self.lm), 89.3)
        self.assertAlmostEqual(G.resolve("spec:waistband_top_z - 1", build, self.dims, self.lm), 98.82)
        self.assertAlmostEqual(G.resolve("crotch-3", {}, self.dims, self.lm), 67.8)
        self.assertEqual(G.resolve(12, {}, self.dims, self.lm), 12.0)

    def test_unknown_name(self):
        with self.assertRaises(ValueError):
            G.resolve("nope+1", {}, self.dims, self.lm)


class MaskTest(unittest.TestCase):
    def test_opening_drops_thin_stripes_keeps_blocks(self):
        w, h = 20, 30
        m = square(w, h, 2, 2, 17, 15)                      # a block 14 rows high
        for y in (20, 24):                                   # stripes 1 row high
            for x in range(w):
                m[y * w + x] = 1
        o = G.opening(m, w, h, 0, 3)
        self.assertEqual(sum(o[20 * w:25 * w]), 0)
        self.assertEqual(sum(o), sum(square(w, h, 2, 2, 17, 15)))

    def test_closing_and_fill_holes(self):
        w, h = 20, 20
        m = square(w, h, 3, 3, 16, 16)
        m[10 * w + 10] = 0
        m[8 * w + 5] = 0
        self.assertEqual(sum(G.fill_holes(m, w, h)), 14 * 14)
        gap = square(w, h, 2, 2, 8, 17)
        gap = bytearray(a | b for a, b in zip(gap, square(w, h, 10, 2, 17, 17)))   # a 1-px gap at x 9
        self.assertEqual(G.closing(gap, w, h, 1, 0)[10 * w + 9], 1)

    def test_colour_rule_and_keep_large(self):
        denim, teal, grey, navy = (45, 60, 100), (60, 180, 170), (200, 200, 205), (40, 45, 95)
        rows = [[denim, teal, grey, navy]]
        w, h, m = G.colour_mask(rows, [0, 0, 4, 1], {"b_minus_r": 15, "b_minus_g": 6, "max": 215})
        self.assertEqual(list(m), [1, 0, 0, 1])
        big = square(10, 10, 0, 0, 5, 5)
        big[9 * 10 + 9] = 1
        self.assertEqual(sum(G.keep_large(big, 10, 10, 0.1)), 36)


class SideTrisTest(unittest.TestCase):
    """build_mask's leg shift by triangle (art #199 r12 I): a triangle across the inseam moves whole with its side."""

    def test_inseam_triangle_moves_whole(self):
        shift = lambda u, z: 0.0 if u == 0 else (2.0 if u > 0 else -2.0)   # legs moved 2 cm apart
        tf = lambda u, z: (u, z)
        uzd = [(-0.2, 5.0, 0.0), (1.0, 5.0, 0.0), (1.0, 6.0, 0.0), (-1.0, 5.0, 0.0), (-1.0, 6.0, 0.0)]
        tris = GG.side_tris(uzd, [(0, 1, 2), (0, 3, 4)], shift, tf, (0, 0, 10, 10))
        self.assertEqual([p[0] for p in tris[0]], [1.8, 3.0, 3.0])     # centroid u > 0: all +2, no stretch
        self.assertEqual([p[0] for p in tris[1]], [-2.2, -3.0, -3.0])  # the other side: all -2
        widths = [max(p[0] for p in t) - min(p[0] for p in t) for t in tris]
        self.assertEqual([round(x, 6) for x in widths], [1.2, 0.8])     # each keeps its own width


class RasterTest(unittest.TestCase):
    def test_square_area(self):
        tris = [((2, 2), (12, 2), (12, 12)), ((2, 2), (12, 12), (2, 12))]
        self.assertEqual(sum(G.raster(tris, 20, 20)), 100)

    def test_depth_keeps_the_nearest(self):
        w = h = 10
        depth, owner = [1e9] * (w * h), bytearray(w * h)
        flat = [((0, 0, 5.0), (10, 0, 5.0), (10, 10, 5.0)), ((0, 0, 5.0), (10, 10, 5.0), (0, 10, 5.0))]
        # a tilted square, depth 0 at the left edge to 10 at the right: nearer than the flat one left of x = 5
        tilt = [((0, 0, 0.0), (10, 0, 10.0), (10, 10, 10.0)), ((0, 0, 0.0), (10, 10, 10.0), (0, 10, 0.0))]
        G.raster(flat, w, h, depth, owner, 1)
        G.raster(tilt, w, h, depth, owner, 2)
        for y in range(h):
            self.assertEqual([owner[y * w + x] for x in range(w)], [2] * 5 + [1] * 5)
        depth2, owner2 = [1e9] * (w * h), bytearray(w * h)
        G.raster(tilt, w, h, depth2, owner2, 2)   # the other order gives the same picture
        G.raster(flat, w, h, depth2, owner2, 1)
        self.assertEqual(owner2, owner)


class OverlapTest(unittest.TestCase):
    def test_iou_and_rows(self):
        w = h = 10
        a, b = square(w, h, 0, 0, 9, 4), square(w, h, 0, 0, 9, 9)
        o = G.overlap(a, b)
        self.assertAlmostEqual(o["iou"], 0.5)
        self.assertAlmostEqual(o["b_only"], 0.5)
        self.assertAlmostEqual(G.overlap(a, b, (0, 4), w)["iou"], 1.0)

    def test_edges_and_top(self):
        w = h = 10
        m = square(w, h, 3, 2, 6, 8)
        self.assertEqual(G.edges(m, w, h, 5, 0, 9), (3, 6))
        self.assertIsNone(G.edges(m, w, h, 9, 0, 9))
        self.assertEqual(G.top_row(m, w, h, 0, 9, 0, 9), 2)
        self.assertEqual(G.top_row(m, w, h, 0, 9, 0, 9, bottom=True), 8)

    def test_rows_to_heights(self):
        pairs = [(0.0, 945), (100.5, 440), (113.05, 372)]
        self.assertAlmostEqual(S.concept_row_to_z(pairs, 440), 100.5)
        self.assertAlmostEqual(S.concept_row_to_z(pairs, 406), (100.5 + 113.05) / 2)


class ConceptMapTest(unittest.TestCase):
    """The spec's placing on the concept (art #196, G2t3): her T-pose armpit against the concept's A-pose armpit
    skewed the band 113-125 cm (1 and 8.25 px/cm); it is left out of the mapping rows."""

    def setUp(self):
        self.spec = S.load_spec(SPEC)

    def test_unmapped_rows_left_out(self):
        pairs = S.concept_pairs(self.spec)
        self.assertNotIn(self.spec["body"]["landmarks_cm"]["armpit"], [z for z, _r in pairs])
        bad = dict(self.spec, concept=dict(self.spec["concept"], unmapped=["armpitt"]))
        with self.assertRaises(S.SpecError):
            S.concept_pairs(bad)

    def test_no_skewed_band(self):
        pairs = S.concept_pairs(self.spec)
        k = sorted((r0 - r1) / (z1 - z0) for (z0, r0), (z1, r1) in zip(pairs, pairs[1:]))
        med = k[len(k) // 2]
        for v in k:
            self.assertTrue(0.6 * med <= v <= 1.6 * med, (v, med))

    def test_bib_top_on_the_concepts(self):
        row = GD.concept_map(self.spec, "front")(0, self.spec["dims"]["bib_top_z"]["cm"])[1]
        self.assertAlmostEqual(row, 336, delta=1.0)   # the concept's bib top
        row = GD.concept_map(self.spec, "back")(0, self.spec["dims"]["back_top_z"]["cm"])[1]
        self.assertAlmostEqual(row, 342, delta=1.0)


class Gate2SpecTest(unittest.TestCase):
    def test_every_cross_reference_resolves(self):
        self.assertEqual(GG.check_gate2(S.load_spec(SPEC)), [])

    def test_misspelt_names_reported(self):
        spec = S.load_spec(SPEC)
        spec["gate2"]["stations"][0]["dim"] = "bib_top"
        spec["gate2"]["parts"]["bib"]["z"][1] = "bib_topz+1"
        spec["gate2"]["joins"][0]["on"] = "bibb"
        bad = " ".join(GG.check_gate2(spec))
        for word in ("'bib_top'", "bib_topz", "'bibb'"):
            self.assertIn(word, bad)

    def test_select_in_passed_and_checked(self):
        spec = S.load_spec(SPEC)
        spec["gate2"]["parts"]["bib"]["select_in"] = "reference"
        self.assertEqual(GG.check_gate2(spec), [])
        cfg = GG.motion_config(spec, {}, "x.blend")
        self.assertEqual(cfg["parts"]["bib"]["select_in"], "reference")
        self.assertEqual(cfg["parts"]["waistband"]["select_in"], "rest")
        spec["gate2"]["parts"]["bib"]["select_in"] = "stand"
        self.assertIn("select_in", " ".join(GG.check_gate2(spec)))

    def test_a_part_with_no_vertices_fails(self):
        spec = S.load_spec(SPEC)
        motion = {"parts": {n: {"verts": 0 if n == "bib" else 10} for n in spec["gate2"]["parts"]}, "clips": {}}
        rows = {r["check"]: r["pass"] for r in GG.motion_rows(spec, motion, None) if r["clip"] == "rest"}
        self.assertFalse(rows["part found: bib (vertices)"])
        self.assertTrue(rows["part found: waistband (vertices)"])

    def test_hand_mask_size_and_folder(self):
        import tempfile
        spec = S.load_spec(SPEC)
        box = spec["concept"]["boxes"]["front"]
        with tempfile.TemporaryDirectory() as td:
            D.Canvas(box[2] - box[0], box[3] - box[1], bg=(0, 0, 0)).save(Path(td) / "ok.png")
            D.Canvas(20, 20, bg=(0, 0, 0)).save(Path(td) / "small.png")
            spec["gate2"]["mask_front"] = "ok.png"
            w, h, m = GG.concept_garment(spec, None, "front", Path(td), Path(td))
            self.assertEqual((w, h, sum(m)), (box[2] - box[0], box[3] - box[1], 0))
            spec["gate2"]["mask_front"] = "small.png"
            with self.assertRaises(SystemExit):
                GG.concept_garment(spec, None, "front", Path(td), Path(td))

    def test_videos_of_this_build(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "char.blend").write_bytes(b"blend")
            (t / "char.glb").write_bytes(b"glb")
            (t / "other.blend").write_bytes(b"other")
            v = t / "video"
            v.mkdir()
            sha = G.file_sha256(t / "char.blend")
            src = {"glb": (t / "char.glb").as_posix(), "glb_sha256": G.file_sha256(t / "char.glb"),
                   "blend": None, "blend_sha256": None}
            (v / "spec.json").write_text(json.dumps({"video_camera": {"label": "torso"}, "source": src}))
            self.assertTrue(GG.video_source(v, t / "char.blend", sha)[0])
            self.assertFalse(GG.video_source(v, t / "other.blend", G.file_sha256(t / "other.blend"))[0])
            (v / "spec.json").write_text(json.dumps({"source": src}))
            self.assertFalse(GG.video_source(v, t / "char.blend", sha)[0])      # the whole-body camera
            (v / "spec.json").write_text(json.dumps({"video_camera": {"label": "torso"}}))
            self.assertFalse(GG.video_source(v, t / "char.blend", sha)[0])      # no build id

    def test_probe_of_another_build_refused(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            pr = Path(td) / "probe.json"
            pr.write_text(json.dumps({"blend_sha256": "aa"}))
            GG.build_of(pr, "aa", "--probe")
            with self.assertRaises(SystemExit):
                GG.build_of(pr, "bb", "--probe")


class StandTest(unittest.TestCase):
    """art #199 D1/D2, the engineer's option (a) (2026-12-05): bib_lean_deg and the side silhouette are measured on
    the build's dump in the stand (reference_clip's first frame), the targets and tolerances unchanged."""

    def test_m8_spec_measures_d1_d2_in_the_stand(self):
        spec = S.load_spec(M8_SPEC)
        self.assertEqual(GG.check_gate2(spec), [])
        self.assertEqual(GG.stand_cfg(spec), {"dims": ["bib_lean_deg"], "views": [], "align": "Hips"})
        # r12 AB, the director's D2 decision: the side view in the concept's stride, the threshold unchanged
        sd = GG.stride_cfg(spec)
        self.assertEqual(sd["views"], ["side"])
        self.assertEqual(list(sd["aim"])[:4], ["LeftUpperLeg", "LeftLowerLeg", "RightUpperLeg", "RightLowerLeg"])
        self.assertEqual((spec["dims"]["bib_lean_deg"]["cm"], spec["dims"]["bib_lean_deg"]["tol_cm"]), (0.0, 2.0))
        self.assertEqual(spec["gate2"]["overlap_min"]["side"], 0.7)

    def test_no_stand_by_default(self):
        self.assertEqual(GG.stand_cfg(S.load_spec(SPEC)), {"dims": [], "views": [], "align": "Hips"})

    def test_stand_aligned_on_the_rest_hips(self):
        rest = {"bones": {"Hips": {"head": [0.0, 0.043, 0.87], "tail": [0, 0, 1]}}, "meshes": []}
        stand = {"pose": "Idle_Loop frame 0", "bones": {"Hips": {"head": [0.0, 0.08, 0.841], "tail": [0, 0.08, 0.95]}},
                 "meshes": [{"name": "garment", "vertices": [[0.1, 0.1, 1.0]], "tris": []}]}
        out, d = GG.align_stand(stand, rest, "Hips")
        self.assertEqual([round(c, 4) for c in d], [0.0, -0.037, 0.029])
        self.assertEqual([round(c, 4) for c in out["meshes"][0]["vertices"][0]], [0.1, 0.063, 1.029])
        self.assertEqual([round(c, 4) for c in out["bones"]["Hips"]["head"]], [0.0, 0.043, 0.87])
        self.assertEqual(stand["meshes"][0]["vertices"][0], [0.1, 0.1, 1.0])     # the dump itself unchanged
        with self.assertRaises(SystemExit):
            GG.align_stand(stand, rest, "Spine")

    def test_bad_stand_reported(self):
        spec = S.load_spec(M8_SPEC)
        spec["gate2"]["stand"] = {"dims": ["bib_lean"], "views": ["top"], "clip": "Idle"}
        bad = " ".join(GG.check_gate2(spec))
        for word in ("'bib_lean'", "'top'", "'clip'"):
            self.assertIn(word, bad)
        spec["gate2"]["stand"] = {"dims": ["bib_lean_deg"]}
        del spec["gate2"]["reference_clip"]
        self.assertIn("reference_clip", " ".join(GG.check_gate2(spec)))

    def test_only_the_stand_rows_change(self):
        spec = S.load_spec(M8_SPEC)
        rest = {"bib_lean_deg": {"cm": -7.22, "how": "chord"}, "bib_top_z": {"cm": 129.1, "how": "top"}}
        stand = {"bib_lean_deg": {"cm": 0.8, "how": "chord"}, "bib_top_z": {"cm": 127.0, "how": "top"}}
        m = GG.apply_stand(spec, rest, stand, "Idle_Loop frame 1")
        self.assertEqual(m["bib_lean_deg"]["cm"], 0.8)
        self.assertEqual(m["bib_lean_deg"]["rest_cm"], -7.22)
        self.assertTrue(m["bib_lean_deg"]["how"].startswith("in the stand (Idle_Loop frame 1)"))
        self.assertEqual(m["bib_top_z"], rest["bib_top_z"])
        self.assertEqual(rest["bib_lean_deg"]["cm"], -7.22)           # the rest measures are not changed in place
        _, rows = GD.table(spec, m, "build")
        row = next(r for r in rows if r[0] == "bib_lean_deg")
        self.assertTrue(row[5])                                       # 0.8 within 0 +- 2
        m = GG.apply_stand(spec, rest, {}, "Idle_Loop frame 1")
        self.assertIsNone(m["bib_lean_deg"]["cm"])                    # not found in the stand: unmeasured, not rest's

    def test_stand_dump_must_be_the_reference_clip(self):
        spec = S.load_spec(M8_SPEC)
        GG.check_stand_probe(spec, {"pose": "Idle_Loop frame 1"})
        GG.check_stand_probe(spec, {"pose": "CharacterArmature|Idle frame 0"})
        for probe in ({}, {"pose": "Walk_Loop frame 1"}):
            with self.assertRaises(SystemExit):
                GG.check_stand_probe(spec, probe)

    def test_stand_rows_need_the_stand_dump(self):
        spec = S.load_spec(M8_SPEC)
        with self.assertRaises(SystemExit):
            GG.spec_numbers(spec, {"meshes": []}, None)



class StrideTest(unittest.TestCase):
    """art #199 r12 AB, the director's D2 decision: the side silhouette is drawn in a measurement pose matching the
    concept's stride (reference_clip's first frame with named bones turned), D1 stays in the stand."""

    def spec(self):
        spec = S.load_spec(M8_SPEC)
        spec["gate2"]["stand"] = {"dims": ["bib_lean_deg"], "views": [], "align": "Hips"}
        spec["gate2"]["stride"] = {"views": ["side"], "aim": {"LeftUpperLeg": -14, "LeftLowerLeg": -17.5}}
        return spec

    def test_cfg_and_aim_text_keep_the_order(self):
        cfg = GG.stride_cfg(self.spec())
        self.assertEqual(cfg["views"], ["side"])
        self.assertEqual(cfg["align"], "Hips")
        self.assertEqual(GG.aim_arg(cfg), "LeftUpperLeg=-14,LeftLowerLeg=-17.5")
        self.assertEqual(GG.stride_cfg(S.load_spec(SPEC)), {"views": [], "aim": {}, "align": "Hips"})

    def test_stride_dump_must_match_the_aim(self):
        spec = self.spec()
        good = {"pose": "CharacterArmature|Idle_Loop frame 0 aim LeftUpperLeg=-14,LeftLowerLeg=-17.5"}
        GG.check_stride_probe(spec, good)
        for pose in (None, "Idle_Loop frame 0", "Walk_Loop frame 0 aim LeftUpperLeg=-14,LeftLowerLeg=-17.5",
                     "Idle_Loop frame 0 aim LeftUpperLeg=-14"):
            with self.assertRaises(SystemExit):
                GG.check_stride_probe(spec, {"pose": pose} if pose else {})
        with self.assertRaises(SystemExit):       # a turned dump is no stand
            GG.check_stand_probe(spec, good)

    def test_bad_stride_reported(self):
        spec = self.spec()
        self.assertEqual(GG.check_gate2(spec), [])
        spec["gate2"]["stride"] = {"views": ["side", "top"], "aim": {"LeftUpperLeg": 120}, "clip": "Walk"}
        spec["gate2"]["stand"]["views"] = ["side"]
        bad = " ".join(GG.check_gate2(spec))
        for word in ("'top'", "'clip'", "LeftUpperLeg", "stand.views too"):
            self.assertIn(word, bad)
        spec["gate2"]["stride"] = {"views": ["side"]}
        self.assertIn("no aim", " ".join(GG.check_gate2(spec)))

def piece(pts):
    lo = tuple(min(q[k] for q in pts) for k in range(3))
    hi = tuple(max(q[k] for q in pts) for k in range(3))
    return {"pts": pts, "lo": lo, "hi": hi, "verts": len(pts)}


class BackAndSeatRowsTest(unittest.TestCase):
    """art #199 r12 AB: the seven rows Gate 2 left unmeasured (band_d, the back panel's side tops, the diamond patch,
    the seat), each by its spec definition."""

    def test_centre_depth(self):
        pts = [(0.0, -0.08, 1.0), (0.02, 0.09, 1.0), (0.12, 0.2, 1.0), (-0.04, -0.07, 1.0)]
        self.assertAlmostEqual(GD.centre_depth(pts), 17.0)          # x 0.12 is off the centre: left out
        self.assertIsNone(GD.centre_depth([(0.2, 0, 1.0)]))

    def outline(self, z_c, hw_t, z_v):
        """A peaked back panel's outline points: sides from (+-0.12, 1.05) up to (+-hw_t, z_c), the top up to z_v."""
        pts = []
        for i in range(11):
            t = i / 10
            for sgn in (1, -1):
                pts.append((sgn * (0.12 + (hw_t - 0.12) * t), 0.1, 1.05 + (z_c - 1.05) * t))
                pts.append((sgn * hw_t * (1 - t), 0.1, z_c + (z_v - z_c) * t))
        return pts

    def test_side_tops_on_a_peaked_and_a_bell_panel(self):
        c = GD.side_tops(self.outline(1.136, 0.1125, 1.24))
        self.assertEqual(sorted(round(q[0], 4) for q in c), [-0.1125, 0.1125])
        self.assertTrue(all(abs(q[2] - 1.136) < 1e-9 for q in c))
        c = GD.side_tops(self.outline(1.20, 0.082, 1.243))           # r12 Z's bell: sides narrowing upward
        self.assertTrue(all(abs(q[2] - 1.20) < 1e-9 for q in c))

    def test_back_panel_and_patch_pieces(self):
        panel = piece(self.outline(1.136, 0.1125, 1.24))
        strap = piece([(0.05, -0.05, 1.20), (0.15, 0.15, 1.40)])     # over the shoulder: its top over the collarbone
        front = piece([(-0.13, -0.1, 1.04), (0.13, -0.02, 1.29)])    # the bib: in front
        v = piece([(-0.05, 0.12, 1.20), (0.0, 0.12, 1.15), (0.0, 0.12, 1.16), (0.05, 0.12, 1.20)])
        pockets = piece([(0.04, 0.12, 0.84), (0.13, 0.12, 0.95)])
        pieces = [front, panel, strap, v, pockets]
        self.assertIs(GD.back_panel_piece(pieces, 105.0, 136.0), panel)
        self.assertIsNone(GD.back_panel_piece([front, strap], 105.0, 136.0))
        # a wide piece wholly on one side of her centre is no panel (side_tops would find no corner on the other)
        half = piece([q for q in self.outline(1.136, 0.1125, 1.24) if q[0] > 0.0])
        self.assertIsNone(GD.back_panel_piece([half], 105.0, 136.0))
        self.assertIs(GD.patch_piece(pieces, panel, 105.0, 124.0), v)
        self.assertAlmostEqual(GD.patch_bottom(v["pts"]), 1.155)
        self.assertIsNone(GD.patch_piece([front, panel, strap, pockets], panel, 105.0, 124.0))
        side = piece([(0.02, 0.12, 1.20), (0.10, 0.12, 1.15)])       # lowest point off the centre: no V
        self.assertIsNone(GD.patch_piece([side], panel, 105.0, 124.0))

    def test_rows_on_an_empty_garment_are_absent(self):
        spec = S.load_spec(M8_SPEC)
        body = {"meshes": []}
        m = GD.measure_build(spec, {"meshes": [{"name": "garment", "vertices": [], "tris": [], "materials": []}]},
                             S.Sections(body))
        for k in ("band_d", "back_side_top_z", "back_side_w", "patch_bottom_z", "patch_w", "seat_w", "seat_d"):
            self.assertIn(k, m)
            self.assertIsNone(m[k]["cm"])


class MotionTest(unittest.TestCase):
    def test_classify(self):
        spans = [(1.30, -0.12, 0.11, 0), (1.10, -0.15, 0.0, 0), (1.12, -0.13, -0.12, 0), (1.30, -0.12, 0.11, 0)]
        self.assertEqual(G.classify([400, 5000, 80, 120], spans, 1.25, 300), ["strap", "panel", "hardware", "strap"])

    def test_classify_by_material(self):
        # r12 P: buttons (121) and buckles (128) by their slot, the pockets (110) stay panels; a loose vertex by size
        spans = [(1.10, -0.15, 0.0, 0)] * 4
        mats = [{"hardware"}, {"hardware"}, {"trousers"}, set()]
        self.assertEqual(G.classify([121, 128, 110, 1], spans, 1.25, 60, mats, "hardware"),
                         ["hardware", "hardware", "panel", "hardware"])
        self.assertEqual(G.classify([121, 128, 110, 1], spans, 1.25, 60, mats),
                         ["panel", "panel", "panel", "hardware"])
        self.assertFalse(G.is_hardware(40, {"hardware", "trousers"}, 60, "hardware"))

    def test_verdict(self):
        self.assertTrue(G.verdict(2.9, 3.0))
        self.assertFalse(G.verdict(3.1, 3.0))
        self.assertIsNone(G.verdict(None, 3.0))
        self.assertTrue(G.verdict(0.85, 0.8, smaller_is_better=False))

    def test_stretch(self):
        rest = [[0, 0, 0], [0.01, 0, 0], [0.02, 0, 0]]
        now = [[0, 0, 0], [0.0102, 0, 0], [0.0202, 0, 0]]
        mx, p95 = G.stretch(rest, now, [[0, 1], [1, 2]])
        self.assertAlmostEqual(mx, 2.0, places=6)
        self.assertLessEqual(p95, mx)
        self.assertEqual(G.stretch(rest, now, []), (None, None))            # an empty part never passes
        self.assertEqual(G.stretch(rest, now, [[0, 0]]), (None, None))      # no edge over min_len

    @unittest.skipUnless(HAVE_NUMPY, "numpy (Blender's Python has it)")
    def test_stretch_numpy_like_lists(self):
        import numpy as np
        rng = np.random.default_rng(1)
        rest, now = rng.random((30, 3)), rng.random((30, 3))
        e = np.array([[i, i + 1] for i in range(29)])
        mx, p95 = G.stretch(rest, now, e)
        l0 = np.linalg.norm(rest[e[:, 0]] - rest[e[:, 1]], axis=1)
        r = np.abs(np.linalg.norm(now[e[:, 0]] - now[e[:, 1]], axis=1) / l0 - 1) * 100
        self.assertAlmostEqual(mx, float(r.max()), places=6)
        self.assertAlmostEqual(p95, float(np.percentile(r, 95)), places=6)



def disc(cx, cy, cz, r, t, axis, n=10):
    """A closed disc (two rims and two centres) of radius r and thickness t around axis 'x', 'y' or 'z'."""
    import math
    verts, tris = [], []
    for side in (-t / 2, t / 2):
        for k in range(n):
            a = 2 * math.pi * k / n
            u, v = r * math.cos(a), r * math.sin(a)
            verts.append({"x": (side, u, v), "y": (u, side, v), "z": (u, v, side)}[axis])
    verts += [{"x": (s, 0, 0), "y": (0, s, 0), "z": (0, 0, s)}[axis] for s in (-t / 2, t / 2)]
    for k in range(n):
        k2 = (k + 1) % n
        tris += [[k, k2, 2 * n, 0], [n + k, n + k2, 2 * n + 1, 0], [k, k2, n + k, 0], [k2, n + k2, n + k, 0]]
    return [[cx + p[0], cy + p[1], cz + p[2]] for p in verts], tris


def mesh(parts, materials=("cloth",)):
    vs, ts = [], []
    for v, t, mi in parts:
        o = len(vs)
        vs += v
        ts += [[a + o, b + o, c + o, mi] for a, b, c, _ in t]
    return {"name": "garment", "materials": list(materials), "vertices": vs, "tris": ts}


def panel(x0, x1, y, z0, z1, n=6):
    vs = [[x0 + (x1 - x0) * i / n, y, z0 + (z1 - z0) * j / n] for j in range(n + 1) for i in range(n + 1)]
    ts = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            ts += [[a, a + 1, a + n + 1, 0], [a + 1, a + n + 2, a + n + 1, 0]]
    return vs, ts


class HardwareTest(unittest.TestCase):
    def test_pieces(self):
        m = mesh([(*panel(-0.1, 0.1, -0.1, 0.9, 1.1), 0), (*disc(0.09, -0.11, 1.08, 0.008, 0.004, "y"), 1)],
                 ("cloth", "bronze"))
        ps = S.mesh_pieces(m)
        self.assertEqual([p["verts"] for p in ps], [49, 22])
        self.assertEqual(ps[1]["materials"], ["bronze"])
        self.assertAlmostEqual(ps[1]["centre"][2], 1.08, places=6)

    def test_disc_size_any_axis(self):
        for axis in ("x", "y", "z"):
            v, _t = disc(0.0, 0.0, 0.0, 0.009, 0.004, axis, n=16)
            d, th, _n = S.disc_size(v)
            self.assertAlmostEqual(th, 0.004, delta=2e-4, msg=axis)
            self.assertAlmostEqual(d, 0.018, delta=4e-4, msg=axis)   # a 16-gon: 0.018 at the corners

    def test_buttons_pocket_and_absent(self):
        spec = {"gate2": {"classify": {"hardware_max_verts": 60}}}
        bib = (*panel(-0.11, 0.11, -0.12, 0.92, 1.12), 0)
        buckles = [(*disc(x, -0.13, 1.10, 0.008, 0.004, "y"), 1) for x in (-0.09, 0.09)]
        sides = [(*disc(x, -0.04, 0.91, 0.009, 0.004, "x"), 1) for x in (-0.13, 0.13)]
        pocket = (*panel(-0.07, 0.07, -0.125, 1.0, 1.08, n=3), 0)
        probe = {"meshes": [mesh([bib, *buckles, *sides, pocket], ("cloth", "bronze"))]}
        hw = GD.mesh_hardware(spec, probe, 112.0, 93.0)
        self.assertEqual(len(hw["buckle_buttons"]), 2)
        self.assertEqual(len(hw["side_buttons"]), 2)
        self.assertAlmostEqual(hw["buckle_buttons"][0]["d"], 0.016, delta=4e-4)
        self.assertAlmostEqual(hw["side_buttons"][0]["z"], 0.91, places=6)
        self.assertAlmostEqual(hw["side_buttons"][0]["d"], 0.018, delta=4e-4)
        self.assertAlmostEqual(hw["pocket"]["w"], 0.14, places=6)
        self.assertAlmostEqual(hw["pocket"]["top"], 1.08, places=6)
        self.assertAlmostEqual(hw["pocket"]["bottom"], 1.0, places=6)
        # r12 P: round 24-sided buttons have more vertices than the limit; the material slot names them
        big = [(*disc(x, -0.13, 1.10, 0.008, 0.004, "y", n=40), 1) for x in (-0.09, 0.09)]
        probe = {"meshes": [mesh([bib, *big, pocket], ("cloth", "steel"))]}
        self.assertEqual(GD.mesh_hardware(spec, probe, 112.0, 93.0)["buckle_buttons"], [])
        spec_m = {"gate2": {"classify": {"hardware_max_verts": 60, "hardware_material": "steel"}}}
        self.assertEqual(len(GD.mesh_hardware(spec_m, probe, 112.0, 93.0)["buckle_buttons"]), 2)
        none = GD.mesh_hardware(spec, {"meshes": [mesh([bib])]}, 112.0, 93.0)
        self.assertEqual((none["buckle_buttons"], none["side_buttons"], none["pocket"]), ([], [], None))

    def test_built_bib_is_not_its_pocket(self):
        # r6: the legs the largest piece, the built bib a smaller one that fits the pocket's window too
        legs = (*panel(-0.2, 0.2, -0.1, 0.2, 1.0, n=8), 0)
        bib = (*panel(-0.12, 0.12, -0.11, 1.04, 1.24), 0)
        pocket = (*panel(-0.075, 0.075, -0.115, 1.07, 1.18, n=3), 0)
        hw = GD.mesh_hardware({}, {"meshes": [mesh([legs, bib, pocket], ("cloth",))]}, 124.1, 105.4)
        self.assertAlmostEqual(hw["pocket"]["w"], 0.15, places=6)
        self.assertAlmostEqual(hw["pocket"]["top"], 1.18, places=6)
        alone = GD.mesh_hardware({}, {"meshes": [mesh([legs, bib], ("cloth",))]}, 124.1, 105.4)
        self.assertIsNone(alone["pocket"])

    def test_pocket_by_material(self):
        bib = (*panel(-0.11, 0.11, -0.12, 0.92, 1.12), 0)
        pocket = (*panel(-0.06, 0.06, -0.12, 1.0, 1.06, n=2), 1)
        hw = GD.mesh_hardware({}, {"meshes": [mesh([bib, pocket], ("cloth", "denim_pocket"))]}, 112.0, 93.0)
        self.assertAlmostEqual(hw["pocket"]["w"], 0.12, places=6)
        self.assertIn("denim_pocket", hw["pocket"]["how"])

    def test_empty_garment_all_absent(self):
        spec = S.load_spec(SPEC)
        body = S.Sections({"meshes": []})
        res = GD.measure_build(spec, {"meshes": [{"name": "garment", "materials": [], "vertices": [], "tris": []}]},
                               body)
        self.assertEqual(set(res), set(spec["dims"]))
        self.assertTrue(all(v["absent"] and v["cm"] is None for v in res.values()))

    def test_absent_is_a_failure(self):
        spec = {"dims": {"buckle_d": {"cm": 1.6, "tol_cm": 0.3}, "strap_w": {"cm": 3.8, "tol_cm": 0.3}}}
        meas = {"buckle_d": {"cm": None, "how": "absent", "absent": True}}
        _md, rows = GD.table(spec, meas, "t")
        self.assertEqual([r[5] for r in rows], [False, None])



class BandTopTest(unittest.TestCase):
    """measure_build's band top (r5): a built band cinched at its top is read on its own piece, not the legs."""

    def piece(self, pts):
        return {"pts": pts, "pts_set": set(pts), "lo": tuple(min(p[k] for p in pts) for k in range(3)),
                "hi": tuple(max(p[k] for p in pts) for k in range(3))}

    def test_band_piece(self) -> None:
        legs = self.piece([(0.13, -0.05, 0.2), (0.13, -0.05, 1.01)])
        band = self.piece([(0.125, -0.02, 1.001), (0.11, -0.05, 1.054)])
        side = [(0.13, -0.05, 1.01), (0.125, -0.02, 1.001)]
        z, how = GD.band_top([legs, band], side, 110.2)
        self.assertAlmostEqual(z, 105.4)
        self.assertIn("separate band piece", how)

    def test_band_piece_height(self) -> None:
        """r12a3: waistband_h is the band piece's own height, though side's highest vertex is on the legs."""
        legs = self.piece([(0.13, -0.05, 0.2), (0.13, -0.05, 1.01)])
        band = self.piece([(0.125, -0.02, 1.001), (0.11, -0.05, 1.054)])
        side = [(0.13, -0.05, 1.01), (0.125, -0.02, 1.001)]
        p = GD.band_piece([legs, band], side, 110.2)
        self.assertIs(p, band)
        self.assertAlmostEqual((p["hi"][2] - p["lo"][2]) * 100, 5.3)
        self.assertIsNone(GD.band_piece([legs], side, 110.2))

    def test_fused_falls_back(self) -> None:
        legs = self.piece([(0.13, -0.05, 0.2), (0.13, -0.05, 1.01)])
        z, how = GD.band_top([legs], [(0.13, -0.05, 1.01)], 110.2)
        self.assertAlmostEqual(z, 101.0)
        self.assertIn("highest garment vertex", how)


class PokeClipTest(unittest.TestCase):
    def test_by_name_or_stem(self):
        poke = {"clips": {"Walk": {"max_count": 1}, "Jump_Land": {"max_count": 2}, "Idle_Loop": {"max_count": 3}}}
        self.assertEqual(GG.poke_clip(poke, "Walk_Loop"), {"max_count": 1})
        self.assertEqual(GG.poke_clip(poke, "Jump_Land"), {"max_count": 2})
        self.assertEqual(GG.poke_clip(poke, "Idle_Loop"), {"max_count": 3})
        self.assertIsNone(GG.poke_clip(poke, "Crouch_Fwd_Loop"))
        self.assertIsNone(GG.poke_clip({}, "Walk_Loop"))

if __name__ == "__main__":
    unittest.main()


class CentreGapTest(unittest.TestCase):
    """r12 H: the standoff rows measure the spec's "gap to the shirt", to the build's top when it has one."""

    def test_front_and_back(self):
        g = [(0.0, -0.10, 1.1), (0.03, -0.098, 1.1), (0.0, 0.08, 1.1), (0.2, -0.2, 1.1)]   # x 0.2: off the centre
        shirt = [(0.01, -0.092, 1.1), (0.0, 0.075, 1.1)]
        self.assertAlmostEqual(GD.centre_gap(g, shirt, False), 0.8)
        self.assertAlmostEqual(GD.centre_gap(g, shirt, True), 0.5)
        self.assertAlmostEqual(GD.centre_gap(g, shirt, False, 0.5), 0.3)   # her body less the 0.5 cm allowance
        self.assertIsNone(GD.centre_gap(g, [(0.1, -0.09, 1.1)], False))

    def test_measured_to_the_top_mesh(self):
        src = (Path(__file__).resolve().parents[1] / "blender" / "garment_drawing.py").read_text(encoding="utf-8")
        self.assertIn('S.Sections(probe, [top]) if any(m["name"] == top', src)


class DeviationTest(unittest.TestCase):
    """art #199 r12 AB: named deviations, an approved exception to one check for one body (the engineer accepted D2 as
    the body's and its Idle's, 2026-12-05); the threshold itself stays."""

    def setUp(self):
        self.spec = S.load_spec(M8_SPEC)
        self.dev = {d["id"]: d for d in self.spec["gate2"]["deviations"]}

    def sil(self, iou=0.547295, err=17.241379):
        st = {"name": "bib front at the bust", "err_mm": round(err, 1), "err_mm_exact": round(err, 6), "pass": abs(err) <= 15.0}
        side = {"overlap": {"iou": round(iou, 4), "iou_exact": round(iou, 6)}, "min": 0.7, "pass": iou >= 0.7, "stations": [st]}
        return {"front": {"overlap": {"iou": 0.81}, "pass": True, "stations": []}, "side": side,
                "back": {"overlap": {"iou": 0.82}, "pass": True, "stations": []}}

    def prints(self, bp="8be31ad2c93ab833"):
        return {("side", "chameleon_char", "crotch"): bp}

    def test_the_m8_spec_keeps_its_threshold_and_is_sound(self):
        self.assertEqual(self.spec["gate2"]["overlap_min"]["side"], 0.7)
        self.assertEqual(GG.check_deviations(self.spec), [])
        self.assertEqual(set(self.dev), {"D2-m8-idle-side", "D2-m8-idle-bib-front"})
        for d in self.dev.values():
            self.assertIn("Так, приймаємо", d["approved"])

    def test_applied_on_this_body(self):
        sil = self.sil()
        rec = GG.apply_deviations(self.spec, sil, self.prints())
        self.assertTrue(all(r["applied"] for r in rec))
        self.assertEqual(sil["side"]["deviation"], "D2-m8-idle-side")
        self.assertTrue(sil["side"]["pass"])
        self.assertEqual(sil["side"]["stations"][0]["deviation"], "D2-m8-idle-bib-front")

    def test_another_body_is_gated(self):
        sil = self.sil()
        rec = GG.apply_deviations(self.spec, sil, self.prints("0123456789abcdef"))
        self.assertFalse(any(r["applied"] for r in rec))
        self.assertFalse(sil["side"]["pass"])
        self.assertNotIn("deviation", sil["side"])
        self.assertIn("another body", rec[0]["why"])

    def test_worse_than_approved_fails(self):
        sil = self.sil(iou=0.52, err=19.0)
        rec = GG.apply_deviations(self.spec, sil, self.prints())
        self.assertFalse(any(r["applied"] for r in rec))
        self.assertFalse(sil["side"]["pass"])
        self.assertFalse(sil["side"]["stations"][0]["pass"])

    def test_bounds_are_the_approved_builds_unrounded_values(self):
        # the director, 2026-12-05: the bounds are ab10d's own unrounded values (shown as 0.547 and 17.2), compared
        # unrounded: ab10d's rerun passes; ab11i's 0.544929 (shown as 0.545) and one pixel worse fail
        d = {x["id"]: x for x in self.spec["gate2"]["deviations"]}
        self.assertEqual(d["D2-m8-idle-side"]["min_iou"], round(9165 / 16746, 6))
        self.assertEqual(d["D2-m8-idle-bib-front"]["max_mm"], round(8 / 4.64 * 10, 6))
        for v in d.values():
            self.assertIn("064c8c2d14fa578b5e3aa8eb1e82b4a3b1c748f97d68ef4312ecb7929a0149a6", v["approved"])
        a = G.overlap(bytearray([1] * 9165 + [1] * 3659 + [0] * 3922), bytearray([1] * 9165 + [0] * 3659 + [1] * 3922))
        self.assertEqual((a["iou"], a["iou_exact"]), (0.5473, 0.547295))
        sil = self.sil(iou=a["iou_exact"], err=8 / 4.64 * 10)
        self.assertTrue(all(r["applied"] for r in GG.apply_deviations(self.spec, sil, self.prints())))
        sil = self.sil(iou=round(9164 / 16747, 6), err=9 / 4.64 * 10)
        rec = GG.apply_deviations(self.spec, sil, self.prints())
        self.assertEqual([r["applied"] for r in rec], [False, False])
        sil = self.sil(iou=0.544929)
        rec = GG.apply_deviations(self.spec, sil, self.prints())
        self.assertFalse(sil["side"]["pass"])
        self.assertTrue(sil["side"]["stations"][0]["pass"])
        self.assertEqual([r["applied"] for r in rec], [False, True])

    def test_not_used_when_the_check_passes(self):
        sil = self.sil(iou=0.75, err=10.0)
        rec = GG.apply_deviations(self.spec, sil, self.prints())
        self.assertFalse(any(r["applied"] for r in rec))
        self.assertNotIn("deviation", sil["side"])

    def test_bad_entries_refused(self):
        spec = S.load_spec(M8_SPEC)
        d = spec["gate2"]["deviations"]
        d[0]["check"] = "overlap:top"
        d[1]["min_iou"] = 0.5
        d.append(dict(d[1], body_print="xyz", approved=""))
        bad = GG.check_deviations(spec)
        self.assertTrue(any("neither 'overlap:<view>'" in b for b in bad), bad)
        self.assertTrue(any("gives max_mm" in b for b in bad), bad)
        self.assertTrue(any("16 hex" in b for b in bad), bad)
        self.assertTrue(any("needs approved" in b for b in bad), bad)
        self.assertTrue(any("used twice" in b for b in bad), bad)

    def test_bounds_names_and_keys_refused(self):
        spec = S.load_spec(M8_SPEC)
        g2 = spec["gate2"]
        side, bib = (dict(x) for x in g2["deviations"])
        cases = [
            (dict(side, min_iou=0.0), "not between 0"),
            (dict(side, min_iou=0.7), "not between 0"),
            (dict(side, min_iou=True), "gives min_iou"),
            (dict(bib, max_mm=15.0), "not over the station's tolerance 15 mm"),
            (dict(bib, check="station:side:wrong"), "neither 'overlap:<view>'"),
            (dict(bib, check="station:front:bib front at the bust"), "neither 'overlap:<view>'"),
            (dict(bib, body_above="knee_cap"), "no landmark"),
            (dict(bib, colour="red"), "unknown key"),
        ]
        for d, msg in cases:
            g2["deviations"] = [d]
            bad = GG.check_deviations(spec)
            self.assertTrue(any(msg in b for b in bad), (msg, bad))
        twin = next(x for x in g2["stations"] if x["name"] == "bib front at the bust")
        g2["stations"].append(dict(twin))
        g2["deviations"] = [bib]
        self.assertTrue(any("two stations" in b for b in GG.check_deviations(spec)))

    def test_body_print_skips_the_feet_and_sees_the_pose(self):
        a = {"meshes": [{"name": "b", "vertices": [[0.0, 0.0, 0.1], [0.1, 0.2, 1.0]]}]}
        b = {"meshes": [{"name": "b", "vertices": [[0.3, 0.0, 0.1], [0.1, 0.2, 1.0]]}]}
        c = {"meshes": [{"name": "b", "vertices": [[0.0, 0.0, 0.1], [0.1, 0.2, 1.001]]}]}
        self.assertEqual(GG.body_print(a, "b", 0.8), GG.body_print(b, "b", 0.8))
        self.assertNotEqual(GG.body_print(a, "b", 0.8), GG.body_print(c, "b", 0.8))
        # a vertex on the floor counts however the floor was computed: 81.4 / 100 is 0.8140000000000001
        d = {"meshes": [{"name": "b", "vertices": [[0.0, 0.0, 0.814], [0.1, 0.2, 1.0]]}]}
        self.assertEqual(GG.body_print(d, "b", 81.4 / 100), GG.body_print(d, "b", 0.814))
        self.assertNotEqual(GG.body_print(d, "b", 0.814), GG.body_print(a, "b", 0.8))
