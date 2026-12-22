"""The lobby pinball's playfield (art #412): its numbers (tools/blender/pinball_field_dims.toml) against the game's
table scene when the raw copy is there, and the shapes of pinball_field_geom.py against those numbers: one shape per
body and insert, nothing off the field or at the glass, every light and drop where the scene has it. Plain Python."""

from __future__ import annotations

import sys
import tomllib
import unittest

from runner import common

BLENDER = common.ROOT / "tools" / "blender"
sys.path.insert(0, str(BLENDER))
import pinball_field_contract as contract  # noqa: E402
import pinball_field_geom as geom  # noqa: E402

SCENE = common.raw_dir() / "412-pinball-field" / "ref" / "pinball_table.tscn"
KINDS = {"wall": 49, "gate": 2, "orbit": 2, "spinner": 1, "sling": 2, "lane": 3, "pop": 3, "dock": 1, "drop": 3, "flipper": 2}


class PinballField(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes = geom.nodes()

    def test_the_numbers_are_the_scenes(self):
        if not SCENE.is_file():
            self.skipTest("no raw copy of the game's scene")
        found = contract.differences(tomllib.loads(contract.DIMS.read_text(encoding="utf-8")),
                                     contract.parse(SCENE.read_text(encoding="utf-8")))
        self.assertEqual(found, [])

    def test_the_element_list(self):
        kinds = {}
        for b in geom.BOD.values():
            kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
        self.assertEqual(kinds, KINDS)
        self.assertEqual(len(geom.INS), 20)
        self.assertEqual(set(self.nodes), {*geom.BOD, *geom.INS, "Playfield"})      # the game refuses any other name

    def test_every_node_is_drawn_inside_the_field_and_under_the_glass(self):
        glass = geom.D["field"]["glass"][0]
        for name, shape in self.nodes.items():
            pts = [v for verts, _, _ in shape.solids for v in verts]
            self.assertTrue(pts, name)
            self.assertLessEqual(max(abs(p[0]) for p in pts), geom.HX + 1e-3, name)
            self.assertLessEqual(max(abs(p[2]) for p in pts), geom.HZ + 1e-3, name)
            self.assertLess(max(p[1] for p in pts), glass, name)

    def test_the_lights_and_the_drops_stand_at_their_places(self):
        for name in (*geom.INS, "Pop1", "Pop2", "Pop3", "Drop1", "Drop2", "Drop3"):
            row = geom.INS.get(name) or geom.BOD[name]
            pts = [v for verts, _, _ in self.nodes[name].solids for v in verts]
            for axis in (0, 2):
                mid = (min(p[axis] for p in pts) + max(p[axis] for p in pts)) / 2
                self.assertAlmostEqual(mid, row["at"][axis], delta=0.35, msg=name)


if __name__ == "__main__":
    unittest.main()
