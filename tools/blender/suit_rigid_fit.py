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


def ring_remap(V: np.ndarray, cy: float, z_bot: float, z_top: float, inner_bot, inner_top, wall: float,
               upright: bool = False):
    """Step L: a ring (centred, z up) drawn onto a new opening: its height to z_bot..z_top; each vertex's elliptic
    radius (over the ring's own box) taken from the least of its height band (the inner face) and mapped so the inner
    face lies on the opening's ellipse at that height (inner_bot to inner_top: half axes (a, b), linear in z) and the
    outermost point `wall` cm out from it; directions kept. Step M, `upright`: each height band's own outermost point
    lies `wall` out (not the whole ring's), so the outer face stands upright instead of following the Meshy skirt.
    Returns the new vertices."""
    V = np.asarray(V, float)
    c = (V.min(0) + V.max(0)) / 2
    h = (V.max(0) - V.min(0)) / 2
    q = (V[:, :2] - c[:2]) / h[:2]
    rho = np.hypot(q[:, 0], q[:, 1])
    phi = np.arctan2(q[:, 1], q[:, 0])
    u = (V[:, 2] - V[:, 2].min()) / max(2 * h[2], 1e-9)                     # 0 bottom .. 1 top
    bins = np.minimum((u * 8).astype(int), 7)
    rin = np.array([np.percentile(rho[bins == b], 2) if (bins == b).any() else rho.min() for b in range(8)])
    if upright:
        rout = np.array([np.percentile(rho[bins == b], 98) if (bins == b).any() else rho.max() for b in range(8)])
        t = np.clip((rho - rin[bins]) / np.maximum(rout[bins] - rin[bins], 1e-9), 0.0, 1.0)
    else:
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


def smoothstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def radial(P: np.ndarray, c, z: float, slab: float, th: np.ndarray) -> np.ndarray:
    """Step M: per angle th round the vertical axis through c (x, y), the outermost radius of the points P within
    `slab` of height z (each angle takes the points within 1.5 bins of it); NaN where none."""
    Q = P[np.abs(P[:, 2] - z) <= slab]
    out = np.full(len(th), np.nan)
    if not len(Q):
        return out
    q = Q[:, :2] - np.asarray(c, float)
    a, r = np.arctan2(q[:, 1], q[:, 0]), np.hypot(q[:, 0], q[:, 1])
    w = 2 * np.pi / len(th) * 1.5
    for i, t in enumerate(th):
        sel = np.abs((a - t + np.pi) % (2 * np.pi) - np.pi) < w
        if sel.any():
            out[i] = r[sel].max()
    return out


def _round(R: np.ndarray, th: np.ndarray, dil: int = 2, smooth: int = 3) -> np.ndarray:
    """NaNs filled round the circle, a max filter over +-dil angles, then `smooth` circular [1 2 1] passes."""
    ok = ~np.isnan(R)
    if not ok.any():
        return R
    R = np.interp(th, th[ok], R[ok], period=2 * np.pi)
    R = np.max([np.roll(R, k) for k in range(-dil, dil + 1)], axis=0)
    for _ in range(smooth):
        R = (np.roll(R, 1) + 2 * R + np.roll(R, -1)) / 4
    return R


def shaft_tube(legs, foot: np.ndarray, zc: float, top: float, overlap: float = 1.5, ramp: float = 3.0,
               dz: float = 0.5, n: int = 72, cuff_h: float = 2.0, cuff_proud: float = 0.35, lip_clear: float = 0.2,
               lip_depth: float = 1.0, rim_cover: float = 0.1, foot_in: float = 0.25):
    """Step M: a boot's shaft as a scripted tube round the lower leg (the Meshy boot keeps its foot, cut at zc).
    legs: [(points, clear), ...] (body A's leg first: its box's middle over zc..top is the tube's vertical axis);
    each level's radius per angle is the legs' outermost + their clear, rounded, then the largest of every level above
    it (a straight shaft, never narrower below than above: the shin can never leave it downwards). Over `ramp` above
    zc it flares out to cover the foot's cut rim (the foot's outermost at zc + rim_cover); below zc it goes down
    `overlap` inside the foot (the foot's outermost - foot_in), hidden. The top cuff_h stands cuff_proud proud, and a
    lip turns in to the legs' outermost + lip_clear and down lip_depth. Faces wind outward.
    Returns (verts, quad faces, the wall's face count (the first faces), the tube's axis (x, y))."""
    B = np.asarray(legs[0][0], float)
    s = (B[:, 2] >= zc) & (B[:, 2] <= top)
    c = (B[s, :2].min(0) + B[s, :2].max(0)) / 2
    th = np.linspace(-np.pi, np.pi, n, endpoint=False)
    ztop = top - cuff_h
    up = np.unique(np.round(np.concatenate([np.arange(zc, top, dz), [ztop, ztop + 0.15, top]]), 4))
    up = up[(up >= zc) & (up <= top)]
    low = np.round(np.arange(zc - overlap, zc - 1e-6, dz), 4)

    def need(z):
        rs = [radial(np.asarray(P, float), c, z, 0.6, th) + cl for P, cl in legs]
        R = np.nanmax(np.vstack(rs), axis=0) if not np.all(np.isnan(rs)) else np.full(n, np.nan)
        return R

    Rn = np.array([_round(need(z), th) for z in up])
    for k in range(len(up) - 2, -1, -1):              # straight: no level narrower than one above it
        Rn[k] = np.maximum(Rn[k], Rn[k + 1])
    rf0 = _round(radial(foot, c, zc, 0.4, th), th, dil=1)
    flare = np.clip(rf0 + rim_cover - Rn[0], 0.0, None)
    rows = []
    for k, z in enumerate(up):
        R = Rn[k] + flare * (1 - smoothstep((z - zc) / ramp))
        if z > ztop + 0.1:
            R = R + cuff_proud
        rows.append((z, R))
    lows = []
    for z in low:
        rf = _round(radial(foot, c, z, 0.4, th), th, dil=0)
        nr = need(z)
        R = np.minimum(rows[0][1], rf - foot_in)
        R = np.where(np.isnan(nr), R, np.maximum(R, nr - [l[1] for l in legs][0]))
        lows.append((z, np.where(np.isnan(R), rows[0][1], R)))
    wall = lows + rows
    lr = np.nanmax(np.vstack([radial(np.asarray(P, float), c, top, 1.0, th) for P, _ in legs]), axis=0)
    lip = _round(lr, th, dil=1, smooth=2) + lip_clear
    allrows = wall + [(top, lip), (top - lip_depth, lip)]
    V = np.array([[c[0] + R[i] * np.cos(t), c[1] + R[i] * np.sin(t), z] for z, R in allrows
                  for i, t in enumerate(th)])
    F = []
    for k in range(len(allrows) - 1):
        for i in range(n):
            j = (i + 1) % n
            F.append([k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i])
    return V, F, (len(wall) - 1) * n, (float(c[0]), float(c[1]))


def push_field(V: np.ndarray, leg: np.ndarray, clear: float, rad: float = 1.0, cell: float = 0.5, dil: int = 3,
               blur: int = 2):
    """Step M: a knee pad moved forward (-y) off the leg by a smooth field over x, z: each vertex needs to lie
    `clear` in front of the leg's front (the least y of the leg's points within `rad` in x, z); the field is the
    cells' largest need, max-filtered over `dil` cells and box-blurred `blur` times (so it never falls under a need),
    and every vertex (front and back alike: the pad bends, its thickness kept) moves by it, bilinear. Returns
    (vertices, the largest move in cm)."""
    V = np.asarray(V, float).copy()
    L = np.asarray(leg, float)
    needv = np.zeros(len(V))
    for i, p in enumerate(V):
        sel = np.hypot(L[:, 0] - p[0], L[:, 2] - p[2]) <= rad
        if sel.any():
            needv[i] = max(0.0, p[1] - (float(L[sel, 1].min()) - clear))
    if needv.max() <= 0:
        return V, 0.0
    x0, z0 = V[:, 0].min() - cell, V[:, 2].min() - cell
    nx = int(np.ceil((V[:, 0].max() - x0) / cell)) + 2
    nz = int(np.ceil((V[:, 2].max() - z0) / cell)) + 2
    G = np.zeros((nx, nz))
    ix = ((V[:, 0] - x0) / cell).astype(int)
    iz = ((V[:, 2] - z0) / cell).astype(int)
    np.maximum.at(G, (ix, iz), needv)
    Gp = np.pad(G, dil, mode="edge")
    G = np.max([Gp[dil + a:dil + a + nx, dil + b:dil + b + nz] for a in range(-dil, dil + 1)
                for b in range(-dil, dil + 1)], axis=0)
    for _ in range(blur):
        Gp = np.pad(G, 1, mode="edge")
        G = sum(Gp[1 + a:1 + a + nx, 1 + b:1 + b + nz] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9.0
    fx, fz = (V[:, 0] - x0) / cell - 0.5, (V[:, 2] - z0) / cell - 0.5
    i0, k0 = np.clip(np.floor(fx).astype(int), 0, nx - 2), np.clip(np.floor(fz).astype(int), 0, nz - 2)
    u, w = np.clip(fx - i0, 0, 1), np.clip(fz - k0, 0, 1)
    p = (G[i0, k0] * (1 - u) * (1 - w) + G[i0 + 1, k0] * u * (1 - w) + G[i0, k0 + 1] * (1 - u) * w
         + G[i0 + 1, k0 + 1] * u * w)
    V[:, 1] -= p
    return V, float(p.max())
