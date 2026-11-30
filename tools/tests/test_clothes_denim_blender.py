"""The code-made denim (tools/blender/clothes_denim_tex.py, art #199 r4) in headless Blender's numpy: the noise is
smooth and repeatable, the twill's lines run at its pitch, the denim's median is its base colour, the edge chains
walk open and closed edges, the stitching's rows and dashes land where asked, and the outseam's arc distance.

This file is also the Blender side of the test: run inside Blender it writes its numbers to <out>/denim.json, which
the unittest reads. Skipped when Blender is missing."""

from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

IN_BLENDER = "bpy" in sys.modules

if IN_BLENDER:
    import numpy as np

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
    import clothes_denim_tex as D

    def blender_side(out: Path) -> None:
        r = {}
        rng = np.random.default_rng(1)
        p = rng.uniform(-0.2, 0.2, (4000, 3))
        n1, n2 = D.value_noise(p, 0.05, 3), D.value_noise(p, 0.05, 3)
        r["noise_same"] = bool(np.array_equal(n1, n2))
        r["noise_range"] = [float(n1.min()), float(n1.max())]
        q = p + 1e-5
        r["noise_smooth"] = float(np.abs(D.value_noise(q, 0.05, 3) - n1).max())
        d = np.array(D.TWILL_DIR) / np.linalg.norm(D.TWILL_DIR)
        line = np.outer(np.arange(0, 5) * 0.003, d)
        r["twill_on_lines"] = D.twill(line, 0.003).round(6).tolist()
        r["twill_between"] = float(D.twill(line[:1] + d * 0.0015, 0.003)[0])
        base = (0.157, 0.192, 0.259)
        col = D.denim(p, base, (0.62, 0.66, 0.72), 0.003)
        r["denim_median_srgb"] = D.to_srgb(np.median(col, axis=0)).round(4).tolist()
        r["denim_spread"] = float(D.to_srgb(col)[:, 2].std())
        r["chains_open"] = D.chains([(0, 1), (1, 2), (2, 3)])
        r["chains_loop"] = D.chains([(0, 1), (1, 2), (2, 0)])
        pts, s = D.sample_chain(np.array([[0, 0, 0], [0.01, 0, 0], [0.01, 0.01, 0]], float), 0.001)
        r["sample"] = [len(pts), round(float(s[-1]), 6), pts[15].round(6).tolist()]
        dd = np.array([0.0045, 0.0045, 0.0045, 0.0010, 0.0045])
        ss = np.array([0.0016, 0.0040, 0.0066, 0.0016, 0.0050 + 0.0016])
        r["stitch"] = D.stitch(dd, ss, [0.0045], 0.0014, 0.0032, 0.0018, 0.0006).round(4).tolist()
        cen = np.array([[0.0, -0.1, 0.0], [1.0, -0.1, 0.0]])
        pp = np.array([[-0.15, 0.0, 0.5], [-0.1, 0.05, 0.5], [-0.1, -0.05, 0.5]])
        a, rr = D.around_leg(pp, cen)
        r["around"] = [a.round(5).tolist(), rr.round(5).tolist()]
        r["stretch"] = D.to_srgb(D.stretch_to(D.to_linear([0.2, 0.2, 0.2]), [0.4, 0.4, 0.4], [0.2, 0.3, 0.4])).round(4).tolist()
        (out / "denim.json").write_text(json.dumps(r), encoding="utf-8")

    blender_side(Path(sys.argv[sys.argv.index("--") + 1]))

else:
    from runner import blender, common, pins

    OUT = common.OUT / "tests" / "clothes_denim"
    HAVE_BLENDER = bool((path := common.tool_path(pins.BLENDER_ENV, pins.BLENDER_DEFAULT)) and path.is_file())

    @unittest.skipUnless(HAVE_BLENDER, "needs Blender")
    class ClothesDenimBlenderTest(unittest.TestCase):
        r: dict = {}

        @classmethod
        def setUpClass(cls) -> None:
            shutil.rmtree(OUT, ignore_errors=True)
            OUT.mkdir(parents=True)
            blender.run_script(Path(__file__).resolve(), [str(OUT)], timeout=300)
            cls.r = json.loads((OUT / "denim.json").read_text(encoding="utf-8"))

        def test_noise(self) -> None:
            self.assertTrue(self.r["noise_same"])
            lo, hi = self.r["noise_range"]
            self.assertGreaterEqual(lo, 0.0)
            self.assertLessEqual(hi, 1.0)
            self.assertLess(self.r["noise_smooth"], 0.01)  # continuous: no jump at a lattice cell, no texel seam

        def test_twill(self) -> None:
            for v in self.r["twill_on_lines"]:
                self.assertAlmostEqual(v, 1.0, places=4)
            self.assertAlmostEqual(self.r["twill_between"], 0.0, places=4)

        def test_denim_median_is_the_base(self) -> None:
            for got, want in zip(self.r["denim_median_srgb"], (0.157, 0.192, 0.259)):
                self.assertAlmostEqual(got, want, delta=0.002)
            self.assertGreater(self.r["denim_spread"], 0.005)  # a weave, not a flat fill

        def test_chains(self) -> None:
            self.assertEqual(self.r["chains_open"], [[0, 1, 2, 3]])
            self.assertEqual(len(self.r["chains_loop"]), 1)
            loop = self.r["chains_loop"][0]
            self.assertEqual(loop[0], loop[-1])
            self.assertEqual(len(loop), 4)

        def test_sample_chain(self) -> None:
            n, length, p15 = self.r["sample"]
            self.assertEqual(n, 21)
            self.assertAlmostEqual(length, 0.02, places=6)
            self.assertEqual(p15, [0.01, 0.005, 0.0])

        def test_stitch(self) -> None:
            on, gap, second, off_row, next_dash = self.r["stitch"]
            self.assertEqual(on, 1.0)  # on the row, inside a dash
            self.assertEqual(gap, 0.0)  # on the row, in the gap between dashes
            self.assertEqual(second, 1.0)
            self.assertEqual(off_row, 0.0)  # 3.5 mm off the row
            self.assertEqual(next_dash, 1.0)

        def test_around_leg(self) -> None:
            a, r = self.r["around"]
            self.assertAlmostEqual(a[0], 0.0, places=5)  # the outermost side is the outseam
            self.assertGreater(a[1], 0.0)  # toward the back
            self.assertLess(a[2], 0.0)  # toward the front
            self.assertAlmostEqual(r[0], 0.05, places=5)

        def test_stretch(self) -> None:
            self.assertAlmostEqual(self.r["stretch"][0], 0.0879, delta=0.002)  # 0.2 * 0.2 / 0.4 in linear


if __name__ == "__main__" and not IN_BLENDER:
    unittest.main()
