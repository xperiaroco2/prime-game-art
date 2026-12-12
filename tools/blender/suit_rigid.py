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


def clean(V, F, budget: int, smooth: int, sym: bool):
    """Doubles merged, holes of up to 16 edges closed, normals out, `smooth` passes, decimated to `budget` tris."""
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
    tris = len(me.polygons)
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


def fit_ring(V, objs, cfg) -> tuple[np.ndarray, dict]:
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
    ib = RF.ellipse_fit(np.vstack([low, col]) if len(col) else low, cy, gap)
    it = RF.ellipse_fit(up, cy, gap)
    W = RF.ring_remap(V, cy, zb, zt, ib, it, float(cfg.get("wall_cm", 3.0)))
    return W, {"cy": round(cy, 2), "inner_bottom": [round(x, 2) for x in ib], "inner_top": [round(x, 2) for x in it],
               "collar_pts": int(len(col)), "z": [round(zb, 2), round(zt, 2)]}


def replace(objs: dict, info: dict, arm, mats, rigid: dict, raw: Path, make_obj, log) -> dict:
    """Swaps the scripted rigid parts in `objs` for the fitted Meshy parts; returns the report."""
    tint, dark, glow = mats
    rep = {}
    for part, cfg in rigid["parts"].items():
        targets = [objs[n] for n in REPLACES[part]]
        V, F = import_mesh(raw / cfg["glb"])
        tris_in = len(F)
        V = RF.orient(part, V, F)
        V, F = clean(V, F, int(cfg["budget"]), int(cfg.get("smooth", 0)), part in ("ring", "belt"))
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
            Vf, prep["opening"] = fit_ring(V, objs, cfg)
        if part == "boot":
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
            bv, bf = RF.band_loop(Vf, axis, float(bd.get("at", 0.5)), float(bd["tube_cm"]), float(bd.get("proud_cm", 0.0)))
            F = F + [[i + len(Vf) for i in f] for f in bf]
            fm = np.concatenate([np.zeros(len(F) - len(bf), dtype=np.int32), np.ones(len(bf), dtype=np.int32)])
            Vf = np.vstack([Vf, bv])
        elif cfg.get("glow"):
            fm = RF.glow_faces(Vf, F, axis, cfg.get("glow"))
        else:
            fm = np.zeros(len(F), dtype=np.int32)
        if part == "belt" and cfg.get("buckle"):                # step L: a raised buckle block on the belt's front
            bk = cfg["buckle"]
            kv, kf = RF.buckle_box(Vf, float(bk["w_cm"]), float(bk["h_cm"]), float(bk["proud_cm"]))
            F = F + [[i + len(Vf) for i in f] for f in kf]
            fm = np.concatenate([fm, np.zeros(len(kf), dtype=np.int32)])
            Vf = np.vstack([Vf, kv])
        prep["glow_faces"] = int(fm.sum())
        sides = [(Vf, F)]
        if part in ("cuff", "kneepad", "boot"):
            Vm = Vf * np.array([-1.0, 1.0, 1.0])
            Fm = [f[::-1] for f in F]
            sides.append((Vm, Fm))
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
        if part == "boot":
            Vb = np.vstack([s[0] for s in sides])
            Fb = sides[0][1] + [[i + len(sides[0][0]) for i in f] for f in sides[1][1]]
            sides, names = [(Vb, Fb)], ["boot"]
            fm = np.concatenate([fm, fm])
        for (Vs, Fs), n in zip(sides, names):
            rows = [dict(trows[kd.find(p)[1]]) for p in Vs]
            o = make_obj(n, Vs, Fs, arm, [dark, glow], face_mat=fm, groups=rows, sharp=None)
            o["meshy"] = part
            objs[n] = o
            info[n] = {"verts": Vs, "faces": Fs}
        prep["bbox"] = [round(float(x), 2) for x in (*Vf.min(0), *Vf.max(0))]
        rep[part] = prep
        log(f"rigid {part}: {tris_in} -> {len(F)} tris, glow {prep['glow_faces']} faces, box {prep['bbox']}")
    return rep
