"""The gills' and hands' shape check (art#415; tools/runner/commands/part_check.py): its judgement and table on
measures shaped like tools/blender/part_check.py's, and the hand's digits read from the rig (tools/blender/
part_digits.py, prime-game#1782). No Blender needed."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))

from runner.commands import part_check as P  # noqa: E402
import part_digits as D  # noqa: E402  (plain Python)

# The contract skeleton's right hand (body A's): the thumb's metacarpal, proximal, distal; four fingers of three
CONTRACT = {"RightLowerArm": None, "RightHand": "RightLowerArm", "RightThumbMetacarpal": "RightHand",
            "RightThumbProximal": "RightThumbMetacarpal", "RightThumbDistal": "RightThumbProximal",
            **{f"Right{f}{s}": (f"Right{f}{p}" if p else "RightHand")
               for f in ("Index", "Middle", "Ring", "Little")
               for p, s in ((None, "Proximal"), ("Proximal", "Intermediate"), ("Intermediate", "Distal"))},
            "LeftHand": None, "LeftIndexProximal": "LeftHand"}


def measures(**kw) -> dict:
    """A passing set: gills on the head, shaped as the source, hands as smooth as the source, fingers within 2 mm of
    each other and of the rest of the hand."""
    m = {"glb": "x/alien_axolotl.glb",
         "gills": {"present": True, "vertices": 10, "drift_mm": {"Idle": 0.0, "Walk": 0.4}, "shape_mm": 0.02},
         "hands": {"rough_p99_mm": 15.5, "rough_max_mm": 27.6, "source_rough_p99_mm": 16.2,
                   "source_rough_max_mm": 28.9,
                   "pen": {"Walk": {"share": 0.01, "deepest_mm": 1.5, "deepest_at": "RightIndex in Thumb, frame 13"}},
                   "ref_pen": {"Walk": {"share": 0.0066, "deepest_mm": 2.99}},
                   "part_pen": {"Walk": {"share": 0.01, "deepest_mm": 1.2,
                                         "deepest_at": "RightRing in RightLittleDistal"}},
                   "ref_part_pen": {"Walk": {"share": 0.0108, "deepest_mm": 3.58}},
                   "digits": {"LeftIndex": {"tested": 40, "root": 3}, "RightIndex": {"tested": 41, "root": 2}}}}
    for path, v in kw.items():
        d = m
        keys = path.split("__")
        for k in keys[:-1]:
            d = d[k]
        d[keys[-1]] = v
    return m


class Judge(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(P.judge(measures()), [])

    def test_gills_folded_in_idle(self):
        # the rejected build: the posture's mirror rule pulled her gills to the centre line in Idle (195.71 mm)
        bad = P.judge(measures(gills__drift_mm={"Idle": 195.71, "Walk": 0.0}))
        self.assertEqual(len(bad), 1)
        self.assertIn("Idle", bad[0])

    def test_gill_shape(self):
        self.assertEqual(len(P.judge(measures(gills__shape_mm=P.GILL_SHAPE_MM + 0.01))), 1)

    def test_no_gills_skips_them(self):
        m = measures()
        m["gills"] = {"present": False}
        self.assertEqual(P.judge(m), [])

    def test_wrist_fins(self):
        # the rejected build: p99 18.31 and max 32.63 mm against the source's 16.21 and 28.94
        bad = P.judge(measures(hands__rough_p99_mm=18.31, hands__rough_max_mm=32.63, hands__source_rough_p99_mm=16.21,
                               hands__source_rough_max_mm=28.94))
        self.assertEqual(len(bad), 2)
        self.assertTrue(any("fins" in b for b in bad))

    def test_fingers_absolute(self):
        ok = {"Walk": {"share": P.PEN_SHARE, "deepest_mm": P.PEN_MM}}
        self.assertEqual(P.judge(measures(hands__pen=ok)), [])
        deep = {"Walk": {"share": 0.01, "deepest_mm": 5.17, "deepest_at": "RightIndex in Thumb, frame 13"}}
        bad = P.judge(measures(hands__pen=deep))
        self.assertEqual(len(bad), 1)
        self.assertIn("RightIndex in Thumb", bad[0])
        crossed = {"Walk": {"share": 0.212, "deepest_mm": 1.0}}
        self.assertEqual(len(P.judge(measures(hands__pen=crossed))), 1)

    def test_body_a_no_longer_excuses_a_fist(self):
        # round 3: her Jog_Fwd 6.9% and 7.87 mm passed against body A's 9.9% and 12.54 mm (2026-12-04)
        pen = {"Jog_Fwd": {"share": 0.069, "deepest_mm": 7.87, "deepest_at": "RightIndex in RightThumbDistal, frame 18"}}
        ref = {"Jog_Fwd": {"share": 0.099, "deepest_mm": 12.54}}
        bad = P.judge(measures(hands__pen=pen, hands__ref_pen=ref))
        self.assertEqual(len(bad), 1)
        self.assertIn("body A 9.9%", bad[0])

    def test_a_clip_body_a_lacks(self):
        pen = {"Wave": {"share": 0.0, "deepest_mm": P.PEN_MM + 0.1}}
        self.assertEqual(len(P.judge(measures(hands__pen=pen))), 1)

    def test_a_tip_in_the_hand(self):
        # prime-game#1782: a curled digit sank into the palm, and the finger test measured a tip against the other
        # fingers only; version 7's thumb measured 11.79 mm in the index
        ok = {"Jog_Fwd": {"share": P.PEN_SHARE, "deepest_mm": P.PEN_MM}}
        self.assertEqual(P.judge(measures(hands__part_pen=ok)), [])
        deep = {"Jog_Fwd": {"share": 0.152, "deepest_mm": 11.79,
                            "deepest_at": "RightThumb in RightIndexIntermediate"}}
        bad = P.judge(measures(hands__part_pen=deep))
        self.assertEqual(len(bad), 1)
        self.assertIn("inside the rest of the hand", bad[0])
        self.assertIn("RightThumb in RightIndexIntermediate", bad[0])
        self.assertEqual(len(P.judge(measures(hands__part_pen={"Jog_Fwd": {"share": 0.06, "deepest_mm": 0.5}}))), 1)
        self.assertEqual(len(P.judge(measures(hands__part_pen={"Jog_Fwd": {"share": 0.0, "deepest_mm": 2.01}}))), 1)

    def test_body_a_does_not_excuse_a_tip_in_the_hand(self):
        pen = {"Walk": {"share": 0.0108, "deepest_mm": 3.58}}
        ref = {"Walk": {"share": 0.0108, "deepest_mm": 3.58}}
        self.assertEqual(len(P.judge(measures(hands__part_pen=pen, hands__ref_part_pen=ref))), 1)


class Table(unittest.TestCase):
    def test_rows_and_verdict(self):
        m = measures()
        md = P.table(m, P.judge(m))
        self.assertIn("verdict: PASS", md)
        self.assertIn("| Walk | 0.4 | 1.0% | 1.5 | 0.7% | 2.99 | 1.0% | 1.2 | 1.1% | 3.58 |", md)
        m = measures(gills__shape_mm=9.0)
        self.assertIn("verdict: FAIL", P.table(m, P.judge(m)))


class BlindSpots(unittest.TestCase):
    def test_a_side_with_no_digits_fails(self):
        # a rig whose hands are not named <side>Hand has no digits: all zeros must not read as a pass
        bad = P.judge(measures(hands__digits={"RightIndex": {"tested": 41, "root": 2}}))
        self.assertEqual(len(bad), 1)
        self.assertIn("no Left digit", bad[0])

    def test_a_digit_with_no_tip_tested_fails(self):
        bad = P.judge(measures(hands__digits={"LeftIndex": {"tested": 40, "root": 3},
                                              "RightIndex": {"tested": 0, "root": 37}}))
        self.assertEqual(len(bad), 1)
        self.assertIn("RightIndex: none of its tip vertices", bad[0])

    def test_the_counts_are_in_the_table(self):
        m = measures()
        self.assertIn("LeftIndex 40 (3), RightIndex 41 (2)", P.table(m, P.judge(m)))


class Digits(unittest.TestCase):
    def test_the_contract_hand(self):
        d = D.digits(CONTRACT, "Right")
        self.assertEqual(list(d), ["Index", "Little", "Middle", "Ring", "Thumb"])
        self.assertEqual(d["Thumb"], ["RightThumbMetacarpal", "RightThumbProximal", "RightThumbDistal"])
        # the thumb's two outer phalanges: its proximal curls into the index as a finger's intermediate does
        self.assertEqual(D.tip_bones(d["Thumb"]), ["RightThumbProximal", "RightThumbDistal"])
        self.assertEqual(D.tip_bones(d["Index"]), ["RightIndexIntermediate", "RightIndexDistal"])
        self.assertEqual(list(D.digits(CONTRACT, "Left")), ["Index"])  # each side its own

    def test_four_digits(self):
        # the engineer would like a four-digit hand (2026-12-04): the test reads what the rig has, no fifth digit
        four = {b: p for b, p in CONTRACT.items() if "Little" not in b}
        self.assertEqual(list(D.digits(four, "Right")), ["Index", "Middle", "Ring", "Thumb"])

    def test_a_chain_named_otherwise(self):
        rig = {"RightHand": None, "RightClaw1": "RightHand", "RightClaw1Tip": "RightClaw1", "RightSpike": "RightHand"}
        d = D.digits(rig, "Right")
        self.assertEqual(d, {"Claw1": ["RightClaw1", "RightClaw1Tip"], "Spike": ["RightSpike"]})
        self.assertEqual(D.tip_bones(d["Claw1"]), ["RightClaw1Tip"])
        self.assertEqual(D.tip_bones(d["Spike"]), ["RightSpike"])
        self.assertEqual(D.digits(rig, "Left"), {})
        self.assertEqual(D.tip_bones(["RightClaw2", "RightClaw2Mid", "RightClaw2End"]),
                         ["RightClaw2Mid", "RightClaw2End"])  # three bones: the two outer ones


    def test_an_unweighted_end_bone_is_cut(self):
        # a rig's end marker (Mixamo's Index4) carries no skin: the tip is the distal and the intermediate
        rig = {**CONTRACT, "RightIndex4": "RightIndexDistal"}
        weighted = set(CONTRACT) - {"RightThumbMetacarpal"}
        d = D.digits(rig, "Right", weighted)
        self.assertEqual(D.tip_bones(d["Index"]), ["RightIndexIntermediate", "RightIndexDistal"])
        # an unweighted bone inside the chain stays (body A's little finger's proximal, its thumb's metacarpal)
        self.assertEqual(d["Thumb"], ["RightThumbMetacarpal", "RightThumbProximal", "RightThumbDistal"])

    def test_a_branch_keeps_its_longest_arm(self):
        rig = {"RightHand": None, "RightIndexProximal": "RightHand", "RightIndexNail": "RightIndexProximal",
               "RightIndexIntermediate": "RightIndexProximal", "RightIndexDistal": "RightIndexIntermediate"}
        d = D.digits(rig, "Right")
        self.assertEqual(d["Index"], ["RightIndexProximal", "RightIndexIntermediate", "RightIndexDistal"])

    def test_two_roots_read_as_one_digit_stay_apart(self):
        rig = {"RightHand": None, "RightIndex": "RightHand", "RightIndexMetacarpal": "RightHand"}
        self.assertEqual(list(D.digits(rig, "Right")), ["Index", "IndexMetacarpal"])


if __name__ == "__main__":
    unittest.main()


class CapsuleSkip(unittest.TestCase):
    """art#431: the capsule test leaves out the index's tip in the thumb's metacarpal, on both sides, and nothing else."""

    BONES = sorted({b.replace("Right", side) for side in ("Left", "Right") for b in CONTRACT})

    def test_only_the_index_in_the_thumb_metacarpal_is_skipped(self):
        self.assertEqual(D.CAPSULE_SKIP, frozenset({("Index", "ThumbMetacarpal")}))
        for side in ("Left", "Right"):
            thumb = [b for b in self.BONES if b.startswith(side + "Thumb")]
            self.assertEqual(D.capsule_bones(self.BONES, side, "Index", "Thumb"),
                             [b for b in thumb if b != side + "ThumbMetacarpal"])
            self.assertEqual(D.capsule_bones(self.BONES, side, "Middle", "Thumb"), thumb)  # no other tip skips it
            index = [b for b in self.BONES if b.startswith(side + "Index")]
            self.assertTrue(index)
            self.assertEqual(D.capsule_bones(self.BONES, side, "Thumb", "Index"), index)  # the thumb's tip: all
            self.assertEqual(D.capsule_bones(self.BONES, side, "Middle", "Index"), index)
            self.assertTrue(all(b.startswith(side) for b in D.capsule_bones(self.BONES, side, "Index", "Thumb")))

