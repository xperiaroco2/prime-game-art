"""The alien's posture edit (prime-game#1729, M8; tools/runner/commands/_alien_posture.py, alien_posture.py): the
quaternion helpers, the two-bone solve, the settings file, and on the committed chameleon GLB (when Git LFS has it)
the symmetric Idle (exactly mirrored, centred, feet planted at today's height) and a motion clip's posture (the trunk
and neck back, the legs, the seam and every non-animation byte kept). No Godot or Blender needed."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_posture as A  # noqa: E402

GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_posture.toml"


def close(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class Maths(unittest.TestCase):
    def test_between_turns_u_onto_v(self):
        for u, v in [((1, 0, 0), (0, 1, 0)), ((0, 0, 1), (0.3, -0.2, 0.9)), ((1, 0, 0), (-1, 0, 0))]:
            q = A.q_between(u, v)
            self.assertTrue(close(A.q_rot(q, A.unit(u)), A.unit(v), 1e-9), (u, v))

    def test_axis_turn_and_angle(self):
        q = A.q_axis((0, 1, 0), 90.0)
        self.assertTrue(close(A.q_rot(q, (1, 0, 0)), (0, 0, -1), 1e-12))
        self.assertAlmostEqual(A.q_angle(q, (0, 0, 0, 1)), 90.0, places=9)

    def test_mirror_is_its_own_inverse(self):
        t, q = (0.1, 0.2, -0.3), A.q_norm((0.1, 0.5, -0.2, 0.8))
        self.assertTrue(close(A.mirror_local(*A.mirror_local(t, q))[1], q, 0.0))
        self.assertEqual(A.mirror_name("LeftHand"), "RightHand")
        self.assertEqual(A.mirror_name("RightEye"), "LeftEye")
        self.assertEqual(A.mirror_name("Neck"), "Neck")

    def test_two_bone_reaches_and_keeps_the_plane(self):
        hip, knee = (0.0, 1.0, 0.0), (0.0, 0.55, 0.05)
        target = (0.05, 0.15, 0.1)
        new = A.two_bone(hip, knee, target, 0.45, 0.42)
        self.assertAlmostEqual(A.length(A.sub(new, hip)), 0.45, places=9)
        self.assertAlmostEqual(A.length(A.sub(target, new)), 0.42, places=9)
        n = A.cross(A.sub(target, hip), A.sub(knee, hip))
        self.assertAlmostEqual(A.dot(A.sub(new, hip), n), 0.0, places=9)

    def test_two_bone_out_of_reach_stretches_short_of_straight(self):
        new = A.two_bone((0, 1, 0), (0, 0.5, 0.01), (0, -1, 0), 0.5, 0.5)
        self.assertAlmostEqual(A.length(A.sub(new, (0, 1, 0))), 0.5, places=9)
        self.assertLess(new[1], 0.51)


class Settings(unittest.TestCase):
    def test_committed_settings_read(self):
        per = A.settings(SETTINGS)
        self.assertTrue(per["Idle_Loop"]["symmetric"])
        self.assertIn("head_keep", per["Walk_Loop"])  # the defaults under every clip
        # round 3b, the engineer: "the old crouch was better": the crouches keep the package's own keys
        self.assertFalse({"Crouch_Fwd_Loop", "Crouch_Run_Loop", "Crouch_Idle_Loop"} & set(per))

    def test_unknown_key_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.toml"
            p.write_text("[clips.Walk_Loop]\ntrunk_bak_deg = 4\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                A.settings(p)


@unittest.skipUnless(HAVE_GLB, "the chameleon GLB is not in this checkout (Git LFS)")
class OnTheChameleon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        d = Path(cls.dir.name)
        s = d / "s.toml"
        s.write_text("[clips.Idle_Loop]\nsymmetric = true\nstance_half_cm = 13.0\ntoe_out_deg = 7.0\nsway_cm = 1.0\n"
                     "trunk_back_deg = 2.0\nneck_back_deg = 4.0\n\n[clips.Walk_Loop]\ntrunk_back_deg = 6.0\n"
                     "neck_back_deg = 4.0\n\n[clips.Crouch_Fwd_Loop]\ntrunk_back_deg = 15.0\nhead_over_chest_cm = 15.0\n"
                     "face_pitch_deg = -6.0\n\n[clips.Strafe_Right_Loop]\ntrunk_back_deg = 18.0\nface_pitch_deg = -6.0\n",
                     encoding="utf-8")
        cls.out = d / "out.glb"
        cls.report = A.run(GLB, cls.out, s)
        cls.before = A.R.read_glb(GLB)
        cls.after = A.R.read_glb(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def frames(self, which, clip):
        g, b = which
        rig = A.Rig(g)
        anim = next(a for a in g["animations"] if a["name"] == clip)
        return rig, A.decode(g, b, anim, rig)[1]

    def test_idle_is_symmetric_centred_and_planted(self):
        rig, frames = self.frames(self.after, "Idle_Loop")
        for k in (0, len(frames) // 3):
            w = rig.fk(frames[k])
            x = w["Hips"][0][0]  # the sway moves the whole upper body sideways: mirrored about the Hips
            left, right = w["LeftHand"][0], w["RightHand"][0]
            self.assertTrue(close((left[0] - x,) + left[1:], (x - right[0],) + right[1:], 2e-4), k)
        a = self.report["clips"]["Idle_Loop"]["after"]
        self.assertEqual(a["toe_out_deg"]["Left"], a["toe_out_deg"]["Right"])
        self.assertAlmostEqual(a["toe_out_deg"]["Left"], 7.0, delta=0.2)
        self.assertEqual(a["hand_y_cm"]["Left"], a["hand_y_cm"]["Right"])
        self.assertLessEqual(abs(a["hip_shift_cm"]), 0.1)
        self.assertLessEqual(max(a["slide_mm"].values()), 0.5)
        self.assertEqual(a["ankle_y_cm"], self.report["clips"]["Idle_Loop"]["before"]["ankle_y_cm"])

    def test_walk_upright_legs_and_seam_kept(self):
        r = self.report["clips"]["Walk_Loop"]
        self.assertLess(r["after"]["torso_pitch_deg"], r["before"]["torso_pitch_deg"] - 3.0)
        self.assertLess(r["after"]["neck_lean_deg"], r["before"]["neck_lean_deg"] - 8.0)
        self.assertEqual(r["legs_moved_mm"], 0.0)
        self.assertEqual(r["after"]["seam_mm"], r["before"]["seam_mm"])

    def test_crouch_reaches_its_head_and_face_targets(self):
        r = self.report["clips"]["Crouch_Fwd_Loop"]
        self.assertAlmostEqual(r["after"]["head_over_chest_cm"], 15.0, delta=0.3)
        self.assertAlmostEqual(r["after"]["face_pitch_deg"], -6.0, delta=0.3)
        self.assertLess(r["after"]["head_over_chest_cm"], r["before"]["head_over_chest_cm"] - 10.0)
        self.assertEqual(r["legs_moved_mm"], 0.0)

    def test_strafe_head_keeps_its_own_motion(self):
        # round 3: the strafe's Hips turn 60 degrees toward its travel; turned about their axis, the head tipped
        # 20 degrees sideways. Now the trunk turns about its own lean and the head keeps its roll and its look ahead.
        rig, before = self.frames(self.before, "Strafe_Right_Loop")
        _, after = self.frames(self.after, "Strafe_Right_Loop")
        body = A.Body(rig)
        for f0, f1 in zip(before, after):
            w0, w1 = rig.fk(f0), rig.fk(f1)
            self.assertAlmostEqual(body.head_roll_deg(w1), body.head_roll_deg(w0), delta=1.0)
            d0 = A.horizontal(A.q_rot(w0["Head"][1], body.fwd_head))
            d1 = A.horizontal(A.q_rot(w1["Head"][1], body.fwd_head))
            self.assertGreater(A.dot(d0, d1), math.cos(math.radians(1.0)))
        r = self.report["clips"]["Strafe_Right_Loop"]
        self.assertAlmostEqual(r["after"]["face_pitch_deg"], -6.0, delta=0.3)
        self.assertLess(r["after"]["torso_pitch_deg"], r["before"]["torso_pitch_deg"] - 8.0)
        self.assertEqual(r["legs_moved_mm"], 0.0)

    def test_unlisted_clip_and_the_model_untouched(self):
        g0, b0 = self.before
        g1, b1 = self.after
        self.assertNotIn("after", self.report["clips"]["Jog_Fwd_Loop"])
        _, f0 = self.frames(self.before, "Jog_Fwd_Loop")
        _, f1 = self.frames(self.after, "Jog_Fwd_Loop")
        self.assertEqual(f0, f1)
        self.assertEqual(g0["nodes"], g1["nodes"])
        self.assertEqual(g0["skins"][0]["joints"], g1["skins"][0]["joints"])
        self.assertEqual([a["name"] for a in g0["animations"]], [a["name"] for a in g1["animations"]])
        for m0, m1 in zip(g0["meshes"], g1["meshes"]):
            for p0, p1 in zip(m0["primitives"], m1["primitives"]):
                for key in p0["attributes"]:
                    self.assertEqual(A.R.accessor(g0, b0, p0["attributes"][key])[:50],
                                     A.R.accessor(g1, b1, p1["attributes"][key])[:50])

        def image(g, b, i):
            v = g["bufferViews"][g["images"][i]["bufferView"]]
            return b[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]

        for i in range(len(g0.get("images", []))):
            self.assertEqual(image(g0, b0, i), image(g1, b1, i))

    def test_pitch_angle_sign(self):
        self.assertAlmostEqual(A.sagittal_deg((0.0, 1.0, 1.0), (0.0, 0.0, 1.0)), 45.0)
        self.assertTrue(math.isclose(A.sagittal_deg((0.0, 1.0, -1.0), (0.0, 0.0, 1.0)), -45.0))


if __name__ == "__main__":
    unittest.main()
