"""The suit's rough build (art #439, Gate 2): the spec's [gate2] section, the splice's weight mapping and the rig
comparison (plain Python; the built GLBs are compared only when the raw build exists)."""

from __future__ import annotations

import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from runner import common  # noqa: E402
from runner.commands import _ragdoll as R  # noqa: E402
from runner.commands import _suit as S  # noqa: E402

SPEC = ROOT / "specs" / "suit_dims.toml"
PACKAGE = ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"


class SpliceMaterials(unittest.TestCase):
    def test_tint_comes_from_the_build(self) -> None:
        own = [{"name": "suit_tint", "pbrMetallicRoughness": {"baseColorFactor": [0.4, 0.012, 0.01, 1.0],
                                                              "roughnessFactor": 0.6}}]
        m = S.suit_materials(own)
        self.assertEqual(m["suit_tint"]["pbrMetallicRoughness"]["baseColorFactor"], [0.4, 0.012, 0.01, 1.0])
        self.assertEqual(m["suit_tint"]["pbrMetallicRoughness"]["roughnessFactor"], 0.6)
        self.assertEqual(m["suit_dark"], S.SUIT_MATERIALS["suit_dark"])
        self.assertEqual(S.SUIT_MATERIALS["suit_tint"]["pbrMetallicRoughness"]["roughnessFactor"], 0.55)  # not mutated

    def test_tint_falls_back_without_the_build_material(self) -> None:
        self.assertEqual(S.suit_materials([]), S.SUIT_MATERIALS)


class Gate2Section(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = tomllib.loads(SPEC.read_text(encoding="utf-8"))

    def test_parts_name_package_bones_and_suit_materials(self) -> None:
        g, _ = R.read_glb(PACKAGE)
        bones = {g["nodes"][j]["name"] for j in g["skins"][0]["joints"]}
        g2 = self.spec["gate2"]
        self.assertEqual(g2["materials"], list(S.SUIT_MATERIALS))
        for name, (kind, bone, mat) in g2["parts"].items():
            self.assertIn(kind, ("soft", "rigid"), name)
            self.assertEqual(bool(bone), kind == "rigid", name)
            if bone:
                self.assertIn(bone, bones, name)
            self.assertIn(mat, S.SUIT_MATERIALS, name)

    def test_limits_follow_the_behaviour_rules(self) -> None:
        g2 = self.spec["gate2"]
        self.assertEqual(g2["guard_out_max_cm"], 0.0)
        self.assertEqual(g2["self_hits_max"], 0)
        self.assertEqual(g2["joint_depth_max_cm"], 0.0)
        self.assertGreater(g2["joint_depth_cap_cm"], 3.0)
        self.assertNotIn("tassets", g2)
        self.assertGreater(g2["volumes"]["guard_clear_cm"], 0.0)
        self.assertLessEqual(g2["neck_gap_min_cm"], 0.1)


class Splice(unittest.TestCase):
    def test_weights_map_by_name_and_normalise(self) -> None:
        j, w = S.remap_weights([(0, 1, 2, 0)], [(0.5, 0.25, 0.25, 0.0)], [3, 7, 9])
        self.assertEqual(j, [(3, 7, 9, 0)])
        self.assertAlmostEqual(sum(w[0]), 1.0)
        j, w = S.remap_weights([(0, 0, 0, 0)], [(0.0, 0.0, 0.0, 0.0)], [3])
        self.assertEqual(w, [(1.0, 0.0, 0.0, 0.0)])

    def test_unknown_joint_refused(self) -> None:
        with self.assertRaises(ValueError):
            S.remap_weights([(1, 0, 0, 0)], [(1.0, 0.0, 0.0, 0.0)], [0, None])

    def test_package_has_the_same_rig_as_itself(self) -> None:
        r = S.same_rig(PACKAGE, PACKAGE)
        self.assertTrue(r["ok"], r["fails"])
        self.assertEqual(r["clips"], 18)

    def test_built_characters_keep_the_rig(self) -> None:
        build = common.raw_dir() / "439-suit" / "gate2" / "build"
        glbs = [build / f"suit_{h}.glb" for h in ("chameleon", "axolotl")]
        if not all(p.is_file() for p in glbs):
            self.skipTest("no raw suit build")
        for p in glbs:
            r = S.same_rig(PACKAGE, p)
            self.assertTrue(r["ok"], (p.name, r["fails"][:5]))

    def test_neck_skin_spliced_with_the_body_material(self) -> None:
        # step I: body A's own neck skin rides into both characters with the package's body material
        mesh = common.raw_dir() / "439-suit" / "gate2" / "buildJ2" / "suit_mesh.glb"
        if not mesh.is_file():
            self.skipTest("no raw step J suit build")
        g, _ = R.read_glb(PACKAGE)
        body_mat = g["materials"][g["meshes"][S.H.body_primitive(g)[0]]["primitives"][S.H.body_primitive(g)[1]]
                                  ["material"]]["name"]
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "suit_chameleon.glb"
            rep = S.splice(PACKAGE, mesh, dst, "chameleon")
            n = rep["primitives"].get("neck_skin", 0)
            self.assertGreater(n, 0)
            o, _ = R.read_glb(dst)
            hits = [p for m in o["meshes"] for p in m["primitives"]
                    if o["accessors"][p["attributes"]["POSITION"]]["count"] == n
                    and o["materials"][p["material"]]["name"] == body_mat]
            self.assertEqual(len(hits), 1)
            self.assertIn("JOINTS_0", hits[0]["attributes"])          # skinned, like the head it meets
            self.assertTrue(S.same_rig(PACKAGE, dst)["ok"])


if __name__ == "__main__":
    unittest.main()
