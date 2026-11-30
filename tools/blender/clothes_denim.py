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


def tuck_legs(gar, legs, bands, depth, below, reach=0.008) -> dict:
    """The legs' vertices from `below` m under the band's lowest point up and within `reach` m of the band, pushed to
    `depth` m inside the band (along its nearest face's normal turned away from the trunk's axis; under the band's
    edge the push fades in over `below`)."""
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
        out_ = Vector((p.x, p.y, 0.0))
        if nor.dot(out_) < 0:  # the band's inner lip: its outside is away from the trunk's axis
            nor = -nor
        s = (p - loc).dot(nor)
        if s > -depth:
            ramp = min(1.0, (p.z - (zb - below)) / below)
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


STIFF_KIND = {"bib_front": "bib", "pocket": "bib", "bib_back": "back", "patch": "back", "band": "band",
              "legs": "legs", "strap": "strap"}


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
    keep, keep_pos = ad.action, arm.data.pose_position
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
    if n_gone:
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
    return {"zone_verts": sum(zone), "poses": len(poses), "covered": before, "after_fill": sum(cov),
            "faces_removed": n_gone, "tris_left": sum(len(p.vertices) - 2 for p in me.polygons),
            "lost_per_pose": lost_in}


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
        rep["polish_top_normals"] = smooth_normals(top, lambda p: True)
    bm = bmesh.new()
    bm.from_mesh(gar.data)
    legs = [f.index for f in islands(bm, ti)[0]]
    bm.free()
    rep["polish_hips"] = unfold(gar, body, lambda c: hz0 < c.z < hz1, int(hrounds), clear=0.003, faces_only=legs)
    say("polish hips", rep["polish_hips"])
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


def edge_samples(bm, comp, mw, kind: str, crease_deg: float, step: float, lip: float = 0.013,
                 min_crease: float = 0.0):
    """The stitch lines' source of one island: its boundary edges and its creases sharper than crease_deg within lip
    of the rim, as dense points with their arc lengths; a band's or a turn-up's only where they run round (not up); a
    crease chain shorter than min_crease m dropped (r4/f: a stitched hairpin at the back panel's bottom centre)."""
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
    sel = list(set(tuple(sorted(x)) for x in sel))
    rim_e = [x for x in sel if x not in creased]
    pts, arcs = [], []
    for ch in D.chains(rim_e) + [c for c in D.chains(sorted(creased)) if D.chain_length(
            np.array([(mw @ bm.verts[i].co)[:] for i in c])) >= min_crease]:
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
    ap.add_argument("--weft-share", type=float, default=0.07,
                    help="the twill's weft show in the albedo (r4's 0.16 drew moire bands)")
    ap.add_argument("--cuff-light", type=float, default=1.0,
                    help="the turn-ups' outside: a linear gain over the denim (r5: the concept's turn-ups read lighter "
                         "than the legs; 1: the one denim)")
    ap.add_argument("--panels", default="0.075,0.10,1.215,0.002,12",
                    help="the built bibs' smoothing: |x| from (weight 0), |x| full, z top (fades out above), "
                         "clearance off the top (m), rounds; empty: off")
    ap.add_argument("--tuck", default="0.002,0.006",
                    help="the legs under the band: depth inside it, the fade under its lower edge (m); empty: off")
    ap.add_argument("--follow", default="0.015,0.02",
                    help="the top under the bibs and the band takes their weights: the ramp in from the rim, the "
                         "depth under the panel (m), optionally how far the followed top sinks inward (m); empty: off")
    ap.add_argument("--patch-lift", type=float, default=0.0,
                    help="the back's patch kept this far (m) outside the back panel; 0: off")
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
    ap.add_argument("--top-flip", default="",
                    help="r10, with --polish: z0,z1,xmax (m): the top's faces wound against the skin under them "
                         "turned over within z0..z1 and |x| < xmax (flip_inverted); empty: off")
    ap.add_argument("--hide-under", default="",
                    help="r10: reach,erode,min_hits,frames_per_clip: the body's faces under the top at "
                         "--hide-bones removed where covered at rest and in --hide-clips (hide_under); empty: off")
    ap.add_argument("--hide-clips", default="Walk,Jog_Fwd,Strafe_Right,Crouch_Fwd,Sprint_Fwd,Jump_Land")
    ap.add_argument("--hide-bones", default="Shoulder,UpperArm,UpperChest,Chest",
                    help="a body vertex is in hide_under's zone when its strongest weight's bone ends with one")
    ap.add_argument("--lip", default="0.013,bib_back=0.03",
                    help="a crease counts as a stitched edge within this of the rim (m), per part with part=m")
    ap.add_argument("--min-crease", type=float, default=0.05, help="a stitched crease chain at least this long (m)")
    ap.add_argument("--max-tilt", type=float, default=50.0,
                    help="the normal map's steepest tilt (deg); the built panels' texels flat (r5: white shards)")
    ap.add_argument("--pitch", type=float, default=0.003, help="the twill's line spacing along TWILL_DIR (m)")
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
        a, b, to = floats(args.button)
        rep["buttons"] = resize_buttons(gar, hw[0], (a, b), to)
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
    if args.patch_lift > 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        isl = [[f.index for f in c] for c in islands(bm, ti)]
        bm.free()
        on = [fi for c, k in zip(isl, kinds) if k == "bib_back" for fi in c]
        up = [fi for c, k in zip(isl, kinds) if k == "patch" for fi in c]
        rep["patch_lift"] = lift_onto(gar, on, up, args.patch_lift)
        say("patch lift", rep["patch_lift"])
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
        rep["follow"] = {k: follow_panels(top, gar, c, ramp, depth, sink) for k, c in zip(kinds, isl)
                         if k in ("bib_front", "bib_back")}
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
    col = np.zeros((n * n, 3))
    col[idx] = D.denim(pos[idx], floats(args.denim), floats(args.weft), args.pitch, weft=args.weft_share)
    inn = idx[part[idx] == PARTS.index("cuff_in")]
    if len(inn):
        col[inn] = D.denim(pos[inn], floats(args.light_denim), floats(args.weft), args.pitch, weft=args.weft_share)
    cout = idx[part[idx] == PARTS.index("cuff_out")]
    if len(cout):
        col[cout] *= args.cuff_light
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
        lips = dict(kv.split("=") for kv in args.lip.split(",")[1:])
        pts, arc = edge_samples(bm, comp, mw, kind, args.crease, texel * 0.5,
                                float(lips.get(kind, args.lip.split(",")[0])), args.min_crease)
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
    if args.polish:
        polish(args, rep, gar, body, ti, arm)
    if args.hide_under:
        reach, erode, hits, per_clip = floats(args.hide_under)
        covers = [o for o in (bpy.data.objects.get("top"), gar) if o is not None]
        rep["hide_under"] = hide_under(body, covers, arm, [c for c in args.hide_clips.split(",") if c],
                                       int(per_clip), reach, int(erode), int(hits),
                                       tuple(b for b in args.hide_bones.split(",") if b))
        say("hide under", {k: v for k, v in rep["hide_under"].items() if k != "lost_per_pose"})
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
