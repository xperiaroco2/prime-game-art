"""art#439 step K (route A): the suit's rigid parts from Meshy image-to-3D meshes, in headless Blender.

The scripted build (suit_build.py) still makes every part; with the spec's `[gate2.rigid] route = "meshy"` this
module then replaces the neck ring, the wrist rings, the knee pads, the boots and the belt with its buckle by the
Meshy meshes of batch 2026-12-12-suit-rigid-parts. Each mesh is:
- cleaned: doubles merged, small holes closed, normals out, smoothed (`smooth`), decimated to its `budget` triangles
  (symmetric in x where it straddles the body's middle);
- oriented by rules (suit_rigid_fit.orient) and fitted to the scripted part's box, so it sits on the spec's landmarks
  the scripted part was built on (ring at the neck base, cuffs over the glove join, pads on the knee, boots on the
  floor, belt between belt_bottom_z and belt_top_z); a boot's shaft is then sheared and scaled to the scripted shaft;
- coloured by zone: `suit_dark`, and `suit_glow` on the outer faces of the band `glow` (fractions of its height);
- skinned by the scripted part's weights, each vertex taking its nearest scripted vertex's (one bone, or a boot's
  Foot with its shaft's top blended to LowerLeg);
- the left part fitted, the right one its mirror.
The scripted objects stay in suit.blend renamed `<name>_scripted` and hidden; only the Meshy parts are exported.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suit_rigid_fit as RF  # noqa: E402

CM = 0.01
# part -> the scripted objects it replaces (the left one first for paired parts)
REPLACES = {"ring": ["neck_ring"], "cuff": ["wrist_ring_L", "wrist_ring_R"], "kneepad": ["knee_pad_L", "knee_pad_R"],
            "boot": ["boot"], "belt": ["belt", "buckle"]}


def import_mesh(path: Path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    V, F, n = [], [], 0
    for o in new:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        vs = np.array([(mw @ v.co)[:] for v in o.data.vertices])
        V.append(vs)
        F += [[i + n for i in p.vertices] for p in o.data.polygons]
        n += len(vs)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    return np.vstack(V), F


def clean(V, F, budget: int, smooth: int, sym: bool, voxel: float = 0.0):
    """Doubles merged, holes of up to 16 edges closed, normals out, `smooth` passes, decimated to `budget` tris.
    Step S: `voxel` (a share of the diagonal) voxel-remeshes it first (a multi-view Meshy part's welded skin)."""
    me = bpy.data.meshes.new("rigid_tmp")
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in F])
    bm = bmesh.new()
    bm.from_mesh(me)
    diag = float(np.linalg.norm(V.max(0) - V.min(0)))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=diag * 1e-4)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=16)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for _ in range(smooth):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("rigid_tmp", me)
    bpy.context.scene.collection.objects.link(ob)
    if voxel > 0:
        rm = ob.modifiers.new("vox", "REMESH")
        rm.mode, rm.voxel_size, rm.use_smooth_shade = "VOXEL", diag * voxel, True
        dg0 = bpy.context.evaluated_depsgraph_get()
        m0 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg0))
        ob.modifiers.clear()
        ob.data = m0
        bm = bmesh.new()
        bm.from_mesh(m0)
        for _ in range(smooth):
            bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(m0)
        bm.free()
    tris = len(ob.data.polygons)
    if tris > budget:
        mod = ob.modifiers.new("dec", "DECIMATE")
        mod.ratio = budget / tris
        mod.use_symmetry = sym
        mod.symmetry_axis = "X"
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    m2 = ev.to_mesh()
    V2 = np.array([v.co[:] for v in m2.vertices])
    F2 = [list(p.vertices) for p in m2.polygons]
    ev.to_mesh_clear()
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    return V2, F2


def obj_verts(o) -> np.ndarray:
    return np.array([v.co[:] for v in o.data.vertices]) / CM


def obj_rows(o) -> list[dict]:
    names = {g.index: g.name for g in o.vertex_groups}
    return [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in o.data.vertices]


def cut_below(V, F, z: float):
    """Step M: the part bisected at height z and everything above it removed (the cut left open)."""
    me = bpy.data.meshes.new("cut_tmp")
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in F])
    bm = bmesh.new()
    bm.from_mesh(me)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0.0, 0.0, z), plane_no=(0.0, 0.0, 1.0), clear_outer=True)
    bm.verts.ensure_lookup_table()
    W = np.array([v.co[:] for v in bm.verts])
    idx = {v: i for i, v in enumerate(bm.verts)}
    G = [[idx[v] for v in f.verts] for f in bm.faces]
    bm.free()
    bpy.data.meshes.remove(me)
    return W, G


def blend_rows(a: dict, b: dict, t: float) -> dict:
    out = {k: (1 - t) * a.get(k, 0.0) + t * b.get(k, 0.0) for k in set(a) | set(b)}
    s = sum(out.values()) or 1.0
    return {k: v / s for k, v in out.items() if v > 1e-4}


def boot_tubes(sides, cfg, tv, trows, objs, log):
    """Step M: per foot a scripted shaft tube round body A's lower leg and the suit's leg (RF.shaft_tube), skinned like
    the leg (each vertex the mean of body A's 4 nearest leg vertices' weights), blended over the ramp at its bottom to
    the foot part's weights (the scripted boot's nearest), so the flare and the overlap move with the foot.
    Returns [(verts, faces, rows, wall face count)], the report."""
    tb = cfg["tube"]
    zc, top = float(tb["cut_z"]), float(tb["top_z"])
    body = bpy.data.objects["bodyA"]
    BV, BR = obj_verts(body), obj_rows(body)
    TV = obj_verts(objs["trunk"])
    kdf = KDTree(len(tv))
    for i, p in enumerate(tv):
        kdf.insert(p, i)
    kdf.balance()
    out, rep = [], {}
    for Vs, _ in sides:
        sg = 1.0 if Vs[:, 0].mean() > 0 else -1.0
        bsel = np.where((sg * BV[:, 0] > 2.0) & (BV[:, 2] > zc - 3.0) & (BV[:, 2] < top + 2.0))[0]
        tsel = (sg * TV[:, 0] > 2.0) & (TV[:, 2] < top + 2.0)
        legs = [(BV[bsel], float(tb.get("clear_cm", 0.7)))]
        if tsel.any():
            legs.append((TV[tsel], float(tb.get("suit_clear_cm", 0.25))))
        V, F, nwall, c = RF.shaft_tube(legs, Vs, zc, top, overlap=float(tb.get("overlap_cm", 1.5)),
                                       ramp=float(tb.get("ramp_cm", 3.0)), cuff_h=float(tb.get("cuff_h_cm", 2.0)),
                                       cuff_proud=float(tb.get("cuff_proud_cm", 0.35)),
                                       lip_clear=float(tb.get("lip_clear_cm", 0.2)))
        kd = KDTree(len(bsel))
        for i, j in enumerate(bsel):
            kd.insert(BV[j], i)
        kd.balance()
        rows = []
        for p in V:
            near = kd.find_n(p, 4)
            leg = {}
            for _, i, _ in near:
                for k, w in BR[bsel[i]].items():
                    leg[k] = leg.get(k, 0.0) + w / len(near)
            if tb.get("leg_from_cut"):                          # step N: wholly the leg's from cut_z up
                ov = float(tb.get("overlap_cm", 1.5))
                t = float(RF.smoothstep((p[2] - (zc - ov)) / ov))
            else:
                t = float(RF.smoothstep((p[2] - zc) / float(tb.get("ramp_cm", 3.0))))
            rows.append(blend_rows(dict(trows[kdf.find(p)[1]]), leg, t) if t < 1.0 else blend_rows(leg, leg, 0.0))
        out.append((V, F, rows, nwall))
        rep["L" if sg > 0 else "R"] = {"axis": [round(x, 2) for x in c], "verts": len(V), "wall_faces": nwall,
                                       "r_top": [round(float(np.ptp(V[V[:, 2] > top - 0.6][:, k])) / 2, 2) for k in (0, 1)]}
        log(f"rigid boot tube {'L' if sg > 0 else 'R'}: {rep['L' if sg > 0 else 'R']}")
    return out, rep


def _evaluate(V, F, mods: list[dict]):
    """Step O: a temporary object through modifiers (each a dict: type plus settings), returned as (verts, faces)."""
    me = bpy.data.meshes.new("one_tmp")
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in F])
    ob = bpy.data.objects.new("one_tmp", me)
    bpy.context.scene.collection.objects.link(ob)
    for k, m in enumerate(mods):
        md = ob.modifiers.new(f"m{k}", m["type"])
        for a, v in m.items():
            if a != "type":
                setattr(md, a, v)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    m2 = ev.to_mesh()
    V2 = np.array([v.co[:] for v in m2.vertices])
    F2 = [list(p.vertices) for p in m2.polygons]
    ev.to_mesh_clear()
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    return V2, F2


def boot_one(Vf, F, cfg, tv, trows, objs, log):
    """Step O: one continuous boot per foot (the +x one; the caller mirrors it). The Meshy foot voxel-remeshed and
    Taubin-smoothed (its creases and the sole band under sole_z held), decimated to the budget, cut at cut_z; a
    scripted shaft grown out of the cut's opening (RF.boot_shaft) and joined to it by a strip (RF.zipper), the join
    smoothed. Weights: the scripted boot's nearest rows (Foot, Toes) below the blend band, body A's leg rows (the
    mean of its 4 nearest lower-leg vertices: LowerLeg) above it, smoothstep across it (a fabric suit's ankle).
    Returns (verts, faces, rows, the shaft wall's face range, the report)."""
    one, tb = cfg["one"], cfg["tube"]
    zc, top, bridge = float(one["cut_z"]), float(tb["top_z"]), float(one["bridge_cm"])
    rs = one.get("reshape")
    if rs:                                                      # step U: a thicker sole, a raised narrower toe
        Vf = RF.boot_reshape(Vf, F, float(rs["sole_from"]), float(rs["sole_to"]), float(rs.get("sole_proud_cm", 0.0)),
                             float(rs.get("toe_share", 0.35)), float(rs.get("toe_lift_cm", 0.0)),
                             float(rs.get("toe_narrow", 0.0)), float(rs.get("heel_share", 0.0)),
                             float(rs.get("heel_lift_cm", 0.0)), float(rs.get("arch_share", 0.25)),
                             float(rs.get("toe_straight", 0.0)))
    Vr, Fr = _evaluate(Vf, F, [{"type": "REMESH", "mode": "VOXEL", "voxel_size": float(one["voxel_cm"]),
                                "use_smooth_shade": True}, {"type": "TRIANGULATE"}])
    hold = RF.crease_hold(Vr, Fr, float(one["crease_deg"]))
    sole = float(one["sole_z"])
    hold = np.maximum(hold, RF.smoothstep((sole + 0.6 - Vr[:, 2]) / 0.6))   # the sole band kept crisp
    Vr = RF.taubin(Vr, Fr, int(one["passes"]), hold=hold)
    if rs and rs.get("welt"):                                   # step V: a crisp groove line round the sole's side
        wl = rs["welt"]
        Vr = RF.welt_groove(Vr, Fr, float(wl["z_share"]) * float(rs["sole_to"]), float(wl["depth_cm"]),
                            float(wl["h_cm"]))
    nr = len(Fr)
    Vr, Fr = _evaluate(Vr, Fr, [{"type": "DECIMATE", "ratio": min(1.0, int(one["budget"]) / nr)},
                                {"type": "TRIANGULATE"}])
    Vc, Fc = cut_below(Vr, Fr, zc)
    cnt: dict = {}
    for f in Fc:
        for a, b in zip(f, list(f[1:]) + [f[0]]):
            k = (min(a, b), max(a, b))
            cnt[k] = cnt.get(k, 0) + 1
    rim = sorted({i for k, m in cnt.items() if m == 1 for i in k if abs(Vc[i, 2] - zc) < 1e-3})
    body = bpy.data.objects["bodyA"]
    BV, BR = obj_verts(body), obj_rows(body)
    TV = obj_verts(objs["trunk"])
    bsel = np.where((BV[:, 0] > 2.0) & (BV[:, 2] > zc - 3.0) & (BV[:, 2] < top + 2.0))[0]
    tsel = (TV[:, 0] > 2.0) & (TV[:, 2] < top + 2.0)
    legs = [(BV[bsel], float(tb.get("clear_cm", 0.7))), (TV[tsel], float(tb.get("suit_clear_cm", 0.25)))]
    Vs, Fs, first, nwall, c, th = RF.boot_shaft(legs, Vc[rim], zc, top, bridge, lift=float(one.get("lift_cm", 0.5)),
                                                cuff_h=float(tb.get("cuff_h_cm", 2.0)),
                                                cuff_proud=float(tb.get("cuff_proud_cm", 0.35)),
                                                lip_clear=float(tb.get("lip_clear_cm", 0.2)),
                                                straight=bool(one.get("straight", False)),
                                                open_w=float(one.get("open_w", 0.0)),
                                                taper=float(one.get("taper_cm", 0.0)),
                                                top_clear=one.get("top_clear_cm"))
    ang = np.arctan2(Vc[rim, 1] - c[1], Vc[rim, 0] - c[0])
    o = np.argsort(ang)
    rim_s = [rim[i] for i in o]
    nv = len(Vc)
    V = np.vstack([Vc, Vs])
    zt = []
    for t in RF.zipper(ang[o], th):
        tri = [rim_s[i] if lp == 0 else nv + i for lp, i in t]
        p = V[tri]
        nrm = np.cross(p[1] - p[0], p[2] - p[0])
        out = p.mean(axis=0) - np.array([c[0], c[1], p[:, 2].mean()])
        zt.append(tri if float(np.dot(nrm, out)) >= 0 else tri[::-1])
    nfoot = len(Fc)
    Fall = [list(f) for f in Fc] + [[i + nv for i in f] for f in Fs] + zt
    # the join smoothed: the foot's top join_cm and the bridge rows (the shaft above them held)
    jh = np.ones(len(V))
    jz = V[:, 2]
    jw = float(one.get("join_cm", 2.0))
    jh[:nv] = 1.0 - RF.smoothstep((jz[:nv] - (zc - jw)) / (0.75 * jw))
    jh[nv:nv + first * len(th)] = 0.0
    V = RF.taubin(V, Fall, int(one.get("join_passes", 6)), hold=jh)
    wall = (nfoot + first * len(th), nfoot + (first * len(th)) + (nwall - first * len(th)))
    # weights
    kdf = KDTree(len(tv))
    for i, p in enumerate(tv):
        kdf.insert(p, i)
    kdf.balance()
    kd = KDTree(len(bsel))
    for i, j in enumerate(bsel):
        kd.insert(BV[j], i)
    kd.balance()
    b0, b1 = (float(x) for x in one["blend_z"])
    # step P: the front's own band (blend_front_z), so a bent ankle's compression spreads over a taller front; eased
    # in from the axis's y to front_cm in front of it (the boot faces -y)
    bf0, bf1 = (float(x) for x in one.get("blend_front_z", one["blend_z"]))
    fcm = float(one.get("front_cm", 4.0))
    rows = []
    for p in V:
        leg = {}
        near = kd.find_n(p, 4)
        for _, i, _ in near:
            for k, w in BR[bsel[i]].items():
                leg[k] = leg.get(k, 0.0) + w / len(near)
        u = float(RF.smoothstep((c[1] - p[1]) / fcm))
        lo_, hi_ = b0 + u * (bf0 - b0), b1 + u * (bf1 - b1)
        t = float(RF.smoothstep((p[2] - lo_) / (hi_ - lo_)))
        rows.append(blend_rows(dict(trows[kdf.find(p)[1]]), leg, t))
    tg = one.get("tongue")
    if tg:                                                      # step T: a tongue over the instep, rigid on LowerLeg
        Vt, Ft = RF.tongue(Vs[:nwall // len(th) * len(th) + len(th)], th, c, float(tg["z"][0]), float(tg["z"][1]),
                           float(tg.get("arc_deg", 80.0)), float(tg.get("proud_cm", 0.3)), float(tg.get("t_cm", 0.45)))
        Fall = Fall + [[i + len(V) for i in f] for f in Ft]
        V = np.vstack([V, Vt])
        top_row = rows[nv + nwall - 1]                          # the shaft's top: its LowerLeg bone
        bone = max((k for k in top_row if k.endswith("LowerLeg")), key=lambda k: top_row[k])
        rows += [{bone: 1.0}] * len(Vt)
    rep = {"remesh_tris": nr, "foot_tris": nfoot, "rim_points": len(rim), "shaft_rows": len(Vs) // len(th),
           "join_tris": len(zt), "axis": [round(x, 2) for x in c], "blend_z": [b0, b1], "blend_front_z": [bf0, bf1],
           "hold_share": round(float((hold >= 1.0).mean()), 3)}
    log("rigid boot one " + str(rep))
    return V, Fall, rows, wall, rep


def tie_leg_end(tr, Vb, rows, top: float, full_cm: float, ramp_cm: float) -> int:
    """Step P: the suit leg's end inside the boot rides with the shaft round it: each trunk vertex under top - full_cm
    takes its nearest boot vertex's weights, eased back to its own over ramp_cm above that (a fabric leg inside a
    boot follows the boot's ankle blend, so it never pokes out of the shaft at a bent ankle). Returns the vertices
    changed."""
    kd = KDTree(len(Vb))
    for i, q in enumerate(Vb):
        kd.insert(q, i)
    kd.balance()
    own = obj_rows(tr)
    TV = obj_verts(tr)
    z0 = top - full_cm
    new, n = [], 0
    for q, r in zip(TV, own):
        if abs(q[0]) < 2.0 or q[2] > z0 + ramp_cm:
            new.append(r)
            continue
        t = float(RF.smoothstep((q[2] - z0) / ramp_cm))
        new.append(blend_rows(dict(rows[kd.find(q)[1]]), r, t))
        n += 1
    for g in list(tr.vertex_groups):
        tr.vertex_groups.remove(g)
    vgs = {}
    for i, r in enumerate(new):
        for k, w in r.items():
            if w <= 1e-4:
                continue
            if k not in vgs:
                vgs[k] = tr.vertex_groups.new(name=k)
            vgs[k].add([i], w, "REPLACE")
    return n


def fit_ring(V, objs, cfg):
    """Step L: the ring's height to top_z - h_cm .. top_z and its opening drawn in to the necks: both heads' and body
    A's neck skin within its height (and the collar rising inside its lower half), gap_cm inside the opening's
    ellipse, its lower and upper halves each their own ellipse; the wall wall_cm out from it (RF.ring_remap)."""
    zt, h = float(cfg["top_z"]), float(cfg["h_cm"])
    zb, gap = zt - h, float(cfg.get("gap_cm", 0.5))
    N = np.vstack([obj_verts(bpy.data.objects[n]) for n in ("head_chameleon", "axolotl_head", "neck_skin")
                   if n in bpy.data.objects])
    N = N[(N[:, 2] >= zb) & (N[:, 2] <= zt + 0.3) & (np.abs(N[:, 0]) < float(cfg.get("neck_max_x", 9.0)))]
    T = obj_verts(objs["trunk"])
    col = T[T[:, 2] >= zb - 0.2]
    cy = float((N[:, 1].min() + N[:, 1].max()) / 2)
    low, up = N[N[:, 2] < zb + h / 2], N[N[:, 2] >= zb + h / 2]
    it = RF.ellipse_fit(up, cy, gap)
    if cfg.get("snug"):
        # step P: the ring hugs the neck: its opening upright at the necks' fit (the collar is tucked inside it,
        # tuck_collar, not fitted round), so its outer face is the opening + wall_cm, with no flare to the collar
        ib = np.maximum(RF.ellipse_fit(low, cy, gap), it) if len(low) >= 8 else np.array(it, float)
    else:
        ib = RF.ellipse_fit(np.vstack([low, col]) if len(col) else low, cy, gap)
    rep = {}
    if cfg.get("lathe"):                                       # step N: a scripted lathe ring on the same opening
        la = cfg["lathe"]
        W, F = RF.lathe_ring(cy, zb, zt, ib, it, float(cfg.get("wall_cm", 1.6)), float(la.get("r_top_cm", 0.7)),
                             float(la.get("r_in_cm", 0.3)), float(la.get("chamfer_cm", 0.2)), int(la.get("n", 96)),
                             round_in=float(la.get("round_in_cm", 0.0)))
        rep["lathe"] = {"outer": [round(float(x), 2) for x in np.maximum(ib, it) + float(cfg.get("wall_cm", 1.6))]}
    else:
        W = RF.ring_remap(V, cy, zb, zt, ib, it, float(cfg.get("wall_cm", 3.0)), bool(cfg.get("upright", False)))
        F = None
    return W, F, {**rep, "cy": round(cy, 2), "inner_bottom": [round(x, 2) for x in ib], "inner_top": [round(x, 2) for x in it],
               "collar_pts": int(len(col)), "z": [round(zb, 2), round(zt, 2)]}


def pad_material(dark, rgb, rough=None) -> str:
    """The knee pads' own dark grey, `suit_pad` (step R), made from suit_dark once."""
    pm = bpy.data.materials.get("suit_pad") or dark.copy()
    pm.name = "suit_pad"
    bs = pm.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*[float(c) for c in rgb], 1.0)
    if rough is not None:
        bs.inputs["Roughness"].default_value = float(rough)
    return "suit_pad"


def replace(objs: dict, info: dict, arm, mats, rigid: dict, raw: Path, make_obj, log, neck_weights=None) -> dict:
    """Swaps the scripted rigid parts in `objs` for the fitted Meshy parts; returns the report. Step P:
    `neck_weights` (suit_build's) re-applies the collar's neck rule under a snug ring's bottom."""
    tint, dark, glow = mats
    rep = {}
    for part, cfg in rigid["parts"].items():
        targets = [objs[n] for n in REPLACES[part]]
        # step S: a part from another batch (batch, under the raw root) and the scripted shapes off (mode = "meshy")
        V, F = import_mesh((raw.parent / cfg["batch"] if cfg.get("batch") else raw) / cfg["glb"])
        meshy = cfg.get("mode") == "meshy"
        tris_in = len(F)
        V = RF.orient(part, V, F)
        V, F = clean(V, F, int(cfg["budget"]), int(cfg.get("smooth", 0)), part in ("ring", "belt") or bool(cfg.get("sym")),
                     float(cfg.get("voxel", 0.0)))
        tv = np.vstack([obj_verts(t) for t in targets])
        trows = sum((obj_rows(t) for t in targets), [])
        if part in ("cuff", "kneepad"):
            tv1 = obj_verts(targets[0])
        elif part == "boot":
            tv1 = tv[tv[:, 0] > 0]                           # the boot at +x; the other is its mirror
        else:
            tv1 = tv
        lo, hi = tv1.min(0), tv1.max(0)
        Vf = RF.fit_box(V, lo, hi, cfg.get("scale", [1.0, 1.0, 1.0]), cfg.get("offset_cm", [0.0, 0.0, 0.0]))
        prep = {"tris_in": tris_in, "tris": len(F), "box_target": [round(float(x), 2) for x in (*lo, *hi)]}
        if part == "ring" and cfg.get("top_z") is not None:   # step L: its own opening, drawn in to the necks
            Vf, Fl, prep["opening"] = fit_ring(V, objs, {k: v for k, v in cfg.items() if not (meshy and k == "lathe")})
            if Fl is not None:
                F = Fl
            tilt = math.tan(math.radians(float(cfg.get("tilt_deg", 0.0))))
            drop = tilt * float(max(0.0, float(prep["opening"]["cy"]) - Vf[:, 1].min()))
            if cfg.get("snug"):                                # step P: the collar tucked inside the snug ring
                sn, op = cfg["snug"], prep["opening"]
                zb = float(op["z"][0]) - drop                  # step T: under the tilted ring's front
                tr = objs["trunk"]
                TV2, moved = RF.tuck_collar(obj_verts(tr), float(op["cy"]), zb, op["inner_bottom"],
                                         float(sn.get("margin_cm", 0.3)), float(sn.get("from_cm", 3.5)),
                                         float(sn.get("full_cm", 0.5)))
                for v_, p_ in zip(tr.data.vertices, TV2):
                    v_.co = (p_ * CM).tolist()
                tr.data.update()
                prep["tuck"] = {"moved": moved, "collar_top_z": round(float(TV2[:, 2].max()), 2)}
                if neck_weights is not None:
                    prep["tuck"]["neck_full"] = neck_weights(tr, zb - float(sn.get("neck_under_cm", 1.0)),
                                                             float(sn.get("neck_ramp_cm", 1.0)), up=False)
        if part == "boot" and cfg.get("one"):                   # step O: one continuous boot mesh per foot
            Vb, Fb, rows, wall, prep["one"] = boot_one(Vf, F, cfg, tv, trows, objs, log)
            nv, nf = len(Vb), len(Fb)
            Vb = np.vstack([Vb, Vb * np.array([-1.0, 1.0, 1.0])])
            Fb = Fb + [[i + nv for i in f[::-1]] for f in Fb]
            mrows = []
            for r_ in rows:                                     # the mirror's rows: Left <-> Right
                m_ = {}
                for k, w in r_.items():
                    k2 = k.replace("Left", "\0").replace("Right", "Left").replace("\0", "Right")
                    m_[k2] = m_.get(k2, 0.0) + w
                mrows.append(m_)
            for n in REPLACES[part]:
                objs[n].name = n + "_scripted"
                objs[n].hide_render = objs[n].hide_viewport = True
                objs[n].hide_set(True)
                del objs[n]
            o = make_obj("boot", Vb, Fb, arm, [dark, glow], face_mat=np.zeros(len(Fb), dtype=np.int32),
                         groups=rows + mrows, sharp=None)
            o["meshy"] = part
            o["tube_wall"] = [wall[0], wall[1], wall[0] + nf, wall[1] + nf]
            o["boot_one"] = True
            if cfg["one"].get("tie_leg"):                        # step P: the leg's end rides with the shaft
                tl = cfg["one"]["tie_leg"]
                prep["one"]["tied_leg_vertices"] = tie_leg_end(objs["trunk"], Vb, rows + mrows,
                                                               float(cfg["tube"]["top_z"]),
                                                               float(tl.get("full_cm", 1.0)),
                                                               float(tl.get("ramp_cm", 3.0)))
            objs["boot"] = o
            info["boot"] = {"verts": Vb, "faces": Fb}
            prep["bbox"] = [round(float(x), 2) for x in (*Vb.min(0), *Vb.max(0))]
            rep[part] = prep
            log(f"rigid boot (one mesh): {len(Fb)} faces, box {prep['bbox']}")
            continue
        if part == "boot" and cfg.get("tube"):                  # step M: the foot kept, its shaft cut away
            Vf, F = cut_below(Vf, F, float(cfg["tube"]["cut_z"]))
        elif part == "boot":
            shaft = cfg.get("shaft", {})
            Vf, prep["shaft"] = RF.fit_shaft(Vf, tv1, float(shaft.get("from", 0.35)), float(shaft.get("to", 0.75)),
                                             float(shaft.get("top", 0.85)), float(shaft.get("open_scale", 1.0)))
            if shaft.get("clear_cm") is not None:            # step L: the shaft's rows out to the shin + clearance
                leg = obj_verts(bpy.data.objects["bodyA"])
                leg = leg[(leg[:, 0] > 2.0) & (leg[:, 2] > float(shaft["leg_from_z"])) & (leg[:, 2] < lo[2] + (hi[2] - lo[2]) + 4)]
                Vf, prep["shaft"]["pushed_cm"] = RF.push_out(Vf, leg, float(shaft["leg_from_z"]), float(Vf[:, 2].max()) + 1,
                                                             float(shaft["clear_cm"]))
        axis = 0 if part == "cuff" else 2
        if cfg.get("band"):                                    # step L: one clean scripted glowing tube, no glow faces
            bd = cfg["band"]
            bv, bf = RF.band_loop(Vf, axis, float(bd.get("at", 0.5)), float(bd["tube_cm"]), float(bd.get("proud_cm", 0.0)),
                                  slab=bd.get("slab_cm"))
            F = F + [[i + len(Vf) for i in f] for f in bf]
            fm = np.concatenate([np.zeros(len(F) - len(bf), dtype=np.int32), np.ones(len(bf), dtype=np.int32)])
            Vf = np.vstack([Vf, bv])
        elif cfg.get("glow"):
            fm = RF.glow_faces(Vf, F, axis, cfg.get("glow"))
        else:
            fm = np.zeros(len(F), dtype=np.int32)
        if part == "belt" and cfg.get("buckle"):                # step L: a raised buckle block on the belt's front
            bk = cfg["buckle"]
            kv, kf = RF.buckle_box(Vf, float(bk["w_cm"]), float(bk["h_cm"]), float(bk["proud_cm"]),
                                   float(bk.get("inset_cm", 0.3)))
            F = F + [[i + len(Vf) for i in f] for f in kf]
            fm = np.concatenate([fm, np.zeros(len(kf), dtype=np.int32)])
            Vf = np.vstack([Vf, kv])
        prep["glow_faces"] = int(fm.sum())
        if part == "ring" and cfg.get("tilt_deg"):              # step T: tilted with the shoulders, its front lower
            cy_ = float(prep["opening"]["cy"])
            Vf = Vf.copy()
            Vf[:, 2] += tilt * np.minimum(Vf[:, 1] - cy_, 0.0)    # the back kept: the necks' fit holds there
            prep["tilt"] = {"deg": float(cfg["tilt_deg"]), "front_drop_cm": round(drop, 2)}
        sides = [(Vf, F)]
        if part in ("cuff", "kneepad", "boot"):
            Vm = Vf * np.array([-1.0, 1.0, 1.0])
            Fm = [f[::-1] for f in F]
            sides.append((Vm, Fm))
        split_n, pad_meta = None, None
        if part == "kneepad" and cfg.get("one"):                 # step X: one pad, a rigid dome and a skinned top
            on = cfg["one"]
            TV = obj_verts(objs["trunk"])
            zb_, zt_ = float(on["z_bot"]), float(on["z_top"])
            split_n, prep["one"] = [], {"outline": []}
            for k_, (Vs_, _) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (TV[:, 2] > zb_ - 4.0) & (TV[:, 2] < zt_ + 4.0)]
                Vp, Fp = RF.knee_one(leg, zb_, zt_, float(on["arc_deg"]), float(on["t"]), float(on.get("t_edge_cm", 0.3)),
                                     float(on.get("clear_cm", 0.3)), grooves=[float(x) for x in on.get("grooves", [])],
                                     groove_cm=float(on.get("groove_cm", 0.25)), groove_w_cm=float(on.get("groove_w_cm", 0.5)),
                                     n=int(on.get("n", 64)), m=int(on.get("m", 10)), p=float(on.get("p", 2.3)),
                                     turn_deg=float(on.get("turn_deg", 0.0)), z_max_cm=float(on.get("z_max_cm", 0.5)),
                                     dome_pow=float(on.get("dome_pow", 2.0)), smooth=int(on.get("smooth", 8)))
                sides[k_] = (Vp, Fp)
                split_n.append(0)                                # every vertex LowerLeg first; the top eased below
                prep["one"]["outline"].append([round(float(np.ptp(Vp[:, j])), 2) for j in range(3)])
            # the check: one piece (pad_upper_n 0), its "seam" zone the leg's front under the whole pad less 1.5 cm at
            # each end (red seen through the pad), the gap split at soft z[0] (the dome, the skinned top)
            pad_meta = {"seam": [zb_ + 2.5, zt_ - 2.5], "arc": float(on["arc_deg"]), "soft_z": float(on["soft_z"][0])}
            Vf, F = sides[0]
            fm = np.zeros(len(F), dtype=np.int32)
            if cfg.get("rgb"):
                prep["material"] = pad_material(dark, cfg["rgb"], cfg.get("rough"))
        elif part == "kneepad" and cfg.get("split"):               # step V: two rigid pieces, UpperLeg over LowerLeg
            sp = cfg["split"]
            TV = obj_verts(objs["trunk"])
            seam, ov = float(sp["seam_z"]), float(sp["overlap_cm"])
            zr = (seam - ov / 2 - float(sp["low"]["h"]) - 4.0, seam + ov / 2 + float(sp["top"]["h"]) + 4.0)
            split_n, prep["split"] = [], {"seam": None, "outline": []}
            for k_, (Vs_, _) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (TV[:, 2] > zr[0]) & (TV[:, 2] < zr[1])]
                Vp, Fp, nu, sz = RF.knee_split(leg, seam, ov, sp["low"], sp["top"], float(sp.get("clear_cm", 0.3)),
                                               t_edge=float(sp.get("t_edge_cm", 0.45)), p=float(sp.get("p", 2.3)),
                                               turn_deg=float(sp.get("turn_deg", 0.0)),
                                               z_max_cm=float(sp.get("z_max_cm", 1.0)),
                                               dome_pow=float(sp.get("dome_pow", 2.0)), smooth=int(sp.get("smooth", 8)))
                sides[k_] = (Vp, Fp)
                split_n.append(nu)
                prep["split"]["seam"] = [round(float(x), 2) for x in sz]
                prep["split"]["outline"].append([round(float(np.ptp(Vp[:, j])), 2) for j in range(3)])
            Vf, F = sides[0]
            fm = np.zeros(len(F), dtype=np.int32)
            pad_meta = {"seam": prep["split"]["seam"],
                        "arc": min(float(cfg["split"]["top"]["arc_deg"]), float(cfg["split"]["low"]["arc_deg"]))}
            if cfg.get("rgb"):
                prep["material"] = pad_material(dark, cfg["rgb"], cfg.get("rough"))
        elif part == "kneepad" and cfg.get("wrap") and not meshy:               # step R: a shell round the leg's axis, two segments
            wr = cfg["wrap"]
            TV = obj_verts(objs["trunk"])
            cz = float(wr["cz"])
            tot = float(wr["h_top_cm"]) + float(wr["gap_cm"]) + float(wr["h_low_cm"])
            for k_, (Vs_, _) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (np.abs(TV[:, 2] - cz) < tot / 2 + 4.0)]
                sides[k_] = RF.knee_wrap_pair(leg, cz, float(wr["h_top_cm"]), float(wr["h_low_cm"]), float(wr["gap_cm"]),
                                              float(wr["arc_deg"]), float(wr["t_cm"]), float(wr["t_edge_cm"]),
                                              float(wr.get("clear_cm", 0.4)), p=float(wr.get("p", 3.5)),
                                              turn_deg=float(wr.get("turn_deg", 0.0)),
                                              z_max_cm=float(wr.get("z_max_cm", 1.0)),
                                              dome_pow=float(wr.get("dome_pow", 4.0)), smooth=int(wr.get("smooth", 3)))
            Vf, F = sides[0]
            fm = np.zeros(len(F), dtype=np.int32)
            prep["wrap"] = {"outline": [round(float(np.ptp(Vf[:, k])), 2) for k in range(3)]}
            if wr.get("rgb"):                                   # step R: its own dark grey (not the black of suit_dark)
                prep["material"] = pad_material(dark, wr["rgb"], wr.get("rough"))
        elif part == "kneepad" and cfg.get("shield") and not meshy:           # step N: a scripted tall shield on each knee
            sh = cfg["shield"]
            TV = obj_verts(objs["trunk"])
            cz, hh = float(sh["cz"]), float(sh["h_cm"])
            for k_, (Vs_, _) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (np.abs(TV[:, 2] - cz) < hh / 2 + 4.0)]
                sides[k_] = RF.knee_shield(leg, cz, float(sh["w_cm"]), hh, float(sh["t_cm"]), float(sh["t_edge_cm"]),
                                           float(sh.get("clear_cm", 0.4)), float(sh.get("p", 2.6)),
                                           float(sh.get("ridge_at", 0.56)), float(sh.get("ridge_cm", 0.22)),
                                           float(sh.get("ridge_w_cm", 0.55)), front=bool(sh.get("front", False)),
                                           dx=float(sh.get("dx_cm", 0.0)), wrap=float(sh.get("wrap", 0.0)),
                                           rim=float(sh.get("rim_cm", 0.0)), rim_w=float(sh.get("rim_w", 0.12)),
                                           hug=sh.get("hug_cm"))
            Vf, F = sides[0]
            fm = np.zeros(len(F), dtype=np.int32)
            prep["shield"] = {"outline": [round(float(np.ptp(Vf[:, k])), 2) for k in range(3)]}
        elif part == "kneepad" and cfg.get("snug"):               # step T: each pad's back fitted onto its suit leg
            TV = obj_verts(objs["trunk"])
            sn = cfg["snug"]
            pz0, pz1 = min(s_[0][:, 2].min() for s_ in sides) - 2, max(s_[0][:, 2].max() for s_ in sides) + 2
            prep["snug"] = []
            for k_, (Vs_, Fs_) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (TV[:, 2] > pz0) & (TV[:, 2] < pz1)]
                Vp, mv, g = RF.snug_back(Vs_, Fs_, leg, float(sn["clear_cm"]), smooth=int(sn.get("smooth", 20)),
                                         dz=float(sn.get("dz_cm", 1.0)), dang=float(sn.get("dang_deg", 8.0)))
                sides[k_] = (Vp, Fs_)
                prep["snug"].append({"moved_cm": round(mv, 2), "back_gap_cm": round(g, 2)})
            if cfg.get("rgb"):
                prep["material"] = pad_material(dark, cfg["rgb"], cfg.get("rough"))
        elif part == "kneepad" and cfg.get("push"):               # step M: each pad bent forward off its own knee
            TV = obj_verts(objs["trunk"])
            pz0, pz1 = min(s_[0][:, 2].min() for s_ in sides) - 3, max(s_[0][:, 2].max() for s_ in sides) + 3
            moved = []
            for k_, (Vs_, Fs_) in enumerate(sides):
                sg = 1.0 if Vs_[:, 0].mean() > 0 else -1.0
                leg = TV[(sg * TV[:, 0] > 1.0) & (TV[:, 2] > pz0) & (TV[:, 2] < pz1)]
                pu = cfg["push"]
                Vp, mv = RF.push_field(Vs_, leg, float(pu["clear_cm"]), float(pu.get("rad_cm", 1.0)), F=Fs_,
                                       smooth=int(pu.get("smooth", 0)), bilinear=bool(pu.get("bilinear", False)))
                sides[k_] = (Vp, Fs_)
                moved.append(round(mv, 2))
            prep["pushed_cm"] = moved
            if cfg.get("rgb"):                                  # step S: the Meshy pad in the wrap's dark grey
                prep["material"] = pad_material(dark, cfg["rgb"], cfg.get("rough"))
        kd = KDTree(len(tv))
        for i, p in enumerate(tv):
            kd.insert(p, i)
        kd.balance()
        for n in REPLACES[part]:
            objs[n].name = n + "_scripted"
            objs[n].hide_render = objs[n].hide_viewport = True
            objs[n].hide_set(True)
            del objs[n]
        names = REPLACES[part] if part in ("cuff", "kneepad") else [REPLACES[part][0]] * len(sides)
        extra, walls = [], []
        if part == "boot" and cfg.get("tube"):
            extra, prep["tube"] = boot_tubes(sides, cfg, tv, trows, objs, log)
        if part == "boot":
            Vb = np.vstack([s[0] for s in sides])
            Fb = sides[0][1] + [[i + len(sides[0][0]) for i in f] for f in sides[1][1]]
            fm = np.concatenate([fm, fm])
            erows = []
            for Vt, Ft, rt, nw in extra:                        # step M: the tubes after both feet
                walls += [len(Fb), len(Fb) + nw]
                Fb = Fb + [[i + len(Vb) for i in f] for f in Ft]
                Vb = np.vstack([Vb, Vt])
                erows += rt
                fm = np.concatenate([fm, np.zeros(len(Ft), dtype=np.int32)])
            sides, names = [(Vb, Fb)], ["boot"]
        bt = cfg.get("blend_top") if part == "kneepad" else None
        if part == "kneepad" and cfg.get("one"):                 # step X: the top eased onto the suit leg's own rows
            bt = {"z": cfg["one"]["soft_z"], "max": 1.0}
        if bt:                                                  # step T: the pad's top eased onto the leg's own rows
            TV_, TR_ = obj_verts(objs["trunk"]), obj_rows(objs["trunk"])
            kdt = KDTree(len(TV_))
            for i, p in enumerate(TV_):
                kdt.insert(p, i)
            kdt.balance()
        for k_, ((Vs, Fs), n) in enumerate(zip(sides, names)):
            rows = [dict(trows[kd.find(p)[1]]) for p in Vs]
            if split_n is not None:                              # step V: each piece rigid on its own leg bone
                rows = RF.split_rows(rows, split_n[k_])
            if bt:
                z0, z1 = (float(x) for x in bt["z"])
                for i, p in enumerate(Vs):
                    t = float(RF.smoothstep((p[2] - z0) / (z1 - z0))) * float(bt.get("max", 1.0))
                    if t > 0:
                        leg_ = {}
                        for _, j, _ in kdt.find_n(p, 4):
                            for g_, w_ in TR_[j].items():
                                leg_[g_] = leg_.get(g_, 0.0) + w_ / 4
                        rows[i] = blend_rows(rows[i], leg_, t)
            if part == "boot" and extra:
                nfoot = len(Vs) - len(erows)
                rows = rows[:nfoot] + erows
            pmats = [bpy.data.materials["suit_pad"], glow] if prep.get("material") == "suit_pad" else [dark, glow]
            o = make_obj(n, Vs, Fs, arm, pmats, face_mat=fm, groups=rows, sharp=None)
            o["meshy"] = part
            if split_n is not None:                              # step V: the check's piece split and seam zone
                o["pad_upper_n"] = int(split_n[k_])
                o["pad_seam"] = pad_meta["seam"]
                o["pad_arc"] = pad_meta["arc"]
                if pad_meta.get("soft_z") is not None:
                    o["pad_soft_z"] = pad_meta["soft_z"]
            if walls:
                o["tube_wall"] = walls                         # [first, end) face ranges of the tubes' walls
            objs[n] = o
            info[n] = {"verts": Vs, "faces": Fs}
        prep["bbox"] = [round(float(x), 2) for x in (*Vf.min(0), *Vf.max(0))]
        rep[part] = prep
        log(f"rigid {part}: {tris_in} -> {len(F)} tris, glow {prep['glow_faces']} faces, box {prep['bbox']}")
    return rep
