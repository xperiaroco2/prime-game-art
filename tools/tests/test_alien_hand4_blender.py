"""The four-digit hand's build on the chameleon package (art#431; tools/blender/alien_hand4.py, then
tools/runner/commands/_alien_hand4.py's splice and check): in headless Blender the design's hand replaces each old hand
past the forearm's cut, its ring zipped onto the body's, and the export has the four digits' joints; the spliced GLB
passes the check, stays within the character's triangle budget with the head and leaves no weight on the Little chain.
Skips without Blender or the package's GLB (Git LFS)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from runner import blender, common, pins
from runner.commands import _alien_hand4 as H

HAVE = bool((path := common.tool_path(pins.BLENDER_ENV, pins.BLENDER_DEFAULT)) and path.is_file())
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000
SPEC = common.ROOT / "specs" / "alien_hand_dims.toml"
CAP = 60_000  # the character's triangle cap (40k the target)


@unittest.skipUnless(HAVE and HAVE_GLB, "needs Blender and the chameleon package's GLB")
class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        blender.run_script("alien_hand4.py", ["--glb", str(GLB), "--spec", str(SPEC), "--body", "A", "--out", str(out),
                                              "--export"], timeout=900)
        cls.build = json.loads((out / "hand4.json").read_text(encoding="utf-8"))
        cls.report = H.splice(GLB, out / "hand4_mesh.glb", out / "hand4.json", out / "spliced.glb")
        cls.check = H.check(GLB, out / "spliced.glb")
        g, b = H.R.read_glb(out / "spliced.glb")
        cls.triangles = sum(g["accessors"][p["indices"]]["count"] // 3 for m in g["meshes"] for p in m["primitives"]
                            if "indices" in p)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_both_hands_are_grafted(self):
        for side in ("Left", "Right"):
            s = self.build["sides"][side]
            self.assertGreater(s["new_verts"], 1000, side)
            self.assertGreater(s["bridge_faces"], 30, side)
            self.assertLess(s["ring_gap_mm"], 3.0, side)
            # The package's hand length over the design's: 1.269 on version 7's hand. The committed package already
            # has the centred hand (sketch_1r), whose middle tip, rounded to 0.88 of its half width, ends about 3 mm
            # (1.2%) short of version 7's, so its k measures about 1.254.
            self.assertAlmostEqual(s["k"], 1.262, delta=0.012)

    def test_the_joints_move_and_the_check_passes(self):
        self.assertTrue(self.check["ok"], self.check["fails"])
        self.assertEqual(sorted(self.report["joints_moved"]), sorted(H.MOVED))
        for n, mm in self.report["joints_moved"].items():
            self.assertLess(mm, 80.0, n)  # onto the new hand, never off it
        self.assertEqual(self.report["body"]["weights_on_little"], 0)

    def test_within_the_budget(self):
        self.assertLess(self.triangles, CAP)


if __name__ == "__main__":
    unittest.main()
