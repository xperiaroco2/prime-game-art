"""The suit's Meshy rigid parts (art #439, Gate 2 step K, route A): tools/blender/suit_rigid_fit.py's orientation,
box fit, boot shaft and glow band in plain Python (skipped where numpy is missing: the runner itself is standard
library only)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "blender"))

try:
    import numpy as np
    import suit_rigid_fit as RF
except ImportError:  # pragma: no cover - numpy is Blender's, not the runner's
    np = None


def ring(r_bottom: float, r_top: float, h: float, n: int = 24, rows: int = 5):
    """A lathed open band: rows of n points from z 0 (radius r_bottom) to h (r_top), and its quads as triangles."""
    V, F = [], []
    for j in range(rows):
        t = j / (rows - 1)
        r = r_bottom + (r_top - r_bottom) * t
        for i in range(n):
            a = 2 * np.pi * i / n
            V.append((r * np.cos(a), r * np.sin(a), h * t))
    for j in range(rows - 1):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            F += [[a, b, b + n], [a, b + n, a + n]]
    return np.array(V), F


@unittest.skipIf(np is None, "numpy is not installed")
class Orient(unittest.TestCase):
    def test_ring_lying_on_its_side_stands_up_with_the_skirt_down(self) -> None:
        V, F = ring(10.0, 8.0, 4.0)                    # wider at z 0: the skirt
        side = np.stack([V[:, 2], V[:, 1], -V[:, 0]], 1)   # turned so its axis is x, the skirt at +x
        W = RF.orient("ring", side, F)
        ext = W.max(0) - W.min(0)
        self.assertEqual(int(np.argmin(ext)), 2)
        z, r = W[:, 2], np.hypot(W[:, 0], W[:, 1])
        self.assertGreater(r[z < z.min() + 0.5].mean(), r[z > z.max() - 0.5].mean())

    def test_cuff_axis_along_the_arm(self) -> None:
        V, F = ring(5.0, 5.0, 2.0)
        W = RF.orient("cuff", V, F)
        self.assertEqual(int(np.argmin(W.max(0) - W.min(0))), 0)

    def test_boot_toe_to_the_front(self) -> None:
        # a sole 30 long in x with a shaft standing at its +x end: the toe must end at -y, the shaft at +y
        sole = np.array([[x, y, z] for x in (-15, 15) for y in (-5, 5) for z in (0, 6)], float)
        shaft = np.array([[x, y, z] for x in (6, 15) for y in (-4, 4) for z in (6, 20)], float)
        W = RF.orient("boot", np.vstack([sole, shaft]))
        top = W[W[:, 2] > W[:, 2].max() - 2]
        self.assertGreater(W.max(0)[1] - W.min(0)[1], W.max(0)[0] - W.min(0)[0])
        self.assertGreater(top[:, 1].mean(), 0)

    def test_kneepad_dome_to_the_front(self) -> None:
        # a curved shell: its apex in the middle at +y, its edges back at -y; the dome must face -y
        P = np.array([[x, 2.0 - 0.05 * x * x, z] for x in np.linspace(-6, 6, 13) for z in np.linspace(-7, 7, 15)])
        W = RF.orient("kneepad", P)
        apex = W[np.argmin(W[:, 1])]
        self.assertLess(abs(apex[0]), 1.5)


@unittest.skipIf(np is None, "numpy is not installed")
class Fit(unittest.TestCase):
    def test_box_fit_lands_on_the_target_box(self) -> None:
        V, _ = ring(3.0, 3.0, 1.0)
        W = RF.fit_box(V - (V.min(0) + V.max(0)) / 2, [-12, -6, 138], [12, 18, 143])
        np.testing.assert_allclose(W.min(0), [-12, -6, 138], atol=1e-9)
        np.testing.assert_allclose(W.max(0), [12, 18, 143], atol=1e-9)

    def test_shaft_moves_to_the_target_shaft_and_the_sole_stays(self) -> None:
        sole = np.array([[x, y, z] for x in (-5, 5) for y in (-15, 15) for z in (0, 4)], float)
        shaft = np.array([[x, y, z] for x in (-3, 3) for y in (6, 12) for z in (8, 20)], float)
        T = np.array([[x, y, z] for x in (-4, 4) for y in (2, 10) for z in (0, 20)], float)
        V = np.vstack([sole, shaft])
        W, rep = RF.fit_shaft(V, T, 0.35, 0.75, 0.85)
        np.testing.assert_allclose(W[:8], sole)                       # the sole below z_from does not move
        top = W[W[:, 2] >= 20]
        np.testing.assert_allclose([top[:, 0].min(), top[:, 0].max(), top[:, 1].min(), top[:, 1].max()],
                                   [-4, 4, 2, 10], atol=1e-9)
        self.assertEqual(rep["centre_move_cm"], [0.0, -3.0])

    def test_glow_band_takes_only_the_outer_faces_in_the_band(self) -> None:
        V, F = ring(10.0, 10.0, 4.0, rows=9)
        Fin = [f[::-1] for f in F]                                     # the same band facing in
        W = np.vstack([V, V * [0.8, 0.8, 1.0]])
        m = RF.glow_faces(W, F + [[i + len(V) for i in f] for f in Fin], 2, (0.4, 0.6))
        out, inn = m[:len(F)], m[len(F):]
        self.assertGreater(out.sum(), 0)
        self.assertEqual(int(inn.sum()), 0)
        cz = np.array([V[f].mean(0)[2] for f in F])
        self.assertTrue(np.all((cz[out == 1] >= 1.6) & (cz[out == 1] <= 2.4)))


if __name__ == "__main__":
    unittest.main()
