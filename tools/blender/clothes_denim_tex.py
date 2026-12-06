"""One denim made in code for every denim part of a dressed garment (art #199, round r4; numpy, run inside Blender by
clothes_denim.py; tested by tools/tests/test_clothes_denim_blender.py).

Why: Meshy's baked denim carried its own lighting and folds as colour (mottled wrinkles on the built bib's plain
patch, dark crumples at the hips). The garment is re-unwrapped at one texel scale and its colour is computed per
texel from the texel's 3D rest position (baked by Cycles): a diagonal twill, warp slubs, fibre noise and a slow fade,
all 3D functions, so the texture is seamless across every UV seam (no tile, no mirror). The orange stitching is drawn
per texel from its distance to the pieces' edges (dashes by the arc length along the edge chain) and, on the legs,
from its distance around the leg to the outseam.

Colours are sRGB in the arguments and linear inside; functions take and return numpy arrays.
"""
from __future__ import annotations

import math

import numpy as np

TWILL_DIR = (1.0, 1.0, 0.5)  # the twill lines' normal in 3D (x, y, z): about 63 degrees on the front, back and sides
# (r4/d's (0.45, 0.45, 1) laid them 24 degrees off level: they read as level pinstripes)


def to_linear(s):
    s = np.asarray(s, dtype=np.float64)
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def to_srgb(lin):
    lin = np.clip(np.asarray(lin, dtype=np.float64), 0.0, 1.0)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def _hash(ix, iy, iz, seed: int) -> np.ndarray:
    """A lattice point's value in [0, 1) (an integer hash, the same for the same point and seed)."""
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791)
    h = (h ^ (seed * 2654435761)) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float64) / float(0x1000000)


def value_noise(p: np.ndarray, scale, seed: int = 0) -> np.ndarray:
    """Smooth 3D value noise in [0, 1] at points p (n x 3, m); scale: the lattice step in m (a number or x, y, z)."""
    q = np.asarray(p, dtype=np.float64) / np.asarray(scale, dtype=np.float64)
    i = np.floor(q)
    f = q - i
    f = f * f * (3 - 2 * f)
    i = i.astype(np.int64)
    out = np.zeros(len(q))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out += w * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def twill(p: np.ndarray, pitch: float) -> np.ndarray:
    """The twill's weft show in [0, 1] (1 on a line) at points p: band-limited lines (a plain raised cosine, one
    frequency: a sharper profile's harmonics aliased into moire bands at about 3 texels per period, r4's first
    try), one line per pitch m along TWILL_DIR."""
    d = np.array(TWILL_DIR) / np.linalg.norm(TWILL_DIR)
    ph = (np.asarray(p, dtype=np.float64) @ d) / pitch
    return 0.5 + 0.5 * np.cos(2 * math.pi * ph)


def twill_grid(n: int, period: int) -> np.ndarray:
    """art #199 r12 AG (the director on af5: the denim's moire still showed at close range, thigh_R): the twill in
    the n x n texture's own grid, not in space. The space's planes cut a curved leg in rings, which read as wood
    grain, and their period, 4.5 texels at 3 mm, drew beat bands when the GPU magnified the map. Here the lines run
    along the texel diagonal, one per `period` texels of i + j (period / sqrt 2 texels apart: 7 is 3.1 mm at the
    legs' 1612 texels a metre), straight across each panel as a woven twill runs, and the pattern repeats exactly
    every period texels, so a magnified map holds no beats. Returns n*n values in [0, 1] (1 on a line)."""
    i, j = np.divmod(np.arange(n * n), n)
    return 0.5 + 0.5 * np.cos(2 * math.pi * (i + j) / float(period))


def twill_wrap(p: np.ndarray, pitch: float, yc: float = 0.02, through=None) -> np.ndarray:
    """art #199 r12 AG (the director on af19: rings on the curved back panel at close range): the built panels' twill
    on the body's unrolled cylinder, not on the space's planes. A plane family cuts a doubly curved panel in rings
    round each point whose normal is the planes' own; here the phase is (s + z) / (pitch sqrt 2), s the arc round the
    vertical axis through (0, yc) from the back's centre (y > yc) or the front's (y <= yc), so its gradient always lies
    along the surface and the lines run at 45 deg, straight across each panel and across its UV seams (the panels'
    islands lie at many turns in the map, which patched a grid twill, af18). The two halves meet at the sides with the
    same s, so the lines fold there as at a side seam. `through` (a mask, art #199 r12 AH): those points (the side
    panels, which span the flank) take the front's s on round past the side, arctan2(x, -y), so their lines run
    straight through it; with the fold in the panel's middle its lower corner showed a chevron that read as a
    pinched starburst where the panel creased (af33, the sweep's gapFR Jog). Returns values in [0, 1] (1 on a line)."""
    q = np.asarray(p, dtype=np.float64)
    x, y, z = q[:, 0], q[:, 1] - yc, q[:, 2]
    s = np.hypot(x, y) * np.arctan2(x, np.abs(y))
    if through is not None:
        s = np.where(np.asarray(through, dtype=bool), np.hypot(x, y) * np.arctan2(x, -y), s)
    return 0.5 + 0.5 * np.cos(2 * math.pi * (s + z) / (pitch * math.sqrt(2.0)))


def twill_reach(pos: np.ndarray, valid: np.ndarray, pitch: float, full: float = 0.2, none: float = 0.35) -> np.ndarray:
    """art #199 r12 AC (the director on ab11i: curved ripple bands across the twill in close-ups; ab11i's albedo held
    them, rings of beats where an island's texels are 1-1.5 mm and the 3 mm lines got 2-3 texels a period): per texel
    of an n x n position map (pos n x n x 3, m; valid n x n) the share of the twill's swing it can hold without
    aliasing: the twill's phase step to its right and lower neighbours (the larger, in periods per texel; a neighbour
    off the map or invalid is skipped), 1 up to `full` periods a texel (5 texels a period), 0 from `none` (under 3),
    smoothstep between. Returns n*n values."""
    d = np.array(TWILL_DIR) / np.linalg.norm(TWILL_DIR)
    ph = (np.asarray(pos, dtype=np.float64) @ d) / pitch
    ok = np.asarray(valid, dtype=bool)
    step = np.zeros(ph.shape)
    for ax in (0, 1):
        dp = np.abs(np.diff(ph, axis=ax))
        both = ok[1:, :] & ok[:-1, :] if ax == 0 else ok[:, 1:] & ok[:, :-1]
        dp = np.where(both, dp, 0.0)
        lo = [slice(None), slice(None)]
        hi = [slice(None), slice(None)]
        lo[ax], hi[ax] = slice(0, -1), slice(1, None)
        step[tuple(lo)] = np.maximum(step[tuple(lo)], dp)
        step[tuple(hi)] = np.maximum(step[tuple(hi)], dp)
    t = np.clip((step - full) / (none - full), 0.0, 1.0)
    return (1.0 - t * t * (3 - 2 * t)).reshape(-1)


def denim(p: np.ndarray, base_srgb, weft_srgb, pitch: float = 0.0025, seed: int = 7,
          weft: float = 0.07, slub: float = 0.10, fibre: float = 0.07, fade: float = 0.10,
          reach: np.ndarray | None = None, t: np.ndarray | None = None) -> np.ndarray:
    """The denim's linear colour (n x 3) at points p (n x 3, m): the base blue with the twill's lighter weft lines
    (weft share: r4's 0.16 drew moire bands in close-ups, r5 0.07), vertical warp slubs, fibre noise and a slow fade; its median is the base colour.
    reach (per point, twill_reach): the twill's swing a texel can hold (r12 AC); None: all of it. t: the twill's
    values per point given (twill_grid, r12 AG); None: twill(p, pitch)."""
    base, wcol = to_linear(base_srgb), to_linear(weft_srgb)
    t = twill(p, pitch) if t is None else np.asarray(t, dtype=np.float64)
    if reach is not None:  # twill_reach: the swing a texel can hold, its mean beyond that
        t = 0.5 + (t - 0.5) * reach
    t = t[:, None]
    col = base * (1 - weft * t) + wcol * weft * t
    s = value_noise(p, (0.0012, 0.0012, 0.012), seed)  # the warp's slubs: streaks along the leg (z)
    n = value_noise(p, 0.0009, seed + 1)
    g = value_noise(p, 0.12, seed + 2)
    col = col * (1 + slub * (s - 0.5))[:, None] * (1 + fibre * (n - 0.5))[:, None] * (1 + fade * (g - 0.5))[:, None]
    return col * (base / np.maximum(np.median(col, axis=0), 1e-9))


def tame_normals(rgb: np.ndarray, valid: np.ndarray, flat: np.ndarray, max_tilt_deg: float):
    """A baked tangent-space normal map's texels (n x 3, 0..1) with the flat ones' (flat: a built panel's, whose
    strength is 0) set to straight up and every other tilted more than max_tilt_deg brought back to it (r5: a bake's
    stray texels on the bib drew white specular shards). Returns the texels and the counts."""
    n = np.asarray(rgb, dtype=np.float64) * 2 - 1
    out = n.copy()
    f = valid & flat
    out[f] = (0.0, 0.0, 1.0)
    cz = math.cos(math.radians(max_tilt_deg))
    ln = np.linalg.norm(out, axis=1)
    ln[ln < 1e-9] = 1.0
    u = out / ln[:, None]
    steep = valid & ~flat & (u[:, 2] < cz)
    xy = u[steep, :2]
    r = np.linalg.norm(xy, axis=1)
    r[r < 1e-9] = 1.0
    sz = math.sin(math.radians(max_tilt_deg))
    u[steep] = np.column_stack([xy / r[:, None] * sz, np.full(len(xy), cz)])
    out[valid & ~flat] = u[valid & ~flat]
    bad = valid & flat & (n[:, 2] < cz)
    return ((out + 1) / 2).astype(np.float32), {"flat": int(f.sum()), "flat_were_steep": int(bad.sum()),
                                                "clamped": int(steep.sum())}


def chain_length(q: np.ndarray) -> float:
    """A polyline's length (m), points n x 3."""
    q = np.asarray(q, dtype=np.float64)
    return float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum()) if len(q) > 1 else 0.0


def smooth_points(co: np.ndarray, nbrs: list, w: np.ndarray, rounds: int, lam: float = 0.5,
                  mu: float = -0.53) -> np.ndarray:
    """Taubin smoothing (no shrink) of points co (n x 3): each round moves every point toward its neighbours' mean
    (nbrs: one index array per point; an empty one keeps it) by lam then mu, scaled by its weight w (0: pinned). r5:
    a built bib's side rows followed the body's bumps row by row and drew a jagged edge."""
    co = np.array(co, dtype=np.float64)
    w = np.asarray(w, dtype=np.float64)[:, None]
    for _ in range(rounds):
        for f in (lam, mu):
            avg = np.array([co[nb].mean(axis=0) if len(nb) else co[i] for i, nb in enumerate(nbrs)])
            co = co + (avg - co) * f * w
    return co


def chains(edges: list[tuple[int, int]]) -> list[list[int]]:
    """The edges (vertex index pairs) walked into chains of vertex indices: open chains from their ends first, then
    the closed loops (a loop's first vertex repeated at its end); a branch point starts a new chain."""
    adj: dict[int, list[int]] = {}
    for a, b in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    used: set[frozenset] = set()
    out = []
    starts = [v for v, n in adj.items() if len(n) != 2] + list(adj)
    for s in starts:
        for nb in adj[s]:
            if frozenset((s, nb)) in used:
                continue
            ch, prev, cur = [s], s, nb
            used.add(frozenset((s, nb)))
            while True:
                ch.append(cur)
                nxt = [n for n in adj[cur] if frozenset((cur, n)) not in used]
                if len(adj[cur]) != 2 or not nxt:
                    break
                prev, cur = cur, nxt[0]
                used.add(frozenset((prev, cur)))
            out.append(ch)
    return out


def sample_chain(pts: np.ndarray, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Points every `step` m along a polyline (n x 3) and their arc lengths from its start."""
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    arc = np.concatenate([[0.0], np.cumsum(seg)])
    if arc[-1] <= 0:
        return pts[:1].copy(), np.zeros(1)
    s = np.arange(0.0, arc[-1] + step * 0.5, step)
    out = np.stack([np.interp(s, arc, pts[:, k]) for k in range(3)], axis=1)
    return out, s


def stitch(d: np.ndarray, s: np.ndarray, rows, width: float, dash: float, gap: float, texel: float) -> np.ndarray:
    """The stitching's coverage in [0, 1] per texel from its distance d (m) to the edge and its arc length s (m) along
    it: one dashed row at each offset of rows (m), width wide, dash long with gap between, anti-aliased over a texel."""
    d, s = np.asarray(d, dtype=np.float64), np.asarray(s, dtype=np.float64)
    period = dash + gap
    u = np.mod(s, period)
    along = np.clip(np.minimum(u, dash - u) / texel + 0.5, 0.0, 1.0)
    cov = np.zeros(len(d))
    for off in rows:
        cov = np.maximum(cov, np.clip((width / 2 - np.abs(d - off)) / texel + 0.5, 0.0, 1.0))
    return cov * along


def around_leg(p: np.ndarray, centres: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per point on a leg (x carries its side) the signed arc distance (m) around the leg from its outseam (the
    outermost side, +: toward the back, +y) and its radius; centres: (z, cx, cy) rows of that leg, sorted by z."""
    cx = np.interp(p[:, 2], centres[:, 0], centres[:, 1])
    cy = np.interp(p[:, 2], centres[:, 0], centres[:, 2])
    side = np.sign(cx)
    out_ = side * (p[:, 0] - cx)
    back = p[:, 1] - cy
    r = np.hypot(out_, back)
    return r * np.arctan2(back, out_), r


def wash_weight(a: np.ndarray, r: np.ndarray, z: np.ndarray, p: np.ndarray, cfg) -> np.ndarray:
    """art #199 r12 R: the washed denim's soft fade on a leg: per point its share (0..amount) of the lighter denim,
    from around_leg's arc a and radius r (the front: the arc a quarter turn from the outseam toward -y), its height z
    and rest position p. cfg: amount, knee z, knee half-width, thigh z, thigh half-width, the thigh's share: two
    Gaussian bands in z, on the front, fading round the sides (cos^1.5), broken by a slow 6 cm value noise so they
    read as wear, not stripes or blotches."""
    amt, kz, ks, tz, ts, tk = (float(x) for x in cfg)
    th = a / np.maximum(r, 1e-6)
    front = np.clip(-np.sin(th), 0.0, 1.0) ** 1.5
    band = np.exp(-((z - kz) / ks) ** 2) + tk * np.exp(-((z - tz) / ts) ** 2)
    wear = 0.55 + 0.9 * value_noise(p, 0.06, seed=31)
    return np.clip(amt * front * np.minimum(band, 1.0) * wear, 0.0, amt)


def stretch_to(col_lin: np.ndarray, measured_srgb, target_srgb) -> np.ndarray:
    """col_lin scaled per channel by the linear ratio of target to measured (a render's colour to the concept's)."""
    return col_lin * to_linear(target_srgb) / np.maximum(to_linear(measured_srgb), 1e-9)


def polyline_dist(q: np.ndarray, pts) -> tuple[np.ndarray, np.ndarray]:
    """Per 2D point of q (N x 2) its distance to the polyline pts ((a, b) pairs, at least 2) and the arc length (m)
    along the polyline at its nearest point (art #199 r12 N: the front's fly and pocket-mouth stitch lines drawn on
    the legs' texels by their (x, z))."""
    q = np.asarray(q, dtype=np.float64).reshape(-1, 2)
    best, arc = np.full(len(q), np.inf), np.zeros(len(q))
    s0 = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
        ab = b - a
        ln = float(np.hypot(*ab))
        t = np.clip(((q - a) @ ab) / max(ln * ln, 1e-18), 0.0, 1.0)
        d = np.hypot(*(q - (a + t[:, None] * ab)).T)
        m = d < best
        best[m], arc[m] = d[m], s0 + t[m] * ln
        s0 += ln
    return best, arc


def parse_lines(spec: str) -> list[list[tuple[float, float]]]:
    """'x:z/x:z/...;x:z/...' (m) as polylines of (x, z) points; '' none."""
    return [[tuple(float(v) for v in p.split(":")) for p in ln.split("/")] for ln in spec.split(";") if ln.strip()]

