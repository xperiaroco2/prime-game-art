"""The suit's drawing (art #439, Gate 1): plain Python, no Blender. From the spec (specs/suit_dims.toml,
garment_spec.py) and garment_spec_probe.py's rest dumps of body A (the chameleon package) and the axolotl package it
writes the blueprint sheets:
- sheet_front.png: the concept's front view | the spec over it | the spec over body A's flat render with the colour
  zones filled (tint, fixed dark, emissive) | the concept's three-quarter view as a guide (not measured);
- sheet_side.png, sheet_back.png: the spec over body A with the zones filled (the concept has no side or back view);
- sheet_details.png: the head joint (both heads' necks at their cuts inside the neck ring, from above, with the
  clearance) and the glove (the v8 hand from above, the wrist ring and the cuff);
- zones.json: each view's pixels per zone and the tint's share of the visible suit.

A triangle's zone comes from its centre on its T-pose rest (`zone_at`), the rules the spec's [zones] write in
words; the spec's sizes are drawn as lines over it.

    $PYTHON_BIN tools/blender/suit_drawing.py --spec specs/suit_dims.toml --body <alien_chameleon probe.json>
        --head2 <alien_axolotl probe.json> --out DIR
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import body_dims_geom as G
import body_drawing as D
import garment_drawing as GD
import garment_spec as S

PX = GD.PX
TOP = 200.0                  # the panels' top in cm (the chameleon's crest is at 193.8)
PANEL_H = int(TOP * PX) + 10
TINT, DARK, GLOW, HEAD = (192, 50, 46), (64, 64, 68), (250, 232, 180), (120, 190, 180)
ZONE_RGB = {"tint": TINT, "dark": DARK, "glow": GLOW, "head": HEAD}
SPEC_C, OPT = (20, 20, 20), (40, 90, 200)
ARM_Z_MIN = 119.0            # under this nothing is arm (its T-pose arms sit at 124-135)


def dims(spec: dict) -> dict:
    return {k: v["cm"] for k, v in spec["dims"].items()}


class Trunk:
    """Its trunk's half width (cm) by height from the rest sections, the arms cut off: over the armpit the width
    3 cm under it (its T-pose arm roots merge with the trunk's section there)."""

    def __init__(self, spec: dict, sec: S.Sections) -> None:
        lm = spec["body"]["landmarks_cm"]
        self.cap_z = lm["armpit"] - 3.0
        self.cache: dict[int, float] = {}
        self.sec = sec
        self.cap = self._raw(self.cap_z)

    def _raw(self, z: float) -> float:
        """All the section's points within 30 cm of the centre: the GLB's mesh is split at its UV seams, so one
        connected piece (trunk_x) can be a part of the trunk's ring only."""
        xs = [abs(q[0]) for q in self.sec.at(z / 100) if abs(q[0]) < 0.3]
        return max(xs) * 100 if xs else 0.0

    def mid_y(self, z: float) -> float:
        """Its trunk's mid-depth (cm) at z: the middle of the section's y run within 30 cm of the centre."""
        k = int(round(z * 2))
        if ("y", k) not in self.cache:
            ys = [q[1] for q in self.sec.at(k / 200) if abs(q[0]) < 0.3]
            self.cache[("y", k)] = (min(ys) + max(ys)) / 2 * 100 if ys else 0.0
        return self.cache[("y", k)]

    def hw(self, z: float) -> float:
        k = int(round(z * 2))
        if k not in self.cache:
            zz = k / 2
            self.cache[k] = self._raw(zz) if zz < self.cap_z else min(self.cap, self._raw(zz))
        return self.cache[k]


def zone_at(spec: dict, trunk: Trunk, p, head: bool, nx: float = 1.0) -> str:
    """The colour zone of a point (cm, its rest: x lateral, y back, z up) on the suit: tint, dark or glow; head for
    the head's own skin over the ring. nx: |x| of the surface's unit normal there: a side insert is the trunk's outer
    [zones] side_insert_reach_cm that faces sideways (|nx| at least 0.55), so it stays a strip where its hips flare."""
    d, lm = dims(spec), spec["body"]["landmarks_cm"]
    x, y, z = p
    ax = abs(x)
    yc = spec["heads"]["ring_centre_y"]
    in_ring = (x / (d["ring_outer_w"] / 2)) ** 2 + ((y - yc) / (d["ring_outer_d"] / 2)) ** 2 <= 1.0
    if d["ring_bottom_z"] <= z <= d["ring_top_z"] and in_ring:
        return "glow" if z >= d["ring_top_z"] - d["ring_glow_w"] else "dark"
    if head or z > d["ring_top_z"]:
        return "head"
    if ax >= d["shoulder_band_in_x"] and z >= ARM_Z_MIN:           # the arm, by its station along x
        rx0 = d["wrist_ring_x"] - d["wrist_ring_len"] / 2
        if ax < d["shoulder_band_out_x"]:
            return "dark"
        if ax < d["elbow_band_in_x"]:
            return "tint"
        if ax < d["elbow_band_out_x"]:
            return "dark"
        if ax < rx0:
            return "tint"
        if ax < rx0 + d["wrist_ring_len"]:
            return "glow" if abs(ax - d["wrist_ring_x"]) <= d["wrist_glow_w"] / 2 else "dark"
        return "dark"                                               # the glove
    if z >= d["chest_plate_top_z"]:
        return "dark"                                               # the collar
    if z >= d["guard_hem_z"]:
        if d["belt_bottom_z"] <= z <= d["belt_top_z"]:
            return "dark"
        if z < lm["armpit"] + 4 and ax > trunk.hw(z) - spec["zones"]["side_insert_reach_cm"] and nx >= 0.55                 and abs(y - trunk.mid_y(z)) <= d["side_insert_d"] / 2:
            return "dark"                                           # the side inserts, armpit to the hem
        return "tint"
    if z >= d["hip_band_bottom_z"]:
        return "dark"
    if z >= d["knee_band_top_z"]:
        return "tint"
    if z >= d["knee_band_bottom_z"]:
        return "dark"                                               # the knee band and pad
    if z >= d["boot_top_z"]:
        return "tint"
    return "dark"                                                   # the boot


def suit_colours(spec: dict, probe: dict, mesh: str, trunk: Trunk) -> dict:
    """Per triangle of the body mesh its (colour, zone) by its centre's zone."""
    m = next(m for m in probe["meshes"] if m["name"] == mesh)
    hm = {i for i, n in enumerate(m["materials"]) if "static" in n}
    vs, out = m["vertices"], []
    for t in m["tris"]:
        a, b, e = vs[t[0]], vs[t[1]], vs[t[2]]
        c = tuple((a[i] + b[i] + e[i]) / 3 * 100 for i in range(3))
        u = [b[i] - a[i] for i in range(3)]
        w = [e[i] - a[i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        ln = math.sqrt(sum(q * q for q in n)) or 1.0
        zn = zone_at(spec, trunk, c, t[3] in hm, abs(n[0]) / ln)
        out.append((ZONE_RGB[zn], zn))
    return {mesh: out}


# --- the spec's lines (u across the view, z up, cm) ---------------------------------------------------------------

def rect(u0, u1, z0, z1):
    return [(u0, z0), (u1, z0), (u1, z1), (u0, z1), (u0, z0)]


def lines(spec: dict, sec: S.Sections, trunk: Trunk, view: str, legc=None, arms: bool = True):
    """(colour, dashed, polyline) and callouts [(z, text)] for one view."""
    d, lm = dims(spec), spec["body"]["landmarks_cm"]
    out, notes = [], []

    def poly(pts, c=SPEC_C, dashed=False):
        out.append((c, dashed, pts))
    legc = legc or (lambda z: GD.leg_centre(sec, z))
    rt, rb = d["ring_top_z"], d["ring_bottom_z"]
    cut = lm["head_cut"]
    if view in ("front", "back"):
        sg = 1 if view == "front" else -1
        poly(rect(-d["ring_outer_w"] / 2, d["ring_outer_w"] / 2, rb, rt))
        poly([(-d["ring_inner_w"] / 2, rt), (d["ring_inner_w"] / 2, rt)], OPT, True)
        poly([(-8, cut), (8, cut)], OPT, True)
        notes += [(rt, f"RING {rb:.1f}-{rt:.1f} W {d['ring_outer_w']:.1f} IN {d['ring_inner_w']:.1f}"),
                  (cut, f"HEAD CUT {cut:.1f} (DASHED)")]
        pt, pb, pw = d["chest_plate_top_z"], d["chest_plate_bottom_z"], d["chest_plate_w"]
        if view == "front":
            poly([(-trunk.hw(pt), pt), (trunk.hw(pt), pt)])
            poly([(-pw / 2, pb), (-pw / 2, lm["armpit"] - 3), (-trunk.hw(pt) - 1, pt)])
            poly([(pw / 2, pb), (pw / 2, lm["armpit"] - 3), (trunk.hw(pt) + 1, pt)])
            poly([(-pw / 2, pb), (pw / 2, pb)])
            notes += [(pt, f"CHEST PLATE {pb:.1f}-{pt:.1f} W {pw:.1f}"), (pb, "PLATE HEM / SOFT MIDRIFF")]
            bw, bh = d["buckle_w"], d["buckle_h"]
            bc = (d["belt_top_z"] + d["belt_bottom_z"]) / 2
            poly(rect(-bw / 2, bw / 2, bc - bh / 2, bc + bh / 2))
        else:
            ut, ub, uw = d["back_unit_top_z"], d["back_unit_bottom_z"], d["back_unit_w"]
            poly(rect(-uw / 2, uw / 2, ub, ut))
            notes += [(ut, f"BACK UNIT {ub:.1f}-{ut:.1f} W {uw:.1f} T {d['back_unit_t']:.1f}")]
        bw = d["belt_w"]
        poly(rect(-bw / 2, bw / 2, d["belt_bottom_z"], d["belt_top_z"]))
        notes += [(d["belt_top_z"], f"BELT {d['belt_bottom_z']:.1f}-{d['belt_top_z']:.1f} W {bw:.1f}")]
        hw, hz = d["guard_hem_w"], d["guard_hem_z"]
        poly([(-bw / 2, d["guard_top_z"]), (-hw / 2, hz), (hw / 2, hz), (bw / 2, d["guard_top_z"])])
        notes += [(hz, f"GUARD HEM {hz:.1f} LEVEL, W {hw:.1f}"),
                  (d["hip_band_bottom_z"], f"HIP BAND {d['hip_band_bottom_z']:.1f}-{hz:.1f}")]
        for s in (-1, 1):
            c = lambda z: legc(z) * s * sg                                 # noqa: E731
            zt = lm["crotch"] - 3
            poly([(c(zt) - d["thigh_shell_w"] / 2, zt), (c(zt) + d["thigh_shell_w"] / 2, zt)])
            poly([(c(d["hip_band_bottom_z"]) - d["thigh_shell_w"] / 2 - 0.5, d["hip_band_bottom_z"]),
                  (c(d["hip_band_bottom_z"]) + d["thigh_shell_w"] / 2 + 0.5, d["hip_band_bottom_z"])])
            k = c(lm["knee"])
            poly(rect(k - d["knee_pad_w"] / 2, k + d["knee_pad_w"] / 2, d["knee_pad_bottom_z"], d["knee_pad_top_z"]))
            for z in (d["knee_band_top_z"], d["knee_band_bottom_z"]):
                poly([(k - 6.5, z), (k + 6.5, z)], OPT, True)
            cz = lm["calf_z"]
            poly([(c(cz) - d["calf_shell_w"] / 2, cz), (c(cz) + d["calf_shell_w"] / 2, cz)])
            bt = d["boot_top_z"]
            poly([(c(bt) - 4.5, bt), (c(bt) + 4.5, bt)])
            poly([(c(bt) - 4.5, bt - d["boot_cuff_h"]), (c(bt) + 4.5, bt - d["boot_cuff_h"])], OPT, True)
            az = lm["ankle"] + 4
            poly([(c(az) - d["boot_shaft_w"] / 2, az), (c(az) + d["boot_shaft_w"] / 2, az)])
            poly([(c(2) - d["boot_w"] / 2 + 3.6 * s * sg, d["boot_rim_h"]),
                  (c(2) + d["boot_w"] / 2 + 3.6 * s * sg, d["boot_rim_h"])])
        notes += [(lm["crotch"] - 3, f"THIGH SHELL W {d['thigh_shell_w']:.1f}"),
                  (d["knee_pad_top_z"], f"KNEE PAD {d['knee_pad_bottom_z']:.1f}-{d['knee_pad_top_z']:.1f} W {d['knee_pad_w']:.1f}"),
                  (d["knee_band_bottom_z"], f"KNEE BAND {d['knee_band_bottom_z']:.1f}-{d['knee_band_top_z']:.1f}"),
                  (lm["calf_z"], f"CALF SHELL W {d['calf_shell_w']:.1f}"),
                  (d["boot_top_z"], f"BOOT TOP {d['boot_top_z']:.1f} CUFF {d['boot_cuff_h']:.1f}"),
                  (d["boot_rim_h"], f"BOOT W {d['boot_w']:.1f} RIM {d['boot_rim_h']:.1f}")]
        if arms:
            az = lm["arm_z"]
            for s in (-1, 1):
                for x, h, dash in ((d["shoulder_band_in_x"], 10.5, False), (d["shoulder_band_out_x"], d["upper_arm_shell_h"], False),
                                   (d["elbow_band_in_x"], d["upper_arm_shell_h"], False),
                                   (d["elbow_band_out_x"], d["forearm_shell_h"], False),
                                   (d["glove_cuff_x"], 9.0, True),
                                   (d["wrist_ring_x"] - d["wrist_ring_len"] / 2, d["wrist_ring_inner_h"] + 2 * d["wrist_ring_t"], False),
                                   (d["wrist_ring_x"] + d["wrist_ring_len"] / 2, d["wrist_ring_inner_h"] + 2 * d["wrist_ring_t"], False)):
                    poly([(s * x, az - h / 2), (s * x, az + h / 2)], OPT if dash else SPEC_C, dash)
            notes += [(az + 6, f"ARM: BANDS {d['shoulder_band_in_x']:.0f}-{d['shoulder_band_out_x']:.0f}, "
                               f"{d['elbow_band_in_x']:.0f}-{d['elbow_band_out_x']:.0f} CM OUT"),
                      (az + 3, f"WRIST RING {d['wrist_ring_x']:.1f} L {d['wrist_ring_len']:.1f}; GLOVE CUFF {d['glove_cuff_x']:.1f}")]
        return out, notes
    # side: u = y (its front on the left)
    yc = spec["heads"]["ring_centre_y"]
    poly(rect(yc - d["ring_outer_d"] / 2, yc + d["ring_outer_d"] / 2, rb, rt))
    poly([(yc - d["ring_inner_d"] / 2, rt), (yc + d["ring_inner_d"] / 2, rt)], OPT, True)
    poly([(-6, cut), (14, cut)], OPT, True)
    notes += [(rt, f"RING D {d['ring_outer_d']:.1f} IN {d['ring_inner_d']:.1f}"), (cut, f"HEAD CUT {cut:.1f}")]
    pt, pb = d["chest_plate_top_z"], d["chest_plate_bottom_z"]
    zs = [pb + i * (pt - pb) / 20 for i in range(21)]
    fr = {z: GD.profile(sec, z)[0] for z in zs}
    peak = min(fr.values()) - d["chest_plate_standoff"] - d["plate_t"]
    zp = min(zs, key=lambda z: fr[z])
    arc = []                                   # one convex arc: the peak's line, eased to the skin + 0.4 at the ends
    for z in zs:
        t = (z - zp) / ((pt - zp) if z > zp else (zp - pb))
        arc.append((min(fr[z] - 0.4 - d["plate_t"], peak + 3.0 * t * t), z))
    poly(arc)
    notes += [(zp, f"PLATE: ONE ARC, {d['chest_plate_standoff']:.1f} OFF AT {zp:.1f}")]
    ut, ub = d["back_unit_top_z"], d["back_unit_bottom_z"]
    bk = max(GD.profile(sec, z)[1] for z in (ut, ub, (ut + ub) / 2)) + d["suit_t"]
    poly(rect(bk, bk + d["back_unit_t"], ub, ut))
    notes += [(ut, f"BACK UNIT T {d['back_unit_t']:.1f}")]
    hz = d["guard_hem_z"]
    f0, b0 = GD.profile(sec, hz, half=20)
    mid = (f0 + b0) / 2
    poly([(mid - d["guard_hem_d"] / 2, hz), (mid + d["guard_hem_d"] / 2, hz)])
    for z in (d["belt_top_z"], d["belt_bottom_z"]):
        f1, b1 = GD.profile(sec, z)
        poly([(f1 - 1.0, z), (b1 + 1.0, z)])
    notes += [(hz, f"GUARD HEM D {d['guard_hem_d']:.1f}"), (d["belt_top_z"], "BELT")]
    k = lm["knee"]
    kf = min(q[1] for q in sec.at(k / 100) if q[0] > 0.02) * 100
    poly([(kf - 1.5, d["knee_pad_bottom_z"]), (kf - 1.5, d["knee_pad_top_z"])])
    notes += [(d["knee_pad_top_z"], "KNEE PAD 1.5 OFF THE KNEE")]
    heel = lm["foot_l"] + lm["foot_toe_y"]
    poly([(lm["foot_toe_y"] - 0.5, d["boot_rim_h"]), (heel + 0.5, d["boot_rim_h"])])
    poly([(lm["foot_toe_y"] - 0.5, 0), (lm["foot_toe_y"] - 0.5, 5)])
    poly([(heel + 0.5, 0), (heel + 0.5, d["boot_top_z"])])
    notes += [(d["boot_rim_h"], f"BOOT L {d['boot_l']:.1f}, SOLE AT ITS SOLE")]
    return out, notes


# --- the sheets ---------------------------------------------------------------------------------------------------

def body_panel(cv, spec, probe, mesh, sec, trunk, view, x0, oy, u0, w, tri):
    tags = []
    img = GD.render(probe, view, u0, w, PANEL_H, {}, tri, tags, TOP, only=[mesh])
    count = {}
    for yy, row in enumerate(img):
        for xx, p in enumerate(row):
            if p is not D.PAPER:
                cv.dot(x0 + xx, oy + yy, p)
                count[tags[yy][xx]] = count.get(tags[yy][xx], 0) + 1
    ls, notes = lines(spec, sec, trunk, view)

    def tf(u, z):
        return x0 + (u - u0) * PX, oy + (TOP - z) * PX
    GD.draw_lines(cv, ls, tf, 1)
    return tf, notes, count


def callouts(cv, notes, tf, xr):
    used = []
    for z, text in sorted(notes, key=lambda n: -n[0]):
        _, y = tf(0, z)
        ty = int(y) - 6
        while any(abs(ty - u) < 16 for u in used):
            ty += 16
        used.append(ty)
        cv.line((xr - 8, y), (xr + 6, ty + 6), D.DIM, 0)
        cv.text(xr + 8, ty, text, c=D.DIM, k=1 if len(text) > 30 else 2)


def ticks(cv, lm, tf, x0):
    for name in S.HEIGHTS + ("head_cut",):
        _, y = tf(0, lm[name])
        cv.line((x0 - 22, y), (x0 - 4, y), D.RING, 0)
        cv.text(x0 - 26 - 6 * len(name[:5]), int(y) - 4, name[:5], c=D.RING, k=1)


def legend(cv, x, y):
    for i, (zn, c) in enumerate((("TINT (PLAYER COLOUR)", TINT), ("FIXED DARK", DARK), ("EMISSIVE", GLOW))):
        for yy in range(12):
            cv.line((x + i * 330, y + yy), (x + i * 330 + 24, y + yy), c, 0)
        cv.text(x + i * 330 + 32, y, zn, k=2)


def front_sheet(spec, probe, mesh, sec, trunk, tri, crow, out: Path) -> dict:
    c, lm = spec["concept"], spec["body"]["landmarks_cm"]
    box, gbox = c["boxes"]["front"], c["boxes"]["guide"]
    f = (lm["shoulder_top"] - lm["sole"]) * PX / (c["rows"]["sole"] - c["rows"]["shoulder_top"])
    cw, gw = int((box[2] - box[0]) * f), int((gbox[2] - gbox[0]) * f)
    u0, bw, callw = -100.0, int(200 * PX), 330
    W = 30 + cw + 30 + cw + callw + bw + callw + gw + 30
    cv = D.Canvas(W, PANEL_H + 110)
    oy = 80
    sole_y = oy + (TOP - lm["sole"]) * PX
    oy_c = sole_y - (c["rows"]["sole"] - box[1]) * f
    xs = [30, 60 + cw, 60 + 2 * cw + callw, 60 + 2 * cw + 2 * callw + bw]
    cv.text(30, 12, "SUIT SPEC (ART 439, GATE 1) - FRONT - concept | spec over the concept | spec over body A "
                    "(5 PX/CM, zones filled) | guide: three-quarter", k=2)
    cv.text(30, 34, "black: the spec   blue dashed: the head cut, ring openings, band edges, glove cuff   "
                    "cm on body A (T-pose rest)", k=2)
    legend(cv, 30, 54)
    for i in (0, 1):
        cv.blit(crow, box, (xs[i], int(oy_c)), f, fade=0.0 if i == 0 else 0.25)
    cv.blit(crow, gbox, (xs[3], int(sole_y - (c["rows"]["sole"] - gbox[1]) * f)), f, fade=0.0)
    cv.text(xs[3], oy - 18, "GUIDE ONLY: NOT MEASURED", c=D.DIM, k=2)
    offs = [o / c["px_per_cm"] for o in c["leg_cx_px"]["front"]]
    zs = (lm["crotch"] - 3, lm["knee"], spec["dims"]["boot_top_z"]["cm"])

    def legc(z):
        if z >= zs[0]:
            return offs[0]
        if z >= zs[1]:
            return offs[1] + (offs[0] - offs[1]) * (z - zs[1]) / (zs[0] - zs[1])
        return offs[2] + (offs[1] - offs[2]) * max(0.0, z - zs[2]) / (zs[1] - zs[2])
    ls_c, notes_c = lines(spec, sec, trunk, "front", legc=legc, arms=False)
    cm_to_c = GD.concept_map(spec, "front")

    def on_concept(u, z):
        col, row = cm_to_c(u, z)
        return xs[1] + (col - box[0]) * f, oy_c + (row - box[1]) * f
    GD.draw_lines(cv, ls_c, on_concept, 1)
    ticks(cv, lm, on_concept, xs[1])
    callouts(cv, notes_c, on_concept, xs[1] + cw)
    tf, notes, count = body_panel(cv, spec, probe, mesh, sec, trunk, "front", xs[2], oy, u0, bw, tri)
    ticks(cv, lm, tf, xs[2])
    callouts(cv, notes, tf, xs[2] + bw)
    cv.save(out)
    return count


def plain_sheet(spec, probe, mesh, sec, trunk, tri, view, out: Path) -> dict:
    lm = spec["body"]["landmarks_cm"]
    u0, bw = (-100.0, int(200 * PX)) if view != "side" else (-35.0, int(70 * PX))
    W = 60 + bw + 520
    cv = D.Canvas(W, PANEL_H + 110)
    oy = 80
    cv.text(30, 12, f"SUIT SPEC (ART 439, GATE 1) - {view} - spec over body A (5 PX/CM), zones filled; "
                    "the concept has no " + view + " view", k=2)
    cv.text(30, 34, "from its left, its front on the left" if view == "side" else "seen from behind", k=2)
    legend(cv, 30, 54)
    tf, notes, count = body_panel(cv, spec, probe, mesh, sec, trunk, view, 60, oy, u0, bw, tri)
    ticks(cv, lm, tf, 60)
    callouts(cv, notes, tf, 60 + bw)
    cv.save(out)
    return count


def neck_clearance(spec: dict, probe: dict, mesh: str) -> dict:
    """A head's neck section 0.5 cm over its cut against the ring's inner ellipse: the least radial gap (cm)."""
    d, h = dims(spec), spec["heads"]
    lmx = S.limb_landmarks(probe, mesh)
    sec = S.Sections(probe, [mesh])
    box = S.piece_box(sec, (lmx["head_cut"] + 0.5) / 100, (0, h["ring_centre_y"] / 100, 0))
    pts = [q for c in sec.pieces((lmx["head_cut"] + 0.5) / 100) for q in c
           if box[0][0] - 1e-6 <= q[0] <= box[0][1] + 1e-6 and box[1][0] - 1e-6 <= q[1] <= box[1][1] + 1e-6]
    a, b = d["ring_inner_w"] / 2, d["ring_inner_d"] / 2
    gaps = []
    for q in pts:
        x, y = q[0] * 100, q[1] * 100 - h["ring_centre_y"]
        r = math.hypot(x, y)
        ang = math.atan2(y, x)
        re = 1 / math.sqrt((math.cos(ang) / a) ** 2 + (math.sin(ang) / b) ** 2)
        gaps.append(re - r)
    return {"cut_cm": lmx["head_cut"], "min_gap_cm": round(min(gaps), 2), "neck_w": lmx["neck_w"],
            "neck_d": lmx["neck_d"], "pts": [(q[0] * 100, q[1] * 100) for q in pts]}


def details_sheet(spec, probe, mesh, probe2, mesh2, out: Path) -> dict:
    d, h = dims(spec), spec["heads"]
    k = 14
    cv = D.Canvas(1500, 720)
    cv.text(30, 12, "SUIT SPEC (ART 439, GATE 1) - DETAILS: the head joint and the glove, from above", k=2)
    cx, cy = 330, 380
    cv.text(30, 40, "HEAD JOINT: the necks 0.5 cm over each head's cut; ring inner (black) and outer (grey)", k=1)

    def ell(a, b, col):
        P = [(cx + a * math.cos(t / 64 * 2 * math.pi) * k, cy + (b * math.sin(t / 64 * 2 * math.pi)) * k)
             for t in range(65)]
        cv.poly(P, col, 1)
    ell(d["ring_outer_w"] / 2, d["ring_outer_d"] / 2, (150, 150, 150))
    ell(d["ring_inner_w"] / 2, d["ring_inner_d"] / 2, SPEC_C)
    res = {}
    for name, pr, m, col in (("chameleon", probe, mesh, (40, 140, 60)), ("axolotl", probe2, mesh2, OPT)):
        nc = neck_clearance(spec, pr, m)
        for x, y in nc.pop("pts"):
            cv.dot(int(cx + x * k), int(cy + (y - h["ring_centre_y"]) * k), col, 1)
        res[name] = nc
    cv.text(30, 640, f"CHAMELEON (GREEN): CUT {res['chameleon']['cut_cm']:.2f}, NECK {res['chameleon']['neck_w']:.2f} X "
                     f"{res['chameleon']['neck_d']:.2f}, LEAST GAP {res['chameleon']['min_gap_cm']:.2f} CM", k=1)
    cv.text(30, 656, f"AXOLOTL (BLUE): CUT {res['axolotl']['cut_cm']:.2f} ON HER BODY, NECK {res['axolotl']['neck_w']:.2f} X "
                     f"{res['axolotl']['neck_d']:.2f}, LEAST GAP {res['axolotl']['min_gap_cm']:.2f} CM", k=1)
    cv.text(30, 672, f"RING IN {d['ring_inner_w']:.1f} X {d['ring_inner_d']:.1f}, OUT {d['ring_outer_w']:.1f} X "
                     f"{d['ring_outer_d']:.1f}, CENTRE Y {h['ring_centre_y']:.1f}; FRONT UP", k=1)
    # the glove: its left hand from above (x along the arm, y its depth; front down)
    m = next(m for m in probe["meshes"] if m["name"] == mesh)
    gx, gy, kg = 760, 380, 14
    x0 = d["glove_cuff_x"] - 3
    cv.text(720, 40, "GLOVE: its left hand from above (dots), the wrist ring and the cuff; front up", k=1)
    for v in m["vertices"]:
        x, y = v[0] * 100, v[1] * 100
        if x > x0 and v[2] > 1.15:
            cv.dot(int(gx + (x - x0) * kg), int(gy + y * kg), DARK, 0)
    for xx, col, dash in ((d["glove_cuff_x"], OPT, True), (d["wrist_ring_x"] - d["wrist_ring_len"] / 2, SPEC_C, False),
                          (d["wrist_ring_x"] + d["wrist_ring_len"] / 2, SPEC_C, False)):
        X = gx + (xx - x0) * kg
        for t in range(0, 300, 6 if dash else 1):
            cv.dot(int(X), int(gy - 150 + t), col, 0)
    cv.text(720, 640, f"GLOVE = THE V8 HAND'S SURFACE + {d['glove_t']:.2f} CM ALONG ITS NORMALS: SAME BONES, WEIGHTS, TAPER", k=1)
    cv.text(720, 656, f"CUFF {d['glove_cuff_x']:.1f} (DASHED) UNDER THE WRIST RING {d['wrist_ring_x'] - d['wrist_ring_len'] / 2:.1f}-"
                      f"{d['wrist_ring_x'] + d['wrist_ring_len'] / 2:.1f}, RING IN {d['wrist_ring_inner_d']:.1f} X {d['wrist_ring_inner_h']:.1f}", k=1)
    cv.save(out)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--body", required=True, help="garment_spec_probe.py's dump of body A (the chameleon package)")
    ap.add_argument("--head2", required=True, help="the dump of the axolotl package (her head's neck)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--views", default="front,side,back")
    a = ap.parse_args()
    spec = S.load_spec(a.spec)
    bad = S.check_spec(spec)
    if bad:
        raise SystemExit("spec: " + "; ".join(bad))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    mesh, mesh2 = spec["body"]["mesh"], spec["heads"]["axolotl_mesh"]
    probe, probe2 = S.load_probe(a.body), S.load_probe(a.head2)
    sec = S.Sections(probe, [mesh])
    trunk = Trunk(spec, sec)
    tri = suit_colours(spec, probe, mesh, trunk)
    counts = {}
    for v in a.views.split(","):
        if v == "front":
            _, _, crow = G.read_png(spec["garment"]["concept"])
            counts[v] = front_sheet(spec, probe, mesh, sec, trunk, tri, crow, out / "sheet_front.png")
        else:
            counts[v] = plain_sheet(spec, probe, mesh, sec, trunk, tri, v, out / f"sheet_{v}.png")
        print("sheet:", out / f"sheet_{v}.png", counts[v])
    necks = details_sheet(spec, probe, mesh, probe2, mesh2, out / "sheet_details.png")
    tot = {z: sum(c.get(z, 0) for c in counts.values()) for z in ("tint", "dark", "glow")}
    suit = sum(tot.values()) or 1
    share = {z: round(n / suit, 3) for z, n in tot.items()}
    per_view = {v: round(c.get("tint", 0) / max(1, sum(c.get(z, 0) for z in ("tint", "dark", "glow"))), 3)
                for v, c in counts.items()}
    res = {"pixels": counts, "share": share, "tint_share_per_view": per_view, "necks": necks}
    (out / "zones.json").write_text(json.dumps(res, indent=1), encoding="utf-8", newline="\n")
    print("share:", share, "per view:", per_view)
    print("necks:", necks)


if __name__ == "__main__":
    main()
