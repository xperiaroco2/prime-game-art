"""The suit's rough build (art #439, Gate 2), in headless Blender: a full-body replacement on the chameleon package's
skeleton (specs/suit_dims.toml). Every part comes from body A's own rest surface or from the spec's numbers:

- soft parts (the collar, the midriff and the back, the side inserts, the shoulder, elbow, hip and knee bands, the
  gloves, the boots): body A's faces in the part's zone moved out along their (welded) normals, one surface, with
  body A's own weights;
- rigid parts (the chest plate, the guard's front and back, the belt, the arm, thigh and shin shells, the knee pads):
  closed slabs between two offsets of body A's faces, every vertex on one bone at 100 %;
- made from numbers (the neck ring with its glow band, the wrist rings with theirs, the buckle, the back unit):
  rigid, one bone each.

A face goes to a part by its centre on the T-pose rest, the zone rules of the drawing (suit_drawing.zone_at). Three
flat materials: suit_tint, suit_dark, suit_glow. The heads: the chameleon's own head surface (its *_static_skin), and
the axolotl's, placed by its cut ring on body A's (the spec's [heads]) and re-bound to Neck and Head.

Writes into --out: suit.blend (every part its own object, the two heads, body A for reference), suit_mesh.glb (the
armature, `suit` joined and `axolotl_head`, for tools/runner/commands/_suit.py's splice), build.json (each part's
counts and the spec's sizes measured on the build).

    blender -b --python suit_build.py -- --glb <package glb> --axolotl <axolotl glb> --spec specs/suit_dims.toml --out DIR
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from collections import Counter
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

CM = 0.01
ARM_Z_MIN = 119.0
EDGE_IN = 1.0     # cm: a plate's faces stop this far inside its width (its offset along the normals adds it back)
HEAD_BONES = ("Head", "Crest1", "Crest2", "Crest3", "Jaw", "LeftEye", "RightEye")


def log(msg: str) -> None:
    print("SUIT " + msg, flush=True)


# ---------------------------------------------------------------------------------------------------------- loading
def load(glb: Path, keep_clips: bool = True):
    """Imports a GLB; its clips kept (a fake user: the importer's NLA tracks are cleared) or dropped."""
    before = set(bpy.data.objects)
    acts = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=str(glb))
    for a in [a for a in bpy.data.actions if a not in acts]:
        if keep_clips:
            a.use_fake_user = True
        else:
            bpy.data.actions.remove(a)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    mesh = next(o for o in new if o.type == "MESH")
    if arm.animation_data:
        arm.animation_data.action = None
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
    return arm, mesh


def arrays(obj):
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) / CM
    # welded normals: the import splits the surface at its UV seams; one normal per position
    fn = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", fn)
    fn = fn.reshape(-1, 3)
    area = np.empty(len(me.polygons))
    me.polygons.foreach_get("area", area)
    key = np.round(co / 1e-3).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3))
    for p in me.polygons:
        w = fn[p.index] * area[p.index]
        for v in p.vertices:
            acc[inv[v]] += w
    nrm = acc[inv]
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
    cen = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("center", cen)
    mat = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", mat)
    groups = [{obj.vertex_groups[g.group].name: g.weight for g in v.groups if g.weight > 0} for v in me.vertices]
    return {"co": co, "nrm": nrm, "fn": fn, "cen": cen.reshape(-1, 3) / CM, "mat": mat,
            "polys": [tuple(p.vertices) for p in me.polygons], "groups": groups}


def material(name: str, rgb, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Metallic"].default_value = 0.0
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
    return m


# ---------------------------------------------------------------------------------------------------------- objects
def make_obj(name, verts_cm, faces, arm, mats, face_mat=None, bone=None, groups=None, sharp=40.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v * CM) for v in verts_cm], [], [tuple(f) for f in faces])
    me.update()
    for m in mats:
        me.materials.append(m)
    if face_mat is not None:
        me.polygons.foreach_set("material_index", np.asarray(face_mat, dtype=np.int32))
    me.shade_smooth()
    if sharp:
        me.set_sharp_from_angle(angle=math.radians(sharp))
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = arm
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    if bone:
        vg = obj.vertex_groups.new(name=bone)
        vg.add(list(range(len(verts_cm))), 1.0, "REPLACE")
    elif groups is not None:
        vgs = {}
        for i, gw in enumerate(groups):
            for g, w in gw.items():
                if g not in vgs:
                    vgs[g] = obj.vertex_groups.new(name=g)
                vgs[g].add([i], w, "REPLACE")
    return obj


def shell(B, name, faces_idx, inner, outer, arm, mat, bone=None, off_fn=None, floor=False, zmin=None, level=False,
          weights=None):
    """Body A's faces moved out: one surface at `outer` (inner None), or a closed slab between `inner` and `outer`
    (cm). off_fn(points, normals) -> per-vertex extra offset; floor: never under the sole plane (z 0); weights(points,
    own rows) -> the vertices' rows (default body A's own)."""
    polys = [B["polys"][i] for i in faces_idx]
    vids = sorted({v for p in polys for v in p})
    idx = {v: i for i, v in enumerate(vids)}
    P, N = B["co"][vids], B["nrm"][vids]
    if level:   # moved out across only: a level hem stays on its height, the plate hangs straight
        N = N.copy()
        N[:, 2] = 0.0
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    extra = np.zeros(len(vids)) if off_fn is None else off_fn(P, N)
    out = P + N * (outer + extra)[:, None]
    if floor:
        out[:, 2] = np.maximum(out[:, 2], 0.0)
    if zmin is not None:    # a level hem: nothing under it
        out[:, 2] = np.maximum(out[:, 2], zmin)
    faces = [[idx[v] for v in p] for p in polys]
    verts = list(out)
    tags = ["outer"] * len(vids)
    if inner is not None:
        n = len(vids)
        inn = P + N * (inner + extra)[:, None]
        if floor:
            inn[:, 2] = np.maximum(inn[:, 2], 0.0)
        if zmin is not None:
            inn[:, 2] = np.maximum(inn[:, 2], zmin)
        verts += list(inn)
        tags += ["inner"] * n
        top = list(faces)
        faces += [[v + n for v in reversed(f)] for f in top]
        cnt = Counter()
        for f in top:
            for a, b in zip(f, f[1:] + f[:1]):
                cnt[(min(a, b), max(a, b))] += 1
        for f in top:
            for a, b in zip(f, f[1:] + f[:1]):
                if cnt[(min(a, b), max(a, b))] == 1:
                    faces.append([b, a, a + n, b + n])
    rows = [B["groups"][v] for v in vids]
    if weights is not None:
        rows = weights(P, rows)
    groups = None if bone else rows * (1 if inner is None else 2)
    obj = make_obj(name, np.array(verts), faces, arm, [mat], bone=bone, groups=groups,
                   sharp=40.0 if inner is not None else None)
    obj["rigid_bone"] = bone or ""
    return obj, np.array(verts), np.array(tags), P, faces[:len(polys)]


def lathe(centre, axis: str, a, b, profile, mat_of):
    """A ring round an ellipse (half axes a, b cm) in the plane across `axis` ('z': the ring's plane is xy at heights
    along z; 'x': yz at stations along x). profile: [(d, s)]: d out from the ellipse along its normal, s along the
    axis. Returns verts, faces, per-face material index (mat_of(segment index) -> int)."""
    n = 96
    verts, faces, fm = [], [], []
    m = len(profile)
    for k in range(n):
        t = 2 * math.pi * k / n
        c, s = math.cos(t), math.sin(t)
        nu, nv = c / a, s / b
        ln = math.hypot(nu, nv)
        nu, nv = nu / ln, nv / ln
        for d, h in profile:
            u, v = a * c + d * nu, b * s + d * nv
            if axis == "z":
                verts.append((centre[0] + u, centre[1] + v, h))
            else:
                verts.append((h, centre[0] + u, centre[1] + v))
    for k in range(n):
        k2 = (k + 1) % n
        for j in range(m - 1):
            q = [k * m + j, k2 * m + j, k2 * m + j + 1, k * m + j + 1]
            faces.append(q if axis == "z" else q[::-1])
            fm.append(mat_of(j))
    return np.array(verts), faces, fm


def box(x0, x1, y0, y1, z0, z1, corner=0.0, plane="xz"):
    """A box; corner > 0 rounds its four edges along y (a rounded rectangle in the xz plane, extruded along y)."""
    if corner <= 0:
        pts = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    else:
        pts = []
        for cx, cz, a0 in ((x1 - corner, z0 + corner, -90), (x1 - corner, z1 - corner, 0),
                           (x0 + corner, z1 - corner, 90), (x0 + corner, z0 + corner, 180)):
            for i in range(7):
                a = math.radians(a0 + 15 * i)
                pts.append((cx + corner * math.cos(a), cz + corner * math.sin(a)))
    n = len(pts)
    verts = [(x, y0, z) for x, z in pts] + [(x, y1, z) for x, z in pts]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, j + n, i + n])
    return np.array(verts), faces


def planes(d, lm, hem, band_top) -> list:
    """The zone borders as cutting planes (cm): every height and every arm station, so a part's edge lies on its
    number, not on the body's coarse faces."""
    zs = [d["collar_top_z"], d["chest_plate_top_z"], d["chest_plate_bottom_z"], d["belt_top_z"], d["belt_bottom_z"],
          hem, band_top, d["hip_band_bottom_z"], d["knee_band_top_z"], d["knee_pad_top_z"], d["knee_pad_bottom_z"],
          d["knee_band_bottom_z"], d["boot_top_z"], d["boot_top_z"] - 1.5, d["boot_top_z"] - d["boot_cuff_h"],
          lm["ankle"], d["boot_rim_h"], lm["armpit"] + 4]
    xs = [d["shoulder_band_in_x"], d["shoulder_band_out_x"], d["elbow_band_in_x"], d["elbow_band_out_x"],
          d["glove_cuff_x"], d["wrist_ring_x"] - d["wrist_ring_len"] / 2, d["chest_plate_w"] / 2 - EDGE_IN]
    out = [((0, 0, z), (0, 0, 1)) for z in zs]
    out += [((sg * x, 0, 0), (1, 0, 0)) for x in xs for sg in (1, -1)]
    return out


def cut(obj, head_mi, cuts) -> None:
    """Cuts the body's faces (not the head's) along the planes; weights and UVs are interpolated on the new
    vertices."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for co, no in cuts:
        faces = [f for f in bm.faces if f.material_index != head_mi]
        edges = list({e for f in faces for e in f.edges})
        verts = list({v for f in faces for v in f.verts})
        bmesh.ops.bisect_plane(bm, geom=verts + edges + faces, plane_co=tuple(c * CM for c in co), plane_no=no)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def head_copy(src, head_mi, arm, name, shift, head_tree):
    """A copy of a package's head surface (its *_static_skin faces, UVs and normals kept) on body A's armature;
    shift (cm) moves it; head_tree: re-bind its weights to Neck and Head (the bones under Head to Head)."""
    o = src.copy()
    o.data = src.data.copy()
    o.name = name
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != head_mi], context="FACES")
    for f in bm.faces:
        f.material_index = 0
    bm.to_mesh(o.data)
    bm.free()
    mat = o.data.materials[head_mi]
    o.data.materials.clear()
    o.data.materials.append(mat)
    if shift is not None:
        o.data.transform(Matrix.Translation(tuple(c * CM for c in shift)))
    if head_tree is not None:
        names = {g.index: g.name for g in o.vertex_groups}
        rows = [_rebind({names[g.group]: g.weight for g in v.groups if g.weight > 0}, head_tree)
                for v in o.data.vertices]
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        vgs = {k: o.vertex_groups.new(name=k) for k in ("Neck", "Head")}
        for i, r in enumerate(rows):
            for k, w in r.items():
                vgs[k].add([i], w, "REPLACE")
    o.parent = arm
    o.matrix_parent_inverse = Matrix.Identity(4)
    for m in o.modifiers:
        if m.type == "ARMATURE":
            m.object = arm
    v = np.array([x.co[:] for x in o.data.vertices]) / CM
    return o, v


def section(verts, faces, axis: int, val: float) -> np.ndarray:
    """The points where the faces' edges cross the plane coordinate[axis] == val."""
    pts = []
    seen = set()
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            k = (min(a, b), max(a, b))
            if k in seen:
                continue
            seen.add(k)
            pa, pb = verts[a][axis] - val, verts[b][axis] - val
            if (pa < 0) != (pb < 0) and pa != pb:
                t = pa / (pa - pb)
                pts.append(verts[a] + (verts[b] - verts[a]) * t)
    return np.array(pts).reshape(-1, 3)


def joint_sides(arm) -> dict:
    """Per arm side, from every clip's frames: the elbow's crook and the upper arm's side toward the trunk, each a unit
    direction across the arm (y, z) on the T-pose rest, weighted by how far the joint turns (art #439, Gate 2)."""
    pb = arm.pose.bones
    ad = arm.animation_data or arm.animation_data_create()
    acc = {s: {"crook": np.zeros(2), "trunk": np.zeros(2)} for s in ("L", "R")}
    for act in [a for a in bpy.data.actions if a.use_fake_user]:
        ad.action = act
        if hasattr(ad, "action_slot") and len(getattr(act, "slots", [])):
            ad.action_slot = act.slots[0]
        f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
        for f in range(f0, f1 + 1, 2):
            bpy.context.scene.frame_set(f)
            mid = (pb["Hips"].head + pb["Chest"].head) / 2
            for s, side in (("L", "Left"), ("R", "Right")):
                U, L = pb[side + "UpperArm"], pb[side + "LowerArm"]
                T = U.bone.matrix_local @ U.matrix.inverted()
                R3 = T.to_3x3()
                fr = R3 @ (L.tail - L.head).normalized()
                rest_f = (L.bone.tail_local - L.bone.head_local).normalized()
                bend = rest_f.angle(fr)
                v = np.array([fr.y, fr.z])
                if np.linalg.norm(v) > 1e-6:
                    acc[s]["crook"] += v / np.linalg.norm(v) * bend ** 2
                rest_u = (U.bone.tail_local - U.bone.head_local).normalized()
                down = rest_u.angle((U.tail - U.head).normalized())   # how far the arm has left its rest
                tp = T @ mid - U.bone.head_local
                v = np.array([tp.y, tp.z])
                if np.linalg.norm(v) > 1e-6:
                    acc[s]["trunk"] += v / np.linalg.norm(v) * down ** 2
    ad.action = None
    for p in pb:
        p.matrix_basis = Matrix.Identity(4)
    bpy.context.scene.frame_set(0)
    return {s: {k: (v / max(np.linalg.norm(v), 1e-9)).tolist() for k, v in a.items()} for s, a in acc.items()}


def set_weights(obj, rows) -> None:
    """Replaces an object's vertex groups by rows (one {bone: weight} per vertex)."""
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    vgs = {}
    for i, r in enumerate(rows):
        for k, w in r.items():
            if w <= 0:
                continue
            if k not in vgs:
                vgs[k] = obj.vertex_groups.new(name=k)
            vgs[k].add([i], w, "REPLACE")


def blend(a: dict, b: dict, t: float) -> dict:
    """(1 - t) a + t b of two weight rows."""
    out = {k: (1 - t) * w for k, w in a.items()}
    for k, w in b.items():
        out[k] = out.get(k, 0.0) + t * w
    return {k: w for k, w in out.items() if w > 1e-4}


def neck_weights(obj, z_full: float, ramp: float, up: bool = True) -> int:
    """Gate 2's neck rule: 100 % Neck on one side of z_full (up: under it, the head's neck; not up: over it, the
    collar), ramping to the vertex's own weights over `ramp` cm. Returns the vertices made all Neck."""
    names = {g.index: g.name for g in obj.vertex_groups}
    rows, full = [], 0
    for v in obj.data.vertices:
        own = {names[g.group]: g.weight for g in v.groups if g.weight > 0}
        z = v.co.z / CM
        s = (z - z_full) if up else (z_full - z)
        t = min(max(s / ramp, 0.0), 1.0)
        full += t == 0.0
        rows.append(blend({"Neck": 1.0}, own, t))
    set_weights(obj, rows)
    return full


# ---------------------------------------------------------------------------------------------------------- build
def build(args) -> dict:
    spec = tomllib.loads(args.spec.read_text(encoding="utf-8"))
    d = {k: v["cm"] for k, v in spec["dims"].items()}
    lm = spec["body"]["landmarks_cm"]
    hem = float(args.hem) if args.hem else d["guard_hem_z"]
    band_top = hem + 1.5
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm, body = load(args.glb)
    mats = [m.name for m in body.data.materials]
    head_mi = next(i for i, n in enumerate(mats) if n.endswith("_static_skin"))
    heads = {"chameleon": head_copy(body, head_mi, arm, "head_chameleon", None, None)}
    bv = np.array([v.co[:] for v in body.data.vertices]) / CM
    kp = []
    for sg in (1, -1):
        kx = float(bv[(np.abs(bv[:, 2] - lm["knee"]) < 1.0) & (bv[:, 0] * sg > 0), 0].mean())
        kp += [((kx + o, 0, 0), (1, 0, 0)) for o in (EDGE_IN - d["knee_pad_w"] / 2, d["knee_pad_w"] / 2 - 1.5)]
    g2 = spec["gate2"]
    ga = g2["arms"]
    tuck = ga["shell_tuck_cm"]
    hb_top = d["hip_band_bottom_z"] + ga["thigh_tuck_cm"]     # the thigh shell's top, inside the hip band
    extra = [((0, 0, 0), (1, 0, 0)), ((0, 0, hb_top), (0, 0, 1))]
    for x in (d["shoulder_band_out_x"] - tuck, d["elbow_band_in_x"] + tuck, d["elbow_band_out_x"] - tuck):
        extra += [((sg * x, 0, 0), (1, 0, 0)) for sg in (1, -1)]
    sides = joint_sides(arm)
    log("joint sides " + json.dumps({s: {k: [round(c, 3) for c in v] for k, v in a.items()} for s, a in sides.items()}))
    cut(body, head_mi, planes(d, lm, hem, band_top) + kp + extra)
    B = arrays(body)
    tint = material("suit_tint", (0.42, 0.045, 0.04))
    dark = material("suit_dark", (0.051, 0.051, 0.058))
    glow = material("suit_glow", (0.95, 0.80, 0.46), emit=(0.95, 0.80, 0.46))
    co, cen, fn = B["co"], B["cen"], B["fn"]

    # the trunk's half width and mid depth per half cm (the drawing's Trunk, from the vertices)
    zs = co[:, 2]
    rows = {}

    def row(z):
        k = int(round(z * 2))
        if k not in rows:
            sel = (np.abs(zs - k / 2) < 0.6) & (np.abs(co[:, 0]) < 30)
            pts = co[sel]
            rows[k] = (np.abs(pts[:, 0]).max(), (pts[:, 1].min() + pts[:, 1].max()) / 2) if len(pts) else (0.0, 0.0)
        return rows[k]

    cap_z = lm["armpit"] - 3.0
    cap = row(cap_z)[0]

    def hw(z):
        return row(z)[0] if z < cap_z else min(cap, row(z)[0])

    # each arm's axis (y, z) per cm along x, for a point's direction round the arm
    arm_c = {}
    for s, sg in (("L", 1), ("R", -1)):
        sel = (co[:, 0] * sg >= d["shoulder_band_in_x"] - 2) & (zs >= ARM_Z_MIN)
        q = co[sel]
        bins = np.round(np.abs(q[:, 0])).astype(int)
        keys = np.unique(bins)
        cen_ = np.array([[(q[bins == k, 1].min() + q[bins == k, 1].max()) / 2,
                          (q[bins == k, 2].min() + q[bins == k, 2].max()) / 2] for k in keys])
        arm_c[s] = (keys, cen_)

    def trims(s, p):
        """A point's shell limits on its arm: the upper arm shell's start and end, the forearm shell's start (cm out
        along x): the tucks under the bands, cut back on the side toward the trunk and at the elbow's crook."""
        keys, cen_ = arm_c[s]
        k = int(np.clip(np.searchsorted(keys, round(abs(p[0]))), 0, len(keys) - 1))
        r = np.array([p[1], p[2]]) - cen_[k]
        r = r / max(np.linalg.norm(r), 1e-9)
        es = ga["shoulder_trunk_trim_cm"] * max(0.0, float(r @ np.array(sides[s]["trunk"])))
        ee = ga["elbow_crook_trim_cm"] * max(0.0, float(r @ np.array(sides[s]["crook"])))
        return (d["shoulder_band_out_x"] - tuck + es, d["elbow_band_in_x"] + tuck - ee,
                d["elbow_band_out_x"] - tuck + ee)

    is_body = B["mat"] != head_mi
    tassets = ("FL", "FR", "BL", "BR")
    parts: dict[str, list[int]] = {k: [] for k in (
        "collar", "chest_plate", "trunk_tint", "side_insert", "belt", *("tasset_" + t for t in tassets), "hip_band",
        "thigh_L", "thigh_R", "knee_band", "knee_pad_L", "knee_pad_R", "shin_L", "shin_R", "boot",
        "shoulder_band", "upper_arm_L", "upper_arm_R", "elbow_band", "forearm_L", "forearm_R", "glove")}
    # each leg's centre x at the knee
    knee_cx = {}
    for s, sg in (("L", 1), ("R", -1)):
        sel = (np.abs(zs - lm["knee"]) < 1.0) & (co[:, 0] * sg > 0)
        knee_cx[s] = float(co[sel, 0].mean())
    rx0 = d["wrist_ring_x"] - d["wrist_ring_len"] / 2
    for i, (x, y, z) in enumerate(cen):
        if not is_body[i]:
            continue
        ax = abs(x)
        side = "L" if x > 0 else "R"
        if ax >= d["shoulder_band_in_x"] and z >= ARM_Z_MIN:
            if ax >= d["glove_cuff_x"]:
                parts["glove"].append(i)
            us, ue, fs = trims(side, (x, y, z))
            if ax < max(d["shoulder_band_out_x"], us):
                parts["shoulder_band"].append(i)          # over the upper arm shell's tucked start
            if us <= ax < ue:
                parts["upper_arm_" + side].append(i)
            if min(d["elbow_band_in_x"], ue) <= ax < max(d["elbow_band_out_x"], fs):
                parts["elbow_band"].append(i)
            if fs <= ax < rx0:
                parts["forearm_" + side].append(i)
            continue
        if z > d["collar_top_z"]:
            continue                                              # under the head, inside the ring
        if z >= d["chest_plate_top_z"]:
            parts["collar"].append(i)
            continue
        if z >= hem:
            if z >= d["belt_bottom_z"] and z <= d["belt_top_z"]:
                parts["belt"].append(i)
            elif z < lm["armpit"] + 4 and ax > hw(z) - spec["zones"]["side_insert_reach_cm"] \
                    and abs(fn[i][0]) >= 0.55 and abs(y - row(z)[1]) <= d["side_insert_d"] / 2:
                parts["side_insert"].append(i)
            elif z < d["belt_bottom_z"]:
                parts["tasset_" + ("F" if y < row(z)[1] else "B") + side].append(i)
            elif ax <= d["chest_plate_w"] / 2 - EDGE_IN and y < row(z)[1] and d["chest_plate_bottom_z"] <= z:
                parts["chest_plate"].append(i)
            else:
                parts["trunk_tint"].append(i)
            if z < band_top:
                parts["hip_band"].append(i)
            continue
        if z >= d["hip_band_bottom_z"]:
            parts["hip_band"].append(i)
        if z >= d["knee_band_top_z"]:
            if z < hb_top:
                parts["thigh_" + side].append(i)          # its top tucked up inside the hip band
        elif z >= d["knee_band_bottom_z"]:
            parts["knee_band"].append(i)
            if fn[i][1] < -0.3 and abs(x - knee_cx[side]) <= d["knee_pad_w"] / 2 - 1.5 \
                    and d["knee_pad_bottom_z"] <= z <= d["knee_pad_top_z"]:
                parts["knee_pad_" + side].append(i)
        elif z >= d["boot_top_z"] - 1.5:
            parts["shin_" + side].append(i)
            if z < d["boot_top_z"]:
                parts["boot"].append(i)
        else:
            parts["boot"].append(i)

    st, sh = d["suit_t"], d["shell_t"]
    pt = d["plate_t"]
    objs, info = {}, {}

    def add(name, res):
        obj, verts, tags, src, faces = res
        objs[name] = obj
        info[name] = {"verts": verts, "tags": tags, "src": src, "faces": faces}

    over = ga["band_over_shell_cm"] - st      # a band riding over a shell's tucked end: this much farther out

    def ramp(v):                               # 1 over the shell, 0 from 1.5 cm short of it
        return np.clip((v + 1.5) / 1.5, 0.0, 1.0)

    def arm_rows(P):
        return [(("L" if p[0] > 0 else "R"), trims("L" if p[0] > 0 else "R", p)) for p in P]

    def sb_off(P, N):
        return np.array([over * ramp(abs(p[0]) - t[1][0]) for p, t in zip(P, arm_rows(P))])

    def sb_w(P, own):
        out = []
        for p, (s, (us, ue, fs)), o in zip(P, arm_rows(P), own):
            k = float(np.clip((abs(p[0]) - d["shoulder_band_in_x"]) / max(us - d["shoulder_band_in_x"], 1e-6), 0, 1))
            out.append(blend(o, {("Left" if s == "L" else "Right") + "UpperArm": 1.0}, k))
        return out

    def eb_off(P, N):
        return np.array([over * ramp(max(t[1][1] - abs(p[0]), abs(p[0]) - t[1][2])) for p, t in zip(P, arm_rows(P))])

    def eb_w(P, own):
        out = []
        for p, (s, (us, ue, fs)) in zip(P, arm_rows(P)):
            sd = "Left" if s == "L" else "Right"
            k = float(np.clip((abs(p[0]) - ue) / max(fs - ue, 1e-6), 0, 1))
            out.append(blend({sd + "UpperArm": 1.0}, {sd + "LowerArm": 1.0}, k))
        return out

    def hb_off(P, N):
        return over * np.clip((hb_top + 1.5 - P[:, 2]) / 1.5, 0.0, 1.0)

    soft = {"collar": (dark, None, None), "trunk_tint": (tint, None, None), "side_insert": (dark, None, None),
            "hip_band": (dark, hb_off, None), "knee_band": (dark, None, None), "shoulder_band": (dark, sb_off, sb_w),
            "elbow_band": (dark, eb_off, eb_w)}
    for name, (m, off, wf) in soft.items():
        add(name, shell(B, name, parts[name], None, st, arm, m, off_fn=off, weights=wf))
    add("glove", shell(B, "glove", parts["glove"], None, d["glove_t"], arm, dark))

    def boot_off(P, N):   # the shaft 0.9 a side over the ankle, the foot 0.5; the cuff and the rim a little proud
        e = np.where(P[:, 2] > lm["ankle"], 0.4, 0.0)
        e += np.where(P[:, 2] > d["boot_top_z"] - d["boot_cuff_h"], 0.2, 0.0)
        e += np.where(P[:, 2] < d["boot_rim_h"], 0.15, 0.0)
        return e
    add("boot", shell(B, "boot", parts["boot"], None, 0.5, arm, dark, off_fn=boot_off, floor=True))
    add("chest_plate", shell(B, "chest_plate", parts["chest_plate"], d["chest_plate_standoff"],
                             d["chest_plate_standoff"] + pt, arm, tint, bone="UpperChest"))
    add("belt", shell(B, "belt", parts["belt"], st, st + 0.6, arm, dark, bone="Hips"))
    gs = d["guard_standoff"] + args.guard_extra
    for k in tassets:       # rigid on a blend: every vertex {Hips: w, its side's UpperLeg: 1 - w}
        w = {"Hips": g2["tassets"]["hips_w"][k], ("Left" if k[1] == "L" else "Right") + "UpperLeg":
             1.0 - g2["tassets"]["hips_w"][k]}
        add("tasset_" + k, shell(B, "tasset_" + k, parts["tasset_" + k], gs, gs + pt, arm, tint, level=True,
                                 weights=lambda P, own, w=w: [dict(w) for _ in P]))
    for s, side in (("L", "Left"), ("R", "Right")):
        add("upper_arm_" + s, shell(B, "upper_arm_" + s, parts["upper_arm_" + s], 0.2, 0.2 + sh, arm, tint,
                                    bone=side + "UpperArm"))
        add("forearm_" + s, shell(B, "forearm_" + s, parts["forearm_" + s], 0.2, 0.2 + sh, arm, tint,
                                  bone=side + "LowerArm"))
        add("thigh_" + s, shell(B, "thigh_" + s, parts["thigh_" + s], 0.2, 0.2 + sh, arm, tint,
                                bone=side + "UpperLeg"))
        add("shin_" + s, shell(B, "shin_" + s, parts["shin_" + s], 0.2, 0.2 + sh, arm, tint, bone=side + "LowerLeg"))
        add("knee_pad_" + s, shell(B, "knee_pad_" + s, parts["knee_pad_" + s], 1.5 - d["knee_pad_t"], 1.5, arm, dark,
                                   bone=side + "LowerLeg"))

    # the neck ring round the necks' centre: inner wall, flat lip, the glow band at the lip's outer edge, outer wall
    wall = (d["ring_outer_w"] - d["ring_inner_w"]) / 2
    a, b = d["ring_inner_w"] / 2, d["ring_inner_d"] / 2
    z0, z1 = d["ring_bottom_z"], d["ring_top_z"]
    gw = d["ring_glow_w"]
    cx = 0.0
    cy = spec["heads"]["ring_centre_y"]
    prof = [(0.0, z0 + 0.3), (0.0, z1 - 0.2), (0.2, z1), (wall - gw, z1), (wall, z1), (wall, z1 - 0.6),
            (wall, z0 + 0.6), (wall - 0.5, z0), (0.3, z0), (0.0, z0 + 0.3)]
    rv, rf, rm = lathe((cx, cy), "z", a, b, prof, lambda j: 1 if j == 3 else 0)
    objs["neck_ring"] = make_obj("neck_ring", rv, rf, arm, [dark, glow], face_mat=rm, bone="Neck")
    info["neck_ring"] = {"verts": rv, "tags": np.array(["ring"] * len(rv)), "src": None,
                         "ellipse": [cx, cy, a, b, z0, z1]}
    # the wrist rings: centred on the arm at the station, inner = the wrist + 0.5 a side, the glow band in its middle
    wt, gl = d["wrist_ring_t"], d["wrist_glow_w"]
    for s, side, sg in (("L", "Left", 1), ("R", "Right", -1)):
        sel = (np.abs(np.abs(co[:, 0]) - d["wrist_ring_x"]) < 0.5) & (co[:, 0] * sg > 0) & (zs > ARM_Z_MIN)
        yc = float((co[sel, 1].min() + co[sel, 1].max()) / 2)
        zc = float((co[sel, 2].min() + co[sel, 2].max()) / 2)
        x0, x1 = sg * (d["wrist_ring_x"] - d["wrist_ring_len"] / 2), sg * (d["wrist_ring_x"] + d["wrist_ring_len"] / 2)
        g0, g1 = sg * (d["wrist_ring_x"] - gl / 2), sg * (d["wrist_ring_x"] + gl / 2)
        prof = [(0.0, x0), (wt, x0), (wt, g0), (wt + 0.08, g0), (wt + 0.08, g1), (wt, g1), (wt, x1), (0.0, x1), (0.0, x0)]
        wv, wf, wm = lathe((yc, zc), "x", d["wrist_ring_inner_d"] / 2, d["wrist_ring_inner_h"] / 2, prof,
                           lambda j: 1 if j in (2, 3, 4) else 0)
        if sg < 0:
            wf = [f[::-1] for f in wf]
        objs["wrist_ring_" + s] = make_obj("wrist_ring_" + s, wv, wf, arm, [dark, glow], face_mat=wm,
                                           bone=side + "LowerArm")
        info["wrist_ring_" + s] = {"verts": wv, "tags": np.array(["ring"] * len(wv)), "src": None,
                                   "centre": [yc, zc]}
    # the buckle plate on the belt's front; the back unit on the back
    bv = info["belt"]["verts"]
    front = bv[(np.abs(bv[:, 0]) < 2.0)]
    yb = float(front[:, 1].min())
    zb = (d["belt_top_z"] + d["belt_bottom_z"]) / 2
    v, f = box(-d["buckle_w"] / 2, d["buckle_w"] / 2, yb - 0.5, yb + 0.2, zb - d["buckle_h"] / 2, zb + d["buckle_h"] / 2,
               corner=0.6)
    objs["buckle"] = make_obj("buckle", v, f, arm, [dark], bone="Hips")
    info["buckle"] = {"verts": v, "tags": np.array(["box"] * len(v)), "src": None}
    tv = info["trunk_tint"]["verts"]
    back = tv[(np.abs(tv[:, 0]) < d["back_unit_w"] / 2) & (tv[:, 2] > d["back_unit_bottom_z"])
              & (tv[:, 2] < d["back_unit_top_z"]) & (tv[:, 1] > 0)]
    yk = float(back[:, 1].max())
    v, f = box(-d["back_unit_w"] / 2, d["back_unit_w"] / 2, yk + d["back_unit_t"], yk - 0.3,
               d["back_unit_bottom_z"], d["back_unit_top_z"], corner=2.0)
    f = [x[::-1] for x in f]
    objs["back_unit"] = make_obj("back_unit", v, f, arm, [tint], bone="UpperChest")
    info["back_unit"] = {"verts": v, "tags": np.array(["box"] * len(v)), "src": None, "back_y": yk}

    # the axolotl's head: placed by its cut on body A's (its own x and y: both skeletons are centred), re-bound
    ax_arm, ax_body = load(args.axolotl, keep_clips=False)
    amats = [m.name for m in ax_body.data.materials]
    ahi = next(i for i, n in enumerate(amats) if n.endswith("_static_skin"))
    hv = heads["chameleon"][1]
    head_tree = set(HEAD_BONES) | {b.name for b in ax_arm.data.bones if b.parent and
                                   any(p.name == "Head" for p in b.parent_recursive)}
    probe = head_copy(ax_body, ahi, arm, "axolotl_probe", None, head_tree)
    shift = np.array([0.0, 0.0, hv[:, 2].min() - probe[1][:, 2].min()])
    bpy.data.objects.remove(probe[0])
    heads["axolotl"] = head_copy(ax_body, ahi, arm, "axolotl_head", shift, head_tree)
    bpy.data.objects.remove(ax_body)
    bpy.data.objects.remove(ax_arm)
    gn = g2["neck"]
    neck_full = {}
    for k, (o, _) in heads.items():
        neck_full[k] = neck_weights(o, d["ring_top_z"] + gn["neck_full_over_ring_top_cm"], gn["ramp_cm"])
    neck_full["collar"] = neck_weights(objs["collar"], d["ring_bottom_z"] - gn["collar_full_under_ring_cm"],
                                       gn["ramp_cm"], up=False)
    log(f"all-Neck vertices {neck_full}")
    body.hide_render = True
    body.name = "bodyA"
    log(f"axolotl head shift cm {shift.round(2).tolist()}")
    rep = {"hem_z": hem, "guard_standoff": gs, "parts": {k: {"faces": len(parts.get(k, [])),
                                                            "verts": int(len(info[k]["verts"]))} for k in info},
           "axolotl_shift_cm": shift.round(3).tolist(), "knee_cx": knee_cx, "joint_sides": sides,
           "neck_all_neck_vertices": neck_full, "tasset_hips_w": g2["tassets"]["hips_w"], "gate2": g2}
    for k in ("tasset_FL", "tasset_BR", "chest_plate", "side_insert", "hip_band", "belt"):
        v = info[k]["verts"]
        log(f"{k}: x {v[:, 0].min():.1f}..{v[:, 0].max():.1f} y {v[:, 1].min():.1f}..{v[:, 1].max():.1f} "
            f"z {v[:, 2].min():.1f}..{v[:, 2].max():.1f} n {len(v)}")
    info["_arm"] = {"trims": trims, "sides": sides, "arm_c": arm_c}
    rep["measured"] = measure(spec, d, lm, info, B, hem)
    info.pop("_arm")
    rep["neck_rest"] = {k: neck_gap(info["neck_ring"]["ellipse"], v) for k, (o, v) in heads.items()}
    return rep, objs, heads, arm, (tint, dark, glow)


def _rebind(gw: dict, head_tree: set) -> dict:
    out: dict = {}
    for g, w in gw.items():
        k = "Head" if g in head_tree else "Neck"
        out[k] = out.get(k, 0.0) + w
    return out


def neck_gap(ell, verts) -> dict:
    """The least gap (cm) from the ring's inner wall to a neck's points within the ring's height: the distance to
    the inner ellipse in the ring's plane, negative inside the wall (through the ring)."""
    cx, cy, a, b, z0, z1 = ell
    p = verts[(verts[:, 2] >= z0) & (verts[:, 2] <= z1)]
    if not len(p):
        return {"points": 0}
    t = np.linspace(0, 2 * math.pi, 1440, endpoint=False)
    e = np.stack([cx + a * np.cos(t), cy + b * np.sin(t)], axis=1)
    q = p[:, :2]
    dist = np.sqrt(((q[:, None, :] - e[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    inside = ((q[:, 0] - cx) / a) ** 2 + ((q[:, 1] - cy) / b) ** 2 <= 1.0
    sd = np.where(inside, dist, -dist)
    return {"points": int(len(p)), "least_gap_cm": round(float(sd.min()), 3), "through": int((~inside).sum())}


# ---------------------------------------------------------------------------------------------------------- measures
def measure(spec, d, lm, info, B, hem) -> dict:
    """Every spec size on the build at rest (cm): heights and stations from the parts' vertices, widths and depths
    from their sections."""
    body_faces = [list(p) for i, p in enumerate(B["polys"])]

    def V(n, tag=None):
        v, t = info[n]["verts"], info[n]["tags"]
        return v if tag is None else v[t == tag]

    def sec(n, axis, val, inner=False):
        v = info[n]["verts"]
        f = info[n]["faces"]
        if inner:
            k = len(v) // 2
            f = [[i + k for i in x] for x in f]
        return section(v, f, axis, val)

    def span(p, ax):
        return float(p[:, ax].max() - p[:, ax].min()) if len(p) else float("nan")

    def left(p):
        return p[p[:, 0] > 0]

    m = {}

    def put(keys, fn):
        try:
            vals = fn()
        except (ValueError, IndexError, KeyError) as e:
            log(f"measure {keys}: {e}")
            return
        for k, v in zip(keys, vals if isinstance(vals, tuple) else (vals,)):
            m[k] = v

    ring = V("neck_ring")
    cx, cy, a, b, z0, z1 = info["neck_ring"]["ellipse"]
    inner = ring[np.abs((ring[:, 0] - cx) ** 2 / a ** 2 + (ring[:, 1] - cy) ** 2 / b ** 2 - 1) < 1e-6]
    put(("ring_top_z", "ring_bottom_z"), lambda: (ring[:, 2].max(), ring[:, 2].min()))
    put(("collar_top_z",), lambda: V("collar")[:, 2].max())
    put(("ring_inner_w", "ring_inner_d", "ring_outer_w", "ring_outer_d"),
        lambda: (span(inner, 0), span(inner, 1), span(ring, 0), span(ring, 1)))
    m["ring_glow_w"] = d["ring_glow_w"]
    cp = V("chest_plate", "outer")
    put(("chest_plate_top_z", "chest_plate_bottom_z"),
        lambda: (cp[np.abs(cp[:, 0]) < 1.5][:, 2].max(), cp[:, 2].min()))
    put(("chest_plate_w",), lambda: span(sec("chest_plate", 2, lm["armpit"] - 3.0), 0))

    def standoff():
        bs = section(B["co"], body_faces, 2, lm["bust"])
        bs = bs[(np.abs(bs[:, 0]) < 8) & (bs[:, 1] < 0)]
        ins = sec("chest_plate", 2, lm["bust"], inner=True)
        return bs[:, 1].min() - ins[np.abs(ins[:, 0]) < 8][:, 1].min()
    put(("chest_plate_standoff",), standoff)
    put(("plate_t",), lambda: float(np.median(np.linalg.norm(V("chest_plate", "outer") - V("chest_plate", "inner"),
                                                             axis=1))))
    put(("side_insert_side_w", "side_insert_d"),
        lambda: (lambda p: (span(p, 1), span(p, 1)))(left(sec("side_insert", 2, lm["armpit"] - 3.0))))
    log("side insert in front view: %.2f wide" % span(left(sec("side_insert", 2, lm["armpit"] - 3.0)), 0))
    TS = ["tasset_" + k for k in ("FL", "FR", "BL", "BR")]
    FR, BK = TS[:2], TS[2:]
    bu = V("back_unit")
    put(("back_unit_top_z", "back_unit_bottom_z", "back_unit_w", "back_unit_t"),
        lambda: (bu[:, 2].max(), bu[:, 2].min(), span(bu, 0), bu[:, 1].max() - info["back_unit"]["back_y"]))
    be = V("belt")
    put(("belt_top_z", "belt_bottom_z", "belt_w"), lambda: (be[:, 2].max(), be[:, 2].min(), span(be, 0)))
    bk = V("buckle")
    put(("buckle_w", "buckle_h"), lambda: (span(bk, 0), span(bk, 2)))
    g = np.concatenate([V(n, "outer") for n in TS])
    put(("guard_top_z", "guard_hem_z"), lambda: (g[:, 2].max(), g[:, 2].min()))
    zr = hem + 0.3

    def hem_row():
        q = np.concatenate([sec(n, 2, zr) for n in TS])
        p = np.concatenate([q, sec("side_insert", 2, zr)])
        return span(p, 0), span(q, 1)
    put(("guard_hem_w", "guard_hem_d"), hem_row)
    for z in (zr, lm["crotch"] + 1.0):
        bs = section(B["co"], body_faces, 2, z)
        bs = bs[np.abs(bs[:, 0]) < 25]
        log(f"body A's section at z {z:.1f}: width {span(bs, 0):.2f}, depth {span(bs, 1):.2f}")

    def guard_off():
        bs = section(B["co"], body_faces, 2, zr)
        bs = bs[np.abs(bs[:, 0]) < 4]
        gi = np.concatenate([sec(n, 2, zr, inner=True) for n in FR + BK])
        gi = gi[np.abs(gi[:, 0]) < 4]
        return min(bs[:, 1].min() - gi[:, 1].min(), gi[:, 1].max() - bs[:, 1].max())
    put(("guard_standoff",), guard_off)
    # the hip band's visible bottom on the thighs' outsides (the crotch's under-faces move down with their normals)
    put(("hip_band_bottom_z",), lambda: (lambda v: v[np.abs(v[:, 0]) >= 8.0][:, 2].min())(V("hip_band")))
    m["shoulder_band_in_x"] = d["shoulder_band_in_x"]
    ia = info["_arm"]

    def away(p, key):
        """The left arm's points on the side away from a trim (the band's edge as the spec draws it)."""
        keys, cen_ = ia["arm_c"]["L"]
        k = np.clip(np.searchsorted(keys, np.round(np.abs(p[:, 0]))), 0, len(keys) - 1)
        r = p[:, 1:3] - cen_[k]
        return p[(r @ np.array(ia["sides"]["L"][key])) <= 0.0]
    put(("shoulder_band_out_x",), lambda: away(left(V("shoulder_band")), "trunk")[:, 0].max())
    put(("upper_arm_shell_d", "upper_arm_shell_h"), lambda: (lambda p: (span(p, 1), span(p, 2)))(
        sec("upper_arm_L", 0, lm["shoulder_x"] + 0.4 * (lm["elbow_x"] - lm["shoulder_x"]))))
    put(("elbow_band_in_x", "elbow_band_out_x"),
        lambda: (away(left(V("elbow_band")), "crook")[:, 0].min(), away(left(V("elbow_band")), "crook")[:, 0].max()))
    put(("forearm_shell_d", "forearm_shell_h"), lambda: (lambda p: (span(p, 1), span(p, 2)))(
        sec("forearm_L", 0, lm["elbow_x"] + 0.45 * (lm["hand_x"] - lm["elbow_x"]))))
    wr = V("wrist_ring_L")
    yc, zc = info["wrist_ring_L"]["centre"]
    wi = wr[np.abs(((wr[:, 1] - yc) / (d["wrist_ring_inner_d"] / 2)) ** 2 +
                   ((wr[:, 2] - zc) / (d["wrist_ring_inner_h"] / 2)) ** 2 - 1) < 1e-6]
    put(("wrist_ring_x", "wrist_ring_len", "wrist_ring_inner_d", "wrist_ring_inner_h", "wrist_ring_t"),
        lambda: ((wr[:, 0].max() + wr[:, 0].min()) / 2, span(wr, 0), span(wi, 1), span(wi, 2),
                 (span(wr, 1) - span(wi, 1)) / 2 - 0.08))
    m["wrist_glow_w"] = d["wrist_glow_w"]
    put(("glove_cuff_x",), lambda: left(V("glove"))[:, 0].min())
    put(("glove_t",), lambda: float(np.median(np.linalg.norm(V("glove") - info["glove"]["src"], axis=1))))
    put(("thigh_shell_w", "thigh_shell_d"),
        lambda: (lambda p: (span(p, 0), span(p, 1)))(sec("thigh_L", 2, lm["crotch"] - 3.0)))
    kb = V("knee_band")
    put(("knee_band_top_z", "knee_band_bottom_z"), lambda: (kb[:, 2].max(), kb[:, 2].min()))
    kp = V("knee_pad_L")
    put(("knee_pad_top_z", "knee_pad_bottom_z", "knee_pad_w"), lambda: (kp[:, 2].max(), kp[:, 2].min(), span(kp, 0)))
    put(("knee_pad_t",), lambda: float(np.median(np.linalg.norm(V("knee_pad_L", "outer") - V("knee_pad_L", "inner"),
                                                                axis=1))))
    put(("calf_shell_w", "calf_shell_d"), lambda: (lambda p: (span(p, 0), span(p, 1)))(sec("shin_L", 2, lm["calf_z"])))
    bo = left(V("boot"))
    put(("boot_top_z",), lambda: bo[:, 2].max())
    m["boot_cuff_h"] = d["boot_cuff_h"]
    put(("boot_shaft_w",), lambda: span(left(sec("boot", 2, lm["ankle"] + 4.0)), 0))
    put(("boot_l", "boot_w"), lambda: (span(bo[bo[:, 2] < 6], 1), span(bo[bo[:, 2] < 6], 0)))
    m["boot_rim_h"] = d["boot_rim_h"]
    put(("suit_t",), lambda: float(np.median(np.linalg.norm(V("trunk_tint") - info["trunk_tint"]["src"], axis=1))))
    put(("shell_t",), lambda: float(np.median(np.linalg.norm(V("thigh_L", "outer") - V("thigh_L", "inner"), axis=1))))
    by_construction = {"ring_glow_w", "wrist_glow_w", "boot_cuff_h", "boot_rim_h", "shoulder_band_in_x"}
    out = {}
    for k, spec_d in spec["dims"].items():
        v = m.get(k)
        row = {"spec": spec_d["cm"], "tol": spec_d["tol_cm"]}
        if v is None or (isinstance(v, float) and math.isnan(v)):
            row["built"], row["ok"] = None, False
        else:
            row["built"] = round(float(v), 2)
            row["ok"] = abs(float(v) - spec_d["cm"]) <= spec_d["tol_cm"] + 1e-6
        if k in by_construction:
            row["how"] = "by construction"
        out[k] = row
    return out


# ---------------------------------------------------------------------------------------------------------- export
def export(out: Path, arm, objs, heads) -> Path:
    bpy.ops.object.select_all(action="DESELECT")
    copies = []
    for o in objs.values():
        c = o.copy()
        c.data = o.data.copy()
        bpy.context.scene.collection.objects.link(c)
        copies.append(c)
    bpy.context.view_layer.objects.active = copies[0]
    for c in copies:
        c.select_set(True)
    bpy.ops.object.join()
    suit = bpy.context.view_layer.objects.active
    suit.name = "suit"
    bpy.ops.object.select_all(action="DESELECT")
    for o in (arm, suit, heads["axolotl"][0], heads["chameleon"][0]):
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    path = out / "suit_mesh.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_animations=False,
                              export_skins=True, export_morph=False, export_image_format="NONE",
                              export_apply=False, export_yup=True, export_tangents=True, export_normals=True,
                              export_texcoords=True)
    bpy.data.objects.remove(suit)
    return path


def main(argv) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", type=Path, required=True)
    ap.add_argument("--axolotl", type=Path, required=True)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--hem", type=float, default=None, help="the guard's hem z (cm), default the spec's")
    ap.add_argument("--guard-extra", type=float, default=0.0, help="cm added to the guard's standoff")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rep, objs, heads, arm, _ = build(args)
    bad = {k: v for k, v in rep["measured"].items() if not v["ok"]}
    log(f"measured {len(rep['measured'])} sizes, {len(bad)} outside tolerance: " +
        ", ".join(f"{k} {v['built']} (spec {v['spec']} +-{v['tol']})" for k, v in bad.items()))
    log("neck at rest " + json.dumps(rep["neck_rest"]))
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "suit.blend"))
    rep["mesh_glb"] = str(export(args.out, arm, objs, heads))
    (args.out / "build.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log("done")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
