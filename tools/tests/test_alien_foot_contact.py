"""Foot contact (tools/runner/commands/_foot_contact.py, art body-b-m8 step 3): the planted runs, the slip against the
clip's ground speed, and the posture edit's `toes_floor_cm` on the chameleon's package GLB (its lowest toe set, the
slip and the strides kept; skipped without the GLB). No Godot or Blender needed."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_posture as A, _foot_contact as C  # noqa: E402

GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer


def stride(n=20, speed=0.1, lift_from=10, skid=0.0):
    """One toe: planted (y 0.02) on frames 0..lift_from-1 moving back at `speed` a frame (plus `skid` a frame more
    from frame 4 on), then up in the air."""
    out = []
    for i in range(n):
        if i < lift_from:
            out.append((0.0, 0.02, -speed * i - (skid * (i - 4) if i > 4 else 0.0)))
        else:
            out.append((0.0, 0.2, 0.0))
    return out


class Runs(unittest.TestCase):
    def test_runs_are_trimmed_and_short_ones_dropped(self):
        h = [0.0, 0.0, 0.0, 0.0, 0.5, 0.0, 0.0, 0.5, 0.0, 0.0, 0.0]
        self.assertEqual(C.planted_runs(h, loop=False), [[1, 2], [9]])

    def test_a_loop_joins_its_last_run_onto_its_first(self):
        h = [0.0, 0.0, 0.5, 0.5, 0.5, 0.0, 0.0]
        self.assertEqual(C.planted_runs(h, loop=True), [[-1, 0]])
        self.assertEqual(C.planted_runs(h, loop=False), [])


class Slip(unittest.TestCase):
    def test_a_toe_at_ground_speed_does_not_slip(self):
        r = C.clip_contact({"Left": stride(), "Right": stride()}, loop=False)
        self.assertEqual(r["slip_mm"], 0.0)
        self.assertAlmostEqual(r["ground_mm_per_frame"], 100.0, places=1)
        self.assertEqual(r["toe_low_cm"], 2.0)

    def test_a_skidding_toe_slips(self):
        r = C.clip_contact({"Left": stride(), "Right": stride(), "Rest": stride()}, loop=False)
        skid = C.clip_contact({"Left": stride(), "Right": stride(), "Rest": stride(skid=0.01)}, loop=False)
        self.assertEqual(r["slip_mm"], 0.0)
        self.assertGreater(skid["per"]["Rest"]["slip_mm"], 10.0)
        self.assertEqual(skid["per"]["Left"]["slip_mm"], 0.0)

    def test_a_constant_lift_changes_the_floor_only(self):
        a = C.clip_contact({"Left": stride(skid=0.004), "Right": stride()}, loop=False)
        up = {s: [(x, y + 0.02, z) for x, y, z in stride(skid=0.004 if s == "Left" else 0.0)] for s in ("Left", "Right")}
        b = C.clip_contact(up, loop=False)
        self.assertEqual(a["slip_mm"], b["slip_mm"])
        self.assertEqual(b["toe_low_cm"], 4.0)


@unittest.skipUnless(HAVE_GLB, "the chameleon's package GLB is not checked out")
class FloorOnTheChameleon(unittest.TestCase):
    def test_toes_floor_sets_the_lowest_toe_and_keeps_the_slip(self):
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "s.toml"
            s.write_text("[clips.Jog_Fwd_Loop]\ntoes_floor_cm = 1.5\n", encoding="utf-8")
            out = Path(d) / "out.glb"
            report = A.run(GLB, out, s)
            before = C.glb_contact(GLB, ["Jog_Fwd_Loop", "Walk_Loop"])
            after = C.glb_contact(out, ["Jog_Fwd_Loop", "Walk_Loop"])
        self.assertAlmostEqual(after["Jog_Fwd_Loop"]["toe_low_cm"], 1.5, places=2)
        self.assertAlmostEqual(report["settings"]["Jog_Fwd_Loop"]["solved"]["hips_dy_cm"],
                               1.5 - before["Jog_Fwd_Loop"]["toe_low_cm"], delta=0.02)
        self.assertAlmostEqual(after["Jog_Fwd_Loop"]["slip_mm"], before["Jog_Fwd_Loop"]["slip_mm"], delta=0.2)
        self.assertEqual(after["Walk_Loop"], before["Walk_Loop"])  # an unlisted clip is untouched


if __name__ == "__main__":
    unittest.main()
