"""`clothes-build`'s plain parts (tools/runner/commands/clothes_build.py, art #199 r12 I): the committed recipe of the
M8 dungarees loads, names every flag once, and fills its inputs and output folder in."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from runner.commands import clothes_build as C  # noqa: E402

RECIPE = ROOT / "recipes" / "dungarees_m8.toml"


class Recipe(unittest.TestCase):
    def setUp(self):
        self.recipe = C.load(RECIPE)

    def test_every_flag_once(self):
        for stage in C.STAGES:
            self.assertEqual(C.repeated(self.recipe[stage]["args"]), [], stage)

    def test_back_patch_and_pull_in_min_back(self):
        # art #199 r12 AB: the diamond patch's V seam is back, and the pull-in holds the back panel 0.5 mm off the top
        self.assertIn("--back-patch", C.flags(self.recipe["dress"]["args"]))
        den = self.recipe["denim"]["args"]
        self.assertEqual(den[den.index("--pull-in") + 1], "min_back=0.0005")

    def test_side_close_and_back_fill(self):
        # art #199 r12 AB (the director's follow-the-concept round): the bib joins the back under the arm, and the back
        # panel follows the concept's straight back line
        self.assertIn("--side-close", C.flags(self.recipe["dress"]["args"]))
        den = self.recipe["denim"]["args"]
        self.assertIn("--back-fill", C.flags(den))
        self.assertLess(den.index("--pull-in"), den.index("--back-fill"))
        # the zipped back slit relaxed and tucked under the band again
        self.assertIn("--zip-back", C.flags(den))
        self.assertGreater(float(den[den.index("--retuck") + 1]), 0)
        # the band's centre back (its slit welded, its pleat relaxed) and the back panel's flank edges, after the fill
        bx, rounds = den[den.index("--band-smooth") + 1].split(",")
        self.assertGreater(float(bx), 0)
        self.assertGreater(int(rounds), 0)
        self.assertLess(den.index("--back-fill"), den.index("--edge-relax"))
        xmin, xmax, _r = (float(x) for x in den[den.index("--edge-relax") + 1].split(","))
        self.assertLess(xmin, xmax)
        # the side close's grid relaxed (its fifth value)
        dress = self.recipe["dress"]["args"]
        self.assertEqual(len(dress[dress.index("--side-close") + 1].split(",")), 5)

    def test_lines_fill_inputs_and_out(self):
        lines = C.command_lines(self.recipe, Path("C:/o"), Path("C:/raw"))
        dress, den = lines["dress"], lines["denim"]
        self.assertEqual(dress[dress.index("--char") + 1], "C:/raw/clothes-m8/body/m8_v8/chameleon_char.blend")
        self.assertEqual(dress[dress.index("--fit") + 1], "C:/raw/clothes-m8/dress/r1/fit_v8/fit_base.blend")
        self.assertEqual(den[den.index("--undertuck") + 1], "0.06")
        # art #199 r12 AG: the shirt under the joins, the sleeve seam's weights, the legs' twill in the map's grid
        self.assertEqual(den[den.index("--top-under-back") + 1].split(",")[:2], ["1.05", "1.32"])
        self.assertIn("side:0.06", den[den.index("--follow-kinds") + 1].split(","))
        self.assertEqual(den[den.index("--top-smooth") + 1].split(",")[-1], "8")
        self.assertEqual(den[den.index("--twill-texels") + 1], "7")
        self.assertIn("--top-subdiv=-1.01,1.15,0.07,0.3,0.98,1.30", den)
        # the bib's strip under the band seated in front of the shirt on the band's weights
        self.assertEqual(len(den[den.index("--bib-seat") + 1].split(",")), 5)
        self.assertIn("--underlap", den)
        # art #199 r12 AH: the side panels' back rims under the back panel, its rims over them
        self.assertEqual(len(den[den.index("--back-lap") + 1].split(",")), 3)
        self.assertLess(den.index("--side-overlap"), den.index("--back-lap"))
        self.assertEqual(dress[dress.index("--out") + 1], "C:/o/dress")
        self.assertEqual(den[den.index("--blend") + 1], "C:/o/dress/chameleon_char.blend")
        self.assertEqual(den[den.index("--top-body") + 1], dress[dress.index("--char") + 1])
        self.assertFalse(any("{" in a for a in dress + den))

    def test_extras_appended_and_dress_from(self):
        lines = C.command_lines(self.recipe, Path("C:/o"), Path("C:/raw"), {"denim": "--panels ''"}, Path("C:/d"))
        den = lines["denim"]
        self.assertEqual(den[-2:], ["--panels", ""])
        self.assertEqual(den[den.index("--blend") + 1], "C:/d/dress/chameleon_char.blend")

    def test_repeated_finds_equals_form(self):
        self.assertEqual(C.repeated(["--a", "1", "--b=2", "--b", "3", "x"]), ["--b"])


if __name__ == "__main__":
    unittest.main()
