"""The alien's posture edit (prime-game#1729, M8; tools/runner/commands/_alien_posture.py, alien_posture.py): the
quaternion helpers, the two-bone and secant solves, the command's input and output guards, and on the chameleon's GLB
before the edit (<raw>/posture-m8/alien_chameleon_old.glb, when the raw folder has it; the package's GLB carries the
edit since version 2) the symmetric Idle (exactly mirrored, centred, feet planted at today's height) and a motion
clip's posture (the trunk and neck back, the legs, the seam and every non-animation byte kept), and that the
package's crouch clips are the pre-edit GLB's. No Godot or Blender needed."""

import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_posture as A, alien_posture as C  # noqa: E402

GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
GLB_B = common.ROOT / "assets" / "character" / "alien_axolotl" / "export" / "alien_axolotl.glb"
HAVE_GLB_B = GLB_B.is_file() and GLB_B.stat().st_size > 100_000
SRC = common.raw_dir() / C.SOURCE  # the package's GLB before the edit (version 1, sha256 e8a5c3bd...)
HAVE_SRC = SRC.is_file()
CROUCH = ("Crouch_Fwd_Loop", "Crouch_Idle_Loop", "Crouch_Run_Loop")
FINGER = re.compile(r"(Thumb|Index|Middle|Ring|Little)(Metacarpal|Proximal|Intermediate|Distal)$")
THIGH_TURN_DEG = 6.1  # art#431 round 4: the crouches' fist clears the thigh by turning the upper arm out
# (`thighs_clear`; the chameleon's thigh_turn 6.0 degrees on the right, the rebake's noise 0.05 on the rest)
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_posture.toml"


def close(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def moving_steps(g, b):
    """Every channel that is STEP and still changes value (by over 1e-4: the exporter's constant channels carry float
    noise): in Godot it holds each key and then jumps (art #423)."""
    found = []
    for anim in g.get("animations", []):
        for ch in anim["channels"]:
            s = anim["samplers"][ch["sampler"]]
            if s.get("interpolation", "LINEAR") != "STEP":
                continue
            vals = A.R.accessor(g, b, s["output"])
            if max(abs(x - y) for v in vals for x, y in zip(v, vals[0])) > 1e-4:  # the exporter's float noise aside
                found.append((anim["name"], g["nodes"][ch["target"]["node"]].get("name"), ch["target"]["path"]))
    return found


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

    def test_symmetric_keeps_off_centre_bones_without_a_twin(self):
        """art#415: the axolotl's gills (GillL1.., no Left/Right twin, off the centre line) were averaged with their
        own mirror image, which pulled them onto the centre line: they keep their keys; a centre bone and a
        Left/Right pair are still made symmetric."""
        q = A.q_norm((0.1, 0.2, 0.05, 0.97))
        frame = {"GillL1": [(0.06, 0.02, 0.01), q], "Neck": [(0.003, 0.1, 0.0), q],
                 "LeftHand": [(0.02, 0.2, 0.0), q], "RightHand": [(-0.04, 0.2, 0.0), q]}
        rest = {"GillL1": [(0.06, 0.02, 0.01), (0, 0, 0, 1)], "Neck": [(0.0, 0.1, 0.0), (0, 0, 0, 1)],
                "LeftHand": [(0.03, 0.2, 0.0), (0, 0, 0, 1)], "RightHand": [(-0.03, 0.2, 0.0), (0, 0, 0, 1)]}
        out = A.symmetric(frame, rest)
        self.assertEqual(out["GillL1"], [(0.06, 0.02, 0.01), q])
        self.assertAlmostEqual(out["Neck"][0][0], 0.0, places=12)
        self.assertTrue(close(out["LeftHand"][0], (0.03, 0.2, 0.0), 1e-12))
        self.assertTrue(close(A.mirror_local(*out["RightHand"])[0], out["LeftHand"][0], 1e-12))
        self.assertAlmostEqual(A.symmetric(frame)["GillL1"][0][0], 0.0, places=12)  # without the rest: the old rule

    def test_thumb_curl_scales_only_the_thumbs_turn_from_rest(self):
        """art#415: body B's thumbs keep share k of their keyed turn from the rest; other bones and the moves stay."""

        class Rig:
            rest = {"LeftThumbProximal": [(0.0, 0.03, 0.0), (0.0, 0.0, 0.0, 1.0)]}

        q = A.q_axis((0.0, 0.0, 1.0), 40.0)
        frame = {"LeftThumbProximal": [(0.0, 0.03, 0.001), q], "LeftIndexProximal": [(0.0, 0.05, 0.0), q]}
        out = A.thumb_curl(Rig, frame, 0.75)
        self.assertAlmostEqual(A.q_angle(out["LeftThumbProximal"][1], (0.0, 0.0, 0.0, 1.0)), 30.0, delta=0.3)
        self.assertEqual(out["LeftThumbProximal"][0], (0.0, 0.03, 0.001))
        self.assertEqual(out["LeftIndexProximal"], [(0.0, 0.05, 0.0), q])
        self.assertTrue(close(A.thumb_curl(Rig, frame, 1.0)["LeftThumbProximal"][1], q, 1e-12))
        self.assertTrue("thumb_curl" in A.KEYS)

    def test_finger_curl_takes_the_most_specific_key(self):
        """art#415: per finger bone share k of its keyed turn from the rest; `Little` both hands, `RightLittleDistal`
        one bone, the longer key wins; a key that names no finger bone is refused."""

        class Rig:
            order = ["LeftLittleProximal", "RightLittleProximal", "RightLittleDistal", "RightHand"]
            rest = {n: [(0.0, 0.03, 0.0), (0.0, 0.0, 0.0, 1.0)] for n in order}

        q = A.q_axis((1.0, 0.0, 0.0), 60.0)
        frame = {n: [(0.0, 0.03, 0.0), q] for n in Rig.order}
        out = A.finger_curl(Rig, frame, {"Little": 0.5, "RightLittleDistal": 1.0})
        self.assertAlmostEqual(A.q_angle(out["LeftLittleProximal"][1], (0.0, 0.0, 0.0, 1.0)), 30.0, delta=0.5)
        self.assertAlmostEqual(A.q_angle(out["RightLittleProximal"][1], (0.0, 0.0, 0.0, 1.0)), 30.0, delta=0.5)
        self.assertTrue(close(out["RightLittleDistal"][1], q, 1e-12))
        self.assertEqual(out["RightHand"], [(0.0, 0.03, 0.0), q])
        with self.assertRaises(ValueError):
            A.finger_curl(Rig, frame, {"Pinky": 0.5})
        with self.assertRaises(ValueError):
            A.finger_curl(Rig, frame, {"Little": 2.0})
        self.assertTrue({"finger_curl", "finger_spread_deg"} <= A.KEYS)

    @unittest.skipUnless(HAVE_GLB, "the chameleon package GLB (Git LFS) is missing")
    def test_finger_spread_turns_the_knuckle_away_from_the_middle_finger(self):
        """art#415: a positive angle moves the little finger's next joint away from the middle finger, by that angle
        about the palm's normal; the thumb's metacarpal likewise; the other bones keep their keys."""
        g, _ = A.R.read_glb(GLB)
        rig = A.Rig(g)
        frame = {n: [tuple(t), tuple(q)] for n, (t, q) in rig.rest.items()}
        before = rig.fk(frame)
        out = A.finger_spread(rig, frame, {"Little": 8.0, "Thumb": 6.0})
        after = rig.fk(out)
        for side in ("Left", "Right"):
            mid, hand = before[side + "MiddleProximal"][0], before[side + "Hand"][0]
            n = A.unit(A.cross(A.sub(before[side + "IndexProximal"][0], hand),
                               A.sub(before[side + "LittleProximal"][0], hand)))
            for knuckle, nxt, deg in (("LittleProximal", "LittleIntermediate", 8.0),
                                      ("ThumbMetacarpal", "ThumbProximal", 6.0)):
                k = before[side + knuckle][0]
                d0, d1 = A.sub(before[side + nxt][0], k), A.sub(after[side + nxt][0], k)
                self.assertGreater(A.length(A.sub(after[side + nxt][0], mid)),
                                   A.length(A.sub(before[side + nxt][0], mid)))
                # the turn about the palm's normal: the angle between the two directions' parts square to it
                p0, p1 = (A.unit(A.sub(d, A.scale(n, A.dot(d, n)))) for d in (d0, d1))
                ang = math.degrees(math.acos(max(-1.0, min(1.0, A.dot(p0, p1)))))
                self.assertAlmostEqual(ang, deg, delta=0.5)
                self.assertAlmostEqual(A.dot(d0, n), A.dot(d1, n), places=9)
            self.assertTrue(close(out[side + "IndexProximal"][1], frame[side + "IndexProximal"][1], 1e-12))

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


class Solve(unittest.TestCase):
    def test_the_secant_reaches_a_target(self):
        self.assertAlmostEqual(A._solve(lambda x: 2.0 * x + 1.0, 4.0, 0.0, 10.0), 1.5, delta=0.03)

    def test_an_unreachable_target_is_refused(self):
        with self.assertRaises(ValueError):
            A._solve(lambda x: math.tanh(x), 3.0, 0.0, 1.0, "head_over_chest_cm")  # tanh never reaches 3
        with self.assertRaises(ValueError):
            A._solve(lambda x: 5.0, 1.0, 0.0, 1.0)  # flat


class Guards(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.d = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def test_the_output_name_drops_old(self):
        self.assertEqual(C.out_name(Path("x/alien_chameleon_old.glb")), "alien_chameleon.glb")
        self.assertEqual(C.out_name(Path("x/body_b.glb")), "body_b.glb")

    def test_an_output_onto_the_input_is_refused(self):
        src = self.d / "body_b.glb"
        src.write_bytes(b"glTF")
        with self.assertRaises(common.Failure):
            C.check_paths(src, self.d / C.out_name(src), package=self.d / "none.glb")
        C.check_paths(src, self.d / "out" / "body_b.glb", package=self.d / "none.glb")

    @unittest.skipUnless(HAVE_GLB, "the chameleon GLB is not in this checkout (Git LFS)")
    def test_the_package_glb_is_refused_wherever_it_lies(self):
        copy = self.d / "alien_chameleon_old.glb"
        shutil.copyfile(GLB, copy)
        for src in (GLB, copy):
            with self.assertRaises(common.Failure):
                C.check_paths(src, self.d / "out" / "alien_chameleon.glb")

    @unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
    def test_the_package_keys_are_refused_under_other_interpolation(self):
        # version 2's first GLB had the package's keys written STEP (art #423): turned again, it would be edited twice
        g, b = A.R.read_glb(GLB)
        for anim in g["animations"]:
            for s in anim["samplers"]:
                s["interpolation"] = "STEP"
        stepped = self.d / "alien_chameleon_r3.glb"
        stepped.write_bytes(A.P.glb_bytes(g, b))
        with self.assertRaises(common.Failure):
            C.check_paths(stepped, self.d / "out" / "alien_chameleon.glb")

    @unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
    def test_the_package_has_no_moving_step_channel(self):
        # art #423: the edit wrote its channels STEP, so the chest, neck and head jumped at every 24 fps key in play
        self.assertEqual(moving_steps(*A.R.read_glb(GLB)), [])

    @unittest.skipUnless(HAVE_GLB_B, "body B's package GLB (Git LFS) is missing")
    def test_body_b_package_has_no_moving_step_channel(self):
        # art #423 carried: her leg fit took the chameleon's STEP trunk channels into her clips (Spine, Chest and
        # UpperChest in every motion clip, the Idle's arms), and her own edit wrote its channels STEP
        self.assertEqual(moving_steps(*A.R.read_glb(GLB_B)), [])

    @unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
    def test_relinear_turns_only_moving_step_channels_on_the_full_times(self):
        g, b = A.R.read_glb(GLB)
        rig = A.Rig(g)
        anim = next(a for a in g["animations"] if a["name"] == "Talk_Upper_Loop")  # a still Spine on the full times
        times, _ = A.decode(g, b, anim, rig)
        moving = static = None
        for ch in anim["channels"]:
            s = anim["samplers"][ch["sampler"]]
            vals = A.R.accessor(g, b, s["output"])
            n = len(A.R.accessor(g, b, s["input"]))
            name = g["nodes"][ch["target"]["node"]]["name"]
            if name not in rig.index or sum(1 for c in anim["channels"] if c["sampler"] == ch["sampler"]) > 1:
                continue
            still = max(abs(x - y) for v in vals for x, y in zip(v, vals[0])) <= 1e-4
            if moving is None and not still and n == len(times):
                moving = ch
            if static is None and still and n == len(times):  # still, not merely keyed on other times
                static = ch
        self.assertIsNotNone(moving)
        self.assertIsNotNone(static)
        for ch in (moving, static):
            anim["samplers"][ch["sampler"]]["interpolation"] = "STEP"
        done = A.relinear(g, b, anim, rig, times)
        name = g["nodes"][moving["target"]["node"]]["name"]
        self.assertEqual(done, [f"{name}.{moving['target']['path']}"])
        self.assertEqual(anim["samplers"][moving["sampler"]]["interpolation"], "LINEAR")
        self.assertEqual(anim["samplers"][static["sampler"]]["interpolation"], "STEP")
        anim["samplers"][moving["sampler"]]["interpolation"] = "STEP"
        self.assertEqual(A.relinear(g, b, anim, rig, times[:-1]), [])  # keyed on other times: left alone
        # its sampler shared with a channel on a node outside the rig: the bone's channel takes a LINEAR copy
        outside = next(i for i, n in enumerate(g["nodes"]) if n.get("name") not in rig.index)
        own = moving["sampler"]
        anim["channels"].append({"sampler": own, "target": {"node": outside, "path": "rotation"}})
        self.assertEqual(A.relinear(g, b, anim, rig, times), [f"{name}.{moving['target']['path']}"])
        self.assertNotEqual(moving["sampler"], own)
        self.assertEqual(anim["samplers"][moving["sampler"]]["interpolation"], "LINEAR")
        self.assertEqual(anim["samplers"][own]["interpolation"], "STEP")

    @unittest.skipUnless(HAVE_GLB and HAVE_SRC, "the package GLB (Git LFS) or the pre-edit raw GLB is missing")
    def test_the_package_crouch_clips_are_the_pre_edit_ones(self):
        (g1, b1), (g2, b2) = A.R.read_glb(SRC), A.R.read_glb(GLB)
        for name in CROUCH:
            a1 = next(a for a in g1["animations"] if a["name"] == name)
            a2 = next(a for a in g2["animations"] if a["name"] == name)
            self.assertEqual(len(a1["channels"]), len(a2["channels"]), name)
            for c1, c2 in zip(a1["channels"], a2["channels"]):
                s1, s2 = a1["samplers"][c1["sampler"]], a2["samplers"][c2["sampler"]]
                self.assertEqual(c1["target"], c2["target"], name)
                if FINGER.search(g2["nodes"][c2["target"]["node"]]["name"]):
                    continue  # art#431: the four-digit hand's grips and joints (alien-hand4) rewrite the finger keys,
                    # LINEAR where the old ones held STEP
                self.assertEqual(s1.get("interpolation"), s2.get("interpolation"), name)
                self.assertEqual(A.R.accessor(g1, b1, s1["input"]), A.R.accessor(g2, b2, s2["input"]), name)
                o1, o2 = A.R.accessor(g1, b1, s1["output"]), A.R.accessor(g2, b2, s2["output"])
                node = g2["nodes"][c2["target"]["node"]]["name"]
                if node.endswith("UpperArm") and c2["target"]["path"] == "rotation":
                    turn = max(2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(p, q))))))
                               for p, q in zip(o1, o2))
                    self.assertLessEqual(turn, THIGH_TURN_DEG, (name, node))
                    continue
                self.assertEqual(o1, o2, (name, "output"))


@unittest.skipUnless(HAVE_SRC, "the chameleon GLB before the edit is not in the raw folder")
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
        cls.report = A.run(SRC, cls.out, s)
        cls.before = A.R.read_glb(SRC)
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

    def test_edited_channels_interpolate_linearly(self):
        # art #423: the pre-edit clips move LINEAR (STEP only on constant channels); the edit keeps it so
        self.assertEqual(moving_steps(*self.before), [])
        self.assertEqual(moving_steps(*self.after), [])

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
