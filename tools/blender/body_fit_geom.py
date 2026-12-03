"""Bodies by drawing, step D3 (art #196): the station fit of our smooth body to its mm dims table, pure maths (no
bpy; tests in tools/tests/test_body_fit_geom.py). body_fit_blend.py dumps and applies, body_fit_run.py drives.

The body's frame: x lateral, z up from the sole, the front at -y; the tables (tools/blender/body_dims/<A|B>.toml)
are in mm, the dumps in metres; everything here is mm.

The fit moves every vertex by a blend of three maps, by its weights (the arm's share `wa`, the foot's `wf`):
- the trunk (z over the crotch): per height, x about the midline to the table's front width, the front half of y
  to `front_y` and the back half to `back_y`, each about the section's middle; above the armpit x is kept (the T
  arms; the shoulder caps' outline is not comparable with the concept's hanging arms) up to the neck, whose widths
  come back from 75 to 60 mm under the ring;
- the legs (z under the crotch): per height, each leg's x about its own section middle to the table's width (our
  legs stay vertical, the concept's splay is not copied), y as the trunk; a band around the crotch blends them; the
  feet (their weights) are kept;
- the arms (the T rest, along |x|): the table's s from the armpit to the wrist onto ours, each section scaled round
  about its middle to the table's width; the hands are kept.
A ratio of the table's (smoothed) value over the body's own at each station is smoothed again along the body, so
no station leaves a ridge. The 30 mm under the neck ring blend back to the body as it is, and the ring's vertices
stay exact. `keep_front` heights keep the body's own front (body A's belly behind the concept's arm).

A table's "-" (a side row where a hanging limb, not the body, forms the edge) is never a value: there the fit keeps
the body's own shape, moved by the error at the band's measured ends, interpolated across it (`fill_gaps`).
A body whose concept's shoulder line sits within 60 mm of the ring (B: 8 mm) gets `fit.toml`'s `neck_base`: the
widths above the armpit stay the body's (the T arms) up to the ring, and the neck's `length` mm under it widen into
a smooth slope (`neck_base_half`), never a step or a shelf. Since D3f/D3g the outline right under the ring is
`neck_tangent`'s: it leaves the ring at the heads' flare angles, so body and head read as one neck
(docs/decisions/2026-10-29-neck-ring.md, "Join").
"""
from __future__ import annotations

import bisect
import math
import tomllib
from pathlib import Path

# The arm's root on the T rest (mm past our armpit along |x|): the arm map eases in from the first to the second,
# so the trunk's side and the shoulder cap keep the trunk map (a scale about the arm's axis there would drag them
# down and forward); the table's arm stations inside it are not comparable (the concept's arm hangs) and are marked.
ARM_ROOT = (10.0, 70.0)
ARMPIT_GAP = 25.0  # mm: our armpit is at least this far under the arm's lowest vertex (A: 32, the table's holds)
ARM = ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")
FOOT = ("Foot", "Toes")


def load_table(path: str | Path) -> dict:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def ramp(t: float) -> float:
    """smoothstep from 0 (t <= 0) to 1 (t >= 1)."""
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def num(v):
    return v if isinstance(v, (int, float)) else None


def interp(xs: list, ys: list, x: float) -> float:
    """Linear in sorted xs, held flat past the ends."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect.bisect_right(xs, x)
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 > x0 else y0


def smooth(xs: list, ys: list, sigma) -> list:
    """A Gaussian smoothing over irregular samples; None values are skipped and stay None. `sigma` is a number or a
    function of x (a narrower kernel where the shape turns fast)."""
    sig = sigma if callable(sigma) else (lambda x: sigma)
    out = []
    for x in xs:
        sx = sig(x)
        if sx <= 0:
            out.append(None if ys[xs.index(x)] is None else ys[xs.index(x)])
            continue
        sw = sv = 0.0
        for x2, y2 in zip(xs, ys):
            if y2 is None or abs(x2 - x) > 3 * sx:
                continue
            w = math.exp(-0.5 * ((x2 - x) / sx) ** 2)
            sw, sv = sw + w, sv + w * y2
        out.append(sv / sw if sw > 0 else None)
    return out


def series(xs: list, ys: list) -> tuple[list, list]:
    """The (x, y) pairs whose y is a number, as two lists."""
    p = [(x, y) for x, y in zip(xs, ys) if y is not None]
    return [a for a, _ in p], [b for _, b in p]


def _limb(b: str) -> str:
    return b[4:] if b.startswith("Left") else b[5:] if b.startswith("Right") else ""


def arm_share(w: dict) -> float:
    """The vertex's weight on an arm's bones (the upper arm to the fingertips), at most 1."""
    return min(1.0, sum(v for b, v in w.items() if _limb(b).startswith(ARM)))


def hand_share(w: dict) -> float:
    """The vertex's weight on a hand's bones (the hand and its digits), at most 1."""
    return min(1.0, sum(v for b, v in w.items() if _limb(b).startswith(ARM[2:])))


def foot_share(w: dict) -> float:
    """The vertex's weight on a foot's bones, at most 1."""
    return min(1.0, sum(v for b, v in w.items() if _limb(b) in FOOT))


def sections(verts: list, edges: list, keep, axis: int, stations: list) -> list:
    """Per station the points where the kept edges cross the plane coordinate[axis] = station."""
    st = sorted(stations)
    out = {s: [] for s in st}
    for a, b in edges:
        if not keep(a, b):
            continue
        p, q = verts[a], verts[b]
        lo, hi = (p, q) if p[axis] <= q[axis] else (q, p)
        if hi[axis] - lo[axis] <= 1e-9:
            continue
        i = bisect.bisect_left(st, lo[axis])
        while i < len(st) and st[i] <= hi[axis]:
            s = st[i]
            t = (s - lo[axis]) / (hi[axis] - lo[axis])
            out[s].append(tuple(lo[k] + t * (hi[k] - lo[k]) for k in range(3)))
            i += 1
    return [out[s] for s in stations]


def map_y(y: float, c: float, f0: float, b0: float, f1: float, b1: float) -> float:
    """The front half (y < c) from f0 to f1, the back half from b0 to b1, both about c."""
    if y < c:
        return c + (y - c) * (f1 - c) / (f0 - c) if f0 < c else y
    return c + (y - c) * (b1 - c) / (b0 - c) if b0 > c else y


class Profile:
    """A smoothed function of one coordinate from station samples."""

    def __init__(self, xs: list, ys: list, sigma: float = 6.0, default: float = 1.0):
        xs, ys = series(xs, ys)
        self.xs, self.ys = (xs, smooth(xs, ys, sigma)) if xs else ([0.0], [default])

    def __call__(self, x: float) -> float:
        return interp(self.xs, self.ys, x)


def measure(verts: list, edges: list, wa: list, frame: dict) -> dict:
    """The body's own silhouette at the frame's stations: the trunk (half width, front, back), each leg (inner and
    outer |x|, front, back) and the arms (along |x|: z low and high, y front and back)."""
    zc = frame["crotch"]
    body = lambda a, b: wa[a] < 0.5 and wa[b] < 0.5  # noqa: E731
    tz = [z for z in frame["trunk_z"] if z > zc + 1.0]
    tr = {}
    for z, pts in zip(tz, sections(verts, edges, body, 2, tz)):
        if pts:
            tr[z] = (max(abs(p[0]) for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))
    lz = [z for z in frame["leg_z"] if z < zc - 1.0]
    lg = {}
    for z, pts in zip(lz, sections(verts, edges, body, 2, lz)):
        pts = [p for p in pts if p[0] > 0]
        if pts:
            lg[z] = (min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))
    left = lambda a, b: wa[a] >= 0.5 and wa[b] >= 0.5 and verts[a][0] > 0  # noqa: E731
    au = frame["arm_u"]
    ar = {}
    for u, pts in zip(au, sections(verts, edges, left, 0, au)):
        if pts:
            ar[u] = (min(p[2] for p in pts), max(p[2] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))
    return {"trunk": tr, "legs": lg, "arms": ar}


def frame_of(table: dict, bones: dict, armpit_u: float) -> dict:
    """The fit's landmarks on the body (mm) and its stations, from the table and the body's bones."""
    hm = table["height_map"]
    crotch = hm["body_z"][1]
    to_body = lambda zc: interp(hm["concept_z"], hm["body_z"], zc)  # noqa: E731
    ring = table["neck_ring"]["z"]
    arm = table["arms"]
    wrist_u = bones["LeftHand"]["head"][0]
    s0, s1 = arm["s_armpit"], arm["s_wrist"]
    k = table["keys"]  # armpit_z is the body's height since D2's round 2 (armpit_z_concept the concept's)
    armpit_t = k["armpit_z"] if "armpit_z_concept" in k else to_body(k["armpit_z"])
    # our armpit: the table's, but never within ARMPIT_GAP of the arm's lowest vertex (B: her concept's armpit sits
    # higher than our arm root on B's rest; the rows between are the arm root, not the trunk's side)
    armpit = min(armpit_t, table.get("fit", {}).get("arm_low", 1e9) - ARMPIT_GAP)
    sh_top = to_body(table.get("landmarks_concept", {}).get("shoulder_top", 0.0))
    nb = table.get("fit", {}).get("neck_base") if sh_top > ring - 60.0 else None
    s_to_u = lambda s: armpit_u + (s - s0) / (s1 - s0) * (wrist_u - armpit_u)  # noqa: E731
    return {"crotch": crotch, "armpit": armpit, "armpit_table": armpit_t, "ring": ring, "wrist_u": wrist_u,
            "armpit_u": armpit_u, "ankle": bones["LeftFoot"]["head"][2],
            "trunk_z": list(table["trunk"]["z"]), "leg_z": list(table["legs"]["z"]),
            "arm_s": list(arm["s"]), "arm_u": [s_to_u(s) for s in arm["s"]],
            "keep_front": table.get("fit", {}).get("keep_front", []), "shoulder_top": sh_top, "neck_base": nb,
            "arm_follow": bool(table.get("fit", {}).get("arm_follow", False)),
            "ankle_keep": table.get("fit", {}).get("ankle_keep"),
            "wrist_keep": table.get("fit", {}).get("wrist_keep"),
            "girdle": table.get("fit", {}).get("girdle")}


def trunk_sigma(ring: float, armpit: float, at_armpit: bool = True):
    """The smoothing's width over z: SIGMA, easing to SIGMA_NECK over the neck band and over the 40 mm under the
    armpit, where the front outline turns into the armpit's fold. The front and back (`at_armpit` False) ease only
    to SIGMA_FB_ARMPIT there: at 6 mm their whole-pixel steps drew a line across the chest at the armpit's height
    (D3c); at 20 mm B's upper chest lost up to 7 mm of its turn."""
    def sig(z: float) -> float:
        kn = ramp((z - (ring - NECK_BAND)) / 30.0)
        ka = ramp((z - (armpit - 40.0)) / 20.0)
        low = SIGMA_NECK if at_armpit else SIGMA_FB_ARMPIT
        return min(SIGMA + (SIGMA_NECK - SIGMA) * kn, SIGMA + (low - SIGMA) * ka)
    return sig


def targets(table: dict, frame: dict) -> dict:
    """The table's values as smoothed profiles over the body's coordinates."""
    t, lg, ar = table["trunk"], table["legs"], table["arms"]
    half = [num(w) / 2 if num(w) is not None else None for w in t["front_w"]]
    top = frame["ring"] + 1 if frame["neck_base"] else frame["ring"] - 90
    tw = [None if z <= frame["crotch"] + 1 or frame["armpit"] + 5 < z < top else h for z, h in zip(t["z"], half)]
    sel = [s <= ar["s_wrist"] for s in ar["s"]]
    sg = trunk_sigma(frame["ring"], frame["armpit"])
    sfb = trunk_sigma(frame["ring"], frame["armpit"], at_armpit=False)
    return {"trunk_half": Profile(t["z"], tw, sigma=sg, default=0.0),
            "trunk_front": Profile(t["z"], [num(v) for v in t["front_y"]], sigma=sfb),
            "trunk_back": Profile(t["z"], [num(v) for v in t["back_y"]], sigma=sfb),
            "leg_half": Profile(lg["z"], [num(v) / 2 if num(v) else None for v in lg["width"]], sigma=sg),
            "leg_front": Profile(lg["z"], [num(v) for v in lg["front_y"]], sigma=sg),
            "leg_back": Profile(lg["z"], [num(v) for v in lg["back_y"]], sigma=sg),
            "arm_w": Profile([u for u, k in zip(frame["arm_u"], sel) if k],
                             [num(w) for w, k in zip(ar["width"], sel) if k]),
            "raw": {"trunk_front": dict(zip(t["z"], map(num, t["front_y"]))),
                    "trunk_back": dict(zip(t["z"], map(num, t["back_y"]))),
                    "leg_front": dict(zip(lg["z"], map(num, lg["front_y"]))),
                    "leg_back": dict(zip(lg["z"], map(num, lg["back_y"])))}}


def fill_gaps(zs: list, own: list, target, raw: dict) -> list:
    """Per station the target: the (smoothed) table's where the table has a number, and over a "-" band the body's
    own value plus the error at the band's measured ends, linear across the band (held flat past the table's ends)."""
    mz = [z for z in zs if raw.get(z) is not None]
    if not mz:
        return list(own)
    d = [target(z) - o for z, o in zip(zs, own) if raw.get(z) is not None]
    return [target(z) if z not in raw or raw[z] is not None else o + interp(mz, d, z) for z, o in zip(zs, own)]


def neck_join(zs: list, vals: list, ring: float, ring_val: float, length: float) -> list:
    """The station values over the `length` mm under the ring replaced by one smooth slope into the ring (D3c: the
    fit's front and back met the ring's within 30 mm and drew a ridge, a collar, with a step at the ring): a cubic
    Hermite from the value and slope at ring - length to the ring's own value at the ring with zero slope (the body
    rises into the ring with a vertical tangent), its first slope clamped so it never overshoots (monotone)."""
    zb = ring - length
    vb = interp(zs, vals, zb)
    m0 = (interp(zs, vals, zb + 5.0) - interp(zs, vals, zb - 5.0)) / 10.0 * length
    d = ring_val - vb
    m0 = 0.0 if m0 * d <= 0 else math.copysign(min(abs(m0), 3.0 * abs(d)), d)
    out = []
    for z, v in zip(zs, vals):
        if z <= zb:
            out.append(v)
            continue
        u = min(1.0, (z - zb) / length)
        h00, h10, h01 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2
        out.append(h00 * vb + h10 * m0 + h01 * ring_val)
    return out


NECK_JOIN = 60.0  # mm under the ring: the front and back's slope into the ring (neck_join)


def neck_base_half(z: float, ring: float, ring_half: float, base_half: float, nb: dict) -> float:
    """The neck base's half width at z: the ring's half width over the `collar` mm under the ring (a vertical
    tangent), widening as ((ring - collar - z) / (length - collar)) ** power to `base_half` at `length` under it."""
    u = min(1.0, max(0.0, (ring - nb["collar"] - z) / (nb["length"] - nb["collar"])))
    return ring_half + (base_half - ring_half) * u ** nb["power"]


# The fit's smoothing along the body (mm): the tables are read in whole pixels (about 2 mm, in steps) and the body's
# own sections wobble too, so the targets and each station's ratio are smoothed with their neighbours, or the surface
# ripples in bands (D3's first build). Narrower over the neck (from `ring - NECK_BAND`) and under the armpit, where the outline turns fast.
SIGMA, SIGMA_NECK, NECK_BAND = 20.0, 6.0, 100.0
SIGMA_FB_ARMPIT = 12.0  # mm: the front and back's smoothing under the armpit (trunk_sigma)
CHEST_SIGMA = 15.0  # mm: the chest rounds' depth along z (fit)
KEEP_EDGE = 60.0  # mm: a kept front eases back to the table over its zone's ends
ARM_FOLLOW_SPAN = 80.0  # mm over the armpit: the trunk's centre shift there moves the arms (arm_dy)


def arm_dy(r: dict, armpit: float, span: float = ARM_FOLLOW_SPAN) -> float:
    """The trunk's mean centre shift in y (the target's front and back middle minus the body's) over the `span` mm
    over the armpit: the arms move by it, or the trunk slides past the arm root and draws a diagonal crease from
    the neck to each shoulder (D3d: B's concept sets her chest up to 50 mm ahead of A's on the same neck ring)."""
    zs = [armpit + span * i / 16 for i in range(17)]
    return sum((r["f1"](z) + r["b1"](z) - r["f0"](z) - r["b0"](z)) / 2 for z in zs) / len(zs)


def girdle_share(ax: float, z: float, armpit: float, gd: dict) -> float:
    """D3g: how much of the arms' forward move (arm_dy) a trunk vertex at |x| `ax` and height z takes: 0 inside
    `x0` (the neck and the midline, where the table's front and back hold), easing to 1 at `x1` (the shoulder joint),
    and from 0 at `below` mm under the armpit to 1 at it. D3f's B kept her shoulder tops and upper chest where the
    table put them while the arm root beside them moved 35 mm forward: the surface sheared along the arm's weight
    boundary, a bright diagonal from the neck base to each armpit. The lock under the ring still eases it out there."""
    gx = ramp((ax - gd["x0"]) / max(1e-9, gd["x1"] - gd["x0"]))
    return gx * ramp((z - (armpit - gd["below"])) / max(1e-9, gd["below"]))


def shoulder_share(p: tuple, ring: float, sr: dict) -> float:
    """D3g: a vertex's share of the shoulders' rounding (B's girdle corner): 1 from `z0` + `edge` to `z1` - `edge` mm
    under the ring and from |x| `x0` + `edge` to `x1` - `edge`, easing to 0 at those bounds; in front of `y_back`
    only (the back's lines are fine), easing over `edge` behind it."""
    k = ring - p[2]
    e = sr["edge"]
    return (ramp((k - sr["z0"]) / e) * ramp((sr["z1"] - k) / e) * ramp((abs(p[0]) - sr["x0"]) / e)
            * ramp((sr["x1"] - abs(p[0])) / e) * ramp((sr["y_back"] - p[1]) / e))


def keep_front(z: float, zones: list, edge: float = KEEP_EDGE) -> float:
    """1 inside a keep_front zone [z0, z1] but its `edge` mm ends, easing to 0 at its bounds (outside it the table
    holds exactly)."""
    k = 0.0
    for z0, z1 in zones:
        if edge <= 0:
            k = max(k, 1.0 if z0 <= z <= z1 else 0.0)
            continue
        k = max(k, ramp((z - z0) / edge) * ramp((z1 - z) / edge))
    return k


def ratios(m: dict, tg: dict, frame: dict, chest=None) -> dict:
    """The maps' smoothed profiles: per trunk height the x ratio, the front and back (now, then the target); per leg
    height the half-width ratio, its middle, front and back; per arm u the width ratio and the section's middle."""
    tz = sorted(m["trunk"])
    rx = [tg["trunk_half"](z) / m["trunk"][z][0] if m["trunk"][z][0] > 0 else 1.0 for z in tz]
    kf = [keep_front(z, frame["keep_front"]) for z in tz]
    f1 = fill_gaps(tz, [m["trunk"][z][1] for z in tz], tg["trunk_front"], tg["raw"]["trunk_front"])
    if chest is not None:
        f1 = [f + chest_excess(z, chest) for z, f in zip(tz, f1)]
    f1 = [m["trunk"][z][1] * k + f * (1 - k) for z, f, k in zip(tz, f1, kf)]
    b1 = fill_gaps(tz, [m["trunk"][z][2] for z in tz], tg["trunk_back"], tg["raw"]["trunk_back"])
    if "ring_front" in frame:
        f1 = neck_join(tz, f1, frame["ring"], frame["ring_front"], NECK_JOIN)
        b1 = neck_join(tz, b1, frame["ring"], frame["ring_back"], NECK_JOIN)
    lz = sorted(m["legs"])
    lr = [tg["leg_half"](z) / ((m["legs"][z][1] - m["legs"][z][0]) / 2) for z in lz]
    lf1 = fill_gaps(lz, [m["legs"][z][2] for z in lz], tg["leg_front"], tg["raw"]["leg_front"])
    lk = [keep_front(z, frame["keep_front"]) for z in lz]
    lf1 = [m["legs"][z][2] * k + f * (1 - k) for z, f, k in zip(lz, lf1, lk)]
    au = sorted(u for u in m["arms"] if u >= frame["armpit_u"] + ARM_ROOT[1])  # the root's ratio is held flat
    ak = [tg["arm_w"](u) / (m["arms"][u][1] - m["arms"][u][0]) for u in au]
    tsig = trunk_sigma(frame["ring"], frame["armpit"])
    fsig = trunk_sigma(frame["ring"], frame["armpit"], at_armpit=False)
    p = lambda xs, ys: Profile(xs, ys, sigma=tsig)  # noqa: E731
    q = lambda xs, ys: Profile(xs, ys, sigma=fsig)  # noqa: E731
    return {"rx": p(tz, rx), "f0": q(tz, [m["trunk"][z][1] for z in tz]), "b0": q(tz, [m["trunk"][z][2] for z in tz]),
            "f1": q(tz, f1), "b1": q(tz, b1),
            "own_half": p(tz, [m["trunk"][z][0] for z in tz]),
            "lr": p(lz, lr), "lc": p(lz, [(m["legs"][z][0] + m["legs"][z][1]) / 2 for z in lz]),
            "lf0": p(lz, [m["legs"][z][2] for z in lz]), "lb0": p(lz, [m["legs"][z][3] for z in lz]),
            "lf1": p(lz, lf1), "lb1": p(lz, fill_gaps(lz, [m["legs"][z][3] for z in lz], tg["leg_back"],
                                                     tg["raw"]["leg_back"])),
            "ak": p(au, ak), "ayc": p(au, [(m["arms"][u][2] + m["arms"][u][3]) / 2 for u in au]),
            "azc": p(au, [(m["arms"][u][0] + m["arms"][u][1]) / 2 for u in au])}


def chest_line(z: float, chest: dict) -> float:
    """The front line under the chest rounds from the crease to the upper chest (y, mm): s * s * (2 - s) of the way,
    so it leaves the crease tangent to the front under it (D3e: the straight line's kink there drew a concave row
    under the rounds) and meets the upper chest with the straight line's slope."""
    z0, z1, f0, f1 = chest["under_z"], chest["top_z"], chest["under_f"], chest["top_f"]
    s = min(1.0, max(0.0, (z - z0) / (z1 - z0)))
    return f0 + (f1 - f0) * s * s * (2.0 - s)


def chest_excess(z: float, chest: dict) -> float:
    """How far the table's front comes ahead of the line under the rounds (mm, >= 0)."""
    if not chest["under_z"] < z < chest["top_z"]:
        return 0.0
    return max(0.0, chest_line(z, chest) - chest["front"](z))


def round_x(ax: float, cx: float, sigma: float, floor: float) -> float:
    """The rounds' share across x: 1 at their centres, `floor` and up between them, falling to 0 outside."""
    b = math.exp(-0.5 * ((ax - cx) / sigma) ** 2)
    return floor + (1.0 - floor) * b if ax < cx else b


def ankle_keep(z: float, frame: dict) -> float:
    """The share of the body's own shape kept at height z (mm) by the ankle rule (`fit.toml`'s `ankle_keep`, art
    body-b-m8 step 4): 1 up to `top` mm over the ankle joint, easing to 0 over the next `span` mm; 0 without the rule.
    A leg station that low cuts the foot's instep as well as the shin, so the legs' y map (front and back about the
    section's middle) moved the instep's vertices that are part shin by weight: fins at the ankle's front and back."""
    ak = frame.get("ankle_keep")
    if not ak:
        return 0.0
    return 1.0 - ramp((z - (frame["ankle"] + ak["top"])) / ak["span"])


def wrist_keep(ax: float, frame: dict) -> float:
    """The share of the arm's own shape kept at |x| = ax (mm, the T rest) by the wrist rule (`fit.toml`'s
    `wrist_keep`, art#415): 0 up to `top` + `span` mm short of the wrist joint, easing to 1 at `top` mm short of it
    and over the whole hand; None without the rule (the old ease: the section scale fading out over the 40 mm past
    the wrist, which scaled the thumb's root and the palm's heel about the forearm's last section while the rest of
    the hand kept its shape: fins at the wrist, up to 16 mm off their neighbours on her B)."""
    wk = frame.get("wrist_keep")
    if not wk:
        return None
    return ramp((ax - (frame["wrist_u"] - wk["top"] - wk["span"])) / wk["span"])


def fit(verts: list, weights: list, edges: list, table: dict, bones: dict, armpit_u: float, ring_idx: list,
        chest: dict | None = None) -> tuple[list, dict]:
    """One pass of the station fit (mm in, mm out); the report holds the maps' ranges."""
    wa = [arm_share(w) for w in weights]
    wf = [foot_share(w) for w in weights]
    fr = frame_of(table, bones, armpit_u)
    if ring_idx:  # the ring's own front and back: the trunk's slope ends there (neck_join)
        fr["ring_front"] = min(verts[i][1] for i in ring_idx)
        fr["ring_back"] = max(verts[i][1] for i in ring_idx)
    m = measure(verts, edges, wa, fr)
    tg = targets(table, fr)
    r = ratios(m, tg, fr, chest)
    ady = arm_dy(r, fr["armpit"]) if fr["arm_follow"] else 0.0
    if chest is not None:  # the rounds' depth smoothed along z: its kink at the crease drew a line under them (D3c)
        tz = sorted(m["trunk"])
        cxs = Profile(tz, [chest_excess(z, chest) for z in tz], sigma=CHEST_SIGMA, default=0.0)
    zc, za, ring, nb = fr["crotch"], fr["armpit"], fr["ring"], fr["neck_base"]
    if nb:
        rh = table["neck_ring"]["half_x"]
        nz = ring - nb["length"]
        bh = Profile(table["trunk"]["z"], [num(w) / 2 if num(w) else None for w in table["trunk"]["front_w"]])(nz)

        def nbk(z: float) -> float:  # the neck base's x ratio, eased in over `ease` mm from its bottom
            k = min(nb["max_ratio"], max(1.0, neck_base_half(z, ring, rh, bh, nb) / max(1.0, r["own_half"](z))))
            return 1.0 + (k - 1.0) * ramp((z - nz) / nb["ease"])
    ring_set = set(ring_idx)
    gd = fr.get("girdle")
    out = []
    for i, (p, a, f) in enumerate(zip(verts, wa, wf)):
        if i in ring_set:
            out.append(tuple(p))
            continue
        x, y, z = p
        # the trunk; x kept above the armpit, the neck's widths back over the 60 mm under the ring
        wx = 1.0 - ramp((z - za) / 40.0) * (1.0 if nb else 1.0 - ramp((z - (ring - 75.0)) / 15.0))
        tx = x * (1.0 + wx * (r["rx"](z) - 1.0))
        c = (r["f0"](z) + r["b0"](z)) / 2
        ty = map_y(y, c, r["f0"](z), r["b0"](z), r["f1"](z), r["b1"](z))
        if chest is not None:
            ty -= cxs(z) * round_x(abs(x), chest["centre_x"], chest["sigma_x"], chest["floor"]) \
                * ramp((c - y) / max(1.0, c - r["f0"](z)) * 1.6 - 0.3)
        # a leg
        ax, sg = abs(x), 1.0 if x >= 0 else -1.0
        lc = r["lc"](z)
        lx = sg * (lc + (ax - lc) * r["lr"](z))
        lcy = (r["lf0"](z) + r["lb0"](z)) / 2
        ly = map_y(y, lcy, r["lf0"](z), r["lb0"](z), r["lf1"](z), r["lb1"](z))
        t = ramp((z - (zc - 30.0)) / 40.0)
        bx, by = (1 - t) * lx + t * tx, (1 - t) * ly + t * ty
        keep = max(f, ankle_keep(z, fr)) * (1 - t)  # the feet as they are; the instep's part-shin vertices too
        bx, by = (1 - keep) * bx + keep * x, (1 - keep) * by + keep * y
        bz = z
        # an arm
        if a > 0:
            k = r["ak"](ax)
            wk = wrist_keep(ax, fr)
            k = 1.0 + (k - 1.0) * ramp((ax - (fr["armpit_u"] + ARM_ROOT[0])) / (ARM_ROOT[1] - ARM_ROOT[0]))                 * (1.0 - (ramp((ax - fr["wrist_u"]) / 40.0) if wk is None else wk))
            yc, zcen = r["ayc"](ax), r["azc"](ax)
            amx, amy, amz = x, yc + (y - yc) * k + ady, zcen + (z - zcen) * k
            bx, by, bz = (1 - a) * bx + a * amx, (1 - a) * by + a * amy, (1 - a) * bz + a * amz
        if gd and ady:  # D3g: the girdle follows the arms' forward move, easing toward the neck and under the armpit
            gs = girdle_share(ax, z, za, gd)
            if gs > 0.0:
                by += (1.0 - a) * gs * (ady - ((r["f1"](z) + r["b1"](z)) / 2 - c))
        lock = ramp((z - (ring - 30.0)) / 30.0)
        q = ((1 - lock) * bx + lock * x, (1 - lock) * by + lock * y, (1 - lock) * bz + lock * z)
        if nb and z > ring - nb["length"]:  # the neck base's slope, the trunk's share only
            q = (q[0] * (1.0 + (1.0 - a) * (nbk(z) - 1.0)), q[1], q[2])
        out.append(q)
    moves = [math.dist(p, q) for p, q in zip(verts, out)]
    return out, {"max_move_mm": round(max(moves), 2), "mean_move_mm": round(sum(moves) / len(moves), 2),
                 "arm_dy_mm": round(ady, 3),
                 "frame": {k: v for k, v in fr.items() if not isinstance(v, list)}}


def chest_trim(verts: list, weights: list, rows: list, chest: dict, sigma: float = CHEST_SIGMA) -> list:
    """The rounds' last step (D3e): the station fit's two passes leave the rounds' apex short of the table (the second
    pass maps the measured apex back to the line under them). Each trunk station's front error between the crease and
    the upper chest (`rows`: errors()'s trunk rows), smoothed along z, moves the rounds' front by its opposite, by the
    rounds' share across x and over the front half's depth; the arms and everything outside the band never move."""
    inside = [r for r in rows if chest["under_z"] < r["z"] < chest["top_z"] and r["front"] is not None]
    if not inside:
        return [tuple(p) for p in verts]
    zs = [chest["under_z"]] + [r["z"] for r in inside] + [chest["top_z"]]
    pe = Profile(zs, [0.0] + [r["front"] for r in inside] + [0.0], sigma=sigma, default=0.0)
    out = []
    for p, w in zip(verts, weights):
        x, y, z = p
        a = arm_share(w)
        if a >= 1.0 or not chest["under_z"] < z < chest["top_z"] or y >= 0:
            out.append(tuple(p))
            continue
        f = round_x(abs(x), chest["centre_x"], chest["sigma_x"], chest["floor"])
        d = ramp(-y / max(1.0, -chest["front"](z)) * 1.6 - 0.3)
        out.append((x, y - pe(z) * f * d * (1.0 - a), z))
    return out


def taubin(verts: list, edges: list, share: dict, rounds: int, lam: float = 0.5, mu: float = -0.53) -> list:
    """Taubin smoothing (a shrink-free Laplacian pair per round) of the vertices in `share` (index -> 0..1, how much
    of each step it takes); every other vertex stays."""
    nb = {i: [] for i in share}
    for a, b in edges:
        if a in nb:
            nb[a].append(b)
        if b in nb:
            nb[b].append(a)
    v = [tuple(p) for p in verts]
    for _ in range(rounds):
        for f in (lam, mu):
            new = list(v)
            for i, s in share.items():
                if not nb[i]:
                    continue
                n = len(nb[i])
                m = [sum(v[j][k] for j in nb[i]) / n for k in range(3)]
                new[i] = tuple(v[i][k] + f * s * (m[k] - v[i][k]) for k in range(3))
            v = new
    return v


def concept_top(table: dict, x: float, z_low: float, ring: float) -> float:
    """The concept's shoulder top over |x| in the front view: the highest station between z_low and the ring whose
    half width reaches x (the table's halves fall toward the ring), linear between stations; z_low where none."""
    t = table["trunk"]
    pts = [(z, num(w) / 2) for z, w in zip(t["z"], t["front_w"]) if z_low <= z <= ring and num(w) is not None]
    best = z_low
    for (z0, h0), (z1, h1) in zip(pts, pts[1:]):
        if h0 >= x >= h1 and h0 > h1:
            best = max(best, z0 + (z1 - z0) * (h0 - x) / (h0 - h1))
        elif h1 >= x:
            best = max(best, z1)
    return best


def shoulder_lift(verts: list, ring_idx: list, table: dict, sl: dict, bin_mm: float = 10.0,
                  edges: list | None = None) -> tuple[list, dict]:
    """B's shoulder tops raised in z toward the concept's higher slope (D3d; D3c's x widening of the neck base drew a
    valley between the neck's slope and the shoulder, a diagonal crease in the 3/4 views). Per |x| the body's top
    (the highest vertex in a `bin_mm` bin over the ring - `reach` mm) is filled to its outer envelope (no valley),
    then moved `share` of the way to the concept's top (`concept_top`), smoothed over x by `sigma`; the lift eases in
    over `x_in` mm past the ring's half width and out over `x_out` mm to `x_end`. Each vertex takes its x's lift
    times a smoothstep of its depth under the top over `depth` mm. The ring never moves.
    D3e: with `smooth_env` the lift is `want - env` against the envelope smoothed by `sigma` (the per-bin top, at
    about the vertex spacing, copied its noise into the lift: a knot and a dent on the shoulder top), and `taubin`
    rounds (with `edges`) then smooth the lifted band only, each vertex by its share of the lift."""
    ring = table["neck_ring"]["z"]
    rh = table["neck_ring"]["half_x"]
    z_low = ring - sl["reach"]
    top = {}
    for p in verts:
        if p[2] > z_low and abs(p[0]) >= rh:
            b = int(abs(p[0]) // bin_mm)
            top[b] = max(top.get(b, z_low), p[2])
    bins = sorted(b for b in top if (b + 0.5) * bin_mm <= sl["x_end"])
    xs = [(b + 0.5) * bin_mm for b in bins]
    own = [top[b] for b in bins]
    env = [max(own[i:]) for i in range(len(own))]  # the outer envelope: never lower than the shoulder outside it
    if sl.get("smooth_env"):
        env = smooth(xs, env, sl["sigma"])
    want = [e + sl["share"] * max(0.0, concept_top(table, x, z_low, ring) - e) for x, e in zip(xs, env)]
    base = env if sl.get("smooth_env") else own
    lift = Profile(xs, [w - o for w, o in zip(want, base)], sigma=sl["sigma"], default=0.0)
    topp = Profile(xs, env, sigma=sl["sigma"], default=z_low)
    keep = set(ring_idx)
    out, most = [], 0.0
    for i, p in enumerate(verts):
        ax = abs(p[0])
        if i in keep or p[2] <= z_low or ax < rh:
            out.append(tuple(p))
            continue
        k = ramp((ax - rh) / sl["x_in"]) * ramp((sl["x_end"] - ax) / sl["x_out"])
        d = max(0.0, topp(ax) - p[2])
        dz = lift(ax) * k * ramp(1.0 - d / sl["depth"])
        most = max(most, dz)
        out.append((p[0], p[1], p[2] + dz))
    rounds = sl.get("taubin", 0)
    if rounds and edges:
        share = {i: min(1.0, (q[2] - p[2]) / max(1.0, 0.25 * most)) for i, (p, q) in enumerate(zip(verts, out))
                 if q[2] - p[2] > 0.05}
        out = taubin(out, edges, share, rounds)
    return out, {"max_lift_mm": round(most, 2), "taubin": rounds if edges else 0,
                 "lift_mm": {round(x): round(lift(x) * ramp((x - rh) / sl["x_in"]) * ramp((sl["x_end"] - x) / sl["x_out"]), 1)
                             for x in xs[::2]}}


def armpit_u(verts: list, edges: list, weights: list, z: float) -> float:
    """Our armpit along |x|: the trunk's half width (arms left out) at the armpit's height."""
    wa = [arm_share(w) for w in weights]
    pts = sections(verts, edges, lambda a, b: wa[a] < 0.5 and wa[b] < 0.5, 2, [z])[0]
    return max(abs(p[0]) for p in pts)


def errors(verts: list, weights: list, edges: list, table: dict, bones: dict, au: float,
           chest: dict | None = None) -> dict:
    """The overlay error (built minus table, mm) per station: trunk front width, front and back; legs width, front
    and back; arms width. Stations the fit leaves alone by rule are marked, not counted."""
    wa = [arm_share(w) for w in weights]
    fr = frame_of(table, bones, au)
    m = measure(verts, edges, wa, fr)
    t, lg, ar = table["trunk"], table["legs"], table["arms"]
    rows = {"trunk": [], "legs": [], "arms": []}
    ring = fr["ring"]
    for z, w, f, b in zip(t["z"], t["front_w"], t["front_y"], t["back_y"]):
        if z not in m["trunk"]:
            continue
        x0, f0, b0 = m["trunk"][z]
        root = fr["armpit"] + 5 < z <= fr["armpit_table"] + 5  # B: the width there is our arm's root
        nbw = bool(fr["neck_base"]) and z >= fr["shoulder_top"]  # B: the ring row to the shoulder line
        rule = "neck taper" if z > ring - NECK_JOIN else "neck base (ring to shoulder line)" if nbw \
            else "shoulders (T arms)" if fr["armpit_table"] + 5 < z < (ring if fr["neck_base"] else ring - 60) \
            else "kept front" if keep_front(z, fr["keep_front"], 0.0) > 0 else ""
        rows["trunk"].append({"z": z, "w": _e(2 * x0, w), "front": None if rule == "kept front" else _e(f0, f),
                              "back": _e(b0, b), "rule": rule if rule != "kept front" else "front kept",
                              "w_skip": rule in ("neck taper", "shoulders (T arms)")
                              or rule.startswith("neck base") or root,
                              "w_rule": "arm root (our armpit to the table's)" if root else ""})
    for z, w, f, b in zip(lg["z"], lg["width"], lg["front_y"], lg["back_y"]):
        if z not in m["legs"]:
            continue
        xi, xo, f0, b0 = m["legs"][z]
        rule = "foot (kept)" if z < fr["ankle"] + 65 else ""
        kf = keep_front(z, fr["keep_front"], 0.0) > 0
        rows["legs"].append({"z": z, "w": _e(xo - xi, w), "front": None if kf else _e(f0, f), "back": _e(b0, b),
                             "rule": rule or ("front kept" if kf else "")})
    for s, u, w in zip(fr["arm_s"], fr["arm_u"], ar["width"]):
        if u not in m["arms"] or s > ar["s_wrist"]:
            continue
        z0, z1, _, _ = m["arms"][u]
        rule = "arm root (T rest)" if u < fr["armpit_u"] + ARM_ROOT[1] else ""
        rows["arms"].append({"s": s, "u": round(u, 1), "w": _e(z1 - z0, w), "rule": rule})
    return {"rows": rows, "summary": summarise(rows), "frame": {k: v for k, v in fr.items() if not isinstance(v, list)}}


def _e(built: float, want) -> float | None:
    want = num(want)
    return None if want is None else round(built - want, 1)


TARGET = {"trunk": 5.0, "legs": 3.0, "arms": 3.0}


def summarise(rows: dict) -> dict:
    """Per region and measure the worst counted error, its station and the stations over the target."""
    out = {}
    for reg, rs in rows.items():
        for key in ("w", "front", "back"):
            vals = [(r.get(key), r.get("z", r.get("s"))) for r in rs
                    if r.get(key) is not None and not r.get("rule") and not (key == "w" and r.get("w_skip"))]
            if not vals:
                continue
            worst = max(vals, key=lambda v: abs(v[0]))
            over = [st for v, st in vals if abs(v) > TARGET[reg]]
            out[f"{reg}.{key}"] = {"worst": worst[0], "at": worst[1], "n": len(vals), "over": over,
                                   "mean_abs": round(sum(abs(v) for v, _ in vals) / len(vals), 2)}
    return out


def neighbours(n: int, edges: list) -> list:
    """Per vertex its neighbours' indices (from the edge list)."""
    nb = [[] for _ in range(n)]
    for a, b in edges:
        nb[a].append(b)
        nb[b].append(a)
    return nb


def relax_moves(base: list, verts: list, edges: list, fixed: set, rounds: int, lam: float = 0.5,
                share: dict | None = None) -> list:
    """D3f: the fit's moves (verts - base, per vertex) diffused over the mesh, `rounds` Jacobi steps of `lam` toward
    the neighbours' mean move; the `fixed` vertices (the ring, the scaled hands and feet) keep theirs. The station
    maps are each smooth, but where they meet (the leg and trunk maps at the crotch, the arm share at the shoulder,
    the chest share, the lock under the ring, the shoulder lift) their moves change over one or two edges: a ridge or
    a line on the surface (the critic's bikini line, shoulder diagonal, waist band). Smoothing the moves rather than
    the positions keeps the body's own surface detail. `share` (index -> 0..1): only those vertices move, each
    by its share of the step (a zone's soft edge)."""
    nb = neighbours(len(verts), edges)
    d = [tuple(q[k] - p[k] for k in range(3)) for p, q in zip(base, verts)]
    free = [i for i in (share if share is not None else range(len(verts))) if i not in fixed and nb[i]]
    st = {i: lam * (share[i] if share is not None else 1.0) for i in free}
    for _ in range(rounds):
        new = list(d)
        for i in free:
            ns = nb[i]
            m = len(ns)
            new[i] = tuple(d[i][k] + st[i] * (sum(d[j][k] for j in ns) / m - d[i][k]) for k in range(3))
        d = new
    return [tuple(p[k] + e[k] for k in range(3)) for p, e in zip(base, d)]


def face_normal(verts: list, f) -> tuple:
    """A triangle's unit normal (zero for a degenerate one)."""
    a, b, c = (verts[i] for i in f)
    u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    ln = math.sqrt(sum(x * x for x in n))
    return tuple(x / ln for x in n) if ln > 0 else (0.0, 0.0, 0.0)


def sharp_edges(verts: list, faces: list, inside, deg: float) -> list:
    """The edges between two triangles whose normals turn more than `deg` degrees, both ends `inside` (a point ->
    bool); each as (degrees, (a, b))."""
    nm = [face_normal(verts, f) for f in faces]
    ef = {}
    for fi, f in enumerate(faces):
        for k in range(3):
            ef.setdefault(tuple(sorted((f[k], f[(k + 1) % 3]))), []).append(fi)
    out = []
    for e, fs in ef.items():
        if len(fs) == 2 and inside(verts[e[0]]) and inside(verts[e[1]]):
            c = sum(x * y for x, y in zip(nm[fs[0]], nm[fs[1]]))
            a = math.degrees(math.acos(max(-1.0, min(1.0, c))))
            if a > deg:
                out.append((a, e))
    return out


def crease_relax(verts: list, edges: list, faces: list, inside, deg: float, rounds: int, ring: int = 2,
                 lam: float = 0.5) -> tuple[list, dict]:
    """Art body-b-m8 step 4 (her inner knees' lines): the folds the fit sharpened, relaxed along the normal only.
    The vertices of every edge sharper than `deg` inside the zone take the full step, their `ring` rings of
    neighbours half; each round moves a vertex `lam` x its share of the way toward its neighbours' mean, projected on
    its area-weighted normal (no sliding across the surface, so the UVs and the outline's sizes stay)."""
    core = {i for _, e in sharp_edges(verts, faces, inside, deg) for i in e}
    nb = neighbours(len(verts), edges)
    share = {i: 1.0 for i in core}
    front = set(core)
    for _ in range(ring):
        front = {j for i in front for j in nb[i]} - set(share)
        share.update({i: 0.5 for i in front})
    vf = {}
    for fi, f in enumerate(faces):
        for i in f:
            vf.setdefault(i, []).append(fi)
    v = [tuple(p) for p in verts]
    for _ in range(rounds):
        new = list(v)
        for i, s in share.items():
            if not nb[i] or i not in vf:
                continue
            n = [0.0, 0.0, 0.0]
            for fi in vf[i]:  # the cross products' sum: the area-weighted normal
                a, b, c = (v[j] for j in faces[fi])
                u, w = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
                n = [n[0] + u[1] * w[2] - u[2] * w[1], n[1] + u[2] * w[0] - u[0] * w[2], n[2] + u[0] * w[1] - u[1] * w[0]]
            ln = math.sqrt(sum(x * x for x in n)) or 1.0
            n = [x / ln for x in n]
            m = [sum(v[j][k] for j in nb[i]) / len(nb[i]) for k in range(3)]
            dn = sum((m[k] - v[i][k]) * n[k] for k in range(3))
            new[i] = tuple(v[i][k] + lam * s * dn * n[k] for k in range(3))
        v = new
    after = sharp_edges(v, faces, inside, deg)
    return v, {"sharp_before": len(sharp_edges(verts, faces, inside, deg)), "sharp_after": len(after),
               "worst_after_deg": round(max((a for a, _ in after), default=0.0), 1), "vertices": len(share),
               "max_move_mm": round(max(math.dist(p, q) for p, q in zip(verts, v)), 2)}


def laplacian(verts: list, nb: list) -> list:
    """Per vertex its offset from its neighbours' mean (the umbrella operator; zero where it has none)."""
    out = []
    for i, ns in enumerate(nb):
        if not ns:
            out.append((0.0, 0.0, 0.0))
            continue
        m = len(ns)
        out.append(tuple(verts[i][k] - sum(verts[j][k] for j in ns) / m for k in range(3)))
    return out


def crease_map(base: list, verts: list, edges: list) -> list:
    """D3f: per vertex how much the fit changed the surface's local bend (mm): the length of the change of its
    umbrella offset from the body's own. A smooth fit (a slowly varying move) leaves it near zero; a line where two
    shaping regions meet stands out as a row of high values."""
    nb = neighbours(len(verts), edges)
    l0, l1 = laplacian(base, nb), laplacian(verts, nb)
    return [math.dist(a, b) for a, b in zip(l0, l1)]


def _periodic(pairs: list, a: float) -> float:
    """Linear interpolation of sorted (angle, value) pairs over the circle (radians)."""
    n = len(pairs)
    for k in range(n):
        a0, v0 = pairs[k]
        a1, v1 = pairs[(k + 1) % n]
        if k == n - 1:
            a1 += 2 * math.pi
        aa = a if a >= a0 else a + 2 * math.pi
        if a0 <= aa <= a1:
            return v0 + (v1 - v0) * (aa - a0) / max(1e-9, a1 - a0)
    return pairs[0][1]


def neck_flare(phi: float, nt: dict) -> float:
    """The outline's slope under the ring at the angle phi about the ring's centre (0 = +x, the side; -pi/2 = -y, the
    front): tan of the side's angle times cos^2 plus the front's or back's times sin^2 (degrees from vertical, + out
    going down)."""
    c2, s = math.cos(phi) ** 2, math.sin(phi)
    fb = nt["front_deg"] if s < 0 else nt["back_deg"]
    return c2 * math.tan(math.radians(nt["side_deg"])) + (1.0 - c2) * math.tan(math.radians(fb))


def neck_tangent(verts: list, weights: list, ring_idx: list, nt: dict) -> tuple[list, dict]:
    """D3f: the body leaves the ring at the head neck's own tangent (the critic's blocker: the fit flared the body
    out right under the ring, 27 to 38 degrees on A's sides, a turtleneck ledge against the head's neck). Over the
    `straight` mm under the ring every trunk vertex's distance from the ring's axis follows the ring's own outline
    widening at `neck_flare` (the heads' measured angles), then eases back to the fit's surface over `blend` mm (a
    smoothstep), so the outline turns into the shoulders' slope. Moved in xy only, by the trunk's share (1 - the arm
    share); the ring never moves."""
    ring = [verts[i] for i in ring_idx]
    rz = sum(p[2] for p in ring) / len(ring)
    cx, cy = sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    rad = sorted((math.atan2(p[1] - cy, p[0] - cx), math.hypot(p[0] - cx, p[1] - cy)) for p in ring)
    keep, depth = set(ring_idx), nt["straight"] + nt["blend"]
    out, most = [], 0.0
    for i, (p, w) in enumerate(zip(verts, weights)):
        k = rz - p[2]
        if i in keep or not 0.0 < k < depth:
            out.append(tuple(p))
            continue
        dx, dy = p[0] - cx, p[1] - cy
        phi, rho = math.atan2(dy, dx), math.hypot(dx, dy)
        want = _periodic(rad, phi) + k * neck_flare(phi, nt)
        share = (1.0 - ramp((k - nt["straight"]) / nt["blend"])) * (1.0 - arm_share(w))
        r1 = rho + share * (want - rho)
        most = max(most, abs(r1 - rho))
        f = r1 / max(1e-9, rho)
        out.append((cx + dx * f, cy + dy * f, p[2]))
    return out, {"max_move_mm": round(most, 2), "ring_z": round(rz, 2), "centre": [round(cx, 2), round(cy, 2)]}


NECK_FLARE_BAND = 70.0  # mm above the ring: the head's neck flares into it over this band (neck_flare_morph)
NECK_FLARE_A = 1.5  # flare_profile's slope at the ring (monotone for any a up to 3; 1.5: about 14 to 18 degrees here)


def flare_profile(u: float, a: float) -> float:
    """D3g: the head-side neck flare's weight on the ring at u (0 at the ring, 1 at the band's top): a cubic with
    g(0) = 1, g(1) = 0, g'(1) = 0 and g'(0) = -a, so the neck arrives at the ring with a slope (a = 0 is the
    smoothstep, vertical at the ring; monotone for any a from 0 to 3, g' = -3 (1 - u)^2 at a = 3; NECK_FLARE_A is
    1.5) and meets its own neck flat at the top
    of the band: an eased trumpet, not a cone."""
    u = min(1.0, max(0.0, u))
    return 1.0 - a * u + (2.0 * a - 3.0) * u * u + (2.0 - a) * u ** 3


def _sections(points: list, edges: list, zs: list, bins: int) -> list:
    """Per height in `zs` the outline's largest distance from the axis in each of `bins` angle bins (None where no
    edge crosses there), from the edges crossing that height; the angle bins about (0, 0)."""
    out = []
    for z in zs:
        r = [None] * bins
        for a, b in edges:
            pa, pb = points[a], points[b]
            if pa[2] != pb[2] and min(pa[2], pb[2]) <= z <= max(pa[2], pb[2]):  # a vertex on the height counts
                t = (z - pa[2]) / (pb[2] - pa[2])
                x, y = pa[0] + t * (pb[0] - pa[0]), pa[1] + t * (pb[1] - pa[1])
                k = int((math.atan2(y, x) % (2 * math.pi)) / (2 * math.pi) * bins) % bins
                rho = math.hypot(x, y)
                r[k] = rho if r[k] is None else max(r[k], rho)
        out.append(r)
    return out


def _fill(r: list) -> list:
    """A circular list's None gaps filled by linear interpolation between their known neighbours."""
    n, known = len(r), [i for i, v in enumerate(r) if v is not None]
    if not known:
        return [0.0] * n
    out = list(r)
    for i in range(n):
        if out[i] is None:
            lo = max((k for k in known if k < i), default=known[-1] - n)
            hi = min((k for k in known if k > i), default=known[0] + n)
            t = (i - lo) / (hi - lo)
            out[i] = r[lo % n] + t * (r[hi % n] - r[lo % n])
    return out


def neck_flare_morph(points: list, edges: list, ring: list, band: float, a: float, step: float = 2.5,
                     bins: int = 48) -> tuple[list, dict]:
    """D3g: a head's neck flared into the ring over `band` above it, one continuous neck (the manager's decision on
    D3f's collar: the heads' necks are about 76 mm across, the ring 113 x 106 mm; the assembler's 30 mm smoothstep (alien_char_build's NECK_BAND)
    pinched the neck in right above a ring-wide collar). The head's own neck under its waist (the narrowest outline
    from each angle above that height, up to the band's top) replaces the wider band an earlier weld left there, then
    each point's distance from the ring's axis is blended onto the ring's at its angle by `flare_profile` (weight 1 at
    the ring, 0 at the band's top): the neck leaves the ring at a slope and eases into its own neck. Points outside
    the band are kept; the bottom loop lies on the ring. `edges` index `points`; units as the points' (mm)."""
    rz = sum(p[2] for p in ring) / len(ring)
    cx, cy = sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    rad = sorted((math.atan2(p[1] - cy, p[0] - cx), math.hypot(p[0] - cx, p[1] - cy)) for p in ring)
    rel = [(p[0] - cx, p[1] - cy, p[2]) for p in points]
    n = int(math.ceil(band / step))
    ks = [min(band, max(0.05 * step, j * step)) for j in range(n + 1)]
    sec = [_fill(s) for s in _sections(rel, edges, [rz + k for k in ks], bins)]
    low = [list(s) for s in sec]  # the running minimum from the band's top down: the neck under its waist
    for j in range(n - 1, -1, -1):
        low[j] = [min(v, w) for v, w in zip(sec[j], low[j + 1])]

    def grid(tab: list, k: float, phi: float) -> float:
        j = min(n - 1, max(0, int(k / step)))
        tk = min(1.0, max(0.0, (k - ks[j]) / max(1e-9, ks[j + 1] - ks[j])))
        f = (phi % (2 * math.pi)) / (2 * math.pi) * bins - 0.5
        b0 = int(math.floor(f))
        tb = f - b0
        v = [(1 - tb) * row[b0 % bins] + tb * row[(b0 + 1) % bins] for row in (tab[j], tab[j + 1])]
        return (1 - tk) * v[0] + tk * v[1]

    out, most = [], 0.0
    for p, (dx, dy, z) in zip(points, rel):
        k = z - rz
        if not -1e-6 * band <= k < band:
            out.append(tuple(p))
            continue
        phi, rho = math.atan2(dy, dx), math.hypot(dx, dy)
        own = rho - max(0.0, grid(sec, k, phi) - grid(low, k, phi))
        g = flare_profile(k / band, a)
        r1 = g * _periodic(rad, phi) + (1.0 - g) * own
        most = max(most, abs(r1 - rho))
        f = r1 / max(1e-12, rho)
        out.append((cx + dx * f, cy + dy * f, p[2]))
    return out, {"band": band, "a": a, "max_move": round(most, 2)}
