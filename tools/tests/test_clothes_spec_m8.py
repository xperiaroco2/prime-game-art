"""The M8 dungarees outfit's spec (art #199, Gate 1): specs/dungarees_m8_dims.toml loads, its cm and ratios agree
(the dungarees, the top and the shoes: garment_spec.all_dims), its Gate 2 section resolves with the game's 18 clips,
it lands on the concept's rows, and the drawing draws its cross-back and crew neck. Plain Python; no Blender, no raw
files."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))

import garment_drawing as GD  # noqa: E402
import garment_gate2 as GG  # noqa: E402
import garment_spec as S  # noqa: E402

SPEC = ROOT / "specs" / "dungarees_m8_dims.toml"
PACKAGE = ROOT / "assets" / "character" / "alien_chameleon" / "package.json"


class M8SpecTest(unittest.TestCase):
    def setUp(self):
        self.spec = S.load_spec(SPEC)
        self.d = {k: v["cm"] for k, v in self.spec["dims"].items()}

    def test_consistent_in_every_table(self):
        self.assertEqual(S.check_spec(self.spec), [])
        names = [n for n, _d in S.all_dims(self.spec)]
        for name in ("bib_top_z", "top.neck_front_z", "top.stripe_period", "shoes.rim_z"):
            self.assertIn(name, names)

    def test_a_wrong_number_in_another_garment_is_refused(self):
        spec = S.load_spec(SPEC)
        spec["dims_top"]["neck_front_z"]["cm"] += 0.5
        self.assertEqual(len(S.check_spec(spec)), 1)
        self.assertIn("top.neck_front_z", S.check_spec(spec)[0])

    def test_four_material_slots(self):
        self.assertEqual(self.spec["garment"]["slots"], ["top", "trousers", "shoes", "hardware"])

    def test_gate2_resolves_with_the_games_clips(self):
        self.assertEqual(GG.check_gate2(self.spec), [])
        rows = json.loads(PACKAGE.read_text(encoding="utf-8"))["clip_rows"]
        self.assertEqual(sorted(self.spec["gate2"]["clips"]), sorted(r["set_name"] for r in rows))
        self.assertIn(self.spec["gate2"]["reference_clip"], self.spec["gate2"]["clips"])

    def test_heights_ordered(self):
        d, top = self.d, {k: v["cm"] for k, v in self.spec["dims_top"].items()}
        rim = self.spec["dims_shoes"]["rim_z"]["cm"]
        chain = [rim, d["hem_z"], d["hem_z"] + d["turnup_h"], top["hem_z"], d["waistband_top_z"] - d["waistband_h"],
                 d["side_button_z"], d["waistband_top_z"], d["pocket_bottom_z"], d["pocket_top_z"], d["buckle_z"],
                 d["bib_top_z"], top["neck_front_z"], top["neck_back_z"]]
        self.assertEqual(chain, sorted(chain))
        self.assertAlmostEqual(d["hem_z"] - d["ankle_strip_h"], rim, delta=0.05)
        self.assertLess(d["patch_bottom_z"], d["back_top_z"])
        self.assertLess(d["waistband_top_z"], d["back_side_top_z"])

    def test_straps_outside_the_collar_and_flush_with_the_bib(self):
        d, neck = self.d, self.spec["dims_top"]["neck_w"]["cm"]
        self.assertGreaterEqual(d["strap_x"] - d["strap_w"] / 2, neck / 2 - 0.05)
        self.assertAlmostEqual(d["strap_x"] + d["strap_w"] / 2, d["bib_top_w"] / 2, delta=0.05)

    def test_slim_against_the_body(self):
        lm = self.spec["body"]["landmarks_cm"]
        self.assertLess(self.d["waistband_w"], 0.8 * lm["hip_w"])    # not the concept's 0.87 of the hips (taste B)
        self.assertGreater(self.d["waistband_w"], lm["waist_w"] + 1.0)
        self.assertGreater(self.d["leg_knee_w"], lm["knee_w"])


class M8ConceptMapTest(unittest.TestCase):
    def setUp(self):
        self.spec = S.load_spec(SPEC)

    def test_no_skewed_band(self):
        pairs = S.concept_pairs(self.spec)
        self.assertNotIn(self.spec["body"]["landmarks_cm"]["armpit"], [z for z, _r in pairs])
        k = sorted((r0 - r1) / (z1 - z0) for (z0, r0), (z1, r1) in zip(pairs, pairs[1:]))
        med = k[len(k) // 2]
        for v in k:
            self.assertTrue(0.6 * med <= v <= 1.6 * med, (v, med))
        self.assertAlmostEqual(self.spec["concept"]["px_per_cm"], med, delta=0.05)

    def test_tops_on_the_concepts_rows(self):
        dims = self.spec["dims"]
        for view, name, row in (("back", "back_top_z", 373), ("front", "hem_z", 871),
                                ("front", "waistband_top_z", 472), ("back", "patch_bottom_z", 420)):
            self.assertAlmostEqual(GD.concept_map(self.spec, view)(0, dims[name]["cm"])[1], row, delta=1.0, msg=name)

    def test_bib_top_read_in_the_stand(self):
        # art #199 r12: the bib top is read in Idle (3.5 stripe periods under the collar's front), not on the rest
        # line: at rest it maps 20-30 px over the concept's 374, as the stiff bib drops 4.4-5.0 cm when Idle hunches
        dims, top = self.spec["dims"], self.spec["dims_top"]
        row = GD.concept_map(self.spec, "front")(0, dims["bib_top_z"]["cm"])[1]
        self.assertTrue(340 <= row <= 360, row)
        self.assertAlmostEqual(3.5 * top["stripe_period"]["cm"], 7.7, delta=0.05)
        self.assertIn("Idle", dims["bib_top_z"]["note"])


class M8DrawingTest(unittest.TestCase):
    def setUp(self):
        self.spec = S.load_spec(SPEC)

    def test_cross_back_and_crew_neck(self):
        ls, notes = GD.lines(self.spec, None, "back", legc=lambda z: 11.3)
        text = " ".join(t for _z, t in notes)
        self.assertIn("STRAPS CROSS 124.3", text)
        self.assertIn("PATCH 115.6", text)
        self.assertIn("CREW NECK", text)
        d = self.spec["dims"]
        # the straps end at the crossing in the centre, not 3 cm over the back's top as on the shallow U
        strap_ends = [p for _c, _dash, pts in ls for p in pts if abs(p[1] - d["back_top_z"]["cm"]) < 1e-6]
        self.assertTrue(any(abs(u) <= d["strap_w"]["cm"] / 2 + 1e-6 for u, _z in strap_ends))
        ls_f, notes_f = GD.lines(self.spec, None, "front", legc=lambda z: 11.3)
        neck = [pts for c, _dash, pts in ls_f if c == GD.OPT and len(pts) == 17]
        self.assertEqual(len(neck), 1)
        self.assertAlmostEqual(min(z for _u, z in neck[0]), self.spec["dims_top"]["neck_front_z"]["cm"], places=3)

    def test_the_old_spec_keeps_its_u_back(self):
        old = S.load_spec(ROOT / "specs" / "dungarees_dims.toml")
        _ls, notes = GD.lines(old, None, "back", legc=lambda z: 11.2)
        self.assertIn("BACK TOP", " ".join(t for _z, t in notes))


if __name__ == "__main__":
    unittest.main()
