"""The pinball field's shapes (art #412) as plain Python: every mesh of the table from tools/blender/pinball_field_dims.toml,
points in the table's frame (cm; x right, y up, z toward the player). No bpy: pinball_field_build.py turns the result
into Blender objects, tools/tests/test_props_pinball_field.py checks it.

nodes() returns {node name: Shape}. A Shape is a list of solids; each solid is its own shell (verts, faces, one material
name per face), so nothing needs booleans: parts sit in or on one another, as real assemblies do.
"""
from __future__ import annotations

import math
import tomllib
from pathlib import Path

D = tomllib.loads(Path(__file__).with_name("pinball_field_dims.toml").read_text(encoding="utf-8"))
HX, HZ = D["field"]["size"][0] / 2, D["field"]["size"][1] / 2
BOD, INS = D["bodies"], D["inserts"]
TAU = 2 * math.pi


class Shape:
    """One node's solids: [(verts, faces, mats)], faces as vertex index tuples, counter-clockwise seen from outside."""

    def __init__(self) -> None:
        self.solids: list = []

    def add(self, verts: list, faces: list, mats) -> "Shape":
        self.solids.append((verts, faces, [mats] * len(faces) if isinstance(mats, str) else list(mats)))
        return self

    # --- turned parts ---
    def lathe(self, at, prof: list, segs: int, mats, turn: float = 0.0) -> "Shape":
        """prof: [(r, y)] from the bottom's middle or rim to the top's; mats: one, or one per profile step. A radius of
        0 closes to a point; an open end stays open (hidden)."""
        v, f, m = [], [], []
        rings = []
        for r, y in prof:
            if r <= 1e-6:
                rings.append([len(v)])
                v.append((at[0], y, at[1]))
            else:
                rings.append(list(range(len(v), len(v) + segs)))
                v += [(at[0] + r * math.cos(turn + TAU * k / segs), y, at[1] + r * math.sin(turn + TAU * k / segs))
                      for k in range(segs)]
        for i, (a, b) in enumerate(zip(rings, rings[1:])):
            mat = mats if isinstance(mats, str) else mats[i]
            for k in range(segs):
                q = (k + 1) % segs
                if len(a) == 1 and len(b) == 1:
                    continue
                if len(a) == 1:
                    f.append((a[0], b[k], b[q]))
                elif len(b) == 1:
                    f.append((a[k], b[0], a[q]))
                else:
                    f.append((a[k], b[k], b[q], a[q]))
                m.append(mat)
        self.solids.append((v, f, m))
        return self

    # --- flat outlines pushed up ---
    def plate(self, outline: list, y0: float, y1: float, mats, bevel: float = 0.0, segs: int = 1) -> "Shape":
        """A closed outline [(x, z)] from y0 to y1, its top edge rounded by bevel; mats: (side, bevel, top) or one.
        The outline must be star-shaped about its middle or convex (its top is one polygon, triangulated later)."""
        side, bev, top = (mats,) * 3 if isinstance(mats, str) else mats
        pts = ccw(outline)
        n = len(pts)
        levels = [(0.0, y0), (0.0, y1 - bevel)]
        bev_from = len(levels) - 1
        for i in range(1, segs + 1 if bevel > 0 else 0):
            a = math.pi / 2 * i / segs
            levels.append((bevel * (1 - math.cos(a)), y1 - bevel + bevel * math.sin(a)))
        v, f, m = [], [], []
        for inset, y in levels:
            v += [(x, y, z) for x, z in (offset(pts, -inset) if inset else pts)]
        for lv in range(len(levels) - 1):
            for k in range(n):
                q = (k + 1) % n
                a, b = lv * n, (lv + 1) * n
                f.append((a + k, b + k, b + q, a + q))
                m.append(bev if lv >= bev_from else side)
        t = (len(levels) - 1) * n
        f.append(tuple(range(t + n - 1, t - 1, -1)))
        m.append(top)
        self.solids.append((v, f, m))
        return self

    def band(self, outer: list, inner: list, y0: float, y1: float, mat: str, lip: float = 0.0) -> "Shape":
        """A flat ring between two outlines with the same number of points, its walls down to y0."""
        n = len(outer)
        v = [(x, y0, z) for x, z in outer] + [(x, y1 - lip, z) for x, z in outer]
        o2 = [lerp2(a, b, 0.25) for a, b in zip(outer, inner)] if lip else outer
        i2 = [lerp2(a, b, 0.75) for a, b in zip(outer, inner)] if lip else inner
        v += [(x, y1, z) for x, z in o2] + [(x, y1, z) for x, z in i2]
        v += [(x, y1 - lip, z) for x, z in inner] + [(x, y0, z) for x, z in inner]
        f = []
        cw = area(outer) < 0
        for lv in range(5):
            for k in range(n):
                q = (k + 1) % n
                a, b = lv * n, (lv + 1) * n
                f.append((a + q, b + q, b + k, a + k) if cw else (a + k, b + k, b + q, a + q))
        self.solids.append((v, f, [mat] * len(f)))
        return self

    def box(self, at, size, mat: str, frame=None, bevel: float = 0.0) -> "Shape":
        """A box about `at` (x, y, z) of `size`; frame: a point -> a point in the table's frame; every edge bevelled."""
        hx, hy, hz = (s / 2 for s in size)
        b = min(bevel, hx * 0.45, hy * 0.45, hz * 0.45)
        fr = frame or (lambda p: p)
        if b <= 0:
            c = [(sx * hx, sy * hy, sz * hz) for sy in (-1, 1) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
            v = [fr((at[0] + x, at[1] + y, at[2] + z)) for x, y, z in c]
        else:
            idx, v, faces = {}, [], []
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sz in (-1, 1):
                        for ax in range(3):
                            p = [sx * (hx - b), sy * (hy - b), sz * (hz - b)]
                            p[ax] = (sx * hx, sy * hy, sz * hz)[ax]
                            idx[sx, sy, sz, ax] = len(v)
                            v.append(fr((at[0] + p[0], at[1] + p[1], at[2] + p[2])))
            ring = ((-1, -1), (1, -1), (1, 1), (-1, 1))
            for ax in range(3):
                u, w = (ax + 1) % 3, (ax + 2) % 3
                for s in (-1, 1):
                    q = []
                    for a, c in ring:
                        k = [0, 0, 0]
                        k[ax], k[u], k[w] = s, a, c
                        q.append(idx[(*k, ax)])
                    faces.append(tuple(q if s > 0 else q[::-1]))
            for ax in range(3):       # the twelve edges
                u, w = (ax + 1) % 3, (ax + 2) % 3
                for a, c in ring:
                    k0, k1 = [0, 0, 0], [0, 0, 0]
                    k0[ax], k1[ax] = -1, 1
                    for k in (k0, k1):
                        k[u], k[w] = a, c
                    q = [idx[(*k0, u)], idx[(*k1, u)], idx[(*k1, w)], idx[(*k0, w)]]
                    faces.append(tuple(q if a * c < 0 else q[::-1]))
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sz in (-1, 1):
                        q = [idx[sx, sy, sz, ax] for ax in range(3)]
                        faces.append(tuple(q if sx * sy * sz > 0 else q[::-1]))
        self.solids.append((v, faces, [mat] * len(faces)))
        return self

    def tube(self, path: list, r: float, mat: str, segs: int = 8) -> "Shape":
        """A round wire along a 3D polyline, its ends closed."""
        v, f = [], []
        prev = None
        for i, p in enumerate(path):
            a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
            t = unit(sub(b, a))
            n = unit(cross(t, prev if prev and abs(dot(prev, t)) < 0.95 else ((0, 1, 0) if abs(t[1]) < 0.9 else (1, 0, 0))))
            w = cross(t, n)
            prev = cross(n, t)
            v += [tuple(p[k] + r * (math.cos(TAU * s / segs) * n[k] + math.sin(TAU * s / segs) * w[k]) for k in range(3))
                  for s in range(segs)]
        for i in range(len(path) - 1):
            for s in range(segs):
                q = (s + 1) % segs
                a, b = i * segs, (i + 1) * segs
                f.append((a + s, a + q, b + q, b + s))
        f.append(tuple(range(segs - 1, -1, -1)))
        f.append(tuple(range((len(path) - 1) * segs, len(path) * segs)))
        self.solids.append((v, f, [mat] * len(f)))
        return self


# --- small vectors --------------------------------------------------------------------------------------------------
def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return tuple(x / n for x in a)


def lerp2(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def area(p: list) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def ccw(p: list) -> list:
    """Positive area in (x, z): seen from above (y toward the eye, z down the picture) that runs clockwise."""
    return list(p) if area(p) > 0 else list(p)[::-1]


def offset(p: list, d: float, blunt: float = 0.25) -> list:
    """The closed outline (positive area) moved outward by d (inward when negative), corners mitred; one sharper than `blunt` is cut short."""
    out = []
    n = len(p)
    for i in range(n):
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        n1 = unit((b[1] - a[1], -(b[0] - a[0])))
        n2 = unit((c[1] - b[1], -(c[0] - b[0])))
        k = 1 + dot(n1, n2)
        k = max(k, blunt)
        out.append((b[0] + d * (n1[0] + n2[0]) / k, b[1] + d * (n1[1] + n2[1]) / k))
    return out


def rounded(p: list, r, step: float = 15.0) -> list:
    """The closed outline with each corner replaced by an arc of radius r (one, or one per corner; positive area)."""
    p = list(p)
    rs = [r] * len(p) if not isinstance(r, (list, tuple)) else list(r)
    if area(p) < 0:
        p, rs = p[::-1], rs[::-1]
    out = []
    for i, b in enumerate(p):
        u, w = unit(sub(p[i - 1], b)), unit(sub(p[(i + 1) % len(p)], b))
        half = math.acos(max(-1.0, min(1.0, dot(u, w)))) / 2
        rr = rs[i]
        if rr <= 0 or half > math.pi / 2 - 0.02:
            out.append(b)
            continue
        t = rr / math.tan(half)
        c = unit((u[0] + w[0], u[1] + w[1]))
        cen = (b[0] + c[0] * rr / math.sin(half), b[1] + c[1] * rr / math.sin(half))
        s, e = (b[0] + u[0] * t, b[1] + u[1] * t), (b[0] + w[0] * t, b[1] + w[1] * t)
        a0, a1 = math.atan2(s[1] - cen[1], s[0] - cen[0]), math.atan2(e[1] - cen[1], e[0] - cen[0])
        da = (a1 - a0 + math.pi) % TAU - math.pi
        k = max(2, math.ceil(abs(math.degrees(da)) / step))
        out += [(cen[0] + rr * math.cos(a0 + da * j / k), cen[1] + rr * math.sin(a0 + da * j / k)) for j in range(k + 1)]
    return out


def circle(at, r: float, segs: int, turn: float = 0.0) -> list:
    return [(at[0] + r * math.cos(turn + TAU * k / segs), at[1] + r * math.sin(turn + TAU * k / segs)) for k in range(segs)]


def yaw_frame(at, yaw_deg: float):
    """A node's frame: a local point -> the table's frame (Godot: +x turned by yaw about +y goes toward -z)."""
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    return lambda p: (at[0] + p[0] * c + p[2] * s, at[1] + p[1], at[2] - p[0] * s + p[2] * c)


def ends(name: str) -> tuple:
    """A wall body's two ends on its middle line (x, z)."""
    b = BOD[name]
    fr = yaw_frame(b["at"], b["yaw"])
    along = 0 if b["box"][0] >= b["box"][2] else 2
    h = b["box"][along] / 2
    p, q = [0, 0, 0], [0, 0, 0]
    p[along], q[along] = -h, h
    a, c = fr(p), fr(q)
    return (a[0], a[2]), (c[0], c[2])


# --- rails: one profile swept along a path, cut into its bodies ------------------------------------------------------
def sweep(shapes: dict, path: list, owners: list, prof, cap: bool = True) -> None:
    """path: [(x, z)]; owners: per path step the body that carries it; prof(i) -> [(offset to the right of the path, y,
    the material of the step to the next point)] at path point i, from the left foot over the top to the right foot.
    Each body gets its own open strip whose cut ends lie on its neighbour's: seen as one rail."""
    n = len(path)
    rights = []
    for i in range(n):
        d1 = unit(sub(path[i], path[i - 1])) if i else None
        d2 = unit(sub(path[i + 1], path[i])) if i < n - 1 else None
        d1, d2 = d1 or d2, d2 or d1
        r1, r2 = (-d1[1], d1[0]), (-d2[1], d2[0])
        k = 1 + dot(r1, r2)
        rights.append(((r1[0] + r2[0]) / k, (r1[1] + r2[1]) / k))
    start = 0
    while start < n - 1:
        end = start
        while end < n - 1 and owners[end] == owners[start]:
            end += 1
        v, f, m = [], [], []
        np_ = 0
        for i in range(start, end + 1):
            pr = prof(i)
            np_ = len(pr)
            v += [(path[i][0] + rights[i][0] * o, y, path[i][1] + rights[i][1] * o) for o, y, _ in pr]
        mats = [x[2] for x in prof(start)]
        for i in range(end - start):
            for k in range(np_ - 1):
                a, b = i * np_ + k, (i + 1) * np_ + k
                f.append((a, a + 1, b + 1, b))
                m.append(mats[k])
        if cap and start == 0:
            f.append(tuple(range(np_ - 1, -1, -1)))
            m.append("dark")
        if cap and end == n - 1:
            f.append(tuple(range((end - start) * np_, (end - start + 1) * np_)))
            m.append("dark")
        shapes[owners[start]].solids.append((v, f, m))
        start = end


def rail_profile(half: float, h: float, lip: float, line: float, steel_h: float = 0.42):
    """The house rail: a teal foot light, a dark body, brushed-steel lips and the thin teal line sunk between them."""
    s = D["rail"]["line_sink"]
    b = D["rail"]["bevel"]
    fh, fs = D["rail"]["foot"][0], 0.12
    left = [(-half + fs, 0.0, "foot"), (-half + fs, fh - 0.15, "dark"), (-half, fh, "dark"),
            (-half, h - steel_h, "groove"), (-half + 0.05, h - steel_h + 0.05, "steel"), (-half, h - steel_h + 0.1, "steel"),
            (-half, h - b, "steel"), (-half + b, h, "steel"), (-half + lip, h, "groove"), (-line / 2, h - s, "teal")]
    right = [(-o, y) for o, y, _ in left[::-1]]
    mats = [m for _, _, m in left[:-1]][::-1]
    out = left + [(o, y, mats[i] if i < len(mats) else "") for i, (o, y) in enumerate(right)]
    return lambda i: out


def double_rail(half: float, over: float | None = None, r: dict = D["rail"]):
    """The approved concept's rail: a dark body on a teal foot light, carrying two round steel bars with a dark gap between.
    The bars overhang the body only over the ball's top, where nothing meets them; `r`: the bars' numbers."""
    fh, fs = D["rail"]["foot"][0], 0.12
    (y0, y1), out, gap = r["bar_y"], half + (r["bar_out"] if over is None else over), r["bar_gap"] / 2
    mid = (out + gap) / 2
    e = (out - gap) * 0.22
    left = [(-half + fs, 0.0, "foot"), (-half + fs, fh - 0.15, "dark"), (-half, fh, "dark"), (-half, y0, "bar"),
            (-out, (y0 + y1) / 2 - 0.1, "bar"), (-out + e, y1 - 0.12, "bar"), (-mid, y1, "bar"), (-gap - e, y1 - 0.12, "bar"),
            (-gap, (y0 + y1) / 2, "groove"), (-gap, y0 + 0.1, "groove")]
    right = [(-o, y) for o, y, _ in left[::-1]]
    mats = [m for _, _, m in left[:-1]][::-1]
    out_ = left + [(o, y, mats[i] if i < len(mats) else "") for i, (o, y) in enumerate(right)]
    return lambda i: out_


def run_in(path: list, owners: list, half: float, starts: bool = True, stops: bool = True, r: dict = D["rail"]) -> tuple:
    """A double rail's path, owners and profile with its bars drawn together where an end runs into its post."""
    near = D["rail"]["run_in"]
    path, owners, thin = list(path), list(owners), []
    if starts:
        path.insert(1, lerp2(path[0], path[1], min(0.8, near / math.dist(path[0], path[1]))))
        owners.insert(0, owners[0])
        thin.append(0)
    if stops:
        path.insert(-1, lerp2(path[-1], path[-2], min(0.8, near / math.dist(path[-1], path[-2]))))
        owners.append(owners[-1])
        thin.append(len(path) - 1)
    wide, slim = double_rail(half, r=r)(0), double_rail(half, r["bar_out_end"], r)(0)
    return path, owners, lambda i: slim if i in thin else wide


def clip(p: list, a, b) -> list:
    """The outline's part to the right of the line a -> b (x right, z toward the player: seen from above)."""
    def side(q):
        return (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
    out = []
    for q, w in zip(p, p[1:] + p[:1]):
        s0, s1 = side(q), side(w)
        if s0 >= 0:
            out.append(q)
        if (s0 >= 0) != (s1 >= 0):
            out.append(lerp2(q, w, s0 / (s0 - s1)))
    return out


def arc_path(centre, r: float, a0: float, a1: float, pieces: int) -> tuple[list, list]:
    """Points on an arc (degrees from +x toward +z) and the piece each step belongs to."""
    per = max(1, round(abs(a1 - a0) / pieces / D["rail"]["arc_step_deg"]))
    n = per * pieces
    pts = [(centre[0] + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
            centre[1] + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]
    return pts, [k // per for k in range(n)]


TURNED = []        # the turned steel caps drawn so far: (x, z, radius), so the paint can lay their light round each middle


def post(s: Shape, at, r: float | None = None, h: float | None = None, segs: int = 14) -> None:
    """A steel post: a waisted body and a chamfered cap with a hex socket."""
    p = D["post"]
    r, h = r or p["r"], h or p["h"]
    TURNED.append((*at, r + p["cap"] + 0.1))
    if h > D["tolerance"]["ball_top"]:             # over the ball's top a wide turned cap with its socket, as on the sheet
        y, c, h = D["tolerance"]["ball_top"] + 0.04, r + p["cap"], p["cap_top"]
        s.lathe(at, [(r + 0.08, 0.0), (r + 0.08, 0.26), (r, 0.36), (r, y)], 18, "steel")
        s.lathe(at, [(r, y), (c, y + 0.06), (c, h - 0.24), (c - 0.05, h - 0.1), (c - 0.17, h), (p["hole"] + 0.06, h), (p["hole"], h - 0.05),
                     (p["hole"] - 0.03, h - 0.4), (0.0, h - 0.4)], 20,
                ["dark", "steel", "bar", "bar", "steel", "groove", "groove", "groove"])
        return
    s.lathe(at, [(r, 0.0), (r, 0.45), (r * 0.8, 0.6), (r * 0.8, h - 0.95), (r, h - 0.8), (r, h - 0.1), (r - 0.1, h), (p["hex"], h)],
            segs, "steel")
    s.lathe(at, [(p["hex"] + 0.03, h + 0.005), (p["hex"] - 0.02, h - 0.2), (0.0, h - 0.2)], 6, "groove", turn=0.3)


def screw(s: Shape, at, y: float, r: float, segs: int = 9) -> None:
    s.lathe(at, [(r + 0.1, y + 0.02), (r, y + 0.03), (r - 0.09, y + 0.17), (r * 0.42, y + 0.17)],
            segs, ["groove", "steel", "steel"])
    s.lathe(at, [(r * 0.42, y + 0.17), (r * 0.38, y + 0.02), (0.0, y + 0.02)], 6, "groove", turn=0.5)


# --- the nodes --------------------------------------------------------------------------------------------------------
def walls(sh: dict) -> None:
    """The outer wall: left side up, the left corner's arc, the top, the right arc, the right side down."""
    o = D["outer"]
    lin, h = D["field"]["liner"] * 0.8, o["h"]
    a1, o1 = arc_path((-6.0, -35.0), 30.0, 180.0, 270.0, 12)
    a2, o2 = arc_path((6.0, -35.0), 30.0, 270.0, 360.0, 12)
    path = [(-HX, HZ), *a1, *a2, (HX, HZ)]
    own = ["WallLeft"] + [f"CornerLeft{k + 1}" for k in o1] + ["WallTop"] + [f"CornerRight{k + 1}" for k in o2] + ["WallRight"]

    def prof(i: int) -> list:        # the path runs clockwise seen from above: the field lies on its right
        x, z = path[i]
        out = 0.0
        if 0 < i < len(path) - 1:    # behind the arc the lip widens, never past the field's edge
            c = (-6.0, -35.0) if x < 0 else (6.0, -35.0)
            u = unit((x - c[0], z - c[1]))
            out = min(0.9, 30.0 / max(abs(u[0]), abs(u[1])) - 30.0)
        w = out + lin                # the lip is a slim bright tube
        y = D["tolerance"]["ball_top"]
        inn = lin + o["over"]        # over the ball's top it reaches in, so the wall below stays in its shade
        w += o["over"]
        return [(-out, 0.0, "dark"), (-out, h - 0.35, "bar"), (-out + 0.16 * w, h + 0.10, "bar"), ((inn - out) / 2, h + 0.30, "bar"),
                (inn - 0.16 * w, h + 0.10, "bar"), (inn, h - 0.30, "bar"), (inn - 0.16, y + 0.05, "groove"), (lin, y + 0.03, "dark"),
                (lin, D["outer"]["foot"], "foot"), (lin * 0.6, D["outer"]["foot"] - 0.06, "foot"),
                (lin * 0.6, 0.0, "")]
    sweep(sh, path, own, prof, cap=False)


def inner_rails(sh: dict) -> None:
    r = D["rail"]
    al, ol = arc_path((-6.0, -35.0), 23.0, 180.0, 220.0, 4)
    ar, or_ = arc_path((6.0, -35.0), 18.0, 360.0, 320.0, 4)
    sweep(sh, *run_in([(-29.0, -8.0), *al], ["OrbitLeftWall"] + [f"OrbitLeftArc{k + 1}" for k in ol], 0.5))
    sweep(sh, *run_in([(24.0, -8.0), *ar], ["OrbitRightWall"] + [f"OrbitRightArc{4 - k}" for k in or_], 0.5))
    post(sh["OrbitLeftWall"], (-29.0, -8.0))
    post(sh["OrbitLeftArc4"], al[-1])
    post(sh["OrbitRightWall"], (24.0, -8.0))
    post(sh["OrbitRightArc1"], ar[-1])
    for side, m in (("Left", 1), ("Right", -1)):
        def q(x, z, m=m):
            return (x, z) if m > 0 else (-5.0 - x, z)
        a, b, c = q(-29.0, 0.0), q(-29.0, 18.87), q(-20.0, 28.6)
        sweep(sh, *run_in([a, b, c], [f"Channel{side}", f"InlaneInner{side}"], 0.5))
        post(sh[f"Channel{side}"], a)
        e = ends(f"InlaneOuter{side}")
        e = e if e[0][1] < e[1][1] else e[::-1]       # from the wall down to the flipper
        d = unit(sub(e[1], e[0]))
        s0 = (e[0][0] + d[0] * 1.15, e[0][1] + d[1] * 1.15)
        sweep(sh, *run_in([s0, e[1]], [f"InlaneOuter{side}"], 0.5, starts=False))
        if side == "Right":        # it stands over the low lane wall: its end cut along that wall and closed in steel
            v, f, m = sh["InlaneOuterRight"].solids[-1]
            for i in range(len(double_rail(0.5)(0))):
                t = (30.5 - 0.4 - 0.03 - v[i][0]) / d[0]
                v[i] = (v[i][0] + d[0] * t, v[i][1], v[i][2] + d[1] * t)
            m[next(k for k, q in enumerate(f) if len(q) > 4 and 0 in q)] = "steel"
        post(sh[f"InlaneOuter{side}"], e[1])
    # the launch lane's wall, drawn low so the ball behind it shows from the seat (the engineer, 2026-12-23, art #412); its
    # collision stays 4 cm. The ball rolls beside its bars, so they keep within the tolerance's reach
    lw = D["lane_wall"]
    sweep(sh, *run_in([(30.5, 62.0), (30.5, -33.0)], ["ShooterWall"], 0.4, r=lw))
    for z in (62.0, -33.0):
        post(sh["ShooterWall"], (30.5, z), r=lw["post"][0], h=lw["post"][1])
    for i in range(1, 5):          # the top lanes' guides: short blades with round steel ends
        x, _, z = BOD[f"LaneGuide{i}"]["at"]
        ln = D["lane"]
        g = rail_profile(0.4, ln["guide_h"], 0.4 - ln["guide_line"] / 2 - 0.03, ln["guide_line"], 0.36)
        w, l1 = 0.4 + ln["housing"][0], 3.25 + ln["housing"][0]                     # the dark housing it stands in
        sh[f"LaneGuide{i}"].plate(rounded([(x - w, z - l1), (x + w, z - l1), (x + w, z + l1), (x - w, z + l1)], w * 0.96, 24),
                                  0.0, ln["housing"][1], ("dark", "steel", "dark"), 0.12)
        sweep(sh, [(x, z - 3.25 + 0.42), (x, z + 3.25 - 0.42)], [f"LaneGuide{i}"], g)
        for sz in (-1, 1):
            post(sh[f"LaneGuide{i}"], (x, z + sz * 2.83), r=0.42, h=D["lane"]["guide_h"] + 0.15, segs=16)


def slings(sh: dict) -> None:
    s = D["sling"]
    for side, m in (("Left", 1), ("Right", -1)):
        def q(p, m=m):
            return p if m > 0 else (-5.0 - p[0], p[1])
        a, b, c = q((-29.0, 10.0)), q((-29.0, 18.87)), q((-20.0, 28.6))
        sl = sh[f"Sling{side}"]
        # the kicking face, on the Sling's own node: a rubber bar bulging to the collision's face, a lit line along it
        half = 0.5
        y0, y1 = s["band"]
        ym = (y0 + y1) / 2
        pr = [(-half * 0.5, y0, "rubber"), (half * 0.7, y0, "rubber"), (half, ym - 0.4, "rubber"), (half, ym - 0.18, "teal"),
              (half, ym + 0.18, "rubber"), (half, ym + 0.4, "rubber"), (half * 0.7, y1, "rubber"), (-half * 0.5, y1, "rubber"),
              (-half * 0.5, y0, "")]
        if m > 0:                                    # from a to c the field lies on the path's left
            pr = [(-o, y, pr[len(pr) - 2 - k][2] if k < len(pr) - 1 else "") for k, (o, y, _) in enumerate(pr[::-1])]
        sweep(sh, [a, c], [f"Sling{side}"], lambda i, p=pr: p)
        # the body: solid between the three walls, its cover over the ball's top reaching over all three rails
        isl = sh[f"InlaneInner{side}"]
        tri = ccw([a, b, c])
        y0, y1 = s["cover"]
        isl.plate(rounded(offset(tri, -0.3), 0.25), 0.0, y0 + 0.05, "dark")
        grow = s["cover_out"]
        isl.plate(rounded(offset(tri, grow, 0.02), grow + 0.1, 20), y0, y1, ("gun", "gun", "panel"), 0.2, 2)
        # the glowing outline between the posts: the two rail sides on the body, the kicking side on the Sling, so it flashes
        lw = s["line"]
        for (p0, p1), node, w in (((a, b), isl, lw), ((b, c), isl, lw), ((a, c), sl, lw * 1.7)):
            u = unit(sub(p1, p0))
            n = (-u[1], u[0])
            mid = ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3)
            if dot(n, sub(mid, p0)) < 0:
                n = (-n[0], -n[1])
            t0 = 1.6 if p0 != a else 2.0
            t1 = 2.4 if node is isl and p1 == c else 1.7             # the two meet at a sharp corner: the short one stops before it
            e0 = (p0[0] + u[0] * t0 + n[0] * 0.05, p0[1] + u[1] * t0 + n[1] * 0.05)
            e1 = (p1[0] - u[0] * t1 + n[0] * 0.05, p1[1] - u[1] * t1 + n[1] * 0.05)
            for k, (hw, mt, top) in enumerate(((w / 2 + 0.16, "groove", 0.05), (w / 2, "teal", 0.10))):
                bar = [(e0[0] - n[0] * hw, e0[1] - n[1] * hw), (e1[0] - n[0] * hw, e1[1] - n[1] * hw),
                       (e1[0] + n[0] * hw, e1[1] + n[1] * hw), (e0[0] + n[0] * hw, e0[1] + n[1] * hw)]
                node.plate(rounded(bar, hw * 0.9), y1 - 0.02, y1 + top, mt, 0.04 if k else 0.0)
        # its screw
        mid = ((a[0] + b[0] * 1.6 + c[0]) / 3.6, (a[1] + b[1] * 1.6 + c[1]) / 3.6)
        screw(isl, mid, y1 + 0.03, 0.5)
        for p in (a, b, c):
            TURNED.append((*p, 1.2))
            isl.lathe(p, [(1.02, y1 - 0.02), (1.02, y1 + 0.26), (0.84, y1 + 0.44), (0.60, y1 + 0.44), (0.56, y1 + 0.34), (0.42, y1 + 0.34),
                          (0.4, y1 + 0.5), (0.27, y1 + 0.55)], 20, ["steel", "steel", "steel", "groove", "groove", "knob", "knob"])
            isl.lathe(p, [(0.27, y1 + 0.55), (0.24, y1 + 0.36), (0.0, y1 + 0.36)], 6, "groove")


def pops(sh: dict) -> None:
    p = D["pop"]
    dr, dy0, dy1 = p["disc"]
    wr0, wr1, share = p["window"]
    kr, ky = p["knob"]
    for i in (1, 2, 3):
        s = sh[f"Pop{i}"]
        x, _, z = BOD[f"Pop{i}"]["at"]
        at = (x, z)
        sk, skh = p["skirt"][0] if i < 3 else p["skirt3"], p["skirt"][1]
        dm = sk - p["drum_in"]
        s.lathe(at, [(sk, 0.0), (sk, skh - 0.2), (sk - 0.08, skh - 0.05), (sk - 0.22, skh), (dm, skh), (dm, skh + 0.14), (dm, skh + 0.26),
                     (dm, dy0 - 0.3), (dr - 0.3, dy0)], 28,
                ["steel", "bar", "bar", "steel", "gun", "teal", "gun", "gun"])
        # the disc: a round steel rim, a sunk black ring for the windows round the knob
        s.lathe(at, [(dr - 0.3, dy0), (dr, dy0 + 0.2), (dr, dy1 - 0.28), (dr - 0.05, dy1 - 0.04), (dr - 0.17, dy1 + 0.07), (dr - 0.30, dy1 + 0.02),
                     (wr1 + 0.08, dy1 - 0.1), (kr, dy1 - 0.1)], 36,
                ["steel", "gun", "bar", "bar", "bar", "groove", "groove"])
        n = p["windows"]
        for k in range(n):         # the lit windows, low blocks in the sunk ring
            a0 = TAU * (k - share / 2) / n
            a1 = TAU * (k + share / 2) / n
            ol = [(x + r * math.cos(a), z + r * math.sin(a)) for r, a in
                  [(wr1, a0), (wr1, (a0 + a1) / 2), (wr1, a1), (wr0, a1), (wr0, (a0 + a1) / 2), (wr0, a0)]]
            s.plate(ol, dy1 - 0.14, dy1 - 0.03, "teal", 0.04)
        s.lathe(at, [(kr, dy1 - 0.1), (kr, ky - 0.13), (kr - 0.04, ky - 0.04), (kr - 0.13, ky), (kr * 0.62, ky),
                     (kr * 0.58, ky - 0.04), (0.0, ky - 0.04)], 28, "knob")


def dock(sh: dict) -> None:
    d = D["dock"]
    s = sh["Dock"]
    at = (BOD["Dock"]["at"][0], BOD["Dock"]["at"][2])
    cr, depth = d["cup"]
    fr = d["floor_r"]
    g0, g1 = d["glow"]
    r0, r1, h = d["ring"]
    ys = lambda r: -depth * (1 - ((r - fr) / (cr - fr)) ** 2) if r > fr else -depth      # noqa: E731  a round bowl
    s.lathe(at, [(0.0, -depth), (0.55, -depth), (0.62, -depth + 0.06), (0.95, -depth + 0.06), (1.02, -depth), (fr, -depth),
                 (g0, ys(g0)), (g1, ys(g1)), (2.05, ys(2.05)), (2.1, ys(2.1) + 0.06), (cr, 0.0), (r0, h - 0.08), (r0 + 0.08, h)],
            36, ["dark", "steel", "steel", "steel", "dark", "dark", "teal", "dark", "groove", "dark", "steel", "steel"])
    n = d["teeth"]
    s.lathe(at, [(r0 + 0.08, h), (r0 + 0.3, h), (r0 + 0.34, h - 0.12), (r1 - 0.2, h - 0.12), (r1 - 0.14, h), (r1 - 0.06, h - 0.03),
                 (r1, 0.0)], 36, ["steel", "groove", "groove", "gun", "steel", "gun"])
    for k in range(n):             # the hatch ring's segments (the concept's docking ring)
        a0, a1 = TAU * (k - 0.36) / n, TAU * (k + 0.36) / n
        ri, ro = r0 + 0.36, r1 - 0.22
        ol = [(at[0] + r * math.cos(a), at[1] + r * math.sin(a)) for r, a in
              [(ro, a0), (ro, (a0 + a1) / 2), (ro, a1), (ri, a1), (ri, (a0 + a1) / 2), (ri, a0)]]
        s.plate(ol, h - 0.14, h - 0.02, ("gun", "steel", "gun"), 0.05)


def drops(sh: dict) -> None:
    d = D["drop"]
    ww, wh = d["window"]
    fw, front = d["frame"], d["front"]
    for i in (1, 2, 3):
        b = BOD[f"Drop{i}"]
        x, _, z = b["at"]
        bw, _, bt = b["box"]
        s = sh[f"Drop{i}"]
        zf = z + bt / 2 + front                                   # the frame's face
        s.box((x, 1.375, z - 0.15), (bw - 0.1, 3.15, 0.7), "dark", bevel=0.08)                     # the core, sunk in its slot
        for sx in (-1, 1):                                         # the steel frame round the face: two stiles and a foot
            s.box((x + sx * (bw / 2 + front - fw / 2), 1.76, zf - 0.33), (fw, 3.52, 0.66), "gun", bevel=0.10)
        s.box((x, fw / 2, zf - 0.33), (bw - fw, fw, 0.66), "gun", bevel=0.10)
        s.box((x, 1.95, zf - 0.28), (bw - 2 * fw + 0.2, 3.1, 0.2), "groove", bevel=0.05)
        s.box((x, d["h"] / 2 + 0.15, zf - 0.23), (ww, wh, 0.24), "teal", bevel=0.08)               # the lit window
        # its head: one closed steel block, its top falling away from the player, so the seat sees plain steel over the face and
        # the dock's lights behind it. The slot of light in it is seen from above only: from the seat its back wall is more steel
        z0, z1, hw = z - bt / 2 - d["head_back"], z + bt / 2 + d["head_front"], bw / 2 + d["head_side"]
        c, (sw, s0, s1, sy) = d["head_bevel"], d["head_slot"]
        y1, fall = d["head_top"], math.tan(math.radians(d["head_fall"]))

        def top(pz: float, z1=z1 - c) -> float:
            return y1 + (pz - z1) * fall

        def rect(a: float, za: float, zb: float, r: float, x=x) -> list:
            return rounded([(x - a, za), (x + a, za), (x + a, zb), (x - a, zb)], r, 29)
        o, m, w = rect(hw, z0, z1, 0.16), rect(hw - c, z0 + c, z1 - c, 0.08), rect(sw, z + s0, z + s1, 0.06)
        n = len(o)
        rings = [[(px, top(q[1]) - 0.62, pz) for (px, pz), q in zip(o, m)], [(px, top(q[1]) - c, pz) for (px, pz), q in zip(o, m)],
                 [(px, top(pz), pz) for px, pz in m], [(px, top(pz), pz) for px, pz in w], [(px, sy, pz) for px, pz in w]]
        s.solids.append(([p for r in rings for p in r],
                         [(lv * n + k, lv * n + n + k, lv * n + n + (k + 1) % n, lv * n + (k + 1) % n) for lv in range(4) for k in range(n)]
                         + [tuple(range(5 * n - 1, 4 * n - 1, -1))], ["gun"] * 4 * n + ["groove"]))
        s.plate(rect(sw - 0.10, z + s0 + 0.08, z + s1 - 0.08, 0.1), sy - 0.02, sy + 0.05, "teal")


def spinner(sh: dict) -> None:
    p = D["spinner"]
    s = sh["Spinner"]
    x, _, z = BOD["Spinner"]["at"]
    w, lg, t = p["plate"]
    a = math.radians(p["tilt_deg"])
    y = p["axle_y"]

    def fr(q):
        return (x + q[0], y + q[1] * math.cos(a) - q[2] * math.sin(a), z + q[1] * math.sin(a) + q[2] * math.cos(a))
    s.box((0, 0, 0), (w, t, lg), "steel", fr, 0.05)
    for sz in (-1, 1):
        s.box((0, 0, sz * (lg / 4 + 0.05)), (w - 0.7, t + 0.08, lg / 2 - 0.65), "dark", fr, 0.05)
        s.box((0, 0, sz * (lg / 4 + 0.05)), (w - 1.6, t + 0.12, 0.3), "teal", fr, 0.03)
    s.tube([(x - 3.15, y, z), (x + 3.0, y, z)], 0.16, "steel", 10)
    for dx in (-w / 2 - 0.1, 0.0, w / 2 + 0.1):
        s.tube([(x + dx - 0.18, y, z), (x + dx + 0.18, y, z)], p["hub_r"], "steel", 14)
    for px, r in ((x - 3.15, 0.3), (x + 3.0 + 0.45, 0.45)):   # its two brackets: on the outer liner, on the orbit's rail
        s.lathe((px, z), [(r, 0.0 if px < x else D["rail"]["h"] - 0.02), (r, y + 0.3), (r - 0.08, y + 0.38), (0.0, y + 0.38)], 16, "steel")


def gates(sh: dict) -> None:
    g = D["gate"]
    y = g["axle_y"]
    sw = math.radians(g["sweep_deg"])
    for name, to in (("ShooterGate", (0.0, -1.0)), ("OrbitLeftGate", (1.0, -1.0))):
        s = sh[name]
        a, b = ends(name)
        d = unit(sub(b, a))
        if name == "ShooterGate":      # its outer end stands in the outer wall: its post just inside the liner
            b = (b[0] - d[0] * 0.55, b[1] - d[1] * 0.55) if b[0] > a[0] else b
            a = a if b[0] > a[0] else (a[0] + d[0] * 0.55, a[1] + d[1] * 0.55)
        n = (-d[1], d[0])
        n = n if dot(n, to) > 0 else (-n[0], -n[1])         # the way the ball goes through
        ia, ib = 0.35, 0.35            # how far in from its ends the posts stand
        if name == "ShooterGate":      # its inner post rises from the middle of the low lane wall's end post
            ia, ib = (0.0, ib) if a[0] < b[0] else (ia, 0.0)
        s.tube([(a[0] + d[0] * ia, y, a[1] + d[1] * ia), (b[0] - d[0] * ib, y, b[1] - d[1] * ib)], 0.14, "steel", 10)
        ln = math.dist(a, b)
        dn, up = g["wire"] * math.cos(sw), g["wire"] * math.sin(sw)
        lo, hi = 1.3, ln - 1.3

        def at(t, k):
            return (a[0] + d[0] * t + n[0] * up * k, y - dn * k, a[1] + d[1] * t + n[1] * up * k)
        s.tube([at(lo, 0), at(lo, 0.85), at(lo + 0.35, 1.0), at(hi - 0.35, 1.0), at(hi, 0.85), at(hi, 0)], g["wire_r"], "steel", 8)
        for f in (0.36, 0.64):
            t = lo + (hi - lo) * f
            s.tube([at(t, 0), at(t, 1.0)], g["wire_r"], "steel", 8)
        for f in (lo, hi):
            s.tube([at(f - 0.22, 0), at(f + 0.22, 0)], 0.27, "steel", 12)
        for q, inn in ((a, ia), (b, -ib)):
            c = (q[0] + d[0] * inn, q[1] + d[1] * inn)
            s.lathe(c, [(0.36, 0.0), (0.36, 0.3), (0.26, 0.4), (0.26, y - 0.3), (0.36, y - 0.2), (0.36, y + 0.2), (0.28, y + 0.28),
                        (0.0, y + 0.28)], 14, "steel")


def rollovers(sh: dict) -> None:
    ln = D["lane"]["wire"]
    for i in (1, 2, 3):            # a wire hoop out of its slot, just above the lane's lens
        x, _, z = BOD[f"Lane{i}"]["at"]
        z0 = z + 1.65
        s = sh[f"Lane{i}"]
        s.plate(rounded([(x - 0.55, z0), (x + 0.55, z0), (x + 0.55, z0 + 2.0), (x - 0.55, z0 + 2.0)], 0.54), 0.0, 0.1, "steel", 0.05)
        s.plate(rounded([(x - 0.28, z0 + 0.3), (x + 0.28, z0 + 0.3), (x + 0.28, z0 + 1.7), (x - 0.28, z0 + 1.7)], 0.27), 0.0, 0.12, "groove")
        s.tube([(x, 0.0, z0 + 0.45), (x, 0.22, z0 + 0.7), (x, 0.22, z0 + 1.3), (x, 0.0, z0 + 1.55)], ln[1], "steel", 8)
    w, dp, h = D["orbit"]["bar"]
    for name in ("OrbitLeft", "OrbitRight"):
        x, _, z = BOD[name]["at"]
        s = sh[name]
        o = rounded([(x - w / 2, z - dp), (x + w / 2, z - dp), (x + w / 2, z + dp), (x - w / 2, z + dp)], dp * 0.95)
        s.plate(o, 0.0, h * 0.6, "steel", 0.05)
        s.plate(offset(ccw(o), -0.2), 0.0, h * 0.62, "groove")
        s.plate(offset(ccw(o), -0.32), 0.0, h, "teal", 0.05)


def flippers(sh: dict) -> None:
    f = D["flipper"]
    for name in ("FlipperLeft", "FlipperRight"):
        b = BOD[name]
        fr = yaw_frame(b["at"], b["yaw"])
        ln, r0, r1 = b["box"][0], b["box"][2] / 2, b["tip_r"]

        def outline(inset: float, k: int = 14):
            """The tapered capsule's outline in the table's frame, set back by inset."""
            a = math.acos((r0 - r1) / ln)
            out = []
            for j in range(k + 1):         # round the pivot, from one tangent point to the other
                t = a + (TAU - 2 * a) * j / k
                out.append(((r0 - inset) * math.cos(t), (r0 - inset) * math.sin(t)))
            for j in range(k // 2 + 1):
                t = -a + 2 * a * j / (k // 2)
                out.append((ln + (r1 - inset) * math.cos(t), (r1 - inset) * math.sin(t)))
            q = [fr((px, 0, pz)) for px, pz in out]
            return [(p[0], p[2]) for p in q]
        s = sh[name]
        y0, y1 = f["y"]
        b0, b1 = f["band"]
        pi = f["plate_in"]
        s.plate(outline(pi), y0, b0 + 0.05, "dark")
        s.plate(outline(0.0), b0, b1, ("rubber", "rubber", "rubber"), 0.12, 2)
        yc = D["tolerance"]["ball_top"] + 0.03
        s.plate(outline(pi), b1 - 0.05, yc, "dark")
        s.plate(outline(-f["cover_out"]), yc, y1, ("gun", "bar", "blade"), f["bevel"], 2)       # the heavy brushed top, over the ball
        lw = f["line"]
        x0, x1 = f["pivot_r"] + 0.75, ln - 0.3
        for m, mt, up in ((0.15, "groove", 0.05), (0.0, "teal", 0.11)):          # the light in its black slot
            bar = [fr((px, 0, pz)) for px, pz in rounded([(x0 - m, -lw / 2 * 1.3 - m), (x1 + m, -lw / 2 * 0.62 - m), (x1 + m, lw / 2 * 0.62 + m),
                                                          (x0 - m, lw / 2 * 1.3 + m)], 0.14 + m)]
            s.plate([(p[0], p[2]) for p in bar], y1 - 0.01, y1 + up, mt, 0.05 if m == 0 else 0.0)
        c = (b["at"][0], b["at"][2])
        pr = f["pivot_r"]
        s.lathe(c, [(pr + 0.2, y1), (pr + 0.2, y1 + 0.16), (pr + 0.1, y1 + 0.26), (pr, y1 + 0.26), (pr, y1 + 0.62), (pr - 0.12, y1 + 0.74),
                    (0.3, y1 + 0.74)], 24, ["steel", "steel", "groove", "knob", "knob", "knob"])
        s.lathe(c, [(0.3, y1 + 0.74), (0.26, y1 + 0.5), (0.0, y1 + 0.5)], 6, "groove")


def shooter_stop(sh: dict) -> None:
    p = D["plunger"]
    s = sh["ShooterStop"]
    x, _, z = BOD["ShooterStop"]["at"]
    w = BOD["ShooterStop"]["box"][0]
    y = 2.0
    bx, bz, hw, hd, top, bevel = p["block"]
    s.plate([(bx - hw, bz - hd), (bx + hw, bz - hd), (bx + hw, bz + hd), (bx - hw, bz + hd)], 0.0, top, ("rubber", "steel", "blade"), bevel)
    s.tube([(x, y, z - 0.95), (x, y, bz - hd + 0.1)], p["tip"][0], "rubber", 20)
    r, wr, turns = p["spring"]
    z0, z1, k = bz + hd + 0.05, HZ - 1.0, 10 * turns
    s.tube([(x, y, bz + hd - 0.05), (x, y, z1)], r - wr * 0.6, "rubber", 14)                                    # the dark rod inside it
    s.tube([(x + r * math.cos(TAU * j / 10), y + r * math.sin(TAU * j / 10), z0 + wr + (z1 - z0 - 2 * wr) * j / k) for j in range(k + 1)],
           wr, "steel", 6)
    s.box((x, 1.6, HZ - 0.75), (w - 0.6, 3.2, 1.2), "dark", bevel=0.18)


def lens(s: Shape, name: str) -> None:
    """An insert's lens: a low faceted dome (round) or the arrow; its bezel belongs to the Playfield."""
    ln = D["lens"]
    x, _, z = INS[name]["at"]
    group = next(g for g in ("InsertLane", "InsertDrop", "InsertDock", "InsertMultiplier", "InsertOrbit", "InsertSave")
                 if name.startswith(g))
    mat = "lens_amber" if group in ("InsertDock", "InsertSave") else ("lens_rose" if group == "InsertDrop" else "lens_teal")
    y = ln["y"]
    if group == "InsertOrbit":
        s.plate(rounded(arrow(name, -ln["rim"] * 1.0), ln["arrow_round"] * 0.7, 20), 0.0, y, mat, 0.08)
        return
    r = ln[group] * (1 - ln["rim"])          # the lit heart; the deep-coloured glass round it is the Playfield's
    s.lathe((x, z), [(r, 0.0), (r, y * 0.5), (r * 0.6, y * 0.95), (0.0, y)], 24, mat)


def arrow(name: str, grow: float = 0.0) -> list:
    x, _, z = INS[name]["at"]
    w, h = D["lens"]["InsertOrbit"]
    p = ccw([(x, z - h / 2), (x + w / 2, z + h / 2), (x, z + h / 2 - 0.9), (x - w / 2, z + h / 2)])
    return offset(p, grow) if grow else p


# --- the fixed parts that are no body: they join the Playfield ----------------------------------------------------------
def fixed() -> Shape:
    s = Shape()
    ln = D["lens"]
    bz = ln["bezel"]
    for name in INS:               # the steel bezels
        x, _, z = INS[name]["at"]
        if name.startswith("InsertOrbit"):
            o = rounded(arrow(name, bz + 0.06), ln["arrow_round"] + bz, 20)
            i = rounded(arrow(name, 0.03), ln["arrow_round"], 20)
            s.band(o, i, 0.0, 0.18, "steel", 0.07)
            s.plate(rounded(arrow(name, 0.05), ln["arrow_round"], 20), -0.02, 0.05, "rim")          # the deep glass, under the heart too
            continue
        r = next(ln[g] for g in ("InsertLane", "InsertDrop", "InsertDock", "InsertMultiplier", "InsertSave") if name.startswith(g))
        s.lathe((x, z), [(r + bz, 0.0), (r + bz * 0.86, 0.15), (r + bz * 0.6, 0.2), (r + bz * 0.4, 0.16), (r + 0.02, 0.05)], 24,
                ["gun", "gun", "steel", "groove"])
        k = 1 - ln["rim"]
        s.lathe((x, z), [(r + 0.03, 0.04), (r * k - 0.03, 0.05)], 24, "rim")
    corners(s)
    apron(s)
    drop_slots(s)
    return s


def corners(s: Shape) -> None:
    c = D["corner"]
    for sx in (-1, 1):
        arc = [(sx * (6.0 + 30.05 * math.cos(math.radians(a))), -35.0 - 30.05 * math.sin(math.radians(a))) for a in range(12, 79, 3)]
        x1, z1 = sx * (HX - 0.05), -(HZ - 0.05)
        ol = [(x1, arc[0][1]), *arc, (arc[-1][0], z1), (x1, z1)]
        s.plate(ol, 0.0, c["y"], ("dark", "steel", "panel"), 0.06)
        at = (sx * c["boss"][0], c["boss"][1])
        r = c["boss_r"]
        y = c["y"]
        s.lathe(at, [(r + 0.35, y), (r + 0.35, y + 0.25), (r + 0.2, y + 0.38), (r, y + 0.38), (r - 0.08, y + 0.3), (r - 0.3, y + 0.3),
                     (r - 0.36, y + 0.5), (r - 0.55, y + 0.62), (r * 0.42, y + 0.66), (r * 0.38, y + 0.58), (0.0, y + 0.62)], 32,
                ["gun", "gun", "gun", "groove", "teal", "knob", "knob", "knob", "knob", "knob"])
        # a thick light along the arc in a slim black housing
        for r0, r1, y1, mat, a0 in ((*c["arc"][0], 0.22, "steel", c["arc_from"] - 0.35), (*c["arc"][1], 0.24, "groove", c["arc_from"] - 0.15), (*c["arc"][2], 0.32, "teal", c["arc_from"])):
            aa = [a0 + (90 - 2 * a0) * k / 11 for k in range(12)]
            o = [(sx * (6.0 + r1 * math.cos(math.radians(a))), -35.0 - r1 * math.sin(math.radians(a))) for a in aa]
            i = [(sx * (6.0 + r0 * math.cos(math.radians(a))), -35.0 - r0 * math.sin(math.radians(a))) for a in aa]
            strip(s, o, i, y - 0.05, y + y1, mat)
        for a in ((34.6, -47.0), (18.5, -63.6), (34.6, -63.6)):
            screw(s, (sx * a[0], a[1]), y, c["screw_r"] * 0.75)


def strip(s: Shape, o: list, i: list, y0: float, y1: float, mat: str, bev: float = 0.06) -> None:
    """An open band between two lines with as many points, closed at both ends."""
    n = len(o)
    rows = [[(x, y0, z) for x, z in o], [(x, y1 - bev, z) for x, z in o],
            [(*lerp2(a, b, 0.12), y1) for a, b in zip(o, i)], [(*lerp2(a, b, 0.88), y1) for a, b in zip(o, i)],
            [(x, y1 - bev, z) for x, z in i], [(x, y0, z) for x, z in i]]
    rows = [[(p[0], p[2], p[1]) if lv in (2, 3) else p for p in row] for lv, row in enumerate(rows)]
    v = [p for row in rows for p in row]
    f = [(lv * n + k, (lv + 1) * n + k, (lv + 1) * n + k + 1, lv * n + k + 1) for lv in range(5) for k in range(n - 1)]
    f += [tuple(lv * n for lv in range(5, -1, -1)), tuple(lv * n + n - 1 for lv in range(6))]
    # outward: the first quad's normal must point away from the band's inside
    a, b, c = v[0], v[n], v[1]
    nrm = cross(sub(b, a), sub(c, a))
    if dot(nrm, sub(v[0], v[5 * n])) < 0:
        f = [q[::-1] for q in f]
    s.solids.append((v, f, [mat] * len(f)))


def apron_outline(sx: int) -> list:
    """One of the plates under the inlanes: along the inlane's rail, down past the flipper, to the drain and the front."""
    a = D["apron"]
    e = ends("InlaneOuterLeft" if sx < 0 else "InlaneOuterRight")
    e = e if e[0][1] < e[1][1] else e[::-1]
    d = unit(sub(e[1], e[0]))
    n = (d[1], -d[0]) if sx > 0 else (-d[1], d[0])         # away from the inlane, toward the player
    n = n if n[1] > 0 else (-n[0], -n[1])
    k = 0.45
    side = -(HX - 0.25) if sx < 0 else 30.5 - 0.45
    p0 = (e[0][0] + n[0] * k, e[0][1] + n[1] * k)
    t = (side - p0[0]) / d[0]
    top = (side, p0[1] + d[1] * t)
    p1 = (e[1][0] + n[0] * k - d[0] * 0.9, e[1][1] + n[1] * k - d[1] * 0.9)
    cx = -2.5
    fx = cx + sx * 15.1
    dr = cx + sx * a["drain"]
    back = (top[0] + d[0] * 2.0, top[1] + d[1] * 2.0)      # the sharp corner by the wall cut off
    return [(side, top[1] + 3.6), back, p1, (fx, 47.2), (dr + sx * 0.8, 55.2), (dr, 56.4), (dr, HZ - 0.02), (side, HZ - 0.02)]


def apron(s: Shape) -> None:
    """The concept's layered cover: a dark base with a steel edge, a brushed steel sheet over its lower part, cut on a slant, a
    dark plate with a recess along the inlane, and one light in the step between the two."""
    a = D["apron"]
    y = a["y"]
    for sx in (-1, 1):
        raw = apron_outline(sx)
        rs = [0.3, 0.3, 0.5, 1.2, 1.5, 0.6, 0.0, 0.0]
        o, r = (raw, rs) if area(raw) > 0 else (raw[::-1], rs[::-1])
        s.plate(rounded(o, r), 0.0, y, ("dark", "steel", "dark"), 0.2, 2)
        inner = offset(o, -0.75)
        xo, xi = raw[0][0], raw[5][0]                                    # the wall's side, the drain's side
        (zo, zm), zi = a["cut"][:2], a["cut"][2]
        xm = xo + (xi - xo) * a["cut_at"]
        gap = a["gap"] / 2

        def below(p: list, d: float, sx=sx, xo=xo, xm=xm, xi=xi) -> list:
            """The part nearer the player than the broken cut line, d in from it."""
            q = [(xo, zo + d), (xm, zm + d), (xi, zi + d)]
            for u, w in zip(q, q[1:]):
                p = clip(p, u, w) if sx < 0 else clip(p, w, u)
            return p

        def above(p: list, d: float, sx=sx, xo=xo, xm=xm) -> list:
            u, w = (xo, zo - d), (xm, zm - d)
            return clip(p, w, u) if sx < 0 else clip(p, u, w)
        low, high = below(inner, gap), above(inner, gap)
        s.plate(rounded(low, 0.5), y - 0.05, y + a["sheet"], ("dark", "steel", "sheet"), a["bevel"], 2)
        # a second, smaller sheet on the first: its edge is a fine dark line round it
        s.plate(rounded(below(offset(o, -0.75 - a["border"]), gap + a["border"]), 0.5), y, y + a["sheet"] + 0.07, ("groove", "groove", "sheet"), 0.08)
        s.plate(rounded(high, 0.5), y - 0.05, y + 0.16, ("dark", "steel", "panel"), 0.15)
        # the light in the step
        u = unit(sub((xm, zm), (xo, zo)))
        n = (-u[1], u[0])
        e0 = (xo - sx * 1.5, zo + u[1] / u[0] * (-sx * 1.5))
        k = math.dist((xo, zo), (xm, zm)) - 3.4
        e1 = (e0[0] + u[0] * k, e0[1] + u[1] * k)
        w = a["line"] / 2
        s.plate(rounded(ccw([(e0[0] - n[0] * w, e0[1] - n[1] * w), (e1[0] - n[0] * w, e1[1] - n[1] * w),
                             (e1[0] + n[0] * w, e1[1] + n[1] * w), (e0[0] + n[0] * w, e0[1] + n[1] * w)]), w * 0.8), y - 0.02, y + 0.13, "teal", 0.04)
        # the dark plate's recess: two long slots along the inlane
        d = unit(sub(raw[2], raw[1]))
        nn = (-d[1], d[0]) if (-d[1]) * sx > 0 else (d[1], -d[0])
        for off, t0, t1 in ((2.5, 5.2, 15.0), (4.1, 6.8, 13.4)):
            c0 = (raw[1][0] + d[0] * t0 + nn[0] * off, raw[1][1] + d[1] * t0 + nn[1] * off)
            c1 = (raw[1][0] + d[0] * t1 + nn[0] * off, raw[1][1] + d[1] * t1 + nn[1] * off)
            for hw, y1, mt in ((0.42, 0.21, "steel"), (0.33, 0.23, "groove")):
                q = [(c[0] + sg * nn[0] * hw + e * d[0] * hw, c[1] + sg * nn[1] * hw + e * d[1] * hw)
                     for c, sg, e in ((c0, -1, -1), (c1, -1, 1), (c1, 1, 1), (c0, 1, -1))]
                s.plate(rounded(ccw(q), hw * 0.95), y, y + y1, mt, 0.03 if mt == "steel" else 0.0)
        # screws: two on the dark plate, the sheet's corners
        for p, h in (((xo - sx * 2.0, zo - 9.5), 0.16), ((xo - sx * 2.0, zo - 2.4), 0.16),
                     ((xo - sx * 2.9, 61.9), a["sheet"]), ((xi + sx * 2.9, 61.9), a["sheet"]), ((xo - sx * 2.9, zo + 8.4), a["sheet"]),
                     ((xo - sx * 1.25, zo + 2.9), -0.05)):
            screw(s, p, y + h + (0.05 if h == a["sheet"] else 0.0), a["screw_r"])


def slot_outline(i: int) -> list:
    b = BOD[f"Drop{i}"]
    x, _, z = b["at"]
    g = D["drop"]["slot"]
    w, t = b["box"][0] / 2 + g, b["box"][2] / 2 + g
    return [(x - w, z - t), (x + w, z - t), (x + w, z + t), (x - w, z + t)]


def drop_slots(s: Shape) -> None:
    """Each drop's slot in the field: it shows when the target is down."""
    for i in (1, 2, 3):
        ol = ccw(slot_outline(i))
        n = len(ol)
        v = [(x, 0.0, z) for x, z in ol] + [(x, -1.2, z) for x, z in ol]
        f = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [tuple(range(2 * n - 1, n - 1, -1))]
        s.solids.append((v, f, ["groove"] * len(f)))
        o = rounded(offset(ol, 0.22), 0.22)
        r = rounded(ol, 0.02, 15)
        while len(r) < len(o):
            r.append(r[-1])
        s.band(o, [nearest(ol, p) for p in o], 0.0, 0.07, "gun", 0.02)


def nearest(poly: list, p) -> tuple:
    """The point of the closed outline nearest to p."""
    best, at = 1e9, p
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ab = sub(b, a)
        t = max(0.0, min(1.0, dot(sub(p, a), ab) / (dot(ab, ab) or 1.0)))
        q = lerp2(a, b, t)
        if math.dist(p, q) < best:
            best, at = math.dist(p, q), q
    return at


def board_holes() -> list:
    """The holes in the board's top: the dock's cup and the three drops' slots."""
    at = (BOD["Dock"]["at"][0], BOD["Dock"]["at"][2])
    return [circle(at, D["dock"]["cup"][0] + 0.02, 36)] + [ccw(slot_outline(i)) for i in (1, 2, 3)]


def nodes() -> dict:
    """Every body and insert of the contract with its solids; `Playfield` holds the fixed parts (the board itself, with
    its holes and its art, is the builder's)."""
    sh = {n: Shape() for n in BOD}
    walls(sh)
    inner_rails(sh)
    slings(sh)
    pops(sh)
    dock(sh)
    drops(sh)
    spinner(sh)
    gates(sh)
    rollovers(sh)
    flippers(sh)
    shooter_stop(sh)
    for n in INS:
        sh[n] = Shape()
        lens(sh[n], n)
    sh["Playfield"] = fixed()
    return sh
