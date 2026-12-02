"""The sneaker's side profile target (art #199 r12 L), no bpy: unittest-tested in tools/tests/test_sneaker_profile.py.

The concept's shoe is traced by hand in the concept's pixels (the spec's [shoe_profile]: `top`, `bottom`, `sole`
chains, toe to heel) and normalised by the shoe's length (`load`): x 0 at the toe's front, 1 at the heel's back; z up.
Two uses:
- the drive: sneaker_geom builds the upper's heights from it at the foot's own length (`height`: a chain's height over
  the local bottom, as a fraction of the length, at a fraction of the length from the toe);
- the check: the build's side silhouette (its triangles seen from the outside, looking down `elev_deg` as the concept's
  camera does), boxed to the same length, against the traced polygon's (`overlap`: the IoU of the two masks on a
  grid, like Gate 2's silhouette overlap, and where they differ).
"""
from __future__ import annotations

import math
import tomllib
from pathlib import Path

Pt2 = tuple[float, float]


def _norm(chains: dict, x0: float, length: float, y0: float) -> dict:
    return {k: [((x - x0) / length, (y0 - y) / length) for x, y in v] for k, v in chains.items()}


def load(path: str | Path, table: str = "shoe_profile") -> dict:
    """The spec's traced profile, normalised: {"top", "bottom", "sole": [(x, z)], "poly": the closed silhouette (top
    toe to heel, then the bottom back), "elev_deg", "length_px"}; x 0 at the toe, 1 at the heel, z from the lowest
    point, both / the length."""
    with open(path, "rb") as f:
        raw = tomllib.load(f)[table]
    return from_px({k: raw[k] for k in ("top", "bottom", "sole")}, float(raw.get("elev_deg", 0.0)))


def from_px(chains: dict, elev_deg: float = 0.0) -> dict:
    pts = chains["top"] + chains["bottom"]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0 = max(p[1] for p in pts)
    out = _norm(chains, x0, x1 - x0, y0)
    ends = (out["top"][0], out["top"][-1])
    out["poly"] = out["top"] + [p for p in out["bottom"][::-1] if p not in ends]
    out["elev_deg"] = elev_deg
    out["length_px"] = x1 - x0
    return out


def monotone(chain: list[Pt2]) -> list[Pt2]:
    """The chain's points while x rises (the heel's back, where the top line turns down, dropped)."""
    out = [chain[0]]
    for p in chain[1:]:
        if p[0] > out[-1][0]:
            out.append(p)
    return out


def at(chain: list[Pt2], x: float) -> float:
    """A chain's z at x (linear between its points, clamped at its ends; the chain rising in x)."""
    if x <= chain[0][0]:
        return chain[0][1]
    for (xa, za), (xb, zb) in zip(chain, chain[1:]):
        if x <= xb:
            return za + (zb - za) * (x - xa) / max(1e-12, xb - xa)
    return chain[-1][1]


def drive_top(prof: dict, heel_back: float = 0.985) -> list[Pt2]:
    """The top chain for the drive: toe to the heel tab (its points behind heel_back, the heel's back face, dropped)."""
    return [p for p in monotone(prof["top"]) if p[0] <= heel_back]


def height(prof: dict, chain: str, x: float) -> float:
    """A chain's height over the outsole's bottom at x (fractions of the length): `top` (the drive's) or `sole`."""
    c = drive_top(prof) if chain == "top" else monotone(prof[chain])
    return at(c, x) - at(monotone(prof["bottom"]), x)


# ---- the silhouette check ----------------------------------------------------------------------------------------

def side_tris(verts: list[tuple[float, float, float]], faces: list[tuple[int, ...]], elev_deg: float,
              v_min: float | None = None) -> list:
    """The shoe's faces (fanned to triangles) seen from its outside (+v) looking down elev_deg, toe on the left
    (v_min: only the faces whose mean v is at least this: the near half and the middle, as the concept's ankle hides
    the far collar):
    screen x = the tip's u - u, y = z cos e - v sin e (the far side higher); boxed: x 0..1 over the length, y from the
    lowest point, both / the length."""
    e = math.radians(elev_deg)
    umax = max(q[0] for q in verts)
    pts = [(umax - u, z * math.cos(e) - v * math.sin(e)) for u, v, z in verts]
    L = max(p[0] for p in pts) - min(p[0] for p in pts)
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    pts = [((x - x0) / L, (y - y0) / L) for x, y in pts]
    keep = [f for f in faces if v_min is None or sum(verts[i][1] for i in f) / len(f) >= v_min]
    return [(pts[f[0]], pts[f[i]], pts[f[i + 1]]) for f in keep for i in range(1, len(f) - 1)]


def _inside_tri(p: Pt2, a: Pt2, b: Pt2, c: Pt2) -> bool:
    d1 = (p[0] - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (p[1] - b[1])
    d2 = (p[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (p[1] - c[1])
    d3 = (p[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (p[1] - a[1])
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def mask_tris(tris: list, cell: float = 0.005) -> set:
    """The grid cells (i, j) whose centres ((i + 0.5) cell, (j + 0.5) cell) lie in any triangle."""
    out = set()
    for a, b, c in tris:
        i0, i1 = int(min(a[0], b[0], c[0]) / cell), int(max(a[0], b[0], c[0]) / cell)
        j0, j1 = int(min(a[1], b[1], c[1]) / cell), int(max(a[1], b[1], c[1]) / cell)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                if (i, j) not in out and _inside_tri(((i + 0.5) * cell, (j + 0.5) * cell), a, b, c):
                    out.add((i, j))
    return out


def mask_poly(poly: list[Pt2], cell: float = 0.005) -> set:
    """The grid cells whose centres lie in a closed polygon (even-odd)."""
    out = set()
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    n = len(poly)
    for i in range(int(min(xs) / cell), int(max(xs) / cell) + 1):
        for j in range(int(min(ys) / cell), int(max(ys) / cell) + 1):
            x, y = (i + 0.5) * cell, (j + 0.5) * cell
            inside = False
            for k in range(n):
                (xa, ya), (xb, yb) = poly[k - 1], poly[k]
                if (ya > y) != (yb > y) and x < xa + (xb - xa) * (y - ya) / (yb - ya):
                    inside = not inside
            if inside:
                out.add((i, j))
    return out


def iou(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b))


def overlap(verts, faces, prof: dict, cell: float = 0.005, v_min: float | None = -0.025) -> dict:
    """The build's side silhouette (its near half and middle, v >= v_min m; the box from all its points) against the
    traced one: the IoU, the build's cells outside the trace and the
    trace's the build misses (fractions of the trace's), the heights' mean difference in 5 bands along the length
    (the build's top minus the trace's, fractions of the length: + taller)."""
    b = mask_tris(side_tris(verts, faces, prof["elev_deg"], v_min), cell)
    t = mask_poly(prof["poly"], cell)
    bands = []
    for k in range(5):
        cols = range(int(k * 0.2 / cell), int((k + 1) * 0.2 / cell))
        d = [(max((j for i_, j in b if i_ == i), default=0) - max((j for i_, j in t if i_ == i), default=0)) * cell
             for i in cols]
        bands.append(round(sum(d) / len(d), 4))
    return {"iou": round(iou(b, t), 4), "extra": round(len(b - t) / max(1, len(t)), 4),
            "missed": round(len(t - b) / max(1, len(t)), 4), "top_diff_bands": bands, "masks": (b, t)}


def overlay_png(path: str | Path, b: set, t: set, cell: float = 0.005, scale: int = 3) -> None:
    """The two masks in one picture (toe left): both grey, the build only blue, the trace only red."""
    import struct
    import zlib
    w, h = int(1.04 / cell), int(0.5 / cell)
    rows = []
    for jj in range(h - 1, -1, -1):
        row = []
        for i in range(w):
            k = (i in range(w)) and ((i, jj) in b, (i, jj) in t)
            col = {(True, True): (150, 150, 150), (True, False): (60, 110, 230), (False, True): (225, 60, 50)}.get(
                k, (245, 245, 245))
            row += [col] * scale
        rows += [row] * scale
    raw = b"".join(b"\x00" + bytes(v for p in r for v in p) for r in rows)

    def ch(tag, d):
        return struct.pack(">I", len(d)) + tag + d + struct.pack(">I", zlib.crc32(tag + d) & 0xffffffff)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w * scale, h * scale, 8, 2, 0, 0, 0))
                           + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))
