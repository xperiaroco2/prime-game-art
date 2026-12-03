"""The canvas low-top built from its parts (art #199 r12 V), no bpy: sneaker_geom.build hands over to `build` here when
Params.parts is 1 (the old one-surface shell stays for the other bodies). Every part is its own geometry, in the
foot's frame of sneaker_geom (u along the foot from the heel's back, v out, z up), fitted to the same outline
(sneaker_geom.outline) and the same traced side profile (Params.profile):
- the sole (`_sole`): the outline offset out by sole_out, extruded from the outsole's bottom (rounded edge, lifted
  by toe_spring at the front) to the foxing's top (`fox_top`: level, the trace's rubber line x fox_k), a flange in
  under the upper, a bottom; its UV v is the height over the bottom, so the painter draws its two near-black lines
  level round the shoe;
- the upper: the quarters (`_quarters`), one column per point of the foot line behind the throat, each a cubic
  Bezier from the foxing's top to its rim point (the stays' lace edge, the collar), its top tangent `col_angle` over
  the floor (the stays stand at stay_deg, the collar's walls at collar_deg); the vamp (`_vamp`), cross arches from
  the throat to the toe under the trace's top (a dome), sharing the quarters' first and last columns (the seam);
- the opening (`opening`): the collar round the ankle (the leg's section behind its middle, offset by
  collar_clear, smoothed: a clean curve that hugs the ankle) and its two sides on to the slot's rear corners, the
  slot (gap at the throat, gap_rear at the top) along the lace line; heights from the trace;
- the toe cap (`_cap`): a rubber shell cap_t[2] over the vamp's front, its edge a U from above;
- the collar roll and the stays' binding (`_roll`): one tube along the rim, roll_r round the heel, bind_r on the
  stays; a lining inside the collar; an insole;
- the tongue (`_tongue`), the eyelets (`_eyelets`: steel grommets on the stays, along the stay's surface normal),
  the laces (`_laces`: flat strips crossing between the eyelets) and the bow.
Faces are wound by an outward hint (`_Mesh.quad`), so every part's normals face out. The texture's zones are boxes
of the atlas (`ATLAS`); UVs are metric in the canvas box (one weave everywhere).
"""
from __future__ import annotations

import math

import sneaker_geom as G

Pt2 = tuple[float, float]
Pt3 = tuple[float, float, float]

# the atlas (UV, v up): box x, y, w, h
ATLAS = {"canvas": (0.0, 0.0, 0.62, 1.0), "rubber": (0.63, 0.0, 0.37, 0.25), "cap": (0.63, 0.26, 0.17, 0.2),
         "bottom": (0.63, 0.47, 0.17, 0.3), "lining": (0.81, 0.26, 0.09, 0.1), "steel": (0.91, 0.26, 0.09, 0.3),
         "lace": (0.81, 0.37, 0.09, 0.1)}
CANVAS_PX_MM = 2.5  # the canvas box's metric scale (atlas 2048 x 1024 px)
CANVAS_Y = {"quarter": 0.0, "vamp": 0.16, "tongue": 0.31, "roll": 0.37}  # each part's band in the canvas box (m)
RUBBER_H = 0.06  # the rubber box's height in m of wall
STEEL_V = {"wall": 0.15, "top": 0.5, "inner": 0.8, "hole": 0.97}  # the grommet's bands in the steel box (0..1)

FOX_LINES_MM = ((11.5, 2.4, 0.31), (-4.0, 2.4, 0.5))  # r12 V: the foxing's near-black lines: their middles over
# the outsole's bottom (negative: under the foxing's top), their heights (mm); r12 W: and their reach, the share of
# the sole's perimeter each way from the heel (0.5: all round): the concept's one line round the toe just under the
# cap and the canvas, the second, low one from about 38 % of the length from the toe round the heel


def fox_line_mask(hmm, around, fox_mm: float, lines=FOX_LINES_MM):
    """r12 W: where the foxing's lines are, from the rubber box's height over the bottom (mm) and its place round the
    sole (0..1 from the heel: the sole ring starts at the heel); numpy arrays or floats."""
    near = (around < 0.5) * around + (around >= 0.5) * (1.0 - around)  # floats or numpy arrays alike
    out = False
    for ln in lines:
        mid, hh = ln[0], ln[1]
        reach = ln[2] if len(ln) > 2 else 0.5
        c = mid if mid > 0 else fox_mm + mid
        out = out | ((abs(hmm - c) < 0.5 * hh) & (near <= reach + 1e-9))
    return out


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(a, b, k=1.0):
    return tuple(x + k * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return tuple(x / n for x in a) if n > 1e-12 else a


def _lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def bezier(p0, p1, p2, p3, t):
    s = 1 - t
    return tuple(s ** 3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3))


def col_curve(b: Pt3, r: Pt3, deg: float, k1: float = 0.45, k2: float = 0.35, n: int = 8,
              bulge: float = 0.0) -> list[Pt3]:
    """A column of the upper: n + 1 points of a cubic Bezier from its foot b (leaving straight up) to its rim point
    r, where it arrives along the plan's direction b -> r risen deg over the floor (90: straight up; the stays at
    their lean). bulge (art #199 r12 Z): the rim's handle moved out (away from the rim's side in plan) by bulge: the wall
    leaves the sole straight up, swells high and rounds into the rim (a round heel); its foot stays on the sole."""
    d = _unit((r[0] - b[0], r[1] - b[1], 0.0))
    a = math.radians(deg)
    t_ = (d[0] * math.cos(a), d[1] * math.cos(a), math.sin(a))
    ln = math.dist(b, r)
    p1 = (b[0], b[1], b[2] + k1 * max(r[2] - b[2], 0.0))
    p2 = _add(_add(r, t_, -k2 * ln), d, -bulge)
    return [bezier(b, p1, p2, r, i / n) for i in range(n + 1)]


def heel_weight(i: int, ib: int, nb: int, reach: float = 1.0) -> float:
    """art #199 r12 Z: column i's share of the heel's rounding: 1 at the heel's middle column ib, easing to 0 at
    nb x reach columns from it."""
    f = abs(i - ib) / max(1e-6, nb * reach)
    return 1.0 - G.smoothstep(0.0, 1.0, min(1.0, f))


def arc_lengths(pts) -> list[float]:
    out = [0.0]
    for a, b in zip(pts, pts[1:]):
        out.append(out[-1] + math.dist(a, b))
    return out


def resample_open(pts, n: int) -> list:
    """An open chain's n + 1 points evenly by arc length (its ends kept)."""
    cum = arc_lengths(pts)
    tot = cum[-1] or 1.0
    out, j = [], 0
    for i in range(n + 1):
        s = tot * i / n
        while j < len(pts) - 2 and cum[j + 1] < s:
            j += 1
        seg = (cum[j + 1] - cum[j]) or 1.0
        out.append(_lerp(pts[j], pts[j + 1], min(1.0, max(0.0, (s - cum[j]) / seg))))
    return out


def smooth_open(vals: list[float], passes: int) -> list[float]:
    v = list(vals)
    for _ in range(passes):
        v = [v[0]] + [0.25 * v[i - 1] + 0.5 * v[i] + 0.25 * v[i + 1] for i in range(1, len(v) - 1)] + [v[-1]]
    return v


def perimeter(poly: list[Pt2], closed: bool = True) -> float:
    n = len(poly)
    return sum(math.dist(poly[i], poly[(i + 1) % n]) for i in range(n if closed else n - 1))


class _Mesh:
    """The shoe being built: sneaker_geom.Shoe plus faces wound by an outward hint."""

    def __init__(self):
        self.sh = G.Shoe()

    def add(self, q: Pt3) -> int:
        return self.sh.add(tuple(q))

    def poly(self, idx, uv, part: str, hint: Pt3) -> None:
        """A face (3 or 4 corners; repeated corners dropped), its winding flipped when its normal (b - a) x (c - a)
        points against hint."""
        keep = [(i, t) for k, (i, t) in enumerate(zip(idx, uv)) if i not in idx[:k]]
        if len(keep) < 3:
            return
        idx, uv = tuple(i for i, _ in keep), tuple(t for _, t in keep)
        v = self.sh.verts
        n = (0.0, 0.0, 0.0)
        for k in range(1, len(idx) - 1):
            n = _add(n, _cross(_sub(v[idx[k]], v[idx[0]]), _sub(v[idx[k + 1]], v[idx[0]])))
        if _dot(n, n) < 1e-18:
            return
        if _dot(n, hint) < 0:
            idx, uv = idx[::-1], uv[::-1]
        self.sh.face(idx, uv, part)

    def grid(self, rows: list[list[int]], uvs: list[list[Pt2]], part: str, hint_fn) -> None:
        """Quads between consecutive rows of vertex indices (equal lengths); hint_fn(face's centre) -> hint."""
        for a in range(len(rows) - 1):
            for b in range(len(rows[a]) - 1):
                q = (rows[a][b], rows[a][b + 1], rows[a + 1][b + 1], rows[a + 1][b])
                t = (uvs[a][b], uvs[a][b + 1], uvs[a + 1][b + 1], uvs[a + 1][b])
                c = tuple(sum(self.sh.verts[i][k] for i in q) / 4 for k in range(3))
                self.poly(q, t, part, hint_fn(c))


def box_uv(zone: str, x: float, y: float) -> Pt2:
    """(x, y) in 0..1 of an atlas box -> UV."""
    bx, by, bw, bh = ATLAS[zone]
    return (bx + bw * min(1.0, max(0.0, x)), by + bh * min(1.0, max(0.0, y)))


def canvas_uv(band: str, x_m: float, y_m: float) -> Pt2:
    """Metric canvas UVs: x_m along, y_m up within the part's band (m)."""
    bx, by, bw, bh = ATLAS["canvas"]
    k = CANVAS_PX_MM * 1000.0
    return (bx + min(bw, max(0.0, x_m * k / 2048.0)), by + min(bh, max(0.0, (CANVAS_Y[band] + y_m) * k / 1024.0)))


# ---- the plan and the heights -------------------------------------------------------------------------------------

def fox_top(foot: G.Foot, p: G.Params) -> float:
    """The foxing's top (m over the outsole's bottom): level, the median of the trace's rubber line between 25 and
    95 % of the length from the toe, x fox_k (no trace: sole_top)."""
    if not p.profile:
        return p.sole_top
    tip, L = G.span(foot, p)
    zs = sorted(G.SP.height(p.profile, "sole", 0.25 + 0.7 * i / 20) * L for i in range(21))
    return zs[10] * p.fox_k


def spring(foot: G.Foot, p: G.Params, u: float) -> float:
    """The outsole's bottom lifted at the toe: toe_spring at the tip, from the ball on (a square ease)."""
    tip, _L = G.span(foot, p)
    return p.toe_spring * G.smoothstep(foot.ball_u, tip, u) ** 2


def chain_between(poly: list[Pt2], u0: float) -> list[Pt2]:
    """The closed outline's part behind u0 (u < u0), from its lateral crossing (larger v) round the heel to its
    medial crossing; the crossings inserted."""
    n = len(poly)
    cross = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[0] - u0) * (b[0] - u0) < 0:
            t = (u0 - a[0]) / (b[0] - a[0])
            cross.append((i, (u0, a[1] + (b[1] - a[1]) * t)))
    if len(cross) != 2:
        raise ValueError(f"the outline crosses u={u0:.3f} {len(cross)} times")
    (i0, p0), (i1, p1) = sorted(cross, key=lambda c: -c[1][1])  # lateral first
    # walk from the lateral crossing in the direction going back (u falling)
    fwd = poly[(i0 + 1) % n][0] < poly[i0][0]
    out, i = [p0], (i0 + 1) % n if fwd else i0
    for _ in range(n):
        out.append(poly[i])
        nxt = (i + 1) % n if fwd else (i - 1) % n
        if (fwd and i == i1) or (not fwd and nxt == i1):
            if not fwd:
                out.append(poly[nxt]) if poly[nxt][0] < u0 else None
            break
        i = nxt
    out = [q for q in out if q[0] <= u0 + 1e-9]
    out.append(p1)
    return out


def split_at_u(chain: list[Pt2], u: float, first: bool = True) -> int:
    """The index in chain nearest to where it crosses u (the first or the last crossing)."""
    idx = [i for i in range(len(chain) - 1) if (chain[i][0] - u) * (chain[i + 1][0] - u) <= 0]
    if not idx:
        return 0 if first else len(chain) - 1
    i = idx[0] if first else idx[-1]
    return i if abs(chain[i][0] - u) < abs(chain[i + 1][0] - u) else i + 1


def opening(foot: G.Foot, p: G.Params) -> dict:
    """The opening's rim, lateral front to medial front: the lateral stay's lace edge (throat -> slot's rear
    corner), the collar's lateral side, round the heel, the medial side, the medial stay's edge back to the throat;
    points (u, v, z) and the anchors' indices."""
    u_s, u_r = G.throat_u(foot, p), G.slot_rear(foot, p)
    c_u = foot.ankle_u
    zc = p.collar_z * foot.ankle_z
    sect = [q for q in foot.section_pts if abs(q[2] - zc) <= 0.012]
    near = [q[1] for q in sect if abs(q[0] - c_u) < 0.01] or [0.0]
    c_v = 0.5 * (min(near) + max(near))
    h = G.hull([(q[0], q[1]) for q in sect]) if len(sect) >= 3 else [(c_u - 0.04, 0), (c_u, 0.04), (c_u, -0.04)]
    n_back = int(p.q_cols[2])
    rad = []
    for i in range(4 * n_back + 1):  # the back half, lateral (phi 90) round to medial (270)
        ph = math.radians(90 + 180 * i / (4 * n_back))
        d = (math.cos(ph), math.sin(ph))
        hit = G._ray_hull(h, (c_u, c_v), d)
        rad.append((math.dist(hit, (c_u, c_v)) if hit else 0.04) + p.collar_clear)
    rad = smooth_open(rad, p.collar_smooth)
    back = [(c_u + r * math.cos(math.radians(90 + 180 * i / (len(rad) - 1))),
             c_v + r * math.sin(math.radians(90 + 180 * i / (len(rad) - 1)))) for i, r in enumerate(rad)]
    g_s, g_r = 0.5 * p.gap, 0.5 * p.gap_rear

    def side(a: Pt2, k: Pt2, sgn: float) -> list[Pt2]:  # Hermite from the collar's side a forward to the corner k
        ln = math.dist(a, k)
        t0, t1 = (ln, 0.0), _unit((1.0, -sgn * p.corner_in))
        t1 = (t1[0] * ln, t1[1] * ln)
        out = []
        for i in range(17):
            t = i / 16
            h00, h10, h01, h11 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2
            out.append(tuple(h00 * a[j] + h10 * t0[j] + h01 * k[j] + h11 * t1[j] for j in range(2)))
        return out
    k_l, k_m = (u_r, g_r), (u_r, -g_r)
    n_lace, n_side = int(p.q_cols[0]), int(p.q_cols[1])
    lace_l = [(u_s + (u_r - u_s) * i / n_lace, g_s + (g_r - g_s) * i / n_lace) for i in range(n_lace + 1)]
    side_l = resample_open(side(back[0], k_l, 1.0)[::-1], n_side)  # k_l -> back[0]
    side_m = resample_open(side(back[-1], k_m, -1.0), n_side)  # back[-1] -> k_m
    back_r = resample_open(back, 2 * n_back)
    lace_m = [(u, -v) for u, v in lace_l][::-1]
    plan = lace_l + side_l[1:] + back_r[1:] + side_m[1:] + lace_m[1:]
    i_kl, i_al = n_lace, n_lace + n_side
    i_back = i_al + n_back
    i_am, i_km = i_back + n_back, i_back + n_back + n_side
    # heights: the lace line on the stays, the trace's collar round the heel (smoothed, the corners kept)
    z = [G.stay_z(foot, p, q[0]) if (i <= i_kl or i >= i_km) else G.rim_prof_z(foot, p, q[0]) if p.profile
         else G.collar_z(foot, p, 0.5, 0.5) for i, q in enumerate(plan)]
    zc_ = smooth_open(z[i_kl:i_km + 1], p.rim_smooth)
    z[i_kl:i_km + 1] = zc_
    pts = [(q[0], q[1], zz) for q, zz in zip(plan, z)]
    return {"pts": pts, "kl": i_kl, "al": i_al, "back": i_back, "am": i_am, "km": i_km, "centre": (c_u, c_v),
            "zc": zc, "sect": sect, "lace_n": n_lace, "side_n": n_side, "back_n": n_back}


def ankle_perimeter(op: dict) -> float:
    """The ankle's plan perimeter at the collar's height (the hull of the section points there)."""
    sect = op["sect"]
    if len(sect) < 3:
        return 0.0
    return perimeter(G.hull([(q[0], q[1]) for q in sect]))


def opening_perimeter(op: dict) -> float:
    """The opening's plan perimeter: the collar from one slot corner round the heel to the other, closed across."""
    pts = [(q[0], q[1]) for q in op["pts"][op["kl"]:op["km"] + 1]]
    return perimeter(pts, closed=True)


# ---- the parts ----------------------------------------------------------------------------------------------------

def _sole(m: _Mesh, foot, p, out: list[Pt2], F: float) -> dict:
    ring = G.resample(G.start_at_heel(G.offset(G.densify(out, 0.003), p.sole_out)), p.sole_cols, bend=p.bend)
    n = len(ring)
    cu = sum(q[0] for q in ring) / n
    cv = sum(q[1] for q in ring) / n
    nrm = []
    for i in range(n):
        a, b = ring[i - 1], ring[(i + 1) % n]
        t = _unit((b[0] - a[0], b[1] - a[1], 0.0))
        o = (t[1], -t[0])
        if o[0] * (ring[i][0] - cu) + o[1] * (ring[i][1] - cv) < 0:
            o = (-o[0], -o[1])
        nrm.append(o)
    r = p.sole_round
    # rows: (in, z over the bottom or None: the foxing's top level, dz under it)
    rows_def = [(r, 0.0, None), (0.3 * r, 0.3 * r, None), (0.0, r, None), (0.0, None, 0.0025), (0.0015, None, 0.0),
                (0.008, None, 0.0)]
    cum = arc_lengths(ring + [ring[0]])
    per = cum[-1]
    rows, uvs = [], []
    for k, (inn, zb, dz) in enumerate(rows_def):
        row, uv = [], []
        for i in range(n + 1):
            j = i % n
            u, v = ring[j]
            b = spring(foot, p, u)
            z = b + zb if zb is not None else F - dz
            q = (u - nrm[j][0] * inn, v - nrm[j][1] * inn, z)
            row.append(m.add(q) if i < n else row[0])
            hgt = (z - b) if k < 5 else (F - b + 0.006)
            uv.append(box_uv("rubber", cum[i] / per, hgt / RUBBER_H))
        rows.append(row)
        uvs.append(uv)
    m.grid(rows[:5], uvs[:5], "sole", lambda c: (c[0] - cu, c[1] - cv, 0.0))
    m.grid(rows[4:], uvs[4:], "sole", lambda c: (0.0, 0.0, 1.0))
    # the bottom: a fan from the middle
    c = m.add((cu, cv, spring(foot, p, cu)))
    us = [q[0] for q in ring]
    span_u = max(us) - min(us)
    for i in range(n):
        a, b = rows[0][i], rows[0][i + 1]
        tuv = [box_uv("bottom", (m.sh.verts[x][0] - min(us)) / span_u, 0.5 + m.sh.verts[x][1] / 0.2) for x in (c, a, b)]
        m.poly((c, a, b), tuple(tuv), "bottom", (0.0, 0.0, -1.0))
    return {"ring": ring, "perimeter_m": per}


def _quarters(m: _Mesh, foot, p, out: list[Pt2], op: dict, F: float) -> dict:
    """The quarters and the heel counter: columns from the foot line behind the throat to the rim."""
    u_s, u_r, c_u = G.throat_u(foot, p), G.slot_rear(foot, p), op["centre"][0]
    ch = chain_between(G.densify(out, 0.002), u_s)
    i_r1 = split_at_u(ch, u_r, True)
    i_c1 = split_at_u(ch, c_u, True)
    i_h = min(range(len(ch)), key=lambda i: ch[i][0])
    i_c2 = split_at_u(ch, c_u, False)
    i_r2 = split_at_u(ch, u_r, False)
    nl, ns, nb = op["lace_n"], op["side_n"], op["back_n"]
    segs = [(0, i_r1, nl), (i_r1, i_c1, ns), (i_c1, i_h, nb), (i_h, i_c2, nb), (i_c2, i_r2, ns), (i_r2, len(ch) - 1, nl)]
    base = []
    for a, b, k in segs:
        part = resample_open(ch[a:b + 1] if b > a else [ch[a], ch[a]], k)
        base += part if not base else part[1:]
    rim = op["pts"]
    assert len(base) == len(rim), (len(base), len(rim))
    nq = len(rim)
    kl, km = op["kl"], op["km"]

    def deg(i: int) -> float:
        if i <= kl or i >= km:
            return p.stay_deg
        f = min(i - kl, km - i) / max(1, op["side_n"])
        return p.stay_deg + (p.collar_deg - p.stay_deg) * G.smoothstep(0.0, 1.0, f)
    ib = op["back"]
    cols = []
    for i in range(nq):
        b3 = (base[i][0], base[i][1], F - 0.002)
        w = heel_weight(i, ib, nb, p.heel_reach) if (p.heel_deg >= 0 or p.heel_bulge) else 0.0
        dg = deg(i) + (p.heel_deg - deg(i)) * w if p.heel_deg >= 0 else deg(i)
        cols.append(col_curve(b3, rim[i], dg, p.q_bez[0], p.q_bez[1], p.q_rows, p.heel_bulge * w))
    inner = (op["centre"][0], op["centre"][1], 0.5 * F)
    idx = [[m.add(q) for q in col] for col in cols]
    # UV: x the foot line's arc length, y each column's own
    bx = arc_lengths([(c[0][0], c[0][1]) for c in cols])
    uv = [[canvas_uv("quarter", bx[i] + 0.01, y) for y in arc_lengths(col)] for i, col in enumerate(cols)]

    def hint(c):  # away from the leg's axis (behind the throat) or the foot's middle line
        a = (min(c[0], inner[0] + 0.03), 0.0 if c[0] > inner[0] + 0.03 else inner[1], inner[2])
        return _sub(c, a)
    m.grid(idx, uv, "upper", hint)
    return {"cols": cols, "idx": idx, "base": base}


def vamp_station(foot, p, out: list[Pt2], u: float, F: float, side: float, n: int) -> list[Pt3]:
    """The vamp's half arch at u (side +1 lateral, -1 medial): the foxing's top up to the crown's edge."""
    u_s = G.throat_u(foot, p)
    s = G.slice_v(out, u)
    vb = (s[1] if side > 0 else s[0]) if s else 0.0
    H = max(vamp_crown(foot, p, u), F + 0.003)
    w = G.smoothstep(u_s, u_s + p.vamp_close, u)
    g = (0.5 * p.gap) * (1 - w) + 0.003 * w
    deg = p.stay_deg * (1 - w)
    top = (u, side * g, H)
    if abs(vb) <= g:
        vb = side * (g + 0.001)
    k1 = p.q_bez[0] + (p.v_bez[0] - p.q_bez[0]) * w
    k2 = p.q_bez[1] + (p.v_bez[1] - p.q_bez[1]) * w
    return col_curve((u, vb, F - 0.002), top, deg, k1, k2, n)


def vamp_crown(foot, p, u: float) -> float:
    """The vamp's crown height at u: the trace's top less the lacing's allowance, fading out ahead of the throat."""
    if not p.profile:
        return p.cap_top + p.throat_rise
    u_s = G.throat_u(foot, p)
    allow = p.prof_lace * (1 - G.smoothstep(u_s, u_s + max(p.toe_fade, 1e-4), u))
    return G.prof_z(foot, p, "top", u) - allow


def _stations(u0: float, u1: float, n: int, k: float = 1.6) -> list[float]:
    return [u0 + (u1 - u0) * (1 - (1 - i / (n - 1)) ** k) for i in range(n)]


def _vamp(m: _Mesh, foot, p, out: list[Pt2], q: dict, F: float) -> dict:
    u_s = G.throat_u(foot, p)
    tip = max(x[0] for x in out)
    us = _stations(u_s, tip - 0.0008, p.v_stations)
    rows, uvs = [], []
    for j, u in enumerate(us):
        if j == 0:
            lat_i, med_i = q["idx"][0], q["idx"][-1]
            lat = q["cols"][0]
            med = q["cols"][-1]
        else:
            lat = vamp_station(foot, p, out, u, F, 1.0, p.q_rows)
            med = vamp_station(foot, p, out, u, F, -1.0, p.q_rows)
            lat_i = [m.add(x) for x in lat]
            med_i = [m.add(x) for x in med]
        H = 0.5 * (lat[-1][2] + med[-1][2])
        gh = 0.5 * (lat[-1][1] - med[-1][1])
        deg = p.stay_deg * (1 - G.smoothstep(u_s, u_s + p.vamp_close, u))
        ctr = (u, 0.5 * (lat[-1][1] + med[-1][1]), H + 0.4 * gh * math.tan(math.radians(deg)))
        ci = m.add(ctr)
        row = med_i + [ci] + lat_i[::-1]
        pts = med + [ctr] + lat[::-1]
        cum = arc_lengths(pts)
        rows.append(row)
        uvs.append([canvas_uv("vamp", c + 0.01, u - u_s) for c in cum])
    mid_v = 0.5 * (max(x[1] for x in out) + min(x[1] for x in out))
    m.grid(rows, uvs, "upper", lambda c: (c[0] - (u_s - 0.04), c[1] - mid_v * 0.0, c[2] - 0.5 * F))
    # the front closed: a fan from the last arch's foot middle
    last = rows[-1]
    fc = m.add((us[-1], 0.5 * (m.sh.verts[last[0]][1] + m.sh.verts[last[-1]][1]), F - 0.002))
    for a, b in zip(last, last[1:]):
        m.poly((fc, a, b), (uvs[-1][0],) * 3, "upper", (1.0, 0.0, 0.0))
    return {"stations": us}


def cap_t(foot, p, u: float, tip: float) -> float:
    """The toe cap's reach up the vamp's half arch at u (0..1 of its points): 1 ahead of cap_t[1] behind the tip,
    easing down to 0 at cap_t[0] behind it (a U from above)."""
    reach, crown, _t = p.cap_t
    u0, u1 = tip - reach, tip - crown
    s = min(1.0, max(0.0, (u - u0) / max(1e-6, u1 - u0)))
    return s ** p.cap_shape


def _cap(m: _Mesh, foot, p, out: list[Pt2], F: float) -> dict:
    """The rubber toe cap: the vamp's front, offset cap_t[2] along its normal, its edge stepping back down."""
    tip = max(x[0] for x in out) - 0.0008
    reach, _crown, th = p.cap_t
    u0 = tip - reach
    u0 = next((u0 + reach * i / 200 for i in range(200) if cap_t(foot, p, u0 + reach * i / 200, tip + 0.0008) > 0.08),
              u0)
    us = _stations(u0, tip, p.cap_stations, 1.3)
    nk = p.cap_rows
    fine = 4 * p.q_rows
    bands = {1.0: [], -1.0: []}
    centre = []
    for u in us:
        tc = cap_t(foot, p, u, tip + 0.0008)
        arcs = {sd: vamp_station(foot, p, out, u, F, sd, fine) for sd in (1.0, -1.0)}
        ctr = None
        if tc >= 0.999:
            lat, med = arcs[1.0][-1], arcs[-1.0][-1]
            ctr = (u, 0.5 * (lat[1] + med[1]), max(lat[2], med[2]) + th)
            ci = m.add(ctr)
        centre.append(ctr)
        for sd, arc in arcs.items():
            row = []
            for k in range(nk + 1):
                t = tc * k / nk
                f = t * fine
                i0 = min(int(f), fine - 1)
                a, b = arc[i0], arc[i0 + 1]
                pt = _lerp(a, b, f - i0)
                tang = _unit(_sub(b, a))
                nrm = _unit(_cross((1.0, 0.0, 0.0), tang))
                if _dot(nrm, (0.0, sd, 0.0)) + _dot(nrm, (0.0, 0.0, 1.0)) < 0:
                    nrm = tuple(-x for x in nrm)
                off = th
                if k == 0:  # the cap's foot: tucked down behind the foxing's rounded top edge
                    pt = (pt[0], pt[1], pt[2] - 0.003)
                    off = 0.6 * th
                row.append(m.add(_add(pt, nrm, off)))
            if ctr is not None:
                row.append(ci)
            else:  # the edge: back down onto the vamp
                row.append(m.add(_add(pt, nrm, 0.0003)))
            bands[sd].append(row)
    tipu = us[-1]
    for sd, rows in bands.items():
        uvs = [[box_uv("cap", (tipu - u) / reach, k / (nk + 1)) for k in range(nk + 2)] for u in us]
        m.grid(rows, uvs, "cap", lambda c, sd=sd: (c[0] - (tip - 0.06), sd * 0.5 + c[1] * 0.0, c[2] - 0.5 * F))
    # the cap's front: the last stations' arches closed by a fan
    fl, fm = bands[1.0][-1], bands[-1.0][-1]
    ring = fm[::-1] + fl[1:] if centre[-1] is not None else fm[::-1] + fl
    fc = m.add((tip + th * 0.5, 0.5 * (m.sh.verts[fl[0]][1] + m.sh.verts[fm[0]][1]), F))
    for a, b in zip(ring, ring[1:]):
        m.poly((fc, a, b), (box_uv("cap", 0.0, 0.5),) * 3, "cap", (1.0, 0.0, 0.0))
    return {"stations": us, "from_u": round(u0, 4)}


def _roll(m: _Mesh, p, op: dict) -> dict:
    """The collar's padded roll (roll_r round the heel) and the stays' binding (bind_r) as one tube along the rim,
    its ends closed."""
    pts = op["pts"]
    n = len(pts)
    kl, km = op["kl"], op["km"]
    c_u, c_v = op["centre"]
    cum = arc_lengths(pts)
    ease = p.roll_ease
    rings, centres = [], []
    for i, q in enumerate(pts):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        t = _unit(_sub(b, a))
        if kl <= i <= km:
            inn = _unit((c_u - q[0], c_v - q[1], 0.0))
        else:  # on the stays: toward the slot's middle line
            inn = (0.0, -1.0 if q[1] > 0 else 1.0, 0.0)
        inn = _unit(_sub(inn, _add((0, 0, 0), t, _dot(inn, t))))
        up = _unit(_cross(t, inn))
        if up[2] < 0:
            up = tuple(-x for x in up)
        d_in = min(abs(cum[i] - cum[kl]), abs(cum[i] - cum[km])) if not (kl < i < km) else 0.0
        d_col = min(cum[i] - cum[kl], cum[km] - cum[i]) if kl < i < km else 0.0
        w = G.smoothstep(0.0, ease, d_col)
        r = p.bind_r + (p.roll_r - p.bind_r) * w
        if i in (0, n - 1):
            r *= 0.7
        _ = d_in
        c = _add(_add(q, inn, 0.35 * r), up, 0.25 * r)
        centres.append(c)
        ring = []
        for s in range(p.roll_seg):
            th = 2 * math.pi * s / p.roll_seg
            ring.append(_add(c, _add(tuple(math.cos(th) * x for x in inn), tuple(math.sin(th) * x for x in up)), r))
        rings.append(ring)
    idx = [[m.add(x) for x in ring] + [None] for ring in rings]
    for row in idx:
        row[-1] = row[0]
    L = cum[-1]
    uvs = [[canvas_uv("roll", cum[i] + 0.01, 0.04 * s / p.roll_seg) for s in range(p.roll_seg + 1)] for i in range(n)]
    _ = L
    for a in range(n - 1):
        for s in range(p.roll_seg):
            qd = (idx[a][s], idx[a][s + 1], idx[a + 1][s + 1], idx[a + 1][s])
            tt = (uvs[a][s], uvs[a][s + 1], uvs[a + 1][s + 1], uvs[a + 1][s])
            cc = _lerp(centres[a], centres[a + 1], 0.5)
            mid = tuple(sum(m.sh.verts[i][k] for i in qd) / 4 for k in range(3))
            m.poly(qd, tt, "roll", _sub(mid, cc))
    for a, sgn in ((0, -1.0), (n - 1, 1.0)):
        t = _unit(_sub(pts[min(n - 1, a + 1)], pts[max(0, a - 1)]))
        ci = m.add(centres[a])
        for s in range(p.roll_seg):
            m.poly((ci, idx[a][s], idx[a][s + 1]), (uvs[a][0],) * 3, "roll", tuple(sgn * x for x in t))
    return {"centres": centres}


def _lining(m: _Mesh, p, q: dict, op: dict, F: float) -> None:
    """The collar's lining: the quarters' top rows round the heel, in by lining[0], facing in."""
    kl, km = op["kl"], op["km"]
    c_u, c_v = op["centre"]
    rows, uvs = [], []
    for i in range(kl, km + 1):
        col = q["cols"][i]
        inn = _unit((c_u - col[-1][0], c_v - col[-1][1], 0.0))
        r = [m.add(_add(col[k], inn, p.lining[0])) for k in range(len(col) - 3, len(col))]
        rows.append(r)
        uvs.append([box_uv("lining", (i - kl) / max(1, km - kl), k / 2) for k in range(3)])
    m.grid(rows, uvs, "lining", lambda c: (c_u - c[0], c_v - c[1], 0.0))


def _insole(m: _Mesh, p, out: list[Pt2], F: float) -> None:
    ring = G.resample(G.start_at_heel(G.offset(G.densify(out, 0.004), -0.004)), 32)
    cu = sum(x[0] for x in ring) / len(ring)
    cv = sum(x[1] for x in ring) / len(ring)
    c = m.add((cu, cv, F - 0.004))
    idx = [m.add((x[0], x[1], F - 0.004)) for x in ring]
    for a, b in zip(idx, idx[1:] + idx[:1]):
        m.poly((c, a, b), (box_uv("lining", 0.5, 0.5),) * 3, "lining", (0.0, 0.0, 1.0))


def tongue_top(foot, p) -> float:
    return G.stay_z(foot, p, G.slot_rear(foot, p)) + p.tongue_rise


def _tongue(m: _Mesh, foot, p) -> dict:
    """The tongue: a curved plate under the slot, from under the throat's edge up past the top eyelets, leaning
    back; a front and a back sheet, the edges closed."""
    u_s, u_r = G.throat_u(foot, p), G.slot_rear(foot, p)
    top_z = tongue_top(foot, p)
    back_u = G.tongue_back_u(foot, p) + p.tongue_thick
    n_l, n_w = 6, 4
    path = []
    for i in range(n_l + 1):
        t = i / n_l
        u = u_s + 0.008 + (back_u - (u_s + 0.008)) * t
        z_l = G.stay_z(foot, p, min(u_s, max(u_r, u))) - 0.004
        if u < u_r:  # past the top eyelets: rising to the tongue's top
            f = (u_r - u) / max(1e-6, u_r - back_u)
            z_l = G.stay_z(foot, p, u_r) - 0.004 + (top_z - G.stay_z(foot, p, u_r) + 0.004) * f ** 0.8
        path.append((u, z_l))
    front, backs = [], []
    uvf, uvb = [], []
    cum = arc_lengths(path)
    for i, (u, z) in enumerate(path):
        gw = 0.5 * (p.gap + (p.gap_rear - p.gap) * min(1.0, max(0.0, (u_s - u) / max(1e-6, u_s - u_r))))
        hw = gw + p.tongue_wing
        rf, rb, tf, tb = [], [], [], []
        for k in range(n_w + 1):
            v = -hw + 2 * hw * k / n_w
            dz = -p.tongue_curl * min(1.0, abs(v) / gw) ** 2  # a gentle arch in the slot, then down under the stay
            dz -= max(0.0, abs(v) - gw) * math.tan(math.radians(p.stay_deg)) * 1.15
            rf.append(m.add((u, v, z + dz)))
            rb.append(m.add((u - p.tongue_thick * 0.5, v, z + dz - p.tongue_thick)))
            tf.append(canvas_uv("tongue", v + 0.05, cum[i]))
            tb.append(box_uv("lining", 0.5 + v, cum[i] / 0.1))
        front.append(rf)
        backs.append(rb)
        uvf.append(tf)
        uvb.append(tb)
    m.grid(front, uvf, "tongue", lambda c: (0.3, 0.0, 1.0))
    m.grid(backs, uvb, "tongue", lambda c: (-0.3, 0.0, -1.0))
    # the edges: the top, the two sides
    for a, b in ((front[-1], backs[-1]),):
        m.grid([a, b], [uvf[-1], uvb[-1]], "tongue", lambda c: (-1.0, 0.0, 0.3))
    for k, sgn in ((0, -1.0), (n_w, 1.0)):
        m.grid([[r[k] for r in front], [r[k] for r in backs]], [[uvf[i][k] for i in range(n_l + 1)]] * 2, "tongue",
               lambda c, sgn=sgn: (0.0, sgn, 0.0))
    return {"top_z": round(top_z, 4), "back_u": round(back_u, 4)}


def stay_surface(q: dict, op: dict, i_f: float, d_top: float) -> tuple[Pt3, Pt3, Pt3]:
    """A point on the stays d_top (m along the column) under the rim, at the fractional column i_f; its outward
    normal and the column's direction (up the column)."""
    i0 = min(int(i_f), len(q["cols"]) - 2)
    f = i_f - i0

    def at(col, d):
        cum = arc_lengths(col)
        s = cum[-1] - d
        j = max(0, min(len(col) - 2, next((k for k in range(len(col) - 1) if cum[k + 1] >= s), len(col) - 2)))
        t = (s - cum[j]) / max(1e-9, cum[j + 1] - cum[j])
        return _lerp(col[j], col[j + 1], t)
    a0, a1 = at(q["cols"][i0], d_top), at(q["cols"][i0 + 1], d_top)
    pt = _lerp(a0, a1, f)
    up = _unit(_sub(_lerp(at(q["cols"][i0], d_top - 0.003), at(q["cols"][i0 + 1], d_top - 0.003), f), pt))
    along = _unit(_sub(a1, a0))
    n = _unit(_cross(along, up))
    if n[1] * (1 if pt[1] > 0 else -1) + 0.3 * n[2] < 0:
        n = tuple(-x for x in n)
    return pt, n, up


def eyelet_spots(foot, p, q: dict, op: dict) -> list[dict]:
    """The eyelets' centres on both stays (lateral first, front to back), each with its outward normal."""
    kl, km, nq = op["kl"], op["km"], len(q["cols"])
    out = []
    for sd in (1.0, -1.0):
        for e in range(p.eyelets):
            f = p.eyelet_span[0] + (p.eyelet_span[1] - p.eyelet_span[0]) * e / max(1, p.eyelets - 1)
            i_f = f * kl if sd > 0 else (nq - 1) - f * (nq - 1 - km)
            if sd < 0:
                i_f = max(km, min(nq - 1 - 1e-6, i_f))
                i0 = int(i_f)
                i_f = i0 + (i_f - i0)
            pt, n, up = stay_surface(q, op, min(i_f, nq - 1 - 1e-6), p.eyelet_in)
            out.append({"side": sd, "i": e, "c": pt, "n": n, "up": up})
    return out


def _eyelets(m: _Mesh, p, spots: list[dict]) -> None:
    ro, ri, h = p.eyelet_r
    seg = p.eyelet_seg
    for s in spots:
        c, n, up = s["c"], s["n"], s["up"]
        e1 = _unit(_cross(up, n))
        e2 = _unit(_cross(n, e1))
        rings = []
        for rad, dh, band in ((ro, -0.0004, STEEL_V["wall"]), (0.5 * (ro + ri) + 0.15 * (ro - ri), h, STEEL_V["top"]),
                              (ri, 0.4 * h, STEEL_V["inner"]), (ri * 0.9, -0.0012, STEEL_V["hole"])):
            ring = []
            for k in range(seg):
                a = 2 * math.pi * k / seg
                d = _add(tuple(math.cos(a) * x for x in e1), tuple(math.sin(a) * x for x in e2))
                ring.append((m.add(_add(_add(c, d, rad), n, dh)), band))
            rings.append(ring)
        for b, (r0, r1) in enumerate(zip(rings, rings[1:])):
            for k in range(seg):
                k2 = (k + 1) % seg
                qd = (r0[k][0], r0[k2][0], r1[k2][0], r1[k][0])
                uv = tuple(box_uv("steel", 0.5, x) for x in (r0[k][1], r0[k2][1], r1[k2][1], r1[k][1]))
                mid = tuple(sum(m.sh.verts[i][j] for i in qd) / 4 for j in range(3))
                rel = _sub(mid, c)
                radial = _unit(_sub(rel, tuple(_dot(rel, n) * x for x in n)))
                # the outer wall faces out (and up), the rolled top up, the hole's wall in
                hint = _add(n, radial, 3.0) if b == 0 else (n if b == 1 else _add(n, radial, -3.0))
                m.poly(qd, uv, "eyelet", hint)
        hc = m.add(_add(c, n, -0.0012))
        last = rings[-1]
        for k in range(seg):
            m.poly((hc, last[k][0], last[(k + 1) % seg][0]), (box_uv("steel", 0.5, 0.99),) * 3, "eyelet", n)


def _ribbon(m: _Mesh, path: list[Pt3], ups: list[Pt3], w: float, t: float, zone: str = "lace",
            closed: bool = False, ends: bool = True) -> None:
    """A flat strip (w wide, t thick) along path, its flat side facing ups; ends: its open ends closed."""
    n = len(path)
    rows = []
    for i in range(n):
        a, b = path[max(0, i - 1)], path[min(n - 1, i + 1)]
        if closed:
            a, b = path[i - 1], path[(i + 1) % n]
        d = _unit(_sub(b, a))
        side = _unit(_cross(ups[i], d))
        up = _unit(_cross(d, side))
        q = path[i]
        rows.append([m.add(_add(_add(q, side, sgn * 0.5 * w), up, hz * 0.5 * t))
                     for sgn, hz in ((-1, 1), (1, 1), (1, -1), (-1, -1))])
    pairs = list(zip(range(n), list(range(1, n)) + ([0] if closed else [])))
    for a, b in pairs:
        for k in range(4):
            k2 = (k + 1) % 4
            qd = (rows[a][k], rows[a][k2], rows[b][k2], rows[b][k])
            mid = tuple(sum(m.sh.verts[i][j] for i in qd) / 4 for j in range(3))
            cc = _lerp(path[a], path[b], 0.5)
            m.poly(qd, (box_uv(zone, 0.2 + 0.6 * (k % 2), 0.5),) * 4, "lace", _sub(mid, cc))
    if not closed and ends:
        for r, sgn in ((rows[0], -1.0), (rows[-1], 1.0)):
            d = _unit(_sub(path[-1], path[-2])) if sgn > 0 else _unit(_sub(path[0], path[1]))
            m.poly((r[0], r[1], r[2], r[3]), (box_uv(zone, 0.5, 0.5),) * 4, "lace", d)


def bow_dir(sd: float, yaw: float, droop: float) -> Pt3:
    """art #199 r12 W: a bow loop's direction from the knot: out to the side sd (+1 lateral), turned yaw deg toward
    the toe (+x), droop deg under the floor's plane."""
    a = math.radians(yaw)
    return _unit((math.sin(a), sd * math.cos(a), -math.tan(math.radians(droop))))


def bow_up(d1: Pt3, sd: float, tilt: float) -> Pt3:
    """r12 W: a bow loop's flat side: up (square to its direction d1), turned tilt deg toward its own side."""
    t = math.radians(tilt)
    want = (0.0, sd * math.sin(t), math.cos(t))
    u = _sub(want, tuple(_dot(want, d1) * x for x in d1))
    return _unit(u)


def _laces(m: _Mesh, foot, p, spots: list[dict]) -> dict:
    """Flat laces crossing between the eyelets (the lateral e to the medial e + 1 and back), a straight bar at the
    front, the bow over the top pair."""
    lat = [s for s in spots if s["side"] > 0]
    med = [s for s in spots if s["side"] < 0]
    w, t = p.lace

    def lift(s, k=1.0):
        return _add(s["c"], s["n"], k * (p.eyelet_r[2] + 0.5 * t))

    def bar(a, b, over: float):
        A, B = lift(a), lift(b)
        path, ups = [], []
        for i in range(4):  # the ends sit in the eyelets' holes (not closed)
            f = i / 3
            q = _lerp(A, B, f)
            arch = 4 * f * (1 - f) * (p.lace_arch + over)
            path.append((q[0], q[1], q[2] + arch))
            ups.append(_unit(_lerp(a["n"], b["n"], f) if 0 < f < 1 else (a["n"] if f == 0 else b["n"]))
                       if False else _unit(_add(_lerp(a["n"], b["n"], f), (0.0, 0.0, 1.0), 2.0)))
        _ribbon(m, path, ups, w, t, ends=False)
    bars = 0
    bar(lat[0], med[0], 0.0)
    bars += 1
    for e in range(len(lat) - 1):
        bar(lat[e], med[e + 1], 0.0)
        bar(med[e], lat[e + 1], t * 1.2)
        bars += 2
    # the bow over the top pair's middle
    a, b = lift(lat[-1], 1.5), lift(med[-1], 1.5)
    k = _lerp(a, b, 0.5)
    k = (k[0], k[1], max(a[2], b[2]) + p.lace_arch + 2 * t + p.bow_lift)
    up = _unit(_add(_lerp(lat[-1]["n"], med[-1]["n"], 0.5), (0.0, 0.0, 1.0), 2.0))
    fwd = (1.0, 0.0, 0.0)
    bl, bw = p.bow
    for sd in (1.0, -1.0):  # the loops: flat ellipses out to each side (r12 W: turned toward the toe, tilted out)
        d1 = bow_dir(sd, p.bow_yaw, p.bow_droop)
        lup = bow_up(d1, sd, p.bow_tilt)
        wdir = _unit(_cross(lup, d1))
        path, ups = [], []
        for i in range(p.bow_seg):
            th = 2 * math.pi * i / p.bow_seg
            x = 0.5 * bl * (1 - math.cos(th))  # out from the knot
            y = 0.5 * bw * math.sin(th) * (0.4 + 0.6 * min(1.0, 2 * x / bl))
            # r12 Z: the loop sags along its length (soft, hanging), the far end lowest
            path.append(_add(_add(_add(k, d1, x), wdir, y), (0.0, 0.0, -p.bow_sag * (x / bl) ** 2)))
            ups.append(lup)
        _ribbon(m, path, ups, w * 0.9, t, closed=True)
        # the tail: from the knot down and back along the stay
        tail = [_add(k, (0.0, 0.0, -0.002)), _add(k, (-0.006, sd * 0.008, -0.010)),
                _add(k, (-0.012, sd * 0.012, -0.022)), _add(k, (-0.016, sd * 0.014, -0.034))]
        _ribbon(m, tail, [_unit((0.3, sd * 1.0, 0.4))] * 4, w * 0.9, t)
    _ribbon(m, [_add(k, fwd, -0.005), _add(k, fwd, 0.005)], [up, up], 0.010, 2.2 * t)  # the knot
    return {"bars": bars, "knot": k}


# ---- the whole shoe -----------------------------------------------------------------------------------------------

def build(foot: G.Foot, p: G.Params) -> G.Shoe:
    """The sneaker from its parts (the module's docstring); sh.part names each face's part, sh.info the numbers."""
    m = _Mesh()
    out = G.outline(foot, p)
    F = fox_top(foot, p)
    op = opening(foot, p)
    parts_tris = {}

    def count(name, before):
        parts_tris[name] = parts_tris.get(name, 0) + (m.sh.tris - before)
    t0 = m.sh.tris
    so = _sole(m, foot, p, out, F)
    count("sole", t0)
    t0 = m.sh.tris
    q = _quarters(m, foot, p, out, op, F)
    _vamp(m, foot, p, out, q, F)
    count("upper", t0)
    t0 = m.sh.tris
    cp = _cap(m, foot, p, out, F)
    count("cap", t0)
    t0 = m.sh.tris
    _roll(m, p, op)
    count("roll", t0)
    t0 = m.sh.tris
    _lining(m, p, q, op, F)
    _insole(m, p, out, F)
    count("lining", t0)
    t0 = m.sh.tris
    tg = _tongue(m, foot, p)
    count("tongue", t0)
    t0 = m.sh.tris
    spots = eyelet_spots(foot, p, q, op)
    _eyelets(m, p, spots)
    count("eyelets", t0)
    t0 = m.sh.tris
    lc = _laces(m, foot, p, spots)
    count("laces", t0)
    sh = m.sh
    us = [x[0] for x in so["ring"]]
    vs = [x[1] for x in so["ring"]]
    rim = op["pts"]
    zs = [x[2] for x in rim]
    sh.info.update({
        "mode": "parts", "tris_parts": parts_tris, "fox_top_m": round(F, 4),
        "outline_len_m": round(max(us) - min(us), 4), "outline_width_m": round(max(vs) - min(vs), 4),
        "rim_z_min_max": [round(min(zs), 4), round(max(zs), 4)], "rim": rim, "heel_rim": rim[op["back"]],
        "opening_perimeter_m": round(opening_perimeter(op), 4), "ankle_perimeter_m": round(ankle_perimeter(op), 4),
        "collar_z_m": round(op["zc"], 4), "tongue": tg, "cap": cp, "lace_bars": lc["bars"],
        "eyelets": [{"side": s["side"], "c": [round(x, 4) for x in s["c"]], "n": [round(x, 3) for x in s["n"]]}
                    for s in spots], "eyelets_per_side": p.eyelets, "rows": 0})
    return sh
