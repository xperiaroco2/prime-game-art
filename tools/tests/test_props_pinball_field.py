"""The lobby pinball's playfield (art #412): its numbers (tools/blender/pinball_field_dims.toml) against the game's
table scene when the raw copy is there, and the shapes of pinball_field_geom.py against those numbers: one shape per
body and insert, nothing off the field or at the glass, every light and drop where the scene has it. Plain Python."""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from runner import common, pins

BLENDER = common.ROOT / "tools" / "blender"
sys.path.insert(0, str(BLENDER))
import pinball_field_contract as contract  # noqa: E402
import pinball_field_geom as geom  # noqa: E402
import pinball_field_run as run  # noqa: E402

SCENE = common.raw_dir() / "412-pinball-field" / "ref" / "pinball_table.tscn"
KINDS = {"wall": 49, "gate": 2, "orbit": 2, "spinner": 1, "sling": 2, "lane": 3, "pop": 3, "dock": 1, "drop": 3, "flipper": 2}


class PinballField(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes = geom.nodes()

    def test_the_numbers_are_the_scenes(self):
        if not SCENE.is_file():
            self.skipTest("no raw copy of the game's scene")
        text = SCENE.read_text(encoding="utf-8")
        dims = tomllib.loads(contract.DIMS.read_text(encoding="utf-8"))
        self.assertEqual(contract.strange(text) + contract.differences(dims, contract.parse(text)), [])

    def test_a_changed_scene_is_seen(self):
        node = '[node name="%s" type="%s" parent="%s"]\n%s\n'
        moved = "transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0.05, 0, 0)"
        turned = "transform = Transform3D(0, 0, 1, 0, 1, 0, -1, 0, 0, 0, 0, 0)"
        for what, text in {"a moved parent": node % ("Inserts", "Node3D", ".", moved),
                           "a turned shape": node % ("Shape", "CollisionShape3D", "Pop1", turned),
                           "a shape switched off": node % ("Shape", "CollisionShape3D", "Pop1", "disabled = true"),
                           "an unknown node": node % ("Ramp", "Area3D", ".", ""),
                           "an instance": '[node name="Ramp" parent="." instance=ExtResource("1_a")]\n'}.items():
            self.assertEqual(len(contract.strange(text)), 1, what)
        contract.parse('[node name="Ramp" parent="." instance=ExtResource("1_a")]\n')       # reads past it, so strange() can name it
        for text in (node % ("Shape", "CollisionShape3D", "Pop1", moved), node % ("Inserts", "Node3D", ".", "")):
            self.assertEqual(contract.strange(text), [])

    def test_a_changed_body_is_seen(self):
        node = '[node name="%s" type="%s" parent="%s"]\ntransform = Transform3D(%s, 0.1, 0.02, 0.2)\n'
        shape = '[node name="%s" type="CollisionShape3D" parent="Pop1"]\n'
        same, once = "1, 0, 0, 0, 1, 0, 0, 0, 1", shape % "Shape"
        turned = "0.8, 0, 0.6, 0, 1, 0, -0.6, 0, 0.8"                                # about y: the art knows it
        self.assertEqual(contract.strange(node % ("Pop1", "StaticBody3D", ".", turned) + once), [])
        for what, text in {"tilted": node % ("Pop1", "StaticBody3D", ".", "1, 0, 0, 0, 0.8, -0.6, 0, 0.6, 0.8") + once,
                           "scaled": node % ("Pop1", "StaticBody3D", ".", "2, 0, 0, 0, 2, 0, 0, 0, 2") + once,
                           "mirrored": node % ("Pop1", "StaticBody3D", ".", "1, 0, 0, 0, 1, 0, 0, 0, -1") + once,
                           "with a second shape": node % ("Pop1", "StaticBody3D", ".", same) + shape % "More" + once,
                           "with no shape": node % ("Pop1", "StaticBody3D", ".", same),
                           "inside another": node % ("Pop1", "StaticBody3D", "Dock", same) + once,
                           "a turned insert": node % ("InsertLane1", "Marker3D", ".", turned)}.items():
            self.assertEqual(len(contract.strange(text)), 1, what)

    def test_the_package_check_sees_a_mesh_off_its_body(self):
        exe = os.environ.get(pins.GODOT_ENV, "")
        copies = sorted((common.raw_dir() / "412-pinball-field" / "pkg").glob("*/ready"), key=lambda p: p.stat().st_mtime)
        glb = common.ROOT / "assets" / "prop" / "pinball_field" / "export" / "pinball_table.glb"
        if not copies or not Path(exe).is_file() or glb.stat().st_size < 10_000:
            self.skipTest("no Godot, no scratch copy of the game's scripts, or the GLB is an LFS pointer")
        data = glb.read_bytes()
        size = struct.unpack("<I", data[12:16])[0]
        gltf = json.loads(data[20:20 + size])
        for n in gltf["nodes"]:
            if n["name"] == "Pop1":
                n["translation"][1] += 0.01
            if n["name"] == "Pop2":
                n["rotation"] = [math.sin(0.1), 0, 0, math.cos(0.1)]                 # tilted toward the player
            if n["name"] == "Pop3":
                n["scale"] = [1.05, 1.05, 1.05]
        text = json.dumps(gltf).encode()
        text += b" " * (-len(text) % 4)
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.glb"
            bad.write_bytes(data[:8] + struct.pack("<III", 20 + len(text) + len(data) - 20 - size, len(text), 0x4E4F534A) + text
                            + data[20 + size:])
            found = {g: run.dressed(g, copies[-1].parent)[0]["problems"] for g in (glb, bad)}
        self.assertEqual(found[glb], [])
        self.assertEqual(found[bad], ["Pop1 stands 10.0 mm from its body", "Pop2 is turned, tilted or scaled off its body",
                                      "Pop3 is turned, tilted or scaled off its body"])

    def test_the_lane_wall_is_drawn_low_beside_its_whole_collision(self):
        verts = [v for vs, _, _ in self.nodes["ShooterWall"].solids for v in vs]
        box = geom.BOD["ShooterWall"]
        self.assertAlmostEqual(max(v[1] for v in verts), geom.D["rail"]["bar_y"][1] + 0.1 - 3.0, delta=0.15)    # 3 cm under the rails
        self.assertEqual(box["box"][1], 4)                                       # the scene's body stays as tall as the others
        self.assertLessEqual(max(abs(v[0] - box["at"][0]) for v in verts), box["box"][2] / 2 + geom.D["tolerance"]["reach"] + 1e-6)
        self.assertGreaterEqual(min(v[1] for v in verts), 0.0)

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
