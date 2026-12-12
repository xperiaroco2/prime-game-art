"""art#439 step K: the geometry rules that fit a Meshy rigid part to the suit (numpy only, unit-tested).

Coordinates are Blender's: z up, the body's front -y. Every function takes and returns vertices as an (n, 3) array.
"""
from __future__ import annotations

import numpy as np


def _rot_to(V: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Axes src and dst swapped (a 90-degree turn, the third axis flipped to keep the handedness)."""
    if src == dst:
        return V
    W = V.copy()
    W[:, dst], W[:, src] = V[:, src], -V[:, dst]
    return W


def _turn180(V: np.ndarray) -> np.ndarray:
    return V * np.array([-1.0, -1.0, 1.0])


def orient(part: str, V: np.ndarray, F=None) -> np.ndarray:
    """The part turned into the suit's frame and centred on its box:
    - ring, belt: the thinnest axis up; the ring's wider end down (its skirt); the belt's long axis x, its buckle
      (the side where the mass leans) to the front;
    - cuff: the thinnest axis along x (the arm);
    - kneepad: the tallest axis z; the dome (of the four sides across, the one whose outermost points lie nearest
      the middle of the pad) to the front;
    - boot: z up as imported, the long axis y, the shaft (its top 40 %) to the back, so the toe points -y."""
    V = np.asarray(V, dtype=float)
    V = V - (V.min(0) + V.max(0)) / 2
    ext = V.max(0) - V.min(0)
    if part in ("ring", "belt", "cuff"):
        V = _rot_to(V, int(np.argmin(ext)), 2)
        if part == "ring":
            z = V[:, 2]
            r = np.hypot(V[:, 0], V[:, 1])
            h = z.max() - z.min()
            if r[z < z.min() + 0.2 * h].mean() < r[z > z.max() - 0.2 * h].mean():
                V = V * np.array([1.0, -1.0, -1.0])
        if part == "belt":
            e = V.max(0) - V.min(0)
            if e[1] > e[0]:
                V = _rot_to(V, 1, 0)
            if V[:, 1].mean() > 0:
                V = _turn180(V)
        if part == "cuff":
            V = _rot_to(V, 2, 0)
    elif part == "kneepad":
        V = _rot_to(V, int(np.argmax(ext)), 2)
        mid, half = (V.min(0) + V.max(0)) / 2, np.maximum((V.max(0) - V.min(0)) / 2, 1e-9)
        best = None
        for ax in (0, 1):
            for sg in (1.0, -1.0):
                d = sg * V[:, ax]
                cap = V[d >= d.max() - 0.03 * (d.max() - d.min())].mean(0)   # the points nearest that side
                o = 1 - ax
                c = float(np.hypot((cap[o] - mid[o]) / half[o], (cap[2] - mid[2]) / half[2]))
                if best is None or c < best[0]:
                    best = (c, ax, sg)
        _, ax, sg = best                                     # the dome: the side whose cap is most central
        if ax == 0:
            V = _rot_to(V, 0, 1)
        if sg > 0:
            V = _turn180(V)
    elif part == "boot":
        e = V.max(0) - V.min(0)
        if e[0] > e[1]:
            V = _rot_to(V, 0, 1)
        z = V[:, 2]
        top = V[z > z.max() - 0.4 * (z.max() - z.min())]
        if top[:, 1].mean() < 0:
            V = _turn180(V)
    return V - (V.min(0) + V.max(0)) / 2


def fit_box(V: np.ndarray, lo, hi, scale=(1.0, 1.0, 1.0), offset=(0.0, 0.0, 0.0)) -> np.ndarray:
    """V (centred) scaled per axis to the box lo..hi, times `scale` about the box's centre, plus `offset`."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    e = V.max(0) - V.min(0)
    c0 = (V.min(0) + V.max(0)) / 2
    k = (hi - lo) / np.where(e > 1e-9, e, 1.0) * np.asarray(scale, float)
    out = (V - c0) * k + (lo + hi) / 2 + np.asarray(offset, float)
    if scale[2] != 1.0 and lo[2] < 1.0:                       # a boot keeps its sole on the floor
        out[:, 2] += lo[2] - out[:, 2].min()
    return out


def fit_shaft(V: np.ndarray, T: np.ndarray, z_from: float, z_to: float, z_top: float, open_scale: float = 1.0):
    """A boot's shaft sheared and scaled toward the target boot T's: above the share z_top of the height both
    shafts' centres and half widths are taken (x, y); the vertices between z_from and z_to of the height ease from
    none to all of the move (smoothstep), so the sole and the toe stay where the box put them."""
    z0, z1 = V[:, 2].min(), V[:, 2].max()
    h = z1 - z0
    sel, tsel = V[:, 2] > z0 + z_top * h, T[:, 2] > T[:, 2].min() + z_top * (T[:, 2].max() - T[:, 2].min())
    c, tc = (V[sel, :2].min(0) + V[sel, :2].max(0)) / 2, (T[tsel, :2].min(0) + T[tsel, :2].max(0)) / 2
    r, tr = (V[sel, :2].max(0) - V[sel, :2].min(0)) / 2, (T[tsel, :2].max(0) - T[tsel, :2].min(0)) / 2
    k = tr * open_scale / np.where(r > 1e-9, r, 1.0)
    t = np.clip((V[:, 2] - (z0 + z_from * h)) / max((z_to - z_from) * h, 1e-9), 0.0, 1.0)
    t = t * t * (3 - 2 * t)
    W = V.copy()
    local = V[:, :2] - c
    W[:, :2] = V[:, :2] + t[:, None] * ((tc - c) + local * (k - 1.0))
    return W, {"centre_move_cm": [round(float(x), 2) for x in tc - c],
               "half_w_before": [round(float(x), 2) for x in r], "half_w_after": [round(float(x), 2) for x in tr * open_scale]}


def glow_faces(V: np.ndarray, F, axis: int, band) -> np.ndarray:
    """Material index 1 for the faces whose centre lies in the band (lo, hi: shares of the part's extent along
    `axis`) and whose normal points out from the axis (outward, its share along the axis under 0.6); 0 for the rest."""
    lo, hi = band
    a0, a1 = V[:, axis].min(), V[:, axis].max()
    c = (V.min(0) + V.max(0)) / 2
    out = np.zeros(len(F), dtype=np.int32)
    other = [i for i in range(3) if i != axis]
    for j, f in enumerate(F):
        P = V[f]
        m = P.mean(0)
        s = (m[axis] - a0) / max(a1 - a0, 1e-9)
        if not lo <= s <= hi:
            continue
        n = np.cross(P[1] - P[0], P[2] - P[0])
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n = n / nn
        rad = m[other] - c[other]
        rl = np.linalg.norm(rad)
        if rl < 1e-9:
            continue
        if abs(float(n[axis])) < 0.6 and float(np.dot(n[other], rad / rl)) > 0.0:
            out[j] = 1
    return out
