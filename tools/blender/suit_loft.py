"""The suit's own volumes (art #439, Gate 2 step C): smooth convex sections lofted along a segment, numpy only (no
Blender), so the geometry is tested in plain Python where numpy exists.

A segment's section at a station is body A's section there (`plane_cut`), its convex hull (`hull2`), offset by the
clearance (`offset_hull`), read as a radius per angle round a centre (`radial`), low-passed round the curve
(`smooth_round`: a few Fourier terms, then lifted so it still encloses the offset hull), and smoothed along the
segment (`smooth_along`, `concave_envelope`: no inward dent along the axis, so no waist, pectoral or buttock shape
survives). `harmonic` blends skin weights across a band (the joint's blend over the band's length).
"""
from __future__ import annotations

import math

import numpy as np


def edges_of(faces) -> np.ndarray:
    """The unique edges of a face list, an (m, 2) int array."""
    es = set()
    for f in faces:
        for a, b in zip(f, list(f[1:]) + [f[0]]):
            es.add((min(a, b), max(a, b)))
    return np.array(sorted(es), dtype=np.int64).reshape(-1, 2)


def plane_cut(co: np.ndarray, E: np.ndarray, axis: int, val: float) -> np.ndarray:
    """The points where the edges E of the vertices co cross the plane co[:, axis] == val."""
    a = co[E[:, 0], axis] - val
    b = co[E[:, 1], axis] - val
    m = (a < 0) != (b < 0)
    t = a[m] / (a[m] - b[m])
    pa, pb = co[E[m, 0]], co[E[m, 1]]
    return pa + (pb - pa) * t[:, None]


def hull2(p: np.ndarray) -> np.ndarray:
    """The convex hull of 2D points, counter-clockwise (Andrew's monotone chain)."""
    pts = sorted(set(map(tuple, np.round(np.asarray(p, dtype=float), 6))))
    if len(pts) < 3:
        return np.array(pts, dtype=float)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return np.array(lo[:-1] + up[:-1], dtype=float)


def offset_hull(h: np.ndarray, d: float, k: int = 24) -> np.ndarray:
    """A convex polygon grown by d (its Minkowski sum with a disc, the disc as k points)."""
    t = np.linspace(0, 2 * math.pi, k, endpoint=False)
    disc = np.stack([np.cos(t), np.sin(t)], axis=1) * d
    return hull2((h[:, None, :] + disc[None, :, :]).reshape(-1, 2))


def radial(poly: np.ndarray, c, th: np.ndarray) -> np.ndarray:
    """The distance from c to a convex polygon's boundary along the directions (cos th, sin th) (the farthest hit)."""
    c = np.asarray(c, dtype=float)
    d = np.stack([np.cos(th), np.sin(th)], axis=1)                # (n, 2)
    p = poly
    q = np.roll(poly, -1, axis=0)
    e = q - p                                                      # (m, 2)
    w = p - c                                                      # (m, 2)
    den = d[:, None, 0] * e[None, :, 1] - d[:, None, 1] * e[None, :, 0]          # d x e
    t = (w[None, :, 0] * e[None, :, 1] - w[None, :, 1] * e[None, :, 0]) / np.where(np.abs(den) < 1e-12, np.nan, den)
    s = (w[None, :, 0] * d[:, None, 1] - w[None, :, 1] * d[:, None, 0]) / np.where(np.abs(den) < 1e-12, np.nan, den)
    ok = (s >= -1e-9) & (s <= 1 + 1e-9) & (t > 0)
    t = np.where(ok, t, -np.inf)
    out = t.max(axis=1)
    if not np.all(np.isfinite(out)):
        raise ValueError("the centre is outside the section")
    return out


def lowpass(r: np.ndarray, harmonics: int) -> np.ndarray:
    f = np.fft.rfft(r)
    f[harmonics + 1:] = 0
    return np.fft.irfft(f, n=len(r))


def smooth_round(r: np.ndarray, harmonics: int) -> np.ndarray:
    """A radius round a closed curve low-passed to its first terms, then lifted to enclose the original."""
    s = lowpass(r, harmonics)
    return s + max(0.0, float((r - s).max()))


def concave_envelope(z: np.ndarray, r: np.ndarray) -> np.ndarray:
    """The least concave function of z at or over r (the upper hull of the points (z, r)), read at z: a column's
    radius with every inward dent along the axis bridged."""
    order = np.argsort(z)
    zs, rs = z[order], r[order]
    up: list[int] = []
    for i in range(len(zs)):
        while len(up) >= 2:
            a, b = up[-2], up[-1]
            if (zs[b] - zs[a]) * (rs[i] - rs[a]) - (rs[b] - rs[a]) * (zs[i] - zs[a]) >= 0:
                up.pop()
            else:
                break
        up.append(i)
    env = np.interp(zs, zs[up], rs[up])
    out = np.empty_like(env)
    out[order] = env
    return out


def gauss_along(a: np.ndarray, sigma: float, axis: int = 0) -> np.ndarray:
    """A Gaussian smoothing of samples along an axis, the ends held (nearest padding); sigma in samples."""
    if sigma <= 0:
        return a.copy()
    k = int(math.ceil(3 * sigma))
    w = np.exp(-0.5 * (np.arange(-k, k + 1) / sigma) ** 2)
    w /= w.sum()
    a = np.moveaxis(a, axis, 0)
    pad = np.concatenate([np.repeat(a[:1], k, axis=0), a, np.repeat(a[-1:], k, axis=0)], axis=0)
    out = sum(w[i] * pad[i:i + len(a)] for i in range(2 * k + 1))
    return np.moveaxis(out, 0, axis)


def gauss_z(z: np.ndarray, R: np.ndarray, sigma_cm: float) -> np.ndarray:
    """Rows of R (one per station at z, in cm, any spacing) smoothed along z by a Gaussian of sigma_cm, the ends
    renormalised (no padding): a bump shorter than about 2.4 sigma along the axis is spread flat."""
    z = np.asarray(z, dtype=float)
    w = np.exp(-0.5 * ((z[:, None] - z[None, :]) / sigma_cm) ** 2)
    w /= w.sum(axis=1, keepdims=True)
    return w @ R


def circ_smooth(R: np.ndarray, sigma: float) -> np.ndarray:
    """Rows of R (stations x angles, a closed ring each) smoothed round the ring by a Gaussian of sigma samples."""
    k = int(math.ceil(3 * sigma))
    w = np.exp(-0.5 * (np.arange(-k, k + 1) / sigma) ** 2)
    w /= w.sum()
    return sum(w[i] * np.roll(R, i - k, axis=1) for i in range(2 * k + 1))


def smooth_lift(z: np.ndarray, R: np.ndarray, need: np.ndarray, sigma_cm: float, ring_sigma: float = 3.0,
                iters: int = 8) -> np.ndarray:
    """Radii smoothed along z (gauss_z), then lifted toward `need` by a smoothed deficit (along z and round each
    ring), so a local bump of the body (a pectoral, a shoulder blade) raises a broad gentle swell, never its own shape.
    The result may stay a little inside `need` where the bump was sharp; the caller reports that residual."""
    S = gauss_z(z, R, sigma_cm)
    for _ in range(iters):
        dfc = np.maximum(need - S, 0.0)
        if dfc.max() < 1e-3:
            break
        S = S + 1.5 * circ_smooth(gauss_z(z, dfc, sigma_cm), ring_sigma)
    return S


def monotone_width(W: np.ndarray) -> np.ndarray:
    """Half-widths from the top station down (index 0 the top): each at most the one above it (never wider going
    down)."""
    return np.minimum.accumulate(np.asarray(W, dtype=float))


def smooth_along(R: np.ndarray, need: np.ndarray, sigma: float) -> np.ndarray:
    """Radii (stations x angles) smoothed along the stations, never under `need` (the enclosing radii)."""
    return np.maximum(gauss_along(R, sigma, 0), need)


def concave_points(pts: np.ndarray, tol: float = 1e-3) -> int:
    """How many vertices of a closed counter-clockwise 2D curve turn inward (a dent), beyond tol (cm^2)."""
    a = np.roll(pts, 1, axis=0)
    b = np.roll(pts, -1, axis=0)
    cr = (pts[:, 0] - a[:, 0]) * (b[:, 1] - pts[:, 1]) - (pts[:, 1] - a[:, 1]) * (b[:, 0] - pts[:, 0])
    return int((cr < -tol).sum())


def smoothstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def neighbours(n: int, faces) -> list[list[int]]:
    nb: list[set] = [set() for _ in range(n)]
    for f in faces:
        for a, b in zip(f, list(f[1:]) + [f[0]]):
            nb[a].add(b)
            nb[b].add(a)
    return [sorted(s) for s in nb]


def harmonic(W: np.ndarray, nbrs: list[list[int]], free: np.ndarray, iters: int = 600) -> np.ndarray:
    """Weights (vertices x bones) relaxed on the free vertices toward the mean of their neighbours (Jacobi), the
    others held: inside a band the weights become the smooth blend between its two edges."""
    n = len(W)
    md = max((len(x) for x in nbrs), default=0)
    idx = np.full((n, md), n, dtype=np.int64)
    for i, x in enumerate(nbrs):
        idx[i, :len(x)] = x
    deg = np.maximum(np.array([len(x) for x in nbrs]), 1)[:, None]
    W = W.copy()
    fi = np.where(free)[0]
    for _ in range(iters):
        P = np.vstack([W, np.zeros((1, W.shape[1]))])
        W[fi] = P[idx[fi]].sum(axis=1) / deg[fi]
    return W


def prune(W: np.ndarray, keep: int = 4) -> np.ndarray:
    """Each row's `keep` largest weights, normalised (the GLB's four influences)."""
    W = W.copy()
    if W.shape[1] > keep:
        part = np.argpartition(-W, keep, axis=1)[:, keep:]
        np.put_along_axis(W, part, 0.0, axis=1)
    W[W < 1e-4] = 0.0
    return W / np.maximum(W.sum(axis=1, keepdims=True), 1e-9)


def ring_faces(a: list[int], b: list[int]) -> list[list[int]]:
    """Quads between two closed rings of equal length (index lists)."""
    n = len(a)
    return [[a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]] for k in range(n)]


def rim_profile(d, r: float, t0: float, t_edge: float):
    """A part's thickness at distance d (cm) inside its rim: t_edge at the rim, rising on a quarter ellipse over r cm to
    t0 (a rounded edge that tucks onto the surface under it; step E)."""
    u = np.clip(np.asarray(d, dtype=float) / r, 0.0, 1.0)
    return t_edge + (t0 - t_edge) * np.sqrt(1.0 - (1.0 - u) ** 2)


def edge_spacing(n: int) -> np.ndarray:
    """n parameters on [-1, 1], denser at both ends (a sine spacing), so a rounded rim gets its own rows."""
    return np.sin(np.pi / 2 * np.linspace(-1.0, 1.0, n))


def ellipse_clamp(xy: np.ndarray, c, a: float, b: float, lim: float) -> np.ndarray:
    """Points (n x 2) pulled in radially from c onto the ellipse (half axes a*lim, b*lim) when outside it."""
    p = np.asarray(xy, dtype=float) - np.asarray(c, dtype=float)
    s = np.sqrt((p[:, 0] / a) ** 2 + (p[:, 1] / b) ** 2)
    k = np.where(s > lim, lim / np.maximum(s, 1e-12), 1.0)
    return np.asarray(c, dtype=float) + p * k[:, None]


def flare_rows(top: np.ndarray, hem: np.ndarray, f, c, needs) -> tuple[np.ndarray, float]:
    """Step F: the sections from a top ring down to a hem ring (n x 2 each, matched by index), rows in order from the
    top down: each the blend (1 - f) top + f hem, pushed out from c along each point's own direction to at least its
    need (a convex polygon, or None), and never narrower than the row above along that index (a skirt that only
    flares going down). The last row is the hem itself. Returns the rows (m x n x 2) and the most the hem had to give
    way to the rows above (cm, 0 when the hem encloses them)."""
    c = np.asarray(c, dtype=float)
    top, hem = np.asarray(top, dtype=float), np.asarray(hem, dtype=float)
    out, prev, give = [], None, 0.0
    for i, (fi, nd) in enumerate(zip(f, needs)):
        v = (1.0 - fi) * top + fi * hem - c
        ang = np.arctan2(v[:, 1], v[:, 0])
        r = np.hypot(v[:, 0], v[:, 1])
        if nd is not None:
            r = np.maximum(r, radial(nd, c, ang))
        if prev is not None:
            r = np.maximum(r, prev)
        if i == len(f) - 1:
            give = float(np.maximum(r - np.hypot(*(hem - c).T), 0.0).max())
            out.append(hem.copy())
            break
        prev = r
        out.append(c + r[:, None] * np.stack([np.cos(ang), np.sin(ang)], 1))
    return np.array(out), give


def round_into(z: np.ndarray, z_top: float, r: float) -> np.ndarray:
    """The share (0..1) of the narrower ring at heights z under z_top: a quarter circle of radius r, 0 at z_top - r
    (the tube's straight side) to 1 at z_top (the belt), so the tube's top edge rolls into the belt."""
    u = np.clip((np.asarray(z, dtype=float) - (z_top - r)) / r, 0.0, 1.0)
    return 1.0 - np.sqrt(1.0 - u ** 2)


def superellipse_radial(th: np.ndarray, a_front: float, a_back: float, b: float, n: float) -> np.ndarray:
    """The radius of a superellipse |x/b|^n + |y/a|^n = 1 along (cos th, sin th): a the half-length toward -y
    (a_front, the toe) or +y (a_back, the heel), b the half-width; n 2 an ellipse, larger a fuller box."""
    c, s = np.abs(np.cos(th)), np.sin(th)
    a = np.where(s < 0, a_front, a_back)
    return 1.0 / ((c / b) ** n + (np.abs(s) / a) ** n) ** (1.0 / n)


def boot_reach(z, y_toe: float, y_heel: float, y_shaft_f: float, y_shaft_b: float, box: float, nose: float,
               vamp: float, heel_h: float):
    """A step H boot's front and back reach (y, the toe toward -y) at heights z, from its side view: the toe box
    stands at full reach y_toe up to box - nose, rounds over a quarter circle of radius nose to its top at box, then
    the instep rises from the box's top (y_toe + nose) to the shaft's front y_shaft_f at vamp (a parabola in y,
    level where it leaves the box); above vamp the shaft. The heel holds y_heel up to heel_h, then eases to the
    shaft's back over heel_h more. Returns (front, back)."""
    z = np.asarray(z, dtype=float)
    zn = box - nose
    u = np.clip(z - zn, 0.0, nose)
    nose_y = y_toe + nose - np.sqrt(np.maximum(nose ** 2 - u ** 2, 0.0))
    y0 = y_toe + nose
    y1 = max(y_shaft_f, y0)
    w = np.clip((z - box) / max(vamp - box, 1e-6), 0.0, 1.0)
    front = np.where(z <= zn, y_toe, np.where(z <= box, nose_y, y0 + (y1 - y0) * np.sqrt(w)))
    back = y_heel + (min(y_shaft_b, y_heel) - y_heel) * smoothstep((z - heel_h) / max(heel_h, 1e-6))
    return front, back


def boot_section(fp: np.ndarray, shaft: np.ndarray, front: float, back: float, x_c: float, w_scale: float):
    """One level section of a step H boot: the footprint's points clipped to [front, back] in y and drawn in across
    x toward x_c by w_scale, joined to the shaft's circle by their convex hull (a convex, rounded section)."""
    p = np.asarray(fp, dtype=float).copy()
    p[:, 1] = np.clip(p[:, 1], front, back)
    p[:, 0] = x_c + (p[:, 0] - x_c) * w_scale
    return hull2(np.vstack([p, shaft]))


def boot_plan_half_w(y, y_toe: float, y_ball: float, y_heel: float, w_ball: float, w_heel: float,
                     toe_pow: float = 2.2) -> np.ndarray:
    """A step I boot's plan (toe toward -y): its half-width at y. A rounded toe (a superellipse quarter of power
    toe_pow from the toe's tip to the ball, w_ball wide), straight from the ball to w_heel, the heel's end a
    half-ellipse of radius w_heel. 0 outside [y_toe, y_heel]."""
    y = np.asarray(y, dtype=float)
    out = np.zeros_like(y)
    f = (y >= y_toe) & (y <= y_ball)
    t = (y_ball - y[f]) / max(y_ball - y_toe, 1e-6)
    out[f] = w_ball * np.clip(1.0 - t ** toe_pow, 0.0, 1.0) ** (1.0 / toe_pow)
    m = (y > y_ball) & (y <= y_heel)
    lin = w_ball + (w_heel - w_ball) * (y[m] - y_ball) / max(y_heel - y_ball, 1e-6)
    tt = np.clip((y[m] - (y_heel - w_heel)) / max(w_heel, 1e-6), 0.0, 1.0)
    out[m] = lin * np.sqrt(np.clip(1.0 - tt ** 2, 0.0, 1.0))
    return out


def boot_side_top(y, y_toe: float, box: float, nose: float, y_box_end: float, box_rise: float, y_inst_end: float,
                  vamp: float) -> np.ndarray:
    """A step I boot's side profile (toe toward -y): the top of the foot part at y. The toe's front face stands to
    box - nose, rounds over a quarter circle of radius nose to the box's top (box), the box's top rises box_rise to
    y_box_end, the instep eases (a smoothstep) from there up to vamp at y_inst_end (the shaft's front), level at vamp
    behind it (the shaft above is its own ellipse)."""
    y = np.asarray(y, dtype=float)
    yn = y_toe + nose
    u = np.clip(yn - y, 0.0, nose)
    h = np.where(y < yn, box - nose + np.sqrt(np.maximum(nose ** 2 - u ** 2, 0.0)), box)
    h = h + box_rise * np.clip((y - yn) / max(y_box_end - yn, 1e-6), 0.0, 1.0)
    t = np.clip((y - y_box_end) / max(y_inst_end - y_box_end, 1e-6), 0.0, 1.0)
    return h + (vamp - box - box_rise) * smoothstep(t)


def boot_level(z: float, ys: np.ndarray, x_c: float, half_w: np.ndarray, top: np.ndarray, rc: float,
               shaft: np.ndarray | None) -> np.ndarray:
    """A step I boot's level section at z: per column y the foot part's half-width there, its top edge rounded
    across by radius rc (a rounded-box cross-section: full width up to top - rc, a quarter circle over it, nothing
    above top), joined to the shaft's section (an ellipse's points, or None) by their convex hull."""
    pts = []
    for y, w, h in zip(ys, half_w, top):
        if w <= 1e-6 or z > h:
            continue
        r = min(rc, w, max(h, 1e-6))
        hw = w if z <= h - r else w - r + math.sqrt(max(r * r - (z - (h - r)) ** 2, 0.0))
        pts += [(x_c - hw, y), (x_c + hw, y)]
    if shaft is not None:
        pts += [tuple(p) for p in shaft]
    return hull2(np.array(pts, dtype=float))


def neck_fit(co: np.ndarray, E, d: dict, gv: dict, cy0: float) -> dict:
    """Step I: the neck ring lowered onto the shoulders' slope (its top ring_i_top_z): the opening fitted
    to body A's neck over the ring's height: the spec's inner ellipse (its centre y the neck's there) scaled up until
    every point of the neck's cuts from ring_i_skin_cm under its top up is ring_i_gap_cm inside it, never smaller
    than the spec's (lower down the collar fills the ring, and the shoulders' slope passes under it); the outer wall
    kept as wide. Returns the new dims and the centre y."""
    z1 = d["ring_top_z"]
    z0 = z1 - gv["ring_i_skin_cm"] - gv.get("ring_i_fit_below_cm", 1.0)     # the skin's lowest faces reach under it
    pts = np.vstack([plane_cut(co, E, 2, float(z))[:, :2] for z in np.linspace(z0, z1, 7)])
    pts = pts[np.abs(pts[:, 0]) < 12.0]
    hull = hull2(pts)
    cy = (float(hull[:, 1].min()) + float(hull[:, 1].max())) / 2 if gv.get("ring_i_recentre", True) else cy0
    a, b = d["ring_inner_w"] / 2, d["ring_inner_d"] / 2
    g = gv["ring_i_gap_cm"]
    rho = np.sqrt((hull[:, 0] / (a - g)) ** 2 + ((hull[:, 1] - cy) / (b - g)) ** 2).max()
    k = max(1.0, float(rho))
    wall_w, wall_d = d["ring_outer_w"] - d["ring_inner_w"], d["ring_outer_d"] - d["ring_inner_d"]
    out = {"ring_inner_w": 2 * ((a - g) * k + g), "ring_inner_d": 2 * ((b - g) * k + g)}
    out.update(ring_outer_w=out["ring_inner_w"] + wall_w, ring_outer_d=out["ring_inner_d"] + wall_d)
    return {"dims": out, "cy": cy, "scale": k, "neck_half": [float(np.abs(hull[:, 0]).max()),
                                                              float(hull[:, 1].min()), float(hull[:, 1].max())]}


def ring_top_in(co: np.ndarray, E, a: float, b: float, cy: float, z1: float, gap: float, wall: float) -> float:
    """Step J: how far (cm) the neck ring's opening may be drawn in at its top: the largest t (under the wall's width)
    for which body A's neck cuts over the ring's top 1.5 cm lie inside the ellipse (a - t - gap, b - t - gap)."""
    pts = np.vstack([plane_cut(co, E, 2, float(z))[:, :2] for z in np.linspace(z1 - 1.5, z1, 4)])
    pts = pts[np.abs(pts[:, 0]) < 12.0]
    return neck_shrink(pts, a, b, cy, gap, wall)


def neck_shrink(pts: np.ndarray, a: float, b: float, cy: float, gap: float, t_max: float) -> float:
    """The largest t in [0, t_max] with every point inside the ellipse (a - t - gap, b - t - gap) centred (0, cy)."""
    def inside(t):
        return bool((((pts[:, 0] / (a - t - gap)) ** 2 + ((pts[:, 1] - cy) / (b - t - gap)) ** 2) <= 1.0).all())
    if len(pts) == 0 or not inside(0.0):
        return 0.0
    lo, hi = 0.0, float(t_max)
    if inside(hi):
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if inside(mid) else (lo, mid)
    return lo


def rib_profile(u: float, crisp: bool = False) -> float:
    """A rib's height (0..1) at the share u of its pitch: a soft cosine, or (step Q, `crisp`) a flat top with one
    narrow V groove at each pitch, so the ribs read as crisp bands instead of strobing waves."""
    f = u - math.floor(u)
    if not crisp:
        return 0.5 - 0.5 * math.cos(2 * math.pi * f)
    g = min(f, 1.0 - f)                                          # 0 at the groove, 0.5 mid rib
    return float(min(1.0, g / 0.2))


def snap_edge(P: np.ndarray, thr: np.ndarray, rows: np.ndarray):
    """Step Q: a panel's edge where |x| crosses thr[i] on ring i (P: rings x points x 3, rows: the rings to snap). On
    each ring the point nearest each crossing slides along the ring's segment onto it, so the edge runs through the
    rings at its true x. Returns (the moved points, a mask of the points on the edge)."""
    P = np.array(P, float)
    S, N = P.shape[:2]
    onb = np.zeros((S, N), dtype=bool)
    for i in range(S):
        if not rows[i]:
            continue
        ax = np.abs(P[i, :, 0])
        m = ax >= thr[i]
        Q = P[i].copy()
        for k in range(N):
            k2 = (k + 1) % N
            if m[k] == m[k2] or abs(ax[k2] - ax[k]) < 1e-9:
                continue
            t = float((thr[i] - ax[k]) / (ax[k2] - ax[k]))
            j = k if t < 0.5 else k2
            if onb[i, j]:
                continue
            Q[j] = P[i, k] + t * (P[i, k2] - P[i, k])
            onb[i, j] = True
        P[i] = Q
    return P, onb


def split_on_edge(q, dark: np.ndarray, on: np.ndarray):
    """Step Q: a quad (four vertex ids) the snapped panel edge crosses, split on the diagonal that keeps each half on
    one side: [(triangle, dark?), ...], or None when the quad is wholly on one side (its corners in or on it) or no
    diagonal separates it."""
    din = [bool(dark[v] or on[v]) for v in q]
    rin = [bool((not dark[v]) or on[v]) for v in q]
    if all(din) or all(rin):
        return None
    for a, b in (((0, 1, 2), (0, 2, 3)), ((0, 1, 3), (1, 2, 3))):
        out = []
        for t in (a, b):
            if all(din[j] for j in t):
                out.append(([q[j] for j in t], True))
            elif all(rin[j] for j in t):
                out.append(([q[j] for j in t], False))
        if len(out) == 2:
            return out
    return None
