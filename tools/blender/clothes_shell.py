"""The dungarees' upper body as our own clean pieces, pure maths (art #196, clothes step 2, C1f; no bpy,
unittest-tested in tools/tests/test_clothes_shell.py). clothes_dress.py --shell imports it.

The hybrid route: a fitted top is a shell of the body itself, the loose lower parts stay Meshy's.
- The striped top: the body's own faces over the torso and arms, each vertex moved out along its normal by the
  clearance (offset: less where the kept Meshy denim lies nearer, tapered to a few mm at the hem, which is tucked under
  the trousers), cut by planes at a round crew neck, the wrists and the hem, with a rolled lip toward the body at the
  collar and the cuffs. Its weights are the body's (same vertices), so no clip can push the body through it.
- Its UVs (region, torso_uv, arm_uv, unwrap): the torso a cylinder round the vertical axis (v by height), each arm a
  cylinder round its T-pose axis (v along the arm), all at one scale in v, so a stripe is an image row
  (stripe_cover): navy and white bands of one width, from the collar down and from each cuff up.
- The Meshy garment keeps the trousers below the waistband, the bib inside its outline at the front and the back
  panel inside its V (keep_face); the straps are new strips from the bib's top corners over the shoulders down to the
  back's V (strap_x: the strip's x along its angle round the shoulder axis).
- The finish (C1g): a bronze buckle at each front strap end, a rectangular ring with chamfered corners
  (buckle_ring) over the strap and a domed button (button) at the tab's end on the bib; two dashed stitch lines along
  each strap (stitch_mask, painted into a free patch of the garment's texture, across the strap's lat_us); the torso
  island's AO wrapped across its back seam (seam_wrap_cols), so mips and the normal map see no edge there.
"""
from __future__ import annotations

import math

TORSO, LEFT, RIGHT = "torso", "left", "right"


def region(x: float, z: float, x_seam: float, z_arm: float) -> str:
    """The shell piece a face belongs to by its centre: an arm beyond the shoulder seam's plane |x| = x_seam above
    z_arm (a set-in sleeve: the arm's rings meet the torso's horizontal stripes at a vertical seam), else the torso."""
    if abs(x) > x_seam and z > z_arm:
        return LEFT if x > 0 else RIGHT
    return TORSO


def torso_uv(x: float, y: float, z: float, yc: float, u0: float, width: float, v0: float, per_m: float,
             z_top: float) -> tuple[float, float]:
    """The torso's UV: u by the angle round the vertical axis through (0, yc), the front centre in the middle of
    [u0, u0 + width] and the seam at the back centre; v = v0 + (z_top - z) * per_m (down from the collar)."""
    t = math.atan2(x, -(y - yc))  # 0 at the front centre, +-pi at the back
    return u0 + width * (t + math.pi) / (2 * math.pi), v0 + (z_top - z) * per_m


def arm_uv(x: float, y: float, z: float, x_cuff: float, axis_y: float, axis_z: float, u0: float, width: float,
           v0: float, per_m: float) -> tuple[float, float]:
    """An arm's UV (the T-pose arm along x): u by the angle round the axis (y = axis_y, z = axis_z), the seam on the
    underside; v = v0 + (x_cuff - |x|) * per_m (up the arm from the cuff)."""
    t = math.atan2(y - axis_y, z - axis_z)  # 0 on top, +-pi underneath
    return u0 + width * (t + math.pi) / (2 * math.pi), v0 + (x_cuff - abs(x)) * per_m


def unwrap(us: list[float], u0: float, width: float) -> list[float]:
    """One face's u values on a cylinder's island [u0, u0 + width]: a face across the seam has some loops near each
    end; those near the low end move up by the width, so the face stays whole (it reaches a little past the island)."""
    if max(us) - min(us) <= width / 2:
        return list(us)
    mid = u0 + width / 2
    return [u + width if u < mid else u for u in us]


def stripe_cover(d0: float, d1: float, period: float, duty: float) -> float:
    """The navy share of the band [d0, d1] (metres from the edge: the collar or a cuff); each period starts with
    white for period * (1 - duty), then navy. The box filter of one texel: no jagged stripe edges."""
    if d1 < d0:
        d0, d1 = d1, d0
    white = period * (1 - duty)

    def navy_upto(d: float) -> float:  # the navy length in [0, d]
        n, r = divmod(d, period)
        return n * period * duty + max(0.0, r - white)

    if d1 - d0 < 1e-12:
        return 1.0 if (d0 % period) >= white else 0.0
    return (navy_upto(d1) - navy_upto(d0)) / (d1 - d0)


def clearance(want: float, hit: float | None, gap: float, floor: float) -> float:
    """The shell's offset at a vertex: want, unless a kept piece (the bib) lies hit m out along its normal; then gap
    inside that piece, but never under floor."""
    if hit is None:
        return want
    return max(floor, min(want, hit - gap))


def taper(z: float, z_hem: float, z_full: float, d_hem: float, d_full: float) -> float:
    """The offset toward the tucked hem: d_full above z_full, d_hem at z_hem, linear between."""
    if z >= z_full:
        return d_full
    if z <= z_hem:
        return d_hem
    return d_hem + (d_full - d_hem) * (z - z_hem) / (z_full - z_hem)


def back_halfwidth(z: float, z_waist: float, z_apex: float, hw_waist: float, hw_apex: float) -> float:
    """The back panel's half width at height z: hw_waist at the waistband narrowing to hw_apex at the apex, where the
    straps meet; 0 above the apex."""
    if z > z_apex:
        return 0.0
    if z <= z_waist:
        return hw_waist
    return hw_waist + (hw_apex - hw_waist) * (z - z_waist) / (z_apex - z_waist)


def keep_face(x: float, y: float, z: float, z_waist: float, bib_hw: float, bib_top: float, back_y: float,
              z_apex: float, back_hw_waist: float, back_hw_apex: float) -> bool:
    """Whether a Meshy garment face (its centre) stays: below the waistband; or on the front (y < 0) inside the bib
    (|x| < bib_hw, z < bib_top); or on the back (y > back_y) inside the back panel's V."""
    if z <= z_waist:
        return True
    if y < 0:
        return abs(x) < bib_hw and z < bib_top
    if y > back_y:
        return abs(x) < back_halfwidth(z, z_waist, z_apex, back_hw_waist, back_hw_apex)
    return False


def strap_x(t: float, ts: list[float], xs: list[float]) -> float:
    """A strap's |x| at angle t round the shoulder axis: piecewise linear through (ts[i], xs[i]), held at the ends."""
    if t <= ts[0]:
        return xs[0]
    for (a, xa), (b, xb) in zip(zip(ts, xs), zip(ts[1:], xs[1:])):
        if t <= b:
            return xa + (xb - xa) * (t - a) / (b - a) if b > a else xb
    return xs[-1]


def strap_flare_half(t: float, t_end: float, half: float, flare) -> float:
    """art #199 r12 G, the concept's back straps that widen toward their meeting point: a strap's half width at angle t
    (radians) round the shoulder axis. flare (t0 in degrees, the full width at the back end in m): half up to t0, then
    growing linearly to flare[1] / 2 at t_end (the strap's back end); half everywhere without a flare or when the end
    is not past t0."""
    if not flare:
        return half
    t0 = math.radians(flare[0])
    if t <= t0 or t_end <= t0:
        return half
    return half + (flare[1] / 2 - half) * min(1.0, (t - t0) / (t_end - t0))


def peak_line_z(x: float, z_c: float, z_v: float, x_v: float) -> float:
    """The back panel's peaked top edge (back_bib_grid with border_top) at x: z_v at x = 0 falling linearly to z_c
    at |x| = x_v, flat beyond."""
    return z_v + (z_c - z_v) * min(1.0, abs(x) / x_v)


def cut_columns(grid: list, uvs: list, rows: int, cols: int, past, first: int) -> tuple[list, list, int]:
    """art #199 r12 H: a strap's back end cut along a line instead of square across it. grid (row-major, rows x cols
    points) runs from the strap's front end to its back end; past(p) is > 0 once a point is past the cut. Each column
    is cut where its polyline first crosses the line after row `first` (linear between the two rows), and its rows
    `first`..last re-spread evenly by arc length between row `first` and that crossing, the UVs with them; a column
    that never crosses keeps its rows. Returns the new grid, UVs and the number of columns cut."""
    grid, uvs, n = list(grid), list(uvs), 0
    first = max(0, min(first, rows - 2))

    def lerp(p, q, s):
        return tuple(pi + (qi - pi) * s for pi, qi in zip(p, q))
    for c in range(cols):
        ids = [r * cols + c for r in range(first, rows)]
        pts, uv = [tuple(grid[i]) for i in ids], [tuple(uvs[i]) for i in ids]
        cut = None
        for k in range(1, len(pts)):
            a, b = past(pts[k - 1]), past(pts[k])
            if a <= 0 < b:
                cut = (k, a / (a - b))
                break
        if cut is None:
            continue
        k, t = cut
        line = pts[:k] + [lerp(pts[k - 1], pts[k], t)]
        uvl = uv[:k] + [lerp(uv[k - 1], uv[k], t)]
        arc = [0.0]
        for p, q in zip(line, line[1:]):
            arc.append(arc[-1] + math.dist(p, q))
        for j, i in enumerate(ids):
            s = arc[-1] * j / (len(ids) - 1)
            m = next((m for m in range(1, len(arc)) if arc[m] >= s - 1e-12), len(arc) - 1)
            w = 0.0 if arc[m] - arc[m - 1] <= 1e-12 else min(1.0, (s - arc[m - 1]) / (arc[m] - arc[m - 1]))
            grid[i], uvs[i] = lerp(line[m - 1], line[m], w), lerp(uvl[m - 1], uvl[m], w)
        n += 1
    return grid, uvs, n


def plane_side(p: tuple[float, float, float], co: tuple[float, float, float], no: tuple[float, float, float]) -> float:
    """The signed distance of p from the plane through co with the unit normal no."""
    return sum((a - b) * n for a, b, n in zip(p, co, no))


def neck_plane(y_front: float, z_front: float, y_back: float, z_back: float) -> tuple[tuple[float, float, float],
                                                                                       tuple[float, float, float]]:
    """The crew neck's cut: the plane through the collar's front (y_front, z_front) and back (y_back, z_back) points,
    level across x; returns (a point, the unit normal pointing up, out of the top)."""
    dy, dz = y_back - y_front, z_back - z_front
    n = math.hypot(dy, dz)
    return (0.0, y_front, z_front), (0.0, -dz / n, dy / n)


def lat_us(n: int, lip_share: float) -> list[float]:
    """The u fraction (0..1) of each of a strap's n lats (lip, flat..., lip): the two lips get lip_share each, the
    flat top the rest, evenly."""
    if n < 4:
        raise ValueError("a strap needs two lips and two flat edges")
    flat = [lip_share + (1 - 2 * lip_share) * i / (n - 3) for i in range(n - 2)]
    return [0.0] + flat + [1.0]


def stitch_mask(w: int, h: int, cols: list[float], dash: int, gap: int) -> list[list[bool]]:
    """The stitch lines of a w x h patch (row-major, h rows): at each fraction in cols one texel column, dashed along
    the rows (dash on, gap off)."""
    xs = {min(w - 1, max(0, int(round(c * (w - 1))))) for c in cols}
    return [[(x in xs) and (r % (dash + gap) < dash) for x in range(w)] for r in range(h)]


def seam_wrap_cols(lo: int, c0: int, c1: int, hi: int) -> list[tuple[int, int]]:
    """A periodic island's margin texels from the other side of its seam: (destination, source) columns for the
    columns lo..c0-1 left of the island [c0, c1) and c1..hi-1 right of it."""
    span = c1 - c0
    return [(c, c + span) for c in range(lo, c0)] + [(c, c - span) for c in range(c1, hi)]


def _frame_add(c, t, s, n, a, b, h):
    return tuple(c[k] + s[k] * a + t[k] * b + n[k] * h for k in range(3))


def chamfer_loop(a: float, b: float, ch: float) -> list[tuple[float, float]]:
    """The 8 corners of an a x b half-size rectangle (a across, b along) with its corners cut by ch, counter-clockwise
    from the +a side."""
    return [(a, -b + ch), (a, b - ch), (a - ch, b), (-a + ch, b), (-a, b - ch), (-a, -b + ch), (-a + ch, -b),
            (a - ch, -b)]


def buckle_ring(c, t, s, n, half_w: float, half_l: float, bar: float, z0: float, z1: float, ch: float):
    """A rectangular ring (the slider of a strap's buckle) centred on c in the frame t (along the strap), s (across),
    n (out): outer half sizes half_w x half_l, the bar's width, from height z0 to z1 above c. Returns (vertices, quads):
    four loops of 8 (outer low, outer high, inner high, inner low), closed into a ring of 32 quads."""
    loops = [(half_w, half_l, z0), (half_w, half_l, z1), (half_w - bar, half_l - bar, z1), (half_w - bar, half_l - bar, z0)]
    verts = []
    for a, b, z in loops:
        chi = max(0.0, ch - (bar if a < half_w else 0.0) * 0.5)
        verts += [_frame_add(c, t, s, n, x, y, z) for x, y in chamfer_loop(a, b, chi)]
    quads = []
    for li in range(4):
        lj = (li + 1) % 4
        for k in range(8):
            k2 = (k + 1) % 8
            quads.append([li * 8 + k, li * 8 + k2, lj * 8 + k2, lj * 8 + k])
    return verts, quads


def button(c, t, s, n, r: float, z0: float, z1: float, dome: float, seg: int, rings: int = 0):
    """A domed button on c in the frame (t, s, n): a ring of seg at z0 (radius r), one at z1 (0.85 r) and the dome's
    top at z1 + dome. Returns (vertices, faces): seg side quads and seg top triangles, open underneath. rings > 0
    (art #199 r12 N: the 10-sided cone read as a faceted ball): the dome a round cap, `rings` more rings between
    the z1 ring and the top on a quarter ellipse (radius 0.85 r, height dome), quads up to the top's triangles."""
    verts = []
    prof = [(r, z0), (0.85 * r, z1)]
    for k in range(1, rings + 1):
        a = 0.5 * math.pi * k / (rings + 1)
        prof.append((0.85 * r * math.cos(a), z1 + dome * math.sin(a)))
    for rr, z in prof:
        for i in range(seg):
            ang = 2 * math.pi * i / seg
            verts.append(_frame_add(c, t, s, n, rr * math.cos(ang), rr * math.sin(ang), z))
    top = len(verts)
    verts.append(_frame_add(c, t, s, n, 0.0, 0.0, z1 + dome))
    faces = [[k * seg + i, k * seg + (i + 1) % seg, (k + 1) * seg + (i + 1) % seg, (k + 1) * seg + i]
             for k in range(len(prof) - 1) for i in range(seg)]
    last = (len(prof) - 1) * seg
    faces += [[last + i, last + (i + 1) % seg, top] for i in range(seg)]
    return verts, faces


def button_rings(faces: list[list[int]]) -> tuple[int, list[list[int]]] | None:
    """A built button's (button()'s) vertices back in its own layout from its faces alone, whatever their indices
    became (art #199 r12 O: the denim stage's moves left the band's side buttons crushed to 19 x 8 mm, a white
    crescent, so they are rebuilt in place): (the dome's top, the rings from the base up), each ring in one turning
    order with its i-th vertex on the i-th of every other (the side quads' radial edges). The top is the vertex with
    the most neighbours. None when the faces are no such button."""
    nb: dict[int, set[int]] = {}
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            nb.setdefault(a, set()).add(b)
            nb.setdefault(b, set()).add(a)
    if not nb:
        return None
    top = max(nb, key=lambda v: len(nb[v]))
    depth, front = {top: 0}, [top]
    while front:
        nxt = []
        for v in front:
            for w in nb[v]:
                if w not in depth:
                    depth[w] = depth[v] + 1
                    nxt.append(w)
        front = nxt
    n_rings = max(depth.values())
    rings_v = [[v for v, d in depth.items() if d == k] for k in range(1, n_rings + 1)]
    seg = len(rings_v[0])
    if seg < 3 or any(len(r) != seg for r in rings_v):
        return None

    def walk(first: int, second: int, ring: set[int]) -> list[int] | None:
        out = [first, second]
        while len(out) < seg:
            nxt = [w for w in nb[out[-1]] if w in ring and w != out[-2]]
            if len(nxt) != 1:
                return None
            out.append(nxt[0])
        return out if out[0] in nb[out[-1]] else None

    r0 = set(rings_v[0])
    first = rings_v[0][0]
    second = min(w for w in nb[first] if w in r0)
    ordered = [walk(first, second, r0)]
    for k in range(1, n_rings):
        ring = set(rings_v[k])
        prev = ordered[-1]
        down = [[w for w in nb[v] if w in ring] for v in prev[:2]]
        if ordered[0] is None or len(down[0]) != 1 or len(down[1]) != 1:
            return None
        ordered.append(walk(down[0][0], down[1][0], ring))
    if any(r is None for r in ordered):
        return None
    return top, ordered[::-1]


def round_rect(a: float, b: float, rad: float, per: int) -> list[tuple[float, float]]:
    """A rectangle's outline (half sizes a x b) with round corners of radius rad, per points a corner (4 * per
    points, counter-clockwise from the +a side's low end), so that loops of one per line up point by point."""
    rad = max(1e-6, min(rad, a, b))
    out = []
    for cx, cy, a0 in ((a - rad, b - rad, 0.0), (-a + rad, b - rad, 0.5 * math.pi), (-a + rad, -b + rad, math.pi),
                       (a - rad, -b + rad, 1.5 * math.pi)):
        for k in range(per):
            ang = a0 + 0.5 * math.pi * k / max(1, per - 1)
            out.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return out


def buckle_wire(c, t, s, n, half_w: float, half_l: float, bar: float, z0: float, z1: float, sec: int = 8,
                per: int = 4):
    """art #199 r12 N: the slider as a steel wire frame (the flat chamfered ring read as faceted plastic): a round
    rectangle (outer half sizes half_w x half_l, the wire's centre line bar/2 inside, corners of radius bar) swept by
    an elliptic section (bar wide, z1 - z0 high, `sec` points). Returns (vertices, quads), a closed tube for smooth
    shading."""
    rx, rz = bar / 2, (z1 - z0) / 2
    zc = z0 + rz
    verts = []
    for k in range(sec):
        ang = 2 * math.pi * k / sec
        d, z = rx * math.cos(ang), zc + rz * math.sin(ang)
        a, b = half_w - rx + d, half_l - rx + d
        verts += [_frame_add(c, t, s, n, x, y, z) for x, y in round_rect(a, b, max(rx + d, 1e-5), per)]
    m = 4 * per
    quads = []
    for k in range(sec):
        k2 = (k + 1) % sec
        for i in range(m):
            i2 = (i + 1) % m
            quads.append([k * m + i, k * m + i2, k2 * m + i2, k2 * m + i])
    return verts, quads


# the cloth's real openings (C1h): per piece the joints it opens at; the garment takes the top's when no top is made
OPENINGS = {"top": ("Neck", "LeftHand", "RightHand"), "garment": ("LeftFoot", "RightFoot"),
            "shoes": ("LeftFoot", "RightFoot")}
OPENING_REACH = {"Neck": 0.15, "LeftHand": 0.15, "RightHand": 0.15, "LeftFoot": 0.3, "RightFoot": 0.3}


def edge_loops(edges: list[tuple[int, int]]) -> list[list[int]]:
    """The connected runs of a mesh's boundary edges (vertex index pairs), each its sorted vertex indices; longest
    run first."""
    parent: dict[int, int] = {}

    def root(a: int) -> int:
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in edges:
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[ra] = rb
    runs: dict[int, list[int]] = {}
    for v in parent:
        runs.setdefault(root(v), []).append(v)
    return sorted((sorted(r) for r in runs.values()), key=lambda r: (-len(r), r[0]))


def pick_openings(loops: list[tuple[tuple[float, float, float], float]], joint: tuple[float, float, float],
                  reach: float, share: float = 0.5) -> list[int]:
    """The indexes of the boundary loops (centre, length in m) that are a piece's opening at a joint (the collar at
    the neck, a cuff at the wrist, a hem or a shoe's top at the ankle): the centre within reach of the joint and the
    length at least share of the longest such loop's, so a small hole beside it (a hidden-face hole, a button's
    bottom) is no opening."""
    near = [i for i, (c, _ln) in enumerate(loops) if math.dist(c, joint) <= reach]
    if not near:
        return []
    most = max(loops[i][1] for i in near)
    return [i for i in near if loops[i][1] >= share * most]


def follow_row(own: dict[str, float], panel: dict[str, float], share: float, n: int = 4) -> dict[str, float]:
    """A top vertex's weights under a panel (C1h): its own (the body's) blended toward the panel's at its nearest
    point by share (0: its own, 1: the panel's), the n largest kept and normalised, so the top moves with the bib,
    the back panel and the trousers' waist and stays under them in every clip."""
    share = min(1.0, max(0.0, share))
    row = {b: (1 - share) * own.get(b, 0.0) + share * panel.get(b, 0.0) for b in set(own) | set(panel)}
    best = sorted(((w, b) for b, w in row.items() if w > 1e-4), reverse=True)[:n]
    tot = sum(w for w, _ in best)
    return {b: w / tot for w, b in best} if tot > 0 else dict(own)


def in_waist_band(x: float, y: float, z: float, z_waist: float, height: float, bib_hw: float, back_y: float,
                  back_hw: float) -> bool:
    """Whether a Meshy garment face (its centre) lies in the band the built waistband replaces (C1i): from height
    below the waistband line up to it, outside the bib (front, y < 0, |x| < bib_hw) and the back panel (y > back_y,
    |x| < back_hw, its half width at the waistband)."""
    if not z_waist - height < z <= z_waist:
        return False
    if y < 0:
        return abs(x) >= bib_hw
    if y > back_y:
        return abs(x) >= back_hw
    return True


def under_offset(d: float, share: float, under: float) -> float:
    """The top's offset under a panel (C1i): d (its own clearance) pulled in toward under by share, the share of the
    five rays that meet the panel (0: d; 1: under), never pushed out."""
    share = min(1.0, max(0.0, share))
    return min(d, d - share * (d - under))


def band_lats(height: float, lip: float, ledge: float, n_flat: int) -> list[tuple[float, float]]:
    """The waistband strip's lats from its lower edge up (C1i): (height above the lower edge, offset change toward
    the body). The lower lip folds lip toward the body (it rests on the trousers), n_flat flat rows span the height,
    and the upper edge rolls in by ledge (down to the tucked top), so neither edge shows a gap."""
    if n_flat < 2:
        raise ValueError("a waistband needs two flat rows at least")
    flat = [(height * i / (n_flat - 1), 0.0) for i in range(n_flat)]
    return [(0.0, -lip)] + flat + [(height, -ledge)]


def band_offset(frac: float, low: float, high: float) -> float:
    """The waistband's offset off the body at frac of its height (0: the lower edge, low: the trousers' own
    clearance; 1: the upper edge, high, cinched toward the top), linear between."""
    frac = min(1.0, max(0.0, frac))
    return low + (high - low) * frac


def blend_rows(rows: list[tuple[dict[str, float], float]], n: int = 4) -> dict[str, float]:
    """Weights from nearby vertices (the trousers' under the waistband, C1i): each row (weights, distance) counts by
    1 / distance; the n largest kept and normalised."""
    acc: dict[str, float] = {}
    for w, d in rows:
        k = 1.0 / max(d, 1e-4)
        for b, x in w.items():
            acc[b] = acc.get(b, 0.0) + k * x
    best = sorted(((x, b) for b, x in acc.items() if x > 1e-6), reverse=True)[:n]
    tot = sum(x for x, _ in best)
    return {b: x / tot for x, b in best} if tot > 0 else {}


def inward_flap(x: float, y: float, z: float, nx: float, ny: float, z_lo: float, z_hi: float, axis_y: float,
                bib_hw: float, back_y: float, back_hw: float, edge: float, dot: float = -0.2) -> bool:
    """Whether a Meshy garment face (centre, normal's x and y) is one of the panels' edge flaps turned toward the
    body (C1i: the layered side opening's dark shards beside the waistband): between z_lo and z_hi, within edge of
    the bib's side edge (front) or the back panel's (back_hw, its half width at z), its normal pointing in (its
    horizontal part against the direction out from the waist's centre by more than -dot)."""
    if not z_lo < z < z_hi:
        return False
    if y < 0:
        near = abs(x) > bib_hw - edge
    elif y > back_y:
        near = abs(x) > back_hw - edge
    else:
        near = True
    if not near:
        return False
    ox, oy = x, y - axis_y
    ln = (ox * ox + oy * oy) ** 0.5
    return ln > 1e-9 and (nx * ox + ny * oy) / ln < dot


def min_altitude(edges: list[float], area: float) -> float:
    """A face's thinness (C1j): twice its area over its longest edge (a triangle's least altitude; a quad's width
    across its longest edge, about); 0 for a degenerate face."""
    longest = max(edges) if edges else 0.0
    if longest <= 0:
        return 0.0
    return (2.0 if len(edges) == 3 else 1.0) * area / longest


def track_face_ok(edges: list[float], area: float, nbr_dots: list[float], min_alt: float = 0.0015,
                  fold: float = 0.0) -> bool:
    """Whether a garment face can carry a tracked top vertex's panel point (C1j): neither a sliver (its least
    altitude under min_alt: its plane swings when it bends) nor folded back (the mean of its neighbours' normals
    against its own, nbr_dots, under fold: a face wound against the cloth round it)."""
    if min_altitude(edges, area) < min_alt:
        return False
    return not nbr_dots or sum(nbr_dots) / len(nbr_dots) >= fold


def near_panel_edge(x: float, y: float, z: float, z_lo: float, z_hi: float, bib_hw: float, back_y: float,
                    back_hw: float, edge: float) -> bool:
    """Whether a garment face (its centre) lies along the bib's or the back panel's side edge (C1j): between z_lo
    and z_hi, within edge of the bib's half width (front, y < 0) or of the back panel's (y > back_y; back_hw its
    half width at z), on either side of the cut; the side between them is left alone (r27: peeling there opened the
    waist at the hip)."""
    if not z_lo < z < z_hi:
        return False
    if y < 0:
        return abs(abs(x) - bib_hw) < edge
    if y > back_y:
        return abs(abs(x) - back_hw) < edge
    return False


def edge_defect(on_boundary: bool, out_dot: float, min_alt: float, area: float, fold_dot: float,
                inward: float = 0.0, thin: float = 0.001, tiny: float = 2e-6, fold: float = 0.0) -> bool:
    """Whether a garment face on a panel's open edge is a wedge, flap or sliver to peel off (C1j): only faces with
    an open edge (so peeling opens no hole inside the cloth), turned toward the body (their normal's horizontal part
    against the way out, out_dot, under inward), thinner than thin, smaller than tiny (m^2) or folded back against
    their neighbours (fold_dot, the mean of their normals against its own, under fold)."""
    if not on_boundary:
        return False
    return out_dot < inward or min_alt < thin or area < tiny or fold_dot < fold


def cleared(sides: list[float], picked: list[bool], outer: bool | None, eps: float = 1e-6) -> list[bool]:
    """Which faces a plane cut clears (C1k), by the signed distances of their centres from the plane after the cut
    (sides): of the picked faces, those on its positive side (outer True), on its negative side (False) or none
    (None). bisect_plane's own clear kills vertices, and with each every face round it, picked or not (the second
    review's major: the trousers' faces under the waist line beside the panels); this deletes only the faces meant."""
    if outer is None:
        return [False] * len(sides)
    return [bool(p) and (s > eps if outer else s < -eps) for s, p in zip(sides, picked)]


def flood(seeds: list[int], nbrs: list[list[int]], allowed: set[int]) -> set[int]:
    """The allowed faces reached from seeds through neighbours that are allowed too (C1k: the shirt Meshy baked into
    the denim peels only from an open edge inward, never as a hole inside the bib)."""
    got = {s for s in seeds if s in allowed}
    stack = list(got)
    while stack:
        f = stack.pop()
        for g in nbrs[f]:
            if g in allowed and g not in got:
                got.add(g)
                stack.append(g)
    return got


def outward_only(r_new: float, r_old: float) -> float:
    """M2i: a relaxed radius that never comes in toward the axis: the relax may push a dip out to its neighbours, but
    the cuff never closes over the skin it covered (the calf's pokes of d60 and d64)."""
    return max(r_new, r_old)


def cuff_profile(r_out: float, r_in_top: float, r_in_bot: float, z_top: float, z_bot: float,
                 r_bot: float = 0.004, folds: tuple[float, ...] = (0.0, 0.0)) -> list[tuple[float, float]]:
    """M2j: the built cuff's cross-section at one angle round the leg, a closed loop of (radius, height) points: a
    rolled top (a half round from the inner wall over to the outer), the outer wall straight down, its lower edge
    rounded by r_bot, a flat bottom in to the inner wall (narrowed to r_in_bot, the ankle's opening), its edge
    rounded too, and the inner wall back up: 10 points (M2j's d69 had 13 at 32 stations, 60,672 triangles). The leg's cut edge sits between the walls under the roll. Refuses an
    inner wall outside the outer or a cuff lower than its rounds. art #199 r12 W: folds (bulge, crease) > 0: the
    outer wall's soft roll, two more points on it, a bulge out by bulge a third of the way down and a crease in by
    crease two thirds down (12 points). r12 Z: folds (bulge, crease, bulge2): two rolls, a bulge a
    quarter of the way down, the crease in the middle, the second bulge three quarters down (13 points): the
    turn-up reads as rolled cloth, not one tall band."""
    if not (0.0 < r_in_top < r_out and 0.0 < r_in_bot < r_out):
        raise ValueError("the cuff's inner wall must lie inside its outer wall")
    rt = (r_out - r_in_top) / 2
    rb = min(r_bot, (r_out - r_in_bot) / 2)
    if z_top - z_bot < rt + rb + 1e-4:
        raise ValueError("the cuff is lower than its rounds")
    c = math.cos(math.radians(45))
    cr, cz = r_in_top + rt, z_top - rt
    pts = [(cr - rt * math.cos(math.radians(a)), cz + rt * math.sin(math.radians(a))) for a in (0, 60, 120, 180)]
    bulge, crease = folds[0], folds[1]
    bulge2 = folds[2] if len(folds) > 2 else 0.0
    za, zb = pts[-1][1], z_bot + rb
    cin = max(r_in_top + 0.001, r_out - crease)
    if len(folds) > 2:  # the two-roll shape whatever bulge2's size (a fixed point count round the leg)
        pts += [(r_out + bulge, za + (zb - za) * 0.25), (cin, za + (zb - za) * 0.5),
                (r_out + bulge2, za + (zb - za) * 0.75)]
    elif bulge > 0 or crease > 0:
        pts += [(r_out + bulge, za + (zb - za) * 0.35), (cin, za + (zb - za) * 0.7)]
    pts += [(r_out, z_bot + rb), (r_out - rb + rb * c, z_bot + rb - rb * c), (r_out - rb, z_bot)]
    pts += [(r_in_bot + rb, z_bot), (r_in_bot + rb - rb * c, z_bot + rb - rb * c), (r_in_bot, z_bot + rb)]
    return pts


def fold_wave(a: float, sgn: float = 1.0, lo: float = 0.45) -> float:
    """art #199 r12 W: the turn-up's soft roll's weight at the angle a round the leg (rad): between 0.45 and 1.0, two
    slow waves and a third, the legs mirrored by sgn, so the roll swells and eases as cloth does (no even ring, no
    lumps). r12 Z: lo the weight's floor (0.45 before): lower, the roll deepens and eases more round the leg."""
    w = 0.5 * math.sin(2 * a * sgn + 0.9) + 0.25 * math.sin(3 * a * sgn + 2.1)  # in -0.75..0.75
    return 0.5 * (1 + lo) + 0.5 * (1 - lo) * w / 0.75


def circ_smooth(xs: list[float], rounds: int = 2) -> list[float]:
    """M2j: a closed loop's values (per angle round the leg) smoothed by [1, 2, 1] rounds times."""
    n = len(xs)
    for _ in range(rounds):
        xs = [(xs[i - 1] + 2 * xs[i] + xs[(i + 1) % n]) / 4 for i in range(n)]
    return xs


def opening_dist(d: float | None) -> float:
    """A KD-tree find's distance to the nearest opening point; infinite when it found none (C1k: a tree of no
    opening points finds (None, None, None))."""
    return math.inf if d is None else d


def band_end(off: float, hit: float | None, gap: float = 0.002, floor: float = 0.0005) -> tuple[float, bool]:
    """A waistband end's offset from the body where it runs under a Meshy panel whose face is hit m out along the
    body normal (C1k): at least gap inside that face, never under floor; and whether the panel lies so near the body
    that even floor leaves the band on or outside it."""
    if hit is None:
        return off, False
    cap = hit - gap
    return max(floor, min(off, cap)), cap < floor


def point_at_z(col: list, z: float) -> tuple[float, float, float]:
    """art #199 r12 F: the point at height z on a column of points (x, y, z) ordered bottom to top, linear between
    the two rows around z; clamped to the column's ends."""
    pts = [tuple(q) for q in col]
    if z <= pts[0][2]:
        return pts[0]
    for a, b in zip(pts, pts[1:]):
        if z <= b[2]:
            f = (z - a[2]) / (b[2] - a[2]) if b[2] > a[2] else 0.0
            return tuple(a[i] + f * (b[i] - a[i]) for i in range(3))
    return pts[-1]


def band_widen(xs: list[float], nxs: list[float], half_w: float, iters: int = 40) -> list[float]:
    """art #199 r12 F: one side's waistband row (x of its points and the x share of their outward normals, m) made
    at least half_w wide in front view: each point moves out in x by t * |x| * |nx|, one t for the row, found by
    bisection so the row's widest point reaches half_w. The side-facing points (|nx| near 1) take it, the front- and
    back-facing ones (|nx| near 0: under the bib's and back panel's edges) barely move, so the band's sides run
    straight down from the bib as the concept's do instead of following her waist in. A row already that wide, or
    an empty one, stays. Returns the new |x| per point."""
    xs = [abs(x) for x in xs]
    if not xs or max(xs) >= half_w:
        return xs

    def widest(t: float) -> float:
        return max(x * (1 + t * abs(n)) for x, n in zip(xs, nxs))
    lo, hi = 0.0, 1.0
    while widest(hi) < half_w and hi < 1e3:
        hi *= 2
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if widest(mid) < half_w else (lo, mid)
    return [x * (1 + hi * abs(n)) for x, n in zip(xs, nxs)]


def band_bridge(xs: list[float], rs: list[float], reach: float) -> list[float]:
    """art #199 r12 P: one waistband row's points near the centre line (|x| under reach, m) lifted out over the
    body's groove there (the spine's valley at the back: the band's two halves ended 13 mm in at x = 0, a vertical
    pleat with a pinched lower edge). rs: each point's distance from the waist's axis; the points at reach..2 reach
    fit r = c0 + c2 x^2 (least squares; the row's cross-section, symmetric about the centre line), and a point
    inside reach takes max(r, the fit): only out, never in. Fewer than two points to fit, or reach 0: unchanged."""
    if reach <= 0:
        return list(rs)
    fit = [(x * x, r) for x, r in zip(xs, rs) if reach <= abs(x) <= 2 * reach]
    if len(fit) < 2:
        return list(rs)
    n = len(fit)
    su, sr = sum(u for u, _ in fit), sum(r for _, r in fit)
    suu, sur = sum(u * u for u, _ in fit), sum(u * r for u, r in fit)
    det = n * suu - su * su
    if abs(det) < 1e-18:
        c0, c2 = sr / n, 0.0
    else:
        c2 = (n * sur - su * sr) / det
        c0 = (sr - c2 * su) / n
    return [max(r, c0 + c2 * x * x) if abs(x) < reach else r for x, r in zip(xs, rs)]


def band_lows(lows: list[float], spec: str) -> list[float]:
    """art #199 r12 Q (--band-low-smooth rounds,reach): one band half's lower-edge offsets (m, per station from the
    front's centre round to the back's) made smooth. Each is first the most within `reach` stations either side (an
    envelope: smoothing alone sank the edge into the trousers' bumps), then `rounds` rounds of open Laplacian
    smoothing, its ends kept (clothes_strap.smooth_open). p5's 3 rounds and no envelope left the lower edge wavy
    with the trousers' wrinkles under it, station to station."""
    import clothes_strap as S
    rounds, reach = (int(float(x)) for x in spec.split(","))
    v = list(lows)
    if reach > 0:
        v = [max(v[max(0, i - reach):i + reach + 1]) for i in range(len(v))]
    return S.smooth_open(v, rounds)


def shirt_texel(r: float, g: float, b: float, lum: float = 0.55, sat: float = 0.3) -> bool:
    """Whether a garment texel (stored sRGB) is the shirt Meshy baked into the denim (C1j: the white wedges at the
    panels' edges): light (luminance over lum) and grey (saturation under sat), not denim, not orange stitching."""
    hi, lo = max(r, g, b), min(r, g, b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > lum and hi > 0 and (hi - lo) / hi < sat



def face_samples(centre, corners) -> list[tuple[float, float]]:
    """M2g: points over a face's UVs for the baked-shirt test: its centre, and per corner the points 0.35 and 0.7 of
    the way to it and 0.7 of the way to the next edge's middle (10 for a triangle, 13 for a quad), so a striped face
    (a white stripe among dark ones) is not missed by a sample falling on the dark."""
    cx, cy = float(centre[0]), float(centre[1])
    pts = [(cx, cy)]
    n = len(corners)
    for i, c in enumerate(corners):
        d = corners[(i + 1) % n]
        mx, my = (float(c[0]) + float(d[0])) / 2, (float(c[1]) + float(d[1])) / 2
        for t, (tx, ty) in ((0.35, c), (0.7, c), (0.7, (mx, my))):
            pts.append((cx + t * (float(tx) - cx), cy + t * (float(ty) - cy)))
    return pts


def cut_ramp(z: float, cut: float, soft: float) -> float:
    """M2g: the turn-up's tint weight at a height: 1 under cut - soft/2, 0 over cut + soft/2, linear between (a 2 mm
    blend keeps the light cuff's top from stair-stepping in texels)."""
    return min(1.0, max(0.0, (cut - z) / max(soft, 1e-9) + 0.5))


def relax_weight(z: float, z_top: float, fade: float) -> float:
    """M2h: the turn-up relax's share at a height: 1 up to z_top - fade, easing (smoothstep) to 0 at z_top and over (the
    trouser leg above the turn-up keeps its shape)."""
    if z >= z_top:
        return 0.0
    t = min(1.0, (z_top - z) / max(fade, 1e-9))
    return t * t * (3 - 2 * t)


def loop_nbrs(edges: list[tuple[int, int]], ids: set[int]) -> dict[int, list[int]]:
    """M2h: each vertex of ids with its neighbours along the given (open) edges that are also in ids: the hem loop's
    own neighbours, so its relax runs along the loop and not up the leg."""
    out: dict[int, list[int]] = {i: [] for i in ids}
    for a, b in edges:
        if a in ids and b in ids:
            out[a].append(b)
            out[b].append(a)
    return out


# E1b: the planes' defaults (clothes_dress's flags) were set on the old body A, whose bones these are (A11 keeps them)
REF_CHEST_Z, REF_NECK_Z = 1.028, 1.339
REF_UPPER_ARM = (0.152, 0.065, 1.277)
REF_NECK_Y = 0.041


def body_planes(chest_z: float, neck_z: float, neck_y: float, upper_arm: tuple[float, float, float], hand_x: float,
                cuff_back: float = 0.035, waist: float = 1.0, bib: tuple[float, float] = (0.105, 1.166),
                back: tuple[float, float, float, float] = (0.03, 1.12, 0.12, 0.03),
                neck: tuple[float, float, float, float] = (-0.06, 1.335, 0.09, 1.365), seam_x: float = 0.165,
                arm_z: float = 1.18, waist_z: float | None = None) -> dict:
    """The top's and the garment's cut planes from a body's own bones (E1b, art #196): heights mapped linearly from
    the reference torso (Chest to Neck) to this body's, the sleeves' seam moved with the upper arm's root, the arms'
    axis through the upper arm's head, and the cuffs cuff_back m in from the hand bone's head (the wrist), so the
    sleeve never reaches the hand or the thumb's root. The reference body gets the defaults back but the cuff.
    waist_z (M2c): the waist plane at this height instead (a garment whose own band sits lower than the bones' waist,
    the m2 dungarees on B13: their band's edge, so no shirt texels stay over it)."""
    if neck_z <= chest_z:
        raise ValueError(f"neck {neck_z} not above chest {chest_z}")
    k = (neck_z - chest_z) / (REF_NECK_Z - REF_CHEST_Z)
    zm = lambda z: chest_z + (z - REF_CHEST_Z) * k
    dy = neck_y - REF_NECK_Y
    return {"cuff_x": hand_x - cuff_back, "seam_x": seam_x + upper_arm[0] - REF_UPPER_ARM[0], "arm_z": zm(arm_z),
            "arm_axis": (upper_arm[1], upper_arm[2]), "waist": zm(waist) if waist_z is None else waist_z,
            "bib": (bib[0], zm(bib[1])),
            "back": (back[0], zm(back[1]), back[2], back[3]),
            "neck": (neck[0] + dy, zm(neck[1]), neck[2] + dy, zm(neck[3])), "z_scale": k}


def mirror_tile(i: int, n: int) -> tuple[int, bool]:
    """E1h: texel i of a strip that repeats an n-texel source mirrored every other time (no seam where two copies
    meet): the source texel and whether this copy is mirrored."""
    k, r = divmod(i, n)
    return (n - 1 - r, True) if k % 2 else (r, False)


def cyl_coords(x: float, y: float, z: float, axis_y: float, a_ref: float, radius: float) -> tuple[float, float]:
    """E1h: a point's place on a vertical cylinder round the body's axis (x = 0, y = axis_y; the front at -y): the arc
    length (m) at `radius` from the angle a_ref (wrapped to within half a turn of it), and the height."""
    a = math.atan2(x, -(y - axis_y)) - a_ref
    a = (a + math.pi) % (2 * math.pi) - math.pi
    return radius * a, z



def seam_unwrap(ss: list[float], radius: float) -> list[float]:
    """M2l: one face's arc lengths on a cylinder (cyl_coords, within half a turn of a_ref): a face across the seam
    (its arc lengths over half a turn apart) gets a full turn added to its negative ones, so it stays one narrow face
    in UV instead of a band across the whole window."""
    if max(ss) - min(ss) <= math.pi * radius:
        return list(ss)
    return [s + 2 * math.pi * radius if s < 0 else s for s in ss]


def in_box(x: float, y: float, z: float, box: tuple[float, float, float, float, float, float]) -> bool:
    """E1h: a point inside a box (x0, x1, y0, y1, z0, z1), mirrored in x (the box is given for |x|)."""
    x0, x1, y0, y1, z0, z1 = box
    return x0 <= abs(x) <= x1 and y0 <= y <= y1 and z0 <= z <= z1


def front_hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The taut line a stiff panel takes over a side profile (E1i, her flat bib): pts are (z, y) with the front at
    the smaller y; the result is the profile's front hull, (z, y) from the lowest z to the highest, every point of
    pts on it or behind it (y no smaller than the hull's at its z)."""
    hull: list[tuple[float, float]] = []
    for z, y in sorted(pts):
        if hull and abs(z - hull[-1][0]) < 1e-12:
            continue  # sorted by (z, y): the first point at a height already has its smallest y
        while len(hull) >= 2:
            (z1, y1), (z2, y2) = hull[-2], hull[-1]
            if (y2 - y1) * (z - z1) >= (y - y1) * (z2 - z1):  # hull[-1] on or behind the chord: not taut
                hull.pop()
            else:
                break
        hull.append((z, y))
    return hull


def hull_at(hull: list[tuple[float, float]], z: float) -> float:
    """The hull's y at z, linear between its points, clamped to its ends."""
    if z <= hull[0][0]:
        return hull[0][1]
    for (z1, y1), (z2, y2) in zip(hull, hull[1:]):
        if z <= z2:
            return y1 + (y2 - y1) * (z - z1) / (z2 - z1)
    return hull[-1][1]


def ease(z: float, z0: float, span: float) -> float:
    """0 at z0 and below, 1 from z0 + span on, smoothstep between (E1i: the flat bib eased in over the waist)."""
    if span <= 0:
        return 1.0 if z > z0 else 0.0
    t = min(1.0, max(0.0, (z - z0) / span))
    return t * t * (3 - 2 * t)


def chain_row(z: float, knots: list[tuple[float, str]]) -> dict[str, float]:
    """A stiff panel's weights by height alone (E1i2, her flat bib): knots are (height, bone) up the spine (each bone's
    mid height in the bind pose, e.g. Hips, Spine, Chest, UpperChest); at z the two knots round it share the weight,
    smoothstep between them, so the panel bends only where the spine does and the same across its width. Below the
    lowest knot all goes to its bone, above the highest to its."""
    ks = sorted(knots)
    if not ks:
        return {}
    if z <= ks[0][0]:
        return {ks[0][1]: 1.0}
    for (z1, b1), (z2, b2) in zip(ks, ks[1:]):
        if z <= z2:
            t = ease(z, z1, z2 - z1)
            row: dict[str, float] = {}
            for b, w in ((b1, 1.0 - t), (b2, t)):
                if w > 1e-6:
                    row[b] = row.get(b, 0.0) + w
            return row
    return {ks[-1][1]: 1.0}


def panel_fit(nbrs: list[tuple[float, float, float]]) -> float:
    """M2d, the flat back panel: a panel point's smoothed depth from its neighbours (dx, dz, y), dx and dz their
    offsets from it: the least-squares y = a + b dx + c dx^2 + d dz, so a's the depth with the panel's round across
    and its slope up kept, and a fold narrower than the window gone. Too few or degenerate neighbours: their mean."""
    if not nbrs:
        raise ValueError("no neighbours")
    mean = sum(y for _x, _z, y in nbrs) / len(nbrs)
    if len(nbrs) < 6:
        return mean
    m = [[0.0] * 5 for _ in range(4)]
    for dx, dz, y in nbrs:
        r = (1.0, dx, dx * dx, dz)
        for i in range(4):
            for j in range(4):
                m[i][j] += r[i] * r[j]
            m[i][4] += r[i] * y
    for c in range(4):  # Gaussian elimination with partial pivoting
        piv = max(range(c, 4), key=lambda i: abs(m[i][c]))
        if abs(m[piv][c]) < 1e-14:
            return mean
        m[c], m[piv] = m[piv], m[c]
        for i in range(c + 1, 4):
            f = m[i][c] / m[c][c]
            for j in range(c, 5):
                m[i][j] -= f * m[c][j]
    sol = [0.0] * 4
    for i in range(3, -1, -1):
        sol[i] = (m[i][4] - sum(m[i][j] * sol[j] for j in range(i + 1, 4))) / m[i][i]
    return sol[0]


def join_rows(hits: list[float | None], along: list[float], blend: float) -> list[tuple[float, int | None]]:
    """M2e: the straps' back ends glued onto the back panel. hits: per strap row (front to back) the move along its
    normal that lays it on the panel (None: no panel under it); along: the rows' arc lengths. Returns per row
    (share, source row): a row over the panel takes its own move fully (share 1, itself); a row in front of the
    glued run takes the run's first row's move and weights eased out over blend m along the strap (smoothstep); the
    rest none (0, None). Only the run joined to the back end counts (a stray hit up the strap does not)."""
    n = len(hits)
    first = n
    while first > 0 and hits[first - 1] is not None:
        first -= 1
    out: list[tuple[float, int | None]] = [(0.0, None)] * n
    if first == n:
        return out
    for i in range(first, n):
        out[i] = (1.0, i)
    for i in range(first - 1, -1, -1):
        d = along[first] - along[i]
        if blend <= 0 or d >= blend:
            break
        t = d / blend
        out[i] = (1.0 - t * t * (3 - 2 * t), first)
    return out


def back_bib_grid(z0: float, z_c: float, z_v: float, hw_b: float, hw_t: float, x_v: float, border: float,
                  cols: int = 14, rows: int = 14, border_top: float = 0.0) -> dict:
    """M2f, her back bib (the turnaround's back view): the panel's grid in the back view (x, z), row-major from the
    bottom. Its outline: the sides straight from half width hw_b at z0 to hw_t at the top corners' height z_c, the
    top flat at z_c out from |x| = x_v and a V down to z_v at x = 0 between. cols (even, so a column runs up the V's
    tip) interior divisions across inside a border of width border along each side, rows divisions up to border
    under the top edge, then the top edge itself. Per vertex: x, z, whether it is on the outline's sides or top (the
    lip), and per face whether it is in the side or top border (the stitched edge) with each corner's (across,
    along): across 0 at the outline growing inward to border, along in metres up a side or across the top.

    art #199, the cross-back: with border_top > 0 the top is a peak instead (z_v over z_c: a Λ from the top corners
    up to z_v at x = 0, rising from |x| = x_v inward), its top border border_top wide across the slope (the straps'
    lower legs, crossing over the peak), its along the distance along the slope."""
    peak = border_top > 0
    ok_top = (z0 < z_c < z_v) if peak else (z0 < z_v <= z_c)
    if cols % 2 or cols < 2 or rows < 1 or not ok_top or border <= 0 or not (0 < x_v <= hw_t):
        raise ValueError("bad back bib")
    slope = math.hypot(x_v, z_v - z_c) / x_v  # the top edge's length per metre across (1 when flat)
    bt = border_top * slope if peak else border  # the top border's height: its width across the slope

    def hw(z):
        return hw_b + (hw_t - hw_b) * (z - z0) / (z_c - z0)

    def top(x):
        return z_v + (z_c - z_v) * min(1.0, abs(x) / x_v)

    gs = [-1.0 - 1.0 / cols] + [-1.0 + 2.0 * k / cols for k in range(cols + 1)] + [1.0 + 1.0 / cols]
    nc, nr = len(gs), rows + 2
    pts, edge = [], []
    for r in range(nr):
        for g in gs:
            side = abs(g) > 1.0
            gi = max(-1.0, min(1.0, g))
            x_top = math.copysign(hw(z_c), g) if side else (hw(z_c) - border) * gi
            zt = top(x_top)
            z = zt if r == nr - 1 else z0 + (zt - bt - z0) * r / rows
            x = math.copysign(hw(z), g) if side else (hw(z) - border) * gi
            pts.append((x, z))
            edge.append(side or r == nr - 1)
    faces, kind, uvs = [], [], []
    for r in range(nr - 1):
        for c in range(nc - 1):
            q = [r * nc + c, r * nc + c + 1, (r + 1) * nc + c + 1, (r + 1) * nc + c]
            faces.append(q)
            if c == 0 or c == nc - 2:
                kind.append("side")
                uvs.append([(border if abs(gs[k % nc]) <= 1.0 else 0.0, pts[k][1] - z0) for k in q])
            elif r == nr - 2:
                kind.append("top")
                if peak:
                    uvs.append([(0.0 if k // nc == nr - 1 else border_top,
                                 math.copysign(min(abs(pts[k][0]), x_v) * slope + max(0.0, abs(pts[k][0]) - x_v),
                                               pts[k][0])) for k in q])
                else:
                    uvs.append([(0.0 if k // nc == nr - 1 else border, pts[k][0]) for k in q])
            else:
                kind.append("inner")
                uvs.append(None)
    return {"points": pts, "edge": edge, "rows": nr, "cols": nc, "faces": faces, "kind": kind, "border_uv": uvs}


def slot_names(pieces: dict[str, list[str]], slots: dict[str, str]) -> dict[str, str]:
    """art #199: the dressed build's material slots by name, so a player colour can tint each apart. pieces: per cloth
    object its materials' names; slots: per object name its slot (`garment` -> `trousers`, ...) and `hardware` -> the
    slot of the buckles' and buttons' metal (every material named buckle_*, merged into one). Returns old -> new
    material names; refuses (ValueError) a piece with more than one cloth material, a piece with no slot, or two cloth
    materials to one name."""
    out: dict[str, str] = {}
    for obj, mats in pieces.items():
        if obj not in slots:
            raise ValueError(f"no slot for the cloth piece {obj}")
        metal = [m for m in mats if m.startswith("buckle_")]
        cloth = [m for m in mats if m not in metal]
        if len(cloth) > 1:
            raise ValueError(f"{obj} has {len(cloth)} cloth materials {cloth}: one slot each piece")
        if metal and "hardware" not in slots:
            raise ValueError(f"{obj} has the metal {metal} and no hardware slot")
        for m in cloth:
            out[m] = slots[obj]
        for m in metal:
            out[m] = slots["hardware"]
    hw = slots.get("hardware")
    news = [n for n in out.values() if n != hw]  # several metals (buckle_bronze.001) merge into one hardware slot
    dup = sorted({n for n in news if news.count(n) > 1})
    if dup:
        raise ValueError(f"two materials to one slot: {dup}")
    return out


def widen_factor(z: float, knots: list[tuple[float, float]]) -> float:
    """art #199: a garment part's width factor at height z, piecewise linear through knots (z, factor) sorted by z,
    held at the ends (the bib's or the legs' widening to the spec's sizes)."""
    ks = sorted(knots)
    if not ks:
        return 1.0
    if z <= ks[0][0]:
        return ks[0][1]
    for (za, fa), (zb, fb) in zip(ks, ks[1:]):
        if z <= zb:
            return fa + (fb - fa) * (z - za) / (zb - za) if zb > za else fb
    return ks[-1][1]


def widen_point(p: tuple[float, float], axis: tuple[float, float], f: float) -> tuple[float, float]:
    """A point (x, y) moved f times its distance from axis (x, y) (f > 1 widens)."""
    return (axis[0] + (p[0] - axis[0]) * f, axis[1] + (p[1] - axis[1]) * f)


def fill_row_misses(ys: list, cols: int, default: float) -> list[float]:
    """art #199: a back bib grid's body depths (row-major, None where the ray missed the body): a miss takes its row's
    nearest hit (the panel goes on straight past a narrow body's sides; the M8's waist is 18 cm under a 23 cm panel),
    default when the row has none. The old fill, the whole panel's deepest hit, stood the M8's waist rows 13 cm off."""
    out = []
    for r in range(0, len(ys), cols):
        row = ys[r:r + cols]
        hits = [(c, y) for c, y in enumerate(row) if y is not None]
        for c, y in enumerate(row):
            out.append(y if y is not None else (min(hits, key=lambda h: abs(h[0] - c))[1] if hits else default))
    return out


def panel_depth(side: int, y: float) -> float:
    """art #199 r3: a built panel's depth outward from the body, front (side -1, -y) or back (side +1, +y)."""
    return side * y


def v_seam_end(z_bot: float, z_side: float, hw: float, z_inner: float, inner_slope: float) -> float:
    """art #199 r3, the cross-back's diamond patch: the |x| where its lower edge, a straight line up from the bottom
    point (0, z_bot) toward its side corner (hw, z_side), meets the straps' lower legs' inner edge, the line down from
    (0, z_inner) with inner_slope metres of height per metre across; hw when they do not meet before the corner."""
    if hw <= 0 or z_side <= z_bot:
        raise ValueError("bad diamond patch")
    k = (z_side - z_bot) / hw
    if z_inner <= z_bot:
        return 0.0
    x = (z_inner - z_bot) / (k + inner_slope)
    return min(hw, x)


def cross_weight(x: float, inner: float, ramp: float) -> float:
    """art #199 r3: the share of the upper strap's extra lift where the two back straps cross: 1 within |x| inner of
    the centre line, falling to 0 over ramp beyond it (smooth), so the strap over lies clear of the strap under,
    lips and all, and nowhere else stands off more."""
    a = abs(x)
    if a <= inner:
        return 1.0
    if ramp <= 0 or a >= inner + ramp:
        return 0.0
    t = (a - inner) / ramp
    return 1.0 - t * t * (3 - 2 * t)


def v_seam_path(z_bot: float, z_side: float, hw: float, x_end: float, width: float,
                n: int = 6) -> list[tuple[float, float]]:
    """art #199: the back patch's stitched lower V in the panel's (x, z) view, from x_end left down to its bottom
    point (0, z_bot) and up to x_end right along the patch's edges (rising (z_side - z_bot) / hw per m), 2n + 1
    points; [] when its arms are shorter than two strip widths: r12a6's M8 patch, its arms 6.8 mm under a 6 mm
    strip, folded into a dark mark at the tip under the straps' legs, which reach its tip anyway."""
    if x_end < 2 * width:
        return []
    k = (z_side - z_bot) / hw
    return [(x, z_bot + k * abs(x)) for x in (-x_end + x_end * i / n for i in range(2 * n + 1))]


def strip_grid(path: list[tuple[float, float]], width: float, n_across: int = 3) -> dict:
    """art #199 r3: a narrow stitched strip in a panel's (x, z) plane along a polyline (the diamond patch's seam):
    per path point n_across points across, row-major along the path; quads between them; each corner's (across,
    along) for the stitched patch (across from 1e-4 at one edge to width, along the distance on the path)."""
    if len(path) < 2 or n_across < 2 or width <= 0:
        raise ValueError("bad strip")
    pts, uvs, along = [], [], 0.0
    def seg_n(i: int) -> tuple[float, float]:
        (ax, az), (bx, bz) = path[i], path[i + 1]
        ln = math.hypot(bx - ax, bz - az)
        return -(bz - az) / ln, (bx - ax) / ln

    for i, (x, z) in enumerate(path):
        # r12 A5: a mitred offset (each side line keeps its distance from both segments at a corner): offset along the
        # plain central difference's normal, the V's bottom point's across stood half a width up and down while the
        # arms' inner lines met higher, so the tip's quads folded over (the dark notch under the back patch's V)
        n0, n1 = seg_n(max(0, i - 1)), seg_n(min(len(path) - 2, i))
        mx, mz = n0[0] + n1[0], n0[1] + n1[1]
        ml = math.hypot(mx, mz)
        if ml < 1e-9:
            raise ValueError("bad strip: the path turns back on itself")
        nx, nz = mx / ml, mz / ml
        scale = 1.0 / max(0.25, nx * n1[0] + nz * n1[1])
        nx, nz = nx * scale, nz * scale
        if i:
            along += math.hypot(x - path[i - 1][0], z - path[i - 1][1])
        for k in range(n_across):
            s = -width / 2 + width * k / (n_across - 1)
            pts.append((x + nx * s, z + nz * s))
            uvs.append((max(1e-4, width * k / (n_across - 1)), along))
    # a short V (the M8's back patch: 6.8 mm arms under a 10 mm strip) offsets its inner side past the corner, the
    # arms' inner lines crossing: a point beyond a corner's bisector goes back onto its own side line, near the mitre
    n_p = len(path)
    for i in range(1, n_p - 1):
        (ax, az), (cx, cz), (bx, bz) = path[i - 1], path[i], path[i + 1]
        l0, l1 = math.hypot(cx - ax, cz - az), math.hypot(bx - cx, bz - cz)
        tx, tz = (cx - ax) / l0 + (bx - cx) / l1, (cz - az) / l0 + (bz - cz) / l1
        if abs(((cx - ax) * (bz - cz) - (cz - az) * (bx - cx)) / (l0 * l1)) < 1e-3 or math.hypot(tx, tz) < 1e-9:
            continue  # straight on: nothing to cross
        for k in range(n_across):
            mx, mz = pts[i * n_across + k]
            for sj in (-1, 1):
                past = [j for j in range(n_p) if (j - i) * sj > 0
                        and sj * ((pts[j * n_across + k][0] - cx) * tx + (pts[j * n_across + k][1] - cz) * tz) < 0]
                if not past:
                    continue
                m = max(abs(j - i) for j in past)  # rows i+sj .. i+sj*m spread evenly from the mitre to the next row
                u = i + sj * (m + 1)
                ux, uz = pts[u * n_across + k] if 0 <= u < n_p else (mx + (path[i + sj * m][0] - cx),
                                                                      mz + (path[i + sj * m][1] - cz))
                for d in range(1, m + 1):
                    f = d / (m + 1)
                    pts[(i + sj * d) * n_across + k] = (mx + f * (ux - mx), mz + f * (uz - mz))
    faces = []
    for i in range(len(path) - 1):
        for k in range(n_across - 1):
            r0, r1 = i * n_across, (i + 1) * n_across
            faces.append([r0 + k, r0 + k + 1, r1 + k + 1, r1 + k])
    return {"points": pts, "faces": faces, "border_uv": uvs, "cols": n_across, "rows": len(path)}


def smooth_dirs(dirs: list[tuple[float, float, float]], nbrs: list[list[int]], rounds: int,
                own: float = 0.5) -> list[tuple[float, float, float]]:
    """art #199 r11: unit directions each averaged with its neighbours' mean (its own share `own`) `rounds` times and
    normalised: the body-top's offset directions, so a crease's two sides (the armpit) do not fan apart or cross."""
    cur = [tuple(d) for d in dirs]
    for _ in range(rounds):
        nxt = []
        for i, d in enumerate(cur):
            ns = nbrs[i]
            if not ns:
                nxt.append(d)
                continue
            m = [sum(cur[j][k] for j in ns) / len(ns) for k in range(3)]
            v = [own * d[k] + (1 - own) * m[k] for k in range(3)]
            ln = math.sqrt(sum(x * x for x in v))
            nxt.append(tuple(x / ln for x in v) if ln > 1e-12 else d)
        cur = nxt
    return cur


def relax_points(pts: list[tuple[float, float, float]], nbrs: list[list[int]], fixed: set[int], rounds: int,
                 k: float) -> list[tuple[float, float, float]]:
    """art #199 r11: a light Laplacian relax: each free point moves k of the way to its neighbours' mean, `rounds`
    times; the fixed ones (the openings' rims) stay."""
    cur = [tuple(p) for p in pts]
    for _ in range(rounds):
        nxt = list(cur)
        for i, p in enumerate(cur):
            if i in fixed or not nbrs[i]:
                continue
            ns = nbrs[i]
            m = [sum(cur[j][c] for j in ns) / len(ns) for c in range(3)]
            nxt[i] = tuple(p[c] + k * (m[c] - p[c]) for c in range(3))
        cur = nxt
    return cur


def under_top(src_dist: float, rim_dist: float, tol: float, margin: float) -> bool:
    """art #199 r11: whether a body vertex lies under the body-top: the top was made of the body's own faces, so a
    vertex of its region has a top source within tol, and it lies at least margin from the top's openings (the skin
    goes on under the collar's, cuffs' and hem's edge)."""
    return src_dist <= tol and rim_dist >= margin


def rib_weight(d: float, width: float, ramp: float) -> float:
    """art #199 r12 Q: how much of the collar rib's raise a top vertex takes at distance d (m) from the collar's rim:
    1 within width - ramp, 0 from width, linear between; width 0: none."""
    if width <= 0 or d >= width:
        return 0.0
    ramp = min(ramp, width)
    return 1.0 if ramp <= 0 or d <= width - ramp else (width - d) / ramp


# art #199 r12 X: the bands' own patches in the top's stripe image (v ranges no stripe face uses): the collar's rib in
# the white above the torso's first stripe (the torso's v starts at 0.06), the cuffs' in the rows over the sleeves'
# shoulder end (a sleeve's v runs from 0.01 at the cuff to about 0.6 at the seam)
COLLAR_V = (0.010, 0.050)
CUFF_V = (0.880, 0.960)


def band_weight(side: float, width: float, ramp: float) -> float:
    """art #199 r12 X: how much of a band's raise a top vertex takes by its signed distance `side` (m) from the band's
    rim plane (0 at the rim, negative into the garment): 1 within the band (side >= -width), falling linearly to 0
    over `ramp` under its edge; width 0: none."""
    if width <= 0:
        return 0.0
    if side >= -width:
        return 1.0
    if ramp <= 0:
        return 0.0
    return max(0.0, 1.0 - (-width - side) / ramp)


def band_v(side: float, width: float, v_lo: float, v_hi: float) -> float:
    """art #199 r12 X: a band face's v in its patch: v_lo at the rim (side 0), v_hi at the band's edge (side -width),
    clamped (the lip inside the rim takes v_lo)."""
    t = min(1.0, max(0.0, -side / width)) if width > 0 else 0.0
    return v_lo + (v_hi - v_lo) * t



def band_face(ids: list[int], ds: list[float], widths: dict[int, float], inner: float = 0.8
              ) -> tuple[int, list[float]] | None:
    """art #199 r12 AB: which band patch a top face takes, from its vertices' band ids (0: none) and distances from
    the rim (m), the bands' widths by id: (band, distances) or None (it keeps the stripes). A face inside one band
    takes it (r12 X). A face of one band and none, with a vertex deeper in the band than `inner` of its width,
    straddles the band's edge, which the cut left unsplit (a pentagon with three vertices on the line;
    `connect_verts` joins only two): its outer vertices take the edge's distance, so the patch reaches a few mm past
    the edge instead of a stripe's white showing inside the band. A face outside the band touches its edge only with
    vertices on the line (at the width) and keeps the stripes."""
    named = {i for i in ids if i}
    if len(named) != 1:
        return None
    k = next(iter(named))
    inside = [d for i, d in zip(ids, ds) if i]
    if any(d < 0 for d in inside):
        return None
    if len(inside) == len(ids):
        return k, list(ds)
    w = widths[k]
    if min(inside) >= inner * w:
        return None
    return k, [d if i else w for i, d in zip(ids, ds)]


def navy_start(d: float, period: float, duty: float) -> float:
    """art #199 r12 X: the first navy row's start at or after d (m from the stripes' edge; stripe_cover's phase: each
    period white for period * (1 - duty), then navy)."""
    white = period * (1 - duty)
    k = math.floor((d - white) / period)
    s = k * period + white
    return s if s >= d - 1e-9 else s + period


def rib_shade(col: int, period_px: float, amp: float) -> float:
    """art #199 r12 X: the knit rib's shade at an image column: 1 on a rib's crest, 1 - amp in its groove."""
    if period_px <= 0 or amp <= 0:
        return 1.0
    return 1.0 - amp * (0.5 - 0.5 * math.cos(2 * math.pi * col / period_px))


def lip_depth(offset: float, clear: float) -> float:
    """art #199 r11: how far a rim vertex's lip reaches in toward the body: down to `clear` over the skin (never
    outward)."""
    return max(0.0, offset - clear)


def upper_hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """art #199 r12 Y: the upper hull of (t, r) points (t along the arm, r the sleeve's radius): the string pulled
    taut over the profile's bulges, sorted by t (one point per t: the largest r)."""
    best: dict[float, float] = {}
    for t, r in pts:
        best[t] = max(r, best.get(t, r))
    hull: list[tuple[float, float]] = []
    for p in sorted(best.items()):
        while len(hull) >= 2:
            (t0, r0), (t1, r1) = hull[-2], hull[-1]
            if (t1 - t0) * (p[1] - r0) - (r1 - r0) * (p[0] - t0) >= 0:  # hull[-1] on or under the chord: drop it
                hull.pop()
            else:
                break
        hull.append(p)
    return hull


def hull_at(hull: list[tuple[float, float]], t: float) -> float:
    """The hull's r at t (linear between its points; its end values outside); an empty hull 0."""
    if not hull:
        return 0.0
    if t <= hull[0][0]:
        return hull[0][1]
    for (t0, r0), (t1, r1) in zip(hull, hull[1:]):
        if t <= t1:
            return r0 + (r1 - r0) * (t - t0) / (t1 - t0) if t1 > t0 else max(r0, r1)
    return hull[-1][1]


def zone_weight(d: float, half: float, ramp: float) -> float:
    """1 within |d| <= half of a zone's centre, falling linearly to 0 over `ramp` beyond it."""
    a = abs(d)
    if a <= half:
        return 1.0
    if ramp <= 0:
        return 0.0
    return max(0.0, 1.0 - (a - half) / ramp)


def fill_step(r: float, r_hull: float, k: float, cap: float, w: float) -> float:
    """art #199 r12 Y: how far (m) a sleeve vertex at radius r moves out toward the hull's r_hull: the share k of the
    hollow, at most cap, times the zone weight w; never inward."""
    return w * min(cap, k * max(0.0, r_hull - r))


def tab_half(a: float, half: float, rad: float) -> float:
    """art #199 r12 Y: a strap's half width at distance `a` (m) from its front end with the end's corners rounded by
    `rad` (clamped to half): half - rad + sqrt(rad^2 - (rad - a)^2) within rad of the end, half beyond (rad 0: square)."""
    rad = min(rad, half)
    if rad <= 0 or a >= rad:
        return half
    a = max(0.0, a)
    return half - rad + math.sqrt(max(0.0, rad * rad - (rad - a) ** 2))
