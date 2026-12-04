"""The gills' and hands' shape check (art#415; tools/runner/commands/part_check.py): its judgement and table on
measures shaped like tools/blender/part_check.py's. No Blender needed."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner.commands import part_check as P  # noqa: E402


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
                   "ref_part_pen": {"Walk": {"share": 0.0108, "deepest_mm": 3.58}}}}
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


if __name__ == "__main__":
    unittest.main()
