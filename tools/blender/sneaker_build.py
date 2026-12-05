"""The code-built canvas sneakers inside Blender (art #196, S1): clothes_dress.py --sneakers puts them in place of
the fit's Meshy shoes. The maths (the foot's frame, the outline, the opening, the rings, the tongue, eyelets, laces
and bow, the bend's weights, the toes' cap) is sneaker_geom.py's; here:
- `feet`: each foot's points (the body's vertices mostly on Foot and Toes) and the two bones' heads at rest;
- `shoes`: one mesh "shoes" for the pair, each shoe built in its own foot's frame from both feet's measures (so the
  pair is symmetric), weighted Foot behind the ball and Toes past it (a short blend), skinned on the armature;
- `material`: one surface, "sneaker_canvas": a 2048x1024 albedo painted per UV zone (the canvas with a fine weave,
  the rubber sole with its foxing stripe, the cream stitching along the sole and the collar, the white laces, the
  silver eyelets), a normal map (the weave, the stitches, the band, the sole's tread), roughness 0.85;
- `clearance`: the foot's vertices against the built shoe (signed distance along the shoe's normal);
- `cap_toes`: every action's Toes rotation keys capped (sneaker_geom.cap_quat) from the anim set's [toes_cap].
"""
from __future__ import annotations

import math
import sys
import tomllib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sneaker_geom as G  # noqa: E402

IMG_W, IMG_H = 2048, 1024
CANVAS = (0.84, 0.81, 0.73)  # sRGB, off-white canvas (E1j: a warmer cream; E1j3: a touch greyer, apart from the
                             # rubber at full-body distance)
RUBBER = (0.985, 0.983, 0.975)
STRIPE = (0.09, 0.12, 0.27)  # the foxing's navy lines (E1j3: darker)
EDGE = (0.70, 0.71, 0.73)  # the outsole's grey bottom edge
CAP_EDGE = None  # art #199 r12 R: the toe cap's edge line (None: EDGE, the outsole's edge grey; lighter: a soft step)
EDGE_TOP = (0.64, 0.64, 0.66)  # the rubber's top edge, where the canvas starts (E1j3: darker, the line reads)
STITCH = (0.78, 0.75, 0.67)
LACE = (0.99, 0.985, 0.975)  # E1j3: whiter than the greyer canvas
EYELET = (0.58, 0.60, 0.64)  # art #199 r12 K: cold steel grommets (the concept's grey rings): the rolled top
                             # shades from EYELET_HI at its outer edge to this at the hole, the wall darker
EYELET_HI = (0.80, 0.81, 0.84)
EYELET_HOLE = (0.05, 0.05, 0.06)
TREAD = (0.80, 0.78, 0.73)
PAINT = ("CANVAS", "RUBBER", "STRIPE", "EDGE", "CAP_EDGE", "EDGE_TOP", "STITCH", "LACE", "EYELET", "EYELET_HI", "EYELET_HOLE",
         "TREAD", "LINING")  # configure()'s keys
STRIPE_MM = 3.4  # the stripe's height (E1j3: 2.4 -> 3.4, it reads at full-body distance)
STRIPE_HI_MM = (6.0, 3.2)  # E1j2: the upper navy line under the rubber's top: its middle's depth, its height


FRONT_CLEAR = 0.003  # E1j2: the leg's front skin flattened this far behind the tongue's back
SECT_Z = 0.2  # E1: the collar's section points: any Foot, Toes or LowerLeg weight under this height (m)


def feet(body, arm, min_w: float = 0.5) -> dict:
    """Per side ("Left", "Right") the foot's world points at rest (Foot + Toes weight min_w and over: the outline),
    the section points (E1: any Foot, Toes or LowerLeg weight under SECT_Z: the collar and the rim) and the Foot and
    Toes heads."""
    gn = {g.index: g.name for g in body.vertex_groups}
    out = {}
    for side in ("Left", "Right"):
        names = (side + "Foot", side + "Toes")
        legs = names + (side + "LowerLeg",)
        pts = [tuple(body.matrix_world @ v.co) for v in body.data.vertices
               if sum(g.weight for g in v.groups if gn.get(g.group, "") in names) >= min_w]
        sect = [p for p in (tuple(body.matrix_world @ v.co) for v in body.data.vertices
                            if any(g.weight > 0.0 and gn.get(g.group, "") in legs for g in v.groups)) if p[2] < SECT_Z]
        if len(pts) < 50:
            raise ValueError(f"{side}: only {len(pts)} foot vertices")
        bones = {n: tuple(arm.matrix_world @ arm.data.bones[n].head_local) for n in names}
        out[side] = {"pts": pts, "sect": sect, "foot": bones[names[0]], "toes": bones[names[1]]}
    return out


def configure(spec: str) -> G.Params:
    """art #199 r12 J (clothes_dress.py --sneaker): 'key=value,...' -> the Params with those fields replaced (a
    tuple's parts joined by '/'); a key naming one of this module's paint colours (canvas, stripe, ...) sets that
    colour (sRGB r/g/b) for the paint. An unknown key is an error."""
    import dataclasses
    p, fields = G.Params(), {f.name: f for f in dataclasses.fields(G.Params)}
    for item in filter(None, (s.strip() for s in spec.split(","))):
        k, _, v = item.partition("=")
        k = k.strip()
        if k == "profile":  # r12 L: a spec's traced side profile ([shoe_profile]), its path from the repo's root
            p = dataclasses.replace(p, profile=G.SP.load(Path(__file__).resolve().parents[2] / v.strip()))
            continue
        vals = tuple(float(x) for x in v.split("/"))
        if k in fields:
            cur = getattr(p, k)
            val = vals if isinstance(cur, tuple) else (int(vals[0]) if isinstance(cur, int) else vals[0])
            p = dataclasses.replace(p, **{k: val})
        elif k.upper() in PAINT and len(vals) == 3:
            globals()[k.upper()] = vals
        else:
            raise ValueError(f"--sneaker: unknown key or bad value {item!r}")
    return p


def shoes(body, arm, params: G.Params | None = None):
    """The pair as one skinned mesh object "shoes" (parented to arm, an armature modifier) and a report."""
    params = params or G.Params()
    ft = feet(body, arm)
    frames = {s: G.frame(d["foot"], d["toes"], d["pts"]) for s, d in ft.items()}
    measures = {s: G.measure(frames[s], d["pts"], d["foot"], d["toes"], d["sect"]) for s, d in ft.items()}
    foot = G.merge(measures["Left"], measures["Right"])
    sh = G.build(foot, params)
    verts, faces, uvs, groups = [], [], [], []
    for side in ("Left", "Right"):
        fr = frames[side]
        base = len(verts)
        verts += [fr.world(q) for q in sh.verts]
        for f, uv in zip(sh.faces, sh.uvs):
            if fr.mirrored():
                f, uv = f[::-1], uv[::-1]
            faces.append(tuple(base + i for i in f))
            uvs.append(uv)
        groups += [(side, G.toes_weight(q[0], G.crease_u(foot, params), params.blend)) for q in sh.verts]
    me = bpy.data.meshes.new("shoes")
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly, uv in zip(me.polygons, uvs):
        for li, c in zip(poly.loop_indices, uv):
            uvl.data[li].uv = c
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new("shoes", me)
    bpy.context.scene.collection.objects.link(ob)
    vg = {n: ob.vertex_groups.new(name=n) for n in ("LeftFoot", "LeftToes", "RightFoot", "RightToes")}
    for i, (side, wt) in enumerate(groups):
        if wt < 1.0:
            vg[side + "Foot"].add([i], 1.0 - wt, "REPLACE")
        if wt > 0.0:
            vg[side + "Toes"].add([i], wt, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()
    rep = {"tris_pair": 2 * sh.tris, "tris_shoe": sh.tris, "verts_pair": len(verts),
           **{k_: v_ for k_, v_ in sh.info.items() if k_ != "rim"},
           "foot": {"length_m": round(foot.length, 4), "width_m": round(foot.width, 4), "ball_u": round(foot.ball_u, 4),
                    "ankle_u": round(foot.ankle_u, 4), "ankle_z": round(foot.ankle_z, 4),
                    "points": {s: len(d["pts"]) for s, d in ft.items()},
                    "section_points": {s: len(d["sect"]) for s, d in ft.items()}},
           "params": {k_: getattr(params, k_) if k_ != "profile" else bool(params.profile)
                      for k_ in params.__dataclass_fields__}}
    # E1j2: where the dress flattens the leg's front skin (behind the tongue's back, under its top): per side a point
    # on that vertical plane and the foot's forward direction, in world plan coordinates
    tb = G.tongue_back_u(foot, params) - FRONT_CLEAR
    top = G.stay_z(foot, params, G.slot_rear(foot, params)) + params.tongue_rise - 0.006
    for side, fr in frames.items():
        ob[f"front_{side}"] = list(fr.world((tb, 0.0, 0.0))[:2])
        ob[f"fwd_{side}"] = list(fr.fwd)
    ob["front_top_z"] = top
    # E1j3: the collar's rim at the heel's back (column 0's rim row, the lowest of the pair): the dress lowers the
    # trousers' turn-up onto it (--hem-rest)
    if "heel_rim" in sh.info:  # art #199 r12 V: the parts build names its rim
        ob["heel_rim_z"] = sh.info["heel_rim"][2]
        # the opening's rim, both shoes, world (x, y, z) flat: the dress takes it in place of the main island's
        # boundary (the parts are many islands; the toe cap's edge is no rim)
        ob["rim_world"] = [c for fr in frames.values() for q in sh.info["rim"] for c in fr.world(q)]
    else:
        rim_row = sh.info["rows"] - 3
        ob["heel_rim_z"] = min(fr.world(sh.verts[rim_row])[2] for fr in frames.values())
    rep["heel_rim_z"] = round(ob["heel_rim_z"], 4)
    rep["front_plane"] = {"tongue_back_u": round(tb, 4), "top_z": round(top, 4)}
    rep["material"] = material(ob, sh, params)
    rep["clearance"] = clearance(ob, ft)
    return ob, rep


def paint(sh: G.Shoe) -> tuple[np.ndarray, np.ndarray]:
    """The albedo (sRGB, h x w x 3) and the height (h x w) of the atlas from the shell's UV rows."""
    H, W = IMG_H, IMG_W
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = (yy + 0.5) / H  # Blender's image rows run up, as UV v
    u = (xx + 0.5) / W
    rgb = np.empty((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rows = sh.uv_rows
    mm = rows["scale"] / 1000.0  # UV per mm along u
    mmv = rows["scale_v"] / 1000.0  # and along v
    sx0, sy0, sw, shh = G.ATLAS["shell"]
    shell = v < sy0 + shh
    join = rows["join"]
    sole = shell & (v < join)
    canvas = shell & ~sole
    rgb[:] = CANVAS
    rgb[sole] = RUBBER
    # the foxing band: the dark stripe between the band rows, a raised rubber ridge round it
    sv = rows["sole_v"]
    b0, b1 = sv[rows["band_rows"][0]], sv[rows["band_rows"][1]]
    mid, half = (b0 + b1) / 2, (b1 - b0) / 2
    stripe = sole & (np.abs(v - mid) < 0.5 * STRIPE_MM * mmv)
    rgb[stripe] = STRIPE
    rgb[sole & (v < sv[1] - 0.5 * mmv)] = EDGE  # the outsole's edge under the wall
    rgb[sole & (v > join - 1.0 * mmv)] = EDGE_TOP  # the rubber's top edge (round the toe cap): a fine grey line
    # E1j2: the second navy line, high on the foxing under its top edge, as on the concept
    rgb[sole & (np.abs(v - (join - STRIPE_HI_MM[0] * mmv)) < 0.5 * STRIPE_HI_MM[1] * mmv)] = STRIPE
    hgt += np.where(sole, 0.6 * np.clip(1 - np.abs(v - mid) / max(half, 1e-6), 0, 1), 0)
    # the rubber's faint vertical ribs on the sole's wall below the band
    hgt += np.where(sole & (v < b0), 0.12 * np.sin(2 * np.pi * u / (1.6 * mm)), 0)
    # the canvas: a plain weave of 1.6 mm, the threads' tone varying a little
    wu, wv = np.sin(2 * np.pi * u / (1.6 * mm)), np.sin(2 * np.pi * v / (1.6 * mmv))
    weave = 0.5 * (wu * np.sign(wv) * 0.5 + wv * np.sign(wu) * 0.5)
    hgt += np.where(canvas, 0.7 * weave, 0)
    rng = np.random.default_rng(7)
    tone = np.repeat(np.repeat(rng.normal(0, 1, (H // 2 + 1, W // 2 + 1)), 2, 0), 2, 1)[:H, :W].astype(np.float32)
    rgb[canvas] *= (1 + 0.012 * tone[canvas] + 0.02 * weave[canvas])[:, None]

    def stitch_row(vc, dash=2.6, gap=1.4, width=0.45):
        """A dashed stitch line centred on vc (a scalar or per-texel UV v)."""
        on = (np.mod(u / mm, dash + gap) < dash) & (np.abs(v - vc) < width * mmv)
        return on & canvas
    # two rows above the sole, one under the collar's rim (per column), one round the toe cap's top
    st = stitch_row(join + 3.0 * mmv) | stitch_row(join + 5.5 * mmv)
    rim_v = np.interp(u[0], rows["rim_u"], rows["rim"], period=1.0)[None, :]
    st |= stitch_row(rim_v - 4.5 * mmv)
    # E1j: the rubber toe cap over the upper's front (a U from above), its edge a fine grey line and a lip in the
    # normal map; the eyelet stays' stitched edge, 13 mm under the slot's rim
    cap_v = np.interp(u[0], rows["rim_u"], rows["cap"], period=1.0)[None, :]
    cap = canvas & (v < cap_v) & (cap_v > join + 1.5 * mmv)
    rgb[cap] = RUBBER
    capedge = canvas & (np.abs(v - cap_v) < 0.8 * mmv) & (cap_v > join + 1.5 * mmv)
    rgb[capedge] = EDGE if CAP_EDGE is None else CAP_EDGE  # E1j2: a darker, wider edge line: the cap's edge reads crisp
    hgt += np.where(cap, 1.6, 0)
    # E1j2: the vamp's seam with the quarter panels: a fine shadow line and a stitch row beside it, foot line to rim
    for su in rows.get("seam_u", []):
        seam = canvas & ~cap & (np.abs(u - su) < 0.5 * mm) & (v < rim_v - 3.0 * mmv)
        rgb[seam] = EDGE_TOP
        hgt += np.where(seam, -0.8, 0)
        st |= (canvas & ~cap & (np.abs(np.abs(u - su) - 2.0 * mm) < 0.45 * mm) & (v < rim_v - 3.0 * mmv)
               & (np.mod(v / mmv, 4.0) < 2.6))
    stay_u = np.zeros(len(rows["rim_u"]), np.float32)
    stay_u[rows["stay_cols"]] = 1.0
    on_stay = np.interp(u[0], rows["rim_u"], stay_u, period=1.0)[None, :] > 0.5
    st |= stitch_row(rim_v - 13.0 * mmv) & on_stay
    rgb[st] = STITCH
    hgt += np.where(st, 1.2, 0)
    # the sole's bottom: tread diamonds, a little darker
    bx, by, bw, bh = G.ATLAS["bottom"]
    bot = (u >= bx) & (u < bx + bw) & (v >= by) & (v < by + bh)
    rgb[bot] = TREAD
    a, b = np.sin(2 * np.pi * (u + v) / 0.012), np.sin(2 * np.pi * (u - v) / 0.012)
    hgt += np.where(bot, 0.6 * np.maximum(np.abs(a), np.abs(b)), 0)
    # the tongue: canvas; the laces: white with a fine rib along; the eyelets: silver
    for key, col in (("tongue", CANVAS), ("lace", LACE), ("eyelet", EYELET)):
        x, y, w, h = G.ATLAS[key]
        m = (u >= x) & (u < x + w) & (v >= y) & (v < y + h)
        rgb[m] = col
        if key == "eyelet":  # r12 K: the grommet's bands (G.EYELET_V): wall, rolled top light to dark, the hole
            f = (v - y) / h
            t0, t1 = G.EYELET_V["top"]
            k = np.clip((f - t0) / (t1 - t0), 0, 1)[..., None]
            top = np.asarray(EYELET_HI, np.float32) * (1 - k) + np.asarray(EYELET, np.float32) * k
            rgb[m & (f >= t0 - 0.05)] = top[m & (f >= t0 - 0.05)]
            rgb[m & (f < t0 - 0.05)] = np.asarray(EYELET, np.float32) * 0.8
            rgb[m & (f > t1 + 0.05)] = EYELET_HOLE
        if key == "tongue":
            hgt += np.where(m, 0.35 * np.sin(2 * np.pi * u / 0.0025) * np.sign(np.sin(2 * np.pi * v / 0.005)), 0)
        if key == "lace":
            hgt += np.where(m, 0.3 * np.sin(2 * np.pi * u / 0.006), 0)
    return np.clip(rgb, 0, 1), hgt


LINING = (0.66, 0.64, 0.60)  # art #199 r12 V: the collar's lining and the insole


def paint_parts(sh: G.Shoe, masks: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """art #199 r12 V: the parts build's atlas (sneaker_parts.ATLAS): the canvas box with its weave, the seam's
    line and stitches (vamp band's rear edge) and a stitch row over the foxing; the rubber box with its two lines
    (v = the height over the bottom); the cap, the tread, the lining, the steel's bands, the laces."""
    import sneaker_parts as SP_
    H, W = IMG_H, IMG_W
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = (yy + 0.5) / H
    u = (xx + 0.5) / W
    rgb = np.empty((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rgb[:] = CANVAS

    def box(key):
        x, y, w, h = SP_.ATLAS[key]
        return (u >= x) & (u < x + w) & (v >= y) & (v < y + h), (u - x) / w, (v - y) / h
    cv, _, _ = box("canvas")
    k = SP_.CANVAS_PX_MM  # px per mm
    mx, my = u * W / k, v * H / k  # mm
    weave = 0.5 * (np.sin(2 * np.pi * mx / 1.6) * np.sign(np.sin(2 * np.pi * my / 1.6)) * 0.5
                   + np.sin(2 * np.pi * my / 1.6) * np.sign(np.sin(2 * np.pi * mx / 1.6)) * 0.5)
    hgt += np.where(cv, 0.6 * weave, 0)
    rng = np.random.default_rng(7)
    tone = np.repeat(np.repeat(rng.normal(0, 1, (H // 2 + 1, W // 2 + 1)), 2, 0), 2, 1)[:H, :W].astype(np.float32)
    rgb[cv] *= (1 + 0.010 * tone[cv] + 0.015 * weave[cv])[:, None]
    dash = np.mod(mx, 4.0) < 2.6
    q0, v0 = SP_.CANVAS_Y["quarter"] * 1000, SP_.CANVAS_Y["vamp"] * 1000
    st = cv & dash & (np.abs(my - (q0 + 4.0)) < 0.45)  # over the foxing, on the quarters
    st |= cv & dash & (np.abs(my - (v0 + 3.0)) < 0.45)  # beside the vamp's seam
    seam = cv & (np.abs(my - (v0 + 0.6)) < 0.6)
    rgb[seam] = EDGE_TOP
    hgt += np.where(seam, -0.8, 0)
    rgb[st] = STITCH
    hgt += np.where(st, 1.0, 0)
    rb, fx, fy = box("rubber")
    rgb[rb] = RUBBER
    hmm = fy * SP_.RUBBER_H * 1000
    fox = (1000 * sh.info.get("fox_top_m", 0.036))
    rgb[rb & SP_.fox_line_mask(hmm, fx, fox)] = STRIPE
    rgb[rb & (hmm < 2.0)] = EDGE
    hgt += np.where(rb & (hmm < 6.0), 0.12 * np.sin(2 * np.pi * u * W / 4.0), 0)
    cp, _, _ = box("cap")
    rgb[cp] = RUBBER
    bt, _, _ = box("bottom")
    rgb[bt] = TREAD
    a, b = np.sin(2 * np.pi * (u + v) / 0.012), np.sin(2 * np.pi * (u - v) / 0.012)
    hgt += np.where(bt, 0.6 * np.maximum(np.abs(a), np.abs(b)), 0)
    ln, _, _ = box("lining")
    rgb[ln] = LINING
    lc, _, _ = box("lace")
    rgb[lc] = LACE
    sl, _, f = box("steel")
    S = SP_.STEEL_V
    kk = np.clip((f - S["wall"]) / (S["top"] - S["wall"]), 0, 1)[..., None]
    steel = (np.asarray(EYELET, np.float32) * 0.8 * (1 - kk) + np.asarray(EYELET_HI, np.float32) * kk)
    k2 = np.clip((f - S["top"]) / (S["inner"] - S["top"]), 0, 1)[..., None]
    steel = np.where(f[..., None] > S["top"], np.asarray(EYELET_HI, np.float32) * (1 - k2)
                     + np.asarray(EYELET, np.float32) * 0.7 * k2, steel)
    rgb[sl] = steel[sl]
    rgb[sl & (f > S["inner"] + 0.08)] = EYELET_HOLE
    if masks is not None:  # art #199 r12 Z: the grommets' texels, for their own roughness and metal
        masks["steel"] = sl
    return np.clip(rgb, 0, 1), hgt


def orm_pixels(steel: np.ndarray, rough: float, metal: float, base_rough: float = 0.85) -> np.ndarray:
    """art #199 r12 Z: the glTF metallic-roughness map (H x W x 4, linear): R occlusion 1, G roughness, B metallic;
    the canvas, rubber and laces base_rough and 0, the grommets' texels (steel) rough and metal."""
    H, W = steel.shape
    px = np.ones((H, W, 4), np.float32)
    px[..., 1] = np.where(steel, rough, base_rough)
    px[..., 2] = np.where(steel, metal, 0.0)
    return px


def material(ob, sh: G.Shoe, p: G.Params | None = None) -> dict:
    masks: dict = {}
    rgb, hgt = paint_parts(sh, masks) if sh.info.get("mode") == "parts" else paint(sh)
    mat = bpy.data.materials.new("sneaker_canvas")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.85
    for key in ("Specular IOR Level", "Specular"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.3
            break
    alb = bpy.data.images.new("sneaker_diffuse", IMG_W, IMG_H, alpha=False)
    nrm = bpy.data.images.new("sneaker_normal", IMG_W, IMG_H, alpha=False)
    nrm.colorspace_settings.name = "Non-Color"
    ta, tn = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeTexImage")
    ta.image, tn.image = alb, nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    ob.data.materials.append(mat)
    ones = np.ones((IMG_H, IMG_W, 1), np.float32)
    alb.pixels[:] = np.concatenate([rgb.astype(np.float32), ones], axis=2).ravel()
    alb.update()
    alb.pack()
    gy, gx = np.gradient(hgt)
    n = np.stack([-gx, -gy, np.ones_like(hgt)], axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    nrm.pixels[:] = np.concatenate([0.5 + 0.5 * n, ones], axis=2).ravel()
    nrm.update()
    nrm.pack()
    orm = None
    if p is not None and "steel" in masks and (p.steel_metal > 0 or p.steel_rough != 0.85):
        # r12 Z: the grommets as metal (their own roughness and metallic) in the one material: an ORM map whose
        # G drives Roughness and B Metallic (the glTF exporter writes it as metallicRoughnessTexture)
        img = bpy.data.images.new("sneaker_orm", IMG_W, IMG_H, alpha=False)
        img.colorspace_settings.name = "Non-Color"
        img.pixels[:] = orm_pixels(masks["steel"], p.steel_rough, p.steel_metal).ravel()
        img.update()
        img.pack()
        to = nt.nodes.new("ShaderNodeTexImage")
        to.image = img
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(to.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        orm = {"steel_texels": int(masks["steel"].sum()), "rough": p.steel_rough, "metal": p.steel_metal}
    return {"orm": orm, "albedo_px": [IMG_W, IMG_H], "canvas_srgb": [round(c * 255) for c in CANVAS],
            "rubber_srgb": [round(c * 255) for c in RUBBER], "stripe_srgb": [round(c * 255) for c in STRIPE]}


def clearance(ob, ft: dict) -> dict:
    """The foot's vertices against the shoe at rest: per side the signed distance to the nearest shoe point along
    its normal (negative: the foot is outside the shoe), over every foot point (`feet`'s pts: Foot + Toes weight 0.5
    and over, at any height); a point with no shoe surface within 0.2 m is skipped."""
    me = ob.data
    vs = [ob.matrix_world @ v.co for v in me.vertices]
    tree = BVHTree.FromPolygons(vs, [list(p.vertices) for p in me.polygons])
    rep = {}
    for side, d in ft.items():
        ds = []
        for p in d["pts"]:
            q = Vector(p)
            loc, nor, _i, dist = tree.find_nearest(q, 0.2)
            if loc is None:
                continue
            ds.append(-(q - loc).dot(nor))  # inside the shell (behind its outward normal): positive
        ds.sort()
        if not ds:
            continue
        rep[side] = {"n": len(ds), "outside_1mm": sum(x < -0.001 for x in ds), "min_mm": round(ds[0] * 1000, 1),
                     "p5_mm": round(ds[len(ds) // 20] * 1000, 1), "median_mm": round(ds[len(ds) // 2] * 1000, 1)}
    return rep


def toes_cap(anim_set: str) -> dict | None:
    """The [toes_cap] table of an anim set's settings (tools/blender/anim_sets/<set>.toml), or None."""
    p = Path(anim_set)
    if not p.is_file():
        p = Path(__file__).resolve().parent / "anim_sets" / f"{anim_set}.toml"
    with open(p, "rb") as fh:
        return tomllib.load(fh).get("toes_cap")


def _fcurves(act) -> list:
    out = []
    for layer in getattr(act, "layers", ()):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", ()):
                out += list(bag.fcurves)
    return out


def cap_toes(cap: dict) -> dict:
    """Every action's Toes bend capped: each key of the bones' rotation_quaternion curves (the four curves' keys at
    one frame) turned about its own axis by sneaker_geom.cap_quat; the handles move with their key. Returns per
    action the largest bend before and after (degrees)."""
    bones, mx, knee = cap["bones"], float(cap["max_deg"]), float(cap["knee_deg"])
    rep = {}
    for act in bpy.data.actions:
        fcs = _fcurves(act)
        before = after = 0.0
        for b in bones:
            path = f'pose.bones["{b}"].rotation_quaternion'
            cs = [next((c for c in fcs if c.data_path == path and c.array_index == i), None) for i in range(4)]
            if not all(cs) or len({len(c.keyframe_points) for c in cs}) != 1:
                continue
            for k in range(len(cs[0].keyframe_points)):
                kp = [c.keyframe_points[k] for c in cs]
                q = tuple(p.co[1] for p in kp)
                new = G.cap_quat(q, mx, knee)
                w = min(1.0, abs(q[0]) / (math.sqrt(sum(x * x for x in q)) or 1.0))
                before = max(before, math.degrees(2 * math.acos(w)))
                after = max(after, math.degrees(2 * math.acos(min(1.0, new[0]))))
                if q[0] < 0:
                    new = tuple(-x for x in new)
                for p, val in zip(kp, new):
                    d = val - p.co[1]
                    p.co[1] += d
                    p.handle_left[1] += d
                    p.handle_right[1] += d
            for c in cs:
                c.update()
        if before:
            rep[act.name] = [round(before, 1), round(after, 1)]
    return rep
