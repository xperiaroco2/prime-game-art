"""The four-digit hand's splice into a package GLB (art#431; tools/runner/commands/_alien_hand4.py): on a tiny chain
that a moved joint keeps its rotation and its child keeps its place; on the chameleon package's GLB, with its own body
as the "new" mesh and the four digits' joints moved 10 mm, that the splice moves the joints, their inverse bind
matrices and their translation keys and nothing else, and that `check` passes it and catches a changed rotation key,
a weight on the Little chain and a moved body vertex. No Godot or Blender needed."""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_hand4 as H  # noqa: E402

A, R = H.A, H.R
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
STEP = (0.01, 0.0, 0.0)


class FakeRig:
    """root -> a -> b, a turned 90 degrees about Z."""

    def __init__(self):
        self.parents = {"root": None, "a": "root", "b": "a"}
        self.order = ["root", "a", "b"]
        s = math.sqrt(0.5)
        self.rest = {"root": [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)], "a": [(0.0, 1.0, 0.0), (0.0, 0.0, s, s)],
                     "b": [(0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)]}

    fk = A.Rig.fk


class NewRest(unittest.TestCase):
    def test_moved_joint_and_its_child(self):
        rig = FakeRig()
        w = rig.fk(rig.rest)
        self.assertAlmostEqual(w["b"][0][0], -1.0)  # b sits along a's turned Y
        t, r, g = H.new_rest(rig, {"a": (0.5, 1.0, 0.0)})
        self.assertEqual((r, g), ({}, {}))  # nothing aligned: every rotation kept
        self.assertEqual(sorted(t), ["a", "b"])
        frame = {n: list(v) for n, v in rig.rest.items()}
        for n, v in t.items():
            frame[n] = [v, rig.rest[n][1]]
        w2 = rig.fk(frame)
        for i, x in enumerate((0.5, 1.0, 0.0)):
            self.assertAlmostEqual(w2["a"][0][i], x)
        for i in range(3):  # b not listed: it stays where it was
            self.assertAlmostEqual(w2["b"][0][i], w["b"][0][i])
            self.assertAlmostEqual(w2["a"][1][i], w["a"][1][i])

    def test_moved_child_only(self):
        rig = FakeRig()
        t, _, _ = H.new_rest(rig, {"b": (-2.0, 1.0, 0.0)})
        self.assertEqual(list(t), ["b"])
        for got, want in zip(t["b"], (0.0, 2.0, 0.0)):  # in a's frame: along its Y
            self.assertAlmostEqual(got, want)

    def test_aligned_frame_runs_along_the_new_bone(self):
        rig = FakeRig()
        t, r, g = H.new_rest(rig, {"a": (0.0, 1.0, 0.0), "b": (-1.0, 2.0, 0.0)}, align=("a",))
        frame = {n: list(v) for n, v in rig.rest.items()}
        for n, v in t.items():
            frame[n][0] = v
        for n, q in r.items():
            frame[n][1] = q
        w = rig.fk(frame)
        y = A.q_rot(w["a"][1], (0.0, 1.0, 0.0))
        for got, want in zip(y, A.unit((-1.0, 1.0, 0.0))):
            self.assertAlmostEqual(got, want)
        for i, x in enumerate((-1.0, 2.0, 0.0)):  # b where it was asked, in a's turned frame
            self.assertAlmostEqual(w["b"][0][i], x)
        self.assertAlmostEqual(abs(A.q_mul(A.q_inv(w["a"][1]), rig.fk(rig.rest)["a"][1])[2]), math.sin(math.radians(22.5)))


def four_digit_mesh(dst: Path) -> Path:
    """The package's GLB with every Little weight on the Ring bone beside it: a stand-in for the Blender export."""
    g, b = R.read_glb(GLB)
    blob = bytearray(b)
    names = [g["nodes"][j]["name"] for j in g["skins"][0]["joints"]]
    to_ring = {names.index(n): names.index(n.replace("Little", "Ring")) for n in H.LITTLE}
    mi, pi = H.body_primitive(g)
    prim = g["meshes"][mi]["primitives"][pi]
    jts = [tuple(to_ring.get(int(j), int(j)) for j in v) for v in R.accessor(g, b, prim["attributes"]["JOINTS_0"])]
    prim["attributes"]["JOINTS_0"] = H._append(g, blob, jts, "VEC4", 5123, 34962)
    g2, b2, _ = H.P.clean(g, bytes(blob))
    dst.write_bytes(H.P.glb_bytes(g2, b2))
    return dst


@unittest.skipUnless(HAVE_GLB, "the chameleon package's GLB (Git LFS) is missing")
class Splice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        g, _ = R.read_glb(GLB)
        rig = A.Rig(g)
        w = rig.fk({n: list(v) for n, v in rig.rest.items()})
        joints = {n: list(A.add(w[n][0], STEP)) for n in H.MOVED}
        (cls.dir / "hand4.json").write_text(json.dumps({"joints_gltf": joints}), encoding="utf-8")
        cls.dst = cls.dir / "out.glb"
        cls.report = H.splice(GLB, four_digit_mesh(cls.dir / "mesh.glb"), cls.dir / "hand4.json", cls.dst)
        cls.check = H.check(GLB, cls.dst)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_joints_moved_by_the_step(self):
        moved = self.report["joints_moved"]
        self.assertEqual(sorted(moved), sorted(H.MOVED))
        for n, mm in moved.items():
            self.assertAlmostEqual(mm, 10.0, places=1, msg=n)
        self.assertGreater(self.report["translation_channels_moved"], 0)
        self.assertLess(self.report["package_ibm_rest_error"], 1e-4)

    def test_check_passes(self):
        self.assertTrue(self.check["ok"], self.check["fails"])
        self.assertLess(self.check["rotation_key_change"], 1e-5)  # float32 keys carried over the turned frames
        self.assertEqual(self.check["weights_on_little"], 0)

    def test_translation_keys_moved_by_the_rest_step(self):
        g0, b0 = R.read_glb(GLB)
        g1, b1 = R.read_glb(self.dst)
        r0, r1 = A.Rig(g0), A.Rig(g1)
        a0 = next(a for a in g0["animations"] if a["name"].endswith("Jog_Fwd_Loop"))
        a1 = next(a for a in g1["animations"] if a["name"] == a0["name"])
        seen = 0
        for c0, c1 in zip(a0["channels"], a1["channels"]):
            name = g0["nodes"][c0["target"]["node"]]["name"]
            if c0["target"]["path"] != "translation":
                continue
            v0 = R.accessor(g0, b0, a0["samplers"][c0["sampler"]]["output"])
            v1 = R.accessor(g1, b1, a1["samplers"][c1["sampler"]]["output"])
            step = A.sub(r1.rest[name][0], r0.rest[name][0])
            for p, q in zip(v0, v1):
                for i in range(3):
                    self.assertAlmostEqual(q[i] - p[i], step[i], places=5)
            seen += name in H.MOVED
        self.assertGreater(seen, 0)

    def test_keep_body_puts_back_all_but_the_fingers(self):
        # a graded GLB whose Hips, an upper arm and a finger key moved: the Hips come back, the finger stays, and the
        # upper arm stays only in a clip listed as turning the arms
        g, b = R.read_glb(self.dst)
        blob = bytearray(b)
        names = [a["name"] for a in g["animations"]]

        def nudge(anim, bone):
            ch = next(c for c in anim["channels"] if c["target"]["path"] == "rotation"
                      and g["nodes"][c["target"]["node"]]["name"] == bone)
            vals = [list(v) for v in R.accessor(g, bytes(blob), anim["samplers"][ch["sampler"]]["output"])]
            vals[0][0] += 0.01
            anim["samplers"].append({**anim["samplers"][ch["sampler"]],
                                     "output": H._append(g, blob, [tuple(v) for v in vals], "VEC4", 5126)})
            ch["sampler"] = len(anim["samplers"]) - 1

        for anim in g["animations"][:2]:
            for bone in ("Hips", "LeftUpperArm", "LeftIndexProximal"):
                nudge(anim, bone)
        graded = self.dir / "graded.glb"
        g2, b2, _ = H.P.clean(g, bytes(blob))
        graded.write_bytes(H.P.glb_bytes(g2, b2))
        kept = self.dir / "kept.glb"
        report = H.keep_body(self.dst, graded, kept, arm_clips=(names[1],))
        self.assertEqual(report[names[0]]["channels_put_back"], 2)
        self.assertEqual(report[names[1]]["channels_put_back"], 1)
        g0, b0 = R.read_glb(self.dst)
        gk, bk = R.read_glb(kept)

        def key(gg, bb, clip, bone):
            a = next(x for x in gg["animations"] if x["name"] == clip)
            c = next(c for c in a["channels"] if c["target"]["path"] == "rotation"
                     and gg["nodes"][c["target"]["node"]]["name"] == bone)
            return R.accessor(gg, bb, a["samplers"][c["sampler"]]["output"])[0]

        for clip in names[:2]:
            self.assertEqual(key(gk, bk, clip, "Hips"), key(g0, b0, clip, "Hips"))
            self.assertNotEqual(key(gk, bk, clip, "LeftIndexProximal"), key(g0, b0, clip, "LeftIndexProximal"))
        self.assertEqual(key(gk, bk, names[0], "LeftUpperArm"), key(g0, b0, names[0], "LeftUpperArm"))
        self.assertNotEqual(key(gk, bk, names[1], "LeftUpperArm"), key(g0, b0, names[1], "LeftUpperArm"))

    def test_check_catches_tampering(self):
        g, b = R.read_glb(self.dst)
        blob = bytearray(b)
        anim = g["animations"][0]
        ch = next(c for c in anim["channels"] if c["target"]["path"] == "rotation")
        out = anim["samplers"][ch["sampler"]]["output"]
        vals = [list(v) for v in R.accessor(g, bytes(blob), out)]
        vals[0][0] += 0.01
        anim["samplers"][ch["sampler"]]["output"] = H._append(g, blob, [tuple(v) for v in vals], "VEC4", 5126)
        tch = next(c for c in anim["channels"] if c["target"]["path"] == "translation")
        tout = anim["samplers"][tch["sampler"]]["output"]
        tvals = [list(v) for v in R.accessor(g, bytes(blob), tout)]
        tvals[0][1] += 0.01
        anim["samplers"][tch["sampler"]]["output"] = H._append(g, blob, [tuple(v) for v in tvals], "VEC3", 5126)
        mi, pi = H.body_primitive(g)
        prim = g["meshes"][mi]["primitives"][pi]
        names = [g["nodes"][j]["name"] for j in g["skins"][0]["joints"]]
        jts = [list(v) for v in R.accessor(g, bytes(blob), prim["attributes"]["JOINTS_0"])]
        wts = [list(v) for v in R.accessor(g, bytes(blob), prim["attributes"]["WEIGHTS_0"])]
        jts[0] = [names.index("LeftLittleProximal"), 0, 0, 0]
        wts[0] = [1.0, 0.0, 0.0, 0.0]
        prim["attributes"]["JOINTS_0"] = H._append(g, blob, [tuple(v) for v in jts], "VEC4", 5123, 34962)
        prim["attributes"]["WEIGHTS_0"] = H._append(g, blob, [tuple(v) for v in wts], "VEC4", 5126, 34962)
        pos = [list(v) for v in R.accessor(g, bytes(blob), prim["attributes"]["POSITION"])]
        far = min(range(len(pos)), key=lambda i: pos[i][1])  # the lowest vertex: a foot, far from the hands
        pos[far][1] -= 0.05
        prim["attributes"]["POSITION"] = H._append(g, blob, [tuple(v) for v in pos], "VEC3", 5126, 34962,
                                                   minmax=True)
        bad = self.dir / "bad.glb"
        g2, b2, _ = H.P.clean(g, bytes(blob))
        bad.write_bytes(H.P.glb_bytes(g2, b2))
        res = H.check(GLB, bad)
        self.assertFalse(res["ok"])
        text = " ".join(res["fails"])
        self.assertIn("rotation keys changed", text)
        self.assertIn("translation keys changed", text)
        self.assertIn("weights on the Little chain", text)
        self.assertIn("body vertex away from the hands moved", text)


if __name__ == "__main__":
    unittest.main()
