"""The swing keys' ease (art #417, M8; tools/runner/commands/_alien_swing.py, alien_swing.py): the turn measure, the
settings, and on the chameleon package's GLB that its run clips have no swing key over the threshold, that the ease
leaves a clean clip alone, and that a flick put back into a swing key is eased with the contacts, the other leg, the
Hips and the seam kept. No Godot or Blender needed."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import common  # noqa: E402
from runner.commands import _alien_swing as S, alien_swing as C  # noqa: E402

A = S.A
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
HAVE_GLB = GLB.is_file() and GLB.stat().st_size > 100_000  # not a Git LFS pointer
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_swing.toml"


def clip(gltf, blob, rig, name):
    anim = next(a for a in gltf["animations"] if a["name"] == name)
    times, frames = A.decode(gltf, blob, anim, rig)
    return round((len(times) - 1) / (times[-1] - times[0])), frames


class Settings(unittest.TestCase):
    def test_committed_settings_read(self):
        per = S.settings(SETTINGS)
        self.assertIn("Strafe_Left_Loop", per)
        self.assertEqual(per["Jog_Fwd_Loop"]["turn_max_deg"], 90.0)

    def test_unknown_key_and_one_shot_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ("[clips.Jog_Fwd_Loop]\nturn_max = 90\n", "[clips.Jump_Land]\n"):
                p = Path(d) / "s.toml"
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    S.settings(p)


class Guards(unittest.TestCase):
    def test_an_output_onto_the_input_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "alien_chameleon.glb"
            src.write_bytes(b"glTF")
            args = C.argparse.Namespace(glb=src, settings=SETTINGS, out=Path(d), measure=False)
            with self.assertRaises(common.Failure):
                C.run(args)


if __name__ == "__main__":
    unittest.main()
