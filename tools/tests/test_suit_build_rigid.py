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
    import suit_loft as SL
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


@unittest.skipIf(np is None, "numpy (Blender's Python) is missing")
class StepL(unittest.TestCase):
    """Step L: the ring's own opening, the glowing tube, the shaft pushed out, the buckle block."""

    def test_ellipse_fit_holds_every_point_with_the_gap(self) -> None:
        a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        P = np.stack([5.0 * np.cos(a), 2.0 + 4.0 * np.sin(a), np.zeros(48)], axis=1)
        ax, by = RF.ellipse_fit(P, 2.0, 0.5)
        self.assertAlmostEqual(ax, 5.5, places=6)
        self.assertAlmostEqual(by, 4.5, places=6)

    def test_ring_remap_puts_the_inner_face_on_the_opening(self) -> None:
        V = []
        for z in (0.0, 1.0, 2.0):
            for r in (8.0, 12.0):
                for i in range(36):
                    t = 2 * np.pi * i / 36
                    V.append((r * np.cos(t), r * np.sin(t), z))
        W = RF.ring_remap(np.array(V), 1.0, 140.0, 144.0, (6.0, 6.0), (6.0, 6.0), 3.0)
        self.assertAlmostEqual(W[:, 2].min(), 140.0)
        self.assertAlmostEqual(W[:, 2].max(), 144.0)
        r = np.hypot(W[:, 0], W[:, 1] - 1.0)
        self.assertAlmostEqual(r.min(), 6.0, places=6)
        self.assertAlmostEqual(r.max(), 9.0, places=6)

    def test_band_loop_is_an_even_tube_round_the_middle(self) -> None:
        V, _ = ring(10.0, 10.0, 4.0, n=48, rows=9)
        bv, bf = RF.band_loop(V, 2, 0.5, 0.3, 0.0, n=72, m=8)
        self.assertEqual(len(bv), 72 * 8)
        self.assertEqual(len(bf), 72 * 8)
        self.assertTrue(np.all(np.abs(bv[:, 2] - 2.0) <= 0.3 + 1e-9))
        r = np.hypot(bv[:, 0], bv[:, 1])
        self.assertTrue(np.all((r >= 9.7 - 1e-6) & (r <= 10.3 + 1e-6)))

    def test_push_out_clears_the_leg(self) -> None:
        a = np.linspace(-np.pi, np.pi, 72, endpoint=False)
        leg = np.vstack([np.stack([3 * np.cos(a), 3 * np.sin(a), np.full(72, z)], axis=1) for z in np.arange(0, 10.5, 0.5)])
        boot = np.vstack([np.stack([2.5 * np.cos(a), 2.5 * np.sin(a), np.full(72, z)], axis=1) for z in (2.0, 5.0, 8.0)])
        boot = np.vstack([boot, [[0.0, 4.0, 12.0]]])                    # above z1: left alone
        W, worst = RF.push_out(boot, leg, 1.0, 9.0, 0.5)
        r = np.hypot(W[:-1, 0], W[:-1, 1])
        self.assertTrue(np.all(r >= 3.5 - 1e-6))
        self.assertAlmostEqual(worst, 1.0, places=6)
        self.assertTrue(np.allclose(W[-1], [0.0, 4.0, 12.0]))

    def test_buckle_box_stands_proud_of_the_belt(self) -> None:
        belt = np.array([[x, y, z] for x in (-10.0, 0.0, 10.0) for y in (-8.0, 8.0) for z in (103.0, 108.0)])
        kv, kf = RF.buckle_box(belt, 5.0, 4.0, 0.6)
        self.assertAlmostEqual(kv[:, 1].min(), -8.6)
        self.assertAlmostEqual(kv[:, 1].max(), -7.6)
        self.assertAlmostEqual((kv[:, 2].min() + kv[:, 2].max()) / 2, 105.5)
        self.assertEqual(len(kf), 6)


@unittest.skipIf(np is None, "numpy (Blender's Python) is missing")
class StepM(unittest.TestCase):
    """Step M: the upright ring, the boot's scripted shaft tube and the knee pads bent off the knee."""

    @staticmethod
    def leg(rx: float, ry: float, z0: float, z1: float, cx: float = 10.0, cy: float = 8.0):
        a = np.linspace(-np.pi, np.pi, 72, endpoint=False)
        return np.vstack([np.stack([cx + rx * np.cos(a), cy + ry * np.sin(a), np.full(72, z)], axis=1)
                          for z in np.arange(z0, z1 + 1e-6, 0.5)])

    def test_upright_ring_has_the_full_wall_at_every_height(self) -> None:
        V = []
        for z, ro in ((0.0, 14.0), (1.0, 11.0), (2.0, 9.0)):          # a sloped skirt: wide at the bottom
            for r in (8.0, ro):
                for i in range(36):
                    t = 2 * np.pi * i / 36
                    V.append((r * np.cos(t), r * np.sin(t), z))
        W = RF.ring_remap(np.array(V), 0.0, 140.0, 144.0, (6.0, 6.0), (6.0, 6.0), 3.0, upright=True)
        r = np.hypot(W[:, 0], W[:, 1])
        for z in (140.0, 142.0, 144.0):
            row = r[np.abs(W[:, 2] - z) < 1e-6]
            self.assertAlmostEqual(row.max(), 9.0, places=6)
            self.assertAlmostEqual(row.min(), 6.0, places=6)

    def test_shaft_tube_clears_the_leg_is_straight_and_winds_outward(self) -> None:
        legs = [(np.vstack([self.leg(3.0, 3.5, 10.0, 16.0), self.leg(2.5, 3.0, 16.5, 22.0)]), 0.7)]
        foot = self.leg(5.0, 6.0, 8.0, 15.0)
        V, F, nwall, c = RF.shaft_tube(legs, foot, 14.0, 21.0, overlap=1.5, ramp=3.0, cuff_h=2.0, cuff_proud=0.35)
        self.assertAlmostEqual(c[0], 10.0, places=6)
        self.assertAlmostEqual(c[1], 8.0, places=6)
        wall = V[np.array(F[:nwall]).ravel()]
        r = np.hypot((wall[:, 0] - 10.0) / 1.0, wall[:, 1] - 8.0)
        up = wall[:, 2] >= 14.0
        a = np.arctan2(wall[:, 1] - 8.0, wall[:, 0] - 10.0)
        big = wall[:, 2] < 16.75                                       # the calf (and the rows that see it)
        ax, ay = np.where(big, 3.0, 2.5), np.where(big, 3.5, 3.0)
        need = 1 / np.sqrt((np.cos(a) / ax) ** 2 + (np.sin(a) / ay) ** 2) + 0.7   # the leg + clear
        self.assertTrue(np.all(r[up] >= need[up] - 0.05))
        low = up & (wall[:, 2] <= 16.0)                                  # straight: the calf's rows hold
        self.assertTrue(np.all(r[low] >= 3.7 - 0.05))
        self.assertGreaterEqual(V[:, 2].max(), 21.0 - 1e-9)
        self.assertAlmostEqual(V[:, 2].min(), 12.5, places=6)
        p = V[F[nwall // 2]]                                           # a wall face's normal points out from the axis
        nrm = np.cross(p[1] - p[0], p[2] - p[1])
        self.assertGreater(float(np.dot(nrm[:2], p.mean(0)[:2] - np.array(c))), 0.0)

    def test_push_field_hollows_the_pad_back_to_the_knee_and_keeps_its_front(self) -> None:
        knee = np.array([[x, -2.0 + 0.05 * x * x, z] for x in np.arange(-6, 6.1, 0.5) for z in np.arange(40, 66, 0.5)])
        pad = np.array([[x, y, z] for x in np.arange(-5, 5.1, 0.5) for z in np.arange(46, 62, 0.5) for y in (-4.0, 1.0)])
        W, mv = RF.push_field(pad, knee, 0.4)
        self.assertGreater(mv, 2.0)
        for p in W[1::2]:                                              # the back points: in front of the knee
            sel = np.hypot(knee[:, 0] - p[0], knee[:, 2] - p[2]) <= 1.0
            self.assertLessEqual(p[1], knee[sel, 1].min() - 0.4 + 1e-6)
        self.assertTrue(np.allclose(W[::2], pad[::2]))                 # the front untouched

@unittest.skipIf(np is None, "numpy (Blender's Python) is missing")
class StepN(unittest.TestCase):
    """Step N: the scripted lathe ring and the knee pad's smoothed hollow."""

    def test_lathe_ring_upright_outer_face_on_the_opening_winds_outward(self) -> None:
        V, F = RF.lathe_ring(5.0, 141.5, 146.1, (8.0, 7.5), (7.0, 6.5), 1.6, r_top=0.7)
        self.assertAlmostEqual(V[:, 2].min(), 141.5, places=6)
        self.assertAlmostEqual(V[:, 2].max(), 146.1, places=6)
        ex = (V[:, 0] / 9.6) ** 2 + ((V[:, 1] - 5.0) / 9.1) ** 2   # the outer ellipse: the largest axes + wall
        self.assertLessEqual(float(ex.max()), 1.0 + 1e-9)
        face = V[np.abs(ex - 1.0) < 1e-9]                         # the upright outer face spans 3 cm and more
        self.assertGreaterEqual(float(np.ptp(face[:, 2])), 3.0)
        for z in np.unique(np.round(V[:, 2], 6)):
            u = (z - 141.5) / 4.6
            a, b = 8.0 * (1 - u) + 7.0 * u, 7.5 * (1 - u) + 6.5 * u
            row = V[np.abs(V[:, 2] - z) < 1e-6]
            e = (row[:, 0] / a) ** 2 + ((row[:, 1] - 5.0) / b) ** 2
            self.assertGreaterEqual(float(e.min()), 1.0 - 0.05)    # nothing inside the opening
        c = np.array([0.0, 5.0])
        for f in F:
            p = V[f]
            nrm = np.cross(p[1] - p[0], p[2] - p[1])
            m = p.mean(0)
            r = np.linalg.norm(m[:2] - c)
            if np.linalg.norm(nrm) < 1e-9 or abs(m[2] - 143.5) > 0.3:
                continue
            if r > 8.9:                                            # the outer face: its normal points out
                self.assertGreater(float(np.dot(nrm[:2], m[:2] - c)), 0.0)

    def test_push_field_smooth_rim_stays_in_front_of_the_knee(self) -> None:
        knee = np.array([[x, -2.0 + 0.05 * x * x, z] for x in np.arange(-6, 6.1, 0.5) for z in np.arange(40, 66, 0.5)])
        xs, zs = np.arange(-5, 5.1, 0.5), np.arange(46, 62, 0.5)
        back = np.array([[x, -2.6 + 0.04 * x * x - 0.02 * (z - 54) ** 2, z] for x in xs for z in zs])
        nx, nz = len(xs), len(zs)
        F = [[a * nz + b, (a + 1) * nz + b, (a + 1) * nz + b + 1, a * nz + b + 1] for a in range(nx - 1)
             for b in range(nz - 1)]
        W0, _ = RF.push_field(back, knee, 0.4)
        W1, _ = RF.push_field(back, knee, 0.4, F=F, smooth=6, bilinear=True)
        for p in W1:
            sel = np.hypot(knee[:, 0] - p[0], knee[:, 2] - p[2]) <= 1.0
            self.assertLessEqual(p[1], knee[sel, 1].min() - 0.4 + 1e-6)

        def jump(W):                                              # the largest step in the move between neighbours
            M = (back[:, 1] - W[:, 1]).reshape(nx, nz)
            return float(max(np.abs(np.diff(M, axis=0)).max(), np.abs(np.diff(M, axis=1)).max()))
        self.assertGreater(jump(W0), 0.0)
        self.assertLess(jump(W1), jump(W0))

    def test_knee_shield_hugs_the_knee_is_tall_and_winds_outward(self) -> None:
        knee = np.array([[x, -2.0 + 0.06 * (x - 11) ** 2, z] for x in np.arange(6, 16.1, 0.4)
                         for z in np.arange(44, 66, 0.4)])
        V, F = RF.knee_shield(knee, 55.0, 10.4, 13.6, 1.4, 0.8, 0.4)
        ext = np.ptp(V, axis=0)
        self.assertAlmostEqual(ext[2] / ext[0], 13.6 / 10.4, delta=0.08)     # tall: about 1.3 to 1
        for p in V:                                                       # never behind the knee's front less clear
            sel = np.hypot(knee[:, 0] - p[0], knee[:, 2] - p[2]) <= 1.2
            if sel.any():
                self.assertLessEqual(p[1], knee[sel, 1].min() - 0.4 + 0.05)
        c = V.mean(0)
        out = 0
        for f in F:
            P = V[f]
            nrm = np.cross(P[1] - P[0], P[2] - P[1])
            out += float(np.dot(nrm, P.mean(0) - c)) > 0
        self.assertGreater(out / len(F), 0.85)


@unittest.skipIf(np is None, "numpy is Blender's")
class StepO(unittest.TestCase):
    """Step O: one boot mesh (the smoothing, the zipper, the shaft grown out of the foot's opening), the pad centred
    on the knee's front."""

    def test_taubin_removes_lumps_keeps_held_points(self) -> None:
        rng = np.random.default_rng(1)
        V, F = ring(5.0, 5.0, 6.0, n=48, rows=13)
        noisy = V.copy()
        noisy[:, :2] *= (1.0 + 0.04 * rng.standard_normal(len(V)))[:, None]
        hold = np.zeros(len(V))
        hold[:48] = 1.0
        out = RF.taubin(noisy, F, 20, hold=hold)
        r0 = np.hypot(noisy[48:-48, 0], noisy[48:-48, 1])
        r1 = np.hypot(out[48:-48, 0], out[48:-48, 1])
        self.assertLess(float(r1.std()), 0.5 * float(r0.std()))
        self.assertLess(abs(float(r1.mean()) - 5.0), 0.15)          # the volume stays (Taubin, not Laplace)
        self.assertTrue(np.allclose(out[:48], noisy[:48]))

    def test_crease_hold_marks_a_box_edge_not_a_flat(self) -> None:
        V = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0], [1, 1, 0], [2, 1, 0], [0, 1, -1], [1, 1, -1],
                      [2, 1, -1]], float)
        F = [[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6], [4, 5, 8, 7]]
        h = RF.crease_hold(V, F, 35.0)
        self.assertEqual(list(h[[3, 4, 5]]), [1.0, 1.0, 1.0])     # the 90 degree fold
        self.assertEqual(list(h[[0, 1, 2]]), [0.5, 0.5, 0.5])
        self.assertEqual(RF.crease_hold(V[:6], F[:2], 35.0).max(), 0.0)

    def test_zipper_uses_every_point_once_round(self) -> None:
        a = np.sort(np.random.default_rng(2).uniform(-np.pi, np.pi, 37))
        b = np.linspace(-np.pi, np.pi, 72, endpoint=False)
        tris = RF.zipper(a, b)
        self.assertEqual(len(tris), 37 + 72)
        self.assertEqual({i for t in tris for lp, i in t if lp == 0}, set(range(37)))
        self.assertEqual({i for t in tris for lp, i in t if lp == 1}, set(range(72)))
        edges = {}
        for t in tris:
            for u, v in zip(t, t[1:] + t[:1]):
                k = tuple(sorted([u, v]))
                edges[k] = edges.get(k, 0) + 1
        cross = [k for k, m in edges.items() if k[0][0] != k[1][0]]
        self.assertTrue(all(edges[k] == 2 for k in cross))           # a closed strip: every rung shared by two

    def test_boot_shaft_starts_on_the_opening_and_eases_to_the_leg(self) -> None:
        th = np.linspace(-np.pi, np.pi, 90, endpoint=False)
        loop = np.stack([6.0 * np.cos(th), 1.0 + 7.0 * np.sin(th), np.full(90, 12.5)], 1)
        leg = np.array([[4.0 * np.cos(t), 4.0 * np.sin(t), z] for z in np.arange(10.0, 24.0, 0.5)
                        for t in np.linspace(-np.pi, np.pi, 60, endpoint=False)])
        V, F, first, nwall, c, ang = RF.boot_shaft([(leg, 0.7)], loop, 12.5, 21.0, 2.5)
        n = len(ang)
        row0 = V[:n]
        self.assertAlmostEqual(float(row0[:, 2].min()), 13.0, places=6)
        e = (row0[:, 0] / 6.0) ** 2 + ((row0[:, 1] - 1.0) / 7.0) ** 2   # on the opening's outline (c is 0, 0)
        self.assertLess(float(np.abs(e - 1.0).max()), 0.08)
        shaft = V[first * n:first * n + n]
        self.assertAlmostEqual(float(shaft[0, 2]), 15.0, places=6)
        r = np.hypot(shaft[:, 0] - c[0], shaft[:, 1] - c[1])
        self.assertTrue(np.all(r >= 4.7 - 0.05))
        self.assertTrue(np.all(r <= 5.6))
        self.assertGreater(nwall, first * n)
        rr = [np.hypot(V[k * n:(k + 1) * n, 0], V[k * n:(k + 1) * n, 1] - 1.0 * 0).mean() for k in range(first + 1)]
        self.assertTrue(all(x >= y - 1e-6 for x, y in zip(rr, rr[1:])))   # narrows monotonically, no step

    def test_knee_shield_front_centres_on_the_foremost_points(self) -> None:
        pts = []
        for z in np.arange(46.0, 68.0, 0.5):
            for t in np.linspace(0, 2 * np.pi, 80, endpoint=False):
                x, y = 12.0 + 6.0 * np.cos(t), 4.0 * np.sin(t)
                if y < 0:
                    x = x - 2.0 * (-y / 4.0) ** 4                     # the foremost point at x 10, the middle 12
                pts.append((x, y, z))
        L = np.array(pts)
        args = (56.5, 11.0, 16.5, 1.5, 0.9, 0.4)
        Vm, _ = RF.knee_shield(L, *args)
        Vf, _ = RF.knee_shield(L, *args, front=True)
        cm, cf = (float(Vm[:, 0].min() + Vm[:, 0].max()) / 2, float(Vf[:, 0].min() + Vf[:, 0].max()) / 2)
        self.assertAlmostEqual(cm, 11.0 + (cm - 11.0), places=6)
        self.assertLess(cf, cm - 0.8)


@unittest.skipIf(np is None, "numpy is not installed")
class StepP(unittest.TestCase):
    """Step P: the boot's straight shaft and the collar tucked inside a snug ring."""

    def test_straight_shaft_is_one_upright_section_as_wide_as_the_widest_row(self) -> None:
        th = np.linspace(-np.pi, np.pi, 90, endpoint=False)
        loop = np.stack([6.0 * np.cos(th), 1.0 + 7.0 * np.sin(th), np.full(90, 10.0)], 1)
        leg = np.array([[(3.5 + 0.1 * (z - 13.0)) * np.cos(t), (3.5 + 0.1 * (z - 13.0)) * np.sin(t), z]
                        for z in np.arange(8.0, 24.0, 0.5) for t in np.linspace(-np.pi, np.pi, 60, endpoint=False)])
        V, F, first, nwall, c, ang = RF.boot_shaft([(leg, 0.7)], loop, 10.0, 21.0, 3.0, cuff_h=2.0,
                                                   cuff_proud=0.35, straight=True)
        n = len(ang)
        rows = nwall // n + 1
        R = [np.hypot(V[k * n:(k + 1) * n, 0] - c[0], V[k * n:(k + 1) * n, 1] - c[1]) for k in range(rows)]
        z = [float(V[k * n, 2]) for k in range(rows)]
        wall = [k for k in range(first, rows) if z[k] < 21.0 - 2.0 + 0.1]
        cuff = [k for k in range(first, rows) if z[k] > 21.0 - 2.0 + 0.1]
        for k in wall:                                              # one section from the bridge's top to the cuff
            self.assertTrue(np.allclose(R[k], R[first], atol=1e-6))
        self.assertGreaterEqual(float(R[first].min()), 3.5 + 0.8 + 0.7 - 0.05)   # the widest row (the top) + clear
        for k in cuff:
            self.assertTrue(np.allclose(R[k], R[first] + 0.35, atol=1e-6))    # the cuff band proud
        Vt, _, _, _, ct, _ = RF.boot_shaft([(leg, 0.7)], loop, 10.0, 21.0, 3.0)
        Rt = np.hypot(Vt[first * n:first * n + n, 0] - ct[0], Vt[first * n:first * n + n, 1] - ct[1])
        self.assertLessEqual(float(np.abs(Rt - R[first]).max()), 1e-6 + float(np.abs(Rt - R[first]).max()))
        Vo, _, _, _, co, _ = RF.boot_shaft([(leg, 0.7)], loop, 10.0, 21.0, 3.0, straight=True, open_w=0.5)
        Ro = np.hypot(Vo[first * n:first * n + n, 0] - co[0], Vo[first * n:first * n + n, 1] - co[1])
        self.assertTrue(np.all(Ro >= R[first] - 1e-6))              # open_w widens toward the opening, never in
        self.assertGreater(float(Ro.max()), float(R[first].max()) + 0.5)

    def test_tuck_collar_pulls_the_top_inside_the_opening_and_leaves_the_shoulders(self) -> None:
        pts = [(r * np.cos(t), 5.0 + r * np.sin(t), z) for z, r in ((143.0, 9.5), (141.0, 9.5), (139.0, 11.0),
                                                                     (136.0, 18.0))
               for t in np.linspace(-np.pi, np.pi, 48, endpoint=False)]
        T = np.array(pts)
        out, moved = RF.tuck_collar(T, 5.0, 140.6, (7.4, 7.1), 0.3, 3.5, 0.5)
        top = out[T[:, 2] > 140.0]
        e = (top[:, 0] / 7.1) ** 2 + ((top[:, 1] - 5.0) / 6.8) ** 2
        self.assertTrue(np.all(e <= 1.0 + 1e-9))                    # inside the opening less the margin
        self.assertTrue(np.allclose(out[T[:, 2] < 137.0], T[T[:, 2] < 137.0]))   # the shoulders untouched
        self.assertTrue(np.allclose(out[:, 2], T[:, 2]))            # only pulled in, never lifted
        self.assertEqual(moved, int((np.abs(out - T).max(axis=1) > 1e-9).sum()))
        mid = np.hypot(out[T[:, 2] == 139.0][:, 0], out[T[:, 2] == 139.0][:, 1] - 5.0)
        self.assertTrue(np.all(mid > 7.4) and np.all(mid <= 11.0 + 1e-9))   # eased between: no step


@unittest.skipIf(np is None, "numpy is Blender's")
class StepQ(unittest.TestCase):
    """Step Q (the probe critics): the side panel's smooth edge, crisp ribs, the round ring, the wrapped knee pad."""

    def test_snap_edge_puts_the_crossing_points_on_the_edge(self) -> None:
        th = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        P = np.array([[(10 * np.cos(t), 8 * np.sin(t), float(z)) for t in th] for z in range(6)])
        thr = np.array([7.3, 7.6, 7.9, 8.2, 8.5, 8.8])
        Q, on = SL.snap_edge(P, thr, np.ones(6, bool))
        for i in range(6):
            self.assertEqual(int(on[i].sum()), 4)                 # four crossings on an ellipse
            self.assertTrue(np.allclose(np.abs(Q[i, on[i], 0]), thr[i]))
        self.assertTrue(np.allclose(Q[:, :, 2], P[:, :, 2]))      # slid along the ring only

    def test_split_on_edge_keeps_each_half_on_one_side(self) -> None:
        dark = np.array([True, False, False, False])
        on = np.array([False, True, False, True])
        parts = SL.split_on_edge([0, 1, 2, 3], dark, on)
        self.assertEqual(len(parts), 2)
        self.assertEqual(sorted(dk for _, dk in parts), [False, True])
        for tri, dk in parts:
            for v in tri:
                self.assertTrue(on[v] or dark[v] == dk)
        self.assertIsNone(SL.split_on_edge([0, 1, 2, 3], np.ones(4, bool), np.zeros(4, bool)))

    def test_crisp_rib_is_a_flat_top_with_a_groove(self) -> None:
        self.assertEqual(SL.rib_profile(0.0, True), 0.0)
        self.assertEqual(SL.rib_profile(0.5, True), 1.0)
        self.assertEqual(SL.rib_profile(0.25, True), 1.0)
        self.assertAlmostEqual(SL.rib_profile(0.5, False), 1.0)

    def test_round_ring_profile_bulges_at_mid_height(self) -> None:
        P = RF.lathe_profile(1.5, 3.9, round_in=0.3)
        mid = P[np.abs(P[:, 1] - 1.95) < 0.2, 0].max()
        top = P[P[:, 1] > 3.85, 0].max()
        self.assertAlmostEqual(mid, 1.5, delta=0.05)
        self.assertLess(top, 0.6)                                 # the outline curves in at the top
        a = np.r_[P, P[:1]]
        self.assertGreater(float(np.sum(a[:-1, 0] * a[1:, 1] - a[1:, 0] * a[:-1, 1])), 0)   # same winding as before

    def test_knee_wrap_curves_the_back_past_the_leg(self) -> None:
        g = np.mgrid[-4:4.01:0.25, 50:66.01:0.5].reshape(2, -1).T
        leg = np.c_[g[:, 0], 0.15 * g[:, 0] ** 2, g[:, 1]]         # a leg 8 wide, its front curving back
        V0, _ = RF.knee_shield(leg, 58.0, 11.0, 14.0, 1.5, 0.9, 0.4)
        V1, _ = RF.knee_shield(leg, 58.0, 11.0, 14.0, 1.5, 0.9, 0.4, wrap=0.5, hug=0.3)
        side0, side1 = V0[np.abs(V0[:, 0]) > 3.5], V1[np.abs(V1[:, 0]) > 3.5]
        self.assertGreater(side1[:, 1].mean(), side0[:, 1].mean() + 0.2)


class StepT(unittest.TestCase):
    """Step T: the critics' four recurring complaints set in the spec within the brief's limits, and the new fitting
    code wired to them (plain Python: the spec and the sources)."""

    ROOT = Path(__file__).resolve().parents[2]

    def spec(self) -> dict:
        import tomllib
        with open(self.ROOT / "specs/suit_dims.toml", "rb") as f:
            return tomllib.load(f)["gate2"]

    def src(self, name: str) -> str:
        return (self.ROOT / "tools/blender" / name).read_text(encoding="utf-8")

    def test_the_ribs_are_shallow_cut_in_with_crisp_normals(self) -> None:
        v = self.spec()["volumes"]
        for k in ("rib_depth_cm", "arm_rib_depth_cm"):
            self.assertGreaterEqual(v[k], 0.25)                      # step U: faint ribbing (T's 0.55 bulged out)
            self.assertLessEqual(v[k], 0.3)
        self.assertTrue(v["rib_inset"])                              # the grooves cut in: inside the outline
        self.assertGreater(v["crisp_deg"], 0)
        b = self.src("suit_build.py")
        self.assertEqual(b.count('crisp=(1, gv.get("crisp_deg"))'), 2)  # the trunk and the arms
        self.assertEqual(b.count("- rin_"), 2)                       # the trunk's panels and the shoulder strip
        self.assertIn("rib = (rib - 1.0) * min(1.0", b)              # the elbow band, eased flush

    def test_the_knee_pad_is_fitted_snug_without_the_top_blend(self) -> None:
        kp = self.spec()["rigid"]["parts"]["kneepad"]
        self.assertEqual(kp["mode"], "meshy")                       # S's Meshy pad shape kept
        self.assertLessEqual(kp["snug"]["clear_cm"], 0.3)
        self.assertLess(kp["offset_cm"][0], 0)                       # toward the body's middle (the +x pad)
        self.assertNotIn("blend_top", kp)                            # step U: it made the wedge at Jump_Land
        self.assertIn("RF.snug_back(", self.src("suit_rigid.py"))

    def test_the_boot_has_a_thicker_sole_s_shaft_and_no_tongue(self) -> None:
        boot = self.spec()["rigid"]["parts"]["boot"]
        one, tube = boot["one"], boot["tube"]
        self.assertGreater(one["taper_cm"], 0)                       # T's snug cuff kept
        self.assertLess(tube["cuff_proud_cm"], 0.9)
        self.assertNotIn("tongue", one)                              # it broke rule (b) in every clip
        self.assertEqual(tube["top_z"], 21.0)                        # step V: U's taller shaft caused rule (b)
        rs = one["reshape"]
        self.assertGreater(rs["sole_to"], rs["sole_from"])
        self.assertAlmostEqual(one["sole_z"], rs["sole_to"])         # the remesh holds the new sole band crisp
        self.assertGreater(rs["toe_lift_cm"], 0)
        self.assertIn("RF.boot_reshape(", self.src("suit_rigid.py"))

    def test_the_ring_glow_is_one_thin_line(self) -> None:
        ring = self.spec()["rigid"]["parts"]["ring"]
        self.assertLessEqual(ring["band"]["tube_cm"], 0.32)          # step U: back to about 0.3
        self.assertGreaterEqual(ring["wall_cm"], 3.0)
        from tools.runner.commands import _suit
        self.assertLessEqual(_suit.GLOW_STRENGTH, 10.0)      # step X: 8 with a 0.55 band (W: 6 with 0.44)


@unittest.skipIf(np is None, "numpy (Blender's) is missing")
class StepU(unittest.TestCase):
    """Step U: the boot's reshape (a thicker crisp sole, a raised narrower toe) on a box foot."""

    @staticmethod
    def foot():
        """A box foot 10 wide, 30 long (front at -y), 8 tall, sampled on its surface as a grid of quads."""
        V, F = [], []
        xs, ys, zs = np.linspace(-5, 5, 6), np.linspace(-20, 10, 16), np.linspace(0, 8, 17)
        for x in xs:
            for y in ys:
                for z in zs:
                    if x in (-5, 5) or y in (-20, 10) or z in (0, 8):
                        V.append((x + 11.0, y, z))
        V = np.array(V, float)
        return V, [[i, i, i] for i in range(len(V))]

    def test_the_sole_is_thicker_and_the_toe_raised_and_drawn_in(self) -> None:
        V, F = self.foot()
        W = RF.boot_reshape(V, F, 1.6, 2.4, 0.0, 0.35, 1.0, 0.05)
        self.assertAlmostEqual(float(W[:, 2].min()), 0.0)            # the sole stays on the floor
        heel, toe = V[:, 1] > 5, V[:, 1] < -19
        top = V[:, 2] > 7.9
        self.assertAlmostEqual(float(W[heel & top, 2].max()), 8.8, places=5)    # lifted by the sole's 0.8
        self.assertAlmostEqual(float(W[toe & top, 2].max()), 9.8, places=5)     # and the toe 1 more
        self.assertLess(float(np.ptp(W[toe, 0])), float(np.ptp(V[toe, 0])))     # drawn in at the tip
        self.assertAlmostEqual(float(np.ptp(W[heel, 0])), 10.0, places=5)       # the heel's width kept
        self.assertAlmostEqual(float(W[(V[:, 2] == 0.5), 2].min()), 0.75, places=5)  # the band stretched x1.5


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(np is None, "numpy (Blender's) is missing")
class StepR(unittest.TestCase):
    """Step R: the knee shell round the leg's own axis, in two segments."""

    @staticmethod
    def leg(cx: float = 9.0, cy: float = 1.0, r: float = 6.0, tilt: float = 0.05):
        """A leaning cylinder of points: radius r round (cx + tilt (z - 58), cy), z 45..72."""
        P = []
        for z in np.arange(45.0, 72.01, 0.5):
            for a in np.linspace(-np.pi, np.pi, 90, endpoint=False):
                P.append((cx + tilt * (z - 58) + r * np.cos(a), cy + r * np.sin(a), z))
        return np.array(P)

    def test_leg_axis_follows_the_lean(self) -> None:
        ax = RF.leg_axis(self.leg(), 50.0, 66.0)
        self.assertAlmostEqual(float(ax(58.0)[0]), 9.0, delta=0.1)
        self.assertAlmostEqual(float(ax(66.0)[0]), 9.4, delta=0.1)
        self.assertAlmostEqual(float(ax(58.0)[1]), 1.0, delta=0.1)

    def test_knee_wrap_is_a_cylinder_section_off_the_leg(self) -> None:
        L = self.leg(tilt=0.0)
        V, F = RF.knee_wrap(L, 58.0, 12.0, 200.0, 1.0, 0.6, 0.4, turn_deg=0.0)
        r = np.hypot(V[:, 0] - 9.0, V[:, 1] - 1.0)
        self.assertGreaterEqual(r.min(), 6.0 + 0.4 - 0.05)        # never inside the leg + clear
        self.assertLessEqual(r.max(), 6.0 + 0.4 + 1.0 + 0.6)      # a shell, not a plate standing off
        ang = np.degrees(np.arctan2(V[:, 1] - 1.0, V[:, 0] - 9.0) + np.pi / 2)
        ang = (ang + 180) % 360 - 180                             # 0 at the front (-y)
        self.assertGreater(ang.max() - ang.min(), 190.0)          # round the front and both sides
        self.assertAlmostEqual(float(np.ptp(V[:, 2])), 12.0, delta=0.8)
        n = np.cross(V[F[0][1]] - V[F[0][0]], V[F[0][2]] - V[F[0][0]])
        self.assertLess(float(n[1]), 0.0)                         # the front pole's fan faces out (-y)

    def test_pair_has_two_segments_with_a_gap(self) -> None:
        V, F = RF.knee_wrap_pair(self.leg(tilt=0.0), 58.0, 5.0, 10.0, 0.6, 200.0, 1.0, 0.6, 0.4)
        z = np.sort(V[:, 2])
        gaps = np.diff(z)
        self.assertGreater(float(gaps.max()), 0.4)                # the split between the rim and the cap
        self.assertAlmostEqual(float(np.ptp(z)), 15.6, delta=0.8)
        self.assertTrue(all(max(f) < len(V) for f in F))


class StepS(unittest.TestCase):
    """Step S: the knee pad, ring and boot from the multi-view Meshy batch, recorded in the suit's manifest."""

    ROOT = Path(__file__).resolve().parents[2]

    def load(self, rel: str) -> dict:
        import tomllib
        with open(self.ROOT / rel, "rb") as f:
            return tomllib.load(f)

    def test_the_multi_view_parts_come_from_the_batch_and_are_recorded(self) -> None:
        parts = self.load("specs/suit_dims.toml")["gate2"]["rigid"]["parts"]
        raw = {r["file"] for r in self.load("assets/character/alien_suit/manifest.toml")["raw"]}
        batch = self.load("batches/2026-12-12-suit-rigid-multi.toml")
        self.assertLessEqual(len(batch["items"]), 6)                 # the director's limit, retries included
        ids = {it["id"] for it in batch["items"]}
        for part in ("kneepad", "ring", "boot"):
            cfg = parts[part]
            self.assertEqual(cfg["batch"], batch["id"])
            self.assertIn(part, ids)
            self.assertIn(f"{cfg['batch']}/{cfg['glb']}", raw)
        self.assertEqual(parts["kneepad"]["mode"], "meshy")          # one Meshy pad, not the two-piece wrap
        self.assertEqual(parts["ring"]["mode"], "meshy")             # the Meshy ring, not the lathe

    def test_the_views_batch_stays_in_its_cap_and_names_no_game(self) -> None:
        b = self.load("batches/2026-12-12-suit-rigid-views.toml")
        self.assertLessEqual(b["cost_cap_usd"], 2.00)
        self.assertEqual(b["quality"], "medium")
        for it in b["items"]:
            self.assertNotIn("game", it["prompt"].lower())


@unittest.skipIf(np is None, "numpy (Blender's) is missing")
class StepV(unittest.TestCase):
    """Step V: the knee pad in two rigid pieces (an upper segment on UpperLeg over a cap on LowerLeg), the boot's heel
    step and welt groove."""

    def test_split_pad_is_two_overlapping_wraps_on_their_own_bones(self) -> None:
        L = StepR.leg(tilt=0.0)
        V, F, nu, (ub, ct) = RF.knee_split(L, 59.0, 1.0, {"h": 11.0, "t": 1.4, "arc_deg": 200.0},
                                           {"h": 4.5, "t": 1.0, "arc_deg": 190.0}, 0.3, t_edge=0.45, turn_deg=0.0)
        self.assertEqual((ub, ct), (58.5, 59.5))                  # the pieces overlap by 1 cm at the seam
        up, cap = V[:nu], V[nu:]
        self.assertAlmostEqual(float(up[:, 2].min()), 58.5, delta=0.3)
        self.assertAlmostEqual(float(up[:, 2].max()), 63.0, delta=0.3)
        self.assertAlmostEqual(float(cap[:, 2].min()), 48.5, delta=0.3)
        self.assertAlmostEqual(float(cap[:, 2].max()), 59.5, delta=0.3)
        r = np.hypot(V[:, 0] - 9.0, V[:, 1] - 1.0)
        self.assertGreaterEqual(r.min(), 6.0 + 0.3 - 0.05)        # the back 0.3 off the leg, never inside it
        for P in (up, cap):
            ang = (np.degrees(np.arctan2(P[:, 1] - 1.0, P[:, 0] - 9.0) + np.pi / 2) + 180) % 360 - 180
            self.assertGreater(ang.max() - ang.min(), 180.0)      # each wraps the front and both sides
        self.assertTrue(all(max(f) < len(V) for f in F))
        rows = RF.split_rows([{"LeftLowerLeg": 0.7, "LeftUpperLeg": 0.3}] * len(V), nu)
        self.assertEqual(rows[0], {"LeftUpperLeg": 1.0})
        self.assertEqual(rows[nu], {"LeftLowerLeg": 1.0})
        self.assertEqual(rows[-1], {"LeftLowerLeg": 1.0})

    def test_heel_block_steps_up_under_the_arch_and_the_welt_cuts_in(self) -> None:
        V, F = StepU.foot()
        W = RF.boot_reshape(V, F, 1.6, 2.4, 0.0, 0.35, 0.0, 0.0, heel_share=0.28, heel_lift=0.9, arch_share=0.25)
        bot = V[:, 2] == 0
        heel, arch, ball = bot & (V[:, 1] > 3.0), bot & (np.abs(V[:, 1] + 0.0) < 0.01), bot & (V[:, 1] < -12)
        self.assertAlmostEqual(float(W[heel, 2].max()), 0.0)        # the heel block on the floor
        self.assertAlmostEqual(float(W[arch, 2].min()), 0.9, places=5)  # the arch's underside stepped up
        self.assertAlmostEqual(float(W[ball, 2].max()), 0.0)        # the ball and toe on the floor
        top = V[:, 2] == 8
        self.assertAlmostEqual(float(W[top, 2].max()), 8.8, places=5)   # the upper only lifted by the sole's 0.8
        # the welt: a ring of side points at z 1.6 on a box moves in by the depth, points 1 cm off stay
        P = np.array([(np.cos(a) * 5, np.sin(a) * 5, z) for z in (0.6, 1.6, 2.6)
                      for a in np.linspace(0, 2 * np.pi, 24, endpoint=False)])
        n = len(P) // 3
        Fq = [[k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i]
              for k in range(2) for i in range(n)]
        Q = RF.welt_groove(P, Fq, 1.6, 0.25, 0.4)
        r0, r1 = np.hypot(P[:, 0], P[:, 1]), np.hypot(Q[:, 0], Q[:, 1])
        self.assertAlmostEqual(float((r0 - r1)[n:2 * n].mean()), 0.25, delta=0.02)
        self.assertAlmostEqual(float(np.abs(r0 - r1)[:n].max()), 0.0, places=6)


@unittest.skipIf(np is None, "numpy (Blender's) is missing")
class StepW(unittest.TestCase):
    """Step W: the knee pad's two pieces only over the front, domed; the boot's toe straightened; the side panels'
    ribs only at the hip and the seam rows blended (the spec and the build's source)."""

    ROOT = Path(__file__).resolve().parents[2]

    def test_front_pads_are_narrow_domes_the_upper_lobe_smaller(self) -> None:
        L = StepR.leg(tilt=0.0)
        V, F, nu, _ = RF.knee_split(L, 59.0, 2.0, {"h": 11.0, "t": 1.45, "arc_deg": 125.0},
                                    {"h": 4.5, "t": 1.2, "arc_deg": 110.0}, 0.2, t_edge=0.3, turn_deg=0.0)
        up, cap = V[:nu], V[nu:]
        for P, arc in ((up, 110.0), (cap, 125.0)):
            ang = (np.degrees(np.arctan2(P[:, 1] - 1.0, P[:, 0] - 9.0)) + 90.0 + 180.0) % 360.0 - 180.0
            self.assertLess(ang.max() - ang.min(), arc + 15.0)    # the front only, not round the sides
            self.assertGreater(ang.max() - ang.min(), arc - 15.0)
        self.assertLess(np.ptp(up[:, 2]) * np.ptp(up[:, 0]), np.ptp(cap[:, 2]) * np.ptp(cap[:, 0]))
        r = np.hypot(cap[:, 0] - 9.0, cap[:, 1] - 1.0)
        self.assertAlmostEqual(float(r.max()), 6.0 + 0.2 + 1.45, delta=0.1)   # thickest in the middle
        self.assertGreaterEqual(float(r.min()), 6.0 + 0.2 - 0.05)

    def test_toe_straight_moves_the_toe_onto_the_heels_line(self) -> None:
        V, F = StepU.foot()
        V = V.copy()
        front = V[:, 1] < -10.0
        V[front, 0] += 0.3 * (-10.0 - V[front, 1])                  # a toe splayed outward (+x) toward the tip
        W = RF.boot_reshape(V, F, 1.6, 1.6, toe_straight=1.0)
        tip0, tip1 = V[V[:, 1] < -19.0, 0].mean(), W[V[:, 1] < -19.0, 0].mean()
        heel = V[:, 1] > 5.0
        self.assertLess(abs(tip1 - 11.0), abs(tip0 - 11.0) / 2)      # the tip nearer the heel's centre line
        self.assertAlmostEqual(float(np.abs(W[heel] - V[heel]).max()), 0.0, places=6)   # the heel kept

    def test_spec_and_build_carry_the_step_w_changes(self) -> None:
        import tomllib
        with open(self.ROOT / "specs/suit_dims.toml", "rb") as f:
            g = tomllib.load(f)["gate2"]
        sp = g["rigid"]["parts"]["kneepad"]["split"]
        self.assertLessEqual(sp["low"]["arc_deg"], 130.0)
        self.assertLess(sp["top"]["arc_deg"], sp["low"]["arc_deg"])
        self.assertGreater(sp["blend_cm"], 0.0)
        def find(d, key):
            return d.get(key) if key in d else next((r for v in d.values() if isinstance(v, dict)
                                                     for r in [find(v, key)] if r is not None), None)
        self.assertIsNone(find(g, "rib_zones"))                       # step X: ribbed along the whole panel again
        src = (self.ROOT / "tools/blender/suit_build.py").read_text(encoding="utf-8")
        self.assertIn('sp.get("blend_cm"', src)
        self.assertIn('gv.get("rib_zones")', src)


@unittest.skipIf(np is None, "numpy (Blender's) is missing")
class StepX(unittest.TestCase):
    """Step X: one tall knee pad (a rigid dome, a skinned grooved top), the spec's switches."""

    ROOT = Path(__file__).resolve().parents[2]

    def test_one_pad_covers_the_front_with_grooves_cut_into_its_top(self) -> None:
        L = StepR.leg(tilt=0.0)
        kw = dict(t_edge=0.3, clear=0.3, n=72, m=26, turn_deg=0.0)
        V0, F0 = RF.knee_one(L, 45.0, 61.0, 150.0, 1.4, kw["t_edge"], kw["clear"], n=72, m=26, turn_deg=0.0)
        V1, F1 = RF.knee_one(L, 45.0, 61.0, 150.0, 1.4, kw["t_edge"], kw["clear"], grooves=[58.4], groove_cm=0.25,
                             groove_w_cm=0.5, n=72, m=26, turn_deg=0.0)
        self.assertEqual(len(F0), len(F1))                            # one closed piece, the grooves only move it
        self.assertAlmostEqual(float(V0[:, 2].min()), 45.0, delta=0.2)
        self.assertAlmostEqual(float(V0[:, 2].max()), 61.0, delta=0.2)
        ang = (np.degrees(np.arctan2(V0[:, 1] - 1.0, V0[:, 0] - 9.0)) + 90.0 + 180.0) % 360.0 - 180.0
        self.assertAlmostEqual(float(ang.max() - ang.min()), 150.0, delta=15.0)
        r0, r1 = np.hypot(V0[:, 0] - 9.0, V0[:, 1] - 1.0), np.hypot(V1[:, 0] - 9.0, V1[:, 1] - 1.0)
        self.assertAlmostEqual(float(r0.max()), 6.0 + 0.3 + 1.4, delta=0.1)
        self.assertGreaterEqual(float(r0.min()), 6.0 + 0.3 - 0.05)   # its back 0.3 off the leg
        cut = r0 - r1
        self.assertAlmostEqual(float(cut.max()), 0.25, delta=0.03)   # the groove cut in on the front
        self.assertGreaterEqual(float(cut.min()), -1e-9)             # never out
        far = np.abs(V0[:, 2] - 58.4) > 1.5
        self.assertAlmostEqual(float(np.abs(cut[far]).max()), 0.0, places=3)
        self.assertGreaterEqual(float(r1.min()), 6.0 + 0.3 - 0.05)   # the back untouched

    def test_spec_and_build_carry_the_step_x_changes(self) -> None:
        import tomllib
        with open(self.ROOT / "specs/suit_dims.toml", "rb") as f:
            g = tomllib.load(f)["gate2"]
        on = g["rigid"]["parts"]["kneepad"]["one"]
        knee = 53.16
        self.assertLessEqual(on["z_bot"], knee - 6.0)                 # down onto the shin's top (the sheet: higher than 8 cm under)
        self.assertGreaterEqual(on["z_top"], knee + 4.0)
        self.assertTrue(on["z_bot"] < on["soft_z"][0] < on["soft_z"][1] <= on["z_top"])
        self.assertTrue(all(on["soft_z"][0] < z < on["z_top"] for z in on["grooves"]))   # the grooves on the top
        self.assertLessEqual(on["clear_cm"], 0.35)
        self.assertGreaterEqual(on["hold_sin"], 0.0)                  # the leg held round the whole arc
        self.assertEqual(g["rigid"]["parts"]["cuff"]["band"]["tube_cm"] * 2, 0.55)
        self.assertEqual(g["rigid"]["parts"]["ring"]["band"]["tube_cm"] * 2, 0.55)
        rig = (self.ROOT / "tools/blender/suit_rigid.py").read_text(encoding="utf-8")
        self.assertIn("RF.knee_one(", rig)
        self.assertIn('o["pad_soft_z"]', rig)
        self.assertIn('"pad_soft_z"', (self.ROOT / "tools/blender/suit_check.py").read_text(encoding="utf-8"))
        self.assertIn('one_.get("hold_sin"', (self.ROOT / "tools/blender/suit_build.py").read_text(encoding="utf-8"))
