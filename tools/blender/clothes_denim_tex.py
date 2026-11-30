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


def denim(p: np.ndarray, base_srgb, weft_srgb, pitch: float = 0.0025, seed: int = 7,
          weft: float = 0.16, slub: float = 0.10, fibre: float = 0.07, fade: float = 0.10) -> np.ndarray:
    """The denim's linear colour (n x 3) at points p (n x 3, m): the base blue with the twill's lighter weft lines
    (weft share), vertical warp slubs, fibre noise and a slow fade; its median is the base colour."""
    base, wcol = to_linear(base_srgb), to_linear(weft_srgb)
    t = twill(p, pitch)[:, None]
    col = base * (1 - weft * t) + wcol * weft * t
    s = value_noise(p, (0.0012, 0.0012, 0.012), seed)  # the warp's slubs: streaks along the leg (z)
    n = value_noise(p, 0.0009, seed + 1)
    g = value_noise(p, 0.12, seed + 2)
    col = col * (1 + slub * (s - 0.5))[:, None] * (1 + fibre * (n - 0.5))[:, None] * (1 + fade * (g - 0.5))[:, None]
    return col * (base / np.maximum(np.median(col, axis=0), 1e-9))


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


def stretch_to(col_lin: np.ndarray, measured_srgb, target_srgb) -> np.ndarray:
    """col_lin scaled per channel by the linear ratio of target to measured (a render's colour to the concept's)."""
    return col_lin * to_linear(target_srgb) / np.maximum(to_linear(measured_srgb), 1e-9)
