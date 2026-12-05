"""The stiff parts' skin weights, the plain maths (art #199, r6).

The dungarees' bib, back panel and waistband took the body's per-vertex weights and moved like skin in motion (r5's
Gate 2: the bib bent 45-57 mm and stretched 20-35 % in Jog, Strafe, Crouch and Jump). Here each stiff part takes one
weight set for all its vertices, so it moves as a plate (one blend of bones is one affine motion: no fold, almost no
stretch), and the joins between the plates ramp from one set to the next where the gate measures neither part:

- band: the waistband, its side buttons and the legs' top tucked under it (ramped in below `legs` z0..z1);
- bib / back: the front bib with its pocket and buckles, the back panel with its patch; under the band's top
  (`hinge` z0) they take the band's set, ramping to their own over hinge z0..z1 (the seam's fold);
- straps: their ends on the bib and the back panel (z under `strap_end`) take that plate's set, ramping to `peak`
  over the shoulder (at `strap_top`), so a strap stretches along its length only by its ramp; `peak=own` ramps
  to the strap's own (the body's) weights instead, so the strap's top keeps riding the neck and shoulders;
  `strap_smooth=N` (optional) then smooths the straps' weights along their mesh N rounds between their plate ends and strap_top
  (both pinned: the crest keeps the body's weights, the neck poked through a smoothed one, r6):
  the body's weights change fast over the shoulder, and a strap riding them stretched 9-26 % in places;
  `neck=x0,x1,z0` (optional, r7): over z0 the straps' vertices nearer the centre than x0 keep the body's weights,
  fading to the plan's by x1 (the neck's base pokes through a crest that rides the plates alone).

A set is written "Chest:0.6+UpperChest:0.25+Spine:0.15"; "@Shoulder" names the vertex's side's bone (LeftShoulder
for x > 0, the M8's left). Plain Python: the Blender side is clothes_denim.stiff_weights.
"""
from __future__ import annotations

import math


POCKET_AREA = 0.035  # m2: a front island under this is the bib pocket whatever its top (the M8's bib 0.05-0.06)


def island_part(k: int, lo, hi, area: float) -> str:
    """A dressed build's garment island's part by its place (clothes_denim.classify): k its index (0: the legs),
    lo/hi its bounds (x, y, z; m, -y the front), area in m2. art #199 r12: the bib pocket, re-read on the concept, rises
    over 1.2 m; it is told from the bib by its area. r12 AB: a side close (clothes_top.side_close) is told by its place,
    on one flank (all of it one side of x = 0, past 7 cm), across y = 0, from under the band's top to under 1.22 m (under the arm)."""
    if k == 0:
        return "legs"
    if hi[2] < 0.3:
        return "cuff"
    if lo[2] > 1.035 and 1.06 < hi[2] < 1.22 and lo[0] * hi[0] > 0 and min(abs(lo[0]), abs(hi[0])) > 0.07 \
            and lo[1] < 0.0 < hi[1]:  # r12 AB: a side close, the small panel bridging the bibs round a flank
        return "side"
    if area < 0.003:
        return "patch"
    if lo[2] > 1.15:
        return "strap"
    if hi[2] < 1.07 and lo[2] < 0.98 and lo[1] > 0.0:  # r12 G: a seat pocket (the band's strips start at ~1.01)
        return "seat_pocket"
    if hi[2] < 1.07:
        return "band"
    if hi[1] < -0.04 and (hi[2] < 1.2 or area < POCKET_AREA):
        return "pocket"
    if hi[1] < 0.03:
        return "bib_front"
    return "bib_back"

def parse_set(text: str) -> dict[str, float]:
    """'Chest:0.6+UpperChest:0.4' -> {'Chest': 0.6, 'UpperChest': 0.4}, normalised; a bone without ':w' weighs 1."""
    out: dict[str, float] = {}
    for part in text.split("+"):
        part = part.strip()
        if not part:
            continue
        name, _, w = part.partition(":")
        out[name.strip()] = out.get(name.strip(), 0.0) + (float(w) if w else 1.0)
    if not out or any(v < 0 for v in out.values()):
        raise ValueError(f"bad weight set {text!r}")
    return normalise(out)


def sided(w: dict[str, float], x: float) -> dict[str, float]:
    """'@Bone' -> 'LeftBone' for x > 0 (the M8's left), else 'RightBone'."""
    side = "Left" if x > 0 else "Right"
    out: dict[str, float] = {}
    for n, v in w.items():
        k = side + n[1:] if n.startswith("@") else n
        out[k] = out.get(k, 0.0) + v
    return out


def normalise(w: dict[str, float]) -> dict[str, float]:
    tot = sum(v for v in w.values() if v > 0)
    if tot <= 0:
        raise ValueError("an empty weight set")
    return {n: v / tot for n, v in w.items() if v > 0}


def smoothstep(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ramp(z: float, z0: float, z1: float) -> float:
    """0 at or under z0, 1 at or over z1, smooth between (a step at z0 when z1 <= z0)."""
    if z1 <= z0:
        return 1.0 if z >= z0 else 0.0
    return smoothstep((z - z0) / (z1 - z0))


def mix(a: dict[str, float], b: dict[str, float], t: float) -> dict[str, float]:
    """(1 - t) a + t b, normalised."""
    out = {n: v * (1 - t) for n, v in a.items()}
    for n, v in b.items():
        out[n] = out.get(n, 0.0) + v * t
    return normalise({n: v for n, v in out.items() if v > 1e-6})


def top(w: dict[str, float], most: int = 4) -> dict[str, float]:
    """The `most` largest weights, normalised (the GLB carries 4)."""
    return normalise(dict(sorted(w.items(), key=lambda kv: -kv[1])[:most]))


def parse_config(text: str) -> dict:
    """'bib=SET;back=SET;band=SET;peak=SET;hinge=z0,z1;legs=z0,z1;strap_end=zf,zb;strap_top=z' -> a config with the
    sets parsed and the numbers as floats. Every key is required."""
    raw = {}
    for item in text.split(";"):
        if item.strip():
            k, _, v = item.partition("=")
            raw[k.strip()] = v.strip()
    need = ("bib", "back", "band", "peak", "hinge", "legs", "strap_end", "strap_top")
    miss = [k for k in need if k not in raw]
    if miss:
        raise ValueError(f"stiff config lacks {miss}")
    cfg = {k: parse_set(raw[k]) for k in ("bib", "back", "band")}
    cfg["peak"] = None if raw["peak"] == "own" else parse_set(raw["peak"])
    for k in ("hinge", "legs", "strap_end"):
        a, b = (float(x) for x in raw[k].split(","))
        cfg[k] = (a, b)
    cfg["strap_top"] = float(raw["strap_top"])
    cfg["strap_smooth"] = int(raw.get("strap_smooth", 0))
    cfg["neck"] = tuple(float(x) for x in raw["neck"].split(",")) if raw.get("neck") else None
    if cfg["neck"] is not None and len(cfg["neck"]) != 3:
        raise ValueError("neck=x0,x1,z0")
    return cfg


def smooth_weights(ws: list[dict[str, float]], nb: list[list[int]], free: list[bool], rounds: int) -> list[dict]:
    """Laplacian smoothing of per-vertex weight sets over a mesh's neighbours: each round a free vertex takes half
    its own and half its neighbours' mean; the pinned keep theirs. The result cut to 4 bones and normalised."""
    cur = [dict(w) for w in ws]
    for _ in range(rounds):
        nxt = []
        for i, w in enumerate(cur):
            if not free[i] or not nb[i]:
                nxt.append(w)
                continue
            acc = {n: v * 0.5 for n, v in w.items()}
            for j in nb[i]:
                for n, v in cur[j].items():
                    acc[n] = acc.get(n, 0.0) + v * 0.5 / len(nb[i])
            nxt.append(acc)
        cur = nxt
    return [top(w) if f else w for w, f in zip(cur, free)]


def plan(kind: str, x: float, y: float, z: float, own: dict[str, float], cfg: dict) -> dict[str, float] | None:
    """The new weights of a garment vertex of part `kind` ('band', 'bib', 'back', 'legs', 'strap'; anything else:
    None, keep its own) at (x, y, z) m, rest pose, front -y; at most 4 bones, normalised."""
    band = sided(cfg["band"], x)
    if kind == "band":
        return top(band)
    if kind == "legs":
        t = ramp(z, *cfg["legs"])
        return None if t <= 0 else top(mix(own, band, t))
    if kind in ("bib", "back"):
        plate = sided(cfg[kind], x)
        return top(mix(band, plate, ramp(z, *cfg["hinge"])))
    if kind == "strap":
        front = y < 0
        plate = sided(cfg["bib" if front else "back"], x)
        z_end = cfg["strap_end"][0 if front else 1]
        t = ramp(z, z_end, cfg["strap_top"])
        w = mix(plate, own if cfg["peak"] is None else sided(cfg["peak"], x), t)
        if cfg.get("neck"):
            # r7: by the neck's base the strap's inner edge keeps the body's weights (a rigid crest let the neck
            # poke through 15-20 mm in Jog_Bwd and Jump_Land), fading to the peak's set from |x| x0 to x1 over z0
            x0, x1, z0 = cfg["neck"]
            tn = (1.0 - ramp(abs(x), x0, x1)) * ramp(z, z0, z0 + 0.02)
            if tn > 0:
                w = mix(w, own, tn)
        return top(w)
    return None


# The stiff parts' rest re-solved at the stand (r7). A plate on one bone keeps its rest (T-pose) shape and turns with
# that bone; in Idle the spine bends between Hips, Spine, Chest and UpperChest, so the plate stood off the belly like
# a board (r6: lifted corners, the top showing behind its edge). Re-solving each re-weighted vertex's rest so that in
# the stand (Idle's first frame) it lands where its old (the body's) weights put it keeps the stand's fit and the
# plate's motion: every frame is still one bone's rigid motion of the new rest shape.

def blend_affine(mats: dict[str, list[list[float]]], w: dict[str, float]) -> list[list[float]]:
    """sum w_i M_i of 3x4 affine matrices (rows) by bone name; the linear blend skinning's matrix."""
    out = [[0.0] * 4 for _ in range(3)]
    for n, x in w.items():
        m = mats[n]
        for r in range(3):
            for c in range(4):
                out[r][c] += x * m[r][c]
    return out


def apply_affine(m: list[list[float]], p) -> tuple[float, float, float]:
    return tuple(m[r][0] * p[0] + m[r][1] * p[1] + m[r][2] * p[2] + m[r][3] for r in range(3))


def solve_affine(m: list[list[float]], q) -> tuple[float, float, float]:
    """The p with m p = q (m a 3x4 affine matrix): the 3x3 part inverted by its adjugate; ValueError if singular."""
    a = [row[:3] for row in m]
    b = [q[r] - m[r][3] for r in range(3)]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-9:
        raise ValueError("a singular blend")
    inv = [[(a[(c + 1) % 3][(r + 1) % 3] * a[(c + 2) % 3][(r + 2) % 3]
             - a[(c + 1) % 3][(r + 2) % 3] * a[(c + 2) % 3][(r + 1) % 3]) / det for c in range(3)] for r in range(3)]
    return tuple(sum(inv[r][k] * b[k] for k in range(3)) for r in range(3))


def rest_at_pose(p, old: dict[str, float], new: dict[str, float], mats: dict[str, list[list[float]]]):
    """The new rest of a vertex at rest p re-weighted from `old` to `new`: in the pose of `mats` (bone name -> the
    skinning matrix, rest to posed) it lands where `old` put it."""
    return solve_affine(blend_affine(mats, new), apply_affine(blend_affine(mats, old), p))



def rest_from_posed(q, w: dict[str, float], mats: dict[str, list[list[float]]]):
    """art #199 r12 A6: the rest of a vertex weighted `w` that lands at q in the pose of `mats` (bone name -> the
    skinning matrix, rest to posed): a fold smoothed in the pose the review sees goes back into the rest mesh."""
    return solve_affine(blend_affine(mats, normalise(w)), q)


def relax_moving(pts: list, nbrs: list[list[int]], moving: set[int], k: float = 0.5) -> list:
    """One round of a Laplacian relax: each index in `moving` goes k of the way to its neighbours' mean; the others
    stay. pts: (x, y, z) tuples; returns a new list."""
    out = list(pts)
    for i in moving:
        nb = nbrs[i]
        if not nb:
            continue
        m = [sum(pts[j][a] for j in nb) / len(nb) for a in range(3)]
        out[i] = tuple(pts[i][a] * (1 - k) + m[a] * k for a in range(3))
    return out


# --- the pull-in pass (art #199 r12 step A4) ------------------------------------------------------------------------
# The dress stage builds the bib and the back panel to clear the dress stage's own top; the denim stage's --top-body
# rebuilds the top as a tight offset of the body, and --panels only pushes a panel out: the plates stood 2-3 cm off
# the new top (r12a3: bib_standoff_bust 2.65, back_standoff 3.39). The pull-in brings each plate in to the spec's
# standoff from the body (her skin + the shirt, as garment_drawing.measure_build reads it), as a whole: the inward
# amounts are smoothed over the plate before they are applied, so the plate keeps its shape and its weights.
# min_back (art #199 r12 H): the back panel's own least clearance off the top (default: min); a negative min lets the
# bib pass the top's surface before --follow sinks it, but the back panel's rim then showed the shirt through (r12 h1)
# The defaults are the M8 dungarees' (art #199 r12 H2, recipes/dungarees_m8.toml's `--pull-in on`): bust and back
# 2 mm under the spec's standoff (the stiff plate bridges the cleavage and the spine's valley, so the measured gap
# lands within), the bib 4 mm past the top's surface (--follow's sink covers it) and the back panel 1.5 mm clear of
# it; the bib's own ramp under the band's top (r12 I), and the back's too (r12 J: z0..z1 1.06-1.11 left the back
# panel's lower corners unpulled while the panel over them came in, so they stood 3.7 cm off the band's surface at
# its top, a dark wedge in back-side views; under the band's top the panel meets the band all along its seam). Before r12 I: bust 0.004, top 0.006, back 0.005, z1 1.075, min 0.002, rounds 12.
PULL_IN = {"shirt": 0.005, "bust": -0.002, "top": 0.004, "z_bust": 1.1558, "z_top": 1.28, "back": -0.002,
           "z0": 1.01, "z1": 1.055, "min": -0.004, "min_back": 0.0015, "rounds": 4, "reach0": 0.012, "reach1": 0.045,
           "axis": 1, "z0_bib": 1.01, "z1_bib": 1.055, "side_k": 2.0, "side_lo": 0.3, "side_hi": 0.7}


def side_scale(ny: float, k: float, lo: float = 0.0, hi: float = 0.0) -> float:
    """art #199 r12 P (PULL_IN side_k): a plate vertex's y-only pull times |ny|^k, ny the y share of its unit normal
    from the body: on the flanks (|ny| near 0) the y move closes no gap but slid the back panel's lower corners
    forward past the band's edge (o3's flap at corner_back_L); there it fades, facing the back it stays. k 0: 1.
    r12 Q (side_lo, side_hi; hi > lo replaces the power): 0 up to |ny| lo, 1 from hi, smooth between. The power also
    took 10-25 % off the back's gently curved middle (|ny| 0.85-0.95 at |x| 3-5 cm), whose pull the top's room
    limits; there the panel stayed 4 mm further out (p5's back_standoff 1.38 cm, side_k 0's 0.97); the ramp leaves
    every vertex within ~45 degrees of facing back its whole pull and still fades the flanks."""
    if hi > lo:
        return smoothstep((abs(ny) - lo) / (hi - lo))
    return 1.0 if k <= 0 else abs(ny) ** k


def pull_ramp(cfg: dict, back: bool) -> tuple[float, float]:
    """The fade-in heights of a plate's pull: z0..z1, the front bib's own z0_bib..z1_bib when set (art #199 r12 I: a
    ramp above the band's top shears the bib's wrapped sides, whose pull is the largest, so its lower corners step
    forward about 1 cm just above the band; a ramp under the band's top hides that). z0_bib NaN: the shared z0..z1."""
    if back or math.isnan(cfg.get("z0_bib", math.nan)):
        return cfg["z0"], cfg["z1"]
    return cfg["z0_bib"], cfg["z1_bib"]


def pull_target(z: float, back: bool, cfg: dict) -> float:
    """The wanted distance (m) from the body's skin to a plate's vertex at height z: the shirt plus the spec's
    standoff (the front: `bust` up to z_bust, rising to `top` at z_top; the back: `back`)."""
    if back:
        return cfg["shirt"] + cfg["back"]
    t = 0.0 if cfg["z_top"] <= cfg["z_bust"] else min(1.0, max(0.0, (z - cfg["z_bust"]) / (cfg["z_top"] - cfg["z_bust"])))
    return cfg["shirt"] + cfg["bust"] + (cfg["top"] - cfg["bust"]) * t


def pull_amounts(gap: list[float], target: list[float], most: list[float], fade: list[float], nbrs: list[list[int]],
                 rounds: int) -> list[float]:
    """Each plate vertex's inward move (m) along its normal to the body: its excess over the target (gap - target,
    never negative: the pass only pulls in), smoothed `rounds` Jacobi rounds over the plate (each vertex half-way to
    the mean of its neighbours), so the plate moves as a whole and a bump of the skin under it does not dent it; then
    times its fade (0 pinned: the hinge at the band; after the smoothing, so the pinned rows do not drain the plate's
    pull) and held to `most` (its gap to the top less the least clearance) and to 0."""
    a = [max(0.0, g - t) for g, t in zip(gap, target)]
    for _ in range(rounds):
        a = [(ai + sum(a[j] for j in nb) / len(nb)) / 2 if nb else ai for ai, nb in zip(a, nbrs)]
    return [max(0.0, min(ai * f, m)) for ai, f, m in zip(a, fade, most)]


def pull_dir(n: tuple[float, float, float], axis: int) -> tuple[float, float, float]:
    """The unit direction a plate vertex moves in, from n, the unit normal from the body out to it. axis 1 (r12 A5, the
    default): along y only, towards the body (the plates are flat boards: along the skin's normal the flank vertices
    went sideways and the plates' bottoms narrowed, r12a4 bib_bottom_w 24.26 -> 21.29); a vertex whose normal has no
    y part stays. axis 0: along -n (r12 A4)."""
    if not axis:
        return (-n[0], -n[1], -n[2])
    return (0.0, -1.0 if n[1] > 1e-9 else 1.0 if n[1] < -1e-9 else 0.0, 0.0)


def carry_weight(d: float, r0: float, r1: float) -> float:
    """How much of its nearest plate vertex's move a vertex off the plate takes (the pocket, the buttons, the buckles,
    the straps' ends), by its distance d (m) to that vertex: 1 within r0, 0 from r1, smooth between."""
    return 1.0 - smoothstep((d - r0) / (r1 - r0)) if r1 > r0 else float(d <= r0)


# r12 AB (art #199, the director's "follow the concept"): the concept's side view runs straight down her back from the
# shoulder blades to a seat 2-4 cm deeper than the M8's (her lower back curves in; the concept's body did not). The
# back fill moves the garment's back out to that line.

def parse_knots(text: str) -> list[tuple[float, float]]:
    """'z:d,z:d,...' (m) -> sorted (z, d) pairs; refused (ValueError naming the knot) when a knot is not 'z:d' or
    not finite, and when empty, a height repeats or a d is negative."""
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        z, sep, d = part.partition(":")
        try:
            zd = (float(z), float(d))
        except ValueError:
            zd = None
        if not sep or zd is None or not all(math.isfinite(x) for x in zd):
            raise ValueError(f"bad knot {part!r} in {text!r}")
        out.append(zd)
    out.sort()
    if not out or any(d < 0 for _z, d in out) or len({z for z, _d in out}) != len(out):
        raise ValueError(f"bad knots {text!r}")
    return out


def knot_value(z: float, knots: list[tuple[float, float]]) -> float:
    """Piecewise linear through the sorted knots, 0 outside them (unlike widen_factor, which holds its ends)."""
    if not knots or z < knots[0][0] or z > knots[-1][0]:
        return 0.0
    for (za, da), (zb, db) in zip(knots, knots[1:]):
        if z <= zb:
            return da + (db - da) * (z - za) / (zb - za)
    return knots[-1][1]


def back_fill_dy(x: float, y: float, z: float, knots: list[tuple[float, float]], yc: float, power: float) -> float:
    """How far (m, +y: backward) the back fill moves a garment point at (x, y, z), rest pose, -y the front: the knots'
    depth at z times the point's backness around the trunk's axis at y = yc, sin(angle)^power (1 at the back's centre,
    0 at the sides and in front), so the side seams and the front stay."""
    d = knot_value(z, knots)
    r = math.hypot(x, y - yc)
    if d <= 0 or r < 1e-9 or y <= yc:
        return 0.0
    return d * ((y - yc) / r) ** power


def _quad_fit(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    """Least squares y = a + b x + c x^2 (a line when the points cannot hold a parabola)."""
    n = len(xs)
    if n < 3:
        return (sum(ys) / n if n else 0.0), 0.0, 0.0
    s = [sum(x ** k for x in xs) for k in range(5)]
    t = [sum(y * x ** k for x, y in zip(xs, ys)) for k in range(3)]
    m = [[s[0], s[1], s[2], t[0]], [s[1], s[2], s[3], t[1]], [s[2], s[3], s[4], t[2]]]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        if abs(m[i][i]) < 1e-15:
            return sum(ys) / n, 0.0, 0.0
        for r in range(3):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [a - f * b for a, b in zip(m[r], m[i])]
    return tuple(m[i][3] / m[i][i] for i in range(3))


def _along(pts: list[tuple[float, float]], x: float) -> float:
    """pts (x, value) sorted by x: the value at x, linear between them, held past the ends."""
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, v0), (x1, v1) in zip(pts, pts[1:]):
        if x <= x1:
            return v0 + (v1 - v0) * (x - x0) / max(1e-12, x1 - x0)
    return pts[-1][1]


def band_level_moves(pts: dict[int, tuple[float, float, float]], lower: set[int], upper: set[int], xin: float,
                     xout: float) -> dict[int, tuple[float, float]]:
    """art #199 r12 AC (the director on ab11i: the band's lower stitch kinked into a V at the centre back, a crease down
    the band): the band's centre back re-laid on a smooth curve. pts: the band's back vertices (index: x, y, z) within
    xout of x = 0; lower, upper: those on its lower and its top edge. Per edge, y and z are fitted as parabolas in x on
    its vertices with xin + 0.015 <= |x| < xout (both flanks, so the curve passes the centre smoothly) and its vertices
    move onto them, fully within xin, fading out (smoothstep) by xin + 0.015; an inner vertex takes the two edges'
    moves at its x, mixed by its height between them. Returns per moved vertex (dy, dz) in the pts' units."""
    fade = 0.015

    def weight(x: float) -> float:
        return 1.0 - smoothstep(min(1.0, max(0.0, (abs(x) - xin) / fade)))

    edges = {}
    for name, ids in (("lower", lower), ("upper", upper)):
        ids = [i for i in ids if i in pts]
        out = [i for i in ids if xin + fade <= abs(pts[i][0]) < xout]
        if len(out) < 3 or not any(pts[i][0] > 0 for i in out) or not any(pts[i][0] < 0 for i in out):
            return {}
        fy = _quad_fit([pts[i][0] for i in out], [pts[i][1] for i in out])
        fz = _quad_fit([pts[i][0] for i in out], [pts[i][2] for i in out])
        mv = {}
        for i in ids:
            x, y, z = pts[i]
            w = weight(x)
            mv[i] = (w * (fy[0] + fy[1] * x + fy[2] * x * x - y), w * (fz[0] + fz[1] * x + fz[2] * x * x - z))
        srt = sorted(ids, key=lambda i: pts[i][0])
        edges[name] = ([(pts[i][0], pts[i][2]) for i in srt], [(pts[i][0], mv[i][0]) for i in srt],
                       [(pts[i][0], mv[i][1]) for i in srt], mv)
    moves = {}
    for i, (x, _y, z) in pts.items():
        if weight(x) <= 0.0:
            continue
        if i in edges["lower"][3]:
            moves[i] = edges["lower"][3][i]
            continue
        if i in edges["upper"][3]:
            moves[i] = edges["upper"][3][i]
            continue
        zl, zu = _along(edges["lower"][0], x), _along(edges["upper"][0], x)
        t = min(1.0, max(0.0, (z - zl) / (zu - zl))) if zu - zl > 1e-9 else 0.0
        dy = (1 - t) * _along(edges["lower"][1], x) + t * _along(edges["upper"][1], x)
        dz = (1 - t) * _along(edges["lower"][2], x) + t * _along(edges["upper"][2], x)
        moves[i] = (dy, dz)
    return moves
