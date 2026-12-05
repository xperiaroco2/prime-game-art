"""art #199 D1/D2 (the engineer's option (a), 2026-12-05): garment_spec_probe.py --clip dumps a build in a clip's
first frame (the stand) instead of its rest, and records the pose; Gate 2's [gate2] stand rows are measured on that
dump. Checked on a synthetic one-bone character (tools/blender/garment_spec_probe_check.py). Skips without Blender."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from runner import blender, common, pins

HAVE = bool((path := common.tool_path(pins.BLENDER_ENV, pins.BLENDER_DEFAULT)) and path.is_file())


@unittest.skipUnless(HAVE, "needs Blender")
class ProbeClipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.TemporaryDirectory()
        t = Path(cls.td.name)
        blend = t / "char.blend"
        blender.run_script("garment_spec_probe_check.py", ["--out", str(blend)], timeout=300)
        cls.dumps = {}
        for name, extra in (("rest", []), ("idle", ["--clip", "Idle_Loop"]), ("walk", ["--clip", "Walk"]),
                            ("aim", ["--clip", "Idle_Loop", "--aim", "Hips=150"])):
            out = t / f"{name}.json"
            blender.run_script("garment_spec_probe.py", ["--blend", str(blend), "--out", str(out), *extra],
                               timeout=300)
            cls.dumps[name] = json.loads(out.read_text(encoding="utf-8"))
        try:
            blender.run_script("garment_spec_probe.py", ["--blend", str(blend), "--out", str(t / "x.json"),
                                                         "--clip", "Sprint_Fwd"], timeout=300)
            cls.missing = None
        except common.Failure as e:
            cls.missing = str(e)
        try:
            blender.run_script("garment_spec_probe.py", ["--blend", str(blend), "--out", str(t / "y.json"),
                                                         "--aim", "Hips=10"], timeout=300)
            cls.aim_alone = None
        except common.Failure as e:
            cls.aim_alone = str(e)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def low_z(self, name):
        m = next(m for m in self.dumps[name]["meshes"] if m["name"] == "Body")
        return min(v[2] for v in m["vertices"])

    def test_rest_is_unposed_and_has_no_pose(self):
        self.assertAlmostEqual(self.low_z("rest"), 0.99, places=3)
        self.assertNotIn("pose", self.dumps["rest"])

    def test_clip_first_frame_and_pose_recorded(self):
        self.assertAlmostEqual(self.low_z("idle"), 1.09, places=3)   # Idle_Loop lifts 10 cm at its first frame
        self.assertEqual(self.dumps["idle"]["pose"], "Idle_Loop frame 5")
        self.assertAlmostEqual(self.low_z("walk"), 1.29, places=3)   # matched without the _Loop suffix
        self.assertEqual(self.dumps["walk"]["pose"], "Walk_Loop frame 5")

    def test_posed_bones(self):
        self.assertAlmostEqual(self.dumps["idle"]["bones"]["Hips"]["head"][2], 1.0, places=3)
        self.assertAlmostEqual(self.dumps["rest"]["bones"]["Hips"]["head"][2], 0.9, places=3)

    def test_aim_turns_the_bone_in_the_side_plane(self):
        # art #199 r12 AB: the Hips bone (pointing up) turned to 150 deg from straight down, towards her front (-y),
        # about its head (Idle's first frame: z 1.0); the cube 10 cm up the bone follows
        d = self.dumps["aim"]
        self.assertEqual(d["pose"], "Idle_Loop frame 5 aim Hips=150")
        h, t = d["bones"]["Hips"]["head"], d["bones"]["Hips"]["tail"]
        self.assertAlmostEqual(h[2], 1.0, places=3)
        self.assertAlmostEqual(t[1] - h[1], -0.1, places=3)
        self.assertAlmostEqual(t[2] - h[2], 0.1732, places=3)
        m = next(m for m in d["meshes"] if m["name"] == "Body")
        self.assertAlmostEqual(sum(v[1] for v in m["vertices"]) / 8, -0.05, places=3)
        self.assertAlmostEqual(sum(v[2] for v in m["vertices"]) / 8, 1.0866, places=3)
        self.assertIsNotNone(self.aim_alone)
        self.assertIn("--aim needs --clip", self.aim_alone)

    def test_unknown_clip_refused(self):
        self.assertIsNotNone(self.missing)
        self.assertIn("Sprint_Fwd", self.missing)


if __name__ == "__main__":
    unittest.main()
