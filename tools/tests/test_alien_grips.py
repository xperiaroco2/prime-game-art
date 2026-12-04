"""The H1 grips on the package's baked keys (art #419, M8; tools/runner/commands/_alien_grips.py, alien_grips.py): the
settings, the keyed grips' turn between keys, and on the chameleon package's GLB that its finger bones bend about
their own X as H1's grips assume, that `Talk_Upper` holds H1's relaxed grip facing forward with the hands apart, that
a turned trunk, a hooked finger and touching hands put back into the clip are edited away with the feet kept, and that
the run changes no other clip. No Godot or Blender needed."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_grips as G  # noqa: E402

A, HM = G.A, G.HM
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_grips.toml"
TALK = "Talk_Upper_Loop"
JUMPS = ("Jump_Start", "Jump_Air_Loop", "Jump_Land")


class Settings(unittest.TestCase):
    def test_committed_settings_read(self):
        per = G.settings(SETTINGS)
        self.assertEqual(list(per), [TALK, *JUMPS])
        self.assertTrue(per[TALK]["face_forward"])
        self.assertEqual(per[TALK]["hands_gap_cm"], 5.0)
        self.assertFalse(per[TALK]["thighs_clear"])
        for name in JUMPS:
            self.assertTrue(per[name]["thighs_clear"], name)
            self.assertFalse(per[name]["face_forward"], name)
            self.assertEqual(per[name]["spread_max_deg"], 8.0, name)  # art #422: the chameleon's ring in his little
            self.assertEqual(per[name]["thumb_swing_max_deg"], 20.0, name)
        self.assertIsNone(per[TALK]["spread_max_deg"])
        self.assertIsNone(per[TALK]["thumb_swing_max_deg"])

    def test_bad_settings_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ("[clips.Talk_Upper_Loop]\nhands_gap = 5\n",  # an unknown key
                         "[clips.Jump_Start]\nhands_gap_cm = 5.0\n",  # the hands' gap on a one-shot
                         "[clips.Jump_Air_Loop]\nspread_max_deg = -1.0\n",
                         "[clips.Jump_Air_Loop]\nspread_max_deg = 91.0\n",
                         "[clips.Jump_Air_Loop]\nspread_max_deg = true\n",
                         "[clips.Jump_Air_Loop]\nspread_max_deg = nan\n",
                         "[clips.Jump_Air_Loop]\nspread_max_deg = \"6\"\n",
                         "[clips.Jump_Air_Loop]\nthumb_swing_max_deg = -1.0\n",
                         "[clips.Jump_Air_Loop]\nthumb_swing_max_deg = 91.0\n"):
                p = Path(d) / "s.toml"
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    G.settings(p)

    def test_spread_cap_lowers_only_the_wider_grips(self):
        cfg = HM.load()
        capped = G.spread_capped(cfg, 8.0)
        self.assertEqual(cfg["grips"]["flat"]["spread"], 18)  # the input untouched
        self.assertEqual(capped["grips"]["flat"]["spread"], 8.0)
        self.assertEqual(capped["grips"]["relaxed"]["spread"], 6)  # under the cap: kept
        for name, g in cfg["grips"].items():
            if not g.get("spread"):
                self.assertIs(capped["grips"][name], g, name)
        self.assertNotEqual(HM.grip_pose(capped, "flat", "Left"), HM.grip_pose(cfg, "flat", "Left"))
        self.assertEqual(HM.grip_pose(capped, "relaxed", "Left"), HM.grip_pose(cfg, "relaxed", "Left"))
        # the thumb's swing toward the palm, either way; the roll kept
        thumbs = G.spread_capped(cfg, None, 10.0)
        self.assertEqual(cfg["grips"]["flat"]["ThumbTurn"], [0, -30])
        self.assertEqual(thumbs["grips"]["flat"]["ThumbTurn"], [0, -10.0])
        self.assertEqual(thumbs["grips"]["flat"]["spread"], 18)
        self.assertEqual(thumbs["grips"]["relaxed"]["ThumbTurn"], [4, -6])
        self.assertEqual(thumbs["grips"]["runfist"]["ThumbTurn"], [90, 10.0])
        self.assertIs(G.spread_capped(cfg, None, None)["grips"]["flat"], cfg["grips"]["flat"])

    def test_talk_takes_the_relaxed_grip(self):
        cfg = HM.load()
        pattern, plan = HM.clip_plan(cfg, TALK)
        self.assertEqual(pattern, "default")
        self.assertEqual(plan["Left"], [(0.0, "relaxed")])


class Geometry(unittest.TestCase):
    def test_segment_gap(self):
        self.assertAlmostEqual(G._seg_gap((0, 0, 0), (1, 0, 0), (0.5, 1, 0), (0.5, 2, 0)), 1.0)
        self.assertAlmostEqual(G._seg_gap((0, 0, 0), (1, 0, 0), (2, 0, 1), (3, 0, 1)), math.sqrt(2))
        self.assertAlmostEqual(G._seg_gap((0, 0, 0), (1, 0, 0), (0, 0, 0.5), (1, 0, 0.5)), 0.5)  # parallel

    def test_yaw_sign(self):
        self.assertAlmostEqual(G.yaw_deg((0, 0, -1), (1, 0, 0)), 90.0)
        self.assertAlmostEqual(G.yaw_deg((0, 0, 1), (1, 0, 0)), -90.0)

    def test_keyed_grips_turn_between_keys(self):
        x30 = HM.M.q_axis_angle((1.0, 0.0, 0.0), 30.0)  # (w, x, y, z), as alien_hands_math keys them
        rows = [(0, (1.0, 0.0, 0.0, 0.0)), (10, x30)]
        self.assertAlmostEqual(2 * math.degrees(math.acos(G._at(rows, 5)[3])), 15.0, places=4)
        self.assertEqual(G._at(rows, 12), (x30[1], x30[2], x30[3], x30[0]))  # held after the last key


@unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
class OnTheChameleon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gltf, cls.blob = A.R.read_glb(GLB)
        cls.rig = A.Rig(cls.gltf)
        cls.anims = {A.P.set_name(a["name"]): a for a in cls.gltf["animations"]}
        cls.clips = {n: A.decode(cls.gltf, cls.blob, a, cls.rig)[1] for n, a in cls.anims.items()}
        cls.axes = G.bend_axes(cls.rig, list(cls.clips.values()))
        cls.cfg = HM.load()
        cls.per = G.settings(SETTINGS)
        cls.s = cls.per[TALK]
        cls.skin = G.Skin(cls.gltf, cls.blob, cls.rig)

    def test_the_finger_bones_bend_about_their_x(self):
        # H1's grips curl each finger bone about its own X (alien_pose_math.grip_quats): true of this rig, whose
        # fists (Jog_Fwd's) turn every finger joint about X (the little finger's base with a 6.3 degree side turn)
        axes = G.bend_axes(self.rig, [self.clips["Jog_Fwd_Loop"]])
        for side in G.SIDES:
            for f in G.FINGERS:
                for seg in G.SEGMENTS:
                    n = side + f + seg
                    self.assertGreater(axes[n][0], math.cos(math.radians(8.0)), f"{n}: {axes[n]}")

    def test_the_package_talk_is_fixed(self):
        # art #419, before: the hips 13.3 and the shoulders 18.1 degrees turned; the hands' fingers 0.2 cm apart at
        # key 36; every finger joint at most 34 degrees, the tip as bent as the root (a hook 17.3 degrees past the
        # middle joint), the left index straight while the others curled 100; proximal joints up to 11.7 degrees off
        # their bend; a bend changing 12.2 degrees in one key
        frames = self.clips[TALK]
        m = G.measure(self.rig, frames, self.axes)
        self.assertLessEqual(abs(m["hips_yaw_deg"]), 1.0)
        self.assertLessEqual(m["shoulders_yaw_max_deg"], 5.0)
        self.assertGreaterEqual(m["hands_gap_cm"], self.s["hands_gap_cm"] - 0.05)
        for side in G.SIDES:
            self.assertEqual(m[side]["backward_deg"], 0.0, side)
            self.assertLessEqual(m[side]["hook_deg"], 0.0, side)
            self.assertLessEqual(m[side]["bend_step_deg"], 0.1, side)  # one grip held
            target = HM.grip_pose(self.cfg, "relaxed", side)
            for bone, q in target.items():
                want = A.q_mul(self.rig.rest[bone][1], (q[1], q[2], q[3], q[0]))
                worst = max(A.q_angle(f[bone][1], want) for f in frames)
                self.assertLess(worst, 0.05, bone)

    def test_a_broken_talk_is_edited_with_the_feet_kept(self):
        # the package's own clip with the defects put back: the arms swung in until the hands touch, the trunk turned
        # 15 degrees over the planted feet, a hooked finger (its tip bent 60 degrees)
        rig, keys = self.rig, []
        for f in self.clips[TALK]:
            f = G._abduct(rig, f, G._outward(rig, f), -8.0)
            w0 = rig.fk(f)
            A._turn_world(rig, f, w0, "Hips", A.q_axis(A.UP, -15.0))
            for side in G.SIDES:
                A.solve_leg(rig, f, side, w0[side + "Foot"][0], w0[side + "Foot"][1])
            for n, deg in (("RightRingProximal", 0.0), ("RightRingIntermediate", 20.0), ("RightRingDistal", 60.0)):
                f[n][1] = A.q_norm(A.q_mul(rig.rest[n][1], A.q_axis(self.axes[n], deg)))
            keys.append(f)
        before = G.measure(rig, keys, self.axes)
        self.assertGreater(abs(before["hips_yaw_deg"]), 14.0)
        self.assertGreater(before["Right"]["hook_deg"], 30.0)
        self.assertLess(before["hands_gap_cm"], self.s["hands_gap_cm"] - 1.0)
        feet = [{side: rig.fk(f)[side + "Toes"] for side in G.SIDES} for f in keys]
        knees = [{side: G._knee_way(rig.fk(f), side) for side in G.SIDES} for f in keys]
        new, log = G.edit(rig, keys, self.cfg, TALK, self.s)
        after = G.measure(rig, new, self.axes)
        self.assertEqual(log["grip"], "default")
        self.assertLessEqual(abs(after["hips_yaw_deg"]), 0.5)
        self.assertLessEqual(after["shoulders_yaw_max_deg"], 5.0)
        self.assertEqual(after["Right"]["hook_deg"], 0.0)
        self.assertGreaterEqual(after["hands_gap_cm"], self.s["hands_gap_cm"] - 0.05)
        self.assertGreater(log["abduct_max_deg"], 0.0)
        for f, w0, k0 in zip(new, feet, knees):
            w = rig.fk(f)
            for side in G.SIDES:
                self.assertLess(A.length(A.sub(w[side + "Toes"][0], w0[side][0])), 0.001, side)
                self.assertLess(A.q_angle(w[side + "Toes"][1], w0[side][1]), 0.1, side)
                way = G._knee_way(w, side)  # the knee bends the way it did (the hips' turn may not twist the leg)
                self.assertLess(math.degrees(math.acos(min(1.0, A.dot(way, k0[side])))), 3.0, side)
        self.assertEqual(new[-1], new[0])  # the loop closes exactly

    def test_the_package_jumps_keep_the_fingers_out_of_the_thighs(self):
        # art #422, before (version 5): the left index and middle fingers 2.9 cm into the left thigh at Jump_Start
        # keys 4-5 (the review's Godot capsules: 3.6); the jumps' fingers at the A3 cap, not their H1 grips
        for name in JUMPS:
            frames = self.clips[name]
            for side in G.SIDES:
                worst = max(self.skin.thigh_depth(self.rig.fk(f), side)[0] for f in frames)
                self.assertLessEqual(worst, 0.0, f"{name} {side}: {worst * 100:.2f} cm into the thigh")
        pattern, plan = HM.clip_plan(self.cfg, "Jump_Air_Loop")
        self.assertEqual(plan["Left"], [(0.0, "flat")])
        # version 6 with art #422's caps: `flat` at 8 degrees of spread and the thumb's swing at 20, not H1's 18 and -30
        # (they laid the right ring finger 12.4 mm into the little one)
        s = self.per["Jump_Air_Loop"]
        capped = G.spread_capped(self.cfg, s["spread_max_deg"], s["thumb_swing_max_deg"])
        air = self.clips["Jump_Air_Loop"]
        for side in G.SIDES:
            for bone, q in HM.grip_pose(capped, "flat", side).items():
                self.assertLess(max(A.q_angle(f[bone][1], self._pose(bone, q)) for f in air), 0.05, bone)
            for bone, q in HM.grip_pose(self.cfg, "flat", side).items():  # not H1's own flat
                if bone.endswith(("IndexProximal", "LittleProximal", "ThumbMetacarpal")):
                    self.assertGreater(A.q_angle(air[0][bone][1], self._pose(bone, q)), 5.0, bone)

    def _pose(self, bone, q):
        return A.q_mul(self.rig.rest[bone][1], (q[1], q[2], q[3], q[0]))

    def test_edit_caps_the_spread_and_the_thumb(self):
        # the caps reach edit(): Jump_Air held flat and Jump_Start's last key (relaxed opened to flat), capped as
        # set; with both unset the same keys take H1's own flat
        for name, at in (("Jump_Air_Loop", 0), ("Jump_Start", -1)):
            s = self.per[name]
            for spread, swing in ((s["spread_max_deg"], s["thumb_swing_max_deg"]), (None, None)):
                new, log = G.edit(self.rig, self.clips[name], self.cfg, name,
                                  {**s, "spread_max_deg": spread, "thumb_swing_max_deg": swing}, self.skin)
                want = G.spread_capped(self.cfg, spread, swing)
                for side in G.SIDES:
                    for bone, q in HM.grip_pose(want, "flat", side).items():
                        self.assertLess(A.q_angle(new[at][bone][1], self._pose(bone, q)), 0.05, f"{name} {bone}")

    def test_fingers_in_a_thigh_are_taken_out_with_the_arm(self):
        # the package's Jump_Start with the left arm turned 6 degrees back into the thigh at keys 2-7
        rig, skin, keys = self.rig, self.skin, [dict(f) for f in self.clips["Jump_Start"]]
        depth, point, normal = skin.thigh_depth(rig.fk(keys[4]), "Left")
        axis = A.unit(A.cross(A.sub(point, rig.fk(keys[4])["LeftUpperArm"][0]), normal))
        for k in range(2, 8):
            keys[k] = G._turn_arm(rig, keys[k], "Left", axis, -6.0)
        before = max(skin.thigh_depth(rig.fk(f), "Left")[0] for f in keys)
        self.assertGreater(before, 0.01)
        new, log = G.edit(rig, keys, self.cfg, "Jump_Start", self.per["Jump_Start"], skin)
        self.assertGreater(log["thigh_turn_deg"]["Left"], 0.0)
        self.assertNotIn("Right", log["thigh_turn_deg"])
        for f in new:
            self.assertLessEqual(skin.thigh_depth(rig.fk(f), "Left")[0], 0.0)
        for f, f0 in zip(new, keys):  # only the left arm turns: the body, legs and the right arm stay
            for n in ("Hips", "UpperChest", "LeftUpperLeg", "LeftFoot", "RightUpperArm", "RightLowerArm"):
                self.assertLess(A.q_angle(f[n][1], f0[n][1]), 1e-3, n)
        with self.assertRaisesRegex(ValueError, "thighs_clear needs"):
            G.edit(rig, keys, self.cfg, "Jump_Start", self.per["Jump_Start"])
        with self.assertRaisesRegex(ValueError, "Jump_Start: key .* abduct_max_deg"):  # past the cap: the run stops
            G.edit(rig, keys, self.cfg, "Jump_Start", {**self.per["Jump_Start"], "abduct_max_deg": 1.0}, skin)

    def test_hands_that_need_more_than_the_cap_stop_the_run(self):
        keys = [G._abduct(self.rig, f, G._outward(self.rig, f), -8.0) for f in self.clips[TALK]]
        with self.assertRaisesRegex(ValueError, "abduct_max_deg"):
            G.edit(self.rig, keys, self.cfg, TALK, {**self.s, "abduct_max_deg": 1.0})

    def test_the_run_changes_only_the_listed_clips(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / GLB.name
            report = G.run(GLB, dst, SETTINGS)
            self.assertEqual(sorted(report["clips"]), sorted([TALK, *JUMPS]))
            g, b = A.R.read_glb(dst)
            rig = A.Rig(g)
            for a in g["animations"]:
                name = A.P.set_name(a["name"])
                if name == TALK or name in JUMPS:
                    continue
                new = A.decode(g, b, a, rig)[1]
                old = self.clips[name]
                self.assertEqual(len(new), len(old), name)
                worst = max(A.q_angle(x[n][1], y[n][1]) for x, y in zip(new, old) for n in rig.index)
                self.assertLess(worst, 1e-3, name)


if __name__ == "__main__":
    unittest.main()
