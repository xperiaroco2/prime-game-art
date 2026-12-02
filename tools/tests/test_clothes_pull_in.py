"""The pull-in pass's plain maths (tools/blender/clothes_stiff_geom.py, art #199 r12 step A4): the bib and the back
panel brought in to the spec's standoff from the body as whole plates (the Blender side: clothes_denim.pull_in)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import clothes_stiff_geom as S  # noqa: E402

# the maths tests' own numbers (the r12a4 defaults), so a change of the M8's defaults does not move them
CFG = dict(S.PULL_IN, bust=0.004, top=0.006, back=0.005, z1=1.075, min=0.002, min_back=float("nan"), rounds=12)


def chain(n: int) -> list[list[int]]:
    return [[j for j in (i - 1, i + 1) if 0 <= j < n] for i in range(n)]


class Target(unittest.TestCase):
    def test_front_rises_from_bust_to_top(self):
        self.assertAlmostEqual(S.pull_target(1.0, False, CFG), 0.009)
        self.assertAlmostEqual(S.pull_target(CFG["z_bust"], False, CFG), 0.009)
        self.assertAlmostEqual(S.pull_target(1.30, False, CFG), 0.011)
        mid = (CFG["z_bust"] + CFG["z_top"]) / 2
        self.assertAlmostEqual(S.pull_target(mid, False, CFG), 0.010)

    def test_back_is_flat(self):
        self.assertAlmostEqual(S.pull_target(1.1, True, CFG), 0.010)
        self.assertAlmostEqual(S.pull_target(1.25, True, CFG), 0.010)


class Amounts(unittest.TestCase):
    def test_uniform_standoff_moves_the_plate_whole(self):
        # r12a3: the bib 25 mm off the skin everywhere; it comes in by the same amount at every vertex
        n = 9
        a = S.pull_amounts([0.034] * n, [0.009] * n, [1.0] * n, [1.0] * n, chain(n), 12)
        for x in a:
            self.assertAlmostEqual(x, 0.025)

    def test_only_pulls_in(self):
        a = S.pull_amounts([0.005, 0.006], [0.009, 0.009], [1.0, 1.0], [1.0, 1.0], chain(2), 4)
        self.assertEqual(a, [0.0, 0.0])

    def test_pinned_hinge_stays_and_the_rest_ramps(self):
        n = 6
        a = S.pull_amounts([0.03] * n, [0.01] * n, [1.0] * n, [0.0] + [1.0] * (n - 1), chain(n), 30)
        self.assertEqual(a[0], 0.0)
        self.assertTrue(all(a[i] <= a[i + 1] + 1e-12 for i in range(n - 1)))
        self.assertAlmostEqual(a[-1], 0.02)  # the pinned row does not drain the plate's pull

    def test_a_bump_under_the_plate_does_not_dent_it(self):
        # one vertex's skin 10 mm nearer (a bump): smoothed, its neighbours share it; the dent is far less than 10 mm
        n = 11
        gap = [0.03] * n
        gap[5] = 0.04
        a = S.pull_amounts(gap, [0.01] * n, [1.0] * n, [1.0] * n, chain(n), 12)
        self.assertLess(a[5] - a[0], 0.004)
        self.assertGreater(a[5], a[4])

    def test_held_off_the_top(self):
        a = S.pull_amounts([0.03, 0.03], [0.01, 0.01], [0.012, 0.5], [1.0, 1.0], chain(2), 0)
        self.assertAlmostEqual(a[0], 0.012)
        self.assertAlmostEqual(a[1], 0.02)


class Carry(unittest.TestCase):
    def test_weight(self):
        self.assertEqual(S.carry_weight(0.005, 0.012, 0.045), 1.0)
        self.assertEqual(S.carry_weight(0.05, 0.012, 0.045), 0.0)
        w = S.carry_weight(0.0285, 0.012, 0.045)
        self.assertAlmostEqual(w, 0.5)
        self.assertEqual(S.carry_weight(0.01, 0.02, 0.02), 1.0)



class SideScaleTest(unittest.TestCase):
    def test_flank_fades_back_stays(self):
        # r12 P: facing the back the pull stays, on the flank (ny near 0) it fades; k 0 is off
        self.assertEqual(S.side_scale(1.0, 2.0), 1.0)
        self.assertAlmostEqual(S.side_scale(-0.5, 2.0), 0.25)
        self.assertAlmostEqual(S.side_scale(0.05, 2.0), 0.0025)
        self.assertEqual(S.side_scale(0.0, 0.0), 1.0)
        self.assertEqual(S.PULL_IN["side_k"], 2.0)   # r12 P: the M8 recipe runs --pull-in on its defaults
        # r12 Q: the ramp (side_lo, side_hi) replaces the power: the back's curved middle keeps its whole pull
        self.assertEqual(S.side_scale(0.9, 2.0, 0.3, 0.7), 1.0)
        self.assertEqual(S.side_scale(-0.2, 2.0, 0.3, 0.7), 0.0)
        self.assertAlmostEqual(S.side_scale(0.5, 2.0, 0.3, 0.7), 0.5)
        self.assertAlmostEqual(S.side_scale(0.9, 2.0, 0.0, 0.0), 0.81)    # hi <= lo: the power
        self.assertEqual((S.PULL_IN["side_lo"], S.PULL_IN["side_hi"]), (0.3, 0.7))   # r12 Q: the recipe's

if __name__ == "__main__":
    unittest.main()


class Direction(unittest.TestCase):
    def test_default_moves_along_y_towards_the_body(self):
        self.assertEqual(CFG["axis"], 1)
        self.assertEqual(S.pull_dir((0.0, -1.0, 0.0), 1), (0.0, 1.0, 0.0))    # the bib (front, -y): in is +y
        self.assertEqual(S.pull_dir((0.0, 1.0, 0.0), 1), (0.0, -1.0, 0.0))    # the back panel: in is -y

    def test_a_flank_vertex_keeps_its_x(self):
        d = S.pull_dir((0.8, -0.6, 0.0), 1)
        self.assertEqual(d[0], 0.0)
        self.assertEqual(d[2], 0.0)
        self.assertEqual(d[1], 1.0)

    def test_no_y_part_stays(self):
        self.assertEqual(S.pull_dir((1.0, 0.0, 0.0), 1), (0.0, 0.0, 0.0))

    def test_axis_0_is_the_normal(self):
        self.assertEqual(S.pull_dir((0.6, -0.8, 0.0), 0), (-0.6, 0.8, -0.0))


class RampTest(unittest.TestCase):
    """The bib's own fade-in ramp (art #199 r12 I): under the band's top for the bib, the shared one for the back."""

    def test_bib_ramp_under_the_band(self):
        z0, z1 = S.pull_ramp(S.PULL_IN, False)
        self.assertLess(z1, 1.053 + 0.003)   # the band's top (--waist-z 1.053): the shear stays hidden under it
        self.assertEqual(S.pull_ramp(S.PULL_IN, True), (S.PULL_IN["z0"], S.PULL_IN["z1"]))

    def test_nan_falls_back(self):
        cfg = dict(S.PULL_IN, z0_bib=float("nan"))
        self.assertEqual(S.pull_ramp(cfg, False), (cfg["z0"], cfg["z1"]))
