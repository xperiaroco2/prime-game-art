"""The swing keys' ease (art #417, M8; tools/runner/commands/_alien_swing.py, alien_swing.py): the turn measure, the
settings, and on the chameleon package's GLB that its run clips have no swing key over the threshold, that the ease
leaves a clean clip alone, and that a flick put back into a swing key is eased with the contacts, the other leg and
the Hips kept and no velocity change near it grown past the clip's own. No Godot or Blender needed."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_swing as S, alien_swing as C  # noqa: E402

A = S.A
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_swing.toml"


def clip(gltf, blob, rig, name):
    anim = next(a for a in gltf["animations"] if a["name"] == name)
    times, frames = A.decode(gltf, blob, anim, rig)
    return round((len(times) - 1) / (times[-1] - times[0])), frames


class Settings(unittest.TestCase):
    def test_committed_settings_read(self):
        per = S.settings(SETTINGS)
        self.assertIn("Strafe_Left_Loop", per)
        self.assertEqual(per["Jog_Fwd_Loop"]["turn_max_deg"], 90.0)
        self.assertEqual(per["Sprint_Fwd_Loop"]["knee_max_deg"], "other")

    def test_unknown_key_and_one_shot_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ("[clips.Jog_Fwd_Loop]\nturn_max = 90\n", "[clips.Jump_Land]\n",
                         "[clips.Sprint_Fwd_Loop]\nknee_max_deg = \"mirror\"\n"):
                p = Path(d) / "s.toml"
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    S.settings(p)


@unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
class OnTheChameleon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gltf, cls.blob = A.R.read_glb(GLB)
        cls.rig = A.Rig(cls.gltf)
        cls.per = S.settings(SETTINGS)

    def test_the_package_runs_have_no_flick_left(self):
        # art #417: at keys 5 and 16 the swing knee, ankle or toe reversed 130-142 degrees at speed, every key counted;
        # Sprint_Fwd's right key 7 is its landing, a contact the ease never moves (118 degrees, as the clip has it)
        for name, s in self.per.items():
            fps, frames = clip(self.gltf, self.blob, self.rig, name)
            m = S.measure(self.rig, frames, fps, s)
            for side in S.SIDES:
                left = [7] if (name, side) == ("Sprint_Fwd_Loop", "Right") else []
                self.assertEqual(m[side]["over"], left, f"{name} {side}: {m[side]}")

    def test_the_package_sprint_has_no_locked_knee(self):
        # art #418: the left knee locked straight (176 degrees) off the floor at keys 3-4 and 14-15, where the right
        # bends to 146 at most, then folded 75 degrees in one key (4 -> 5) and 56 across the seam
        fps, frames = clip(self.gltf, self.blob, self.rig, "Sprint_Fwd_Loop")
        m = S.measure(self.rig, frames, fps, self.per["Sprint_Fwd_Loop"])
        straightest = [m[side]["straightest_airborne_knee_deg"] for side in S.SIDES]
        self.assertLessEqual(straightest[0], straightest[1] + 0.1)
        # the right leg, never locked, keeps its own push-off: 37.5 degrees from key 10 to 11, the clip's largest
        for side, most in (("Left", 35.0), ("Right", 37.6)):
            knee = [A.q_angle(frames[k][side + "LowerLeg"][1], frames[k + 1][side + "LowerLeg"][1])
                    for k in range(len(frames) - 1)]  # the seam too: the last key is the first
            self.assertLessEqual(max(knee), most, f"{side} knee steps {[round(x) for x in knee]}")
            self.assertLessEqual(knee[-1], 35.0, f"{side} the seam")
        steps = {b: [A.q_angle(frames[k]["Left" + b][1], frames[k + 1]["Left" + b][1]) for k in range(len(frames) - 1)]
                 for b in S.STEP_BONES}
        self.assertLessEqual(max(steps["Foot"]), 35.0, "the left ankle")
        # the left hip's largest, 37.5 from key 1 to 2, is between two keys with the toes down, as the clip had it
        self.assertLessEqual(max(steps["UpperLeg"]), 37.6, "the left hip")
        # the trailing leg no straighter than the other leg's push-off (its first key off the floor, right key 11)
        w = [self.rig.fk(f) for f in frames[:-1]]
        push = S.knee_deg(w[11], "Right")
        for k in (3, 4):
            self.assertLessEqual(S.knee_deg(w[k], "Left"), push, f"left key {k}")

    def test_a_knee_cap_bends_only_the_knees_off_the_floor(self):
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        s = {**self.per["Jog_Fwd_Loop"], "knee_max_deg": 120.0}
        new, log = S.cap_knees(self.rig, frames, s)
        self.assertTrue(log)
        w0, w1 = [self.rig.fk(f) for f in frames[:-1]], [self.rig.fk(f) for f in new[:-1]]
        for side in S.SIDES:
            for k, up in enumerate(S.airborne(w0, side, s["down_cm"])):
                legs = [n for n in self.rig.index if n.startswith(side)]
                if not up:  # a foot on the floor: its leg as it was
                    self.assertTrue(all(frames[k][n] == new[k][n] for n in legs), f"{side} key {k}")
                    continue
                self.assertLessEqual(S.knee_deg(w1[k], side), 120.0 + 0.05, f"{side} key {k}")
                self.assertLess(A.q_angle(w0[k][side + "Foot"][1], w1[k][side + "Foot"][1]), 0.01)  # the foot's turn
                self.assertLess(A.length(A.sub(w0[k][side + "UpperLeg"][0], w1[k][side + "UpperLeg"][0])), 1e-9)
        for k, (f0, f1) in enumerate(zip(frames[:-1], new[:-1])):  # the Hips, trunk and arms
            for n in self.rig.index:
                if not (n.startswith(("Left", "Right")) and any(n.endswith(j) for j in S.CHAIN)):
                    self.assertEqual(f0[n], f1[n], f"key {k} {n}")

    def test_a_clean_clip_is_left_alone(self):
        fps, frames = clip(self.gltf, self.blob, self.rig, "Strafe_Left_Loop")
        new, log = S.ease(self.rig, frames, fps, self.per["Strafe_Left_Loop"])
        self.assertEqual(log, [])
        self.assertEqual(new, [{n: list(v) for n, v in f.items()} for f in frames])

    def flick(self, frames, k, deg=40.0, world_axis=None):
        """`frames` with the left thigh thrown `deg` on key `k` alone, a flick back and forth: about its parent's own
        x axis, or about `world_axis`."""
        parent = self.rig.fk(frames[k])[self.rig.parents["LeftUpperLeg"]][1]
        axis = (1.0, 0.0, 0.0) if world_axis is None else A.q_rot(A.q_inv(parent), world_axis)
        bad = [{n: list(v) for n, v in f.items()} for f in frames]
        bad[k]["LeftUpperLeg"][1] = A.q_norm(A.q_mul(A.q_axis(axis, deg), bad[k]["LeftUpperLeg"][1]))
        if k == 0:
            bad[-1] = bad[0]
        return bad

    def test_a_flick_in_a_swing_key_is_eased_and_the_rest_kept(self):
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        s = self.per["Jog_Fwd_Loop"]
        down = S.down_keys([self.rig.fk(f) for f in frames[:-1]], "Left", s["down_cm"])
        k = 7  # mid-swing of the left leg
        self.assertFalse(down[k - 1] or down[k] or down[k + 1])
        bad = self.flick(frames, k)
        self.assertTrue(S.measure(self.rig, bad, fps, s)["Left"]["over"])

        new, log = S.ease(self.rig, bad, fps, s)
        left = [e for e in log if e["side"] == "Left"]
        self.assertEqual([e["key"] for e in left], [k])
        self.assertTrue(left[0]["in_reach"])
        self.assertEqual(S.measure(self.rig, new, fps, s)["Left"]["over"], [])
        # the turn itself went down, counted at any speed: not a step slowed under the 1 m/s gate (the first try did)
        self.assertLessEqual(S.turns([self.rig.fk(f) for f in new[:-1]], fps, "Left", 0.0)[k][0], s["target_deg"])
        moved = {k} | ({left[0]["with_key"]} - {None})
        self.assertFalse(any(down[q] for q in moved))
        for i, (f0, f1) in enumerate(zip(bad, new)):
            for n in self.rig.index:
                if i % (len(new) - 1) in moved and n.startswith("Left") and any(n.endswith(j) for j in S.CHAIN):
                    continue
                self.assertEqual(f0[n], f1[n], f"key {i} {n}")  # contacts, the other leg, Hips, trunk, arms

    # Jog_Fwd's left leg chain at keys 4 and 5 as the package had them before art #417 (the posture edit's output,
    # `<raw>/posture-m8/r4-linear-423`, local rotations as `_alien_posture.decode` gives them): the flick at key 5
    FLICK_KEYS = {
        4: {"LeftUpperLeg": (0.999246, 0.015275, -0.002024, 0.035646),
            "LeftLowerLeg": (0.441051, 0.003332, -0.001554, 0.897475),
            "LeftFoot": (-0.504289, -0.00397, 0.004952, 0.863511), "LeftToes": (0.0, 0.880099, -0.47479, 0.0)},
        5: {"LeftUpperLeg": (-0.99748, -0.026627, 0.003475, 0.065664),
            "LeftLowerLeg": (0.313044, 0.004175, -0.001205, 0.949729),
            "LeftFoot": (-0.374041, -0.008188, 0.007183, 0.927348), "LeftToes": (0.0, 0.940749, -0.339105, 0.0)},
    }

    def test_the_flick_eased_brakes_no_harder_than_the_clip(self):
        # art #417's review: easing the flick key alone braked the toe just after toe-off from 6.5 to 1.8 m/s in one
        # key, harder than anywhere else in the clip (that ease fails this test: 1.25 times the bound at key 4); near
        # an eased key no velocity change may grow past the larger of its own before and the clip's largest elsewhere
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        s = self.per["Jog_Fwd_Loop"]
        bad = [{n: list(v) for n, v in f.items()} for f in frames]
        for k, chain in self.FLICK_KEYS.items():
            for b, q in chain.items():
                bad[k][b][1] = A.q_norm(q)
        k = 5
        self.assertIn(k, S.measure(self.rig, bad, fps, s)["Left"]["over"])
        new, log = S.ease(self.rig, bad, fps, s)
        self.assertTrue([e for e in log if e["side"] == "Left" and e["key"] == k and e["in_reach"]])
        self.assertEqual(S.measure(self.rig, new, fps, s)["Left"]["over"], [])
        w0, w1 = [self.rig.fk(f) for f in bad[:-1]], [self.rig.fk(f) for f in new[:-1]]
        n = len(w0)
        near = [(k + d) % n for d in range(-S.NEAR, S.NEAR + 1)]
        for j in S.JOINTS:
            b = "Left" + j
            elsewhere = max(S.velocity_change(w0, fps, b, q) for q in range(n) if q not in near)
            for q in near:
                self.assertLessEqual(S.velocity_change(w1, fps, b, q),
                                     max(elsewhere, S.velocity_change(w0, fps, b, q)) + 1e-6, f"{b} key {q}")

    def test_a_contact_key_is_never_moved(self):
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        s = self.per["Jog_Fwd_Loop"]
        down = S.down_keys([self.rig.fk(f) for f in frames[:-1]], "Left", s["down_cm"])
        k = 1  # the left foot planted
        self.assertTrue(down[k])
        # the planted leg kicked sideways, the foot kept low
        bad = self.flick(frames, k, 30.0, world_axis=(0.0, 1.0, 0.0))
        self.assertTrue(S.down_keys([self.rig.fk(f) for f in bad[:-1]], "Left", s["down_cm"])[k])
        self.assertIn(k, S.measure(self.rig, bad, fps, s)["Left"]["over"])
        new, log = S.ease(self.rig, bad, fps, s)
        self.assertNotIn(k, [e["key"] for e in log if e["side"] == "Left"])
        self.assertEqual(new[k], bad[k])
        self.assertIn(k, S.measure(self.rig, new, fps, s)["Left"]["over"])  # left for the report, not hidden

    def test_a_key_out_of_reach_is_eased_once(self):
        # a flick so large that no share of the halfway pose brings it and its neighbours to the target: the ease
        # takes the share with the least turn near it once, then stops, and the report still shows what is left
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        s = {**self.per["Jog_Fwd_Loop"], "target_deg": 1.0, "turn_max_deg": 1.0}
        new, log = S.ease(self.rig, self.flick(frames, 7), fps, s)
        keys = [(e["side"], e["key"]) for e in log]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(e["share"] <= 1.0 and e["with_share"] <= 1.0 for e in log))
        self.assertTrue(log and not any(e["in_reach"] for e in log))
        self.assertTrue(S.measure(self.rig, new, fps, s)["Left"]["over"])
        self.assertTrue(S.left_over({"clips": {"Jog_Fwd_Loop": {"after": S.measure(self.rig, new, fps, s)}}}))

    def test_an_open_clip_is_refused(self):
        fps, frames = clip(self.gltf, self.blob, self.rig, "Jog_Fwd_Loop")
        with self.assertRaises(ValueError):
            S.ease(self.rig, frames[:-2], fps, self.per["Jog_Fwd_Loop"])

    def test_only_the_eased_clips_and_their_leg_channels_change(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "in.glb"
            g, b = A.R.read_glb(GLB)
            # a flick put back into the package's Strafe_Left, then the ease run over the whole GLB
            fps, frames = clip(g, b, self.rig, "Strafe_Left_Loop")
            bad = [{n: list(v) for n, v in f.items()} for f in frames]
            bad[5]["LeftUpperLeg"][1] = A.q_norm(A.q_mul(A.q_axis((1.0, 0.0, 0.0), 40.0), bad[5]["LeftUpperLeg"][1]))
            anim = next(a for a in g["animations"] if a["name"] == "Strafe_Left_Loop")
            times = sorted({t for ts, _, _ in A.P._channels(g, b, anim).values() for t in ts})
            out = bytearray(b)
            A.encode(g, out, anim, self.rig, times, frames, bad)
            g, b2, _ = A.P.clean(g, bytes(out))
            src.write_bytes(A.P.glb_bytes(g, b2))
            report = S.run(src, Path(d) / "out" / "in.glb", SETTINGS)
            changed = {n: r["changed"] for n, r in report["clips"].items() if r["changed"]}
            self.assertEqual(list(changed), ["Strafe_Left_Loop"])
            self.assertTrue(all(c.startswith("Left") and c.endswith(".rotation") for c in changed["Strafe_Left_Loop"]))
            g1, b1 = A.R.read_glb(Path(d) / "out" / "in.glb")
            self.assertEqual(g["nodes"], g1["nodes"])
            self.assertEqual([a["name"] for a in g["animations"]], [a["name"] for a in g1["animations"]])
            rig1 = A.Rig(g1)
            for a0, a1 in zip(g["animations"], g1["animations"]):  # every other clip's keys as the input had them
                if a0["name"] != "Strafe_Left_Loop":
                    self.assertEqual(A.decode(g, b2, a0, self.rig)[1], A.decode(g1, b1, a1, rig1)[1], a0["name"])


class Guards(unittest.TestCase):
    def test_an_output_onto_the_input_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "alien_chameleon.glb"
            src.write_bytes(b"glTF")
            args = C.argparse.Namespace(glb=src, settings=SETTINGS, out=Path(d), measure=False)
            with self.assertRaises(common.Failure):
                C.run(args)


if __name__ == "__main__":
    unittest.main()
