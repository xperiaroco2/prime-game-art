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


def lathe_profile(wall: float, h: float, r_top: float = 0.7, r_in: float = 0.3, chamfer: float = 0.2,
                  k: int = 5, step: float = 0.4, round_in: float = 0.0) -> np.ndarray:
    """Step N: the scripted ring's cross-section as a closed loop of (d, z) in cm, d out from the opening (0 the
    inner face, `wall` the outer face), z from the ring's bottom (0) to its top (h): the inner face up, a small round
    (r_in) into the flat top, a large round (r_top) down into the upright outer face, a `chamfer` at the outer bottom,
    the flat bottom back in. Counter-clockwise seen with d right and z up (faces lathed from it wind outward)."""
    if round_in > 0.0:
        # step Q: a rounded, torus-like ring: the inner face upright, the outer one half of an ellipse from the top's
        # inner edge (round_in out from the opening) out to `wall` at mid height and back in at the bottom, so its
        # outline curves top and bottom instead of standing as a straight-sided cylinder
        pts = [(0.0, 0.0), (0.0, h)]
        for a in np.linspace(np.pi / 2, -np.pi / 2, 4 * k + 1):
            pts.append((round_in + (wall - round_in) * np.cos(a), h / 2 + h / 2 * np.sin(a)))
        pts = pts[:-1] + [(round_in, 0.0)]
        k = 0
    else:
        pts = [(0.0, 0.0), (0.0, h - r_in)]
    for a in np.linspace(np.pi, np.pi / 2, k + 1)[1:] if k else []:   # the inner top round
        pts.append((r_in + r_in * np.cos(a), h - r_in + r_in * np.sin(a)))
    if k:
        for a in np.linspace(np.pi / 2, 0.0, k + 1):              # the outer top round
            pts.append((wall - r_top + r_top * np.cos(a), h - r_top + r_top * np.sin(a)))
        pts += [(wall, chamfer), (wall - chamfer, 0.0)]
    P = np.array(pts, float)
    keep = np.ones(len(P), bool)
    keep[1:] = np.hypot(*(P[1:] - P[:-1]).T) > 1e-6
    P = P[keep]
    Q = []                                                       # long sides split to `step` (rows for the band)
    for a, b in zip(P, np.roll(P, -1, axis=0)):
        m = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
        Q += [a + (b - a) * i / m for i in range(m)]
    return np.array(Q)[::-1]


def lathe_ring(cy: float, z_bot: float, z_top: float, inner_bot, inner_top, wall: float, r_top: float = 0.7,
               r_in: float = 0.3, chamfer: float = 0.2, n: int = 96, round_in: float = 0.0):
    """Step N: a scripted lathe ring on the fitted opening (inner_bot to inner_top: the opening's half axes (a, b) at
    z_bot and z_top, linear in z, centred on x 0, y cy). Its outer face is one upright ellipse, the opening's largest
    half axes + `wall`, so it stands straight however the opening narrows upward; its cross-section lathe_profile.
    Returns (verts, quad faces)."""
    ib, it = np.asarray(inner_bot, float), np.asarray(inner_top, float)
    h = z_top - z_bot
    out = np.maximum(ib, it) + wall
    prof = lathe_profile(wall, h, r_top, r_in, chamfer, round_in=round_in)
    th = np.linspace(-np.pi, np.pi, n, endpoint=False)
    V = []
    for d, z in prof:
        u = z / h
        a = ib * (1 - u) + it * u
        s = d / wall
        ax = a + s * (out - a)                                   # 0: the opening, 1: the upright outer face
        for t in th:
            V.append((ax[0] * np.cos(t), cy + ax[1] * np.sin(t), z_bot + z))
    m = len(prof)
    F = []
    for k in range(m):
        k2 = (k + 1) % m
        for i in range(n):
            j = (i + 1) % n
            F.append([k * n + i, k * n + j, k2 * n + j, k2 * n + i])
    return np.array(V), F


def band_loop(V: np.ndarray, axis: int, at: float, tube: float, proud: float = 0.0, n: int = 72, m: int = 8,
              smooth: int = 3, slab=None):
    """Step L: a clean glowing band round a part: a tube of radius `tube` whose centre line runs round the part's
    outer face at the share `at` of its extent along `axis` (the part's outermost radius per angle within one tube
    width of that plane, circularly smoothed `smooth` times, + `proud`), so it reads as one even line. Returns
    (verts, quad faces). Step R: `slab` (cm) the plane's reach instead (a round ring's top: its radius there, not the
    wider one below it)."""
    V = np.asarray(V, float)
    o = [i for i in range(3) if i != axis]
    c = (V.min(0) + V.max(0)) / 2
    a0, a1 = V[:, axis].min(), V[:, axis].max()
    x = a0 + at * (a1 - a0)
    sl = V[np.abs(V[:, axis] - x) <= (max(tube, 0.15 * (a1 - a0)) if slab is None else float(slab))]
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
               blur: int = 2, F=None, smooth: int = 0, bilinear: bool = False):
    """Step M2: a knee pad's back hollowed to the leg: the leg's front (its least y) on an x, z grid of `cell` cm
    (each cell the least y of the leg's points within `rad`), min-filtered over `dil` cells and box-blurred `blur`
    times (a smooth surface, never behind the leg's own front), and every pad vertex behind it less `clear` moved
    forward (-y) onto it; the vertices in front stay (the dome's front kept, its back and rims fitted to the knee).
    Step N: `bilinear` reads the surface between cells (no stair steps), and with the faces F, `smooth` passes of
    Laplacian smoothing on the moved vertices, each clamped back in front of the surface (a smooth rim, no torn edge).
    Returns (vertices, the largest move in cm)."""
    V = np.asarray(V, float).copy()
    L = np.asarray(leg, float)
    x0, z0 = V[:, 0].min() - 2 * cell, V[:, 2].min() - 2 * cell
    nx = int(np.ceil((V[:, 0].max() - x0) / cell)) + 3
    nz = int(np.ceil((V[:, 2].max() - z0) / cell)) + 3
    G = np.full((nx, nz), np.inf)
    for a in range(nx):
        for b in range(nz):
            cx, cz = x0 + (a + 0.5) * cell, z0 + (b + 0.5) * cell
            sel = np.hypot(L[:, 0] - cx, L[:, 2] - cz) <= rad
            if sel.any():
                G[a, b] = L[sel, 1].min()
    Gp = np.pad(G, dil, mode="edge")
    G = np.min([Gp[dil + a:dil + a + nx, dil + b:dil + b + nz] for a in range(-dil, dil + 1)
                for b in range(-dil, dil + 1)], axis=0)
    for _ in range(blur):
        Gp = np.pad(G, 1, mode="edge")
        G = sum(Gp[1 + a:1 + a + nx, 1 + b:1 + b + nz] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9.0
    ix = np.clip(((V[:, 0] - x0) / cell).astype(int), 0, nx - 1)
    iz = np.clip(((V[:, 2] - z0) / cell).astype(int), 0, nz - 1)
    if not bilinear:
        tgt = G[ix, iz] - clear
    else:                                                        # step N: no stair steps on the hollowed rim
        Gf = np.where(np.isfinite(G), G, np.nan)
        fx = np.clip((V[:, 0] - x0) / cell - 0.5, 0, nx - 1.001)
        fz = np.clip((V[:, 2] - z0) / cell - 0.5, 0, nz - 1.001)
        a0, b0 = fx.astype(int), fz.astype(int)
        ta, tb = fx - a0, fz - b0
        q = [Gf[a0, b0], Gf[a0 + 1, b0], Gf[a0, b0 + 1], Gf[a0 + 1, b0 + 1]]
        lin = (q[0] * (1 - ta) + q[1] * ta) * (1 - tb) + (q[2] * (1 - ta) + q[3] * ta) * tb
        lo = np.nanmin(np.vstack(q), axis=0)
        tgt = np.where(np.isnan(lin), lo, lin) - clear
        tgt = np.where(np.isnan(tgt), np.inf, tgt)
    mv = np.where(np.isfinite(tgt), np.clip(V[:, 1] - tgt, 0.0, None), 0.0)
    V[:, 1] -= mv
    if F is not None and smooth:                                 # step N: the move spread over the mesh (no torn rim)
        E = np.array([(f[i - 1], f[i]) for f in F for i in range(len(f))], dtype=np.int64)
        E = np.vstack([E, E[:, ::-1]])
        deg = np.bincount(E[:, 0], minlength=len(V)).astype(float)
        m = mv.copy()
        for _ in range(smooth):                                   # never less than the clamp's own move
            nbm = np.bincount(E[:, 0], weights=m[E[:, 1]], minlength=len(V)) / np.maximum(deg, 1.0)
            m = np.maximum(mv, np.where(deg > 0, 0.5 * m + 0.5 * nbm, m))
        V[:, 1] -= m - mv
    return V, float(mv.max())


def knee_shield(leg: np.ndarray, cz: float, w: float, h: float, t: float, t_edge: float, clear: float,
                p: float = 2.6, ridge_at: float = 0.56, ridge_cm: float = 0.22, ridge_w: float = 0.55, n: int = 64,
                m: int = 14, k: int = 6, cell: float = 0.5, rad: float = 1.2, blur: int = 3, front: bool = False,
                dx: float = 0.0, wrap: float = 0.0, rim: float = 0.0, rim_w: float = 0.12,
                hug=None):
    """Step N: a scripted knee pad, a tall rounded shield on the knee (the concept's): its outline a superellipse
    (exponent p) w across and h tall round (the leg's middle x at cz, cz), seen from the front (-y); its back
    `clear` in front of the leg's front surface (the least y of the leg's points within `rad` on an x, z grid of
    `cell`, rows filled sideways past the leg, box-blurred `blur` times), so it hugs the knee; its front domed from
    t_edge at the rim to t in the middle, a horizontal groove ridge_cm deep and ridge_w wide at the share ridge_at of
    its height splitting an upper and a lower part; the rim rounded (a half round t_edge across). One closed mesh of
    quads and pole fans, faces winding outward. Step O: `front` centres it on the knee's front (the mean x of the
    band's foremost cm) instead of the leg's middle, and `dx` moves it that far toward the body's middle. Returns (verts, faces)."""
    L = np.asarray(leg, float)
    band = L[np.abs(L[:, 2] - cz) < 2.0]
    cx = float((band[:, 0].min() + band[:, 0].max()) / 2)
    if front:                                                    # step O: on the knee's front (its foremost cm)
        cx = float(band[band[:, 1] < band[:, 1].min() + 1.0, 0].mean())
    cx -= float(np.sign(cx)) * dx                                # step O: dx cm toward the body's middle
    x0, z0 = cx - w / 2 - 2.0, cz - h / 2 - 2.0
    nx, nz = int(np.ceil((w + 4.0) / cell)) + 1, int(np.ceil((h + 4.0) / cell)) + 1
    xs, zs = x0 + np.arange(nx) * cell, z0 + np.arange(nz) * cell
    G = np.full((nx, nz), np.nan)
    for a, x in enumerate(xs):
        for b, z in enumerate(zs):
            sel = np.hypot(L[:, 0] - x, L[:, 2] - z) <= rad
            if sel.any():
                G[a, b] = L[sel, 1].min()
    for b in range(nz):                                          # past the leg's sides: the row's edge value
        ok = ~np.isnan(G[:, b])
        G[:, b] = np.interp(xs, xs[ok], G[ok, b]) if ok.any() else np.nan
        if wrap > 0.0 and ok.any():                              # step Q: ... curving back round the knee's sides
            lo_, hi_ = xs[ok].min(), xs[ok].max()
            G[:, b] += wrap * (np.maximum(lo_ - xs, 0.0) ** 2 + np.maximum(xs - hi_, 0.0) ** 2)
    for a in range(nx):
        ok = ~np.isnan(G[a])
        G[a] = np.interp(zs, zs[ok], G[a, ok])
    G0 = G.copy()
    Gp = np.pad(G, 2, mode="edge")                               # a min filter first: the blur never goes behind
    G = np.min([Gp[2 + a:2 + a + nx, 2 + b:2 + b + nz] for a in range(-2, 3) for b in range(-2, 3)], axis=0)
    for _ in range(blur):
        Gp = np.pad(G, 1, mode="edge")
        G = sum(Gp[1 + a:1 + a + nx, 1 + b:1 + b + nz] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9.0
    if hug is not None:                                          # step Q: never more than hug in front of the leg
        G = np.maximum(G, G0 - float(hug))

    def surf(x, z):                                              # bilinear on the grid
        fx = np.clip((x - x0) / cell, 0, nx - 1.001)
        fz = np.clip((z - z0) / cell, 0, nz - 1.001)
        a, b = fx.astype(int), fz.astype(int)
        u, v = fx - a, fz - b
        return ((G[a, b] * (1 - u) + G[a + 1, b] * u) * (1 - v) + (G[a, b + 1] * (1 - u) + G[a + 1, b + 1] * u) * v)

    th = np.linspace(-np.pi, np.pi, n, endpoint=False)
    cs, sn = np.cos(th), np.sin(th)
    ox = np.sign(cs) * np.abs(cs) ** (2 / p) * w / 2             # the outline's unit-to-rim offsets
    oz = np.sign(sn) * np.abs(sn) ** (2 / p) * h / 2

    def at(u, extra=0.0):
        sc = u + extra / np.maximum(np.hypot(ox, oz), 1e-6)
        x, z = cx + sc * ox, cz + sc * oz
        return x, z, surf(x, z) - clear

    def front(u):
        x, z, yb = at(u)
        zz = (z - (cz - h / 2)) / h
        dome = t_edge + (t - t_edge) * np.sqrt(np.clip(1 - u ** 2, 0, 1))
        dome = dome - ridge_cm * np.exp(-(((zz - ridge_at) * h) / ridge_w) ** 2) * np.clip(1 - u ** 2, 0, 1) ** 0.25
        dome = dome + rim * np.exp(-((1.0 - u) / rim_w) ** 2)    # step Q: a raised rim round its edge
        return np.stack([x, yb - dome, z], axis=1)

    rows = [front(u) for u in np.linspace(1.0 / m, 1.0, m)]      # the front, the centre out
    for ph in np.linspace(0.0, np.pi, k + 1)[1:-1]:              # the rim's half round, front to back
        x, z, yb = at(1.0, t_edge / 2 * np.sin(ph))
        rows.append(np.stack([x, yb - t_edge * (1 + np.cos(ph)) / 2, z], axis=1))
    for u in np.linspace(1.0, 1.0 / m, m):                       # the back, the rim in
        x, z, yb = at(u)
        rows.append(np.stack([x, yb, z], axis=1))
    xc, zc_ = np.array([cx]), np.array([cz])
    cf = np.array([[cx, float(surf(xc, zc_)[0]) - clear - t, cz]])
    cb = np.array([[cx, float(surf(xc, zc_)[0]) - clear, cz]])
    V = np.vstack([cf] + rows + [cb])
    F = []
    for i in range(n):                                           # the front pole's fan
        j = (i + 1) % n
        F.append([0, 1 + j, 1 + i])
    for r in range(len(rows) - 1):
        for i in range(n):
            j = (i + 1) % n
            a, b = 1 + r * n, 1 + (r + 1) * n
            F.append([a + i, a + j, b + j, b + i])
    last, cbi = 1 + (len(rows) - 1) * n, len(V) - 1
    for i in range(n):
        j = (i + 1) % n
        F.append([cbi, last + i, last + j])
    return V, [f[::-1] for f in F]                                # wound outward


def leg_axis(leg: np.ndarray, z0: float, z1: float, dz: float = 1.0):
    """Step R: the leg's own axis over z0..z1: a straight line through the middles (x, y) of its 1 cm slices,
    least squares in z. Returns a function z -> (x, y) (arrays)."""
    L = np.asarray(leg, float)
    zs, cs = [], []
    for z in np.arange(z0, z1 + 1e-6, dz):
        Q = L[np.abs(L[:, 2] - z) <= dz / 2]
        if len(Q) >= 8:
            zs.append(z)
            cs.append((Q[:, :2].min(0) + Q[:, :2].max(0)) / 2)
    zs, cs = np.array(zs), np.array(cs)
    A = np.stack([np.ones_like(zs), zs - zs.mean()], axis=1)
    coef = np.linalg.lstsq(A, cs, rcond=None)[0]
    zm = float(zs.mean())
    return lambda z: coef[0] + np.multiply.outer(np.asarray(z, float) - zm, coef[1])


def knee_wrap(leg: np.ndarray, cz: float, h: float, arc_deg: float, t: float, t_edge: float, clear: float,
              p: float = 3.5, turn_deg: float = 0.0, n: int = 64, m: int = 10, k: int = 6, z_max_cm: float = 1.0,
              axis=None, dome_pow: float = 4.0, smooth: int = 3):
    """Step R (the critics: flat black plates standing off the knee, a blocker): a knee shell as a section of a
    cylinder round the leg's own axis (leg_axis), not a plate: its outline a superellipse (exponent p) arc_deg round
    the axis and h tall, centred on the leg's front (-y) turned turn_deg toward the body's middle, at height cz; its
    back `clear` off the leg's outermost radius per angle (rounded round the circle, the largest within z_max_cm up
    or down, so the knee's bumps never pass it), its front t further out in the middle, t_edge at the rim, a half
    round rim. One closed mesh, faces winding outward. Returns (verts, faces)."""
    L = np.asarray(leg, float)
    ax = axis or leg_axis(L, cz - h / 2 - 3.0, cz + h / 2 + 3.0)
    sg = 1.0 if L[:, 0].mean() > 0 else -1.0
    phf = -np.pi / 2 - sg * np.radians(turn_deg)                # front (-y), turned toward x 0
    th = np.linspace(-np.pi, np.pi, 144, endpoint=False)
    zg = np.arange(cz - h / 2 - 2.0, cz + h / 2 + 2.01, 0.5)
    R = np.array([_round(radial(L, ax(z), z, 1.0, th), th, dil=2, smooth=smooth) for z in zg])
    ok = ~np.isnan(R).any(axis=1)                                # the suit leg's rings lie about 1.75 cm apart:
    if not ok.any():                                             # a level between them takes its neighbours'
        raise ValueError("knee_wrap: no leg points round the knee")
    R = np.array([np.interp(zg, zg[ok], R[ok, j]) for j in range(len(th))]).T
    w = int(round(z_max_cm / 0.5))
    Rp = np.pad(R, ((w, w), (0, 0)), mode="edge")
    R = np.max([Rp[w + a:w + a + len(zg)] for a in range(-w, w + 1)], axis=0)
    for _ in range(3):                                            # smooth along z, never inside the max
        Rs = np.pad(R, ((1, 1), (0, 0)), mode="edge")
        R = np.maximum(R, (Rs[:-2] + 2 * Rs[1:-1] + Rs[2:]) / 4)
    rmean = float(np.nanmean(R))

    def rad(ph, z):
        fz = np.clip((z - zg[0]) / 0.5, 0, len(zg) - 1.001)
        b, v = fz.astype(int), fz - fz.astype(int)
        col = [np.interp(ph, th, R[j], period=2 * np.pi) for j in range(len(zg))]
        col = np.array(col)                                       # (nz, len(ph))
        i = np.arange(len(ph))
        return col[b, i] * (1 - v) + col[b + 1, i] * v

    tt = np.linspace(-np.pi, np.pi, n, endpoint=False)
    cs, sn = np.cos(tt), np.sin(tt)
    A = np.radians(arc_deg) / 2
    oph = np.sign(cs) * np.abs(cs) ** (2 / p) * A                 # the outline in (angle, z)
    oz = np.sign(sn) * np.abs(sn) ** (2 / p) * h / 2

    def pt(u, extra=0.0, out=0.0):
        sc = u + extra / np.maximum(np.hypot(oph * rmean, oz), 1e-6)
        ph, z = phf + sc * oph, cz + sc * oz
        r = rad(ph, z) + clear + out
        c = ax(z)
        return np.stack([c[:, 0] + r * np.cos(ph), c[:, 1] + r * np.sin(ph), z], axis=1)

    def dome(u):
        return t_edge + (t - t_edge) * np.sqrt(np.clip(1 - u ** dome_pow, 0, 1))

    rows = [pt(u, out=dome(u)) for u in np.linspace(1.0 / m, 1.0, m)]
    for ph_ in np.linspace(0.0, np.pi, k + 1)[1:-1]:              # the rim's half round, outside to inside
        rows.append(pt(1.0, t_edge / 2 * np.sin(ph_), t_edge * (1 + np.cos(ph_)) / 2))
    for u in np.linspace(1.0, 1.0 / m, m):
        rows.append(pt(u))
    c0 = ax(np.array([cz]))[0]
    r0 = float(rad(np.array([phf]), np.array([cz]))[0]) + clear
    cf = np.array([[c0[0] + (r0 + t) * np.cos(phf), c0[1] + (r0 + t) * np.sin(phf), cz]])
    cb = np.array([[c0[0] + r0 * np.cos(phf), c0[1] + r0 * np.sin(phf), cz]])
    V = np.vstack([cf] + rows + [cb])
    F = []
    for i in range(n):
        j = (i + 1) % n
        F.append([0, 1 + j, 1 + i])
    for r in range(len(rows) - 1):
        for i in range(n):
            j = (i + 1) % n
            a, b = 1 + r * n, 1 + (r + 1) * n
            F.append([a + i, a + j, b + j, b + i])
    last, cbi = 1 + (len(rows) - 1) * n, len(V) - 1
    for i in range(n):
        j = (i + 1) % n
        F.append([cbi, last + i, last + j])
    # outward: the front pole's fan normal should point away from the axis
    v0, v1, v2 = V[F[0][0]], V[F[0][1]], V[F[0][2]]
    nrm = np.cross(v1 - v0, v2 - v0)
    if np.dot(nrm, np.array([np.cos(phf), np.sin(phf), 0.0])) < 0:
        F = [f[::-1] for f in F]
    return V, F


def knee_wrap_pair(leg: np.ndarray, cz: float, h_top: float, h_low: float, gap: float, arc_deg: float, t: float,
                   t_edge: float, clear: float, **kw):
    """Step R: the knee shell in two segments, an upper rim h_top tall over a lower cap h_low tall, `gap` apart, the
    pair centred at cz; one shared axis. Returns (verts, faces) of both."""
    L = np.asarray(leg, float)
    tot = h_top + gap + h_low
    ax = leg_axis(L, cz - tot / 2 - 3.0, cz + tot / 2 + 3.0)
    lo_c = cz - tot / 2 + h_low / 2
    hi_c = cz + tot / 2 - h_top / 2
    # the rim's half round reaches t_edge / 2 past the outline: each outline that much smaller, so the segments' own
    # heights are h_top and h_low and the gap between them is `gap`
    V1, F1 = knee_wrap(L, hi_c, h_top - t_edge, arc_deg, t, t_edge, clear, axis=ax, **kw)
    V2, F2 = knee_wrap(L, lo_c, h_low - t_edge, arc_deg, t, t_edge, clear, axis=ax, **kw)
    return np.vstack([V1, V2]), F1 + [[i + len(V1) for i in f] for f in F2]


def knee_split(leg: np.ndarray, seam: float, overlap: float, low: dict, top: dict, clear: float, **kw):
    """Step V (both critics: flat plain ovals stuck on, no segment line; the single pad rigid on LowerLeg lifted 7 cm
    off the thigh as the knee bent): the knee pad as TWO rigid pieces on one leg axis, each a knee_wrap shell round the
    front and both sides with its back `clear` off the suit leg: an upper segment (top: h, t, arc_deg) whose bottom
    sits overlap / 2 under the seam, rigid on UpperLeg, and a lower cap (low: h, t, arc_deg) whose top sits overlap / 2
    over it, rigid on LowerLeg. top["extra_cm"] stands the upper segment that much further out (over the cap's rim).
    Returns (verts, faces, the upper segment's vertex count, (the upper's bottom z, the cap's top z))."""
    L = np.asarray(leg, float)
    up_bot, cap_top = seam - overlap / 2, seam + overlap / 2
    t_edge = float(kw.pop("t_edge"))
    ax = leg_axis(L, cap_top - float(low["h"]) - 3.0, up_bot + float(top["h"]) + 3.0)
    Vu, Fu = knee_wrap(L, up_bot + float(top["h"]) / 2, float(top["h"]) - t_edge, float(top["arc_deg"]), float(top["t"]),
                       t_edge, clear + float(top.get("extra_cm", 0.0)), axis=ax, **kw)
    Vl, Fl = knee_wrap(L, cap_top - float(low["h"]) / 2, float(low["h"]) - t_edge, float(low["arc_deg"]),
                       float(low["t"]), t_edge, clear, axis=ax, **kw)
    return np.vstack([Vu, Vl]), Fu + [[i + len(Vu) for i in f] for f in Fl], len(Vu), (up_bot, cap_top)


def split_rows(rows: list[dict], n_upper: int) -> list[dict]:
    """Step V: each knee pad piece rigid on one bone: the first n_upper vertices (the upper segment) all on the leg's
    UpperLeg, the rest (the cap) all on its LowerLeg; the side from the rows' own LowerLeg or UpperLeg group."""
    names = [k for r in rows for k in r if k.endswith("LowerLeg") or k.endswith("UpperLeg")]
    if not names:
        raise ValueError("split_rows: no leg bone in the pad's rows")
    side = max(set(names), key=names.count).replace("LowerLeg", "").replace("UpperLeg", "")
    return [{side + ("UpperLeg" if i < n_upper else "LowerLeg"): 1.0} for i in range(len(rows))]


def knee_one(leg: np.ndarray, z_bot: float, z_top: float, arc_deg: float, t: float, t_edge: float, clear: float,
             grooves=(), groove_cm: float = 0.25, groove_w_cm: float = 0.5, n: int = 64, m: int = 10, **kw):
    """Step X (both critics on W: a small dome with a separate lobe above it, two blobs stuck on): ONE knee pad, a
    knee_wrap shell from z_bot to z_top (rim included) arc_deg round the front and sides, its back `clear` off the suit
    leg, domed to t in its middle; horizontal grooves (z of each) cut groove_cm deep into its front, groove_w_cm wide
    (a gaussian across), faded out over the outline's outer 12 % so the rim stays whole. The weights (rigid lower dome,
    skinned upper) are the caller's. Returns (verts, faces); vertex 0 the front pole, the last the back pole."""
    L = np.asarray(leg, float)
    ax = leg_axis(L, z_bot - 3.0, z_top + 3.0)
    V, F = knee_wrap(L, (z_bot + z_top) / 2, (z_top - z_bot) - t_edge, arc_deg, t, t_edge, clear, n=n, m=m, axis=ax,
                     **kw)
    V = np.array(V, float)
    nf = 1 + m * n                                              # the front pole and the m front rings
    u = np.concatenate([[0.0], np.repeat(np.linspace(1.0 / m, 1.0, m), n)])
    fade = np.clip((0.88 - u) / 0.12, 0.0, 1.0)
    rv = V[:nf, :2] - ax(V[:nf, 2])
    rn = rv / np.maximum(np.linalg.norm(rv, axis=1, keepdims=True), 1e-9)
    dep = np.zeros(nf)
    for zg in grooves:
        dep = np.maximum(dep, np.exp(-((V[:nf, 2] - float(zg)) / (groove_w_cm / 2)) ** 2))
    V[:nf, :2] -= rn * (groove_cm * dep * fade)[:, None]
    return V, F


def neighbours(F, n: int) -> list[np.ndarray]:
    """Step O: each vertex's neighbours along the polygons' edges."""
    nb = [set() for _ in range(n)]
    for f in F:
        for a, b in zip(f, list(f[1:]) + [f[0]]):
            nb[a].add(b)
            nb[b].add(a)
    return [np.fromiter(s, dtype=np.int64) for s in nb]


def crease_hold(V: np.ndarray, F, deg: float) -> np.ndarray:
    """Step O: 1 on the vertices of edges whose two faces turn by more than `deg` (a crease: the sole's lip, the toe
    box's edge), 0.5 on their neighbours, 0 elsewhere."""
    V = np.asarray(V, float)
    fn = []
    for f in F:
        p = V[list(f)]
        nv = np.cross(p[1] - p[0], p[-1] - p[0])
        fn.append(nv / (np.linalg.norm(nv) or 1.0))
    edge: dict = {}
    for k, f in enumerate(F):
        for a, b in zip(f, list(f[1:]) + [f[0]]):
            edge.setdefault((min(a, b), max(a, b)), []).append(k)
    hold = np.zeros(len(V))
    c = np.cos(np.radians(deg))
    for (a, b), fs in edge.items():
        if len(fs) == 2 and float(np.dot(fn[fs[0]], fn[fs[1]])) < c:
            hold[a] = hold[b] = 1.0
    nb = neighbours(F, len(V))
    soft = np.array([hold[i] < 1.0 and bool(len(nb[i])) and hold[nb[i]].max() >= 1.0 for i in range(len(V))])
    hold[soft] = 0.5
    return hold


def taubin(V: np.ndarray, F, passes: int, lam: float = 0.5, mu: float = -0.53, hold=None) -> np.ndarray:
    """Step O: Taubin smoothing (a shrink pass lam, an inflate pass mu: lumps go, the volume stays) with uniform
    weights; a vertex moves by (1 - hold) of its step (hold 1: fixed)."""
    V = np.asarray(V, float).copy()
    nb = neighbours(F, len(V))
    free = np.ones(len(V)) if hold is None else 1.0 - np.clip(np.asarray(hold, float), 0.0, 1.0)
    has = np.array([len(x) > 0 for x in nb])
    for _ in range(passes):
        for f in (lam, mu):
            L = np.zeros_like(V)
            L[has] = np.array([V[x].mean(axis=0) for x, h in zip(nb, has) if h]) - V[has]
            V += (f * free)[:, None] * L
    return V


def zipper(a, b) -> list[list[tuple[int, int]]]:
    """Step O: triangles joining two closed loops round one axis, in angle order (a, b: each loop's angles, sorted
    ascending in [-pi, pi)); each triangle three (loop, index) pairs, loop 0 = a, 1 = b. Every index is used."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    na, nb = len(a), len(b)
    j0 = int(np.argmin(np.abs((b - a[0] + np.pi) % (2 * np.pi) - np.pi)))
    ua = np.concatenate([a, [a[0] + 2 * np.pi]])
    ub = [b[j0] + 2 * np.pi * round((a[0] - b[j0]) / (2 * np.pi))]
    for k in range(1, nb + 1):
        x = b[(j0 + k) % nb]
        while x <= ub[-1]:
            x += 2 * np.pi
        ub.append(x)
    tris, i, j = [], 0, 0
    while i < na or j < nb:
        if j >= nb or (i < na and ua[i + 1] <= ub[j + 1]):
            tris.append([(0, i % na), (1, (j0 + j) % nb), (0, (i + 1) % na)])
            i += 1
        else:
            tris.append([(0, i % na), (1, (j0 + j) % nb), (1, (j0 + j + 1) % nb)])
            j += 1
    return tris


def boot_shaft(legs, loop: np.ndarray, z_loop: float, top: float, bridge: float, lift: float = 0.5,
               dz: float = 0.5, n: int = 72, cuff_h: float = 2.0, cuff_proud: float = 0.35, lip_clear: float = 0.2,
               lip_depth: float = 1.0, straight: bool = False, open_w: float = 0.0, taper: float = 0.0,
               top_clear: float | None = None):
    """Step O: a boot's shaft grown out of its foot's top opening (one mesh: no cut, no overlap, no step). The
    opening `loop` (its points at z_loop) gives the first row's radius per angle round the shaft's axis, `lift` above
    it; over the rows up to z_loop + bridge the radius eases (smoothstep) to the shaft's: from there to `top` each
    level's radius per angle is the legs' outermost + their clear, rounded, never narrower below than above (as
    shaft_tube). The top cuff_h stands cuff_proud proud, and a lip turns in to the legs' outermost + lip_clear and down
    lip_depth. Faces wind outward. Returns (verts, quad faces, the first shaft row (from z_loop + bridge), the wall's
    face count (rows up to the top, before the lip), the axis (x, y), the angles). Step T: `taper` > 0 draws the
    rows from cuff_h + taper under the top in to the suit leg (the last of `legs`) + top_clear (body A's + 0.3 at
    least), so the cuff hugs the ankle instead of flaring like a bucket.
    Step P: `straight`: every shaft row one section, upright from the bridge's top to the cuff (a boot's straight
    shaft, not a bootie's taper): per angle the widest the rows need, widened toward the opening by `open_w` (0: the
    legs' need only, 1: the opening's own radius) so the bridge below eases in without a ledge."""
    zb = z_loop + bridge
    B = np.asarray(legs[0][0], float)
    s = (B[:, 2] >= zb) & (B[:, 2] <= top)
    c = (B[s, :2].min(0) + B[s, :2].max(0)) / 2
    th = np.linspace(-np.pi, np.pi, n, endpoint=False)
    ztop = top - cuff_h
    up = np.unique(np.round(np.concatenate([np.arange(zb, top, dz), [ztop, ztop + 0.15, top]]), 4))
    up = up[(up >= zb) & (up <= top)]

    def need(z):
        rs = [radial(np.asarray(P, float), c, z, 0.6, th) + cl for P, cl in legs]
        return np.nanmax(np.vstack(rs), axis=0)

    Rn = np.array([_round(need(z), th) for z in up])
    for k in range(len(up) - 2, -1, -1):
        Rn[k] = np.maximum(Rn[k], Rn[k + 1])
    L = np.asarray(loop, float)
    ang = np.arctan2(L[:, 1] - c[1], L[:, 0] - c[0])
    o = np.argsort(ang)
    Rl = np.interp(th, ang[o], np.hypot(L[o, 0] - c[0], L[o, 1] - c[1]), period=2 * np.pi)
    if straight:                                                  # step P: one upright section
        Rs = Rn.max(axis=0)
        Rs = _round(np.maximum(Rs, Rs + open_w * (Rl - Rs)), th)
        Rn = np.tile(Rs, (len(up), 1))
    if taper > 0 and top_clear is not None:                       # step T: the top drawn in to a snug ankle cuff
        zc_ = top - cuff_h / 2
        rt = [radial(np.asarray(legs[-1][0], float), c, zc_, 1.0, th) + top_clear,
              radial(np.asarray(legs[0][0], float), c, zc_, 1.0, th) + 0.3]
        Rt = np.nanmax(np.vstack(rt), axis=0)
        Rt = _round(np.where(np.isnan(Rt), Rn[-1], Rt), th)
        for k, z in enumerate(up):
            t = float(smoothstep((z - (ztop - taper)) / taper))
            Rn[k] = Rn[k] + t * (np.minimum(Rt, Rn[k]) - Rn[k])
    z1 = z_loop + lift
    nbr = max(2, int(np.ceil((zb - z1) / dz)))
    rows = [(z1 + (zb - z1) * k / nbr, Rl + (Rn[0] - Rl) * smoothstep(k / nbr)) for k in range(nbr)]
    first = len(rows)
    for k, z in enumerate(up):
        R = Rn[k] + (cuff_proud if z > ztop + 0.1 else 0.0)
        rows.append((z, R))
    nwall_rows = len(rows)
    lr = np.nanmax(np.vstack([radial(np.asarray(P, float), c, top, 1.0, th) for P, _ in legs]), axis=0)
    lip = _round(lr, th, dil=1, smooth=2) + lip_clear
    rows += [(top, lip), (top - lip_depth, lip)]
    V = np.array([[c[0] + R[i] * np.cos(t), c[1] + R[i] * np.sin(t), z] for z, R in rows for i, t in enumerate(th)])
    F = []
    for k in range(len(rows) - 1):
        for i in range(n):
            j = (i + 1) % n
            F.append([k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i])
    return V, F, first, (nwall_rows - 1) * n, (float(c[0]), float(c[1])), th


def tuck_collar(TV, cy: float, zb: float, opening, margin: float, from_cm: float, full_cm: float):
    """Step P: the trunk's points round the neck pulled inside a snug ring: from full_cm under the ring's bottom zb
    up, inside its opening's ellipse (half axes `opening`, centred x 0, y cy) less `margin`; eased out (the clamp's
    limit growing to 4 times) down to from_cm under zb, so the shoulders rise into the ring with no skirt. Returns the
    new points and how many moved."""
    TV = np.asarray(TV, float).copy()
    a, b = float(opening[0]) - margin, float(opening[1]) - margin
    sel = np.where(TV[:, 2] > zb - from_cm)[0]
    t = smoothstep((TV[sel, 2] - (zb - from_cm)) / max(from_cm - full_cm, 1e-6))
    lim = 1.0 + 3.0 * (1.0 - t)
    p = TV[sel, :2] - np.array([0.0, cy])
    r = np.sqrt((p[:, 0] / a) ** 2 + (p[:, 1] / b) ** 2)
    k = np.where(r > lim, lim / np.maximum(r, 1e-12), 1.0)
    TV[sel, :2] = np.array([0.0, cy]) + p * k[:, None]
    return TV, int((k < 1.0).sum())


def snug_back(V: np.ndarray, F, leg: np.ndarray, clear: float, smooth: int = 20, dz: float = 1.0,
              dang: float = 8.0, max_in: float = 4.0, max_out: float = 1.0):
    """Step T (both critics, every probe: a flat disc standing off the leg with a gap): a pad's back fitted onto the
    leg row by row. Round the leg's axis (one centre per row of height dz, the mean of the leg points there), on a grid
    of rows dz apart and angles dang apart: the leg's outermost radius per cell and the pad's innermost vertex within
    one cell either side; the grid's wanted move (the leg + `clear` - that vertex) filled across empty cells,
    interpolated to every vertex (so the front keeps its thickness), clamped to max_in inward and max_out outward and
    smoothed over the mesh `smooth` times; every vertex moves along its radius. Returns (V, the largest move in cm,
    the back's largest gap after, cm)."""
    V = np.asarray(V, float)
    P = np.asarray(leg, float)
    zs = np.arange(V[:, 2].min() - dz, V[:, 2].max() + 2 * dz, dz)
    cen = np.array([P[np.abs(P[:, 2] - z) < dz, :2].mean(0) if (np.abs(P[:, 2] - z) < dz).sum() >= 8
                    else [np.nan, np.nan] for z in zs])
    okz = ~np.isnan(cen[:, 0])
    cen[:, 0] = np.interp(zs, zs[okz], cen[okz, 0])
    cen[:, 1] = np.interp(zs, zs[okz], cen[okz, 1])
    cv = np.stack([np.interp(V[:, 2], zs, cen[:, 0]), np.interp(V[:, 2], zs, cen[:, 1])], 1)
    cp = np.stack([np.interp(P[:, 2], zs, cen[:, 0]), np.interp(P[:, 2], zs, cen[:, 1])], 1)
    av = np.arctan2(V[:, 1] - cv[:, 1], V[:, 0] - cv[:, 0])
    rv = np.hypot(V[:, 0] - cv[:, 0], V[:, 1] - cv[:, 1])
    ap = np.arctan2(P[:, 1] - cp[:, 1], P[:, 0] - cp[:, 0])
    rp = np.hypot(P[:, 0] - cp[:, 0], P[:, 1] - cp[:, 1])
    a0 = float(np.median(av))
    da = np.radians(dang)
    wv = (av - a0 + np.pi) % (2 * np.pi) - np.pi
    wp = (ap - a0 + np.pi) % (2 * np.pi) - np.pi
    gz = np.round((V[:, 2] - zs[0]) / dz).astype(int)
    ga = np.round(wv / da).astype(int)
    amin, amax = ga.min(), ga.max()
    pz = np.round((P[:, 2] - zs[0]) / dz).astype(int)
    pa = np.round(wp / da).astype(int)
    G = np.full((len(zs), amax - amin + 1), np.nan)
    for zi in range(len(zs)):
        for ai in range(amin, amax + 1):
            mv_ = (np.abs(gz - zi) <= 1) & (np.abs(ga - ai) <= 1)
            mp_ = (np.abs(pz - zi) <= 1) & (np.abs(pa - ai) <= 1)
            if mv_.any() and mp_.any():
                G[zi, ai - amin] = rp[mp_].max() + clear - rv[mv_].min()
    for _ in range(G.size):                                   # fill the empty cells from their neighbours
        nan = np.isnan(G)
        if not nan.any() or nan.all():
            break
        Gp = np.pad(G, 1, constant_values=np.nan)
        nb = np.stack([Gp[:-2, 1:-1], Gp[2:, 1:-1], Gp[1:-1, :-2], Gp[1:-1, 2:]])
        cnt = (~np.isnan(nb)).sum(0)
        fill = np.where(cnt > 0, np.nansum(nb, 0) / np.maximum(cnt, 1), np.nan)
        G = np.where(nan, fill, G)
    G = np.nan_to_num(G)
    fz = np.clip((V[:, 2] - zs[0]) / dz, 0, len(zs) - 1.001)
    fa = np.clip(wv / da - amin, 0, G.shape[1] - 1.001)
    z0_, a0_ = fz.astype(int), fa.astype(int)
    tz, ta = fz - z0_, fa - a0_
    a1_ = np.minimum(a0_ + 1, G.shape[1] - 1)
    move = (G[z0_, a0_] * (1 - tz) * (1 - ta) + G[z0_ + 1, a0_] * tz * (1 - ta) +
            G[z0_, a1_] * (1 - tz) * ta + G[z0_ + 1, a1_] * tz * ta)
    move = np.clip(move, -max_in, max_out)
    n = len(V)
    nbr = [set() for _ in range(n)]
    for f in F:
        for a_, b_ in zip(f, list(f[1:]) + [f[0]]):
            nbr[a_].add(b_)
            nbr[b_].add(a_)
    nbl = [list(x) for x in nbr]
    for _ in range(int(smooth)):
        move = np.array([0.5 * move[i] + 0.5 * move[nbl[i]].mean() if nbl[i] else move[i] for i in range(n)])
    out = V.copy()
    out[:, :2] += np.stack([np.cos(av), np.sin(av)], 1) * move[:, None]
    r2 = rv + move
    back = []
    for zi in range(len(zs)):
        for ai in range(amin, amax + 1):
            m_ = (gz == zi) & (ga == ai)
            mp_ = (pz == zi) & (pa == ai)
            if m_.any() and mp_.any():
                back.append(float(r2[m_].min() - rp[mp_].max()))
    return out, float(np.abs(move).max()), float(np.percentile(back, 90)) if back else 0.0


def tongue(Vs: np.ndarray, th: np.ndarray, c, z0: float, z1: float, arc_deg: float, proud: float, t: float,
           front: float = -np.pi / 2, na: int = 17, nz: int = 12):
    """Step T (rule (b), the critics: a gap at the ankle): a boot's tongue, a separate curved plate over the shaft's
    front from z0 to z1 and arc_deg round it, `proud` off the shaft's rest surface and `t` thick, its rim rounded by
    easing the thickness to a third at the edges. Vs: the shaft's rows (len(th) vertices each, bottom up). Returns
    (verts, quads)."""
    n = len(th)
    R = np.asarray(Vs, float).reshape(-1, n, 3)
    zr = R[:, 0, 2]
    rr = np.hypot(R[:, :, 0] - c[0], R[:, :, 1] - c[1])
    a = front + np.radians(arc_deg) / 2 * np.linspace(-1, 1, na)
    zs = np.linspace(z0, z1, nz)
    out, inn = [], []
    for z in zs:
        k = int(np.clip(np.searchsorted(zr, z), 1, len(zr) - 1))
        w = (z - zr[k - 1]) / max(zr[k] - zr[k - 1], 1e-9)
        rz = rr[k - 1] * (1 - w) + rr[k] * w
        r = np.interp(a, th, rz, period=2 * np.pi) + proud
        e = np.minimum(np.abs(np.linspace(-1, 1, na)), 1.0)
        ez = abs((z - z0) / (z1 - z0) * 2 - 1)
        tk = t * (1 - (2 / 3) * np.maximum(e, ez) ** 4)
        out.append(np.stack([c[0] + (r + tk) * np.cos(a), c[1] + (r + tk) * np.sin(a), np.full(na, z)], 1))
        inn.append(np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a), np.full(na, z)], 1))
    V = np.vstack(out + inn)
    m = nz * na
    F = []
    for s_, flip in ((0, False), (m, True)):
        for k in range(nz - 1):
            for i in range(na - 1):
                q = [s_ + k * na + i, s_ + k * na + i + 1, s_ + (k + 1) * na + i + 1, s_ + (k + 1) * na + i]
                F.append(q[::-1] if flip else q)
    ring = [k * na for k in range(nz)][::-1] + [i for i in range(na)] + \
           [k * na + na - 1 for k in range(nz)] + [(nz - 1) * na + i for i in range(na)][::-1]
    seen, loop = set(), []
    for v in ring:
        if v not in seen:
            seen.add(v)
            loop.append(v)
    for i in range(len(loop)):
        a_, b_ = loop[i], loop[(i + 1) % len(loop)]
        F.append([a_, b_, b_ + m, a_ + m])
    return V, F


def vertex_normals(V: np.ndarray, F) -> np.ndarray:
    """Area-weighted vertex normals of a mesh (faces of any size, fanned from their first corner)."""
    N = np.zeros_like(V, dtype=float)
    for f in F:
        a = V[f[0]]
        for j in range(1, len(f) - 1):
            n = np.cross(V[f[j]] - a, V[f[j + 1]] - a)
            for i in (f[0], f[j], f[j + 1]):
                N[i] += n
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)


def boot_reshape(V: np.ndarray, F, sole_from: float, sole_to: float, sole_proud: float = 0.0, toe_share: float = 0.35,
                 toe_lift: float = 0.0, toe_narrow: float = 0.0, heel_share: float = 0.0, heel_lift: float = 0.0,
                 arch_share: float = 0.25, toe_straight: float = 0.0) -> np.ndarray:
    """Step U (the director: a wide flat slab, a flattened splayed toe, a soft sole): the Meshy foot (front at -y, the
    sole at z 0) reshaped before its remesh. The sole band (z under sole_from) is stretched to sole_to and everything
    above it lifted by the difference, so the sole is thicker; the band pushed sole_proud out along its horizontal
    normals, a crisp edge standing out of the upper. Over the front toe_share of the length (eased from the ball to the
    tip) the toe box's upper is raised by toe_lift at its top (scaled by height over the sole, the sole kept on the
    floor) and drawn in toward the foot's centre line by toe_narrow (a share of its half width). Step V (both critics: a
    soft lumpy sole edge with no heel step): with heel_lift, the sole's underside under the arch (from the heel block's
    front, heel_share of the length from the back, forward over arch_share of it, eased out toward the ball) is raised
    by heel_lift, the sole's top kept: a distinct heel block with a step under the arch."""
    V = np.array(V, float)
    N = vertex_normals(V, F)
    z = V[:, 2].copy()
    k = sole_to / max(sole_from, 1e-6)
    V[:, 2] = np.where(z < sole_from, z * k, z + (sole_to - sole_from))
    if sole_proud:
        h = N[:, :2] / np.maximum(np.linalg.norm(N[:, :2], axis=1, keepdims=True), 1e-9)
        w = smoothstep((sole_to + 0.05 - V[:, 2]) / 0.3) * (np.linalg.norm(N[:, :2], axis=1) > 0.3)
        V[:, :2] += h * (sole_proud * w)[:, None]
    y0, y1 = V[:, 1].min(), V[:, 1].max()
    ball = y0 + toe_share * (y1 - y0)
    s = smoothstep((ball - V[:, 1]) / max(ball - y0, 1e-6))
    up = V[:, 2] > sole_to
    if toe_lift:
        top = max(float(V[up & (s > 0.5), 2].max()) if np.any(up & (s > 0.5)) else sole_to + 1.0, sole_to + 1.0)
        V[up, 2] += toe_lift * s[up] * (V[up, 2] - sole_to) / (top - sole_to)
    if toe_narrow:
        xc = float(np.median(V[s > 0.5, 0])) if np.any(s > 0.5) else float(V[:, 0].mean())
        V[:, 0] = xc + (V[:, 0] - xc) * (1.0 - toe_narrow * s)
    if toe_straight:
        # step W (a critic: a splayed toe): the toe's centre line moved toward the heel's, toe_straight of the way at
        # the tip, eased from the ball, so the toe points straight forward
        xb = float(np.median(V[s < 0.02, 0])) if np.any(s < 0.02) else float(V[:, 0].mean())
        xt = float(np.median(V[s > 0.5, 0])) if np.any(s > 0.5) else xb
        V[:, 0] += toe_straight * (xb - xt) * s
    if heel_lift:
        L_ = y1 - y0
        hf = y1 - heel_share * L_                                  # the heel block's front edge (the back is +y)
        a = np.clip((hf - V[:, 1]) / 0.3, 0.0, 1.0)                # the step: full within 0.3 cm of the edge
        a *= smoothstep((V[:, 1] - (hf - arch_share * L_)) / max(0.4 * arch_share * L_, 1e-6))   # eased out forward
        low = V[:, 2] < sole_to
        V[low, 2] += heel_lift * a[low] * (1.0 - V[low, 2] / sole_to)
    return V


def welt_groove(V: np.ndarray, F, zc: float, depth: float, h: float) -> np.ndarray:
    """Step V (both critics: a soft sole edge, no welt): a groove line round the sole's side, centred at zc, h tall,
    `depth` deep at its middle (a cosine bump): the side vertices (normals within 50 degrees of level) moved in along
    their level normals. Run after the smoothing, so the line stays crisp."""
    V = np.array(V, float)
    N = vertex_normals(V, F)
    nh = np.linalg.norm(N[:, :2], axis=1)
    hd = N[:, :2] / np.maximum(nh, 1e-9)[:, None]
    u = np.clip(np.abs(V[:, 2] - zc) / (h / 2), 0.0, 1.0)
    w = depth * 0.5 * (1.0 + np.cos(np.pi * u)) * (nh > 0.64)
    V[:, :2] -= hd * w[:, None]
    return V
