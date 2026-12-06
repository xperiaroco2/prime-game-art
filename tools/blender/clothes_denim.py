"""A dressed build's denim made in code (art #199, round r4): one denim for every denim part, the hips smoothed under
the band, the buttons resized; then the .blend and the GLB again. Run by tools/runner/blender.py:

    clothes_denim.py --blend <dress>/<name>_char.blend --out DIR [--name chameleon] [options]

What it does to the `garment` object's `trousers` faces (clothes_dress.py's output; the `hardware` faces stay):
1. Its islands sorted into parts: the legs (the largest), the turn-ups (below 0.3 m; their inner side apart), the
   band, the straps, the pocket, the back patch, the front and back bibs.
2. --hips: the legs' vertices in a band below the waistband smoothed (Taubin) and kept --hip-clear off the body,
   so Meshy's crumpled folds there meet the built band cleanly; the Meshy normal map fades out there too.
2b. --panels (r5): the built bibs' side columns smoothed (their rows followed the body's bumps and drew a jagged
   edge with slivers of the top beside it) and kept off the top; --tuck: the legs' top under the band pushed inside
   the band (they stood 1-3 mm outside its lower edge: a thin light line and a dark ridge at the hips).
2b'. --stiff (r6): the stiff parts' skin weights (clothes_stiff_geom): the bib, the back panel and the band each
   take one weight set and move as plates, the straps' ends ride on their plate; before --follow, so the top under
   the plates follows the new weights.
2b''. --pose-rest (r7): last of all (after the bake), the re-weighted vertices' rest re-solved so that in the stand
   (Idle's first frame) they land where the body's weights put them: the plates fit the stand and still move rigidly.
2c. --follow (r5): the top's vertices under the bibs and the band take the panel's skin weights (blended in from the
   panel's rim), so the striped top moves with the panel over it and no longer shows through it in the clips.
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
import clothes_stiff_geom as S  # noqa: E402
import clothes_texture as T  # noqa: E402

PARTS = ("legs", "cuff_out", "cuff_in", "band", "strap", "pocket", "patch", "bib_front", "bib_back", "seat_pocket",
         "side")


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
        names.append(S.island_part(k, lo, hi, area))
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


def _world_tree(objs):
    co, pl = [], []
    for o in objs:
        k = len(co)
        co += [o.matrix_world @ v.co for v in o.data.vertices]
        pl += [tuple(i + k for i in p.vertices) for p in o.data.polygons]
    return BVHTree.FromPolygons(co, pl)


def smooth_panels(gar, comps, under, clear, rounds, xr, ztop) -> dict:
    """Each built panel's (comps: name -> face indices) vertices Taubin-smoothed with a weight rising from |x| xr[0]
    to xr[1] (the plain middle and the pocket stay) and fading out above ztop (the buckles); a boundary vertex moves
    along the rim only (its rim neighbours); then any closer than `clear` to the objects under it pushed out."""
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    tree = _world_tree(under)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    rep = {}
    for name, faces in comps.items():
        fs = set(faces)
        vs = sorted({v.index for fi in faces for v in bm.faces[fi].verts})
        at = {v: i for i, v in enumerate(vs)}
        rim = {v.index for fi in faces for e in bm.faces[fi].edges
               if sum(g.index in fs for g in e.link_faces) == 1 for v in e.verts}
        nbrs = []
        for v in vs:
            bv = bm.verts[v]
            es = [e for e in bv.link_edges if any(g.index in fs for g in e.link_faces)]
            if v in rim:
                es = [e for e in es if sum(g.index in fs for g in e.link_faces) == 1]
            nbrs.append(np.array([at[e.other_vert(bv).index] for e in es], dtype=int))
        co = np.array([(mw @ bm.verts[v].co)[:] for v in vs])
        t = np.clip((np.abs(co[:, 0]) - xr[0]) / (xr[1] - xr[0]), 0.0, 1.0)
        w = t * t * (3 - 2 * t) * np.clip((ztop - co[:, 2]) / 0.01, 0.0, 1.0)
        new = D.smooth_points(co, nbrs, w, rounds)
        pushed = 0
        for i, v in enumerate(vs):
            p = Vector(new[i])
            loc, nor, _f, d = tree.find_nearest(p)
            if loc is None or d > 0.03:
                continue
            if (Vector(co[i]) - loc).dot(nor) < 0:  # the top's inner face: its outside is where the panel was
                nor = -nor
            if (p - loc).dot(nor) < clear:
                p = loc + nor * clear
                pushed += 1
            bm.verts[v].co = mi @ p
        mv = np.linalg.norm(np.array([(mw @ bm.verts[v].co)[:] for v in vs]) - co, axis=1)
        rep[name] = {"verts": len(vs), "pushed_out": pushed, "most_mm": round(float(mv.max()) * 1000, 1),
                     "smooth_most_mm": round(float(np.linalg.norm(new - co, axis=1).max()) * 1000, 1)}
    bm.to_mesh(me)
    bm.free()
    return rep


def tuck_legs(gar, legs, bands, depth, below, reach=0.008, local=False, above_only=False) -> dict:
    """The legs' vertices from `below` m under the band's lowest point up and within `reach` m of the band, pushed to
    `depth` m inside the band (along its nearest face's normal turned away from the trunk's axis; under the band's
    edge the push fades in over `below`). `local` (art #199 r12 AB, the retuck's 15 mm reach): the fade counts from
    the nearest band point's height, not the band's lowest point anywhere: the band's sides dip to 1.006 m, its centre
    back ends at 1.019 m, and the legs 1-2 cm under it there were pressed 8 mm in (the critic's shards under the
    band). `above_only` (art #199 r12 AF, --undertuck): only the vertices at or over their nearest band point's height,
    the legs' top that the band covers, whatever their reach."""
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    vs, ps = [], []
    for fi in bands:
        k = len(vs)
        vs += [mw @ v.co for v in bm.faces[fi].verts]
        ps.append(tuple(range(k, k + len(bm.faces[fi].verts))))
    tree = BVHTree.FromPolygons(vs, ps)
    zb = min(v.z for v in vs)
    moved, most = 0, 0.0
    for v in {v for fi in legs for v in bm.faces[fi].verts}:
        p = mw @ v.co
        if p.z < zb - below:
            continue
        loc, nor, _f, d = tree.find_nearest(p)
        if loc is None or d > reach:
            continue
        if above_only and p.z < loc.z - 0.001:
            continue
        out_ = Vector((p.x, p.y, 0.0))
        if nor.dot(out_) < 0:  # the band's inner lip: its outside is away from the trunk's axis
            nor = -nor
        s = (p - loc).dot(nor)
        if s > -depth:
            if local:
                ramp = max(0.0, min(1.0, 1.0 - (loc.z - p.z) / below))
            else:
                ramp = min(1.0, (p.z - (zb - below)) / below)
            if ramp <= 0.0:
                continue
            q = p + nor * (-depth - s) * ramp
            most = max(most, (q - p).length)
            v.co = mi @ q
            moved += 1
    bm.to_mesh(me)
    bm.free()
    return {"band_low_z": round(zb, 4), "moved": moved, "most_mm": round(most * 1000, 1)}


def follow_panels(top, gar, faces, ramp, depth, sink: float = 0.0) -> dict:
    """The top's vertices under the panel faces take the skin weights of their nearest panel vertex: fully at ramp m
    and more inside the panel's rim, none at the rim, none deeper than depth m under it (+ a 1 cm fade); at most 4
    bones each, normalised. The top kept the body's weights and poked through the stiff bib in Idle (r4/r5 shards).
    sink (r6): each followed vertex also moves sink * t m inward, against the nearest panel face's normal: the top's
    long triangles under the bib reach from the band to the chest, bend between the two in pose and crossed the bib
    where they lay 2-5 mm under it (r5/r6's white shards beside the pocket)."""
    mw, tw = gar.matrix_world, top.matrix_world
    me = gar.data
    fs = set(faces)
    pv = sorted({i for fi in faces for i in me.polygons[fi].vertices})
    edges = {}
    for fi in faces:
        for ek in me.polygons[fi].edge_keys:
            edges[ek] = edges.get(ek, 0) + 1
    rimv = {i for ek, c in edges.items() if c == 1 for i in ek}
    kd, kr = KDTree(len(pv)), KDTree(max(1, len(rimv)))
    for k, i in enumerate(pv):
        kd.insert(mw @ me.vertices[i].co, k)
    for i in rimv:
        kr.insert(mw @ me.vertices[i].co, i)
    kd.balance()
    kr.balance()
    pvs, pps = [], []
    for fi in faces:
        k = len(pvs)
        pvs += [mw @ me.vertices[i].co for i in me.polygons[fi].vertices]
        pps.append(tuple(range(k, k + len(me.polygons[fi].vertices))))
    ptree = BVHTree.FromPolygons(pvs, pps) if pps else None
    if ptree is None:
        sink = 0.0
    gnames = {g.index: g.name for g in gar.vertex_groups}
    tg = {g.name: g for g in top.vertex_groups}
    changed, full = 0, 0
    for v in top.data.vertices:
        p = tw @ v.co
        co, k, d = kd.find(p)
        if co is None or d > depth + 0.01:
            continue
        _c, _i, dr = kr.find(co)
        t = min(1.0, (dr or 0.0) / ramp) * min(1.0, max(0.0, (depth + 0.01 - d) / 0.01))
        if t <= 0:
            continue
        w = {top.vertex_groups[g.group].name: g.weight * (1 - t) for g in v.groups}
        for g in me.vertices[pv[k]].groups:
            n = gnames[g.group]
            w[n] = w.get(n, 0.0) + g.weight * t
        best = sorted(((x, n) for n, x in w.items() if x > 1e-4), reverse=True)[:4]
        tot = sum(x for x, _n in best) or 1.0
        for g in list(v.groups):
            top.vertex_groups[g.group].remove([v.index])
        for x, n in best:
            if n not in tg:
                tg[n] = top.vertex_groups.new(name=n)
            tg[n].add([v.index], x / tot, "REPLACE")
        if sink > 0:
            _l, nor, _i, _d = ptree.find_nearest(p)
            if nor is not None:
                v.co = tw.inverted() @ (p - nor.normalized() * sink * t)
        changed += 1
        full += t >= 1.0
    return {"faces": len(fs), "top_verts": changed, "full": int(full)}


def lift_onto(gar, faces_on, faces_up, lift) -> dict:
    """Every vertex of faces_up kept at least `lift` m outside the surface of faces_on (along its normal at the
    nearest point): the back's diamond patch sank into the back panel and only a stitched hook of it showed (r5)."""
    me, mw, mi = gar.data, gar.matrix_world, gar.matrix_world.inverted()
    vs, ps = [], []
    for fi in faces_on:
        k = len(vs)
        vs += [mw @ me.vertices[i].co for i in me.polygons[fi].vertices]
        ps.append(tuple(range(k, k + len(me.polygons[fi].vertices))))
    tree = BVHTree.FromPolygons(vs, ps)
    moved, most = 0, 0.0
    for i in sorted({i for fi in faces_up for i in me.polygons[fi].vertices}):
        p = mw @ me.vertices[i].co
        loc, nor, _f, _d = tree.find_nearest(p, 0.03)
        if loc is None:
            continue
        d = (p - loc).dot(nor)
        if d < lift:
            me.vertices[i].co = mi @ (p + nor * (lift - d))
            moved += 1
            most = max(most, lift - d)
    return {"moved": moved, "most_mm": round(most * 1000, 1)}


def back_fill(gar, spec: str) -> dict:
    """r12 AB (--back-fill 'knots;yc;power'): the garment's back moved out to the concept's side line, every vertex of
    it (the panel, the band, the seat, their pockets, seams and hardware alike) by clothes_stiff_geom.back_fill_dy:
    the knots 'z:d,...' (m) its depth by height at the back's centre, fading to the sides by its backness around the
    trunk's axis at y = yc, to the power. After the pull-in (which holds the panels to the shirt) and before the stiff
    weights and pose_rest, so the stand carries it."""
    parts = spec.split(";")
    if len(parts) != 3:
        raise SystemExit(f"--back-fill: 'knots;yc;power', got {spec!r}")
    try:
        knots, yc, power = S.parse_knots(parts[0]), float(parts[1]), float(parts[2])
    except ValueError as e:
        raise SystemExit(f"--back-fill: {e}")
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    moved, most = 0, 0.0
    for v in gar.data.vertices:
        p = mw @ v.co
        dy = S.back_fill_dy(p.x, p.y, p.z, knots, yc, power)
        if dy > 0:
            v.co = mi @ Vector((p.x, p.y + dy, p.z))
            moved += 1
            most = max(most, dy)
    gar.data.update()
    return {"moved": moved, "most_mm": round(1000 * most, 1), "knots": knots, "yc": yc, "power": power}


def pull_in(gar, kinds, body, top, cfg) -> dict:
    """r12 A4 (--pull-in): the bib and the back panel brought in to the spec's standoff from the body (the skin and the
    body_removed faces under the top; clothes_stiff_geom.PULL_IN), each as a whole (pull_amounts: the inward amounts
    smoothed over the plate, held off the top by `min`), after --top-body, which rebuilt the top tight on the body
    while the plates kept clearing the dress stage's looser top. Every other garment vertex near a plate (the pocket,
    the buttons and buckles, the straps' ends, the patch) takes its nearest plate vertex's move by carry_weight; the
    legs, the band and the turn-ups stay. Only positions move: the weights come later (--stiff)."""
    me, mw, mi = gar.data, gar.matrix_world, gar.matrix_world.inverted()
    ti = [i for i, m in enumerate(me.materials) if m and m.name == "trousers"][0]
    btree = _world_tree([body] + [x for x in (bpy.data.objects.get("body_removed"),) if x is not None])
    ttree = _world_tree([top]) if top is not None else None
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    isl = islands(bm, ti)
    owner = {}
    for c, k in zip(isl, kinds):
        for f in c:
            for v in f.verts:
                owner[v.index] = k
    co0 = {v.index: mw @ v.co for v in bm.verts}
    move: dict[int, Vector] = {}
    rep: dict = {}
    for kind in ("bib_front", "bib_back"):
        faces = [f for c, k in zip(isl, kinds) if k == kind for f in c]
        if not faces:
            continue
        vs = sorted({v.index for f in faces for v in f.verts})
        at = {v: i for i, v in enumerate(vs)}
        fs = {f.index for f in faces}
        nbrs = [[at[e.other_vert(bm.verts[v]).index] for e in bm.verts[v].link_edges
                 if any(g.index in fs for g in e.link_faces)] for v in vs]
        gap, target, most, fade, nor = [], [], [], [], []
        for v in vs:
            p = co0[v]
            loc, _n, _f, d = btree.find_nearest(p)
            n = (p - loc).normalized() if loc is not None and d > 1e-6 else Vector((0.0, 0.0, 0.0))
            gap.append(d if loc is not None else 0.0)
            nor.append(n)
            target.append(S.pull_target(p.z, kind == "bib_back", cfg))
            fade.append(S.ramp(p.z, *S.pull_ramp(cfg, kind == "bib_back")) if loc is not None else 0.0)
            room = 1.0
            if ttree is not None:
                lt, nt, _ft, dt = ttree.find_nearest(p, 0.08)
                if lt is not None:
                    room = abs((p - lt).dot(nt)) - (cfg["min_back"] if kind == "bib_back" and
                                                    not math.isnan(cfg.get("min_back", math.nan)) else cfg["min"])
            most.append(max(0.0, room))
        amt = S.pull_amounts(gap, target, most, fade, nbrs, int(cfg["rounds"]))
        for v, a, n in zip(vs, amt, nor):
            move[v] = Vector(S.pull_dir(tuple(n), int(cfg["axis"]))) * a * S.side_scale(
                n.y, cfg.get("side_k", 0.0), cfg.get("side_lo", 0.0), cfg.get("side_hi", 0.0))
        # the carried vertices: everything but the plates, the legs, the band and the turn-ups
        kd = KDTree(len(vs))
        for i, v in enumerate(vs):
            kd.insert(co0[v], i)
        kd.balance()
        carried, cmost = 0, 0.0
        for v in bm.verts:
            if owner.get(v.index) in ("bib_front", "bib_back", "legs", "band", "cuff"):
                continue
            _c, i, d = kd.find(co0[v.index])
            w = S.carry_weight(d, cfg["reach0"], cfg["reach1"]) if i is not None else 0.0
            if w <= 0:
                continue
            m = move[vs[i]] * w
            if m.length > 1e-7:
                move[v.index] = move.get(v.index, Vector()) + m
                carried += 1
                cmost = max(cmost, m.length)
        a = np.array(amt)
        rep[kind] = {"verts": len(vs), "moved": int((a > 1e-4).sum()), "most_mm": round(float(a.max()) * 1000, 1),
                     "mean_mm": round(float(a.mean()) * 1000, 1),
                     "held_by_top": int(sum(1 for x, m in zip(amt, most) if x >= m - 1e-6)),
                     "carried": carried, "carried_most_mm": round(cmost * 1000, 1),
                     # the centre column (|x| < 1.5 cm) by height: z, gap to the skin, target, move, room (mm)
                     "centre": [[round(co0[v].z, 3)] + [round(x * 1000, 1) for x in (g, t, a_, m_)]
                                for v, g, t, a_, m_ in sorted(zip(vs, gap, target, amt, most), key=lambda r: co0[r[0]].z)
                                if abs(co0[v].x) < 0.015]}
    for v, m in move.items():
        bm.verts[v].co = mi @ (co0[v] + m)
    bm.to_mesh(me)
    bm.free()
    return rep


STIFF_KIND = {"bib_front": "bib", "pocket": "bib", "bib_back": "back", "patch": "back", "band": "band",
              "legs": "legs", "strap": "strap", "seat_pocket": "legs",  # r12 G: the seat pockets ride the seat
              "side": "back"}  # r12 AB: the side closes ride the plates (UpperChest over the hinge, like both bibs)


def stiff_weights(gar, isl, kinds, hw_islands, cfg) -> dict:
    """The stiff parts' vertices take clothes_stiff_geom.plan's weights (see there): the trousers islands by their
    part, a hardware island by its place (under 1.10 m the band's buttons, else the bib's or the back's by y)."""
    me, mw = gar.data, gar.matrix_world
    kind_of = {}
    for comp, kind in zip(isl, kinds):
        k = STIFF_KIND.get(kind)
        if k:
            for fi in comp:
                for i in me.polygons[fi].vertices:
                    kind_of[i] = k
    for comp in hw_islands:
        vs = {i for fi in comp for i in me.polygons[fi].vertices}
        c = sum((mw @ me.vertices[i].co for i in vs), Vector()) / len(vs)
        k = "band" if c.z < 1.10 else ("bib" if c.y < 0 else "back")
        for i in vs:
            kind_of[i] = k
    gnames = {g.index: g.name for g in gar.vertex_groups}
    groups = {g.name: g for g in gar.vertex_groups}
    count: dict[str, int] = {}
    for i, k in kind_of.items():
        v = me.vertices[i]
        p = mw @ v.co
        own = {gnames[g.group]: g.weight for g in v.groups if g.weight > 0}
        w = S.plan(k, p.x, p.y, p.z, own or {"Hips": 1.0}, cfg)
        if w is None:
            continue
        for g in list(v.groups):
            gar.vertex_groups[g.group].remove([i])
        for n, x in w.items():
            if n not in groups:
                groups[n] = gar.vertex_groups.new(name=n)
            groups[n].add([i], x, "REPLACE")
        count[k] = count.get(k, 0) + 1
    if cfg.get("strap_smooth"):
        # the straps' weights smoothed along them, their ends on the plates pinned (clothes_stiff_geom)
        sv = sorted(i for i, k in kind_of.items() if k == "strap")
        at = {i: n for n, i in enumerate(sv)}
        nb = [[] for _ in sv]
        for e in me.edges:
            a, b = e.vertices
            if a in at and b in at:
                nb[at[a]].append(at[b])
                nb[at[b]].append(at[a])
        gnames = {g.index: g.name for g in gar.vertex_groups}
        ws = [{gnames[g.group]: g.weight for g in me.vertices[i].groups if g.weight > 0} for i in sv]
        ends = cfg["strap_end"]
        zs = [(mw @ me.vertices[i].co) for i in sv]   # free between the plate's end and strap_top: both pinned
        free = [ends[0 if p.y < 0 else 1] < p.z < cfg["strap_top"] for p in zs]
        for i, w in zip(sv, S.smooth_weights(ws, nb, free, cfg["strap_smooth"])):
            for g in list(me.vertices[i].groups):
                gar.vertex_groups[g.group].remove([i])
            for n, x in w.items():
                if n not in groups:
                    groups[n] = gar.vertex_groups.new(name=n)
                groups[n].add([i], x, "REPLACE")
        count["strap_smoothed"] = sum(free)
    return count


def weights_of(obj) -> list[dict]:
    names = {g.index: g.name for g in obj.vertex_groups}
    return [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in obj.data.vertices]


def uv_repair(gar, ti: int, factor: float = 3.0, rounds: int = 3) -> dict:
    """art #199 r12 AD (--uv-repair; the director on ab11i: the band's lower stitch kinked into a V at the centre back,
    a vertical crease through the band and a dark crack down the wedge under it): two faces there, one of the band's
    at its lower edge (made by close_band_slit's hole fill) and one of the legs' under it (zip_back's slit), had UVs
    spanning the atlas (95 and 7 times the garment's median UV size per metre, ac4's faces 9776 and 7115), so each drew
    a squeezed streak of the whole map. A denim face whose UV edge per 3D edge is over `factor` times the median (or
    under 1/factor) takes its UVs from an affine map of its best edge neighbour (a sane one sharing the most
    vertices with it, then the largest): the neighbour's three first corners fix the map from its plane to UV,
    and the face's vertices, laid in that plane, are mapped. Returns the faces repaired and the worst ratio left
    (either way off the median)."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    mw = gar.matrix_world

    def ratio(f) -> float:
        L = f.loops
        e3 = max(((mw @ L[i].vert.co) - (mw @ L[i - 1].vert.co)).length for i in range(len(L)))
        e2 = max((L[i][uvl].uv - L[i - 1][uvl].uv).length for i in range(len(L)))
        return e2 / e3 if e3 > 1e-6 else 0.0

    den = [f for f in bm.faces if f.material_index == ti]
    rs = [r for r in (ratio(f) for f in den) if r > 0]
    if not rs:
        bm.free()
        return {"repaired": 0}
    med = float(np.median(rs))

    def off(f) -> bool:
        r = ratio(f)
        return r > factor * med or 0 < r < med / factor

    fixed = 0
    for _r in range(rounds):
        bad = [f for f in den if off(f)]
        if not bad:
            break
        for f in bad:
            nbs = [g for e in f.edges for g in e.link_faces if g is not f and g.material_index == ti and not off(g)]
            if not nbs:
                continue
            g = max(nbs, key=lambda g: (len({v for v in g.verts} & {v for v in f.verts}), g.calc_area()))
            q = [mw @ lp.vert.co for lp in g.loops[:3]]
            uv = [lp[uvl].uv.copy() for lp in g.loops[:3]]
            e1, e2 = q[1] - q[0], q[2] - q[0]
            n = e1.cross(e2)
            if n.length < 1e-12:
                continue
            ax = e1.normalized()
            ay = n.normalized().cross(ax)
            M = np.array([[e1.dot(ax), e2.dot(ax)], [e1.dot(ay), e2.dot(ay)]])
            U = np.array([[uv[1].x - uv[0].x, uv[2].x - uv[0].x], [uv[1].y - uv[0].y, uv[2].y - uv[0].y]])
            try:
                A = U @ np.linalg.inv(M)
            except np.linalg.LinAlgError:
                continue
            for lp in f.loops:
                d = (mw @ lp.vert.co) - q[0]
                w = A @ np.array([d.dot(ax), d.dot(ay)])
                lp[uvl].uv = (uv[0].x + w[0], uv[0].y + w[1])
            fixed += 1
    left = max((max(ratio(f) / med, med / ratio(f)) for f in den if ratio(f) > 0), default=0.0)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"repaired": fixed, "median_uv_per_m": round(med, 4), "worst_ratio_left": round(left, 2)}


def side_overlap(gar, ti: int, reach: float, ext_bib: float, ext_side: float) -> dict:
    """art #199 r12 AD (--side-overlap reach,ext_bib,ext_side, after --side-join; ac2 still showed a thin dark line
    with a white sliver at the side panel's join to the front bib, side_L and side_R): rays in round the flanks in the
    Idle stand (gap.py, ray.py) went between the bib's side rim and the panel's front to the top at z 1.05-1.14: the
    bib's rim ends at 2.3 degrees round (from +x toward the back), the panel's foremost fold at 2.7 (0.9 mm apart, the
    panel not under the bib there), and side_join's shared weights keep that as it is. Each piece's rim facing the
    other runs on further along its own surface (away from its inside: the rim vertex minus its inner neighbours'
    mean, in the surface): the front bib's side rim within reach of the panel by ext_bib (over the panel), the panel's
    front rim within reach of the bib by ext_side (under the bib; 0: off). The bib's lap widens the bib by about twice
    ext_bib (ad8: 5 mm, bib_bottom_w 24.27 -> 25.20 against 24.0 +- 0.8; ad15: 2.5 mm, 24.71), so it stays small; the
    panel's lap alone left cracks at z 1.05-1.075 (ad12), and at 10 mm it poked through the bib in the stand (ad14),
    so the recipe leaves it off. Returns the rim vertices moved per piece."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    if "side" not in kinds or "bib_front" not in kinds:
        bm.free()
        return {"skipped": "no side panel or front bib"}
    out = {}
    for mover, other, ext in (("bib_front", "side", ext_bib), ("side", "bib_front", ext_side)):
        if ext <= 0:
            continue
        pts = [mw @ v.co for c, k in zip(isl, kinds) if k == other for f in c for v in f.verts]
        tree = KDTree(len(pts))
        for j, p in enumerate(pts):
            tree.insert(p, j)
        tree.balance()
        move = {}
        for c, k in zip(isl, kinds):
            if k != mover:
                continue
            own = {v for f in c for v in f.verts}
            for v in own:
                if not v.is_boundary:
                    continue
                p = mw @ v.co
                if tree.find(p)[2] > reach:
                    continue
                inn = [e.other_vert(v) for e in v.link_edges if not e.is_boundary and e.other_vert(v) in own]
                if not inn:
                    continue
                t = p - sum((mw @ u.co for u in inn), Vector()) / len(inn)
                n = (mw.to_3x3() @ v.normal).normalized()
                t -= n * t.dot(n)
                if t.length > 1e-6 and abs(t.normalized().z) < 0.5:  # the upright rim (top and bottom stay)
                    move[v] = t.normalized() * ext
        for v, dv in move.items():
            v.co = mi @ (mw @ v.co + dv)
        out[mover] = {"rim_moved": len(move), "ext_mm": round(ext * 1000, 1)}
    bm.to_mesh(me)
    bm.free()
    me.update()
    return out


def back_lap(gar, ti: int, reach: float, under: float, over: float) -> dict:
    """art #199 r12 AH (--back-lap reach,under,over, after --side-overlap; af31's Idle at the right flank: a slit at the
    side panel's join to the back panel with the panel's own stitching showing in it): the side panel's back rim is
    meant to lie under the back panel, the back panel's side rim over the side panel, but the two rims cross (lap.py:
    the right panel's rim 2-4 mm outside the back panel at z 1.058-1.068 and 6 mm inside it at 1.09; the back's rim 2 mm
    inside the panel at 1.06). Each side panel rim vertex within reach of the back panel goes to `under` m inside it
    (along the back panel's normal), each back panel rim vertex within reach of a side panel to `over` m outside that;
    the first ring inside the rim moves half as far. Rest geometry only: --side-join gives the rims each other's
    weights. Only the upright rims move (af32: the back panel's foot moved too and opened the band's top edge, jFw_R
    Jog 6-11). Returns the vertices moved per piece and the largest move in mm."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    nm = mw.to_3x3()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    if "side" not in kinds or "bib_back" not in kinds:
        bm.free()
        return {"skipped": "no side panel or back panel"}

    def tree(kind):
        vs, ps = [], []
        for c, k in zip(isl, kinds):
            if k == kind:
                for f in c:
                    ps.append(list(range(len(vs), len(vs) + len(f.verts))))
                    vs += [mw @ v.co for v in f.verts]
        return BVHTree.FromPolygons(vs, ps)

    out = {}
    plan = []
    for mover, other, sign, gap in (("side", "bib_back", -1.0, under), ("bib_back", "side", 1.0, over)):
        t = tree(other)
        move = {}
        for c, k in zip(isl, kinds):
            if k != mover:
                continue
            own = {v for f in c for v in f.verts}
            for v in own:
                if not v.is_boundary:
                    continue
                p = mw @ v.co
                loc, n, _, d = t.find_nearest(p)
                if loc is None or d > reach:
                    continue
                inn = [e.other_vert(v) for e in v.link_edges if not e.is_boundary and e.other_vert(v) in own]
                if not inn:
                    continue
                w = p - sum((mw @ u.co for u in inn), Vector()) / len(inn)
                vn = (nm @ v.normal).normalized()
                w -= vn * w.dot(vn)
                if w.length < 1e-6 or abs(w.normalized().z) >= 0.5:  # the upright rims only: the feet by the band stay
                    continue
                s_ = (p - loc).dot(n)
                if sign * s_ < gap:  # under: s must be <= -gap; over: s must be >= gap
                    move[v] = n * (sign * gap - s_)
            ring = {}
            for v, dv in move.items():
                for e in v.link_edges:
                    u = e.other_vert(v)
                    if u in own and u not in move:
                        ring.setdefault(u, []).append(dv)
            for u, dvs in ring.items():
                move[u] = sum(dvs, Vector()) / len(dvs) * 0.5
        plan.append(move)
        out[mover] = {"moved": len(move), "most_mm": round(max((d.length for d in move.values()), default=0) * 1000, 1)}
    for move in plan:
        for v, dv in move.items():
            v.co = mi @ (mw @ v.co + dv)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return out


def side_join(gar, ti: int, reach: float) -> dict:
    """art #199 r12 AC (--side-join, after --pose-rest; the director on ab11i: a thin dark crack with a white sliver
    down the side panel's join to the bib): the side close keeps the body's weights while the bib and the back panel
    move as plates, so in the stand the bib's side edge swept 1-2 cm back over the panel's tucked front end and the
    top showed between them (at rest the end lies 1 cm under the bib). Each side panel vertex near an end takes that
    plate's weights, those of the nearest vertex of the front bib (or the back panel) island, by a smoothstep of its
    distance from it (all of them at 0, none from `reach` m), so its ends move with the plates and stay under them;
    the rest of it keeps its own. Changes the stand: run after --pose-rest."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = gar.matrix_world
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    vs = {}
    for c, kd in zip(isl, kinds):
        if kd in ("side", "bib_front", "bib_back"):
            vs.setdefault(kd, set()).update(v.index for f in c for v in f.verts)
    bm.free()
    if "side" not in vs:
        return {"skipped": "no side panel"}
    co = [mw @ v.co for v in me.vertices]
    w0 = weights_of(gar)
    trees = {}
    for kd in ("bib_front", "bib_back"):
        ids = sorted(vs.get(kd, ()))
        if ids:
            t = KDTree(len(ids))
            for j, i in enumerate(ids):
                t.insert(co[i], j)
            t.balance()
            trees[kd] = (t, ids)
    groups = {g.name: g for g in gar.vertex_groups}
    moved, most = 0, 0.0
    for i in sorted(vs["side"]):
        shares = []
        for kd, (t, ids) in trees.items():
            _c, j, d = t.find(co[i])
            k = max(0.0, 1.0 - d / reach)
            shares.append((k * k * (3 - 2 * k), w0[ids[j]]))
        tot = sum(k for k, _w in shares)
        if tot <= 0:
            continue
        own = max(0.0, 1.0 - tot)
        mix = {n: x * own for n, x in w0[i].items()}
        for k, w in shares:
            for n, x in w.items():
                mix[n] = mix.get(n, 0.0) + x * k / max(1.0, tot)
        mix = S.top(S.normalise(mix))
        for g in list(me.vertices[i].groups):
            gar.vertex_groups[g.group].remove([i])
        for n, x in mix.items():
            if n not in groups:
                groups[n] = gar.vertex_groups.new(name=n)
            groups[n].add([i], x, "REPLACE")
        moved += 1
        most = max(most, tot)
    return {"side_verts": len(vs["side"]), "reweighted": moved, "reach_m": reach,
            "plates": sorted(trees), "largest_share": round(most, 3)}


def pose_rest(arm, before: dict, clip: str) -> dict:
    """--pose-rest (r7): every vertex of the objects in `before` (name -> its weights before --stiff/--follow) whose
    weights changed gets the rest at which, in `clip`'s first frame (the stand), it lands where its old weights put
    it (clothes_stiff_geom.rest_at_pose). The plates then fit the stand as the body's weights did and still move as
    plates: r6's plates kept the T-pose's shape and stood off the belly in Idle."""
    import garment_motion as GM
    act = GM.action_for(clip)
    if act is None:
        raise SystemExit(f"--pose-rest: no clip {clip}")
    ad = arm.animation_data or arm.animation_data_create()
    keep, keep_pos, keep_frame = ad.action, arm.data.pose_position, bpy.context.scene.frame_current
    ad.action = act
    arm.data.pose_position = "POSE"
    bpy.context.scene.frame_set(int(round(act.frame_range[0])))
    bpy.context.view_layer.update()
    aw = arm.matrix_world
    mats = {pb.name: [list(r) for r in (aw @ pb.matrix @ pb.bone.matrix_local.inverted() @ aw.inverted())[:3]]
            for pb in arm.pose.bones}
    ad.action = keep
    arm.data.pose_position = keep_pos
    bpy.context.view_layer.update()
    rep = {}
    for name, old_all in before.items():
        obj = bpy.data.objects[name]
        mw, mi = obj.matrix_world, obj.matrix_world.inverted()
        moved, most, skipped = 0, 0.0, 0
        for v, old, new in zip(obj.data.vertices, old_all, weights_of(obj)):
            old = {n: x for n, x in old.items() if n in mats}   # groups that are no bones do not deform
            new = {n: x for n, x in new.items() if n in mats}
            if set(old) == set(new) and all(abs(old[n] - new[n]) < 1e-5 for n in old):
                continue
            if not old or not new:
                skipped += 1
                continue
            p = mw @ v.co
            r = Vector(S.rest_at_pose(p, S.normalise(old), S.normalise(new), mats))
            most = max(most, (r - p).length)
            v.co = mi @ r
            moved += 1
        obj.data.update()
        rep[name] = {"moved": moved, "most_mm": round(most * 1000, 1), "skipped": skipped}
    rep["clip"] = act.name
    return rep


def weld_seams(obj, dist: float, min_dot: float = 0.5, gap: float = 0.0) -> dict:
    """r8: the top's seam vertices welded. The shell copies the body's split seams (sleeves, armpits, shoulders) as
    separate vertices at one place; their weights differ after the influence cut, follow and pose-rest, so in a pose
    they part by up to 3 mm and thin lines of skin show through. Pairs closer than dist whose normals agree (not a
    folded hem's two layers) are welded; the loops keep their UVs, so the exporter splits them again at one place.
    gap > 0: the seams already open at rest are closed too (close_gaps)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    kd = KDTree(len(bm.verts))
    for v in bm.verts:
        kd.insert(v.co, v.index)
    kd.balance()
    target = {}
    for v in bm.verts:
        if v in target:
            continue
        for _co, j, _d in kd.find_range(v.co, dist):
            w = bm.verts[j]
            if j <= v.index or w in target or v.normal.dot(w.normal) < min_dot:
                continue
            target[w] = v
    n = len(target)
    if n:
        bmesh.ops.weld_verts(bm, targetmap=target)
    closed = close_gaps(bm, gap, min_dot) if gap > 0 else 0
    if n or closed:
        bm.to_mesh(me)
    bm.free()
    me.update()
    return {"welded": n, "gaps_closed": closed, "verts": len(me.vertices)}


def close_gaps(bm, gap: float, min_dot: float) -> int:
    """r8: the seams that opened at rest (the two sides up to gap apart, both open): each open vertex is paired with
    the nearest open vertex across its seam (normals agreeing, no face shared, the step across the seam rather than
    along it, the same strongest bone: not a sleeve onto the trunk at the armpit), nearest pairs first, and both are
    welded at their midpoint raised to the outer one's height. Hems are left alone: along a hem the next
    open vertex lies along the edge, a folded hem's layers face opposite ways."""
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    opens = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    if not opens:
        return 0
    dl = bm.verts.layers.deform.active

    def bone(v):
        return max(v[dl].items(), key=lambda gw: gw[1])[0] if dl is not None and len(v[dl]) else None
    kd = KDTree(len(opens))
    for k, v in enumerate(opens):
        kd.insert(v.co, k)
    kd.balance()
    cands = []
    for k, v in enumerate(opens):
        t = Vector()
        for e in v.link_edges:
            if e.is_boundary:
                d = e.other_vert(v).co - v.co
                t += d if d.dot(t) >= 0 else -d
        t = t.normalized() if t.length > 0 else t
        faces = set(v.link_faces)
        for _co, j, d in kd.find_range(v.co, gap):
            w = opens[j]
            if j == k or d < 1e-7 or faces & set(w.link_faces) or v.normal.dot(w.normal) < min_dot:
                continue
            if abs((w.co - v.co).normalized().dot(t)) > 0.5 or bone(v) != bone(w):
                continue
            cands.append((d, k, j))
    cands.sort()
    used, target = set(), {}
    for d, k, j in cands:
        if k in used or j in used:
            continue
        used.update((k, j))
        v, w = opens[k], opens[j]
        n = (v.normal + w.normal).normalized()
        mid = (v.co + w.co) / 2 + n * abs((w.co - v.co).dot(n)) / 2
        v.co = mid
        w.co = mid
        target[w] = v
    if target:
        bmesh.ops.weld_verts(bm, targetmap=target)
    return len(target)


def clear_pokes(top, body, radius: float, extra: float, reach: float = 0.015) -> dict:
    """r8: the top pushed out where the body pokes through it at rest (the left armpit's 5-6 mm rest fault under the
    back strap's side). A body vertex counts when its nearest top point lies inside a closed face (not past a hem)
    within reach, on the top's outer side, facing as the face does; the top's vertices within radius of it move out along their normals by its
    depth plus extra, fading with distance."""
    dg = bpy.context.evaluated_depsgraph_get()
    be = body.evaluated_get(dg)
    bme = be.to_mesh()
    bco = [body.matrix_world @ v.co for v in bme.vertices]
    rot = body.matrix_world.to_3x3()
    bno = [(rot @ v.normal).normalized() for v in bme.vertices]
    be.to_mesh_clear()
    mw, inv = top.matrix_world, top.matrix_world.inverted()
    bm = bmesh.new()
    bm.from_mesh(top.data)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    tree = BVHTree.FromBMesh(bm)
    kd = KDTree(len(bm.verts))
    for v in bm.verts:
        kd.insert(mw @ v.co, v.index)
    kd.balance()
    push = {}
    pokes = 0
    trot = mw.to_3x3()
    for c, bn in zip(bco, bno):
        loc, nor, fi, d = tree.find_nearest(inv @ c, reach)
        if loc is None or any(e.is_boundary for e in bm.faces[fi].edges):
            continue
        if (trot @ nor).normalized().dot(bn) < 0.5:  # skin facing another way: an arm by the trunk's side
            continue
        depth = (inv @ c - loc).dot(nor)
        if depth <= 0:
            continue
        pokes += 1
        for _co, j, dd in kd.find_range(c, radius):
            fall = 1.0 - dd / radius
            push[j] = max(push.get(j, 0.0), (depth + extra) * fall * fall * (3 - 2 * fall))
    for j, a in push.items():
        v = bm.verts[j]
        v.co += v.normal * a
    if push:
        bm.to_mesh(top.data)
    bm.free()
    top.data.update()
    return {"body_pokes": pokes, "moved": len(push),
            "most_mm": round(1000 * max(push.values()), 1) if push else 0.0}


def bridge_seams(obj, gap: float, min_dot: float = 0.7, at=None) -> dict:
    """r9: the top's seams still open at rest (sleeves, armpits, shoulders: the two sides up to gap apart) closed by
    new faces between their edges, at the top's own place: no vertex moves and none changes its weights (r8's
    --weld-gap welded them at their midpoint and pulled the top into the body). Each open edge takes, for both its
    ends, the nearest open vertex across it (on its open side, the step across the seam rather than along it, normals
    agreeing, no face shared: a folded hem's layers face opposite ways, along a hem the next vertex lies along it); a
    quad or a triangle joins them, wound as its neighbours face. The new corners take their own side's UVs.
    at: (positions, normals) per vertex in a pose (polish: Idle's first frame, where the sleeve's and the trunk's
    edges meet at the armpit; at rest they lie apart over the skin and a bridge there is pierced in motion)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.normal_update()
    opens = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    if not opens:
        bm.free()
        return {"bridged": 0, "open_verts": 0}
    if at is None:
        at = ([v.co.copy() for v in bm.verts], [v.normal.copy() for v in bm.verts])
    P, NO = at[0], at[1]
    kd = KDTree(len(opens))
    for k, v in enumerate(opens):
        kd.insert(P[v.index], k)
    kd.balance()
    uvl = bm.loops.layers.uv.active

    def partner(v, t, side):
        best = None
        near = {x for f in v.link_faces for x in f.verts}
        for _c, j, d in kd.find_range(P[v.index], gap):
            w = opens[j]
            if w in near or d < 1e-6 or NO[v.index].dot(NO[w.index]) < min_dot:
                continue
            step = (P[w.index] - P[v.index]) / d
            if abs(step.dot(t)) > 0.5 or step.dot(side) <= 0:
                continue
            if best is None or d < best[0]:
                best = (d, w)
        return best[1] if best else None

    made = 0
    for e in sorted((e for e in bm.edges if e.is_boundary), key=lambda e: e.calc_length()):
        if not e.is_valid or not e.is_boundary:
            continue
        a, b = e.verts
        f0 = e.link_faces[0]
        t = (P[b.index] - P[a.index]).normalized()
        side = (P[a.index] + P[b.index]) / 2 - sum((P[x.index] for x in f0.verts), Vector()) / len(f0.verts)
        side = (side - t * side.dot(t)).normalized()
        pa, pb = partner(a, t, side), partner(b, t, side)
        vs = [x for x in (a, b, pb, pa) if x is not None]
        vs = [x for k, x in enumerate(vs) if x not in vs[:k]]
        if len(vs) < 3 or bm.faces.get(vs) is not None:
            continue
        try:
            f = bm.faces.new(vs)
        except ValueError:
            continue
        f.material_index = f0.material_index
        f.smooth = True
        q = [P[x.index] for x in f.verts]
        fn = (q[1] - q[0]).cross(q[2] - q[0])
        if fn.dot(NO[a.index] + NO[b.index]) < 0:
            f.normal_flip()
        if uvl is not None:
            own = {l.vert: l[uvl].uv.copy() for l in f0.loops}
            for l in f.loops:
                src = l.vert if l.vert in own else (a if l.vert is pa else b)
                l[uvl].uv = own.get(src, own[a])
        made += 1
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"bridged": made, "open_verts": len(opens)}


def unfold(obj, body, keep, rounds: int = 12, clear: float = 0.002, fold_deg: float = 90.0,
           faces_only=None) -> dict:
    """r9: folded and crumpled patches flattened at rest: a face counts as folded when it faces against the body
    under it (its normal against the nearest skin's by more than 100 deg) or meets a neighbour at fold_deg or more;
    its vertices and their ring (not on an open edge) move halfway to their neighbours' mean per round, then out of
    the skin to clear. keep(world point) -> bool limits the zone; faces_only: the face indices allowed (an island).
    The Meshy trousers' flaps at the hips, the top's crumples at the armpits and the bib's edges (r8 shoulder_L,
    bib_L, hip_R)."""
    dg = bpy.context.evaluated_depsgraph_get()
    be = body.evaluated_get(dg)
    bme = be.to_mesh()
    bb = bmesh.new()
    bb.from_mesh(bme)
    be.to_mesh_clear()
    bb.transform(body.matrix_world)
    bb.normal_update()
    tree = BVHTree.FromBMesh(bb)
    mw, inv = obj.matrix_world, obj.matrix_world.inverted()
    rot = mw.to_3x3()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    allowed = set(faces_only) if faces_only is not None else None
    cos_fold = math.cos(math.radians(fold_deg))

    def folded():
        bad = set()
        bm.normal_update()
        for f in bm.faces:
            if allowed is not None and f.index not in allowed:
                continue
            c = mw @ f.calc_center_median()
            if not keep(c):
                continue
            loc, nor, _fi, _d = tree.find_nearest(c, 0.08)
            if loc is not None and (rot @ f.normal).normalized().dot(nor) < -0.17:
                bad.add(f)
                continue
            for e in f.edges:
                if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < cos_fold:
                    bad.add(f)
                    break
        return bad

    first = len(folded())
    moved = set()
    left = first
    for _ in range(rounds):
        bad = folded()
        left = len(bad)
        if not bad:
            break
        vs = {v for f in bad for v in f.verts}
        vs |= {e.other_vert(v) for v in list(vs) for e in v.link_edges}
        vs = {v for v in vs if not any(e.is_boundary for e in v.link_edges)}
        new = {}
        for v in vs:
            nb = [e.other_vert(v).co for e in v.link_edges]
            new[v] = v.co * 0.5 + sum(nb, Vector()) / len(nb) * 0.5
        for v, c in new.items():
            w = mw @ c
            loc, nor, _fi, _d = tree.find_nearest(w, 0.05)
            if loc is not None and (w - loc).dot(nor) < clear:
                w = w + nor * (clear - (w - loc).dot(nor))
            v.co = inv @ w
            moved.add(v.index)
    else:
        left = len(folded())
    bm.to_mesh(obj.data)
    bm.free()
    bb.free()
    obj.data.update()
    return {"folded_faces": first, "left": left, "moved": len(moved)}



def unfold_posed(obj, body, arm, clip: str, keep, fold_deg: float, rounds: int, clear: float = 0.003,
                 faces_only=None) -> dict:
    """r12 A6: folds smoothed in the pose the review and the game see (clip's first frame), not at rest: the rebuilt
    top's offset folds into the armpit crease only once the arms hang (r12a5's grey wedges with kinked stripes beside
    the bib's edges), and Meshy's crumples along the trousers' outseam cast thin shadows in the High look (leg_L's
    streaks; the studio light, without shadows, shows none). In the posed mesh a face counts as folded when it meets
    a neighbour at fold_deg or more or faces against the posed skin under it; its vertices and their ring (not on an
    open edge) relax halfway to their neighbours' mean per round and stay clear of the posed skin; each moved vertex
    then gets the rest that its own weights carry to its new posed place (clothes_stiff_geom.rest_from_posed).
    keep(world point) -> bool limits the zone; faces_only: the face indices allowed. The UVs stay."""
    import garment_motion as GM
    act = GM.action_for(clip)
    if act is None:
        raise SystemExit(f"--unfold-posed: no clip {clip}")
    ad = arm.animation_data or arm.animation_data_create()
    keep_act, keep_pos = ad.action, arm.data.pose_position
    ad.action = act
    arm.data.pose_position = "POSE"
    bpy.context.scene.frame_set(int(round(act.frame_range[0])))
    bpy.context.view_layer.update()
    aw = arm.matrix_world
    mats = {pb.name: [list(r) for r in (aw @ pb.matrix @ pb.bone.matrix_local.inverted() @ aw.inverted())[:3]]
            for pb in arm.pose.bones}
    dg = bpy.context.evaluated_depsgraph_get()
    bb = _world_bm([body], dg)
    tree = BVHTree.FromBMesh(bb)
    ev = obj.evaluated_get(dg)
    em = ev.to_mesh()
    posed = [tuple(obj.matrix_world @ v.co) for v in em.vertices]
    ev.to_mesh_clear()
    ad.action = keep_act
    arm.data.pose_position = keep_pos
    bpy.context.view_layer.update()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    if len(posed) != len(bm.verts):
        bm.free()
        bb.free()
        raise SystemExit(f"--unfold-posed: {obj.name}'s posed mesh has another vertex count")
    rest_at = [v.co.copy() for v in bm.verts]
    for v, p in zip(bm.verts, posed):
        v.co = Vector(p)
    allowed = set(faces_only) if faces_only is not None else None
    cos_fold = math.cos(math.radians(fold_deg))
    nbrs = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    edge_v = {v.index for v in bm.verts if any(e.is_boundary for e in v.link_edges)}

    def folded():
        bm.normal_update()
        bad = set()
        for f in bm.faces:
            if allowed is not None and f.index not in allowed:
                continue
            c = f.calc_center_median()
            if not keep(c):
                continue
            loc, nor, _fi, _d = tree.find_nearest(c, 0.04)
            if loc is not None and f.normal.dot(nor) < -0.17:
                bad.add(f)
                continue
            for e in f.edges:
                if len(e.link_faces) == 2 and e.link_faces[0].normal.dot(e.link_faces[1].normal) < cos_fold:
                    bad.add(f)
                    break
        return bad

    first = len(folded())
    left, moved = first, set()
    for _ in range(rounds):
        bad = folded()
        left = len(bad)
        if not bad:
            break
        vs = {v.index for f in bad for v in f.verts}
        vs |= {j for i in list(vs) for j in nbrs[i]}
        vs -= edge_v
        pts = S.relax_moving([tuple(v.co) for v in bm.verts], nbrs, vs, 0.5)
        for i in vs:
            w = Vector(pts[i])
            loc, nor, _fi, _d = tree.find_nearest(w, 0.05)
            if loc is not None and (w - loc).dot(nor) < clear:
                w = w + nor * (clear - (w - loc).dot(nor))
            bm.verts[i].co = w
            moved.add(i)
    else:
        left = len(folded())
    after = {i: Vector(bm.verts[i].co) for i in moved}
    bm.free()
    bb.free()
    mi = obj.matrix_world.inverted()
    wts = weights_of(obj)
    most, skipped = 0.0, 0
    for i, q in after.items():
        w = {n: x for n, x in wts[i].items() if n in mats}
        if not w:
            skipped += 1
            continue
        r = mi @ Vector(S.rest_from_posed(tuple(q), w, mats))
        most = max(most, (r - rest_at[i]).length)
        obj.data.vertices[i].co = r
    obj.data.update()
    return {"clip": act.name, "folded_faces": first, "left": left, "moved": len(after) - skipped,
            "most_mm": round(1000 * most, 1), "skipped": skipped}


def steel(spec: str) -> dict:
    """r12 A6 (--steel r,g,b,metallic,roughness; colour in sRGB): the `hardware` material's values. r12a5's buckles
    (flat frames, metallic 0.9, roughness 0.32) mirrored the High look's key light and read pure white at some
    angles (buckle_R, shoulder_L's and armpit_FL's slider) while buckle_L read grey."""
    r, g, b, metal, rough = floats(spec)
    mat = bpy.data.materials["hardware"]
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    lin = T.to_linear(np.array([r, g, b]))
    bsdf.inputs["Base Color"].default_value = (float(lin[0]), float(lin[1]), float(lin[2]), 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    return {"srgb": [r, g, b], "metallic": metal, "roughness": rough}



def drop_normal_maps(names: list[str]) -> dict:
    """r12 A6 (--drop-normal top,...): the named materials' normal map images replaced by a flat 8 px one (the node
    stays: godot-check --textured wants a normal map on every textured surface). The top's normal map is Meshy's old
    shirt's (its creases baked to the old shirt's surface); the rebuilt top (--top-body) is a fresh offset of the
    body, so the map's creases shaded the new top as grey crumpled wedges beside the bib's edges under the High
    look's key light (r12a5)."""
    out = {}
    for name in names:
        mat = bpy.data.materials.get(name)
        if mat is None or not mat.use_nodes:
            out[name] = "missing"
            continue
        gone = []
        for nd in mat.node_tree.nodes:
            if nd.type != "NORMAL_MAP":
                continue
            for ln in nd.inputs["Color"].links:
                src = ln.from_node
                if src.type == "TEX_IMAGE":
                    flat = bpy.data.images.new(f"{name}_normal_flat", 8, 8)
                    flat.colorspace_settings.name = "Non-Color"
                    flat.pixels[:] = [0.5, 0.5, 1.0, 1.0] * 64
                    flat.pack()
                    gone.append(src.image.name if src.image else src.name)
                    src.image = flat
        out[name] = gone
    return out


def smooth_normals(obj, keep_face) -> int:
    """r9: the custom normals replaced, on the faces keep_face(polygon) picks, by smooth normals merged over the
    vertices at one place (split seams shade as one): Meshy's and the shell's custom normals stayed with the old shape
    after the smoothing, folds and moves (r5-r8: hip_R's shards were shading, not folds). Returns the corners set."""
    me = obj.data
    me.update()
    old = [Vector(n.vector) for n in me.corner_normals]
    acc: dict = {}
    key = [tuple(round(c, 4) for c in v.co) for v in me.vertices]
    for p in me.polygons:
        n = p.normal * p.area
        for vi in p.vertices:
            acc[key[vi]] = acc.get(key[vi], Vector()) + n
    out, k = list(old), 0
    for p in me.polygons:
        if not keep_face(p):
            continue
        for li in p.loop_indices:
            n = acc[key[me.loops[li].vertex_index]]
            if n.length > 0:
                out[li] = n.normalized()
                k += 1
    me.normals_split_custom_set([n[:] for n in out])
    me.update()
    return k


def _world_bm(objs, dg):
    """One bmesh of the objects' evaluated meshes in world space (normals updated)."""
    bm = bmesh.new()
    for o in objs:
        ev = o.evaluated_get(dg)
        m = ev.to_mesh()
        tmp = m.copy()
        ev.to_mesh_clear()
        tmp.transform(o.matrix_world)
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    bm.normal_update()
    return bm


def _rays(n: Vector) -> list[Vector]:
    """The normal and four rays tilted 40 deg round it (clothes_dress's cover rays)."""
    t1 = n.cross(Vector((0, 0, 1)))
    if t1.length < 0.3:
        t1 = n.cross(Vector((1, 0, 0)))
    t1.normalize()
    t2 = n.cross(t1).normalized()
    k = math.tan(math.radians(40))
    return [n] + [(n + k * s * t).normalized() for t in (t1, t2) for s in (1, -1)]


def flip_inverted(obj, body, keep, against: float = -0.17, near: float = 0.04) -> dict:
    """r10: the top's faces wound against the skin under them (their normal against the nearest skin's by more than
    100 deg, the skin within near m) turned over where keep(world centre) holds; no vertex moves. Double-sided, such a
    face showed its back, and Godot shades a back face with the flipped smooth normal: it pointed into the body and
    the face read black (r9's bib_L/bib_R dark side edges, the top's folded follow ramp beside the bib's rim)."""
    dg = bpy.context.evaluated_depsgraph_get()
    bb = _world_bm([body], dg)
    tree = BVHTree.FromBMesh(bb)
    mw = obj.matrix_world
    rot = mw.to_3x3()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    flips = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        if not keep(c):
            continue
        loc, nor, _fi, _d = tree.find_nearest(c, near)
        if loc is not None and (rot @ f.normal).normalized().dot(nor) < against:
            flips.append(f)
    for f in flips:
        f.normal_flip()
    bm.to_mesh(obj.data)
    bm.free()
    bb.free()
    obj.data.update()
    return {"flipped": len(flips)}


def move_to_removed(body, gone: list[bool]) -> None:
    """The body's faces marked in gone moved into the unexported body_removed object (joined to it when it exists),
    so the proof's gap check follows them through every clip (r10's hide_under, r11's body-top)."""
    if not any(gone):
        return
    part = body.copy()
    part.data = body.data.copy()
    bpy.context.scene.collection.objects.link(part)
    for o, drop in ((part, [not g for g in gone]), (body, gone)):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i, g in enumerate(drop) if g], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
    rem = bpy.data.objects.get("body_removed")
    if rem is not None:
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        rem.hide_viewport = False
        rem.hide_set(False)
        rem.select_set(True)
        part.select_set(True)
        bpy.context.view_layer.objects.active = rem
        with bpy.context.temp_override(active_object=rem, object=rem, selected_objects=[rem, part],
                                       selected_editable_objects=[rem, part]):
            bpy.ops.object.join()
        rem.hide_render = True
    else:
        mwc = part.matrix_world.copy()
        part.parent = None
        part.matrix_world = mwc
        part.name = part.data.name = "body_removed"
        part.hide_render = True


def move_from_removed(body, rem, back: list[bool]) -> int:
    """The faces of body_removed marked in back joined to the body again, welded to it where they meet (the reverse
    of move_to_removed); returns their count."""
    n = sum(back)
    if not n:
        return 0
    part = rem.copy()
    part.data = rem.data.copy()
    bpy.context.scene.collection.objects.link(part)
    for o, drop in ((part, [not b for b in back]), (rem, back)):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i, g in enumerate(drop) if g], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
    hidden = body.hide_get()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    body.hide_set(False)
    part.hide_set(False)
    part.hide_render = False
    body.select_set(True)
    part.select_set(True)
    bpy.context.view_layer.objects.active = body
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, part],
                                   selected_editable_objects=[body, part]):
        bpy.ops.object.join()
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    edge = [v for v in bm.verts if v.is_boundary]
    bmesh.ops.remove_doubles(bm, verts=edge, dist=1e-5)
    bm.to_mesh(body.data)
    bm.free()
    body.data.update()
    body.hide_set(hidden)
    return n


def hide_under(body, covers, arm, clips: list[str], per_clip: int, reach: float, erode: int, min_hits: int,
               bones: tuple[str, ...]) -> dict:
    """r10: the body's faces under the top at the shoulders, armpits and upper arms removed (the dress step's
    under-cloth removal, extended where its cover rays fell short): a vertex of those bones (its strongest weight)
    counts as covered when its normal's ray and at least min_hits of its five rays (the normal and four tilted 40
    deg) meet the covers within reach (r10/b: 3 of 5 without the normal took skin seen
    through the cuffs), at rest and in per_clip frames of each clip; the mask's pinholes filled
    (clothes_fit_geom.fill_pinholes); a face goes when its vertices are covered, eroded by erode rings so the cut
    stays clear of the cuffs and the collar. The removed faces join body_removed, so the proof's gap check follows
    them through every clip. Through a pinhole or an open seam of the top one then sees the top's own inside, not
    the cyan skin."""
    import clothes_fit_geom as F
    me = body.data
    gname = {g.index: g.name for g in body.vertex_groups}
    zone = [bool(v.groups) and gname.get(max(v.groups, key=lambda g: g.weight).group, "").endswith(bones)
            for v in me.vertices]
    cov = list(zone)
    old_act = arm.animation_data.action if arm.animation_data else None
    poses = [(None, 0)]
    for name in clips:
        act = bpy.data.actions.get(name) or next((x for x in bpy.data.actions if x.name.startswith(name)), None)
        if act is None:
            continue
        f0, f1 = (int(x) for x in act.frame_range)
        poses += [(act, f0 + round((f1 - f0) * k / max(per_clip - 1, 1))) for k in range(per_clip)]
    lost_in = {}
    mw = body.matrix_world
    rot = mw.to_3x3()
    for act, frame in poses:
        if act is None:
            arm.data.pose_position = "REST"
        else:
            arm.animation_data.action = act
            bpy.context.scene.frame_set(frame)
            arm.data.pose_position = "POSE"
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        cb = _world_bm(covers, dg)
        tree = BVHTree.FromBMesh(cb)
        ev = body.evaluated_get(dg)
        em = ev.to_mesh()
        lost = 0
        for i, v in enumerate(em.vertices):
            if not cov[i]:
                continue
            p = mw @ v.co
            n = (rot @ v.normal).normalized()
            hit = [tree.ray_cast(p + d * 1e-4, d, reach)[0] is not None for d in _rays(n)]
            if not hit[0] or sum(hit) < min_hits:   # the normal's ray must hit: a miss looks out through a cuff
                cov[i] = False
                lost += 1
        ev.to_mesh_clear()
        cb.free()
        lost_in[f"{act.name if act else 'rest'}@{frame}"] = lost
    if old_act is not None:
        arm.animation_data.action = old_act
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    vn: list[list[int]] = [[] for _ in me.vertices]
    for e in me.edges:
        a, b = e.vertices
        vn[a].append(b)
        vn[b].append(a)
    before = sum(cov)
    cov = F.fill_pinholes(cov, zone, vn)
    faces = [list(p.vertices) for p in me.polygons]
    by_edge: dict = {}
    for fi, p in enumerate(me.polygons):
        for ek in p.edge_keys:
            by_edge.setdefault(ek, []).append(fi)
    nbrs = [sorted({j for ek in p.edge_keys for j in by_edge[ek] if j != fi}) for fi, p in enumerate(me.polygons)]
    gone = F.covered_faces(faces, cov, nbrs, erode=erode)
    n_gone = sum(gone)
    move_to_removed(body, gone)
    return {"zone_verts": sum(zone), "poses": len(poses), "covered": before, "after_fill": sum(cov),
            "faces_removed": n_gone, "tris_left": sum(len(p.vertices) - 2 for p in me.polygons),
            "lost_per_pose": lost_in}


TOP_ALLOWED = ("Hips", "Spine", "Chest", "UpperChest", "Neck", "LeftShoulder", "RightShoulder", "LeftUpperArm",
               "RightUpperArm", "LowerArm", "UpperLeg")


def _cfg(spec: str, defaults: dict) -> dict:
    out = dict(defaults)
    for kv in (x for x in spec.split(",") if x):
        k, v = kv.split("=")
        if k not in out:
            raise SystemExit(f"--top-body-cfg: unknown key {k}")
        out[k] = float(v)
    return out


BODY_TOP = {"off": 0.006, "hem_off": 0.002, "full": 1.02, "hem": 0.96, "gap": 0.003, "floor": 0.002,
            "weld": 1e-4, "nrounds": 6, "relax": 3, "relax_k": 0.3, "lip_clear": 0.0012, "keep": 0.02,
            "neck_r": 0.09, "per_m": 1.29, "follow": 0.04, "follow_tilt": 0.6, "follow_zmax": 1.06, "fix": 8,
            "idle_v": 1, "ao": 0.0, "restore_z": 0.0, "vf_front": 0.0, "vf_back": 0.06,
            "vsmooth": 0, "rib_w": 0.0, "rib_h": 0.0015, "rib_ramp": 0.004,
            "collar_w": 0.0, "collar_h": 0.0015, "collar_ramp": 0.003, "cuff_w": 0.0, "cuff_h": 0.001,
            "cuff_ramp": 0.003, "rib_px": 4.0, "rib_amp": 0.08, "collar_phase": 0, "collar_smooth": 0,
            "elbow_fill": 0.0, "elbow_half": 0.06, "elbow_ramp": 0.04, "elbow_cap": 0.008, "elbow_sectors": 12}


def elbow_fill(bm, arm, c: dict, seam_x: float) -> dict:
    """art #199 r12 Y (`elbow_fill` k > 0): the sleeve's hollow at the elbow filled. The top is an offset of the arm's
    skin, so it keeps the M8 arm's narrow elbow between the biceps and the forearm's bulge (the rest profile: ~40 mm
    at the elbow, 55-60 mm on the forearm), and in a bend the sleeve's inside reads pinched. A sleeve of cloth bridges
    the hollow: per sector round the rest arm (UpperArm -> LowerArm -> Hand heads), the upper hull of the sleeve's
    (t, r) profile within the elbow zone; each sleeve vertex moves out radially by the share k of its hollow under the
    hull (at most elbow_cap, by the zone weight: full within elbow_half of the elbow, fading over elbow_ramp); the two
    nearest sectors' hulls blended by angle. Outward only, so no new poke."""
    import math
    import clothes_shell as H
    B, mw = arm.data.bones, arm.matrix_world
    ns = max(4, int(c["elbow_sectors"]))
    zone = c["elbow_half"] + c["elbow_ramp"]
    rep: dict = {}
    for side, sgn in (("Left", 1), ("Right", -1)):
        sh, el, wr = (mw @ B[f"{side}{n}"].head_local for n in ("UpperArm", "LowerArm", "Hand"))
        l1 = (el - sh).length
        recs = []
        for v in bm.verts:
            if sgn * v.co.x <= seam_x:
                continue
            best = None
            for a, b, t0 in ((sh, el, 0.0), (el, wr, l1)):
                d = b - a
                ln = d.length
                d = d / ln
                s = (v.co - a).dot(d)
                if -0.02 <= s <= ln + 0.02:
                    q = v.co - a - d * s
                    if best is None or q.length < best[1].length:
                        best = (t0 + s, q, d)
            if best is None or abs(best[0] - l1) > zone or best[1].length < 1e-6:
                continue
            t, q, d = best
            ref = Vector((0.0, 0.0, 1.0)) - d * d.z
            ref.normalize()
            ang = math.atan2(q.dot(d.cross(ref)), q.dot(ref)) % (2 * math.pi)
            recs.append((v, t, q, ang * ns / (2 * math.pi)))
        hulls = [H.upper_hull([(round(t, 3), q.length) for _v, t, q, a in recs if int(a) % ns == k]) for k in range(ns)]
        moved, top = 0, 0.0
        for v, t, q, a in recs:
            k0 = int(a) % ns
            f = a - int(a)
            r_h = (1 - f) * H.hull_at(hulls[k0], t) + f * H.hull_at(hulls[(k0 + 1) % ns], t)
            step = H.fill_step(q.length, r_h, c["elbow_fill"], c["elbow_cap"], H.zone_weight(t - l1, c["elbow_half"],
                                                                                              c["elbow_ramp"]))
            if step > 0:
                v.co = v.co + q.normalized() * step
                moved += 1
                top = max(top, step)
        rep[side] = {"verts": len(recs), "moved": moved, "max_mm": round(1000 * top, 2)}
    return rep


BAND_IDS = {"collar": 1, "cuff": 2}


def top_bands(bm, c: dict, dirs: list, hem: float, seam_x: float) -> dict:
    """art #199 r12 X: the crew neck's rib band and the sleeves' cuffs as rows of their own. Per band (the collar: the
    rim's boundary edges inside the shoulder seams; a cuff: outside them) every vertex's distance from its rim's
    polyline; the mesh cut along the iso-lines at the band's width and at width + ramp (edges split where the distance
    crosses, the split points joined across each face): r12 Q's rib on the old rows (~1 cm apart) showed no band. The
    band's vertices stand `h` further out along their smoothed normal, falling off over the ramp (clothes_shell
    .band_weight), so the band reads raised with a shadow line under it. Each vertex keeps its band and distance in
    the layers top_band / top_band_d (-1: none) for band_uvs; the lip's rows, extruded after, copy their rim's."""
    import clothes_shell as H
    lid = bm.verts.layers.int.new("top_band")
    ld = bm.verts.layers.float.new("top_band_d")
    for v in bm.verts:
        v[lid], v[ld] = 0, -1.0
    orig = {v: v.index for v in bm.verts}  # the caller's per-vertex lists (dirs, offs) by these indices
    n_orig = len(orig)
    kd_n = KDTree(len(bm.verts))
    for v in bm.verts:
        kd_n.insert(v.co, v.index)
    kd_n.balance()
    rim_all = [e for e in bm.edges if e.is_boundary and ((e.verts[0].co + e.verts[1].co) / 2).z > hem + 0.02]
    out = {}
    for name, w, h, ramp in (("collar", c["collar_w"], c["collar_h"], c["collar_ramp"]),
                             ("cuff", c["cuff_w"], c["cuff_h"], c["cuff_ramp"])):
        if w <= 0:
            continue
        neck = name == "collar"
        segs = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in rim_all
                if (abs(((e.verts[0].co + e.verts[1].co) / 2).x) < seam_x) == neck]
        if not segs:
            continue
        kd = KDTree(len(segs))
        for i, (a, b) in enumerate(segs):
            kd.insert((a + b) / 2, i)
        kd.balance()
        reach = w + ramp + 0.02

        def dist(p, kd=kd, segs=segs) -> float:
            best = 1.0
            for _co, i, _d in kd.find_n(p, 6):
                a, b = segs[i]
                ab = b - a
                t = 0.0 if ab.length_squared == 0 else min(1.0, max(0.0, (p - a).dot(ab) / ab.length_squared))
                best = min(best, (p - (a + ab * t)).length)
            return best

        cuts = []
        for level in (w, w + ramp):
            dd = {v: dist(v.co) for v in bm.verts if (v.co - kd.find(v.co)[0]).length < reach}
            new_v, moved = [], set()
            for e in [e for e in bm.edges if not e.is_boundary and e.verts[0] in dd and e.verts[1] in dd]:
                a, b = e.verts
                da, db = dd[a], dd[b]
                if (da - level) * (db - level) >= 0 or abs(db - da) < 1e-9:
                    continue
                t = (level - da) / (db - da)
                if t < 0.05 or t > 0.95:  # close to a vertex: that vertex moves onto the line, no sliver
                    near = a if t < 0.5 else b
                    if near not in moved:
                        moved.add(near)
                        near.co = a.co.lerp(b.co, t)
                    continue
                _e, nv = bmesh.utils.edge_split(e, a, t)
                new_v.append(nv)
            joined = 0
            on_line = set(new_v) | moved
            for f in {f for v in new_v for f in v.link_faces}:
                on = [v for v in f.verts if v in on_line]
                if len(on) == 2 and not any(e for e in f.edges if set(e.verts) == set(on)):
                    bmesh.ops.connect_verts(bm, verts=on)
                    joined += 1
            cuts.append({"split": len(new_v), "joined": joined})
        raised = 0
        for v in bm.verts:
            if (v.co - kd.find(v.co)[0]).length >= reach:
                continue
            d = dist(v.co)
            if d > w + ramp:
                continue
            _co, j, _x = kd_n.find(v.co)
            wt = H.band_weight(-d, w, ramp)
            if d <= w + 0.3 * ramp:  # the cut's line (a vertex moved onto it sits a little off the level)
                v[lid], v[ld] = BAND_IDS[name], min(d, w)
            if wt > 0:
                v.co = v.co + Vector(dirs[j]) * h * wt
                raised += 1
        out[name] = {"rim_edges": len(segs), "cuts": cuts, "raised": raised}
        if neck and c["collar_smooth"] > 0:
            out[name]["smoothed"] = smooth_band(bm, lid, BAND_IDS[name], int(c["collar_smooth"]))
    # the ops' re-indexing fills the deleted vertices' slots with the new ones: the originals take their own index
    # back (the caller's per-vertex lists), the new ones follow them
    k = n_orig
    for v in bm.verts:
        if v in orig:
            v.index = orig[v]
        else:
            v.index = k
            k += 1
    out["new_verts"] = k - n_orig
    return out


def smooth_band(bm, lid, band: int, rounds: int, k: float = 0.5) -> int:
    """art #199 r12 AB (`collar_smooth` rounds): the critic's grey fold on the collar's rib was a facet and a
    diagonal step across the raised band (the iso-line cut's snapped vertices and the raise's ramp on the coarse
    rows): the band's inner vertices and their one ring (the ramp) moved k of the way to their neighbours' mean, and
    then the rim (the boundary the lip extrudes from; ab10d's crumpled top edge) smoothed along itself (Taubin: k,
    then -1.06 k), `rounds` times; about 1 mm of shrink over the neck's curve, inside the top's 6 mm clearance.
    Returns the count of vertices moved (inner and rim)."""
    core = {v for v in bm.verts if v[lid] == band}
    ring = core | {e.other_vert(v) for v in core for e in v.link_edges}  # and the raise's ramp just under it
    vs = [v for v in ring if not any(e.is_boundary for e in v.link_edges)]
    # the rim itself (the critic's crumpled top edge on ab10d: kinks of the rim's polyline): relaxed along the rim
    # by Taubin's two steps, so the neck's opening keeps its size
    rim = {}
    for v in core:
        b = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
        if len(b) == 2:
            rim[v] = b
    for _r in range(rounds):
        new = {}
        for v in vs:
            nb = [e.other_vert(v).co for e in v.link_edges]
            if nb:
                m = sum(nb, Vector()) / len(nb)
                new[v] = v.co.lerp(m, k)
        for v, co in new.items():
            v.co = co
        for kk in (k, -1.06 * k):  # Taubin along the rim: the kinks go, the opening keeps its size
            new = {v: v.co + ((a.co + b.co) / 2 - v.co) * kk for v, (a, b) in rim.items()}
            for v, co in new.items():
                v.co = co
    return len(vs) + len(rim)


def band_uvs(top, c: dict, mat0: dict, seam: tuple[float, float] = (0.0, 0.0)) -> dict:
    """art #199 r12 X: after the stripes' v (idle_stripes), every face whose vertices all lie in a band (top_bands'
    layers; r12 AB: or straddles its edge, clothes_shell.band_face) takes its band's patch: v by its distance from
    the rim (clothes_shell.band_v), u kept; the patches painted into the top's stripe image: the collar the shirt's
    white, the cuffs its navy, each with a knit rib across u (clothes_shell.rib_shade). The layers go afterwards (no stray attributes in the GLB)."""
    import clothes_shell as H
    import clothes_top as TOP
    me = top.data
    lid, ld = me.attributes.get("top_band"), me.attributes.get("top_band_d")
    if lid is None or ld is None:
        return {"faces": 0}
    bid = [a.value for a in lid.data]
    bd = [a.value for a in ld.data]
    patch = {1: (c["collar_w"], H.COLLAR_V), 2: (c["cuff_w"], H.CUFF_V)}
    uv = me.uv_layers.active.data
    n = {1: 0, 2: 0}
    vmax_other = 0.0
    n_edge, in_band = 0, set()
    for p in me.polygons:
        ids = [bid[i] for i in p.vertices]
        hit = H.band_face(ids, [bd[i] for i in p.vertices], {k: w for k, (w, _v) in patch.items()})
        if hit is not None:
            k, ds = hit
            w, (v0, v1) = patch[k]
            for li, d in zip(p.loop_indices, ds):
                uv[li].uv = (uv[li].uv[0], H.band_v(-min(d, w), w, v0, v1))
            n[k] += 1
            n_edge += 0 in ids
            in_band.add(p.index)
        else:
            vmax_other = max(vmax_other, max(uv[li].uv[1] for li in p.loop_indices))
    phase = {}
    if c["collar_phase"] > 0 and n[1]:
        # the concept's first navy stripe starts right under the rib: the front's band edge (its vertices at the
        # band's width, |x| < 3 cm, y < 0) read in the torso's stripe faces, the torso's v shifted so a navy row
        # begins there (clothes_shell.stripe_cover: each period white first)
        tw = top.matrix_world
        per, duty = float(mat0["stripe_period_m"]), float(mat0["navy_share"])
        v0 = TOP.V0[H.TORSO]
        tor, edge = [], []
        for p in me.polygons:
            m = tw @ p.center
            if p.index in in_band or H.region(m.x, m.z, *seam) != H.TORSO:
                continue
            tor.extend(p.loop_indices)
            for li, vi in zip(p.loop_indices, p.vertices):
                q = tw @ me.vertices[vi].co
                if bid[vi] == 1 and abs(bd[vi] - c["collar_w"]) < 1e-3 and abs(q.x) < 0.03 and q.y < 0:
                    edge.append((uv[li].uv[1] - v0) / c["per_m"])
        if edge:
            d_edge = sorted(edge)[len(edge) // 2]
            target = H.navy_start(d_edge, per, duty)
            shift = (target - d_edge) * c["per_m"]
            for li in set(tor):
                uv[li].uv = (uv[li].uv[0], uv[li].uv[1] + shift)
            phase = {"front_edge_mm": round(1000 * d_edge, 1), "navy_from_mm": round(1000 * target, 1),
                     "shift_v": round(shift, 4), "loops": len(set(tor))}
    me.attributes.remove(me.attributes["top_band_d"])
    me.attributes.remove(me.attributes["top_band"])
    # the patches in the image
    img = None
    for node in me.materials[0].node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None and any(
                lk.to_socket.name == "Base Color" for lk in node.outputs["Color"].links):
            img = node.image
    if img is None:
        return {"collar_faces": n[1], "cuff_faces": n[2], "edge_faces": n_edge, "image": None}
    w_px, h_px = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h_px, w_px, img.channels)
    white = np.array(mat0["white_srgb"], dtype=np.float32) / 255.0
    navy = np.array(mat0["navy_srgb"], dtype=np.float32) / 255.0
    shade = np.array([H.rib_shade(x, c["rib_px"], c["rib_amp"]) for x in range(w_px)], dtype=np.float32)
    for k, col, islands in ((1, white, (H.TORSO,)), (2, navy, (H.LEFT, H.RIGHT))):
        _w, (v0, v1) = patch[k]
        r0, r1 = max(0, int((v0 - 0.008) * h_px)), min(h_px, int((v1 + 0.008) * h_px) + 1)
        for reg in islands:
            u0, wd = TOP.ISLANDS[reg]
            x0, x1 = int((u0 - 0.005) * w_px), min(w_px, int((u0 + wd + 0.008) * w_px))
            px[r0:r1, x0:x1, :3] = col[None, None, :] * shade[None, x0:x1, None]
    img.pixels[:] = px.ravel()
    img.update()
    img.pack()
    return {"collar_faces": n[1], "cuff_faces": n[2], "edge_faces": n_edge, "image": img.name,
            "v_max_outside_bands": round(vmax_other, 3), "collar_phase": phase}


def body_top(args, rep: dict, body, gar, arm):
    """r11 (--top-body SRC_BLEND): the striped top rebuilt as a welded offset of the body's own faces. The source is the
    undressed character (SRC_BLEND, its body whole); its faces over the torso and the arms (the strongest bone one of
    the top's, from the hem up to the crew neck and out to the cuffs, the dress step's planes from dress.json beside
    --blend) are welded by position first (glTF splits vertices at UV seams; r1-r10's top kept those splits as open
    seams, and the cyan skin showed through them), cut at the hem, the cuffs and the neck, pushed out along smoothed
    normals by the top's clearance (less under a kept panel or a strap: the dress step's rule), relaxed lightly, the
    collar's and cuffs' rims given a lip in toward the skin; fresh UVs as the dress step's (the torso a cylinder, each
    sleeve round its arm, set-in at the seam planes), so the top's stripe image fits; the weights the body's own at
    the same vertex; the dress step's follow under the trousers' waist (up to follow_zmax). The old top's object,
    material and modifiers stay; its mesh is replaced. The body's faces under the new top (the skin left under each
    opening for `keep` m) go to body_removed."""
    import clothes_shell as H
    import clothes_top as TOP
    from types import SimpleNamespace
    c = _cfg(args.top_body_cfg, BODY_TOP)
    pl = json.loads((Path(args.blend).parent / "dress.json").read_text(encoding="utf-8"))["planes"]
    cuff_x, seam_x, arm_z = pl["cuff_x"], pl["seam_x"], pl["arm_z"]
    axis_y, axis_z = pl["arm_axis"]
    yf, zf, yb, zb = pl["neck"]
    nco, nno = H.neck_plane(yf, zf, yb, zb)
    old = bpy.data.objects["top"]
    with bpy.data.libraries.load(str(Path(args.top_body).resolve())) as (src, dst):
        dst.meshes = list(src.meshes)
    me = max((m for m in dst.meshes if m is not None), key=lambda m: len(m.vertices))
    for m in dst.meshes:
        if m is not None and m != me:
            bpy.data.meshes.remove(m)
    new = old.copy()
    new.data = me
    bpy.context.scene.collection.objects.link(new)
    if me.shape_keys:
        new.shape_key_clear()
    gnames = [g.name for g in new.vertex_groups]
    mw = body.matrix_world.copy()
    out: dict = {"src_mesh": me.name, "src_verts": len(me.vertices), "groups": len(gnames)}
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(mw)
    dl = bm.verts.layers.deform.active
    sx, sy, sz = (bm.verts.layers.float.new(n) for n in ("src_x", "src_y", "src_z"))
    for v in bm.verts:
        v[sx], v[sy], v[sz] = v.co

    def ok(v) -> bool:
        d = v[dl] if dl is not None else None
        if not d:
            return False
        return gnames[max(d.items(), key=lambda kv: kv[1])[0]].endswith(TOP_ALLOWED)

    def keep_face(f) -> bool:
        m = f.calc_center_median()
        if not all(ok(v) for v in f.verts) or m.z < c["hem"] - 0.03 or abs(m.x) > cuff_x + 0.03:
            return False
        return not (abs(m.x) < c["neck_r"] and H.plane_side(tuple(m), nco, nno) > 0.03)

    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep_face(f)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=c["weld"])
    out["welded_verts"] = n0 - len(bm.verts)
    eye = mw.copy()
    eye.identity()
    TOP._bisect(bm, eye, lambda m: True, (0, 0, c["hem"]), (0, 0, 1), outer=False)
    for sgn in (1, -1):
        TOP._bisect(bm, eye, lambda m: True, (sgn * cuff_x, 0, 0), (sgn, 0, 0))
    TOP._bisect(bm, eye, lambda m: abs(m.x) < c["neck_r"] and m.z > zf - 0.06, nco, nno)
    # one piece: the largest connected part (a stray fan the cuts left goes)
    seen, parts = set(), []
    for v0 in bm.verts:
        if v0 in seen:
            continue
        comp, stack = [], [v0]
        seen.add(v0)
        while stack:
            v = stack.pop()
            comp.append(v)
            for e in v.link_edges:
                u = e.other_vert(v)
                if u not in seen:
                    seen.add(u)
                    stack.append(u)
        parts.append(comp)
    parts.sort(key=len, reverse=True)
    stray = [v for p in parts[1:] for v in p]
    bmesh.ops.delete(bm, geom=stray, context="VERTS")
    out["stray_verts"] = len(stray)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    loops = H.edge_loops([(e.verts[0].index, e.verts[1].index) for e in bm.edges if e.is_boundary])
    out["openings"] = [len(r) for r in loops]
    out["non_manifold_edges"] = sum(len(e.link_faces) > 2 for e in bm.edges)
    rim = {v for e in bm.edges if e.is_boundary for v in e.verts}
    # the skin under the new top: its source points and its rims, before any move
    src_pts = [Vector((v[sx], v[sy], v[sz])) for v in bm.verts]
    kd_src, kd_rim = KDTree(len(src_pts)), KDTree(max(1, len(rim)))
    for i, p in enumerate(src_pts):
        kd_src.insert(p, i)
    for v in rim:
        kd_rim.insert(v.co, v.index)
    kd_src.balance()
    kd_rim.balance()
    bm.normal_update()
    src_fn = {f: f.normal.copy() for f in bm.faces}
    nbrs = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    dirs = H.smooth_dirs([tuple(v.normal) for v in bm.verts], nbrs, int(c["nrounds"]))
    gtree = TOP.tree_of([gar])
    btree = BVHTree.FromBMesh(bm)  # the source surface (the body), world
    offs = []
    for v, d in zip(bm.verts, dirs):
        p, n = v.co.copy(), Vector(d)
        want = H.taper(p.z, c["hem"], c["full"], c["hem_off"], c["off"])
        loc = gtree.ray_cast(p + n * 1e-4, n, 0.05)[0]
        offs.append(H.clearance(want, None if loc is None else (loc - p).length, c["gap"], c["floor"]))
    pts = [tuple(v.co + Vector(d) * o) for v, d, o in zip(bm.verts, dirs, offs)]
    pts = H.relax_points(pts, nbrs, {v.index for v in rim}, int(c["relax"]), c["relax_k"])
    pushed = 0
    for v, p, d in zip(bm.verts, pts, dirs):
        q = Vector(p)
        loc, _n, _i, dist = btree.find_nearest(q)
        if loc is not None and dist < c["floor"]:
            q = q + Vector(d) * (c["floor"] - dist)
            pushed += 1
        v.co = q
    out["relax_pushed_out"] = pushed
    if c["elbow_fill"] > 0:
        out["elbow_fill"] = elbow_fill(bm, arm, c, seam_x)
    out["offset_mm_min_median_max"] = [round(1000 * min(offs), 2), round(1000 * sorted(offs)[len(offs) // 2], 2),
                                       round(1000 * max(offs), 2)]
    bm.normal_update()

    def folds() -> tuple[list, int]:
        bm.faces.ensure_lookup_table()
        bad = {f for f in bm.faces if f in src_fn and f.normal.dot(src_fn[f]) < 0}
        tree = BVHTree.FromBMesh(bm)
        cross = 0
        for a, b in tree.overlap(tree):
            fa, fb = bm.faces[a], bm.faces[b]
            if a < b and not set(fa.verts) & set(fb.verts):
                cross += 1
                bad |= {fa, fb}
        return list(bad), cross

    def where(fs) -> list:
        return [[round(x, 3) for x in f.calc_center_median()] for f in fs[:8]]

    bad, cross = folds()
    out["folds_before"] = {"faces": len(bad), "crossing_pairs": cross, "where": where(bad)}
    for _ in range(int(c["fix"])):  # a fold or a crossing: its vertices and one ring round them relaxed harder
        if not bad:
            break
        zone = {v for f in bad for v in f.verts}
        zone |= {e.other_vert(v) for v in list(zone) for e in v.link_edges}
        zone -= rim
        for v in zone:
            m = sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges)
            v.co = v.co.lerp(m, 0.6)
            loc, nrm, _i, _dist = btree.find_nearest(v.co)
            if loc is not None and (v.co - loc).dot(nrm) < c["floor"]:
                v.co = loc + nrm * c["floor"]
        bm.normal_update()
        bad, cross = folds()
    out["folds_after"] = {"faces": len(bad), "crossing_pairs": cross, "where": where(bad)}
    # r12 X: the collar's rib and the cuffs as bands of their own rows under the rims, raised (before the lip)
    if c["collar_w"] > 0 or c["cuff_w"] > 0:
        out["bands"] = top_bands(bm, c, dirs, c["hem"], seam_x)
    # the lip: the collar's and the cuffs' rims folded in toward the skin (the hem is tucked under the trousers)
    edges =[e for e in bm.edges if e.is_boundary and ((e.verts[0].co + e.verts[1].co) / 2).z > c["hem"] + 0.02]
    rim_n = {v: Vector(dirs[v.index]) for e in edges for v in e.verts}
    rim_d = {v: offs[v.index] for v in rim_n}
    rl = list(rim_n)
    kd = KDTree(max(1, len(rl)))
    for i, v in enumerate(rl):
        kd.insert(v.co, i)
    kd.balance()
    res = bmesh.ops.extrude_edge_only(bm, edges=edges)
    for v in (g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)):
        _co, i, _d = kd.find(v.co)
        v.co = v.co - rim_n[rl[i]] * H.lip_depth(rim_d[rl[i]], c["lip_clear"])
    out["lip_edges"] = len(edges)
    if c["rib_w"] > 0:
        # r12 Q: the crew neck's rib (the concept's collar edge reads as a band): the top's own vertices within rib_w
        # of the collar's rim (the rim's vertices inside the shoulder seams) stand rib_h further out along their
        # offset, falling off over rib_ramp at its lower edge, so the band shows a lit edge over a shadow line
        neck = [v for v in rl if abs(v.co.x) < seam_x]
        kn = KDTree(max(1, len(neck)))
        for i, v in enumerate(neck):
            kn.insert(v.co, i)
        kn.balance()
        raised = 0
        for v in bm.verts:
            if v.index >= len(dirs) or not neck:
                continue
            w = H.rib_weight(kn.find(v.co)[2], c["rib_w"], c["rib_ramp"])
            if w > 0:
                v.co = v.co + Vector(dirs[v.index]) * c["rib_h"] * w
                raised += 1
        out["rib"] = {"rim_verts": len(neck), "raised": raised}
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    # the set-in sleeves' seams cut, then the UVs (clothes_top.shell's)
    for sgn in (1, -1):
        TOP._bisect(bm, eye, lambda m: m.z > arm_z - 0.03, (sgn * seam_x, 0, 0), (sgn, 0, 0), outer=None)
        TOP._bisect(bm, eye, lambda m, s=sgn: s * m.x > seam_x - 0.03, (0, 0, arm_z), (0, 0, 1), outer=None)
    for lay in list(bm.loops.layers.uv)[1:]:
        bm.loops.layers.uv.remove(lay)
    uv = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        m = f.calc_center_median()
        reg = H.region(m.x, m.z, seam_x, arm_z)
        u0, wd = TOP.ISLANDS[reg]
        pf = [lp.vert.co for lp in f.loops]
        if reg == H.TORSO:
            uvs = [H.torso_uv(p.x, p.y, p.z, axis_y - 0.04, u0, wd, TOP.V0[reg], c["per_m"], zf) for p in pf]
        else:
            uvs = [H.arm_uv(p.x, p.y, p.z, cuff_x, axis_y, axis_z, u0, wd, TOP.V0[reg], c["per_m"]) for p in pf]
        us = H.unwrap([a for a, _b in uvs], u0, wd)
        for lp, uu, (_a, vv) in zip(f.loops, us, uvs):
            lp[uv].uv = (uu, vv)
        f.material_index = 0
        f.smooth = True
    bm.verts.index_update()
    vsrc = [Vector((v[sx], v[sy], v[sz])) for v in bm.verts]  # each vertex's point on the body
    for lay in (sx, sy, sz):
        bm.verts.layers.float.remove(lay)
    bm.transform(mw.inverted())
    bm.to_mesh(me)
    bm.free()
    for a in list(me.color_attributes):
        me.color_attributes.remove(a)
    if me.has_custom_normals:
        for o in bpy.context.view_layer.objects:
            o.select_set(o == new)
        bpy.context.view_layer.objects.active = new
        with bpy.context.temp_override(active_object=new, object=new):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    me.materials.clear()
    me.materials.append(old.data.materials[0])
    me.update()
    # the weights: the dressed body's own at the same rest point (the dress step re-weighted some skin)
    have = [o for o in (body, bpy.data.objects.get("body_removed")) if o is not None]
    kd_b = KDTree(sum(len(o.data.vertices) for o in have))
    rows, k = [], 0
    for o in have:
        gn = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            kd_b.insert(o.matrix_world @ v.co, k)
            rows.append({gn[g.group]: g.weight for g in v.groups if g.group in gn and g.weight > 0})
            k += 1
    kd_b.balance()
    groups = {g.name: g for g in new.vertex_groups}
    same = taken = 0
    # a vertex the cuts made inside a body edge keeps the weights interpolated along it
    for v in me.vertices:
        co, bi, d = kd_b.find(vsrc[v.index])
        if co is None or d > 2e-4 or not rows[bi]:
            continue
        cur = {new.vertex_groups[g.group].name: g.weight for g in v.groups}
        if set(cur) == set(rows[bi]) and all(abs(cur[n] - rows[bi][n]) < 1e-4 for n in cur):
            same += 1
            continue
        for g in list(v.groups):
            new.vertex_groups[g.group].remove([v.index])
        for n, x in rows[bi].items():
            if n not in groups:
                groups[n] = new.vertex_groups.new(name=n)
            groups[n].add([v.index], x, "REPLACE")
        taken += 1
    out["weights"] = {"as_source": same, "taken_from_the_dressed_body": taken}
    if c["idle_v"] and arm is not None and args.pose_rest:
        out["idle_v"] = idle_stripes(new, arm, args.pose_rest, (seam_x, arm_z), c["per_m"], zf, cuff_x,
                                     torso=c["idle_v"] >= 2, front_only=c["idle_v"] == 3,
                                     front_band=(c["vf_front"], c["vf_back"]), smooth=int(c["vsmooth"]))
    name = old.name
    bpy.data.objects.remove(old)
    new.name = name
    me.name = name
    if c["follow"] > 0:
        ns = SimpleNamespace(shell_follow=c["follow"], shell_hide_tilt=c["follow_tilt"])
        out["follow_waist"] = TOP.follow_panels(new, gar, ns, zmax=c["follow_zmax"])
    out["tris"] = sum(len(p.vertices) - 2 for p in me.polygons)
    # the body's faces under it
    bw = body.matrix_world
    inside = []
    for v in body.data.vertices:
        p = bw @ v.co
        ds = kd_src.find(p)[2]
        dr = kd_rim.find(p)[2]
        inside.append(H.under_top(1.0 if ds is None else ds, 1.0 if dr is None else dr, 2e-4, c["keep"]))
    gone = [all(inside[i] for i in p.vertices) for p in body.data.polygons]
    out["body_faces_removed"] = sum(gone)
    move_to_removed(body, gone)
    rem = bpy.data.objects.get("body_removed")
    if c["restore_z"] > 0 and rem is not None:
        # r12 A7: the dress step took the skin under the old top (and its straps' edges) away; over restore_z (above
        # the trousers' band: only the top covers skin there) what the new top does not cover comes back (r12a6's
        # shoulder flags: holes by the neck under the wider collar, the nape's inside seen through them)
        rw = rem.matrix_world
        rin = []
        for v in rem.data.vertices:
            p = rw @ v.co
            ds, dr = kd_src.find(p)[2], kd_rim.find(p)[2]
            rin.append(H.under_top(1.0 if ds is None else ds, 1.0 if dr is None else dr, 2e-4, c["keep"]))
        back = [(rw @ p.center).z > c["restore_z"] and not all(rin[i] for i in p.vertices) for p in rem.data.polygons]
        out["body_faces_restored"] = move_from_removed(body, rem, back)
    out["body_tris_left"] = sum(len(p.vertices) - 2 for p in body.data.polygons)
    if c["ao"] > 0:
        # the old top's stripes carried its AO baked on its own UVs: on the new UVs (the stand's v) its shadows
        # fell beside their folds and panels (r11/d's smears): the stripes and the AO made again (clothes_top's)
        mat0 = json.loads((Path(args.blend).parent / "dress.json").read_text(encoding="utf-8"))["shell"]["material"]
        ns = SimpleNamespace(stripe_cols=(np.array(mat0["navy_srgb"]) / 255.0, np.array(mat0["white_srgb"]) / 255.0),
                             stripe=f"{mat0['stripe_period_m']},{mat0['navy_share']},"
                                    f"{mat0.get('arm_period_m', mat0['stripe_period_m'])}", shell_per_m=c["per_m"],
                             shell_ao=c["ao"], shell_ao_dist=0.06, shell_ao_samples=24)
        slot = me.materials[0]
        nm = slot.name
        slot.name = nm + "_old"
        olds = [im for im in bpy.data.images if im.name in ("top_diffuse", "top_normal")]
        for im in olds:
            im.name += "_old"
        me.materials.clear()
        out["material"] = TOP.material(new, gar, ns, {})
        new.data.materials[0].name = nm
        if slot.users == 0:
            bpy.data.materials.remove(slot)
        for im in olds:
            if im.users == 0:
                bpy.data.images.remove(im)
    if c["collar_w"] > 0 or c["cuff_w"] > 0:
        mat0 = json.loads((Path(args.blend).parent / "dress.json").read_text(encoding="utf-8"))["shell"]["material"]
        out["band_uv"] = band_uvs(new, c, mat0, (seam_x, arm_z))
    rep["top_body"] = out
    say("top body", out)
    return new



def smooth_on_mesh(val: dict, edges, rounds: int, k: float = 0.5) -> dict:
    """r12 E: a per-vertex value smoothed `rounds` times over the mesh's edges among the vertices that have one (each
    moves k of the way to its neighbours' mean): the stand's stripe shift on the torso without its per-vertex jitter."""
    if rounds <= 0 or not val:
        return dict(val)
    nb = {i: [] for i in val}
    for e in edges:
        a, b = e.vertices
        if a in nb and b in nb:
            nb[a].append(b)
            nb[b].append(a)
    cur = dict(val)
    for _ in range(int(rounds)):
        cur = {i: (x * (1 - k) + k * sum(cur[j] for j in nb[i]) / len(nb[i])) if nb[i] else x
               for i, x in cur.items()}
    return cur


def front_weight(y: float, y_front: float = 0.0, y_back: float = 0.06) -> float:
    """r12 D (idle_v=3): how much of the stand's stripe v a torso point of the top takes by its rest y (the front is
    -y): 1 in front of y_front, 0 behind y_back (the back), smooth between (the sides, under the arms)."""
    k = min(1.0, max(0.0, (y_back - y) / (y_back - y_front)))
    return k * k * (3 - 2 * k)


def idle_stripes(top, arm, clip: str, seam: tuple[float, float], per_m: float, zf: float, cuff_x: float,
                 blend: tuple[float, float] = (1.25, 1.31), torso: bool = False, front_only: bool = False,
                 front_band: tuple[float, float] = (0.0, 0.06), smooth: int = 0) -> dict:
    """r11: the stripes' v from the stand (clip's first frame), u kept from the rest: on the sleeves always, on the torso
    with torso=True (idle_v=2; off: r11/e's upper back came out ragged; idle_v=3, front_only: the stand's v on the
    torso's front, blended to the rest's v round the sides by front_weight over front_band's rest y (top-body-cfg
    vf_front, vf_back; r12 E moved it back, off the bib's sides), the back the rest's, r12 D; the torso's shift from
    the rest's v to the stand's smoothed over the mesh `smooth` rounds first, top-body-cfg vsmooth, r12 E): there v by
    the height in the stand, on a sleeve by the arc along the arm's bones in the stand (shoulder, elbow, wrist) from
    the cuff. The
    rest's rings (the T-pose's |x| planes) cut the body's big triangles at the shoulders and armpits, which the
    skinning bends apart, so in the stand every stripe edge kinked at each triangle edge (r11/b's close-ups); a plane
    of the stand cuts each triangle straight."""
    import clothes_shell as H
    import clothes_top as TOP
    import garment_motion as GM
    act = GM.action_for(clip)
    if act is None:
        return {"skipped": f"no clip {clip}"}
    ad = arm.animation_data or arm.animation_data_create()
    keep, keep_pos = ad.action, arm.data.pose_position
    ad.action = act
    arm.data.pose_position = "POSE"
    bpy.context.scene.frame_set(int(round(act.frame_range[0])))
    bpy.context.view_layer.update()
    aw = arm.matrix_world
    chains = {}
    for side, sg in (("Left", 1), ("Right", -1)):
        pb = arm.pose.bones
        chains[sg] = [aw @ pb[f"{side}UpperArm"].head, aw @ pb[f"{side}LowerArm"].head, aw @ pb[f"{side}Hand"].head]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = top.evaluated_get(dg)
    em = ev.to_mesh()
    tw = top.matrix_world
    idle = [tw @ v.co for v in em.vertices]
    ev.to_mesh_clear()
    ad.action = keep
    arm.data.pose_position = keep_pos
    bpy.context.view_layer.update()
    me = top.data
    rest = [tw @ v.co for v in me.vertices]

    def arc(q, ch) -> float:
        """The arc along the arm: the upper arm's and the forearm's own measures blended over the elbow (r11/d-e:
        switching at the elbow's plane jumped on the bend's outside and drew white teeth there)."""
        s, e, w = ch
        l1 = (e - s).length
        t1 = (q - s).dot(e - s) / (l1 * l1)
        a1, a2 = t1 * l1, l1 + (q - e).dot((w - e).normalized())
        k = min(1.0, max(0.0, (t1 - 0.85) / 0.3))
        k = k * k * (3 - 2 * k)
        return a1 * (1 - k) + a2 * k

    seam_x, arm_z = seam
    # the cuff: its rim's mean arc in the stand is v's start, as at the rest's cuff plane
    cuff = {sg: [arc(idle[i], chains[sg]) for i, r in enumerate(rest) if abs(r.x * sg - cuff_x) < 0.004 and r.x * sg > 0]
            for sg in (1, -1)}
    a0 = {sg: (sum(v) / len(v) if v else 0.0) for sg, v in cuff.items()}
    uv = me.uv_layers.active.data
    # the front collar's move into the stand (the stripes' phase at the collar stays)
    fc = sorted(idle[i].z - r.z for i, r in enumerate(rest) if abs(r.x) < 0.03 and r.y < 0 and r.z > zf - 0.02)
    dz = zf + (fc[len(fc) // 2] if fc else 0.0)
    n, low = 0, {"torso": 0, "arms": 0}
    tl, td = [], {}   # the torso's loops (loop, vertex, front weight) and per vertex the stand's v - the rest's
    for poly in me.polygons:
        m = sum((rest[i] for i in poly.vertices), Vector()) / len(poly.vertices)
        reg = H.region(m.x, m.z, seam_x, arm_z)
        for li, vi in zip(poly.loop_indices, poly.vertices):
            q = idle[vi]
            if reg == H.TORSO and not torso:
                continue  # r11/e: the stand's v on the torso (with the crest's blend) left the upper back ragged
            if reg == H.TORSO:
                # r11/c: the shoulders' crest rises over the collar's height in the stand and took the white above
                # the first stripe in blotches: up there (rest z over the blend) v stays the rest's
                r = rest[vi]
                w = min(1.0, max(0.0, (r.z - blend[0]) / (blend[1] - blend[0])))
                v = TOP.V0[reg] + (dz - q.z) * per_m * (1 - w) + (zf - r.z) * per_m * w
                # r12 D: front_only: the stand's level rings beside the bib (the arm drags the armpit's skin down),
                # the rest's on the back (the stand's left the upper back ragged, r11/e)
                f = front_weight(r.y, *front_band) if front_only else 1.0
                tl.append((li, vi, f))
                td[vi] = v - uv[li].uv[1]
                continue
            else:
                sg = 1 if reg == H.LEFT else -1
                v = TOP.V0[reg] + (a0[sg] - arc(q, chains[sg])) * per_m
                low["arms"] += v < TOP.V0[reg] and abs(rest[vi].x) < cuff_x - 0.03
            uv[li].uv = (uv[li].uv[0], v)
            n += 1
    td = smooth_on_mesh(td, me.edges, smooth)
    for li, vi, f in tl:
        v = uv[li].uv[1] + td[vi] * f
        low["torso"] += v < TOP.V0[H.TORSO] and rest[vi].z < zf - 0.03
        uv[li].uv = (uv[li].uv[0], v)
        n += 1
    return {"clip": act.name, "loops": n, "smooth_rounds": smooth, "cuff_arc_m": {k: round(x, 4) for k, x in a0.items()},
            "collar_dz_mm": round((dz - zf) * 1000, 1), "loops_above_the_first_stripe": low}


def polish(args, rep: dict, gar, body, ti: int, arm) -> None:
    """r9 (--polish), last before the export, at rest: the top's open seams bridged, the top's folds at the armpits
    and beside the bibs and the legs' folds at the hips flattened, smooth normals on the top and the hips."""
    gap, trounds, hrounds, hz0, hz1 = floats(args.polish)
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    top = bpy.data.objects.get("top")
    if top is not None:
        if trounds > 0:  # r9/a: it warped the stripes (the UVs stay) and left the armpits' faces: off by default
            rep["polish_top_unfold"] = unfold(top, body, lambda c: abs(c.x) > 0.06 and c.z > 0.95, int(trounds))
            say("polish top unfold", rep["polish_top_unfold"])
        if gap > 0:
            at = None
            if args.pose_rest:
                act = bpy.data.actions.get(args.pose_rest) or next(
                    x for x in bpy.data.actions if x.name.startswith(args.pose_rest))
                arm.animation_data.action = act
                bpy.context.scene.frame_set(int(act.frame_range[0]))
                arm.data.pose_position = "POSE"
                bpy.context.view_layer.update()
                ev = top.evaluated_get(bpy.context.evaluated_depsgraph_get())
                em = ev.to_mesh()
                at = ([v.co.copy() for v in em.vertices], [v.normal.copy() for v in em.vertices])
                ev.to_mesh_clear()
                arm.data.pose_position = "REST"
                bpy.context.view_layer.update()
            rep["polish_bridge"] = bridge_seams(top, gap, at=at)
            say("polish bridge", rep["polish_bridge"])
        if args.top_flip:
            z0, z1, xm = floats(args.top_flip)
            rep["polish_top_flip"] = flip_inverted(top, body, lambda c: z0 < c.z < z1 and abs(c.x) < xm)
            say("polish top flip", rep["polish_top_flip"])
        if args.unfold_posed:
            up = floats(args.unfold_posed)
            tdeg, trn, tz1 = up[0], up[1], (up[4] if len(up) > 4 else 1.32)
            if trn > 0:
                rep["unfold_posed_top"] = unfold_posed(
                    top, body, arm, args.pose_rest or "Idle", lambda c: 0.06 < abs(c.x) < 0.26 and 0.95 < c.z < tz1,
                    tdeg, int(trn))
                say("polish unfold posed top", rep["unfold_posed_top"])
        rep["polish_top_normals"] = smooth_normals(top, lambda p: True)
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    legs = [f.index for f in islands(bm, ti)[0]]
    bm.free()
    rep["polish_hips"] = unfold(gar, body, lambda c: hz0 < c.z < hz1, int(hrounds), clear=0.003, faces_only=legs)
    say("polish hips", rep["polish_hips"])
    if args.unfold_posed:
        ldeg, lrn = floats(args.unfold_posed)[2:4]
        if lrn > 0:
            rep["unfold_posed_legs"] = unfold_posed(gar, body, arm, args.pose_rest or "Idle",
                                                    lambda c: hz0 < c.z < hz1, ldeg, int(lrn), faces_only=legs)
            say("polish unfold posed legs", rep["unfold_posed_legs"])
    mw = gar.matrix_world
    legset = set(legs)
    rep["polish_hip_normals"] = smooth_normals(
        gar, lambda p: p.index in legset and hz0 - 0.03 < (mw @ p.center).z < hz1)
    say("polish normals", rep["polish_top_normals"] if top is not None else 0, rep["polish_hip_normals"])


def limit_influences(obj, most: int = 4) -> int:
    """Each vertex's skin weights cut to its `most` largest, normalised, as the GLB carries them (the exporter keeps
    4): Blender then deforms the mesh as Godot does. Returns the vertices cut (r5: the bib bent differently in
    Godot than in the Blender checks)."""
    cut = 0
    for v in obj.data.vertices:
        gs = sorted(((g.weight, g.group) for g in v.groups if g.weight > 0), reverse=True)
        if len(gs) <= most:
            continue
        keep = gs[:most]
        tot = sum(w for w, _g in keep) or 1.0
        for w, g in gs[most:]:
            obj.vertex_groups[g].remove([v.index])
        for w, g in keep:
            obj.vertex_groups[g].add([v.index], w / tot, "REPLACE")
        cut += 1
    return cut


def resize_buttons(gar, hw: int, span, to: float, band_to: float | None = None) -> dict:
    """Every hardware island whose widest span is within span (m) scaled about its centre to `to` wide; with
    band_to, one centred under 1.10 m (the waistband's side buttons, as stiff_weights tells them) to band_to (art #199
    r12: the bib's buckle buttons grew to 22 mm and took the side buttons with them, the spec's 18)."""
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    done = []
    for comp in islands(bm, hw):
        vs = {v for f in comp for v in f.verts}
        c = np.array([v.co[:] for v in vs])
        ext = float(max(np.linalg.norm(c[:, None] - c[None], axis=2).max(), 1e-9))
        if span[0] <= ext <= span[1]:
            mid = Vector(c.mean(0))
            d = band_to if band_to and (gar.matrix_world @ mid).z < 1.10 else to
            for v in vs:
                v.co = mid + (v.co - mid) * (d / ext)
            done.append(round(ext * 1000, 1))
    bm.to_mesh(gar.data)
    bm.free()
    return {"resized": len(done), "from_mm": done, "to_mm": to * 1000,
            "band_to_mm": band_to * 1000 if band_to else None}


def centre_pairs(pts: list[tuple[float, float, float]], vertical: list[bool], xmax: float, zr: tuple[float, float],
                 dz: float = 0.0015, dy: float = 0.003, labels: list | None = None) -> list[tuple[int, int]]:
    """art #199 r12 N: the open centre seam's mirrored vertex pairs (index pairs into pts): one each side of x = 0
    within xmax, z in zr, the other's mirror within dz in z and dy in y and |x| sums under 2 mm, both with a boundary
    edge more vertical than across (the slit's sides, not the band's top edge), each vertex in one pair (nearest
    first). labels (r12 P): each point's part; a pair only within one part (p4's bridged band's lower edge met the
    legs' top at the centre back, and the weld made band and legs one piece: Gate 2 lost the separate band)."""
    side = [i for i, p in enumerate(pts) if abs(p[0]) < xmax and zr[0] < p[2] < zr[1] and vertical[i]]
    cand = []
    for i in side:
        for j in side:
            a, b = pts[i], pts[j]
            if labels is not None and labels[i] != labels[j]:
                continue
            if a[0] < 0 <= b[0] and abs(a[2] - b[2]) < dz and abs(a[1] - b[1]) < dy and abs(a[0] + b[0]) < 0.002:
                cand.append((math.dist(a, b), i, j))
    used, out = set(), []
    for _d, i, j in sorted(cand):
        if i not in used and j not in used:
            used |= {i, j}
            out.append((i, j))
    return out


def close_centre(gar, ti: int, xmax: float, zr: tuple[float, float]) -> dict:
    """art #199 r12 N (--close-centre xmax,zlo,zhi): the trousers' centre seam open at the band (front and back: a
    V slit up to 6 mm wide, the critic's white `back_low` slit): its mirrored open pairs (centre_pairs) moved to
    their midpoint on x = 0 and welded, so the two halves meet."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    op = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)
          and all(f.material_index == ti for f in v.link_faces)]
    pts = [tuple(mw @ v.co) for v in op]

    def vert(v) -> bool:
        for e in v.link_edges:
            if e.is_boundary:
                d = mw.to_3x3() @ (e.other_vert(v).co - v.co)
                if abs(d.z) > abs(d.x):
                    return True
        return False

    bm.faces.ensure_lookup_table()
    isl = islands(bm, ti)
    part = {}
    for c, k in zip(isl, classify(isl, mw)):
        for f in c:
            for v in f.verts:
                part[v.index] = k
    pairs = centre_pairs(pts, [vert(v) for v in op], xmax, zr, labels=[part.get(v.index, "") for v in op])
    for i, j in pairs:
        m = (Vector(pts[i]) + Vector(pts[j])) / 2
        m.x = 0.0
        op[i].co = op[j].co = mi @ m
    vs = [op[k] for p in pairs for k in p]
    before = len(bm.verts)
    if vs:
        bmesh.ops.remove_doubles(bm, verts=vs, dist=1e-5)
    welded = before - len(bm.verts)
    wire = drop_wire(bm, [mi @ Vector(pts[k]) for p in pairs for k in p], 0.01)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"pairs": len(pairs), "welded": welded, "wire_dropped": wire}


def drop_wire(bm, near: list, reach: float) -> int:
    """art #199 r12 Q: a pair welded across a thin triangle collapses it, and remove_doubles keeps its other edge as a
    wire with no face (p5's two loose vertices at the front centre, z 1.025, which the gate's motion classes counted as
    1-vertex hardware pieces). The wire edges within `reach` (local units) of a welded point are deleted, then the
    vertices left with no edge; the count of vertices dropped."""
    if not near:
        return 0
    kd = KDTree(len(near))
    for i, p in enumerate(near):
        kd.insert(p, i)
    kd.balance()
    wire = [e for e in bm.edges if not e.link_faces and any(kd.find(v.co)[2] <= reach for v in e.verts)]
    ends = {v for e in wire for v in e.verts}
    if wire:
        bmesh.ops.delete(bm, geom=wire, context="EDGES")
    lone = [v for v in ends if v.is_valid and not v.link_edges]
    if lone:
        bmesh.ops.delete(bm, geom=lone, context="VERTS")
    return sum(not v.is_valid for v in ends)


def copy_loop_layers(face) -> None:
    """art #199 r12 AA: a new face's corners take every corner layer (UVs, custom normals, ...) from another corner
    of the same vertex, so the face shades and maps as its neighbours."""
    for lp in face.loops:
        donor = next((x for x in lp.vert.link_loops if x.face is not face), None)
        if donor is None:
            continue
        for coll in _LOOP_LAYERS.get("colls", []):
            for lay in coll.values():
                if coll is _LOOP_LAYERS.get("uv"):
                    lp[lay].uv = donor[lay].uv
                else:
                    lp[lay] = donor[lay]


_LOOP_LAYERS: dict = {}


def fill_slit(bm, ti: int, sides: list, mw) -> int:
    """art #199 r12 AA (--zip-back's 4th value 1): the zipped slit's two chains closed by a strip of triangles
    (F.zip_strip) before the weld, for sides whose points do not pair up (z1: four and two, the 2 mm wedge open)."""
    import clothes_fit_geom as F
    a, b = sides
    za, zb = [(mw @ v.co).z for v in a], [(mw @ v.co).z for v in b]
    L = bm.loops.layers
    _LOOP_LAYERS["uv"] = L.uv
    _LOOP_LAYERS["colls"] = [L.uv] + [c for c in (getattr(L, n, None) for n in ("float_vector", "float", "int",
                                                                                 "float_color", "color")) if c is not None]
    made = 0
    for tri in F.zip_strip(za, zb):
        vs = [(a if s == "a" else b)[k] for s, k in tri]
        if len(set(vs)) < 3 or bm.faces.get(vs) is not None:
            continue
        try:
            f = bm.faces.new(vs)
        except ValueError:
            continue
        nb = next((g for v in vs for g in v.link_faces if g is not f), None)
        f.material_index = ti
        f.smooth = nb.smooth if nb is not None else True
        f.normal_update()
        if nb is not None and f.normal.dot(nb.normal) < 0:
            f.normal_flip()
        copy_loop_layers(f)
        made += 1
    return made


def zip_back(gar, ti: int, xmax: float, zr: tuple[float, float], fill: bool = False) -> dict:
    """art #199 r12 O (--zip-back xmax,zlo,zhi): the trousers' centre back seam open in a V under the band (n2: the
    critic's white slit in `back_low` and `seat`, from 1.00 m up to the band's lower edge at 1.02 m), its sides not
    mirrored (one at x 6-9 mm, one at 0 to -3 mm), so close_centre's pairs missed it. The open boundary's lowest vertex
    on the back (y > 0) within xmax of x = 0 and in zr with both its boundary edges rising is the apex; each side is
    followed up the boundary while it stays in that box and rises more than it runs across; both sides move onto
    their middle line (F.zip_targets) and the vertices that meet are welded."""
    import clothes_fit_geom as F
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()

    def box(v) -> bool:
        p = mw @ v.co
        return p.y > 0 and abs(p.x) < xmax and zr[0] < p.z < zr[1]

    def bnext(v):
        return [e.other_vert(v) for e in v.link_edges if e.is_boundary
                and all(f.material_index == ti for f in e.link_faces)]

    def rises(a, b) -> bool:
        d = mw.to_3x3() @ (b.co - a.co)
        return d.z > abs(d.x)

    cands = [v for v in bm.verts if box(v) and len(bnext(v)) == 2 and all(rises(v, w) for w in bnext(v))]
    if not cands:
        bm.free()
        return {"apex": None}
    apex = min(cands, key=lambda v: (mw @ v.co).z)
    sides = []
    for w in bnext(apex):
        chain, prev, cur = [apex], apex, w
        while cur is not None and box(cur) and rises(prev, cur) and cur not in chain:
            chain.append(cur)
            nxt = [x for x in bnext(cur) if x is not prev]
            prev, cur = cur, (nxt[0] if len(nxt) == 1 else None)
        sides.append(chain)
    a, b = ([tuple(mw @ v.co) for v in c] for c in sides)
    ta, tb = F.zip_targets(a, b)
    for chain, tg in ((sides[0], ta), (sides[1], tb)):
        for v, q in zip(chain[1:], tg[1:]):
            v.co = mi @ Vector(q)
    filled = fill_slit(bm, ti, sides, mw) if fill else 0
    vs = list({v for c in sides for v in c})
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=vs, dist=0.0006)
    welded = before - len(bm.verts)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"apex": [round(x, 4) for x in a[0]], "sides": [len(sides[0]), len(sides[1])],
            "top_z": [round(a[-1][2], 4), round(b[-1][2], 4)], "welded": welded, "filled": filled}


def close_band_slit(gar, ti: int, only, xmax: float = 0.012, dist: float = 0.005) -> dict:
    """art #199 r12 AB (with --band-smooth): the band's halves, welded on x = 0, still kept a sliver slit at the centre
    back from the band's lower edge 1.5 cm up (ab11b: boundary edges 1-3 mm apart, unwelded), its dark inside the
    critic's seam through the band and its notch at the lower edge. The band's (`only`) boundary edges on the back
    within xmax of x = 0 that rise more than they run across are the slit's sides; their vertices are welded within
    dist, and the small holes left there (up to 4 sides) are filled. Returns the slit's vertex count, the welded
    and filled counts and the rising boundary edges left."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = gar.matrix_world
    band = {v for v in bm.verts if v.index in only}

    def rising(e) -> bool:
        a, b = e.verts
        if not (a in band and b in band and e.is_boundary):
            return False
        pa, pb = mw @ a.co, mw @ b.co
        if not (pa.y > 0 and pb.y > 0 and abs(pa.x) < xmax and abs(pb.x) < xmax):
            return False
        d = pb - pa
        return abs(d.z) > abs(d.x)

    slit = {v for e in bm.edges if rising(e) for v in e.verts}
    before = len(bm.verts)
    if slit:
        bmesh.ops.remove_doubles(bm, verts=list(slit), dist=dist)
    welded = before - len(bm.verts)
    band = {v for v in band if v.is_valid}
    # ab11c: a sliver triangle stayed open (its third vertex 0.4 mm off the line of the other two, 14 mm apart): the
    # band's small holes there (up to 4 sides) are filled, their loops taking the UVs of the vertex's other loops
    near = [e for e in bm.edges if e.is_boundary and all(v in band for v in e.verts)
            and all((mw @ v.co).y > 0 and abs((mw @ v.co).x) < xmax for v in e.verts)]
    new = bmesh.ops.holes_fill(bm, edges=near, sides=4)["faces"] if near else []
    layers = list(bm.loops.layers.uv.values())
    for f in new:
        f.material_index = ti
        f.smooth = True
        # holes_fill does not check the winding: the new face faces the way its old neighbours across its edges do
        f.normal_update()
        nb = [g.normal for e in f.edges for g in e.link_faces if g is not f and g not in new]
        if nb and f.normal.dot(sum(nb, Vector())) < 0:
            f.normal_flip()
        for lp in f.loops:
            other = next((o for o in lp.vert.link_loops if o.face is not f and o.face not in new), None)
            if other is not None:
                for lay in layers:
                    lp[lay].uv = other[lay].uv
    left = sum(1 for e in bm.edges if rising(e))
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"slit_verts": len(slit), "welded": welded, "filled": len(new), "rising_edges_left": left}


def underlap(gar, ti: int, kinds_on: tuple[str, ...], length: float, inset: float, near: float) -> dict:
    """art #199 r12 AG (--underlap; the director on af19: white flecks and a dark hollow at the gap between the bib's
    and the side panels' lower edge and the waistband, jFw_L and jFw_R, Jog frames 5-11 and 15-21, where the shirt
    already lies on the skin and cannot go deeper): the gap closed from the denim's side, as a pair of dungarees'
    bib runs on under its band. Each lower boundary edge of a panel of kinds_on whose two vertices lie within `near`
    of the band runs on `length` down, its new edge `inset` inside the band's nearest face, a strip of faces on the
    band's skin weights (the panel's edge keeps its own, so the strip bridges the two). Its UVs take the panel's
    edge's, moved 30 % toward its face's centre (plain denim, past the edge's stitching). Runs after the bake, so the
    maps are unchanged."""
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    mw = gar.matrix_world
    inv = mw.inverted()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    band = [f for c, k in zip(isl, kinds) if k == "band" for f in c]
    if not band:
        bm.free()
        return {"skipped": "no band"}
    co = [mw @ v.co for v in bm.verts]
    btree = BVHTree.FromPolygons(co, [[v.index for v in f.verts] for f in band])
    panel = {f.index for c, k in zip(isl, kinds) if k in kinds_on for f in c}
    uvl = bm.loops.layers.uv.active
    dl = bm.verts.layers.deform.verify()
    down = Vector((0.0, 0.0, -length))
    made, edges = {}, []
    for e in bm.edges:
        if not e.is_boundary or e.link_faces[0].index not in panel:
            continue
        f = e.link_faces[0]
        a, b = e.verts
        if (mw @ f.calc_center_median()).z <= (co[a.index].z + co[b.index].z) / 2:
            continue  # not a lower edge
        if any(btree.find_nearest(co[v.index])[3] > near for v in (a, b)):
            continue
        edges.append((e, f))
    for e, f in edges:
        for v in e.verts:
            if v.index in made:
                continue
            q = co[v.index] + down
            loc, nor, fi, _ = btree.find_nearest(q)
            q = loc - nor * inset
            src = min(band[fi].verts, key=lambda w: (co[w.index] - loc).length)
            nv = bm.verts.new(inv @ q)
            for g, w in src[dl].items():
                nv[dl][g] = w
            made[v.index] = nv
    n = 0
    cuv = {}
    for e, f in edges:
        ls = {l.vert.index: l for l in f.loops}
        c = sum((l[uvl].uv for l in f.loops), Vector((0.0, 0.0))) / len(f.loops)
        # the panel's face runs a -> b along the edge; the strip runs b -> a so the shared edge is walked both ways
        la = next(l for l in f.loops if l.vert in e.verts and l.link_loop_next.vert in e.verts)
        a, b = la.vert, la.link_loop_next.vert
        try:
            nf = bm.faces.new([b, a, made[a.index], made[b.index]])
        except ValueError:
            continue
        nf.material_index = ti
        nf.smooth = True
        uva, uvb = Vector(ls[a.index][uvl].uv), Vector(ls[b.index][uvl].uv)
        for l in nf.loops:
            if l.vert is a:
                l[uvl].uv = uva
            elif l.vert is b:
                l[uvl].uv = uvb
            elif l.vert is made[a.index]:
                l[uvl].uv = uva + (c - uva) * 0.3
            else:
                l[uvl].uv = uvb + (c - uvb) * 0.3
        n += 1
    bm.to_mesh(gar.data)
    bm.free()
    gar.data.update()
    return {"edges": len(edges), "faces": n, "verts": len(made)}


def top_wall(gar, top, ti: int, kinds_on: tuple[str, ...], off: float, zmin: float, zmax: float, maxgap: float,
             skip_from: int) -> dict:
    """art #199 r12 AG (--top-wall; the director on af20/af21: white flecks at the waistband's top, jFw_L and jFw_R,
    Jog frames 5-11 and 15-21). The rays at the flecks (pix.py, the frames tool's carried orthographic camera rebuilt
    in Blender) came in through the slot between the band's upper rim and the bib, or between the bib's side edge and
    the side panel, ran on inside the denim and met the shirt there (no denim behind it): in pose the stiff panels
    stand 1-2 cm off the shirt at the waist's sides and the slots open. The gap is closed from the denim's side: each
    boundary edge of a kinds_on island (a kind 'k:up' takes only its upper edges, the band's rim) with both vertices
    within zmin..zmax and within `maxgap` of the shirt gets a facing, a strip of faces from the edge in to the shirt,
    its inner edge `off` outside the shirt's nearest point. The facing is its own piece: its outer row a copy of the
    edge's vertices (not welded), both rows on the edge vertex's own skin weights, so it moves with its panel as a
    flange and Gate 2's band and panels keep their own shape, size and stretch (welded on the shirt's weights, af24,
    the band read 5.9 cm high and 1.5 cm deep and the back panel stretched 27 % in Jog). Its UVs are the edge's, the
    inner row moved 30 % toward the face's centre (plain denim). Vertices with an index from skip_from (the
    --underlap's strip) are left. Runs after the bake (the maps are unchanged)."""
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    mw = gar.matrix_world
    inv = mw.inverted()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    want = {}
    for item in kinds_on:
        k, _, mode = item.partition(":")
        want[k] = mode
    fkind = {f.index: k for c, k in zip(isl, kinds) for f in c}
    co = [mw @ v.co for v in bm.verts]
    tw = top.matrix_world
    tvs = [tw @ v.co for v in top.data.vertices]
    ttree = BVHTree.FromPolygons(tvs, [tuple(p.vertices) for p in top.data.polygons])
    dl = bm.verts.layers.deform.verify()
    uvl = bm.loops.layers.uv.active
    edges = []
    for e in bm.edges:
        if not e.is_boundary or e.link_faces[0].material_index != ti:
            continue
        f = e.link_faces[0]
        k = fkind.get(f.index)
        if k not in want:
            continue
        a, b = e.verts
        if a.index >= skip_from or b.index >= skip_from:
            continue
        if not all(zmin <= co[v.index].z <= zmax for v in (a, b)):
            continue
        if want[k] == "up" and (mw @ f.calc_center_median()).z >= (co[a.index].z + co[b.index].z) / 2:
            continue
        if any(ttree.find_nearest(co[v.index], maxgap)[0] is None for v in (a, b)):
            continue
        edges.append((e, f))
    made, dup = {}, {}
    for e, f in edges:
        for v in e.verts:
            if v.index in made:
                continue
            loc, nor, _fi, _d = ttree.find_nearest(co[v.index], maxgap)
            q = loc + nor.normalized() * off
            nv = bm.verts.new(inv @ q)
            ov = bm.verts.new(v.co)
            for g, w in v[dl].items():
                nv[dl][g] = w
                ov[dl][g] = w
            made[v.index] = nv
            dup[v.index] = ov
    n = 0
    for e, f in edges:
        ls = {l.vert.index: l for l in f.loops}
        c = sum((l[uvl].uv for l in f.loops), Vector((0.0, 0.0))) / len(f.loops)
        la = next(l for l in f.loops if l.vert in e.verts and l.link_loop_next.vert in e.verts)
        a, b = la.vert, la.link_loop_next.vert
        da, db = dup[a.index], dup[b.index]
        try:
            nf = bm.faces.new([db, da, made[a.index], made[b.index]])
        except ValueError:
            continue
        nf.material_index = ti
        nf.smooth = True
        uva, uvb = Vector(ls[a.index][uvl].uv), Vector(ls[b.index][uvl].uv)
        for l in nf.loops:
            if l.vert is da:
                l[uvl].uv = uva
            elif l.vert is db:
                l[uvl].uv = uvb
            elif l.vert is made[a.index]:
                l[uvl].uv = uva + (c - uva) * 0.3
            else:
                l[uvl].uv = uvb + (c - uvb) * 0.3
        n += 1
    by = {}
    for _e, f in edges:
        by[fkind[f.index]] = by.get(fkind[f.index], 0) + 1
    bm.to_mesh(gar.data)
    bm.free()
    gar.data.update()
    return {"edges": by, "faces": n, "verts": len(made)}


def seat_bib(gar, top, ti: int, kinds_on: tuple[str, ...], kinds_follow: tuple[str, ...], rise: float, clear: float,
             band_gap: float, reach: float, wmax: float, ymax: float = math.inf) -> dict:
    """art #199 r12 AG (--bib-seat; the director on af20: white flecks and a dark hollow between the bib's lower edge
    and the waistband, jFw_L and jFw_R, Jog frames 5-11 and 15-21). The bib's strip under the band lay in the shirt (up
    to 2.6 mm behind it at x 0.04, layers.py) and moved on the chest's weights while the band and the shirt under it
    moved on the hips', so in Jog the shirt came out through the bib between the band's top and the bib (poke2.py: up
    to 20 of the front waist's shirt vertices a frame). Here each vertex of the kinds_on panels near the band's upper
    rim (within `reach` across, below the rim + `rise`; t 1 at and under the rim, 0 at rise above it):
    - moves out along the shirt's normal to `clear` m in front of the shirt, under the rim never nearer the band's inner
      face than band_gap (the room between them is 10-16 mm);
    - takes the nearest band vertex's skin weights, by t * wmax (4 bones, normalised), so the strip rides with the band.
    The kinds_follow islands (the pocket on the bib) take the move of their nearest kinds_on vertex and the same weights'
    blend. Only vertices with y < ymax at rest (the front and the flanks: the side panels' lower corners buckled out over
    the band in Jog, a shelf of their inside with the stitching smeared, af20-af24 jFw_R). Runs after the bake (the UVs
    and maps are unchanged)."""
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    band = [f for c, k in zip(isl, kinds) if k == "band" for f in c]
    on = sorted({v.index for c, k in zip(isl, kinds) if k in kinds_on for f in c for v in f.verts})
    fol = sorted({v.index for c, k in zip(isl, kinds) if k in kinds_follow for f in c for v in f.verts} - set(on))
    if not band or not on:
        bm.free()
        return {"skipped": "no band or no panel"}
    co = [mw @ v.co for v in me.vertices]
    btree = BVHTree.FromPolygons(co, [[v.index for v in f.verts] for f in band])
    bverts = sorted({v.index for f in band for v in f.verts})
    rim = set()
    for f in band:
        cz = (mw @ f.calc_center_median()).z
        for e in f.edges:
            if e.is_boundary and (co[e.verts[0].index].z + co[e.verts[1].index].z) / 2 > cz:
                rim.update(v.index for v in e.verts)
    bm.free()
    krim, kband = KDTree(len(rim)), KDTree(len(bverts))
    for i in rim:
        krim.insert(co[i], i)
    for i in bverts:
        kband.insert(co[i], i)
    krim.balance()
    kband.balance()
    tw = top.matrix_world
    tvs = [tw @ v.co for v in top.data.vertices]
    ttree = BVHTree.FromPolygons(tvs, [tuple(p.vertices) for p in top.data.polygons])
    gnames = {g.index: g.name for g in gar.vertex_groups}
    groups = {g.name: g for g in gar.vertex_groups}

    def blend(i, j, t):
        w = {gnames[g.group]: g.weight * (1 - t) for g in me.vertices[i].groups}
        for g in me.vertices[j].groups:
            n = gnames[g.group]
            w[n] = w.get(n, 0.0) + g.weight * t
        best = sorted(((x, n) for n, x in w.items() if x > 1e-4), reverse=True)[:4]
        tot = sum(x for x, _n in best) or 1.0
        for g in list(me.vertices[i].groups):
            gar.vertex_groups[g.group].remove([i])
        for x, n in best:
            if n not in groups:
                groups[n] = gar.vertex_groups.new(name=n)
            groups[n].add([i], x / tot, "REPLACE")

    def weight_t(p):
        if p.y >= ymax:
            return 0.0, 0.0
        r, _ri, _d = krim.find(p)
        if r is None or math.hypot(p.x - r.x, p.y - r.y) > reach:
            return 0.0, 0.0
        dz = p.z - r.z
        return min(1.0, max(0.0, (rise - dz) / rise)), dz

    moves, kmove = {}, KDTree(len(on))
    most, weighted = 0.0, 0
    for i in on:
        kmove.insert(co[i], i)
        p = co[i]
        t, dz = weight_t(p)
        if t <= 0:
            continue
        s, ns, _f, _d = ttree.find_nearest(p, 0.05)
        if s is not None:
            need = clear - (p - s).dot(ns)
            if need > 0 and dz < 0:
                b, nb, _bf, _bd = btree.find_nearest(p, 0.05)
                if b is not None:
                    need = min(need, max(0.0, (b - p).dot(nb) - band_gap))
            if need > 0:
                moves[i] = ns * need * t
                most = max(most, need * t)
        _c, j, _d = kband.find(p)
        blend(i, j, t * wmax)
        weighted += 1
    kmove.balance()
    followed = 0
    for i in fol:
        p = co[i]
        t, _dz = weight_t(p)
        if t <= 0:
            continue
        _c, j, _d = kmove.find(p)
        if j in moves:
            moves[i] = moves[j]
        _c, jb, _d = kband.find(p)
        blend(i, jb, t * wmax)
        followed += 1
    for i, m in moves.items():
        me.vertices[i].co = mi @ (co[i] + m)
    me.update()
    return {"weighted": weighted, "followed": followed, "moved": len(moves), "most_mm": round(most * 1000, 2),
            "rim_verts": len(rim)}


def smooth_top_region(top, cfg: tuple) -> dict:
    """art #199 r12 AG (--top-smooth; the director on af5: the stripes stair-stepped on the upper arm's back, jB_L and
    jBw_L): behind the armpit the skinning folds the top when the arm comes down, its neighbouring faces 40-70 deg
    apart in the pose (crease.py; smoothing the rest's shape instead made the pose's fold worse), so a stripe there
    runs in teeth. cfg = x0, x1, ymin, z0, z1, rounds: the skin weights of the vertices with x0 <= |x| <= x1,
    y >= ymin (the back) and z0 <= z <= z1 at rest smoothed over the mesh (clothes_stiff_geom.smooth_weights, 4
    bones, normalised); the vertices outside the box keep theirs and pin the edge."""
    x0, x1, ymin, z0, z1, rounds = cfg
    me = top.data
    mw = top.matrix_world
    co = [mw @ v.co for v in me.vertices]
    free = [x0 <= abs(c.x) <= x1 and c.y >= ymin and z0 <= c.z <= z1 for c in co]
    nb: list[list[int]] = [[] for _ in co]
    for e in me.edges:
        a, b = e.vertices
        nb[a].append(b)
        nb[b].append(a)
    gnames = {g.index: g.name for g in top.vertex_groups}
    groups = {g.name: g for g in top.vertex_groups}
    ws = [{gnames[g.group]: g.weight for g in v.groups if g.weight > 0} for v in me.vertices]
    new = S.smooth_weights(ws, nb, free, int(rounds))
    changed = 0.0
    for i in (i for i, f in enumerate(free) if f):
        w = new[i]
        changed = max(changed, sum(abs(w.get(n, 0.0) - ws[i].get(n, 0.0)) for n in set(w) | set(ws[i])))
        for g in list(me.vertices[i].groups):
            top.vertex_groups[g.group].remove([i])
        for n, x in w.items():
            if n not in groups:
                groups[n] = top.vertex_groups.new(name=n)
            groups[n].add([i], x, "REPLACE")
    return {"verts": sum(free), "rounds": int(rounds), "most_weight_change": round(changed, 3)}


def subdivide_top(top, arm, clip: str, cfg: tuple) -> dict:
    """art #199 r12 AC (--top-subdiv; the director on ab11i: the shirt's stripes stair-stepped beside the bib and the
    back): the top is the body's offset, 1-1.5 cm triangles, so a stripe (a plane's cut of a faceted surface) kinks at
    every edge, and seen at a slant beside the bib or along the arm's inner side the kinks read as steps; the smooth
    normals hide the facets in the shading only. Its faces seen at a slant there, picked in the stand (clip's first
    frame), are cut once with smooth 1 (their new vertices on a curved surface, their UVs and weights interpolated):
    cfg = inner, t_max, x_min, nx_min, z_lo, z_hi: a sleeve's face (u in the arm islands) with its normal's share toward
    the body over `inner` and its place along the upper arm (shoulder 0, elbow 1) up to t_max; a torso face with |x|
    over x_min, |normal.x| over nx_min and its centre's height in z_lo..z_hi."""
    import garment_motion as GM
    inner, t_max, x_min, nx_min, z_lo, z_hi = cfg
    act = GM.action_for(clip)
    if act is None:
        return {"skipped": f"no clip {clip}"}
    ad = arm.animation_data or arm.animation_data_create()
    keep, keep_pos, keep_frame = ad.action, arm.data.pose_position, bpy.context.scene.frame_current
    ad.action = act
    arm.data.pose_position = "POSE"
    bpy.context.scene.frame_set(int(round(act.frame_range[0])))
    bpy.context.view_layer.update()
    aw = arm.matrix_world
    pb = arm.pose.bones
    ch = {sg: (aw @ pb[f"{side}UpperArm"].head, aw @ pb[f"{side}LowerArm"].head)
          for side, sg in (("Left", 1), ("Right", -1))}
    dg = bpy.context.evaluated_depsgraph_get()
    em = top.evaluated_get(dg).to_mesh()
    tw = top.matrix_world
    me = top.data
    uv = me.uv_layers.active.data
    pick = set()
    for p, ep in zip(me.polygons, em.polygons):
        u = sum(uv[li].uv[0] for li in p.loop_indices) / len(p.loop_indices)
        c = tw @ ep.center
        n = (tw.to_3x3() @ ep.normal).normalized()
        sg = 1 if 0.585 <= u < 0.79 else -1 if 0.795 <= u < 1.0 else 0
        if sg:
            s0, e0 = ch[sg]
            d = e0 - s0
            if (c - s0).dot(d) / d.dot(d) <= t_max and -sg * n.x > inner:
                pick.add(p.index)
        elif abs(c.x) >= x_min and abs(n.x) > nx_min and z_lo < c.z < z_hi:
            pick.add(p.index)
    top.evaluated_get(dg).to_mesh_clear()
    ad.action = keep
    arm.data.pose_position = keep_pos
    bpy.context.scene.frame_set(keep_frame)
    bpy.context.view_layer.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    n0 = len(bm.faces)
    tris0 = sum(len(f.verts) - 2 for f in bm.faces)
    edges = list({e for i in pick for e in bm.faces[i].edges})
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, smooth=1.0, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    tris1 = sum(len(f.verts) - 2 for f in bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"faces_picked": len(pick), "faces": [n0, len(me.polygons)], "triangles": [tris0, tris1]}


def level_band(gar, band_v: set[int], xin: float, xout: float) -> dict:
    """art #199 r12 AC (--band-level, after --band-smooth): the band's centre back on a smooth curve
    (clothes_stiff_geom.band_level_moves): its lower edge had risen 8 mm into a V at x = 0 and its middle stood 2 cm
    out in a ridge over the welded slit, so the lower stitch kinked and a crease ran down the band. Its back
    vertices within xout of x = 0 (y > 0); its edges are the band island's boundary, lower or top by their height
    against the middle of the band's boundary there."""
    import clothes_stiff_geom as G
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = gar.matrix_world
    inv3 = mw.inverted().to_3x3()
    vs = {v.index: v for v in bm.verts if v.index in band_v}
    pts = {}
    for i, v in vs.items():
        p = mw @ v.co
        if p.y > 0 and abs(p.x) < xout:
            pts[i] = (p.x, p.y, p.z)
    bnd = [i for i in pts if vs[i].is_boundary]
    if len(bnd) < 6:
        bm.free()
        return {"skipped": "no band edge at the centre back"}
    zs = sorted(pts[i][2] for i in bnd)
    mid = (zs[0] + zs[-1]) / 2
    lower = {i for i in bnd if pts[i][2] < mid}
    upper = set(bnd) - lower
    moves = G.band_level_moves(pts, lower, upper, xin, xout)
    most = 0.0
    for i, (dy, dz) in moves.items():
        vs[i].co += inv3 @ Vector((0.0, dy, dz))
        most = max(most, math.hypot(dy, dz))
    bm.to_mesh(me)
    bm.free()
    me.update()
    low = sorted(((pts[i][0], pts[i][2] + moves.get(i, (0, 0))[1]) for i in lower if abs(pts[i][0]) < xin + 0.015))
    rise = (max(z for _x, z in low) - min(z for _x, z in low)) * 1000 if low else None
    return {"verts": len(moves), "lower": len(lower), "upper": len(upper), "most_mm": round(most * 1000, 1),
            "lower_edge_rise_mm": None if rise is None else round(rise, 1)}


def relax_centre(gar, ti: int, xw: float, z0: float, depth: float, nx_max: float = 0.8, rounds: int = 4,
                 above: float = 0.012) -> dict:
    """art #199 r12 AD (--centre-relax xw,z0; the director on ab11i: under the band's centre back a triangular wedge,
    hard faceted, a thin dark crack down its left edge): zip_back's welded slit left the legs' top there as 13-16 mm
    triangles, two of them standing sideways (normals +-x, ac2's faces 2008 and 10032-10034, the band's too), and the
    legs' surface 4 mm proud at x -1 cm and 4 mm sunk at x 0 below the band's lower edge, with its tuck's slope starting
    a row under that edge. In the box |x| < xw, y > 0, z from z0 to `above` over the band's lower edge at the centre
    (ac3: without that top the box ran up the back panel, and its new normals drew light rectangles there):
    1. the legs' and the band's faces facing sideways (world normal's |x| over nx_max) lose their shortest edge
       (collapsed), 3 passes;
    2. the legs' inner vertices there are relaxed in x and z only (`rounds`, half way to their neighbours' mean);
    3. the legs' vertices' y is laid on a smooth surface y(x, z) (least squares in 1, x, x^2, dz, dz^2, x^2 dz) fitted on
       the legs beside the box (xw <= |x| < xw + 3 cm, under the band's lower edge) and under it (z0 - 4 cm .. z0),
       and from 2 mm under the band's lower edge up no further out than `depth` inside that edge's y; the move fades
       over the box's outer 1 cm in x and its lowest 1.5 cm in z;
    4. the corners of the box's faces get smooth custom normals (their old ones kept the folded shape's light).
    Returns the collapsed edges, the moved vertices, the largest move (mm) and the fit's rms (mm)."""
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    r3 = mw.to_3x3()
    bm = bmesh.new()
    bm.from_mesh(me)

    def kinds_now():
        bm.faces.index_update()
        bm.normal_update()
        isl = islands(bm, ti)
        return {f: k for c, k in zip(isl, classify(isl, mw)) for f in c}

    # the band's lower edge at the centre: its boundary's lowest vertex on the back within xw of x = 0
    kf = kinds_now()
    zb = [(mw @ v.co).z for f, k in kf.items() if k == "band" for v in f.verts
          if v.is_boundary and (mw @ v.co).y > 0 and abs((mw @ v.co).x) < xw]
    if not zb:
        bm.free()
        return {"skipped": "no band at the centre back"}
    ztop = min(zb) + above

    def in_box(p) -> bool:
        return p.y > 0 and abs(p.x) < xw and z0 < p.z < ztop

    collapsed = 0
    for _pass in range(3):
        kf = kinds_now()
        bad = [f for f, k in kf.items() if k in ("legs", "band") and in_box(mw @ f.calc_center_median())
               and abs((r3 @ f.normal).normalized().x) > nx_max]
        if not bad:
            break
        edges = list({min(f.edges, key=lambda e: e.calc_length()) for f in bad})
        bmesh.ops.collapse(bm, edges=edges, uvs=True)
        collapsed += len(edges)
    kf = kinds_now()
    legs = {v for f, k in kf.items() if k == "legs" for v in f.verts}
    band = {v for f, k in kf.items() if k == "band" for v in f.verts}
    # the band's lower edge: its boundary vertices on the back near the centre, under its mid height
    zmid = sum((mw @ v.co).z for v in band) / max(1, len(band))
    low = sorted(((mw @ v.co).x, (mw @ v.co).y, (mw @ v.co).z) for v in band if v.is_boundary
                 and (mw @ v.co).y > 0 and abs((mw @ v.co).x) < xw + 0.04 and (mw @ v.co).z < zmid)
    if len(low) < 3:
        bm.free()
        return {"collapsed": collapsed, "skipped": "no band edge"}
    lx = np.array([q[0] for q in low])
    ly = np.array([q[1] for q in low])
    lz = np.array([q[2] for q in low])
    ord_ = np.argsort(lx)
    lx, ly, lz = lx[ord_], ly[ord_], lz[ord_]
    zl_c = float(np.interp(0.0, lx, lz))
    inner = [v for v in legs if in_box(mw @ v.co) and not v.is_boundary]
    for _r in range(rounds):
        new = {}
        for v in inner:
            nb = [e.other_vert(v) for e in v.link_edges]
            m = sum((u.co for u in nb), Vector()) / len(nb)
            q = v.co.lerp(m, 0.5)
            w = mi @ Vector(((mw @ q).x, (mw @ v.co).y, (mw @ q).z))  # x and z only
            new[v] = w
        for v, co in new.items():
            v.co = co
    ref = []
    for v in legs:
        p = mw @ v.co
        if p.y <= 0:
            continue
        zl = float(np.interp(p.x, lx, lz))
        if (xw <= abs(p.x) < xw + 0.03 and z0 - 0.02 < p.z < zl - 0.006) or (abs(p.x) < xw + 0.03
                                                                              and z0 - 0.04 < p.z <= z0):
            ref.append((p.x, p.z, p.y))
    if len(ref) < 8:
        bm.free()
        return {"collapsed": collapsed, "skipped": f"{len(ref)} reference vertices"}
    R = np.array(ref)

    def basis(x, z):
        dz = z - zl_c
        return np.stack([np.ones_like(x), x, x * x, dz, dz * dz, x * x * dz], axis=-1)

    coef, *_ = np.linalg.lstsq(basis(R[:, 0], R[:, 1]), R[:, 2], rcond=None)
    rms = float(np.sqrt(np.mean((basis(R[:, 0], R[:, 1]) @ coef - R[:, 2]) ** 2)))

    def step(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    moved, most = 0, 0.0
    for v in legs:
        p = mw @ v.co
        if not in_box(p):
            continue
        yt = float((basis(np.array([p.x]), np.array([p.z])) @ coef)[0])
        zl = float(np.interp(p.x, lx, lz))
        if p.z > zl - 0.002:
            yt = min(yt, float(np.interp(p.x, lx, ly)) - depth)
        w = step((xw - abs(p.x)) / 0.01) * step((p.z - z0) / 0.015)
        dy = (yt - p.y) * w
        if abs(dy) < 1e-6:
            continue
        v.co = mi @ Vector((p.x, p.y + dy, p.z))
        moved += 1
        most = max(most, abs(dy))
    bm.to_mesh(me)
    bm.free()
    me.update()
    # the box's faces of the legs and the band only (the back panel's normals are panel_normals')
    bm2 = bmesh.new()
    bm2.from_mesh(me)
    isl2 = islands(bm2, ti)
    keep = {f.index for c, k in zip(isl2, classify(isl2, mw)) if k in ("legs", "band") for f in c}
    bm2.free()
    zone = lambda poly: poly.index in keep and in_box(mw @ poly.center)  # noqa: E731
    corners = smooth_normals(gar, zone) if me.has_custom_normals else 0
    return {"collapsed": collapsed, "relaxed": len(inner), "moved": moved, "most_mm": round(most * 1000, 1),
            "fit_rms_mm": round(rms * 1000, 2), "fit_refs": len(ref), "band_low_z": round(zl_c, 4),
            "normal_corners": corners}


def smooth_box(gar, ti: int, xmax: float, zr: tuple[float, float], rounds: int, k: float = 0.5,
               only=None, edges: bool = False, keep_z: bool = False, xmin: float = 0.0, fade: bool = False,
               back: bool = True) -> dict:
    """art #199 r12 AB (with --retuck): the zipped back slit's fold (its sides were not mirrored, the fill strip's
    triangles stood out as a dark V under the band's centre): the trousers' inner (non-boundary) vertices on the back
    (y > 0) within xmax of x = 0 and in zr moved k of the way to their neighbours' mean, `rounds` times; `only`: the
    vertex indices allowed (the legs island's; the band's lower part lies in the same box). `edges` (the band's centre
    back pleat, --band-smooth): the boundary's vertices too, each moved toward its two boundary neighbours only, so
    the band's top and lower edges straighten along themselves and do not shrink in. `keep_z`: x and y only (the
    rows keep their heights and the stitch lines with them); `xmin`: |x| at least this (the flanks); `fade`: k falls
    to 0 at the box's x ends, so the relaxed part meets the rest without a step; `back`: y > 0 only."""
    me = gar.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = gar.matrix_world

    def inside(v) -> bool:
        p = mw @ v.co
        return (p.y > 0 or not back) and xmin <= abs(p.x) < xmax and zr[0] < p.z < zr[1]

    def weight(v) -> float:
        if not fade:
            return k
        ax = abs((mw @ v.co).x)
        if xmin > 0:
            mid, half = (xmin + xmax) / 2, (xmax - xmin) / 2
            return k * max(0.0, 1.0 - abs(ax - mid) / half)
        return k * max(0.0, 1.0 - ax / xmax)

    def nbrs(v):
        b = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
        if not b:
            return [e.other_vert(v) for e in v.link_edges]
        return b if edges and len(b) == 2 else []

    vs = [v for v in bm.verts if (only is None or v.index in only) and inside(v) and v.link_faces
          and all(f.material_index == ti for f in v.link_faces) and nbrs(v)]
    most = 0.0
    start = {v: v.co.copy() for v in vs}
    for _r in range(rounds):
        new = {}
        for v in vs:
            nb = nbrs(v)
            m = sum((u.co for u in nb), Vector()) / len(nb)
            if keep_z:
                m = Vector((m.x, m.y, v.co.z))
            new[v] = v.co.lerp(m, weight(v))
        for v, co in new.items():
            v.co = co
    for v in vs:
        most = max(most, (mw.to_3x3() @ (v.co - start[v])).length)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"verts": len(vs), "most_mm": round(most * 1000, 1)}


def top_under(top, gar, body, arm, ti: int, zmax: float, gap: float, skin: float, reach: float,
              clips: list[str], per_clip: int = 4, cap: float = 0.006, zmin: float = -1.0, dive: float = 0.0) -> dict:
    """art #199 r12 AA (--top-under): z1's white slivers under the bib: in Idle the tucked top lay 0.2 mm under the
    trousers' front (p3.py's ray at x -0.02, z 1.035), its skin weights carrying it out while the band and bib follow
    Hips and UpperChest stiffly, and showed through in Godot. In per_clip frames of each clip: every top vertex under
    zmax, its skin point and normal (the body's nearest), the trousers' inside along that normal (a ray within
    reach); the depth F.tuck_depth asks for. The most any pose asks is taken off the vertex at rest along its rest
    skin normal (near the waist the skinning is close to rigid)."""
    import clothes_fit_geom as F
    import garment_motion as GM
    if top is None:
        return {"top": None}

    # zmin (art #199 r12 AG, --top-under-back): the same on the upper back, where the back bib's corner and the right
    # strap's root lay on the shirt within 1.5 mm in Idle and the shirt came 0.5-1.3 mm out over them in Jog (the
    # director's white shards at the right strap's join, jF_R, jB_R, jBw_R): only the vertices from zmin up to zmax
    skins = [body] + [x for x in (bpy.data.objects.get("body_removed"),) if x is not None]  # the whole skin

    # dive (art #199 r12 AI, the director's front gap under the bib in every Jog and Sprint frame): pix.py on af36's Jog
    # frame 4 found the shirt first in front, 1-4 mm out over the bib's lower edge at z 1.00: the stiff bib sinks into
    # the belly there, so the ray from the skin outward never met it and the skin floor kept the shirt over it. The
    # ray starts dive under the skin, and a negative skin lets the shirt go under the old skin (the body's faces under
    # the shirt are removed, so nothing else shows)

    def snap(objs, keep=None):
        dg = bpy.context.evaluated_depsgraph_get()
        vs, ps = [], []
        for obj in objs:
            ev = obj.evaluated_get(dg)
            me = ev.to_mesh()
            n0 = len(vs)
            vs += [obj.matrix_world @ v.co for v in me.vertices]
            ps += [tuple(n0 + i for i in p.vertices) for p in me.polygons if keep is None or keep(p)]
            ev.to_mesh_clear()
        return vs, BVHTree.FromPolygons(vs, ps)
    zs = [(top.matrix_world @ v.co).z for v in top.data.vertices]
    cand = [i for i, z in enumerate(zs) if zmin - 0.05 < z < zmax + 0.05]
    need = {}
    ad = arm.animation_data
    keep, keep_pos, keep_f = ad.action, arm.data.pose_position, bpy.context.scene.frame_current
    arm.data.pose_position = "POSE"
    poses = 0
    for clip in clips:
        act = GM.action_for(clip)
        if act is None:
            continue
        ad.action = act
        f0, f1 = act.frame_range
        for k in range(per_clip):
            bpy.context.scene.frame_set(int(round(f0 + (f1 - f0) * k / max(1, per_clip))))
            tv, _ = snap([top])
            _, bt = snap(skins)
            _, gt = snap([gar], lambda p: p.material_index == ti)
            poses += 1
            for i in cand:
                co = tv[i]
                if co.z >= zmax or co.z < zmin:
                    continue
                b, nb, _, _ = bt.find_nearest(co)
                if b is None:
                    continue
                depth = (co - b).dot(nb)
                if depth < -0.002:
                    continue
                h = gt.ray_cast(b - nb * (dive - 1e-4), nb, reach + dive)
                if h[0] is None:
                    continue
                new = F.tuck_depth(depth, h[3] - dive, gap, skin)
                if new is not None and new < depth:
                    need[i] = max(need.get(i, 0.0), depth - new)
    ad.action = keep
    arm.data.pose_position = keep_pos
    bpy.context.scene.frame_set(keep_f)
    # at rest: along the rest skin's normal
    bv, bp = [], []
    for obj in skins:
        n0 = len(bv)
        bv += [obj.matrix_world @ v.co for v in obj.data.vertices]
        bp += [tuple(n0 + i for i in p.vertices) for p in obj.data.polygons]
    brest = BVHTree.FromPolygons(bv, bp)
    mw, inv = top.matrix_world, top.matrix_world.inverted()
    kb = top.data.shape_keys.key_blocks[0] if top.data.shape_keys else None
    moved, most = 0, 0.0
    for i, m in need.items():
        v = top.data.vertices[i]
        co = mw @ v.co
        b, nb, _, _ = brest.find_nearest(co)
        if nb is None:
            continue
        depth = (co - b).dot(nb)
        m = min(m, cap, max(0.0, depth - min(skin, depth)))
        if m <= 0:
            continue
        v.co = inv @ (co - nb * m)
        moved += 1
        most = max(most, m)
        if kb is not None:
            kb.data[i].co = v.co
    top.data.update()
    return {"poses": poses, "asked": len(need), "asked_most_mm": round(max(need.values(), default=0.0) * 1000, 2),
            "moved": moved, "most_mm": round(most * 1000, 2)}


def panel_normals(gar, ti: int, zr: tuple[float, float], ymin: float, k: float, fade: float = 0.03) -> dict:
    """art #199 r12 N (--panel-normal zlo,zhi,ymin,k): the back panel stands off the M8's hunched upper back and
    faces 40-50 degrees down (r12 n1: normals z -0.59 to -0.67 over 1.08-1.20 m), so under the High look's key it
    read near-black beside the straps and the seat. Its denim corners (z in zr, y over ymin) get custom normals
    turned k of the way to the horizontal outward (back) direction; the shape stays.
    r12 AB (ab11h: a stair-stepped light and dark edge across the flank, with the shadows off too): the turn was
    chosen per face by its centre, so where y = ymin crossed the grid diagonally the faces either side of the line
    shaded apart along a zigzag of edges. The turn is now weighted by each corner's vertex position, a smoothstep
    from ymin - fade to ymin + fade in y and over `fade` inside zr's ends in z, so a vertex's corners turn alike and
    the shading runs on without a step."""
    me = gar.data
    mw = gar.matrix_world
    n3, i3 = mw.to_3x3(), mw.to_3x3().inverted()
    try:
        cur = [Vector(c.vector) for c in me.corner_normals]
    except AttributeError:
        me.calc_normals_split()
        cur = [Vector(lp.normal) for lp in me.loops]

    def step(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    def weight(q) -> float:
        wy = step((q.y - (ymin - fade)) / (2 * fade))
        wz = min(step((q.z - zr[0]) / fade), step((zr[1] - q.z) / fade))
        return k * wy * wz

    n = 0
    for p in me.polygons:
        if p.material_index != ti:
            continue
        for li in p.loop_indices:
            kk = weight(mw @ me.vertices[me.loops[li].vertex_index].co)
            if kk <= 0.0:
                continue
            w = (n3 @ cur[li]).normalized()
            h = Vector((w.x, w.y, 0.0))
            if h.length < 1e-6:
                continue
            cur[li] = (i3 @ (w * (1 - kk) + h.normalized() * kk)).normalized()
            n += 1
    me.normals_split_custom_set([tuple(v) for v in cur])
    return {"corners": n, "k": k, "fade": fade}


def seat_buttons(gar, hw: int, ti: int, zmax: float, lift: float, yc: float = 0.0, size=None) -> dict:
    """art #199 r12 N (--seat-buttons zmax,lift): each hardware island centred under zmax (the waistband's side
    buttons) turned so its axis (its thinnest direction, the dome outward) lies along the cloth's normal at the
    outermost denim face a horizontal ray from outside meets toward it (from the axis x = 0, y = yc), and moved so
    its lowest point is `lift` over that face. r12 m1's side buttons sat 0.5 mm over the band's built strip, which
    the later moves left outside them: only a white sliver of each showed through the band (the critic's
    `band_L`), so the front Idle had none.
    size (dia, height, dome; m; art #199 r12 O): each such button rebuilt in place instead, a fresh H.button of that
    diameter on the hit point and normal (its layout from its faces, H.button_rings), its corners' custom normals the
    new shape's: the denim stage's moves had crushed both to 19 x 8 mm (n2's white crescent at band_L)."""
    import clothes_shell as H
    me = gar.data
    mw, mi = gar.matrix_world, gar.matrix_world.inverted()
    co = [mw @ v.co for v in me.vertices]
    den = [p for p in me.polygons if p.material_index == ti]
    tree = BVHTree.FromPolygons([c[:] for c in co], [tuple(p.vertices) for p in den])
    bm = bmesh.new()
    bm.from_mesh(me)
    out, rebuilt = [], {}
    for comp in islands(bm, hw):
        vs = sorted({v.index for f in comp for v in f.verts})
        pts = np.array([co[i][:] for i in vs])
        c = Vector(pts.mean(0))
        if c.z > zmax:
            continue
        d = Vector((c.x, c.y - yc, 0.0)).normalized()
        hit, nor, _i, _d = tree.ray_cast(c + d * 0.08, -d, 0.16)
        if hit is None:
            out.append({"at": [round(x, 3) for x in c], "hit": False})
            continue
        n = Vector(nor).normalized()
        if n.dot(d) < 0:
            n = -n
        if size is not None:
            lay = H.button_rings([[v.index for v in f.verts] for f in comp])
            if lay is None:
                out.append({"at": [round(x, 3) for x in c], "hit": True, "rebuilt": False})
                continue
            top_i, rings = lay
            seg = len(rings[0])
            dia, bh, dome = size
            t = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
            for flip in (1.0, -1.0):
                sv = n.cross(t).normalized() * flip
                nv, _nf = H.button(tuple(hit), tuple(t), tuple(sv), tuple(n), dia / 2, lift, lift + bh, dome, seg,
                                   len(rings) - 2)
                pos = {top_i: Vector(nv[-1])}
                for k, ring in enumerate(rings):
                    for i, vi in enumerate(ring):
                        pos[vi] = Vector(nv[k * seg + i])
                f0 = next(f for f in comp if top_i in [v.index for v in f.verts])
                a, b, cc = (pos[v.index] for v in f0.verts[:3])
                if (b - a).cross(cc - a).dot(n) > 0:
                    break
            bm.verts.ensure_lookup_table()
            for vi, q in pos.items():
                bm.verts[vi].co = mi @ q
            rebuilt.update(pos)
            out.append({"at": [round(x, 3) for x in c], "hit": True, "rebuilt": True, "dia_mm": round(dia * 1000, 1),
                        "flip": flip})
            continue
        q = pts - pts.mean(0)
        ax = Vector(np.linalg.eigh(q.T @ q)[1][:, 0])  # the thinnest direction
        rad = np.linalg.norm(q - np.outer(q @ np.array(ax[:]), ax[:]), axis=1)
        top = int(np.argmin(rad))  # the dome's top, the one vertex on the axis
        if float(q[top] @ np.array(ax[:])) < 0:
            ax = -ax
        rot = ax.rotation_difference(n).to_matrix()
        new = [c + rot @ (Vector(p) - c) for p in pts]
        base = min((p - hit).dot(n) for p in new)
        shift = n * (lift - base)
        for i, p in zip(vs, new):
            bm.verts.ensure_lookup_table()
            bm.verts[i].co = mi @ (p + shift)
        out.append({"at": [round(x, 3) for x in c], "hit": True, "moved_mm": round(shift.length * 1000, 1),
                    "turned_deg": round(math.degrees(ax.angle(n)), 1)})
    if rebuilt and me.has_custom_normals:  # the old corners' custom normals would keep the crushed shape's light
        try:
            cur = [Vector(cn.vector) for cn in me.corner_normals]
        except AttributeError:
            me.calc_normals_split()
            cur = [Vector(lp.normal) for lp in me.loops]
    bm.to_mesh(me)
    bm.free()
    me.update()
    if rebuilt and me.has_custom_normals:
        for lp in me.loops:
            if lp.vertex_index in rebuilt:
                cur[lp.index] = Vector(me.vertices[lp.vertex_index].normal)
        me.normals_split_custom_set([tuple(v) for v in cur])
    return {"buttons": out}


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


def strap_back_end(comp, mw) -> set:
    """art #199 r12 H: a strap island's back end row, as its boundary edges (sorted vertex pairs): the shortest
    boundary path between its two back corners (the boundary vertices with two edges, the two of the four furthest
    back). The ends are cut along the back panel's peaked edge and lie on it; their own stitching crossed the panel's
    stitched border (r12 G's doubled line)."""
    fs = {f.index for f in comp}
    rim = [e for f in comp for e in f.edges if sum(g.index in fs for g in e.link_faces) == 1]
    nb: dict = {}
    for e in rim:
        a, b = e.verts[0].index, e.verts[1].index
        nb.setdefault(a, set()).add(b)
        nb.setdefault(b, set()).add(a)
    vs = {v.index: v for f in comp for v in f.verts}
    corners = [i for i in nb if len(vs[i].link_edges) == 2]
    if len(corners) != 4:
        return set()
    a, b = sorted(corners, key=lambda i: (mw @ vs[i].co).y)[-2:]
    prev, todo = {a: None}, [a]
    while todo and b not in prev:
        nxt = []
        for i in todo:
            for j in nb[i]:
                if j not in prev:
                    prev[j] = i
                    nxt.append(j)
        todo = nxt
    if b not in prev:
        return set()
    out, i = set(), b
    while prev[i] is not None:
        out.add(tuple(sorted((i, prev[i]))))
        i = prev[i]
    return out


def band_restitch(gar, ti: int, st: dict, args) -> dict:
    """art #199 r12 AD (--band-stitch-ends; the director on ab11i: the band's lower stitch kinked into a V at the
    centre back): the stitching is drawn when the texture is baked, and the band changes after it: its halves (islands
    of their own until then) are welded at the slit, whose rims' last 1-2 cm flared 6-10 mm out, and pose_rest,
    band_smooth and band_level move it, so rows a fixed distance from the baked rim ran into a V on the final band,
    whatever was done to them at the bake (runs of the rims on to the seam, ac6-ac7; rows taken across at one height,
    ac9). After the band's last move its stitching is drawn again on its final shape: each band face's triangles are
    rasterised in UV over the band's texels (st["sel"], the bake's), giving each its final rest position; the rows lie
    a fixed height over the final band's lowest edge and under its highest at the texel's angle round the waist (its
    rims and creases, edge_samples, binned by 2 degrees: measured in 3D from the nearest edge they stepped 2-3 mm by the
    seam, ad3-ad5); the texels' colour and roughness are the unstitched ones (st) under the new coverage, written into
    the albedo and roughness images; the bake's margin texels round the islands take their nearest drawn texel's.
    Returns the texels drawn again and the stitch texels."""
    me = gar.data
    mw = gar.matrix_world
    n, texel = st["n"], st["texel"]
    sel = st["sel"]
    where = np.full(n * n, -1)
    where[sel] = np.arange(len(sel))
    fpos = np.zeros((len(sel), 3))
    fisl = np.full(len(sel), -1)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    uvl = bm.loops.layers.uv.active
    isl = islands(bm, ti)
    kinds = classify(isl, mw)
    bands = [c for c, k in zip(isl, kinds) if k == "band"]
    for b_i, comp in enumerate(bands):
        for f in comp:
            L = list(f.loops)
            for i in range(1, len(L) - 1):
                tri = (L[0], L[i], L[i + 1])
                uv = np.array([lp[uvl].uv[:] for lp in tri]) * n - 0.5
                P = np.array([(mw @ lp.vert.co)[:] for lp in tri])
                x0, y0 = np.floor(uv.min(0)).astype(int)
                x1, y1 = np.ceil(uv.max(0)).astype(int)
                if x1 - x0 > n // 8 or y1 - y0 > n // 8:  # a face spanning the atlas: left alone
                    continue
                gx, gy = np.meshgrid(np.arange(max(x0, 0), min(x1, n - 1) + 1),
                                     np.arange(max(y0, 0), min(y1, n - 1) + 1))
                gx, gy = gx.ravel(), gy.ravel()
                T = np.array([[uv[1, 0] - uv[0, 0], uv[2, 0] - uv[0, 0]], [uv[1, 1] - uv[0, 1], uv[2, 1] - uv[0, 1]]])
                if abs(np.linalg.det(T)) < 1e-12:
                    continue
                w12 = np.linalg.solve(T, np.stack([gx - uv[0, 0], gy - uv[0, 1]]))
                w0 = 1 - w12.sum(0)
                ins = (w0 >= -1e-4) & (w12[0] >= -1e-4) & (w12[1] >= -1e-4)
                j = where[gy[ins] * n + gx[ins]]
                ok = j >= 0
                bw = np.stack([w0[ins], w12[0][ins], w12[1][ins]], 1)[ok]
                fpos[j[ok]] = bw @ P
                fisl[j[ok]] = b_i
    lips = dict(kv.split("=") for kv in args.lip.split(",")[1:])
    lip = float(lips.get("band", args.lip.split(",")[0]))
    off, width, dash, gap = st["stitch"]
    pts = np.concatenate([edge_samples(bm, comp, mw, "band", args.crease, texel * 0.5, lip, args.min_crease)[0]
                          for comp in bands] or [np.zeros((0, 3))])
    cov = np.full(len(sel), -1.0)
    got = fisl >= 0
    if len(pts) and got.any():
        # the rows a fixed height over the band's lowest edge and under its highest at each angle round the waist:
        # measured in 3D from the nearest edge (ad3-ad5) they ran from the lower lip's inner rim on the flanks, 2-3 mm
        # higher and just under the outer cloth, and from the outer rim at the centre back, where band_smooth and
        # band_level had smoothed that lip away: a 2-3 mm step 2 cm either side of the seam
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        nb = 180
        th = np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx)
        b_ = np.clip(((th + math.pi) / (2 * math.pi) * nb).astype(int), 0, nb - 1)
        lo, hi = np.full(nb, np.nan), np.full(nb, np.nan)
        for k_ in range(nb):
            z_ = pts[b_ == k_, 2]
            if len(z_):
                lo[k_], hi[k_] = z_.min(), z_.max()
        ctr = (np.arange(nb) + 0.5) / nb * 2 * math.pi - math.pi
        ok = ~np.isnan(lo)
        cc = np.concatenate([ctr[ok] - 2 * math.pi, ctr[ok], ctr[ok] + 2 * math.pi])
        P = fpos[got]
        tt = np.arctan2(P[:, 1] - cy, P[:, 0] - cx)
        zl = np.interp(tt, cc, np.tile(lo[ok], 3))
        zh = np.interp(tt, cc, np.tile(hi[ok], 3))
        d = np.maximum(np.minimum(P[:, 2] - zl, zh - P[:, 2]), 0.0)
        rad = float(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy).mean())
        cov[got] = D.stitch(d, (tt + math.pi) * rad, [off], width, dash, gap, texel)
        # the bake's margins round the band's islands (texels no face covers, sampled across UV seams and by the mips)
        # take their nearest drawn texel's coverage, so no baked stitch is left there (ad6's orange ticks)
        free = np.flatnonzero(~got)
        if len(free):
            kd2 = KDTree(int(got.sum()))
            done = np.flatnonzero(got)
            for i_, t_ in enumerate(sel[done]):
                kd2.insert((float(t_ % n), float(t_ // n), 0.0), i_)
            kd2.balance()
            for t_ in free:
                _c, i_, dd = kd2.find((float(sel[t_] % n), float(sel[t_] // n), 0.0))
                if dd <= 12:
                    cov[t_] = cov[done[i_]]
    bm.free()
    got = cov >= 0
    alb, rgh = (bpy.data.images[x] for x in st["images"])
    c = cov[got][:, None]
    for img, val in ((alb, D.to_srgb(st["col"][got] * (1 - c) + st["thread"] * c)),
                     (rgh, np.repeat((st["rough"][got] * (1 - cov[got]) + st["rthread"] * cov[got])[:, None], 3, 1))):
        px = np.empty(n * n * 4, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        px[sel[got], :3] = val
        img.pixels.foreach_set(px.ravel())
        img.save()
    return {"texels": int(got.sum()), "of": int(len(sel)), "stitch_texels": int((cov[got] > 0.5).sum())}


def edge_samples(bm, comp, mw, kind: str, crease_deg: float, step: float, lip: float = 0.013,
                 min_crease: float = 0.0, skip: set = frozenset(), ends: list | None = None):
    """The stitch lines' source of one island: its boundary edges and its creases sharper than crease_deg within lip
    of the rim, as dense points with their arc lengths; a band's or a turn-up's only where they run round (not up); a
    crease chain shorter than min_crease m dropped (r4/f: a stitched hairpin at the back panel's bottom centre).
    ends (a list, r12 AC): filled with (sample index, outward unit tangent) for each open rim chain's two ends."""
    fs = {f.index for f in comp}
    rim = KDTree(sum(1 for f in comp for e in f.edges if sum(g.index in fs for g in e.link_faces) == 1) * 2 + 1)
    for f in comp:
        for e in f.edges:
            if sum(g.index in fs for g in e.link_faces) == 1:
                for v in e.verts:
                    rim.insert(mw @ v.co, v.index)
    rim.balance()
    sel, creased = [], set()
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
            if len(inner) == 2:
                creased.add(tuple(sorted(sel[-1])))
    sel = [x for x in set(tuple(sorted(x)) for x in sel) if x not in skip]
    rim_e = [x for x in sel if x not in creased]
    pts, arcs = [], []
    for ch in D.chains(rim_e) + [c for c in D.chains(sorted(creased)) if D.chain_length(
            np.array([(mw @ bm.verts[i].co)[:] for i in c])) >= min_crease]:
        q = np.array([(mw @ bm.verts[i].co)[:] for i in ch])
        s_pts, s_arc = D.sample_chain(q, step)
        if ends is not None and ch[0] != ch[-1] and len(s_pts) > 1:
            base = sum(len(x) for x in pts)
            for j, k in ((0, 1), (len(s_pts) - 1, len(s_pts) - 2)):
                t = s_pts[j] - s_pts[k]
                ln = float(np.linalg.norm(t))
                if ln > 0:
                    ends.append((base + j, t / ln))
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
    ap.add_argument("--wash", default="",
                    help="art #199 r12 R: amount,knee_z,knee_w,thigh_z,thigh_w,thigh_k: the legs' front fades toward "
                         "--light-denim by up to amount at the knees and thighs (clothes_denim_tex.wash_weight); empty: off")
    ap.add_argument("--light-denim", default="0.50,0.57,0.66", help="the turn-ups' inside: the denim's back (sRGB)")
    ap.add_argument("--weft-share", type=float, default=0.07,
                    help="the twill's weft show in the albedo (r4's 0.16 drew moire bands)")
    ap.add_argument("--front-lines", default="",
                    help="art #199 r12 N: stitched lines on the legs' front (the fly, the pockets' mouths): "
                         "'x:z/x:z/...;...' (m, world); '': none")
    ap.add_argument("--front-y", type=float, default=0.0, help="the legs' front: texels with y under this (m)")
    ap.add_argument("--panel-normal", default="",
                    help="art #199 r12 N: zlo,zhi,ymin,k: the back panel's corner normals turned k toward the "
                         "horizontal outward (panel_normals); '': off")
    ap.add_argument("--close-centre", default="",
                    help="art #199 r12 N: xmax,zlo,zhi (m): the trousers' centre seam's open pairs at the band welded "
                         "on x = 0 (close_centre); '': off")
    ap.add_argument("--retuck", type=float, default=0.0,
                    help="art #199 r12 AB: reach (m): after --zip-back the legs' top tucked under the band again "
                         "(tuck_legs with --tuck's depth and fade); 0: off")
    ap.add_argument("--undertuck", type=float, default=0.0,
                    help="art #199 r12 AF: reach (m): after --retuck (and --centre-relax), the legs' vertices at "
                         "or over their nearest band point's height pushed under the band from up to this distance "
                         "(tuck_legs above_only); needs --retuck and --tuck (skipped without them); 0: off")
    ap.add_argument("--edge-relax", default="",
                    help="art #199 r12 AB: xmin,xmax,rounds: after --back-fill, the back panel's flanks (xmin <= |x| < "
                         "xmax, 0.98-1.30 m) relaxed with their edges, heights kept (smooth_box); needs --back-fill; '': off")
    ap.add_argument("--band-smooth", default="",
                    help="art #199 r12 AB: xmax,rounds: with --retuck, --tuck and --zip-back, the band's centre back slit "
                         "welded (close_band_slit), then the band within xmax of x = 0 relaxed (smooth_box with its "
                         "edges, heights kept); '': off")
    ap.add_argument("--band-stitch-ends", action="store_true",
                    help="art #199 r12 AC-AD: the band's stitch rows cut square at its open edges' ends when baked, "
                         "and drawn again on the band's final shape after its last move (band_restitch)")
    ap.add_argument("--uv-repair", type=float, default=0.0,
                    help="art #199 r12 AD: factor: at the end, denim faces whose UV size per metre is over factor "
                         "times the median (or under 1/factor) take UVs mapped from a sane neighbour (uv_repair); "
                         "0: off")
    ap.add_argument("--side-overlap", default="",
                    help="art #199 r12 AD: reach,ext_bib,ext_side (m): after --side-join, the front bib's side rim within "
                         "reach of the side panel runs on ext_bib over it, the panel's front rim ext_side under the bib "
                         "(side_overlap); '': off")
    ap.add_argument("--back-lap", default="",
                    help="art #199 r12 AH: reach,under,over (m): after --side-overlap, the side panels' back rims under the "
                         "back panel by under, its side rims over them by over (back_lap); '': off")
    ap.add_argument("--side-join", type=float, default=0.0,
                    help="art #199 r12 AC: reach (m): after --pose-rest, the side panel's ends take the front bib's and "
                         "the back panel's weights within reach of them, so the plates do not sweep off them in "
                         "motion (side_join); 0: off")
    ap.add_argument("--top-subdiv", default="",
                    help="art #199 r12 AC: inner,t_max,x_min,nx_min,z_lo,z_hi: before --restripe, the top's faces seen "
                         "at a slant beside the bib and along the arms' inner side cut once, smooth (subdivide_top); "
                         "'': off")
    ap.add_argument("--restripe", action="store_true",
                    help="art #199 r12 AC: last before the save, the sleeves' stripes (v) made again from the final "
                         "stand (idle_stripes, arms only; needs --top-body and --pose-rest)")
    ap.add_argument("--centre-relax", default="",
                    help="art #199 r12 AD: xw,z0 (m): after --retuck, the centre back under the band: sideways faces "
                         "collapsed, the legs relaxed and laid on a smooth fitted surface, custom normals smoothed "
                         "(relax_centre); '': off")
    ap.add_argument("--band-level", default="",
                    help="art #199 r12 AC: xin,xout (m): after --band-smooth, the band's centre back laid on a smooth "
                         "curve fitted on its flanks (xin+0.015 <= |x| < xout), fully within xin (level_band); '': off")
    ap.add_argument("--zip-back", default="",
                    help="art #199 r12 O: xmax,zlo,zhi[,fill] (m): the centre back's V slit under the band (its sides not "
                         "mirrored) zipped shut onto its middle line and welded (zip_back); fill 1 (r12 AA): the two "
                         "sides also closed by a strip of triangles (fill_slit); '': off")
    ap.add_argument("--underlap", default="",
                    help="art #199 r12 AG: length,inset,near: the panels' lower edges by the band run on under it "
                         "(underlap; after the bake); empty: off")
    ap.add_argument("--underlap-kinds", default="bib_front,side,bib_back")
    ap.add_argument("--bib-seat", default="",
                    help="art #199 r12 AG: rise,clear,band_gap,reach,wmax[,ymax] (m; wmax 0-1): the bib's strip by the band's "
                         "upper rim seated clear in front of the shirt and on the band's weights (seat_bib; after the "
                         "bake, before --underlap); empty: off")
    ap.add_argument("--top-wall", default="",
                    help="art #199 r12 AG: off,zmin,zmax,maxgap (m): the waist's slots closed by a facing from the "
                         "panels' edges in to the shirt (top_wall; after the bake and --underlap); empty: off")
    ap.add_argument("--top-wall-kinds", default="band:up,bib_front,bib_back",
                    help="the islands whose boundary edges get the facing; 'k:up' only their upper edges")
    ap.add_argument("--bib-seat-kinds", default="bib_front", help="the islands seat_bib moves and reweights")
    ap.add_argument("--bib-seat-follow", default="pocket",
                    help="the islands that take their nearest seated vertex's move (seat_bib)")
    ap.add_argument("--top-smooth", default="",
                    help="art #199 r12 AG: x0,x1,ymin,z0,z1,rounds: the top's skin weights behind the armpits smoothed "
                         "(smooth_top_region) before --top-subdiv and --restripe; empty: off")
    ap.add_argument("--top-under-back", default="",
                    help="art #199 r12 AG: zmin,zmax,gap,skin,reach,per_clip,cap: --top-under's tuck on the top's "
                         "vertices from zmin to zmax (the back bib's corners and the straps' roots); empty: off")
    ap.add_argument("--top-under-back-clips", default="Idle,Walk,Jog_Fwd,Sprint_Fwd,Strafe_Right,Crouch_Fwd")
    ap.add_argument("--top-under", default="",
                    help="art #199 r12 AA: zmax,gap,skin,reach[,per_clip[,cap[,dive]]] (m): the tucked top's vertices under zmax "
                         "kept gap under the trousers' inside in per_clip frames of --top-under-clips (along the "
                         "skin's normal, never nearer the skin than skin, at most cap; the garment looked for within "
                         "reach; r12 AI: the ray from dive under the skin, a negative skin lets the top under it) (top_under); '': off")
    ap.add_argument("--top-under-clips", default="Idle,Walk,Jog_Fwd,Crouch_Idle",
                    help="art #199 r12 AA: the clips --top-under samples")
    ap.add_argument("--seat-buttons", default="",
                    help="art #199 r12 N: zmax,lift (m): the hardware islands under zmax (the band's side buttons) "
                         "turned onto the outermost denim's normal and set lift over it (seat_buttons)[,dia,height,dome (m): each "
                         "rebuilt there as a fresh round button of that size (r12 O)]; '': off")
    ap.add_argument("--pocket", default="",
                    help="art #199 r12 N: hem,twin,shade[,seat_lift[,rim_px]]: the patch pockets' hem row this far under "
                         "their top edge (m), a second stitch row this far inside the first (m), their rim this much "
                         "darker; r12 Y: the seat pockets' patch times seat_lift (a lighter wash), the rim's shade over "
                         "rim_px texels (2); '': off")
    ap.add_argument("--cuff-out-light", action="store_true",
                    help="art #199 r12 N: the turn-up's outside in --light-denim (the denim's back), then --cuff-light")
    ap.add_argument("--cuff-light", type=float, default=1.0,
                    help="the turn-ups' outside: a linear gain over the denim (r5: the concept's turn-ups read lighter "
                         "than the legs; 1: the one denim)")
    ap.add_argument("--cuff-colour", default="",
                    help="art #199 r12 W: R,G,B sRGB: the turn-ups' outside in this denim (in place of --light-denim "
                         "under --cuff-out-light; the legs' wash keeps --light-denim); '': --light-denim")
    ap.add_argument("--cuff-mottle", default="",
                    help="art #199 r12 W: amp,scale: the turn-ups' outside faded unevenly, as the concept's washed "
                         "denim: x (1 + amp (noise - 0.5)) with a value noise of this lattice (m); '': off")
    ap.add_argument("--cuff-seam", default="",
                    help="art #199 r12 W: half: the legs' outseam carried onto the turn-ups' outside as two stitch "
                         "rows this far (m) each side of the outseam's line (the seam's inside, turned out); '': off")
    ap.add_argument("--panels", default="0.075,0.10,1.215,0.002,12",
                    help="the built bibs' smoothing: |x| from (weight 0), |x| full, z top (fades out above), "
                         "clearance off the top (m), rounds; empty: off")
    ap.add_argument("--pull-in", default="",
                    help="r12 A4: the bib and the back panel pulled in to the spec's standoff off the body after "
                         "--top-body: 'on' or key=value,... over clothes_stiff_geom.PULL_IN; empty: off")
    ap.add_argument("--tuck", default="0.002,0.006",
                    help="the legs under the band: depth inside it, the fade under its lower edge (m); empty: off")
    ap.add_argument("--follow-kinds", default="bib_front,bib_back",
                    help="art #199 r12 AG: the garment's island kinds whose top underneath takes their weights "
                         "(--follow), a comma list of kind or kind:depth (m, else --follow's); the band always")
    ap.add_argument("--follow", default="0.015,0.02",
                    help="the top under the bibs and the band takes their weights: the ramp in from the rim, the "
                         "depth under the panel (m), optionally how far the followed top sinks inward (m); empty: off")
    ap.add_argument("--patch-lift", type=float, default=0.0,
                    help="the back's patch kept this far (m) outside the back panel; 0: off")
    ap.add_argument("--back-fill", default="",
                    help="r12 AB: the garment's back moved out to the concept's side line: 'z:d,...;yc;power' (m; "
                         "clothes_stiff_geom.back_fill_dy); empty: off")
    ap.add_argument("--stiff", default="",
                    help="the stiff parts' weight sets (clothes_stiff_geom.parse_config); empty: the body's weights")
    ap.add_argument("--pose-rest", default="",
                    help="r7: a clip (Idle): the re-weighted vertices' rest re-solved so that in its first frame they "
                         "land where the body's weights put them (pose_rest); empty: off")
    ap.add_argument("--weld-top", type=float, default=0.0,
                    help="r8: the top's split seam vertices closer than this (m) welded (weld_seams); 0: off")
    ap.add_argument("--weld-gap", type=float, default=0.0,
                    help="r8: with --weld-top, the top's seams open at rest up to this wide (m) closed too; 0: off")
    ap.add_argument("--top-clear", default="",
                    help="r8: radius,extra (m): the top pushed out where the body pokes through it at rest "
                         "(clear_pokes); empty: off")
    ap.add_argument("--polish", default="",
                    help="r9: bridge,top_rounds,hip_rounds,hip_z0,hip_z1 (m): the top's open seams bridged up to "
                         "bridge wide, the top's folds (|x| over 0.06 m) and the legs' folds between the hips' z "
                         "flattened, smooth normals on the top and the hips (polish); empty: off")
    ap.add_argument("--top-body", default="",
                    help="r11: the undressed character's .blend: the striped top rebuilt as a welded offset of its "
                         "body's faces (body_top), the body's faces under it removed")
    ap.add_argument("--top-body-cfg", default="", help="r11: body_top's settings, key=value,... (BODY_TOP)")
    ap.add_argument("--top-flip", default="",
                    help="r10, with --polish: z0,z1,xmax (m): the top's faces wound against the skin under them "
                         "turned over within z0..z1 and |x| < xmax (flip_inverted); empty: off")
    ap.add_argument("--unfold-posed", default="",
                    help="r12 A6, in --polish: top_deg,top_rounds,legs_deg,legs_rounds[,top_zmax (1.32)]: folds smoothed in --pose-rest's "
                         "clip (default Idle), the top's armpits and sides, the legs within --polish's z range "
                         "(unfold_posed); empty: off")
    ap.add_argument("--drop-normal", default="",
                    help="r12 A6: materials whose normal maps go (drop_normal_maps), comma separated; empty: none")
    ap.add_argument("--steel", default="",
                    help="r12 A6: the hardware's sRGB r,g,b,metallic,roughness (steel); empty: as the dress step left it")
    ap.add_argument("--hide-under", default="",
                    help="r10: reach,erode,min_hits,frames_per_clip: the body's faces under the top at "
                         "--hide-bones removed where covered at rest and in --hide-clips (hide_under); empty: off")
    ap.add_argument("--hide-clips", default="Walk,Jog_Fwd,Strafe_Right,Crouch_Fwd,Sprint_Fwd,Jump_Land")
    ap.add_argument("--hide-covers", default="top,garment",
                    help="r12 A7: what counts as covering the skin for --hide-under: top, garment (the dungarees)")
    ap.add_argument("--hide-bones", default="Shoulder,UpperArm,UpperChest,Chest",
                    help="a body vertex is in hide_under's zone when its strongest weight's bone ends with one")
    ap.add_argument("--lip", default="0.013,bib_back=0.03",
                    help="a crease counts as a stitched edge within this of the rim (m), per part with part=m")
    ap.add_argument("--no-strap-end-stitch", action="store_true",
                    help="art #199 r12 H: no stitching across the straps' back ends (cut along the back panel's "
                         "peaked edge, they lie on its stitched border)")
    ap.add_argument("--min-crease", type=float, default=0.05, help="a stitched crease chain at least this long (m)")
    ap.add_argument("--max-tilt", type=float, default=50.0,
                    help="the normal map's steepest tilt (deg); the built panels' texels flat (r5: white shards)")
    ap.add_argument("--pitch", type=float, default=0.003, help="the twill's line spacing along TWILL_DIR (m)")
    ap.add_argument("--twill-texels", type=int, default=0,
                    help="art #199 r12 AG: the legs' twill in the texture's grid, one line per this many texels of i + j "
                         "(clothes_denim_tex.twill_grid), the panels' on the unrolled body (twill_wrap, --pitch); "
                         "0: both in space")
    ap.add_argument("--twill-limit", default="",
                    help="art #199 r12 AC: full,none (periods per texel): the twill's swing per texel only as far as "
                         "the texel can hold it (clothes_denim_tex.twill_reach), so the albedo and roughness hold no "
                         "beat rings; '': off")
    ap.add_argument("--stitch-colour", default="0.78,0.48,0.22")
    ap.add_argument("--stitch", default="0.0045,0.0014,0.0032,0.0018",
                    help="the edges' stitching: offset from the edge, width, dash, gap (m)")
    ap.add_argument("--outseam", default="-0.004,0.0014",
                    help="the legs' outseam row: offset around the leg (m, -: toward the front), width (m)")
    ap.add_argument("--crease", type=float, default=45.0, help="an island's fold this sharp (deg) is an edge too")
    ap.add_argument("--rough", default="0.88,0.02,0.72", help="the denim's roughness, its twill swing, the thread's")
    ap.add_argument("--normal", default="legs=1,cuff_out=0.6,cuff_in=0.6",
                    help="the Meshy normal map's strength per part (the rest flat)")
    ap.add_argument("--hips", default="0.87,0.94,0.005,16",
                    help="the hips' smoothing: z from (weight 0), z full, clearance off the body (m), rounds; empty: off")
    ap.add_argument("--button", default="0.011,0.0145,0.018",
                    help="hardware islands spanning from..to (m) scaled to this diameter (m)[,the band's side buttons' (under "
                         "1.10 m)]; empty: off")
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
    if kinds.count("side") not in (0, 2):  # the dress stage's --side-close builds one per flank, or none
        raise SystemExit(f"denim: {kinds.count('side')} 'side' islands, expected 0 or 2 (clothes_stiff_geom.island_part)")
    legs = [f.index for f in isl[0]]
    bm.free()
    if args.top_body:
        body_top(args, rep, body, gar, arm)
    top0 = bpy.data.objects.get("top")
    if args.weld_top > 0 and top0 is not None:
        rep["weld_top"] = weld_seams(top0, args.weld_top, gap=args.weld_gap)
        say("weld top", rep["weld_top"])
    if args.top_clear and top0 is not None:
        rad, extra = floats(args.top_clear)
        rep["top_clear"] = clear_pokes(top0, body, rad, extra)
        say("top clear", rep["top_clear"])
    if args.hips:
        z0, z1, clear, rounds = floats(args.hips)
        rep["hips"] = smooth_hips(gar, body, legs, (z0, z1), clear, int(rounds))
        say("hips", rep["hips"])
    if args.button and hw:
        a, b, to, *band = floats(args.button)
        rep["buttons"] = resize_buttons(gar, hw[0], (a, b), to, band[0] if band else None)
        say("buttons", rep["buttons"])
    if args.panels or args.tuck:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        isl = [[f.index for f in c] for c in islands(bm, ti)]  # indices: the faces die with the bmesh
        bm.free()
        if args.tuck:
            dep, bel = floats(args.tuck)
            bands = [fi for c, k in zip(isl, kinds) if k == "band" for fi in c]
            rep["tuck"] = tuck_legs(gar, isl[0], bands, dep, bel)
            say("tuck", rep["tuck"])
        if args.panels:
            xa, xb, zt, cl, rr = floats(args.panels)
            under = [o for o in (bpy.data.objects.get("top"),) if o is not None]
            comps = {f"{k}{i}": c for i, (c, k) in enumerate(zip(isl, kinds))
                     if k.startswith("bib")}
            rep["panels"] = smooth_panels(gar, comps, under, cl, int(rr), (xa, xb), zt)
            say("panels", rep["panels"])
    if args.pull_in:
        rep["pull_in"] = pull_in(gar, kinds, body, bpy.data.objects.get("top"),
                                 _cfg("" if args.pull_in == "on" else args.pull_in, S.PULL_IN))
        say("pull in", rep["pull_in"])
    if args.patch_lift > 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        isl = [[f.index for f in c] for c in islands(bm, ti)]
        bm.free()
        on = [fi for c, k in zip(isl, kinds) if k == "bib_back" for fi in c]
        up = [fi for c, k in zip(isl, kinds) if k == "patch" for fi in c]
        rep["patch_lift"] = lift_onto(gar, on, up, args.patch_lift)
        say("patch lift", rep["patch_lift"])
    if args.back_fill:
        rep["back_fill"] = back_fill(gar, args.back_fill)
        say("back fill", rep["back_fill"])
        if args.edge_relax:
            # art #199 r12 AB (the critic on ab10d: the back panel's edge stair-stepped beside the side panel): the
            # fill fades by the angle round her axis, fastest on the flanks, so neighbouring vertices of the panel's
            # side edge moved back by different amounts; its flanks relaxed along themselves, heights kept
            xmin, xmax, rounds = floats(args.edge_relax)
            bm = bmesh.new()
            bm.from_mesh(me)
            isl_f = islands(bm, ti)
            back_v = {v.index for c, kd in zip(isl_f, classify(isl_f, gar.matrix_world)) if kd == "bib_back"
                      for f in c for v in f.verts}
            bm.free()
            rep["edge_relax"] = smooth_box(gar, ti, xmax, (0.98, 1.30), int(rounds), only=back_v, edges=True,
                                           keep_z=True, xmin=xmin, fade=True, back=False)
            say("edge relax", rep["edge_relax"])
    before = {}
    if args.pose_rest:
        before = {o.name: weights_of(o) for o in (gar, bpy.data.objects.get("top")) if o is not None}
    if args.stiff:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        isl = [[f.index for f in c] for c in islands(bm, ti)]
        hwi = [[f.index for f in c] for h in hw for c in islands(bm, h)]
        bm.free()
        rep["stiff"] = stiff_weights(gar, isl, kinds, hwi, S.parse_config(args.stiff))
        say("stiff", rep["stiff"])
    top = bpy.data.objects.get("top")
    rep["influences_cut"] = {o.name: limit_influences(o) for o in (gar, top, bpy.data.objects.get("shoes")) if o}
    say("influences cut to 4", rep["influences_cut"])
    if args.follow and top is not None:
        bm = bmesh.new()
        bm.from_mesh(me)
        isl = [[f.index for f in c] for c in islands(bm, ti)]
        bm.free()
        ramp, depth, *sk = floats(args.follow)
        sink = sk[0] if sk else 0.0
        # art #199 r12 AG (--follow-kinds): the side panels too; under them the top kept the body's weights and came
        # out through them by up to 39 mm on the flanks in Jog (the white shards at the right strap's join)
        # (kind or kind:depth, the side panel's arc stands up to 5 cm off the top in the waist's hollow)
        rep["follow"] = {}
        for item in [x for x in args.follow_kinds.split(",") if x]:
            k, _, dk = item.partition(":")
            fs = [fi for c, kd in zip(isl, kinds) if kd == k for fi in c]
            if fs:
                rep["follow"][k] = follow_panels(top, gar, fs, ramp, float(dk) if dk else depth, sink)
        rep["follow"]["band"] = follow_panels(top, gar, [fi for c, k in zip(isl, kinds) if k == "band" for fi in c],
                                              ramp, depth)
        say("follow", rep["follow"])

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
    # art #199 r12 AC: the twill's swing only as far as each texel can hold it (ab11i's albedo held rings of beats)
    reach = D.twill_reach(pos.reshape(n, n, 3), valid.reshape(n, n), args.pitch, *floats(args.twill_limit))         if args.twill_limit else np.ones(n * n)
    # art #199 r12 AG: --twill-texels: the legs' twill in the texture's grid (clothes_denim_tex.twill_grid), whole by
    # construction, so twill_reach's fading has nothing to hold back there; the built panels' twill on the body's
    # unrolled cylinder at --pitch (twill_wrap: their islands lie at many turns in the map, so the grid's diagonal
    # patched the back panel, af18, and the space's planes drew rings on its curve, af19)
    tg = None
    if args.twill_texels:
        on_legs = part == PARTS.index("legs")
        # the side panels' twill runs through the flank (twill_wrap's `through`): their islands told afresh, as the
        # bake numbers them (the stage's first `kinds` named none of the baked islands "side", af35)
        bm = bmesh.new()
        bm.from_mesh(me)
        sides = [k for k, kd in enumerate(classify(islands(bm, ti), mw)) if kd == "side"]
        bm.free()
        rep["twill_through_islands"] = sides
        tg = np.where(on_legs, D.twill_grid(n, args.twill_texels), D.twill_wrap(pos, args.pitch, through=np.isin(isl_id, sides)))
        reach = np.where(on_legs, 1.0, reach)

    def tw(ix):
        return None if tg is None else tg[ix]
    rep["twill_reach"] = {"mean": round(float(reach[idx].mean()), 3),
                          "under_half": round(float((reach[idx] < 0.5).mean()), 3)}
    col = np.zeros((n * n, 3))
    col[idx] = D.denim(pos[idx], floats(args.denim), floats(args.weft), args.pitch, weft=args.weft_share,
                       reach=reach[idx], t=tw(idx))
    inn = idx[part[idx] == PARTS.index("cuff_in")]
    if len(inn):
        col[inn] = D.denim(pos[inn], floats(args.light_denim), floats(args.weft), args.pitch, weft=args.weft_share,
                           reach=reach[inn], t=tw(inn))
    cout = idx[part[idx] == PARTS.index("cuff_out")]
    if len(cout):
        if args.cuff_out_light:  # r12 N: the turn-up shows the denim's paler back, as the concept's
            col[cout] = D.denim(pos[cout], floats(args.cuff_colour or args.light_denim), floats(args.weft),
                                args.pitch, weft=args.weft_share, reach=reach[cout], t=tw(cout))
        col[cout] *= args.cuff_light
        if args.cuff_mottle:  # r12 W: the concept's turn-ups are a mottled, faded grey-blue
            amp, sc = floats(args.cuff_mottle)
            col[cout] *= (1 + amp * (D.value_noise(pos[cout], sc, 11) - 0.5))[:, None]
    off, width, dash, gap = floats(args.stitch)
    cov = np.zeros(n * n)
    pocket_cfg = floats(args.pocket) if args.pocket else []
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    isl = islands(bm, ti)
    lines = {}
    for k, (comp, kind) in enumerate(zip(isl, kinds)):
        if kind == "legs":
            continue
        lips = dict(kv.split("=") for kv in args.lip.split(",")[1:])
        ends = [] if kind == "band" and args.band_stitch_ends else None
        pts, arc = edge_samples(bm, comp, mw, kind, args.crease, texel * 0.5,
                                float(lips.get(kind, args.lip.split(",")[0])), args.min_crease,
                                strap_back_end(comp, mw) if kind == "strap" and args.no_strap_end_stitch else set(),
                                ends)
        cap = dict(ends or [])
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
            # art #199 r12 AC (the director on ab11i: the band's lower stitch kinked into a V at the centre back): past
            # an open chain's end (the band's halves end at the centre slit, welded after this bake) the texels'
            # nearest point was the end itself, so the stitch rows curled round it up into the band; cut them square
            if i in cap and float(np.dot(pos[t] - pts[i], cap[i])) > 0.25 * texel:
                d[j] = 1.0
        rows = [off]
        if kind in ("pocket", "seat_pocket") and pocket_cfg:
            # art #199 r12 N: a patch pocket as the concept's: twin topstitching round it, a hem row under its top
            # edge and a shade at its rim (the pocket's edge over the cloth), so it no longer reads as a flat slab
            rows.append(off + pocket_cfg[1])
            zt = max((mw @ v.co).z for f in comp for v in f.verts)
            dz = np.abs(pos[sel, 2] - (zt - pocket_cfg[0]))
            cov[sel] = np.maximum(cov[sel], D.stitch(dz, pos[sel, 0], [0.0], width, dash, gap, texel))
            rim_px = pocket_cfg[4] if len(pocket_cfg) > 4 else 2.0
            if kind == "seat_pocket" and len(pocket_cfg) > 3:
                # art #199 r12 Y: the seat's pockets read at game distance: their patch a lighter wash than the seat
                # (in the back's shade the seat went near black and the pockets with it), a wider rim shade
                col[sel] *= pocket_cfg[3]
            col[sel] *= (1 - pocket_cfg[2] * np.clip(1 - d / (texel * rim_px), 0, 1))[:, None]
        cov[sel] = np.maximum(cov[sel], D.stitch(d, s, rows, width, dash, gap, texel))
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
        if args.cuff_seam and len(cout):  # r12 W: the outseam's two rows on the turn-up's outside
            half = floats(args.cuff_seam)[0]
            cs = cout[np.sign(pos[cout, 0]) == sg]
            if len(cs):
                ac, _rc = D.around_leg(pos[cs], cen)
                cov[cs] = np.maximum(cov[cs], D.stitch(ac, pos[cs, 2], [seam_off - half, seam_off + half], seam_w,
                                                       dash, gap, texel))
                rep.setdefault("cuff_seam", {})["LR"[sg > 0]] = int((D.stitch(ac, pos[cs, 2], [seam_off - half,
                                                                    seam_off + half], seam_w, dash, gap, texel) > 0.5).sum())
        if args.wash:  # art #199 r12 R: the washed denim's soft fade at the knees and the thighs' front
            ww = D.wash_weight(a, _r, pos[ss, 2], pos[ss], floats(args.wash))
            lite = D.denim(pos[ss], floats(args.light_denim), floats(args.weft), args.pitch, weft=args.weft_share,
                           reach=reach[ss], t=tw(ss))
            col[ss] = col[ss] * (1 - ww)[:, None] + lite * ww[:, None]
            rep.setdefault("wash", {})["LR"[sg > 0]] = {"mean": round(float(ww.mean()), 4), "max": round(float(ww.max()), 4)}
    # art #199 r12 N: the front's fly and pocket mouths, stitched lines on the legs' front texels by their (x, z)
    fsel = lsel[pos[lsel, 1] < args.front_y]
    for ln in D.parse_lines(args.front_lines):
        xs, zs = [p[0] for p in ln], [p[1] for p in ln]
        m = fsel[(pos[fsel, 2] > min(zs) - 0.01) & (pos[fsel, 2] < max(zs) + 0.01)
                 & (pos[fsel, 0] > min(xs) - 0.01) & (pos[fsel, 0] < max(xs) + 0.01)]
        if len(m):
            d, s = D.polyline_dist(pos[m][:, [0, 2]], ln)
            cov[m] = np.maximum(cov[m], D.stitch(d, s, [0.0], width, dash, gap, texel))
            col[m] *= (1 - 0.3 * np.clip(1 - np.abs(d - 0.003) / (texel * 1.2), 0, 1))[:, None]
    thread = D.to_linear(floats(args.stitch_colour))
    band_sel = idx[np.isin(isl_id[idx], [k for k, kd in enumerate(kinds) if kd == "band"])]
    band_col = col[band_sel].copy()  # r12 AD: the band's unstitched colour for band_restitch
    col = col * (1 - cov[:, None]) + thread * cov[:, None]
    rbase, rswing, rthread = floats(args.rough)
    rough = np.full(n * n, rbase)
    rough[idx] = rbase + rswing * ((D.twill(pos[idx], args.pitch) if tg is None else tg[idx]) - 0.5) * reach[idx]
    restitch = {"sel": band_sel, "col": band_col, "rough": rough[band_sel].copy(), "n": n, "texel": texel,
                "stitch": (off, width, dash, gap), "thread": thread, "rthread": rthread,
                "images": (f"{args.name}_denim_albedo", f"{args.name}_denim_roughness")}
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
    nrm_px, rep["normal_fix"] = D.tame_normals(nrm_px.reshape(-1, 3), valid, np.array(
        [strength.get(PARTS[k], 0.0) if 0 <= k < len(PARTS) else 1.0 for k in part]) <= 0.0, args.max_tilt)
    nrm_px = nrm_px.reshape(n, n, 3)
    say("normal fix", rep["normal_fix"])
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
    if args.pose_rest:
        # last, after the UVs, the bake and the stitching: they read the rest's shape and creases (r7/a re-solved
        # before them and stitched the hinge's folds at the back panel's foot)
        rep["pose_rest"] = pose_rest(arm, before, args.pose_rest)
        say("pose rest", rep["pose_rest"])
    if args.side_join:
        rep["side_join"] = side_join(gar, ti, args.side_join)
        say("side join", rep["side_join"])
    if args.side_overlap:
        reach, ext_bib, ext_side = floats(args.side_overlap)
        rep["side_overlap"] = side_overlap(gar, ti, reach, ext_bib, ext_side)
        say("side overlap", rep["side_overlap"])
    if args.back_lap:
        reach, under, over = floats(args.back_lap)
        rep["back_lap"] = back_lap(gar, ti, reach, under, over)
        say("back lap", rep["back_lap"])
    if args.polish:
        polish(args, rep, gar, body, ti, arm)
    if args.panel_normal:
        zlo, zhi, ymin, kk = floats(args.panel_normal)
        rep["panel_normal"] = panel_normals(gar, ti, (zlo, zhi), ymin, kk)
        say("panel normal", rep["panel_normal"])
    if args.close_centre:
        xm, zlo, zhi = floats(args.close_centre)
        rep["close_centre"] = close_centre(gar, ti, xm, (zlo, zhi))
        say("close centre", rep["close_centre"])
    if args.zip_back:
        xm, zlo, zhi, *fl = floats(args.zip_back)
        rep["zip_back"] = zip_back(gar, ti, xm, (zlo, zhi), fill=bool(fl and fl[0]))
        say("zip back", rep["zip_back"])
    if args.retuck and args.tuck:
        # art #199 r12 AB: close_centre and zip_back move the slit's sides onto their middle line after the tuck, and at
        # the centre back the legs' top then stood 4-8 mm out behind the band (the critic's crease at the back
        # waistband's centre): the tuck again, with a longer reach
        dep, bel = floats(args.tuck)
        if args.zip_back:
            xm, zlo, zhi, *_fl = floats(args.zip_back)
            bm = bmesh.new()
            bm.from_mesh(me)
            isl_f = islands(bm, ti)
            legs_v = {v.index for f in isl_f[0] for v in f.verts}
            band_v = {v.index for c, kd in zip(isl_f, classify(isl_f, gar.matrix_world)) if kd == "band"
                      for f in c for v in f.verts}
            bm.free()
            rep["slit_smooth"] = smooth_box(gar, ti, 2 * xm, (zlo - 0.01, zhi), 10, only=legs_v)
            say("slit smooth", rep["slit_smooth"])
            if args.band_smooth:
                # art #199 r12 AB: --band-bridge and --close-centre weld the band's halves on x = 0, but their last
                # columns end within 1 mm of it, walls facing +-x either side: a pleat down the band's centre back
                bx, brounds = floats(args.band_smooth)
                rep["band_slit"] = close_band_slit(gar, ti, band_v)
                say("band slit", rep["band_slit"])
                bm = bmesh.new()
                bm.from_mesh(me)
                isl_f = islands(bm, ti)
                band_v = {v.index for c, kd in zip(isl_f, classify(isl_f, gar.matrix_world)) if kd == "band"
                          for f in c for v in f.verts}
                bm.free()
                rep["band_smooth"] = smooth_box(gar, ti, bx, (zlo - 0.02, zhi + 0.08), int(brounds),
                                                only=band_v, edges=True, keep_z=True, fade=True)
                say("band smooth", rep["band_smooth"])
                if args.band_level:
                    xin, xout = floats(args.band_level)
                    rep["band_level"] = level_band(gar, band_v, xin, xout)
                    say("band level", rep["band_level"])
                    if me.has_custom_normals:
                        # r12 AD (ac5's close-up: light and dark upright strips across the band's centre back): the
                        # smoothed and levelled band kept its old corners' custom normals; they are made smooth again
                        mw_ = gar.matrix_world
                        rep["band_level"]["normal_corners"] = smooth_normals(
                            gar, lambda poly: all(v in band_v for v in poly.vertices)
                            and (mw_ @ poly.center).y > 0 and abs((mw_ @ poly.center).x) < xout + 0.01)
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        isl = [[f.index for f in c] for c in islands(bm, ti)]
        kinds = classify([[bm.faces[i] for i in c] for c in isl], gar.matrix_world)
        bm.free()
        bands = [fi for c, k in zip(isl, kinds) if k == "band" for fi in c]
        rep["retuck"] = tuck_legs(gar, isl[0], bands, dep, bel, reach=args.retuck, local=True)
        say("retuck", rep["retuck"])
        if args.centre_relax:
            xw, z0 = floats(args.centre_relax)
            rep["centre_relax"] = relax_centre(gar, ti, xw, z0, dep)
            say("centre relax", rep["centre_relax"])
        if args.undertuck:
            # art #199 r12 AF: on body version 8 the dress stage's cut kept one 30 mm2 face of the Meshy trousers' top
            # at the centre back (5 sides, 1.6-2.2 cm up from the band's foot); the back fill carried it 4-5 cm out
            # behind the band, past the retuck's 15 mm reach, and it drew a wedge through the band. The legs'
            # vertices the band covers (at or over their nearest band point) go under it from any distance up to
            # this reach (the islands again: the centre relax collapses edges)
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.faces.ensure_lookup_table()
            isl = [[f.index for f in c] for c in islands(bm, ti)]
            kinds = classify([[bm.faces[i] for i in c] for c in isl], gar.matrix_world)
            bm.free()
            bands = [fi for c, k in zip(isl, kinds) if k == "band" for fi in c]
            rep["undertuck"] = tuck_legs(gar, isl[0], bands, dep, bel, reach=args.undertuck, local=True,
                                         above_only=True)
            say("undertuck", rep["undertuck"])
    elif args.undertuck:
        say("undertuck skipped: it runs after --retuck and needs --retuck and --tuck")
        rep["undertuck"] = {"skipped": "needs --retuck and --tuck"}
    if args.top_under:
        zmax, gap, skin, reach, *more = floats(args.top_under)
        rep["top_under"] = top_under(bpy.data.objects.get("top"), gar, body, arm, ti, zmax, gap, skin, reach,
                                     [c for c in args.top_under_clips.split(",") if c], int(more[0]) if more else 4,
                                     more[1] if len(more) > 1 else 0.006, dive=more[2] if len(more) > 2 else 0.0)
        say("top under", rep["top_under"])
    if args.top_under_back:
        zmin, zmax, gap, skin, reach, per_clip, cap = floats(args.top_under_back)
        rep["top_under_back"] = top_under(bpy.data.objects.get("top"), gar, body, arm, ti, zmax, gap, skin, reach,
                                          [c for c in args.top_under_back_clips.split(",") if c], int(per_clip), cap,
                                          zmin=zmin)
        say("top under back", rep["top_under_back"])
    if args.seat_buttons:
        zmax, lift, *size = floats(args.seat_buttons)
        rep["seat_buttons"] = seat_buttons(gar, hw[0], ti, zmax, lift, size=tuple(size) if size else None)
        say("seat buttons", rep["seat_buttons"])
    if args.hide_under:
        reach, erode, hits, per_clip = floats(args.hide_under)
        # r12 A7: the straps over the shoulders counted as covers too, and the skin beside a strap's lifted edge went
        # (shoulder_L's dark flag: the hole's far side, the nape's inside, seen past the strap): --hide-covers top
        covers = [o for o in (bpy.data.objects.get("top"), gar) if o is not None
                  and (o.name if o is not gar else "garment") in args.hide_covers.split(",")]
        rep["hide_under"] = hide_under(body, covers, arm, [c for c in args.hide_clips.split(",") if c],
                                       int(per_clip), reach, int(erode), int(hits),
                                       tuple(b for b in args.hide_bones.split(",") if b))
        say("hide under", {k: v for k, v in rep["hide_under"].items() if k != "lost_per_pose"})
    if args.drop_normal:
        rep["drop_normal"] = drop_normal_maps([m for m in args.drop_normal.split(",") if m])
        say("drop normal", rep["drop_normal"])
    if args.steel:
        rep["steel"] = steel(args.steel)
        say("steel", rep["steel"])
    if args.uv_repair:
        rep["uv_repair"] = uv_repair(gar, ti, args.uv_repair)
        say("uv repair", rep["uv_repair"])
    if args.band_stitch_ends:
        rep["band_restitch"] = band_restitch(gar, ti, restitch, args)
        say("band restitch", rep["band_restitch"])
    if (args.top_subdiv or args.restripe) and (bpy.data.objects.get("top") is None or not args.pose_rest):
        say("top subdiv / restripe skipped: they need the top and --pose-rest")
    if args.bib_seat and bpy.data.objects.get("top") is not None:
        rise, clear, band_gap, reach, wmax, *ym = floats(args.bib_seat)
        rep["bib_seat"] = seat_bib(gar, bpy.data.objects["top"], ti,
                                   tuple(k for k in args.bib_seat_kinds.split(",") if k),
                                   tuple(k for k in args.bib_seat_follow.split(",") if k),
                                   rise, clear, band_gap, reach, wmax, ym[0] if ym else math.inf)
        say("bib seat", rep["bib_seat"])
    nv_before = len(gar.data.vertices)
    if args.underlap:
        length, inset, near = floats(args.underlap)
        rep["underlap"] = underlap(gar, ti, tuple(k for k in args.underlap_kinds.split(",") if k), length, inset, near)
        say("underlap", rep["underlap"])
    if args.top_wall and bpy.data.objects.get("top") is not None:
        off, zmin, zmax, maxgap = floats(args.top_wall)
        rep["top_wall"] = top_wall(gar, bpy.data.objects["top"], ti,
                                   tuple(k for k in args.top_wall_kinds.split(",") if k), off, zmin, zmax, maxgap,
                                   nv_before)
        say("top wall", rep["top_wall"])
    if args.top_smooth and bpy.data.objects.get("top") is not None:
        rep["top_smooth"] = smooth_top_region(bpy.data.objects["top"], tuple(floats(args.top_smooth)))
        say("top smooth", rep["top_smooth"])
    if args.top_subdiv and bpy.data.objects.get("top") is not None and args.pose_rest:
        rep["top_subdiv"] = subdivide_top(bpy.data.objects["top"], arm, args.pose_rest, tuple(floats(args.top_subdiv)))
        say("top subdiv", rep["top_subdiv"])
    if args.restripe and bpy.data.objects.get("top") is not None and args.pose_rest:
        # art #199 r12 AC (the director on ab11i: the sleeves' stripes stair-stepped beside the bib and the back): the
        # sleeves' v is the arc along the arm in the stand, set in body_top, but the steps after it (the follow, the
        # poke clearing, the polish, top_under) moved the sleeve's vertices 2-7 mm along the arm, unevenly, so each
        # vertex kept a stripe phase of a place it had left; the sleeves' v made again from the final stand
        pl = json.loads((Path(args.blend).parent / "dress.json").read_text(encoding="utf-8"))["planes"]
        c = _cfg(args.top_body_cfg, BODY_TOP)
        rep["restripe"] = idle_stripes(bpy.data.objects["top"], arm, args.pose_rest, (pl["seam_x"], pl["arm_z"]),
                                       c["per_m"], pl["neck"][1], pl["cuff_x"], torso=False)
        say("restripe", rep["restripe"])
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
