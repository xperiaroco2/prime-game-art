"""The thumb-tucked check of `part-check` (art#431; tools/runner/commands/part_check.py `closed_clips`, `judge`):
which clips close the hand, from the grips file, and the thumb's tip against the fist's envelope in every frame. The
failing fixture is art PR #434's fist as tools/blender/part_check.py measured it (the engineer: in the runs the
folded thumb stood up out of the fist). No Blender needed."""

import json
import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner.commands import part_check as P  # noqa: E402

FIXTURE_R10 = Path(__file__).resolve().parent / "fixtures" / "part_check" / "fist_r10.json"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "part_check" / "fist_434.json"
GRIPS = tomllib.loads(P.GRIPS.read_text(encoding="utf-8"))
CLIPS = ["Crouch_Fwd", "Crouch_Idle", "Crouch_Run", "Idle", "Jog_Bwd", "Jog_Bwd_Left", "Jog_Bwd_Right", "Jog_Fwd",
         "Jog_Fwd_Left", "Jog_Fwd_Right", "Jump_Air", "Jump_Land", "Jump_Start", "Sprint_Fwd", "Strafe_Left",
         "Strafe_Right", "Talk_Upper", "Walk"]


def tucked(above: float = -20.0, gap: float = 1.0, out: float = -10.0, point: float = -0.1, frames: int = 3) -> dict:
    return {side: {"frames": list(range(frames)), "above_mm": [above] * frames, "gap_mm": [gap] * frames,
                   "out_mm": [out] * frames, "point": [point] * frames} for side in ("Left", "Right")}


def measures(tuck: dict, clips: dict) -> dict:
    """The rest passing (test_part_check's shape), the thumb's numbers given."""
    return {"glb": "x/alien_chameleon.glb", "gills": {"present": False},
            "hands": {"rough_p99_mm": 1.0, "rough_max_mm": 2.0, "source_rough_p99_mm": 1.0,
                      "source_rough_max_mm": 2.0, "pen": {c: {"share": 0.0, "deepest_mm": 0.0} for c in clips},
                      "ref_pen": {}, "part_pen": {}, "ref_part_pen": {},
                      "tuck": tuck, "tuck_clips": clips}}


class ClosedClips(unittest.TestCase):
    def test_the_set_s_fists_and_half_fists(self):
        # the runs and the crouches take four_fist; Idle, Walk and Talk the relaxed hand, the jumps open
        got = P.closed_clips(GRIPS, CLIPS)
        self.assertEqual(sorted(got), ["Crouch_Fwd", "Crouch_Idle", "Crouch_Run", "Jog_Bwd", "Jog_Bwd_Left",
                                       "Jog_Bwd_Right", "Jog_Fwd", "Jog_Fwd_Left", "Jog_Fwd_Right", "Sprint_Fwd",
                                       "Strafe_Left", "Strafe_Right"])
        self.assertEqual(got["Jog_Fwd"], ["four_fist"])
        self.assertEqual(got["Crouch_Fwd"], ["four_fist"])

    def test_a_clip_that_opens_is_not_closed(self):
        g = {"set": {"default": "open", "skip": ["Pose_*"]},
             "grips": {"open": {"Index": [10, 10, 0]}, "fist": {"Index": [50, 55, 35]}},
             "clips": {"Run": {"grip": "fist"}, "Land": {"keys": [[0.0, "fist"], [0.5, "open"]]},
                       "Hold": {"Left": "fist", "Right": "fist"}, "Pose_*": {"grip": "fist"},
                       "Air": {"grip": "flat"}}}
        self.assertEqual(P.closed_clips(g, ["Run", "Land", "Hold", "Pose_A", "Air", "Idle"]),
                         {"Run": ["fist"], "Hold": ["fist"]})

    def test_one_hand_s_grip_leaves_the_other_its_grip(self):
        # as the set's builder reads an entry (alien_hands_math.plan_of): a hand takes its own `Left`/`Right`, else
        # `grip`; with neither it has no grip, and the clip is not closed
        g = {"set": {"default": "open"}, "grips": {"open": {"Index": [10, 10, 0]}, "fist": {"Index": [50, 55, 35]}},
             "clips": {"OneOpen": {"grip": "open", "Left": "fist"}, "Both": {"grip": "fist", "Right": "fist"},
                       "LeftOnly": {"Left": "fist"}}}
        self.assertEqual(P.closed_clips(g, ["OneOpen", "Both", "LeftOnly"]), {"Both": ["fist"]})

    def test_the_curl_threshold(self):
        g = {"set": {"default": "a"}, "grips": {"a": {"all": [30, 30, 30]}, "b": {"all": [30, 30, 29]}},
             "clips": {"B": {"grip": "b"}}}
        self.assertEqual(P.closed_clips(g, ["A", "B"]), {"A": ["a"]})


class Judge(unittest.TestCase):
    def test_a_tucked_thumb_passes(self):
        m = measures({"Jog_Fwd": tucked()}, {"Jog_Fwd": ["four_fist"]})
        self.assertEqual(P.judge(m), [])
        self.assertIn("| Jog_Fwd | four_fist | Left | 3 | -20.0 | 1.0 | -10.0 | -0.1 |", P.table(m, []))

    def test_the_limits(self):
        at = measures({"Jog_Fwd": tucked(P.TUCK_ABOVE_MM, P.TUCK_GAP_MM, P.TUCK_OUT_MM, P.TUCK_POINT)},
                      {"Jog_Fwd": ["four_fist"]})
        self.assertEqual(P.judge(at), [])
        over = measures({"Jog_Fwd": tucked(P.TUCK_ABOVE_MM + 0.1)}, {"Jog_Fwd": ["four_fist"]})
        self.assertEqual(len(P.judge(over)), 2)  # each hand
        off = measures({"Jog_Fwd": tucked(gap=P.TUCK_GAP_MM + 0.1)}, {"Jog_Fwd": ["four_fist"]})
        self.assertTrue(all("off the index and middle" in b for b in P.judge(off)))
        up = measures({"Jog_Fwd": tucked(point=P.TUCK_POINT + 0.01)}, {"Jog_Fwd": ["four_fist"]})
        self.assertTrue(all("points up out of the fist" in b for b in P.judge(up)))

    def test_a_hook_along_the_index(self):
        # the engineer's two limits pass a thumb curled along the index's side, touching it, below the plane (art#431
        # round 4's first searches): it reaches past the index's outer side
        bad = P.judge(measures({"Jog_Fwd": tucked(-30.0, 1.7, out=13.0)}, {"Jog_Fwd": ["four_fist"]}))
        self.assertEqual(len(bad), 2)
        self.assertTrue(all("out past the index's side" in b for b in bad))

    def test_one_frame_is_enough(self):
        t = tucked(frames=24)
        t["Right"]["above_mm"][17] = 3.0
        bad = P.judge(measures({"Jog_Fwd": t}, {"Jog_Fwd": ["four_fist"]}))
        self.assertEqual(bad, ["thumb: Jog_Fwd: Right: the tip 3.0 mm over the knuckles' plane at frame 17, 1 of 24 "
                               f"frames (max {P.TUCK_ABOVE_MM})"])

    def test_an_open_clip_is_not_judged(self):
        self.assertEqual(P.judge(measures({"Idle": tucked(60.0, 50.0)}, {})), [])

    def test_a_closed_clip_without_a_thumb_fails(self):
        bad = P.judge(measures({"Jog_Fwd": {"Left": tucked()["Left"]}}, {"Jog_Fwd": ["four_fist"]}))
        self.assertEqual(bad, ["thumb: Jog_Fwd: closed, but the Right thumb's tip was not measured"])

    def test_a_lost_measure_fails(self):
        # the Blender side always writes all four; one missing or short is a failure, not an empty pass
        for key in ("above_mm", "gap_mm", "out_mm", "point"):
            t = tucked()
            del t["Left"][key]
            with self.subTest(key=key):
                self.assertEqual(P.judge(measures({"Jog_Fwd": t}, {"Jog_Fwd": ["four_fist"]})),
                                 [f"thumb: Jog_Fwd: Left: {key} has 0 values for 3 frames"])


class Fist434(unittest.TestCase):
    """Art PR #434's fist (r9: four_fist and four_loose with the thumb curled [0, 45, 45] and turned [0, -30]): its
    thumb stood up over the back of the fist in every frame of the runs and crouches, on both bodies."""

    def test_it_fails_on_both_bodies(self):
        fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for body in ("A", "B"):
            m = measures(fx[body]["tuck"], fx[body]["tuck_clips"])
            bad = P.judge(m)
            with self.subTest(body=body):
                for clip in fx[body]["tuck_clips"]:
                    for side in ("Left", "Right"):
                        over = [b for b in bad if b.startswith(f"thumb: {clip}: {side}: the tip") and "over" in b]
                        off = [b for b in bad if b.startswith(f"thumb: {clip}: {side}: the tip") and "off" in b]
                        self.assertEqual(len(over), 1, (clip, side))
                        self.assertEqual(len(off), 1, (clip, side))
                        n = len(fx[body]["tuck"][clip][side]["frames"])
                        self.assertIn(f"{n} of {n} frames", over[0])  # every frame, not a stray one


if __name__ == "__main__":
    unittest.main()


class FistR10(unittest.TestCase):
    """Art#431 round 4's fist, judged right in motion: it passes in every frame on both bodies, with all four
    measures present and on the right side of their limits (a flipped hand frame would put its tip over the plane)."""

    def test_it_passes_on_both_bodies(self):
        fx = json.loads(FIXTURE_R10.read_text(encoding="utf-8"))
        for body in ("A", "B"):
            with self.subTest(body=body):
                self.assertEqual(sorted(fx[body]["tuck_clips"]), sorted(P.closed_clips(GRIPS, CLIPS)))
                self.assertEqual(P.judge(measures(fx[body]["tuck"], fx[body]["tuck_clips"])), [])
                for clip, sides in fx[body]["tuck"].items():
                    for side, t in sides.items():
                        self.assertLess(max(t["above_mm"]), -5.0, (clip, side))  # B's least margin -10.0
                        self.assertLess(max(t["out_mm"]), -5.0, (clip, side))  # B's least -8.0
