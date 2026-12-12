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


def ellipse_fit(P: np.ndarray, cy: float, gap: float) -> tuple[float, float]:
    """Step L: the half axes (x, y) of the least ellipse round x 0, y cy, in the points' own width-to-depth
    proportion, that holds every point (x, y) `gap` inside it."""
    q = np.asarray(P, float)[:, :2] - np.array([0.0, cy])
    A, B = max(float(np.abs(q[:, 0]).max()), 1e-6), max(float(np.abs(q[:, 1]).max()), 1e-6)
    s = float(np.sqrt((q[:, 0] / A) ** 2 + (q[:, 1] / B) ** 2).max())
    return s * A + gap, s * B + gap


def ring_remap(V: np.ndarray, cy: float, z_bot: float, z_top: float, inner_bot, inner_top, wall: float):
    """Step L: a ring (centred, z up) drawn onto a new opening: its height to z_bot..z_top; each vertex's elliptic
    radius (over the ring's own box) taken from the least of its height band (the inner face) and mapped so the inner
    face lies on the opening's ellipse at that height (inner_bot to inner_top: half axes (a, b), linear in z) and the
    outermost point `wall` cm out from it; directions kept. Returns the new vertices."""
    V = np.asarray(V, float)
    c = (V.min(0) + V.max(0)) / 2
    h = (V.max(0) - V.min(0)) / 2
    q = (V[:, :2] - c[:2]) / h[:2]
    rho = np.hypot(q[:, 0], q[:, 1])
    phi = np.arctan2(q[:, 1], q[:, 0])
    u = (V[:, 2] - V[:, 2].min()) / max(2 * h[2], 1e-9)                     # 0 bottom .. 1 top
    bins = np.minimum((u * 8).astype(int), 7)
    rin = np.array([np.percentile(rho[bins == b], 2) if (bins == b).any() else rho.min() for b in range(8)])
    t = np.clip((rho - rin[bins]) / max(float(rho.max() - rho.min()), 1e-9), 0.0, None)
    ib, it = np.asarray(inner_bot, float), np.asarray(inner_top, float)
    ab = ib[None, :] * (1 - u[:, None]) + it[None, :] * u[:, None]
    W = np.empty_like(V)
    W[:, 0] = (ab[:, 0] + wall * t) * np.cos(phi)
    W[:, 1] = cy + (ab[:, 1] + wall * t) * np.sin(phi)
    W[:, 2] = z_bot + u * (z_top - z_bot)
    return W


def band_loop(V: np.ndarray, axis: int, at: float, tube: float, proud: float = 0.0, n: int = 72, m: int = 8,
              smooth: int = 3):
    """Step L: a clean glowing band round a part: a tube of radius `tube` whose centre line runs round the part's
    outer face at the share `at` of its extent along `axis` (the part's outermost radius per angle within one tube
    width of that plane, circularly smoothed `smooth` times, + `proud`), so it reads as one even line. Returns
    (verts, quad faces)."""
    V = np.asarray(V, float)
    o = [i for i in range(3) if i != axis]
    c = (V.min(0) + V.max(0)) / 2
    a0, a1 = V[:, axis].min(), V[:, axis].max()
    x = a0 + at * (a1 - a0)
    sl = V[np.abs(V[:, axis] - x) <= max(tube, 0.15 * (a1 - a0))]
    q = sl[:, o] - c[o]
    ang, rad = np.arctan2(q[:, 1], q[:, 0]), np.hypot(q[:, 0], q[:, 1])
    th = np.linspace(-np.pi, np.pi, n, endpoint=False)
    R = np.empty(n)
    for i, t in enumerate(th):
        d = np.abs((ang - t + np.pi) % (2 * np.pi) - np.pi)
        sel = d < 2 * np.pi / n * 1.5
        R[i] = rad[sel].max() if sel.any() else np.nan
    ok = ~np.isnan(R)
    R = np.interp(th, th[ok], R[ok], period=2 * np.pi)
    for _ in range(smooth):
        R = (np.roll(R, 1) + 2 * R + np.roll(R, -1)) / 4
    R = R + proud
    verts, faces = [], []
    for i, t in enumerate(th):
        rdir = np.array([np.cos(t), np.sin(t)])
        for j in range(m):
            s = 2 * np.pi * j / m
            p = np.zeros(3)
            p[axis] = x + tube * np.sin(s)
            p[o] = c[o] + rdir * (R[i] + tube * np.cos(s))
            verts.append(p)
    for i in range(n):
        for j in range(m):
            a, b = i * m + j, i * m + (j + 1) % m
            a2, b2 = ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m
            faces.append([a, a2, b2, b])
    return np.array(verts), faces


def push_out(V: np.ndarray, leg: np.ndarray, z0: float, z1: float, clear: float, slab: float = 1.0, bins: int = 36):
    """Step L: a boot's shaft pushed out to the leg: every vertex between z0 and z1 lies at least `clear` cm out
    from the leg's surface along its direction from the leg's centre (the leg's points within `slab` of its height:
    their box's middle, their outermost radius per angle bin). Returns (vertices, the largest push in cm)."""
    V = np.asarray(V, float).copy()
    leg = np.asarray(leg, float)
    worst = 0.0
    for i in np.where((V[:, 2] >= z0) & (V[:, 2] <= z1))[0]:
        L = leg[np.abs(leg[:, 2] - V[i, 2]) <= slab]
        if len(L) < 8:
            continue
        c = (L[:, :2].min(0) + L[:, :2].max(0)) / 2
        q = L[:, :2] - c
        la = np.arctan2(q[:, 1], q[:, 0])
        p = V[i, :2] - c
        r, a = float(np.hypot(*p)), float(np.arctan2(p[1], p[0]))
        d = np.abs((la - a + np.pi) % (2 * np.pi) - np.pi)
        sel = d < np.pi / bins * 2
        if not sel.any():
            continue
        need = float(np.hypot(q[sel, 0], q[sel, 1]).max()) + clear
        if r < need:
            V[i, :2] = c + p / max(r, 1e-9) * need
            worst = max(worst, need - r)
    return V, worst


def buckle_box(belt: np.ndarray, w: float, h: float, proud: float, inset: float = 0.3):
    """Step L: the buckle, a raised block on the belt's front: w x h, its back 0.4 cm inside the belt's front at x 0,
    its front `proud` cm out of it, the front face inset by `inset` all round (a bevelled block). (verts, faces)."""
    B = np.asarray(belt, float)
    mid = B[np.abs(B[:, 0]) < w / 2]
    yf = float(mid[:, 1].min())
    zc = float((B[:, 2].min() + B[:, 2].max()) / 2)
    yb, yo = yf + 0.4, yf - proud
    v = []
    for y, dx, dz in ((yb, w / 2, h / 2), (yo, w / 2 - inset, h / 2 - inset)):
        v += [(-dx, y, zc - dz), (dx, y, zc - dz), (dx, y, zc + dz), (-dx, y, zc + dz)]
    f = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return np.array(v), f
