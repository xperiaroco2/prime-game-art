"""A dressed build's denim made in code (art #199, round r4): one denim for every denim part, the hips smoothed under
the band, the buttons resized; then the .blend and the GLB again. Run by tools/runner/blender.py:

    clothes_denim.py --blend <dress>/<name>_char.blend --out DIR [--name chameleon] [options]

What it does to the `garment` object's `trousers` faces (clothes_dress.py's output; the `hardware` faces stay):
1. Its islands sorted into parts: the legs (the largest), the turn-ups (below 0.3 m; their inner side apart), the
   band, the straps, the pocket, the back patch, the front and back bibs.
2. --hips: the legs' vertices in a band below the waistband smoothed (Taubin) and kept --hip-clear off the body,
   so Meshy's crumpled folds there meet the built band cleanly; the Meshy normal map fades out there too.
3. --button: every hardware island this wide (a button) scaled to the spec's diameter.
4. A fresh UV (smart project, one texel scale), then three Cycles bakes on it at the rest pose: the texels' 3D
   position, their part, and the normal map (Meshy's map through the old UV, its strength per part: the legs and
   turn-ups keep their folds, the built panels are flat).
5. The albedo per texel (clothes_denim_tex.denim: twill, slubs, fibre, fade; the turn-ups' inside the light denim)
   with the orange stitching (the built pieces' edges and creases, the legs' outseams), and a matte roughness.
6. The new UV becomes `UVMap` (the hardware keeps its own), the trousers material uses the three maps; the .blend
   and the GLB (alien_loco._export, the fixed textured options) into DIR; DIR/denim.json the numbers.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clothes_denim_tex as D  # noqa: E402
import clothes_texture as T  # noqa: E402

PARTS = ("legs", "cuff_out", "cuff_in", "band", "strap", "pocket", "patch", "bib_front", "bib_back")


def say(*a) -> None:
    print("CLOTHES_DENIM", *a, flush=True)


def floats(s: str) -> list[float]:
    return [float(x) for x in s.split(",") if x.strip()]


def islands(bm, ti: int) -> list[list]:
    seen, out = set(), []
    for f in bm.faces:
        if f.material_index != ti or f.index in seen:
            continue
        st, comp = [f], []
        seen.add(f.index)
        while st:
            x = st.pop()
            comp.append(x)
            for e in x.edges:
                for y in e.link_faces:
                    if y.material_index == ti and y.index not in seen:
                        seen.add(y.index)
                        st.append(y)
        out.append(comp)
    return sorted(out, key=len, reverse=True)


def classify(isl, mw) -> list[str]:
    """Each island's part by its place (the dressed build's pieces: see the module's docstring)."""
    names = []
    for k, comp in enumerate(isl):
        c = np.array([(mw @ v.co)[:] for f in comp for v in f.verts])
        lo, hi = c.min(0), c.max(0)
        area = sum(f.calc_area() for f in comp)
        if k == 0:
            names.append("legs")
        elif hi[2] < 0.3:
            names.append("cuff")
        elif area < 0.003:
            names.append("patch")
        elif lo[2] > 1.15:
            names.append("strap")
        elif hi[2] < 1.07:
            names.append("band")
        elif hi[1] < -0.04 and hi[2] < 1.2:
            names.append("pocket")
        elif hi[1] < 0.03:
            names.append("bib_front")
        else:
            names.append("bib_back")
    return names


def smooth_hips(gar, body, legs, zr, clear, rounds) -> dict:
    """Taubin-smooths the legs' vertices from zr[0] (weight 0) to zr[1] (weight 1) and up, the island's boundary
    pinned, then pushes any of them closer than `clear` to the body back out along the body's normal."""
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    vs = {v.index for fi in legs for v in bm.faces[fi].verts}
    lf = set(legs)
    w = {}
    for i in vs:
        v = bm.verts[i]
        z = (mw @ v.co).z
        if z <= zr[0] or any(e.is_boundary or not all(f.index in lf for f in e.link_faces) for e in v.link_edges):
            continue
        t = min(1.0, (z - zr[0]) / (zr[1] - zr[0]))
        w[i] = t * t * (3 - 2 * t)
    nb = {i: [e.other_vert(bm.verts[i]).index for e in bm.verts[i].link_edges] for i in w}
    co = {i: bm.verts[i].co.copy() for i in vs}
    for _ in range(rounds):
        for lam in (0.5, -0.53):
            new = {}
            for i, ws in w.items():
                avg = sum((co[j] for j in nb[i]), Vector()) / len(nb[i])
                new[i] = co[i] + (avg - co[i]) * lam * ws
            co.update(new)
    # the whole skin: the dressed body lost its faces under the cloth to body_removed (r4's first try pushed the
    # hips 27 cm to the hole's rim)
    bco, bpl = [], []
    for o in [body] + [x for x in (bpy.data.objects.get("body_removed"),) if x is not None]:
        k = len(bco)
        bco += [o.matrix_world @ v.co for v in o.data.vertices]
        bpl += [tuple(i + k for i in p.vertices) for p in o.data.polygons]
    tree = BVHTree.FromPolygons(bco, bpl)
    moved, pushed, most = 0, 0, 0.0
    for i in w:
        p = mw @ co[i]
        loc, nor, _f, _d = tree.find_nearest(p)
        if loc is not None and (p - loc).dot(nor) < clear:
            p = loc + nor * clear
            pushed += 1
        most = max(most, (p - mw @ bm.verts[i].co).length)
        bm.verts[i].co = mi @ p
        moved += 1
    bm.to_mesh(me)
    bm.free()
    return {"moved": moved, "pushed_out": pushed, "most_mm": round(most * 1000, 1)}


def resize_buttons(gar, hw: int, span, to: float) -> dict:
    """Every hardware island whose widest span is within span (m) scaled about its centre to `to` wide."""
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    done = []
    for comp in islands(bm, hw):
        vs = {v for f in comp for v in f.verts}
        c = np.array([v.co[:] for v in vs])
        ext = float(max(np.linalg.norm(c[:, None] - c[None], axis=2).max(), 1e-9))
        if span[0] <= ext <= span[1]:
            mid = Vector(c.mean(0))
            for v in vs:
                v.co = mid + (v.co - mid) * (to / ext)
            done.append(round(ext * 1000, 1))
    bm.to_mesh(gar.data)
    bm.free()
    return {"resized": len(done), "from_mm": done, "to_mm": to * 1000}


def corner_attr(me, name: str, per_face: list[tuple[float, float, float]]) -> None:
    a = me.color_attributes.new(name, "FLOAT_COLOR", "CORNER")
    data = np.zeros((len(me.loops), 4), np.float32)
    for p in me.polygons:
        data[p.loop_start:p.loop_start + p.loop_total, :3] = per_face[p.index]
        data[p.loop_start:p.loop_start + p.loop_total, 3] = 1.0
    a.data.foreach_set("color", data.ravel())


def image(name: str, size: int, float_buffer: bool, colour: str, fill=None):
    img = bpy.data.images.new(name, size, size, alpha=True, float_buffer=float_buffer)
    img.colorspace_settings.name = colour
    if fill is not None:
        img.pixels.foreach_set(np.full(size * size * 4, fill, np.float32))
    return img


def pixels(img) -> np.ndarray:
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)


def edge_samples(bm, comp, mw, kind: str, crease_deg: float, step: float, lip: float = 0.013):
    """The stitch lines' source of one island: its boundary edges and its creases sharper than crease_deg, as dense
    points with their arc lengths; a band's or a turn-up's only where they run round (not up)."""
    fs = {f.index for f in comp}
    rim = KDTree(sum(1 for f in comp for e in f.edges if sum(g.index in fs for g in e.link_faces) == 1) * 2 + 1)
    for f in comp:
        for e in f.edges:
            if sum(g.index in fs for g in e.link_faces) == 1:
                for v in e.verts:
                    rim.insert(mw @ v.co, v.index)
    rim.balance()
    sel = []
    for f in comp:
        for e in f.edges:
            inner = [g for g in e.link_faces if g.index in fs]
            edge = len(inner) == 1 or (len(inner) == 2 and math.degrees(inner[0].normal.angle(inner[1].normal, 0))
                                       > crease_deg)
            if not edge:
                continue
            # a crease counts only by the rim (a panel's lip): one inside the panel drew a stitched hairpin (r4/d);
            # a closed ring (the turn-up) has no rim: all its creases count
            if len(inner) == 2 and any((rim.find(mw @ v.co)[2] or 0.0) > lip for v in e.verts):  # a ring: no rim
                continue
            a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
            if kind in ("band", "cuff") and abs(a.z - b.z) > 0.5 * (a - b).length:
                continue
            sel.append((e.verts[0].index, e.verts[1].index))
    sel = list(set(tuple(sorted(x)) for x in sel))
    pts, arcs = [], []
    for ch in D.chains(sel):
        q = np.array([(mw @ bm.verts[i].co)[:] for i in ch])
        s_pts, s_arc = D.sample_chain(q, step)
        pts.append(s_pts)
        arcs.append(s_arc)
    if not pts:
        return np.zeros((0, 3)), np.zeros(0)
    return np.concatenate(pts), np.concatenate(arcs)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="chameleon")
    ap.add_argument("--size", type=int, default=2048, help="the maps' side (px)")
    ap.add_argument("--denim", default="0.157,0.192,0.259", help="the denim's albedo median (sRGB)")
    ap.add_argument("--weft", default="0.62,0.66,0.72", help="the twill's weft colour (sRGB)")
    ap.add_argument("--light-denim", default="0.50,0.57,0.66", help="the turn-ups' inside: the denim's back (sRGB)")
    ap.add_argument("--pitch", type=float, default=0.0025, help="the twill's line spacing along TWILL_DIR (m)")
    ap.add_argument("--stitch-colour", default="0.78,0.48,0.22")
    ap.add_argument("--stitch", default="0.0045,0.0014,0.0032,0.0018",
                    help="the edges' stitching: offset from the edge, width, dash, gap (m)")
    ap.add_argument("--outseam", default="-0.004,0.0014",
                    help="the legs' outseam row: offset around the leg (m, -: toward the front), width (m)")
    ap.add_argument("--crease", type=float, default=45.0, help="an island's fold this sharp (deg) is an edge too")
    ap.add_argument("--rough", default="0.88,0.04,0.72", help="the denim's roughness, its twill swing, the thread's")
    ap.add_argument("--normal", default="legs=1,cuff_out=0.6,cuff_in=0.6",
                    help="the Meshy normal map's strength per part (the rest flat)")
    ap.add_argument("--hips", default="0.87,0.94,0.005,16",
                    help="the hips' smoothing: z from (weight 0), z full, clearance off the body (m), rounds; empty: off")
    ap.add_argument("--button", default="0.011,0.0145,0.018",
                    help="hardware islands spanning from..to (m) scaled to this diameter (m); empty: off")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    glb = out / f"{args.name}_char.glb"
    if glb.exists():
        say("REFUSED", glb, "exists")
        return 2
    bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()))
    rep: dict = {"blend_in": args.blend}
    gar, body = bpy.data.objects["garment"], bpy.data.objects[f"{args.name}_char"]
    arm = gar.parent
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    me = gar.data
    ti = [i for i, m in enumerate(me.materials) if m and m.name == "trousers"][0]
    hw = [i for i, m in enumerate(me.materials) if m and m.name == "hardware"]
    mw = gar.matrix_world.copy()

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    rep["islands"] = [{"part": k, "faces": len(c)} for k, c in zip(kinds, isl)]
    legs = [f.index for f in isl[0]]
    bm.free()
    if args.hips:
        z0, z1, clear, rounds = floats(args.hips)
        rep["hips"] = smooth_hips(gar, body, legs, (z0, z1), clear, int(rounds))
        say("hips", rep["hips"])
    if args.button and hw:
        a, b, to = floats(args.button)
        rep["buttons"] = resize_buttons(gar, hw[0], (a, b), to)
        say("buttons", rep["buttons"])

    # per face: island index, part code, the normal map's strength
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    isl = islands(bm, ti)
    strength = {kv.split("=")[0]: float(kv.split("=")[1]) for kv in args.normal.split(",") if kv}
    z0h, z1h = (floats(args.hips)[:2] if args.hips else (9.0, 9.5))
    leg_c = np.array([(mw @ v.co)[:] for v in {v for f in isl[0] for v in f.verts}])
    face_attr = [(-1.0, -1.0, 0.0)] * len(me.polygons)
    for k, (comp, kind) in enumerate(zip(isl, kinds)):
        for f in comp:
            c = mw @ f.calc_center_median()
            part = kind
            if kind == "cuff":
                side = leg_c[np.sign(leg_c[:, 0]) == np.sign(c.x)]
                axis = Vector((float(np.median(side[:, 0])), float(np.median(side[:, 1])), c.z))
                part = "cuff_in" if (mw.to_3x3() @ f.normal).dot(c - axis) < 0 else "cuff_out"
            s = strength.get(part, 0.0)
            if part == "legs" and c.z > z0h:
                t = min(1.0, (c.z - z0h) / (z1h - z0h))
                s *= 1 - t * t * (3 - 2 * t)
            face_attr[f.index] = (float(k), float(PARTS.index(part)), s)
    corner_attr(me, "dn_part", face_attr)

    # 4. the fresh UV
    old_uv = me.uv_layers.active.name
    uv = me.uv_layers.new(name="denim")
    me.uv_layers.active = uv
    for o in bpy.context.scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = gar
    gar.select_set(True)
    gar.hide_set(False)
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(me)
    for f in bm.faces:
        f.select = f.material_index == ti
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    try:  # smart project's own packing used a quarter of the map (r4's first try): pack again, tighter
        bpy.ops.uv.pack_islands(rotate=True, margin=0.002, shape_method="CONCAVE")
    except TypeError:
        bpy.ops.uv.pack_islands(rotate=True, margin=0.002)
    bpy.ops.object.mode_set(mode="OBJECT")
    # the edit mode rebuilt the mesh's layers: a reference from before it reads stale data (r4/c's scrambled maps)
    uv = me.uv_layers["denim"]
    me.uv_layers.active = uv
    uv.active_render = True  # the bakes rasterise on it
    uvd = np.empty(len(me.loops) * 2, np.float32)
    uv.data.foreach_get("uv", uvd)
    uvd = uvd.reshape(-1, 2)
    for p in me.polygons:
        if p.material_index != ti:
            uvd[p.loop_start:p.loop_start + p.loop_total] = (1.5, 1.5)  # no texels for the hardware
    uv.data.foreach_set("uv", uvd.ravel())
    area3 = sum(p.area for p in me.polygons if p.material_index == ti)
    area_uv = 0.0
    for p in me.polygons:
        if p.material_index == ti:
            q = uvd[p.loop_start:p.loop_start + p.loop_total]
            area_uv += 0.5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1)))
    texel = math.sqrt(float(area3) / (float(area_uv) * args.size ** 2))
    rep["uv"] = {"area_m2": round(area3, 4), "uv_share": round(float(area_uv), 3), "texel_mm": round(float(texel) * 1000, 3)}
    say("uv", rep["uv"])

    # 5. the bakes on the fresh UV at the rest pose
    old = me.materials[ti]
    old_nrm = next(n.image for n in old.node_tree.nodes if n.type == "TEX_IMAGE" and "normal" in n.image.name)
    bake = bpy.data.materials.new("denim_bake")
    bake.use_nodes = True
    nt = bake.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf, outn = nodes["Principled BSDF"], nodes["Material Output"]
    emit = nodes.new("ShaderNodeEmission")
    geo = nodes.new("ShaderNodeNewGeometry")
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "dn_part"
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(attr.outputs["Color"], sep.inputs["Color"])
    uvn = nodes.new("ShaderNodeUVMap")
    uvn.uv_map = old_uv
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = old_nrm
    links.new(uvn.outputs["UV"], tex.inputs["Vector"])
    nmap = nodes.new("ShaderNodeNormalMap")
    nmap.uv_map = old_uv
    links.new(tex.outputs["Color"], nmap.inputs["Color"])
    links.new(sep.outputs["Blue"], nmap.inputs["Strength"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    target = nodes.new("ShaderNodeTexImage")
    nodes.active = target
    me.materials[ti] = bake
    dummy = image("dn_dummy", 4, False, "Non-Color", 0.0)
    temp = []
    for m in me.materials:
        if m is not None and m != bake and m.use_nodes:
            nd = m.node_tree.nodes.new("ShaderNodeTexImage")
            nd.image = dummy
            m.node_tree.nodes.active = nd
            temp.append((m, nd))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    bk = sc.render.bake
    bk.use_selected_to_active = False
    bk.margin = 8
    bk.use_clear = False
    for o in sc.objects:
        o.select_set(o == gar)
    bpy.context.view_layer.objects.active = gar
    n = args.size
    img_pos = image("dn_pos", n, True, "Non-Color", 0.0)
    img_part = image("dn_partmap", n, True, "Non-Color", -1.0)
    img_nrm = image(f"{args.name}_denim_normal", n, False, "Non-Color", 0.5)
    for img, src in ((img_pos, geo.outputs["Position"]), (img_part, attr.outputs["Color"])):
        target.image = img
        links.new(src, emit.inputs["Color"])
        links.new(emit.outputs["Emission"], outn.inputs["Surface"])
        bpy.ops.object.bake(type="EMIT")
        say("baked", img.name)
    target.image = img_nrm
    links.new(bsdf.outputs["BSDF"], outn.inputs["Surface"])
    sc.cycles.samples = 4
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")
    say("baked", img_nrm.name)

    # 6. the albedo, the stitching and the roughness per texel
    pos = pixels(img_pos)[..., :3].reshape(-1, 3).astype(np.float64)
    pm = pixels(img_part).reshape(-1, 4)
    valid = pm[:, 1] >= -0.5
    isl_id = np.rint(pm[:, 0]).astype(int)
    part = np.rint(pm[:, 1]).astype(int)
    idx = np.nonzero(valid)[0]
    col = np.zeros((n * n, 3))
    col[idx] = D.denim(pos[idx], floats(args.denim), floats(args.weft), args.pitch)
    inn = idx[part[idx] == PARTS.index("cuff_in")]
    if len(inn):
        col[inn] = D.denim(pos[inn], floats(args.light_denim), floats(args.weft), args.pitch, weft=0.15)
    off, width, dash, gap = floats(args.stitch)
    cov = np.zeros(n * n)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    isl = islands(bm, ti)
    lines = {}
    for k, (comp, kind) in enumerate(zip(isl, kinds)):
        if kind == "legs":
            continue
        pts, arc = edge_samples(bm, comp, mw, kind, args.crease, texel * 0.5)
        lines[f"{k}:{kind}"] = round(float(arc.max()) if len(arc) else 0.0, 3)
        sel = idx[isl_id[idx] == k]
        if not len(pts) or not len(sel):
            continue
        kd = KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
        kd.balance()
        d, s = np.empty(len(sel)), np.empty(len(sel))
        for j, t in enumerate(sel):
            _c, i, dist = kd.find(pos[t])
            d[j], s[j] = dist, arc[i]
        cov[sel] = np.maximum(cov[sel], D.stitch(d, s, [off], width, dash, gap, texel))
    # the legs' outseams
    seam_off, seam_w = floats(args.outseam)
    lsel = idx[part[idx] == PARTS.index("legs")]
    zb = np.round(leg_c[:, 2] / 0.01).astype(int)
    for sg in (-1, 1):
        rows = []
        for z in sorted(set(zb[np.sign(leg_c[:, 0]) == sg])):
            m = (zb == z) & (np.sign(leg_c[:, 0]) == sg) & (leg_c[:, 2] < 0.80)
            if m.sum() >= 6:  # the section's box middle (a vertex mean leans to the dense side)
                rows.append((z * 0.01, float(leg_c[m, 0].min() + leg_c[m, 0].max()) / 2,
                             float(leg_c[m, 1].min() + leg_c[m, 1].max()) / 2))
        cen = np.array(rows)
        k7 = np.ones(7) / 7  # smoothed over 7 cm: a jittery centre zigzagged the seam (r4's first try)
        for c_ in (1, 2):
            padded = np.concatenate([np.full(3, cen[0, c_]), cen[:, c_], np.full(3, cen[-1, c_])])
            cen[:, c_] = np.convolve(padded, k7, mode="valid")
        top = cen[-1]
        cen = np.vstack([cen, [[1.2, top[1], top[2]]]])  # above the crotch the leg's centre stays (the trunk)
        ss = lsel[np.sign(pos[lsel, 0]) == sg]
        a, _r = D.around_leg(pos[ss], cen)
        c2 = D.stitch(a, pos[ss, 2], [seam_off], seam_w, dash, gap, texel)
        crease = np.clip(1 - np.abs(a) / (texel * 1.2), 0, 1) * 0.35  # the seam's own line, a shade darker
        cov[ss] = np.maximum(cov[ss], c2)
        col[ss] *= (1 - crease)[:, None]
    thread = D.to_linear(floats(args.stitch_colour))
    col = col * (1 - cov[:, None]) + thread * cov[:, None]
    rbase, rswing, rthread = floats(args.rough)
    rough = np.full(n * n, rbase)
    rough[idx] = rbase + rswing * (D.twill(pos[idx], args.pitch) - 0.5)
    rough = rough * (1 - cov) + rthread * cov
    rep["stitch_lines_m"] = lines
    rep["stitch_texels"] = int((cov > 0.5).sum())
    srgb = D.to_srgb(col).reshape(n, n, 3).astype(np.float32)
    mask = valid.reshape(n, n)
    srgb = T.fill(srgb, mask)
    rough_img = T.fill(np.repeat(rough.reshape(n, n, 1), 3, axis=2).astype(np.float32), mask)
    med = np.median(srgb.reshape(-1, 3)[idx[part[idx] == 0]], axis=0)
    rep["albedo_legs_median_srgb"] = (med * 255).round(1).tolist()
    say("albedo legs median sRGB", rep["albedo_legs_median_srgb"], "stitch texels", rep["stitch_texels"])

    def save(name, rgb, colour):
        img = image(name, n, False, colour)
        px = np.ones((n, n, 4), np.float32)
        px[..., :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.filepath_raw = str(out / f"{name}.png")
        img.file_format = "PNG"
        img.save()
        return img

    alb = save(f"{args.name}_denim_albedo", srgb, "sRGB")
    rgh = save(f"{args.name}_denim_roughness", rough_img, "Non-Color")
    nrm_px = pixels(img_nrm)[..., :3]
    nrm = save(f"{args.name}_denim_normal_map", T.fill(nrm_px.copy(), mask), "Non-Color")

    # 7. the new UV becomes UVMap (the hardware keeps its own), the material
    olduvd = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[old_uv].data.foreach_get("uv", olduvd)
    olduvd = olduvd.reshape(-1, 2)
    for p in me.polygons:
        if p.material_index == ti:
            olduvd[p.loop_start:p.loop_start + p.loop_total] = uvd[p.loop_start:p.loop_start + p.loop_total]
    me.uv_layers[old_uv].data.foreach_set("uv", olduvd.ravel())
    me.uv_layers.active = me.uv_layers[old_uv]
    me.uv_layers[old_uv].active_render = True
    me.uv_layers.remove(me.uv_layers["denim"])
    me.color_attributes.remove(me.color_attributes["dn_part"])
    nt = old.node_tree
    for nd in list(nt.nodes):
        if nd.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL"):
            nt.nodes.remove(nd)
    pb = nt.nodes["Principled BSDF"]
    ta, tr, tn = (nt.nodes.new("ShaderNodeTexImage") for _ in range(3))
    ta.image, tr.image, tn.image = alb, rgh, nrm
    sepr = nt.nodes.new("ShaderNodeSeparateColor")
    nn = nt.nodes.new("ShaderNodeNormalMap")
    nn.uv_map = old_uv
    nt.links.new(ta.outputs["Color"], pb.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], sepr.inputs["Color"])
    nt.links.new(sepr.outputs["Green"], pb.inputs["Roughness"])
    nt.links.new(tn.outputs["Color"], nn.inputs["Color"])
    nt.links.new(nn.outputs["Normal"], pb.inputs["Normal"])
    pb.inputs["Metallic"].default_value = 0.0
    pb.inputs["Specular IOR Level"].default_value = 0.3
    me.materials[ti] = old
    for m, nd in temp:
        m.node_tree.nodes.remove(nd)
    for img in (img_pos, img_part, img_nrm, dummy):
        bpy.data.images.remove(img)
    bpy.data.materials.remove(bake)
    arm.data.pose_position = "POSE"
    blend = out / f"{args.name}_char.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
    import alien_loco
    alien_loco._export(arm, glb)
    rep["glb"] = str(glb)
    (out / "denim.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    say("wrote", glb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
