"""The suit's own volumes (art #439, Gate 2 step C): tools/blender/suit_loft.py's geometry in plain Python (skipped
where numpy is missing: the runner itself is standard library only)."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))

try:
    import numpy as np
    import suit_loft as L
except ImportError:  # pragma: no cover - numpy is Blender's, not the runner's
    np = None


@unittest.skipIf(np is None, "numpy is not installed")
class Sections(unittest.TestCase):
    def test_hull_drops_the_dent_between_two_bumps(self) -> None:
        # a section with two bumps in front and a dent between them (a pectoral pair): the hull bridges the dent
        p = np.array([[-10, 0], [-6, -4], [0, -2], [6, -4], [10, 0], [0, 8]], dtype=float)
        h = L.hull2(p)
        self.assertNotIn((0.0, -2.0), set(map(tuple, h)))
        self.assertEqual(L.concave_points(h), 0)

    def test_offset_and_radial_of_a_square(self) -> None:
        sq = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=float)
        r = L.radial(L.offset_hull(sq, 0.5, k=64), (0, 0), np.array([0.0, math.pi / 2]))
        self.assertAlmostEqual(r[0], 1.5, places=2)
        self.assertAlmostEqual(r[1], 1.5, places=2)

    def test_smooth_round_encloses(self) -> None:
        th = np.linspace(0, 2 * math.pi, 96, endpoint=False)
        r = 10 + np.where(np.abs(np.sin(th)) > 0.95, 1.0, 0.0)     # two narrow ridges
        s = L.smooth_round(r, 4)
        self.assertTrue(np.all(s >= r - 1e-9))

    def test_concave_envelope_bridges_a_waist(self) -> None:
        z = np.array([0, 10, 20, 30, 40], dtype=float)
        r = np.array([16, 13, 9, 13, 15], dtype=float)             # hips, waist, chest
        env = L.concave_envelope(z, r)
        self.assertTrue(np.all(env >= r))
        self.assertTrue(np.all(np.diff(env, 2) <= 1e-9))           # no inward dent along the axis
        self.assertAlmostEqual(env[2], 15.5)

    def test_harmonic_blends_across_a_band(self) -> None:
        # a strip of 11 rings of 4: the first ring all bone 0, the last all bone 1, the band between free
        n, k = 11, 4
        faces = [[i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j]
                 for i in range(n - 1) for j in range(k)]
        W = np.zeros((n * k, 2))
        W[:k, 0] = 1
        W[-k:, 1] = 1
        W[k:-k, 0] = 1                                              # a hard step to begin with
        free = np.zeros(n * k, dtype=bool)
        free[k:-k] = True
        out = L.harmonic(W, L.neighbours(n * k, faces), free, iters=2000)
        mid = out[5 * k:6 * k, 1]
        self.assertTrue(np.allclose(mid, 0.5, atol=0.02))
        self.assertTrue(np.all(np.diff(out[::k, 1]) >= -1e-9))       # monotone along the band

    def test_prune_keeps_four_normalised(self) -> None:
        W = np.array([[0.3, 0.25, 0.2, 0.15, 0.1]])
        P = L.prune(W)
        self.assertEqual(int((P > 0).sum()), 4)
        self.assertAlmostEqual(float(P.sum()), 1.0)

    def test_plane_cut_of_a_cube_edge_ring(self) -> None:
        co = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2]],
                      dtype=float)
        faces = [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
        p = L.plane_cut(co, L.edges_of(faces), 2, 0.5)
        self.assertEqual(len(p), 4)
        self.assertTrue(np.allclose(p[:, 2], 0.5))

    def test_gauss_z_flattens_a_short_bump(self) -> None:
        z = np.arange(0.0, 40.0, 2.0)
        r = np.full((len(z), 1), 10.0)
        r[10] = 13.0                                   # a 2 cm bump (a pectoral's profile)
        s = L.gauss_z(z, r, 4.0)
        self.assertLess(s[10, 0] - s[0, 0], 0.7)
        self.assertAlmostEqual(float(L.gauss_z(z, np.full((len(z), 1), 5.0), 4.0)[3, 0]), 5.0)

    def test_smooth_lift_is_broad_and_nearly_encloses(self) -> None:
        z = np.arange(0.0, 40.0, 2.0)
        need = np.full((len(z), 24), 10.0)
        need[9:12, 3:6] = 11.0
        R = L.smooth_lift(z, need.copy(), need, 4.0)
        self.assertLess(float((need - R).max()), 0.35)
        self.assertGreater(float(R[0, 4] - 10.0), -1e-6)
        self.assertLess(float(np.abs(np.diff(R[:, 4])).max()), 0.5)   # no step along the axis

    def test_monotone_width_never_grows_downward(self) -> None:
        w = L.monotone_width([15.0, 14.0, 14.5, 12.0, 13.0])
        self.assertEqual(w.tolist(), [15.0, 14.0, 14.0, 12.0, 12.0])


    def test_rim_profile_rounds_the_edge(self) -> None:
        t = L.rim_profile(np.array([0.0, 0.5, 1.0, 3.0]), 1.0, 2.0, 0.1)
        self.assertAlmostEqual(float(t[0]), 0.1)
        self.assertAlmostEqual(float(t[2]), 2.0)
        self.assertAlmostEqual(float(t[3]), 2.0)
        self.assertGreater(float(t[1]), 0.1 + 1.9 * 0.5)          # a round, not a chamfer

    def test_edge_spacing_is_denser_at_the_ends(self) -> None:
        s = L.edge_spacing(11)
        self.assertAlmostEqual(float(s[0]), -1.0)
        self.assertAlmostEqual(float(s[-1]), 1.0)
        self.assertLess(float(s[1] - s[0]), float(s[6] - s[5]))

    def test_ellipse_clamp_pulls_in_only_outside(self) -> None:
        p = np.array([[10.0, 0.0], [1.0, 1.0]])
        q = L.ellipse_clamp(p, (0.0, 0.0), 4.0, 2.0, 1.0)
        self.assertAlmostEqual(float(q[0, 0]), 4.0)
        self.assertEqual(q[1].tolist(), [1.0, 1.0])

    def test_round_into_runs_from_tube_to_belt(self) -> None:
        w = L.round_into(np.array([96.0, 98.0, 99.0, 100.0]), 100.0, 2.0)
        self.assertEqual(float(w[0]), 0.0)
        self.assertAlmostEqual(float(w[-1]), 1.0)
        self.assertLess(float(w[2]), 0.5)                         # vertical at the tube, flat at the belt

    def test_flare_rows_start_at_the_belt_flare_and_end_at_the_hem(self) -> None:
        t = np.linspace(0, 2 * math.pi, 16, endpoint=False)
        ring = np.stack([np.cos(t), np.sin(t)], 1)
        need = L.hull2(3.0 * ring)                                # a bulge in the middle row
        rows, give = L.flare_rows(2.0 * ring, 4.0 * ring, np.array([0.0, 0.5, 0.75, 1.0]), (0.0, 0.0),
                                  [None, need, None, None])
        r = np.hypot(rows[..., 0], rows[..., 1])
        self.assertTrue(np.allclose(r[0], 2.0))                   # the belt's ring
        self.assertTrue(np.allclose(r[1], 3.0))                   # pushed out to its need
        self.assertTrue(np.allclose(r[2], 3.5))                   # the blend, never narrower going down
        self.assertTrue(np.allclose(r[3], 4.0))                   # the hem itself
        self.assertEqual(give, 0.0)
        _, give = L.flare_rows(2.0 * ring, 2.5 * ring, np.array([0.0, 0.5, 1.0]), (0.0, 0.0), [None, need, None])
        self.assertAlmostEqual(give, 0.5, 5)                       # the hem gives way to a wider row above it

    def test_superellipse_radial_axes_and_fullness(self) -> None:
        th = np.array([0.0, -math.pi / 2, math.pi / 2, -math.pi / 4])
        r = L.superellipse_radial(th, 16.0, 15.0, 10.0, 2.6)
        self.assertAlmostEqual(float(r[0]), 10.0)                 # the half-width across
        self.assertAlmostEqual(float(r[1]), 16.0)                 # the toe (-y)
        self.assertAlmostEqual(float(r[2]), 15.0)                 # the heel (+y)
        e = L.superellipse_radial(th[3:], 16.0, 15.0, 10.0, 2.0)
        self.assertGreater(float(r[3]), float(e[0]))              # fuller than the ellipse at the toe's corner

    def test_boot_reach_tall_toe_box_and_instep(self) -> None:
        z = np.array([0.0, 2.9, 4.5, 6.0, 8.5, 11.0, 15.0])
        f, b = L.boot_reach(z, -20.0, 12.0, -5.0, 5.0, 6.0, 3.0, 11.0, 3.0)
        self.assertEqual(float(f[0]), -20.0)                      # full reach at the sole ...
        self.assertEqual(float(f[1]), -20.0)                      # ... up to the box less its nose
        self.assertTrue(-20.0 < float(f[2]) < -17.0)              # the nose rounds
        self.assertAlmostEqual(float(f[3]), -17.0)                # the box's top
        self.assertTrue(-17.0 < float(f[4]) < -5.0)               # the instep rises ...
        self.assertAlmostEqual(float(f[5]), -5.0)                 # ... to the shaft at the vamp
        self.assertAlmostEqual(float(f[6]), -5.0)
        self.assertTrue(np.all(np.diff(f) >= -1e-9))              # never reaches further forward going up
        self.assertEqual(float(b[0]), 12.0)                       # the heel held ...
        self.assertAlmostEqual(float(b[6]), 5.0)                  # ... then the shaft's back

    def test_boot_section_clips_and_joins_the_shaft(self) -> None:
        t = np.linspace(-math.pi, math.pi, 64, endpoint=False)
        fp = np.stack([8 * np.cos(t), 16 * np.sin(t)], 1)
        shaft = np.stack([5 * np.cos(t), 5 + 5 * np.sin(t)], 1)
        sec = L.boot_section(fp, shaft, -6.0, 10.0, 0.0, 0.5)
        self.assertAlmostEqual(float(sec[:, 1].min()), -6.0)      # clipped at the front
        self.assertAlmostEqual(float(sec[:, 1].max()), 10.0)      # the shaft's back
        self.assertAlmostEqual(float(np.abs(sec[:, 0]).max()), 5.0, 5)   # drawn in to the shaft's width
        self.assertEqual(L.concave_points(sec), 0)


if __name__ == "__main__":
    unittest.main()
