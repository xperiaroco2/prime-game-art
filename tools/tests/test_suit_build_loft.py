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


if __name__ == "__main__":
    unittest.main()
