"""The backpedal's feet (art #422 item 3, M8; tools/runner/commands/_alien_feet.py, alien_feet.py): the planted run,
the touch count, the lifts and the settings, and on the chameleon package's GLB that each listed clip's feet touch the
floor once a cycle, the planted soles sit on it, the swing clears it between the keys too, and the Hips, trunk, arms
and every other clip are kept. No Godot or Blender needed."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_feet as F, alien_feet as C  # noqa: E402

A = F.A
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_feet.toml"


def lerp(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def slerp(a, b, t):
    """Shortest-path quaternion interpolation, as the game blends two keys."""
    d = A.dot(a, b)
    if d < 0.0:
        b, d = [-x for x in b], -d
    if d > 0.9995:
        return list(A.q_norm(tuple(lerp(a, b, t))))
    th = math.acos(d)
    k0, k1 = math.sin((1.0 - t) * th) / math.sin(th), math.sin(t * th) / math.sin(th)
    return [k0 * x + k1 * y for x, y in zip(a, b)]


class Math(unittest.TestCase):
    def test_planted_is_the_run_around_the_lowest_wrapping(self):
        lows = [0.2, 3.0, 5.0, 3.0, 1.0, -0.5, 0.4, 0.9]
        self.assertEqual(F.planted(lows, 1.5), [4, 5, 6, 7, 0])
        self.assertEqual(F.planted([2.0, 0.0, 2.0], 1.0), [1])

    def test_touches_count_runs_the_loop_wrapping(self):
        self.assertEqual(F.touches([0.0, 3.0, 1.0, 3.0, 0.5], 1.5), 2)  # keys 4-0 are one run
        self.assertEqual(F.touches([0.0, 0.0], 1.5), 1)
        self.assertEqual(F.touches([2.0, 3.0], 1.5), 0)

    def test_lifts_floor_the_planted_and_arc_the_swing(self):
        s = {**F.DEFAULTS, "lift_m": 0.1}
        lows = [-1.0, 0.5, 8.0, 9.0, 10.0]
        out = F.lifts(lows, s)
        self.assertAlmostEqual(out[0], 0.01)  # under the floor: up to it
        self.assertEqual(out[1], 0.0)  # planted over it: kept
        self.assertAlmostEqual(out[2], 0.1 * math.sin(math.pi / 4))  # sin(pi / 4 * 1..3): the middle the highest
        self.assertAlmostEqual(out[3], 0.1)
        self.assertAlmostEqual(out[4], out[2])


class Settings(unittest.TestCase):
    def test_committed_settings_read(self):
        per = F.settings(SETTINGS)
        self.assertEqual(sorted(per), ["Jog_Bwd_Left_Loop", "Jog_Bwd_Loop", "Jog_Bwd_Right_Loop"])
        self.assertEqual(per["Jog_Bwd_Loop"]["lift_m"], 0.05)

    def test_unknown_key_one_shot_and_negative_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ("[clips.Jog_Bwd_Loop]\nlift = 0.05\n", "[clips.Jump_Land]\n",
                         "[clips.Jog_Bwd_Loop]\nlift_m = -0.01\n", "[clips.Jog_Bwd_Loop]\nstance_cm = \"wide\"\n",
                         "[clips.Jog_Bwd_Loop]\nlift_m = true\n", "[clips.Jog_Bwd_Loop]\nlift_m = nan\n",
                         "[clips.Jog_Bwd_Loop]\nlift_m = inf\n", "[default]\nlift_m = 0.1\n[clips.Jog_Bwd_Loop]\n"):
                p = Path(d) / "s.toml"
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    F.settings(p)


@unittest.skipUnless(HAVE_GLB, "the package GLB (Git LFS) is missing")
class OnTheChameleon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gltf, cls.blob = A.R.read_glb(GLB)
        cls.rig = A.Rig(cls.gltf)
        cls.soles = F.Soles(cls.gltf, cls.blob, cls.rig)
        cls.per = F.settings(SETTINGS)

    def frames(self, name):
        anim = next(a for a in self.gltf["animations"] if A.P.set_name(a["name"]) == name)
        return A.decode(self.gltf, self.blob, anim, self.rig)[1]

    def test_the_package_backpedals_step_once_a_cycle_on_the_floor(self):
        # art #422 item 3: on version 6 the left sole came within 1.5 cm of the floor three times a cycle (keys 0-5, 7
        # and 10-11 of 14), the swing cleared it by 0.6-3.7 cm and the planted soles sank to -0.71 and -1.21
        for name, s in self.per.items():
            m = F.measure(self.rig, self.soles, self.frames(name), s)
            for side in F.SIDES:
                r = m[side]
                self.assertEqual(r["touches"], 1, f"{name} {side}: {r}")
                self.assertGreaterEqual(r["planted_cm"][0], -0.5, f"{name} {side}: {r}")
                self.assertLessEqual(r["planted_cm"][1], 0.5, f"{name} {side}: {r}")
                self.assertGreaterEqual(r["swing_low_cm"], 1.5, f"{name} {side}: {r}")

    def test_the_package_backpedals_clear_the_floor_between_keys(self):
        # the game blends the keys (slerp); four steps between each pair: the sole never under -0.5 cm, one touch
        for name in self.per:
            keys = self.frames(name)
            between = []
            for f0, f1 in zip(keys[:-1], keys[1:]):
                for t in (0.0, 0.25, 0.5, 0.75):
                    between.append({n: [lerp(f0[n][0], f1[n][0], t), slerp(f0[n][1], f1[n][1], t)]
                                    for n in f0})
            lows = F.soles_cm(self.rig, self.soles, between)
            for side in F.SIDES:
                self.assertGreaterEqual(min(lows[side]), -0.5, f"{name} {side}")
                self.assertEqual(F.touches(lows[side], 1.5), 1, f"{name} {side}")

    def test_the_edit_moves_only_the_legs(self):
        name = "Jog_Bwd_Loop"
        frames = self.frames(name)
        new, moved = F.feet(self.rig, self.soles, frames, self.per[name])
        self.assertEqual(len(new), len(frames))
        self.assertEqual(new[-1], new[0])
        legs = {s + b for s in F.SIDES for b in ("UpperLeg", "LowerLeg", "Foot")}
        w0, w1 = [self.rig.fk(f) for f in frames[:-1]], [self.rig.fk(f) for f in new[:-1]]
        for k, (f0, f1) in enumerate(zip(frames[:-1], new[:-1])):
            for n in self.rig.index:
                if n not in legs:
                    self.assertEqual(f0[n], f1[n], f"key {k} {n}")  # the Hips, trunk, arms, the toes
            for side in F.SIDES:  # the ankle straight up by the lift, the foot's world turn kept
                p0, q0 = w0[k][side + "Foot"]
                p1, q1 = w1[k][side + "Foot"]
                self.assertAlmostEqual(p1[1] - p0[1], moved[side][k], places=4, msg=f"{side} key {k}")
                self.assertLess(abs(p1[0] - p0[0]) + abs(p1[2] - p0[2]), 1e-4, f"{side} key {k}")
                self.assertLess(A.q_angle(q0, q1), 0.05, f"{side} key {k}")

    def test_planted_keys_under_the_floor_lift_onto_it_and_the_loop_closes(self):
        # the package's planted soles are on the floor already: sink the whole body 1 cm so every planted key is under
        name = "Jog_Bwd_Loop"
        frames = [{n: list(v) for n, v in f.items()} for f in self.frames(name)]
        for f in frames:
            root = f[self.rig.order[0]]  # the skeleton's top bone: its translation is in skeleton space (y up)
            root[0] = [root[0][0], root[0][1] - 0.01, root[0][2]]
        lows = F.soles_cm(self.rig, self.soles, frames[:-1])
        new, moved = F.feet(self.rig, self.soles, frames, self.per[name])
        after = F.soles_cm(self.rig, self.soles, new[:-1])
        for side in F.SIDES:
            run = F.planted(lows[side], self.per[name]["stance_cm"])
            self.assertTrue(any(lows[side][k] < -0.9 for k in run), f"{side}: {lows[side]}")
            for k in run:
                want = max(0.0, -lows[side][k])
                self.assertAlmostEqual(moved[side][k] * 100.0, want, places=6, msg=f"{side} key {k}")
                self.assertGreaterEqual(after[side][k], -0.01, f"{side} key {k}")
        legs = {s + b for s in F.SIDES for b in F.LEG_BONES}
        for n in self.rig.index:  # the closing key: the input's, its legs the new first key's
            self.assertEqual(new[-1][n], new[0][n] if n in legs else frames[-1][n], n)

    def test_the_package_glb_is_refused_as_input(self):
        # it carries the edit: the swing would be lifted a second time
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(common.Failure):
                C.check_paths(GLB, Path(d) / GLB.name)
            with self.assertRaises(common.Failure):
                C.check_paths(Path(d) / GLB.name, Path(d) / GLB.name, package=Path(d) / "none.glb")

    def test_the_run_touches_only_the_listed_clips(self):
        # every other clip's keys come out as the input had them
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "out" / GLB.name
            report = F.run(GLB, dst, SETTINGS)
            self.assertEqual(sorted(report["clips"]), sorted(self.per))
            legs = {f"{s}{b}.rotation" for s in F.SIDES for b in F.LEG_BONES}
            for name, r in report["clips"].items():
                self.assertTrue(r["changed"], name)
                self.assertLessEqual(set(r["changed"]), legs, name)
            g2, b2 = A.R.read_glb(dst)
            for a1, a2 in zip(self.gltf["animations"], g2["animations"]):
                self.assertEqual(a1["name"], a2["name"])
                if A.P.set_name(a1["name"]) in self.per:
                    continue
                for c1, c2 in zip(a1["channels"], a2["channels"]):
                    s1, s2 = a1["samplers"][c1["sampler"]], a2["samplers"][c2["sampler"]]
                    for key in ("input", "output"):
                        self.assertEqual(A.R.accessor(self.gltf, self.blob, s1[key]),
                                         A.R.accessor(g2, b2, s2[key]), f"{a1['name']} {key}")


if __name__ == "__main__":
    unittest.main()
