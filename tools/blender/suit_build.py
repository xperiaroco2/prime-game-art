"""The suit's rough build (art #439, Gate 2), in headless Blender: a full-body replacement on the chameleon package's
skeleton (specs/suit_dims.toml), step C (2026-12-10): the suit's own smooth volumes, skinned by transfer.

- volumes (suit_loft.py): the trunk, the pelvis (the guard, down to a level hem) and both legs as one surface, a
  smooth bridge between the thighs under the hem; one loft per arm. Each station's section is body A's convex hull
  grown by the clearance and smoothed round and along the segment (no pectoral, buttock, groin or waist shape); the
  zones are face materials on its rings and columns; its weights are body A's at the nearest point, relaxed across
  each band;
- rigid: the neck ring and the wrist rings (from the numbers), the chest plate and the back unit (fitted to the trunk
  volume), the belt and buckle, the knee pads (on the legs' volume), one bone each;
- body A's surface moved out: the gloves (the v8 hand) and the boots.

Three flat materials: suit_tint, suit_dark, suit_glow. The heads: the chameleon's own head surface (its
*_static_skin), and the axolotl's, placed by its cut ring on body A's (the spec's [heads]) and re-bound to Neck and
Head.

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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suit_loft as L  # noqa: E402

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


def material(name: str, rgb, emit=None, rough: float = 0.55):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 8.0     # step E: a real emitter (the splice's GLOW_STRENGTH)
    return m


# ---------------------------------------------------------------------------------------------------------- objects
def crisp_edges(me, face_mat, dark: int, deg: float) -> int:
    """Step T (both critics: the ribs read as a blurry painted stripe): the normals split at every panel border (two
    faces of different materials) and, inside the `dark` panels, wherever two faces turn more than `deg` (the ribs'
    grooves), so the borders and the ribs shade crisp. Returns the sharp edges."""
    nf = len(me.polygons)
    fn = np.zeros(nf * 3)
    me.polygons.foreach_get("normal", fn)
    fn = fn.reshape(-1, 3)
    fm = np.asarray(face_mat, dtype=np.int64)
    ne = len(me.edges)
    ls = np.zeros(nf, dtype=np.int64)
    lt = np.zeros(nf, dtype=np.int64)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    le = np.zeros(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("edge_index", le)
    owner = np.repeat(np.arange(nf), lt)
    a, b = np.full(ne, -1), np.full(ne, -1)
    for e, f in zip(le, owner):
        if a[e] < 0:
            a[e] = f
        elif b[e] < 0:
            b[e] = f
    two = (a >= 0) & (b >= 0)
    sharp = np.zeros(ne, dtype=bool)
    ia, ib = a[two], b[two]
    cos = np.einsum("ij,ij->i", fn[ia], fn[ib])
    sharp[two] = (fm[ia] != fm[ib]) | ((fm[ia] == dark) & (fm[ib] == dark) & (cos < math.cos(math.radians(deg))))
    att = me.attributes.get("sharp_edge") or me.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
    att.data.foreach_set("value", sharp.tolist())
    me.update()
    return int(sharp.sum())


def make_obj(name, verts_cm, faces, arm, mats, face_mat=None, bone=None, groups=None, sharp=40.0, crisp=None):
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
    if crisp and crisp[1] and face_mat is not None:
        me["crisp_edges"] = crisp_edges(me, face_mat, int(crisp[0]), float(crisp[1]))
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


# ---------------------------------------------------------------------------------------------------------- volumes
def transfer(B, body_faces, pts) -> list[dict]:
    """Each point's weights from body A's surface at its nearest point (the face's corners interpolated)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    tree = BVHTree.FromPolygons([tuple(v) for v in B["co"]], body_faces)
    rows = []
    for p in pts:
        loc, _, fi, _ = tree.find_nearest(Vector(p))
        f = body_faces[fi]
        w = poly_3d_calc([Vector(B["co"][v]) for v in f], loc)
        row: dict = {}
        for v, a in zip(f, w):
            for g, x in B["groups"][v].items():
                row[g] = row.get(g, 0.0) + a * x
        rows.append(row)
    return rows


def skin(B, body_faces, verts, faces, free, fixed=None) -> list[dict]:
    """Transferred weights, relaxed on the free vertices (the bands), four influences each; `fixed` (vertex -> row)
    sets and holds some vertices' rows (the leg's front under a knee pad: its own bone)."""
    rows = transfer(B, body_faces, verts)
    free = np.asarray(free, dtype=bool).copy()
    for i, r in (fixed or {}).items():
        rows[i] = dict(r)
        free[i] = False
    names = sorted({k for r in rows for k in r})
    W = np.array([[r.get(k, 0.0) for k in names] for r in rows])
    W = L.harmonic(W, L.neighbours(len(verts), faces), np.asarray(free, dtype=bool))
    W = L.prune(W)
    return [{names[j]: float(W[i, j]) for j in np.nonzero(W[i])[0]} for i in range(len(W))]


def stations(a, b, step, marks) -> list[float]:
    """Stations from a to b (in that order) every `step`, plus the marks; none within 0.5 of a mark."""
    lo, hi = min(a, b), max(a, b)
    ms = {round(float(m), 3) for m in marks if lo - 1e-6 <= m <= hi + 1e-6} | {round(a, 3), round(b, 3)}
    grid = {round(float(v), 3) for v in np.arange(lo, hi + 1e-6, step) if all(abs(v - m) >= 0.5 for m in ms)}
    out = sorted(ms | grid)
    return out if a <= b else out[::-1]


def weld_outward(obj) -> None:
    """A lathed ring's seam (its profile's first and last point) welded, then its faces turned out (step F)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def outward(obj) -> None:
    """The faces turned to point out of their volume."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def slab(inner: np.ndarray, outer: np.ndarray):
    """A closed slab between two grids (rows x cols x 3) of the same shape: verts and quads."""
    r, c, _ = inner.shape
    verts = np.concatenate([outer.reshape(-1, 3), inner.reshape(-1, 3)])
    n = r * c

    def q(i, j):
        return i * c + j
    faces = []
    for i in range(r - 1):
        for j in range(c - 1):
            f = [q(i, j), q(i, j + 1), q(i + 1, j + 1), q(i + 1, j)]
            faces += [f, [v + n for v in reversed(f)]]
    rim = [q(0, j) for j in range(c)] + [q(i, c - 1) for i in range(1, r)] + \
          [q(r - 1, j) for j in range(c - 2, -1, -1)] + [q(i, 0) for i in range(r - 2, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        faces.append([b, a, a + n, b + n])
    return verts, faces


def ring_slab(rings_in: list, rings_out: list):
    """A closed band between inner and outer closed rings (stations x n x 3)."""
    s, n = len(rings_in), len(rings_in[0])
    verts = np.concatenate([np.concatenate(rings_out), np.concatenate(rings_in)])
    m = s * n
    faces = []
    for i in range(s - 1):
        a, b = list(range(i * n, i * n + n)), list(range((i + 1) * n, (i + 1) * n + n))
        faces += L.ring_faces(a, b)
        faces += [[v + m for v in reversed(f)] for f in L.ring_faces(a, b)]
    for i, sg in ((0, 1), (s - 1, -1)):
        a = list(range(i * n, i * n + n))
        for f in L.ring_faces(a, [v + m for v in a]):
            faces.append(f if sg > 0 else f[::-1])
    return verts, faces


# ---------------------------------------------------------------------------------------------------------- build
def glove_thin(arm, body, B, faces_idx, t: float, gv: dict):
    """Step E: the glove's offset per vertex (in shell()'s vertex order): t, thinned to half the distance (less
    0.02 cm) where some clip frame brings that part of the hand near another digit of the same hand, or a middle or end
    segment near the palm, so two touching digits do not overlap by twice the offset (part-check's tips)."""
    from mathutils.bvhtree import BVHTree
    polys = [B["polys"][i] for i in faces_idx]
    vids = np.array(sorted({v for p in polys for v in p}))
    pos = {int(v): i for i, v in enumerate(vids)}
    bones = arm.data.bones

    def digit(name):
        b, chain = bones.get(name), []
        while b is not None and not b.name.endswith("Hand"):
            chain.append(b.name)
            b = b.parent
        if b is None:
            return "arm", 0
        return (chain[-1], len(chain)) if chain else (b.name, 0)
    dg_, sg_ = [], []
    for v in vids:
        g = B["groups"][int(v)]
        k, n = digit(max(g, key=g.get)) if g else ("arm", 0)
        dg_.append(k)
        sg_.append(n)
    keys = sorted(set(dg_) - {"arm"})
    fall = {k: [] for k in keys}
    ffar = {k: [] for k in keys}
    for p in polys:
        loc = [pos[int(v)] for v in p]
        k = Counter(dg_[i] for i in loc).most_common(1)[0][0]
        if k == "arm":
            continue
        fall[k].append(loc)
        if min(sg_[i] for i in loc) >= 2:
            ffar[k].append(loc)
    side = {k: "L" if k.startswith("Left") else "R" for k in keys}
    palms = {side[k]: k for k in keys if k.endswith("Hand")}
    queries = []
    for i, (k, n) in enumerate(zip(dg_, sg_)):
        if k == "arm":
            queries.append([])
        elif n == 0:
            queries.append([(o, "far") for o in keys if side[o] == side[k] and o != k and ffar[o]])
        else:
            q = [(o, "all") for o in keys if side[o] == side[k] and o != k and not o.endswith("Hand")]
            if n >= 2 and side[k] in palms:
                q.append((palms[side[k]], "all"))
            queries.append(q)
    near = gv.get("glove_near_cm", 0.6)
    dmin = np.full(len(vids), np.inf)
    sc = bpy.context.scene
    ad = arm.animation_data or arm.animation_data_create()
    frames = 0
    for act in sorted(bpy.data.actions, key=lambda a: a.name):
        ad.action = act
        if hasattr(ad, "action_slot") and len(getattr(act, "slots", [])):
            ad.action_slot = act.slots[0]
        for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1, int(gv.get("glove_step", 3))):
            sc.frame_set(f)
            ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = ev.to_mesh()
            a = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", a)
            ev.to_mesh_clear()
            P = [tuple(x) for x in (a.reshape(-1, 3)[vids] / CM)]
            trees = {}
            for k in keys:
                trees[(k, "all")] = BVHTree.FromPolygons(P, fall[k]) if fall[k] else None
                trees[(k, "far")] = BVHTree.FromPolygons(P, ffar[k]) if ffar[k] else None
            for i, q in enumerate(queries):
                for key in q:
                    tr = trees[key]
                    if tr is None:
                        continue
                    hit = tr.find_nearest(P[i], near)
                    if hit[0] is not None and hit[3] < dmin[i]:
                        dmin[i] = hit[3]
            frames += 1
    ad.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    sc.frame_set(0)
    off = np.minimum(t, np.maximum(0.0, dmin / 2 - 0.02))
    nb = L.neighbours(len(vids), [[pos[int(v)] for v in p] for p in polys])
    sm = off.copy()
    for _ in range(3):
        sm = np.array([np.mean(sm[x]) if x else sm[i] for i, x in enumerate(nb)])
    off = np.minimum(off, sm)
    return off, {"frames": frames, "digits": keys, "thinned": int((off < t - 1e-3).sum()), "vertices": len(vids),
                 "min_cm": float(off.min()), "median_cm": float(np.median(off))}


def boot_volume(B, E, body_faces, d: dict, lm: dict, gv: dict, arm=None):
    """Step E: the boots as their own volumes, one loft per foot from level sections: body A's convex hull at each
    height + the clearance (so the toes sit in one smooth rounded toe box, no toe shape), smoothed round and along;
    a flat sole at z 0 (the floor contact unchanged), a sole rim band boot_rim_h tall standing boot_rim_proud_cm
    proud with a ledge over it, a cuff boot_cuff_h tall at the top standing boot_cuff_proud_cm proud, and a lip
    turning in from the cuff's top down inside the leg. Weights transferred from body A (Foot, Toes, LowerLeg) and
    relaxed a little over the foot, so the toe box blends Foot and Toes as one piece."""
    co = B["co"]
    top, rim = d["boot_top_z"], d["boot_rim_h"]
    cuff0 = top - d["boot_cuff_h"]
    clr0, shaft = gv.get("boot_clear_cm", 0.5), gv.get("boot_shaft_extra_cm", 0.4)
    cuffp, rimp = gv.get("boot_cuff_proud_cm", 0.3), gv.get("boot_rim_proud_cm", 0.2)
    zs = sorted({0.0, round(rim, 3), round(rim + 0.03, 3), round(cuff0 - 0.03, 3), round(cuff0, 3), round(top, 3),
                 *[round(float(z), 3) for z in np.arange(0.6, 6.01, gv.get("boot_station_cm", 0.6))
                   if abs(z - rim) > 0.1],
                 *[round(float(z), 3) for z in np.arange(7.0, cuff0 - 0.5, 1.5)],
                 *[round(float(z), 3) for z in np.arange(cuff0 + 1.0, top - 0.5, 1.0)]})
    zs = np.array(zs)
    nb_ = int(gv.get("boot_angles", 96))
    th_b = np.linspace(-math.pi, math.pi, nb_, endpoint=False)
    V, F, rep = [], [], {}
    n0 = 0
    for s, sg in (("L", 1), ("R", -1)):
        hs, cs = [], []
        for z in list(zs) + [top - 2.0]:
            # the sole and its rim band: the footprint (the foot's cuts up to 1.8 cm in one hull), a flat sole
            # step F: the toe box raised: a level's section is the union of the foot's cuts from it down to
            # boot_toe_lift_cm under it (eased out from 6 to 12 cm up), so the toe box's top stands that much over
            # the toes and rounds off, not a flat slipper
            lift = gv.get("boot_toe_lift_cm", 0.0) * (1.0 - float(L.smoothstep((z - 6.0) / 6.0)))
            zz = [0.35, 0.8, 1.2, 1.8] if z <= rim + 0.05 else                 [float(z)] + [float(z) - j * 0.3 for j in range(1, int(lift / 0.3) + 1) if float(z) - j * 0.3 >= 0.35]
            p = np.vstack([L.plane_cut(co, E, 2, z_)[:, :2] for z_ in zz])
            p = p[(p[:, 0] * sg > 0) & (np.abs(p[:, 0]) < 30)]
            hs.append(L.hull2(p))
            cs.append(hs[-1].mean(axis=0))
        lip_h, lip_c = hs.pop(), cs.pop()
        cs = L.gauss_along(np.array(cs), 1.0)
        base = clr0 + shaft * L.smoothstep((zs - lm["ankle"]) / 2.0)
        need = np.array([L.radial(L.offset_hull(h, b), c, th_b) for h, b, c in zip(hs, base, cs)])
        Rr = L.smooth_along(np.array([L.smooth_round(r, int(gv.get("boot_harmonics", 10))) for r in need]), need, 1.0)
        Rr += (np.where(zs <= rim + 1e-6, rimp, 0.0) + np.where(zs >= cuff0 - 1e-6, cuffp, 0.0))[:, None]
        rings = []
        for i, z in enumerate(zs):
            ring = np.stack([cs[i][0] + Rr[i] * np.cos(th_b), cs[i][1] + Rr[i] * np.sin(th_b), np.full(nb_, z)], 1)
            rings.append(ring)
        # the lip: the cuff's top turned in to the leg's hull + lip_clear_cm, then down boot_lip_cm inside the leg
        lc = gv.get("boot_lip_clear_cm", 0.3)
        r_top = L.radial(L.offset_hull(hs[-1], lc), cs[-1], th_b)
        rings.append(np.stack([cs[-1][0] + r_top * np.cos(th_b), cs[-1][1] + r_top * np.sin(th_b), np.full(nb_, top)], 1))
        r_lip = L.radial(L.offset_hull(lip_h, lc), lip_c, th_b)
        rings.append(np.stack([lip_c[0] + r_lip * np.cos(th_b), lip_c[1] + r_lip * np.sin(th_b),
                               np.full(nb_, top - 2.0)], 1))
        for i in range(len(rings) - 1):
            F += L.ring_faces(list(range(n0 + i * nb_, n0 + (i + 1) * nb_)),
                              list(range(n0 + (i + 1) * nb_, n0 + (i + 2) * nb_)))
        c0 = n0 + len(rings) * nb_
        for k in range(nb_):
            F.append([c0, n0 + (k + 1) % nb_, n0 + k])
        V += rings + [np.array([[cs[0][0], cs[0][1], 0.0]])]
        n0 = c0 + 1
        R0 = rings[0]
        rep[s] = {"len": float(np.ptp(R0[:, 1])), "width": float(np.ptp(R0[:, 0])), "stations": len(zs),
                  "toe_box_min_clear_cm": float((Rr - need)[zs < 6].min() + clr0)}
    V = np.concatenate(V)
    rows = transfer(B, body_faces, V)
    names = sorted({k for r in rows for k in r})
    W = np.array([[r.get(k, 0.0) for k in names] for r in rows])
    tw = {}
    if arm is not None and gv.get("boot_toe_blend_cm", 0.0) > 0:
        # step F: under the ankle the boot's weights by position along its foot: Foot behind the Toes joint, Toes
        # ahead of it, blended over +- boot_toe_blend_cm round the joint; blended into the transferred weights from
        # 1 to 4 cm over the ankle
        for col in [f"{sd}{b}" for sd in ("Left", "Right") for b in ("Foot", "Toes")]:
            if col not in names:
                names.append(col)
                W = np.hstack([W, np.zeros((len(W), 1))])
        bl = gv["boot_toe_blend_cm"]
        a_ = L.smoothstep((V[:, 2] - (lm["ankle"] + 1.0)) / 3.0)
        for sd, sg in (("Left", 1), ("Right", -1)):
            fh = np.array(arm.data.bones[sd + "Foot"].head_local) / CM
            jh = np.array(arm.data.bones[sd + "Toes"].head_local) / CM
            u = (jh - fh)[:2] / np.linalg.norm((jh - fh)[:2])
            sel = V[:, 0] * sg > 0
            t_ = L.smoothstep(((V[sel, :2] - jh[:2]) @ u + bl) / (2 * bl))
            P = np.zeros((int(sel.sum()), len(names)))
            P[:, names.index(sd + "Foot")] = 1.0 - t_
            P[:, names.index(sd + "Toes")] = t_
            W[sel] = (1.0 - a_[sel, None]) * P + a_[sel, None] * W[sel]
            tw[sd] = {"foot_head": fh.round(2).tolist(), "toes_head": jh.round(2).tolist(), "blend_cm": bl}
    elif int(gv.get("boot_relax_iters", 0)):
        W = L.harmonic(W, L.neighbours(len(V), F), V[:, 2] < lm["ankle"] + 2.0, iters=int(gv["boot_relax_iters"]))
    W = L.prune(W)
    rep["toe_weights"] = tw
    rep["rows"] = [{names[j]: float(W[i, j]) for j in np.nonzero(W[i])[0]} for i in range(len(W))]
    return V, F, rep


def boot_chunky(B, E, d: dict, lm: dict, gv: dict):
    """Step G: a chunky boot per foot, one piece over the hidden foot: level sections from z 0 to the boot's top, each
    the footprint (the foot's cuts up to 2 cm in one hull, + boot_g_clear_cm) blended into the shaft (a circle round
    the ankle, at least boot_g_shaft_r_cm) by a superellipse in height (boot_g_dome_cm, boot_g_dome_pow): a rounded
    toe box and heel, no toe shape; every section at least the foot's own hull there + the clearance; rounded by
    boot_g_harmonics; a sole band boot_g_sole_cm tall boot_g_rim_proud_cm proud with a ledge over it, a cuff band at
    the top and a lip turning in inside the leg. Weights: Foot up to the ankle + boot_g_leg_from_cm, LowerLeg from the
    ankle + boot_g_leg_to_cm (a rigid foot part, the shaft follows the shin)."""
    co = B["co"]
    top, cuff_h = d["boot_top_z"], d["boot_cuff_h"]
    cuff0 = top - cuff_h
    clr, rmin = gv["boot_g_clear_cm"], gv["boot_g_shaft_r_cm"]
    Hf, pw = gv["boot_g_dome_cm"], gv["boot_g_dome_pow"]
    sole, rimp = gv["boot_g_sole_cm"], gv["boot_g_rim_proud_cm"]
    cuffp = gv.get("boot_cuff_proud_cm", 0.3)
    H = bool(gv.get("step_h"))
    extra = []
    if H:
        sole, rimp = gv.get("boot_h_sole_cm", sole), gv.get("boot_h_rim_proud_cm", rimp)
        Hf = gv["boot_h_vamp_cm"]
        extra = [round(float(z), 3) for z in np.arange(gv["boot_h_box_cm"] - gv["boot_h_nose_cm"],
                                                        gv["boot_h_box_cm"] + 0.01, 0.25)]
    zs = sorted({0.0, 0.3, sole - 0.05, sole, sole + 0.25, cuff0 - 0.25, cuff0, top, *extra,
                 *[round(float(z), 3) for z in np.arange(0.6, sole - 0.1, 0.6)],
                 *[round(float(z), 3) for z in np.arange(sole + 0.6, Hf + 1.0, 0.5)],
                 *[round(float(z), 3) for z in np.arange(Hf + 1.5, cuff0 - 0.5, 1.5)],
                 *[round(float(z), 3) for z in np.arange(cuff0 + 1.0, top - 0.5, 1.0)]})
    zs = np.array(zs)
    nb_ = int(gv.get("boot_angles", 96))
    th_b = np.linspace(-math.pi, math.pi, nb_, endpoint=False)
    V, F, rep, Z = [], [], {}, []
    n0 = 0
    for s, sg in (("L", 1), ("R", -1)):
        def cut_at(zz):
            p = np.vstack([L.plane_cut(co, E, 2, z_)[:, :2] for z_ in zz])
            return p[(p[:, 0] * sg > 0) & (np.abs(p[:, 0]) < 30)]
        foot = L.offset_hull(L.hull2(cut_at([0.35, 0.8, 1.2, 1.8, 2.4])), clr)
        cf = foot.mean(axis=0)
        ank = L.hull2(cut_at([lm["ankle"] + 2.0]))
        ca = ank.mean(axis=0)
        r_sh = max(rmin, float(L.radial(L.offset_hull(ank, clr), ca, th_b).max()))
        rings, need_min = [], []
        if H:
            # step H: the concept's boot. The footprint a full superellipse round the foot (boot_h_pow) at least its
            # hull + boot_h_end_clear_cm, rounded; in side view a tall round toe box (boot_h_box_cm, its nose
            # boot_h_nose_cm), the instep rising to the shaft at boot_h_vamp_cm, the heel easing in over
            # boot_h_heel_cm; across, the footprint drawn in to the shaft from half the box's height to the vamp.
            # Each section the convex hull of the clipped footprint, the shaft's circle and the foot's own cut there +
            # boot_h_foot_clear_cm (the toe check); then rounded, the sole's rim and the cuff added
            dirs = np.stack([np.cos(th_b), np.sin(th_b)], axis=1)
            raw = L.hull2(cut_at([0.35, 0.8, 1.2, 1.8, 2.4]))
            ec, sc_ = gv["boot_h_end_clear_cm"], gv["boot_h_side_clear_cm"]
            x0_, x1_ = float(raw[:, 0].min()), float(raw[:, 0].max())
            y0_, y1_ = float(raw[:, 1].min()), float(raw[:, 1].max())
            cfp = np.array([(x0_ + x1_) / 2, (y0_ + y1_) / 2])
            hw = (x1_ - x0_) / 2 + sc_
            rfp = L.superellipse_radial(th_b, (y1_ - y0_) / 2 + ec, (y1_ - y0_) / 2 + ec, hw, gv["boot_h_pow"])
            rh_ = L.radial(L.offset_hull(raw, ec), cfp, th_b)
            # H2: the full superellipse only over the toe (front) half, the heel the foot's own hull
            wf_ = L.smoothstep(-np.sin(th_b) * gv.get("boot_h_front_sharp", 3.0))
            rfp = rh_ + wf_ * np.maximum(rfp - rh_, 0.0)
            hb_ = int(gv.get("boot_h_harmonics", gv["boot_g_harmonics"]))
            rfp = L.smooth_round(rfp, hb_)
            fp = cfp + rfp[:, None] * dirs
            shaft = ca + r_sh * dirs
            box, nose, vamp = gv["boot_h_box_cm"], gv["boot_h_nose_cm"], gv["boot_h_vamp_cm"]
            fr, bk = L.boot_reach(zs, float(fp[:, 1].min()), float(fp[:, 1].max()), float(ca[1] - r_sh),
                                  float(ca[1] + r_sh), box, nose, vamp, gv["boot_h_heel_cm"])
            bumps = 0
            for z, f_, b_ in zip(zs, fr, bk):
                zw_ = gv.get("boot_h_draw_from_cm", box / 2)
                ws = 1.0 - (1.0 - min(1.0, r_sh / hw)) * float(L.smoothstep((z - zw_) / (vamp - zw_)))
                sec = L.boot_section(fp, shaft, float(f_), float(b_), float(ca[0]), ws)
                if z > 0.4:
                    own = cut_at([z])
                    if len(own) >= 3:
                        sec2 = L.hull2(np.vstack([sec, L.offset_hull(L.hull2(own), gv["boot_h_foot_clear_cm"])]))
                        bumps += int(len(sec2) != len(sec) or not np.allclose(sec2, sec))
                        sec = sec2
                c = sec.mean(axis=0)
                R_ = L.smooth_round(L.radial(sec, c, th_b), hb_)
                R_ = R_ + (rimp if z <= sole + 1e-6 else 0.0) + (cuffp if z >= cuff0 - 1e-6 else 0.0)
                rings.append(np.stack([c[0] + R_ * np.cos(th_b), c[1] + R_ * np.sin(th_b), np.full(nb_, z)], 1))
        for z in ([] if H else zs):
            u = min(1.0, z / Hf)
            t = 1.0 - (1.0 - u ** pw) ** (1.0 / pw)             # 0 at the sole, 1 at the dome's top
            c = (1 - t) * cf + t * ca
            R_ = (1 - t) * L.radial(foot, c, th_b) + t * r_sh
            if z > 0.4:
                own = cut_at([z] + ([z - 1.0] if z > 1.4 else []))
                if len(own) >= 3:
                    R_ = np.maximum(R_, L.radial(L.offset_hull(L.hull2(own), clr), c, th_b))
            R_ = L.smooth_round(R_, int(gv["boot_g_harmonics"]))
            R_ = R_ + (rimp if z <= sole + 1e-6 else 0.0) + (cuffp if z >= cuff0 - 1e-6 else 0.0)
            rings.append(np.stack([c[0] + R_ * np.cos(th_b), c[1] + R_ * np.sin(th_b), np.full(nb_, z)], 1))
        # the lip: the cuff's top turned in to the leg's hull + 0.3, then 2 cm down inside the leg
        for zl_, zc_ in ((top, top), (top - 2.0, top - 2.0)):
            lh = L.offset_hull(L.hull2(cut_at([zc_])), gv.get("boot_lip_clear_cm", 0.3))
            lc = lh.mean(axis=0)
            r_ = L.radial(lh, lc, th_b)
            rings.append(np.stack([lc[0] + r_ * np.cos(th_b), lc[1] + r_ * np.sin(th_b), np.full(nb_, zl_)], 1))
        for i in range(len(rings) - 1):
            F += L.ring_faces(list(range(n0 + i * nb_, n0 + (i + 1) * nb_)),
                              list(range(n0 + (i + 1) * nb_, n0 + (i + 2) * nb_)))
        c0 = n0 + len(rings) * nb_
        for k in range(nb_):
            F.append([c0, n0 + (k + 1) % nb_, n0 + k])
        R0 = rings[0]
        V += rings + [np.array([[R0[:, 0].mean(), R0[:, 1].mean(), 0.0]])]
        n0 = c0 + 1
        rep[s] = {"len": float(np.ptp(R0[:, 1])), "width": float(np.ptp(R0[:, 0])), "stations": len(zs),
                  "shaft_r": r_sh, **({"foot_bumps": bumps} if H else {})}
    V = np.concatenate(V)
    a_ = L.smoothstep((V[:, 2] - (lm["ankle"] + gv["boot_g_leg_from_cm"])) /
                      (gv["boot_g_leg_to_cm"] - gv["boot_g_leg_from_cm"]))
    rows = []
    for v, w in zip(V, a_):
        sd = "Left" if v[0] > 0 else "Right"
        w = float(w)
        rows.append({sd + "Foot": 1.0 - w} if w < 1e-4 else {sd + "LowerLeg": 1.0} if w > 1 - 1e-4 else
                    {sd + "Foot": 1.0 - w, sd + "LowerLeg": w})
    rep["rows"] = rows
    rep["toe_weights"] = {"rigid": "Foot", "leg_from_cm": gv["boot_g_leg_from_cm"], "leg_to_cm": gv["boot_g_leg_to_cm"]}
    return V, F, rep


def boot_i(B, E, d: dict, lm: dict, gv: dict, arm):
    """Step I: each boot its own closed mesh lofted from the concept's profiles, not derived from the foot's shape
    (the foot is hidden inside; nothing of it shows). Scaled to the foot: its length is the foot's hull + boot_i_end_cm
    at the toe and the heel, its plan a rounded toe no wider than the ball (the hull's half-width + boot_i_wall_cm),
    straight to the heel (boot_i_heel_share of it), the heel's end round. Its side profile: the toe's front face,
    a nose of radius boot_i_nose_cm onto a tall box (boot_i_box_cm) rising boot_i_box_rise_cm to boot_i_box_len share
    of the length, the instep easing up to boot_i_vamp_cm at the shaft's front; across, the top rounded by
    boot_i_round_cm. The shaft a straight ellipse round the shin's axis (body A's cuts at the ankle + 2 and the top - 2,
    their half-sizes + boot_i_shaft_clear_cm), from the sole to the top; each level section the hull of the foot part
    and the shaft. A sole band (boot_h_sole_cm, its lip boot_h_rim_proud_cm), a cuff band and the lip turning in at the
    top. Weights as step G (rigid on Foot, the shaft blended to LowerLeg). I2: each boot is drawn in its foot's own
    frame (the Foot joint to the Toes joint on the floor its forward axis), so a toed-out foot gets a boot along it,
    not a wide world-aligned blob."""
    co = B["co"]
    top, cuff_h = d["boot_top_z"], d["boot_cuff_h"]
    cuff0 = top - cuff_h
    sole, rimp = gv["boot_h_sole_cm"], gv["boot_h_rim_proud_cm"]
    cuffp = gv.get("boot_cuff_proud_cm", 0.3)
    box, nose, vamp = gv["boot_i_box_cm"], gv["boot_i_nose_cm"], gv["boot_i_vamp_cm"]
    rc = gv["boot_i_round_cm"]
    zs = sorted({0.0, 0.3, sole - 0.05, sole, sole + 0.25, cuff0 - 0.25, cuff0, top,
                 *[round(float(z), 3) for z in np.arange(0.6, sole - 0.1, 0.6)],
                 *[round(float(z), 3) for z in np.arange(sole + 0.5, box - nose, 0.5)],
                 *[round(float(z), 3) for z in np.arange(box - nose, vamp + 1.01, 0.2)],
                 *[round(float(z), 3) for z in np.arange(vamp + 1.5, cuff0 - 0.5, 1.5)],
                 *[round(float(z), 3) for z in np.arange(cuff0 + 1.0, top - 0.5, 1.0)]})
    zs = np.array(zs)
    nb_ = int(gv.get("boot_angles", 96))
    th_b = np.linspace(-math.pi, math.pi, nb_, endpoint=False)
    hb_ = int(gv["boot_i_harmonics"])
    V, F, rep = [], [], {}
    n0 = 0
    for s, sg in (("L", 1), ("R", -1)):
        side = "Left" if sg > 0 else "Right"
        o_ = np.array(arm.data.bones[side + "Foot"].head_local[:2]) / CM
        fw = np.array(arm.data.bones[side + "Toes"].head_local[:2]) / CM - o_
        e2 = -fw / np.linalg.norm(fw)                   # the foot's back (+y in its frame), the toe toward -y
        e1 = np.array([e2[1], -e2[0]])

        def to_l(P):
            return np.stack([(P - o_) @ e1, (P - o_) @ e2], axis=1)

        def to_w(P):
            return o_ + P[:, :1] * e1 + P[:, 1:2] * e2

        def cut_at(zz):
            p = np.vstack([L.plane_cut(co, E, 2, z_)[:, :2] for z_ in zz])
            return to_l(p[(p[:, 0] * sg > 0) & (np.abs(p[:, 0]) < 30)])
        raw = L.hull2(cut_at([0.35, 0.8, 1.2, 1.8, 2.4]))
        x0_, x1_ = float(raw[:, 0].min()), float(raw[:, 0].max())
        cx = (x0_ + x1_) / 2
        y_toe, y_heel = float(raw[:, 1].min()) - gv["boot_i_end_cm"], float(raw[:, 1].max()) + gv["boot_i_end_cm"]
        Lb = y_heel - y_toe
        # I4: no wider than the concept's boot (boot_i_max_half_w_cm): the alien foot (about 20 cm) is wider than the
        # concept's boot; it is hidden inside and does not render
        w_ball = min((x1_ - x0_) / 2 + gv["boot_i_wall_cm"], gv["boot_i_max_half_w_cm"])
        w_heel = w_ball * gv["boot_i_heel_share"]
        y_ball = y_toe + gv["boot_i_ball_share"] * Lb
        # the shaft: a straight ellipse along the shin's axis
        lo_, hi_ = L.hull2(cut_at([lm["ankle"] + 2.0])), L.hull2(cut_at([top - 2.0]))
        c_lo, c_hi = (lo_.min(0) + lo_.max(0)) / 2, (hi_.min(0) + hi_.max(0)) / 2
        ax = float(np.ptp(hi_[:, 0])) / 2 + gv["boot_i_shaft_clear_cm"]
        ay = float(np.ptp(hi_[:, 1])) / 2 + gv["boot_i_shaft_clear_cm"]
        z_lo, z_hi = lm["ankle"] + 2.0, top - 2.0

        def shaft_c(z):
            t_ = (z - z_lo) / (z_hi - z_lo)
            return c_lo + (c_hi - c_lo) * t_
        ys = np.linspace(y_toe, y_heel, 241)
        hw = L.boot_plan_half_w(ys, y_toe, y_ball, y_heel, w_ball, w_heel, gv["boot_i_toe_pow"])
        y_inst_end = float(shaft_c(vamp)[1]) - ay
        hp = L.boot_side_top(ys, y_toe, box, nose, y_toe + gv["boot_i_box_len"] * Lb, gv["boot_i_box_rise_cm"],
                             y_inst_end, vamp)
        # I5: the instep narrows to the shaft (a smoothstep from the box's end to the shaft's front), so the box's top
        # is not a wide shelf running back to the shaft
        t_in = L.smoothstep((ys - (y_toe + gv["boot_i_box_len"] * Lb)) / max(y_inst_end - y_toe -
                                                                             gv["boot_i_box_len"] * Lb, 1e-6))
        hw = hw + (np.minimum(hw, max(ax, w_heel)) - hw) * t_in
        ell = np.stack([ax * np.cos(th_b), ay * np.sin(th_b)], 1)
        rings = []
        for z in zs:
            sh = shaft_c(min(max(z, z_lo - 4.0), top)) + ell if z >= sole else None
            sec = L.boot_level(float(z), ys, cx, hw, hp, rc, sh)
            c = (sec.min(0) + sec.max(0)) / 2
            R_ = L.smooth_round(L.radial(sec, c, th_b), hb_)
            R_ = R_ + (rimp if z <= sole + 1e-6 else 0.0) + (cuffp if z >= cuff0 - 1e-6 else 0.0)
            R_ = R_ - (gv.get("boot_i_bottom_in_cm", 0.25) if z < 1e-6 else 0.0)
            xy_ = to_w(np.stack([c[0] + R_ * np.cos(th_b), c[1] + R_ * np.sin(th_b)], 1))
            rings.append(np.column_stack([xy_, np.full(nb_, z)]))
        # the lip: the cuff's top turned in to the leg's hull + 0.3, then 2 cm down inside the leg
        for zc_ in (top, top - 2.0):
            lh = L.offset_hull(L.hull2(cut_at([zc_])), gv.get("boot_lip_clear_cm", 0.3))
            lc = lh.mean(axis=0)
            r_ = L.radial(lh, lc, th_b)
            xy_ = to_w(np.stack([lc[0] + r_ * np.cos(th_b), lc[1] + r_ * np.sin(th_b)], 1))
            rings.append(np.column_stack([xy_, np.full(nb_, zc_)]))
        for i in range(len(rings) - 1):
            F += L.ring_faces(list(range(n0 + i * nb_, n0 + (i + 1) * nb_)),
                              list(range(n0 + (i + 1) * nb_, n0 + (i + 2) * nb_)))
        c0 = n0 + len(rings) * nb_
        for k in range(nb_):
            F.append([c0, n0 + (k + 1) % nb_, n0 + k])
        R0 = rings[0]
        V += rings + [np.array([[R0[:, 0].mean(), R0[:, 1].mean(), 0.0]])]
        n0 = c0 + 1
        rep[s] = {"len": round(Lb, 2), "ball_half_w": round(w_ball, 2), "shaft_half": [round(ax, 2), round(ay, 2)],
                  "stations": len(zs), "y_toe": round(y_toe, 2), "y_heel": round(y_heel, 2),
                  "toe_out_deg": round(math.degrees(math.atan2(-fw[0] * sg, -fw[1])), 1)}
    V = np.concatenate(V)
    a_ = L.smoothstep((V[:, 2] - (lm["ankle"] + gv["boot_g_leg_from_cm"])) /
                      (gv["boot_g_leg_to_cm"] - gv["boot_g_leg_from_cm"]))
    rows = []
    for v, w in zip(V, a_):
        sd = "Left" if v[0] > 0 else "Right"
        w = float(w)
        rows.append({sd + "Foot": 1.0 - w} if w < 1e-4 else {sd + "LowerLeg": 1.0} if w > 1 - 1e-4 else
                    {sd + "Foot": 1.0 - w, sd + "LowerLeg": w})
    rep["rows"] = rows
    rep["toe_weights"] = {"rigid": "Foot", "leg_from_cm": gv["boot_g_leg_from_cm"], "leg_to_cm": gv["boot_g_leg_to_cm"]}
    return V, F, rep


def neck_fit(B, E, d: dict, gv: dict, cy0: float) -> dict:
    """Step I: the neck ring's opening fitted to body A's neck (suit_loft.neck_fit)."""
    return L.neck_fit(B["co"], E, d, gv, cy0)


def ring_top_in(B, E, a: float, b: float, cy: float, z1: float, gap: float, wall: float) -> float:
    """Step J: how far the ring's opening is drawn in at its top (suit_loft.ring_top_in)."""
    return L.ring_top_in(B["co"], E, a, b, cy, z1, gap, wall)


def build(args) -> dict:
    spec = tomllib.loads(args.spec.read_text(encoding="utf-8"))
    d = {k: v["cm"] for k, v in spec["dims"].items()}
    lm = spec["body"]["landmarks_cm"]
    g2 = spec["gate2"]
    gv = g2["volumes"]
    hem = float(args.hem) if args.hem else d["guard_hem_z"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm, body = load(args.glb)
    mats = [m.name for m in body.data.materials]
    head_mi = next(i for i, n in enumerate(mats) if n.endswith("_static_skin"))
    heads = {"chameleon": head_copy(body, head_mi, arm, "head_chameleon", None, None)}
    cut(body, head_mi, [((0, 0, d["boot_top_z"]), (0, 0, 1)), ((d["glove_cuff_x"], 0, 0), (1, 0, 0)),
                        ((-d["glove_cuff_x"], 0, 0), (1, 0, 0)), ((0, 0, lm["ankle"]), (0, 0, 1)),
                        ((0, 0, d["boot_rim_h"]), (0, 0, 1)), ((0, 0, d["boot_top_z"] - d["boot_cuff_h"]), (0, 0, 1))])
    B = arrays(body)
    G = bool(gv.get("step_g", False))                        # step G: the concept image is the target
    tint = material("suit_tint", tuple(gv["tint_rgb"]) if G and "tint_rgb" in gv else (0.42, 0.045, 0.04),
                    rough=gv.get("tint_roughness", 0.55) if G else 0.55)
    dark = material("suit_dark", (0.032, 0.032, 0.036))
    glove_m = material("suit_glove", tuple(gv.get("glove_rgb", (0.032, 0.032, 0.036))), rough=gv.get("glove_rough", 0.6))
    glow = material("suit_glow", (0.95, 0.80, 0.46), emit=(0.95, 0.80, 0.46))
    co, cen = B["co"], B["cen"]
    is_body = B["mat"] != head_mi
    body_faces = [list(p) for i, p in enumerate(B["polys"]) if is_body[i]]
    E = L.edges_of(body_faces)
    ring_cy = spec["heads"]["ring_centre_y"]
    I = bool(gv.get("step_i"))
    rep_i = {}
    if I:
        # step I: the ring (and the collar under it) lowered onto the shoulders' slope, the neck showing over it;
        # the opening fitted to body A's neck there. The knee pads centred on the knee joint and larger.
        drop = d["ring_top_z"] - gv["ring_i_top_z"]
        collar_in = d["collar_top_z"] - d["ring_bottom_z"]          # the collar rises this far inside the ring
        d["ring_top_z"] = gv["ring_i_top_z"]
        d["ring_bottom_z"] = gv["ring_i_top_z"] - gv["ring_i_h_cm"]
        d["collar_top_z"] = d["ring_bottom_z"] + collar_in
        d["chest_plate_top_z"] -= drop
        nf = neck_fit(B, E, d, gv, ring_cy)
        d.update(nf["dims"])
        ring_cy = nf["cy"]
        kz = float(arm.data.bones["LeftLowerLeg"].head_local[2]) / CM
        kh = (d["knee_pad_top_z"] - d["knee_pad_bottom_z"]) * gv["knee_i_scale"] / 2
        d["knee_pad_top_z"], d["knee_pad_bottom_z"] = kz + kh + gv["knee_i_up_cm"], kz - kh + gv["knee_i_up_cm"]
        d["knee_pad_w"] *= gv["knee_i_scale"]
        rep_i = {"ring": {k: round(float(d[k]), 2) for k in ("ring_top_z", "ring_bottom_z", "collar_top_z",
                                                              "ring_inner_w", "ring_inner_d", "ring_outer_w",
                                                              "ring_outer_d")},
                 "ring_cy": round(ring_cy, 2), "ring_scale": round(nf["scale"], 3), "neck_cut": nf["neck_half"],
                 "knee_joint_z": round(kz, 2), "knee_pad": [round(d["knee_pad_bottom_z"], 2),
                                                            round(d["knee_pad_top_z"], 2), round(d["knee_pad_w"], 2)]}
        log("step I " + json.dumps(rep_i))
    st = d["suit_t"]
    objs, info, rep = {}, {}, {}

    # ---- the trunk and the pelvis: one loft of level rings from the hem up to the collar's top
    N = int(gv["trunk_angles"])
    th = -math.pi / 2 + 2 * math.pi * np.arange(N) / N      # k 0 the front centre, N/4 the left side (+x), N/2 the back
    cap_z = lm["armpit"] - 3.0
    ps = L.plane_cut(co, E, 2, cap_z)
    cap = float(np.abs(ps[np.abs(ps[:, 0]) < 30, 0]).max())
    zt = np.array(stations(hem, d["collar_top_z"], gv["step_cm"],
                           [d["belt_bottom_z"], d["belt_top_z"], d["chest_plate_bottom_z"], d["chest_plate_top_z"],
                            d["belt_bottom_z"] - gv.get("belt_round_cm", 1.5),
                            d["belt_bottom_z"] - 0.5 * gv.get("belt_round_cm", 1.5),
                            lm["armpit"] + 4, cap_z, d["ring_bottom_z"] - 1.5] +
                           # step G: four rings a rib over the side panels and the strap
                           ([float(z) for z in np.arange(hem + 0.4, d["chest_plate_top_z"] - 0.3,
                                                         gv["rib_pitch_cm"] / 4)] + [hem + 0.25] if G else [])))
    # step D: each station body A's convex hull + the clearance, smoothed along the axis over sigma_cm (no pectoral or
    # shoulder-blade bump survives); the pelvis guard (belt bottom .. hem) one section, a straight tube; the belt's
    # rings the cone from the trunk's ring at the belt's top to the tube; in front view the trunk never wider going
    # down from the armpit to the belt, the tube no wider than the trunk at the armpit (its x squeezed, reported).
    secs = []
    for z in zt:
        p = L.plane_cut(co, E, 2, z)[:, :2]
        p = p[np.abs(p[:, 0]) <= (30.0 if z < cap_z else cap)]
        secs.append(np.vstack([p, p * [-1, 1]]))              # symmetric
    bb, btp = d["belt_bottom_z"], d["belt_top_z"]
    g_in = zt < bb - 1e-6
    belt_in = (zt >= bb - 1e-6) & (zt <= btp + 1e-6)
    up_in = zt > btp + 1e-6
    tube = L.offset_hull(L.hull2(np.vstack([s_ for s_, g_ in zip(secs, g_in) if g_])), gv["guard_clear_cm"])
    hulls = [tube if g_ else L.offset_hull(L.hull2(s_), st) for s_, g_ in zip(secs, g_in)]
    cy = np.array([(h[:, 1].min() + h[:, 1].max()) / 2 for h in hulls])
    cy[up_in] = L.gauss_z(zt[up_in], cy[up_in, None], gv["trunk_sigma_cm"])[:, 0]
    cy[belt_in | g_in] = cy[g_in][0]
    need = np.array([L.radial(h, (0.0, c), th) for h, c in zip(hulls, cy)])
    R0 = np.array([L.smooth_round(r, int(gv["trunk_harmonics"])) for r in need])
    R = R0.copy()
    R[up_in] = L.smooth_lift(zt[up_in], R0[up_in], need[up_in], gv["trunk_sigma_cm"])
    # the collar keeps its own sections (inside the ring's outer wall): the smoothing eases out over the plate's top 3 cm
    wc = L.smoothstep((zt - (d["chest_plate_top_z"] - 3.0)) / 3.0)[:, None]
    R = np.where(up_in[:, None], (1 - wc) * R + wc * R0, R)
    R = np.maximum(R, R[:, (-np.arange(N)) % N])               # left and right the same
    # step E: the belt a straight band, body A's hull over the belt's height + suit_t; the trunk tapers into its top
    # (never wider than the band + belt_taper per cm above it), the tube's top edge rolls into its bottom (below)
    hb = L.offset_hull(L.hull2(np.vstack([s_ for s_, b_ in zip(secs, belt_in) if b_])), st)
    Rb = L.smooth_round(L.radial(hb, (0.0, float(cy[belt_in][0])), th), int(gv["trunk_harmonics"]))
    Rb = np.maximum(Rb, Rb[(-np.arange(N)) % N])
    R[belt_in] = Rb
    for i in np.where(up_in)[0]:
        R[i] = np.minimum(R[i], Rb + (zt[i] - btp) * gv.get("belt_taper", 0.6))
    TP = np.stack([R * np.cos(th)[None], cy[:, None] + R * np.sin(th)[None], np.repeat(zt[:, None], N, 1)], axis=2)
    inside_body = float(np.maximum(need[up_in] - R[up_in], 0).max())
    # front view: the half-width from the armpit down to the belt's top never grows; the tube no wider than the armpit
    W = TP[:, :, 0].max(axis=1)
    ia = int(np.argmin(np.abs(zt - lm["armpit"])))
    run = np.where(up_in & (zt <= zt[ia] + 1e-6))[0][::-1]          # from the armpit down
    sx = np.ones(len(zt))
    sx[run] = L.monotone_width(W[run]) / W[run]
    w_arm = float(W[ia])
    s_g = min(1.0, w_arm / float(W[g_in].max()))
    sx[g_in] = s_g
    TP[:, :, 0] *= sx[:, None]
    sx[belt_in] = 1.0
    TP[belt_in, :, 0] = (Rb * np.cos(th))[None]
    ib_ = np.where(belt_in)[0]
    ib0 = int(ib_[np.argmin(zt[ib_])])
    # step F: no drum. The guard is one surface with the trunk through the belt: from the belt's bottom ring (the
    # belt's inner band) it flares down to the hem ring (the step D tube's, so the hip band under it is unchanged),
    # each station at least body A's hull there + guard_clear_cm (x squeezed as the tube), never narrower going down
    gi_ = np.where(g_in)[0][::-1]                                  # from the belt down to the hem
    cg_ = (0.0, float(cy[ib0]))
    tF = (bb - zt[gi_]) / (bb - hem)
    needs_ = []
    for i in gi_:
        h_ = L.offset_hull(L.hull2(secs[i]), gv["guard_clear_cm"]).copy()
        h_[:, 0] *= s_g
        needs_.append(L.hull2(h_))
    rows_, give_ = L.flare_rows(TP[ib0, :, :2], TP[gi_[-1], :, :2], tF ** gv.get("guard_flare_pow", 1.0), cg_, needs_)
    TP[gi_, :, :2] = rows_
    guard_flare = {"hem_give_cm": give_, "pow": gv.get("guard_flare_pow", 1.0)}
    # step E: the collar's rings under the neck ring pulled inside its outer wall less collar_margin_cm, fully from
    # collar_clamp_full_cm under the ring's bottom, eased out by collar_clamp_from_cm: what rises into the ring's height
    # in a fast clip stays inside it
    cf, cfu = gv.get("collar_clamp_from_cm", 3.5), gv.get("collar_clamp_full_cm", 1.5)
    ro_a = d["ring_outer_w"] / 2 - gv.get("collar_margin_cm", 0.5)
    ro_b = d["ring_outer_d"] / 2 - gv.get("collar_margin_cm", 0.5)
    collar_pulled = 0
    for i in np.where(zt > d["ring_bottom_z"] - cf)[0]:
        lim = 1.0 + 3.0 * (1.0 - float(L.smoothstep((zt[i] - (d["ring_bottom_z"] - cf)) / (cf - cfu))))
        before = TP[i, :, :2].copy()
        TP[i, :, :2] = L.ellipse_clamp(TP[i, :, :2], (0.0, ring_cy), ro_a, ro_b, lim)
        collar_pulled += int((np.abs(TP[i, :, :2] - before).max(axis=1) > 1e-6).sum())
    S = len(zt)
    dents = sum(L.concave_points(TP[i, :, :2]) for i in range(S))
    verts = [TP.reshape(-1, 3)]
    faces, fmat, zone = [], [], []
    side_cols = set()
    tunic_cols = set()                                           # step H: wider on the tunic, seen from the front
    mid = (zt >= hem) & (zt <= lm["armpit"] + 4)
    for k in range(N):
        if G:
            if gv["side_sin_front"] <= math.sin(th[k]) <= gv["side_sin_back"]:
                side_cols.add(k)
            if gv.get("tunic_sin_front", gv["side_sin_front"]) <= math.sin(th[k]) <= gv["side_sin_back"]:
                tunic_cols.add(k)
        elif np.median(np.abs(TP[mid, k, 1] - cy[mid])) <= d["side_insert_d"] / 2 + 0.5 and abs(math.cos(th[k])) > 0.5:
            side_cols.add(k)
    rib_rows = 0
    vb_ = vd_ = None
    if G:
        # step G: the side panels run from the hem up the trunk's side and over the shoulder to the collar (the strap),
        # ribbed: their columns pushed out along the ring's radius by rib_depth_cm * (1 - cos) of z, eased over one
        # column at the panel's edges and over 1 cm at the hem, the belt and the strap's top
        # first the dense rings smoothed along z (each station's own hull left fine horizontal ripples on the chest),
        # away from the belt and the collar; then the tunic's hem: a lip standing hem_lip_cm out from hem + 0.25 to
        # hem + hem_lip_h_cm, eased back over 1 cm above, so the tunic's edge reads over the legs
        zs_ = gv.get("trunk_z_sigma_cm", 0.7)
        TPs = L.gauss_z(zt, TP[:, :, :2].reshape(S, -1), zs_).reshape(S, N, 2)
        wz_ = np.array([min(L.smoothstep((z - (d["belt_top_z"] + 0.5)) / 1.0),
                            L.smoothstep(((d["ring_bottom_z"] - 3.5) - z) / 1.0)) if z > d["belt_top_z"] else
                        min(L.smoothstep((z - (hem + 0.5)) / 1.0), L.smoothstep(((bb - 0.5) - z) / 1.0)) if z < bb
                        else 0.0 for z in zt], dtype=float)
        TP[:, :, :2] = wz_[:, None, None] * TPs + (1 - wz_[:, None, None]) * TP[:, :, :2]
        lh_, lo_ = gv.get("hem_lip_h_cm", 1.2), gv.get("hem_lip_cm", 0.0)
        for i, z in enumerate(zt):
            if hem + 0.2 < z < hem + lh_ + 1.0:
                f_ = 1.0 if z <= hem + lh_ else float(L.smoothstep((hem + lh_ + 1.0 - z) / 1.0))
                TP[i, :, :2] += np.stack([np.cos(th), np.sin(th)], axis=1) * lo_ * f_
        wk = np.array([1.0 if k in side_cols else 0.5 if ((k + 1) % N in side_cols or (k - 1) % N in side_cols)
                       else 0.0 for k in range(N)])
        wkt = np.array([1.0 if k in tunic_cols else 0.5 if ((k + 1) % N in tunic_cols or (k - 1) % N in tunic_cols)
                        else 0.0 for k in range(N)])
        dirs_ = np.stack([np.cos(th), np.sin(th)], axis=1)
        if gv.get("yoke_x_in_cm") is not None:
            # step L: the shoulder yokes and the side panels by their front-view x: above the armpit every face from
            # yoke_x_in_cm out (a dark strip framing the chest, over the shoulder to the collar), below it the
            # station's outline - side_front_w_cm (tunic_front_w_cm under the belt), eased over the armpit
            xe_ = np.abs(TP[:, :, 0]).max(axis=1)
            ap0, ap1 = lm["armpit"] - gv.get("yoke_ease_below_cm", 3.0), lm["armpit"] + gv.get("yoke_ease_above_cm", 2.0)
            lowx = xe_ - np.where(zt < d["belt_bottom_z"], gv["tunic_front_w_cm"], gv["side_front_w_cm"])
            rf_ = gv.get("red_front")
            if rf_:
                # step R (the critics: the tapering red V read as an hourglass, a blocker): from the belt up to the
                # yoke's ease the red front's half-width is one straight line, belt_x_cm at the belt's top to
                # top_x_cm at the ease's start, never closer than min_side_cm to the outline (no waist pinch)
                u_ = np.clip((zt - d["belt_top_z"]) / max(ap0 - d["belt_top_z"], 1e-6), 0.0, 1.0)
                line_ = rf_["belt_x_cm"] + (rf_["top_x_cm"] - rf_["belt_x_cm"]) * u_
                lowx = np.where(zt >= d["belt_bottom_z"], np.minimum(line_, xe_ - rf_["min_side_cm"]), lowx)
            ez = np.clip((zt - ap0) / (ap1 - ap0), 0.0, 1.0)
            xthr = (1 - ez) * lowx + ez * gv["yoke_x_in_cm"]
            ymask = np.abs(TP[:, :, 0]) >= xthr[:, None]
            if gv.get("side_snap"):
                # step Q: the panel's edge one smooth curve, not a saw of whole faces: on every ring the vertex
                # nearest each crossing of |x| = the edge slides along the ring onto it (snap_edge), the faces the
                # edge crosses split on their diagonal through it (below), and the ribs only inside the panel
                TP, vb_ = L.snap_edge(TP, xthr, zt >= hem - 0.1)
                vd_ = np.abs(TP[:, :, 0]) >= xthr[:, None] - 1e-6
                ymask = vd_ & ~vb_
        else:
            xthr, ymask = None, np.zeros(TP.shape[:2], dtype=bool)
        rin_ = 1.0 if gv.get("rib_inset") else 0.0              # step U: grooves cut in, the crests on the shell
        for i, z in enumerate(zt):
            if not (hem + 0.3 < z < d["chest_plate_top_z"] - 0.3) or d["belt_bottom_z"] - 0.3 < z < d["belt_top_z"] + 0.3:
                continue
            e_ = min(1.0, (z - hem) / 1.0, (d["chest_plate_top_z"] - z) / 1.0)
            rz_ = gv.get("rib_zones")
            if rz_:
                # step W (both critics: ribbed along their whole length; the concept's panels are mostly smooth): the
                # trunk's ribs only from the hem to above_belt_cm over the belt (the lower flank and hip) and over the
                # top below_top_cm under the chest plate's top (0: none, the arm's shoulder strip carries the cap's
                # ribs), eased over 1 cm; smooth in between
                zw_ = float(L.smoothstep((d["belt_top_z"] + float(rz_["above_belt_cm"]) - z) / 1.0))
                if float(rz_.get("below_top_cm", 0.0)) > 0:
                    zw_ = max(zw_, float(L.smoothstep((z - (d["chest_plate_top_z"] - float(rz_["below_top_cm"]))) / 1.0)))
                if zw_ <= 0.0:
                    continue
                e_ *= zw_
            rib = L.rib_profile((z - hem) / gv["rib_pitch_cm"], gv.get("rib_crisp", False)) - rin_
            TP[i, :, :2] += dirs_ * (gv["rib_depth_cm"] * rib * e_ * np.maximum(wkt if z < d["belt_bottom_z"] else wk,
                                                                                   ymask[i]))[:, None]
            rib_rows += 1
    verts[0] = TP.reshape(-1, 3).copy()                         # the ribbed rings
    # step F: the dark shoulder strap. Above the side inserts the trunk's columns that the arm's dark shoulder band
    # meets (body A's arm cut at the trunk's cap, its y range + strap_margin_cm) are dark up to the collar, so the
    # band meets dark suit: no ragged tint edge where two surfaces cross; the strap's edges run along whole columns
    # (set after the arms are built: the columns whose median y lies within the arm loft's y range where it meets
    # the trunk, |x| under the trunk's cap + 1 cm, + strap_margin_cm)
    hi_ = zt >= lm["armpit"] + 4
    strap_cols = set()
    for i in range(S - 1):
        zm = (zt[i] + zt[i + 1]) / 2
        for k in range(N):
            k2 = (k + 1) % N
            q_ = [i * N + k, i * N + k2, (i + 1) * N + k2, (i + 1) * N + k]
            if G:                                              # step G: red, the side panels and strap dark
                cols_ = tunic_cols if zm < d["belt_bottom_z"] else side_cols
                sd_ = k in cols_ and k2 in cols_ and zm < d["chest_plate_top_z"] + 0.5
                if vb_ is not None and hem - 0.1 < zm:         # step Q: a face the snapped edge crosses: two halves
                    parts = L.split_on_edge(q_, vd_.reshape(-1), vb_.reshape(-1))
                    if parts is not None:
                        for tri, dk in parts:
                            faces.append(tri)
                            fmat.append(1 if (dk or sd_) else 0)
                            zone.append("collar" if zm > d["chest_plate_top_z"] else "side_insert" if (dk or sd_)
                                        and zm < lm["armpit"] + 4 else "guard" if zm < d["belt_bottom_z"] else "trunk")
                        continue
            faces.append(q_)
            if G:
                if vb_ is not None and hem - 0.1 < zm:
                    c_ = vd_.reshape(-1)[q_] | vb_.reshape(-1)[q_]
                    if c_.all():
                        sd_ = True                             # step Q: wholly in the panel (its corners in or on it)
                    fmat.append(1 if sd_ else 0)
                    zone.append("collar" if zm > d["chest_plate_top_z"] else "side_insert" if sd_ and zm < lm["armpit"] + 4
                                else "guard" if zm < d["belt_bottom_z"] else "trunk")
                    continue
                if xthr is not None and hem - 0.1 < zm and \
                        abs(TP[i:i + 2, [k, k2], 0].mean()) >= (xthr[i] + xthr[i + 1]) / 2:
                    sd_ = True                                 # step L: the yoke and the front-view edge
                fmat.append(1 if sd_ else 0)
                zone.append("collar" if zm > d["chest_plate_top_z"] else "side_insert" if sd_ and zm < lm["armpit"] + 4
                            else "guard" if zm < d["belt_bottom_z"] else "trunk")
            elif zm > d["chest_plate_top_z"]:
                fmat.append(1), zone.append("collar")
            elif zm < lm["armpit"] + 4 and k in side_cols and k2 in side_cols:
                fmat.append(1), zone.append("side_insert")
            elif zm >= lm["armpit"] + 4 and k in strap_cols and k2 in strap_cols:
                fmat.append(1), zone.append("trunk")
            else:
                fmat.append(0), zone.append("guard" if zm < d["belt_bottom_z"] else "trunk")
    # ---- the crotch bridge under the hem, at x 0, shared by both legs
    Ma = int(gv["crotch_points"])
    yf, yb = TP[0, 0, 1], TP[0, N // 2, 1]
    dip = hem - (lm["crotch"] - gv["crotch_clear_cm"])
    u = np.linspace(0, 1, Ma + 2)[1:-1]
    arc = np.stack([np.zeros(Ma), yb + (yf - yb) * u, hem - dip * np.sin(math.pi * u) ** 0.5], axis=1)
    arc_id = list(range(S * N, S * N + Ma))
    verts.append(arc)
    nv = S * N + Ma
    vz = [np.repeat(zt, N), np.full(Ma, hem - 0.01)]             # each vertex's station (for the zones and the bands)
    # ---- the legs: from the hem ring's half and the bridge down into the boot
    zl = np.array(stations(hem, d["boot_top_z"] - gv.get("leg_in_boot_cm", 1.5), gv["step_cm"],
                           [hem - 1, hem - 2, d["hip_band_bottom_z"], lm["crotch"] - 3, d["knee_band_top_z"],
                            d["knee_pad_top_z"], d["knee_pad_bottom_z"], d["knee_band_bottom_z"], lm["calf_z"],
                            lm["knee"], d["boot_top_z"]]))
    legs = {}
    for s, sg in (("L", 1), ("R", -1)):
        # round the leg: the hem ring's half from one centre to the other, then back along the bridge (its points run
        # back to front): the left leg front, left, back, bridge; the right back, right, front, bridge
        loop = (list(range(0, N // 2 + 1)) + arc_id) if sg > 0 else \
            (list(range(N // 2, N)) + [0] + arc_id[::-1])
        allv = np.concatenate(verts)
        top = allv[loop]
        is_arc = np.array([v >= S * N for v in loop])
        hs, cs = [], []
        for z in zl[1:]:
            p = L.plane_cut(co, E, 2, z)[:, :2]
            p = p[p[:, 0] * sg > 0]
            clr = gv["leg_clear_cm"] if z > 26 else gv["leg_clear_cm"] - (gv["leg_clear_cm"] - 0.45) * min(1, (26 - z) / 4)
            h = L.offset_hull(L.hull2(p), clr)
            hs.append(h)
            cs.append(h.mean(axis=0))
        cs = L.gauss_along(np.array(cs), 1.0)
        c0 = cs[0]
        phi = np.arctan2(top[:, 1] - c0[1], top[:, 0] - c0[0])
        fine = np.linspace(-math.pi, math.pi, 180, endpoint=False)
        needl = np.array([L.radial(h, c, fine) for h, c in zip(hs, cs)])
        Rl = L.smooth_along(np.array([L.smooth_round(r, int(gv["leg_harmonics"])) for r in needl]), needl, 1.0)
        if G:
            # step G: no flats: the lift onto the hull left flat strips down the legs (dark streaks in the review);
            # smoothed round and along again, allowed leg_inset_cm into the clearance
            Rl = np.maximum(L.gauss_along(L.circ_smooth(Rl, gv.get("leg_round_sigma", 4.0)), 1.5),
                            needl - gv.get("leg_inset_cm", 0.4))
        rings = [loop]
        K = len(loop)
        grid = [top]
        for i, z in enumerate(zl[1:]):
            Rj = np.interp(phi, fine, Rl[i], period=2 * math.pi)
            sec = np.stack([cs[i][0] + Rj * np.cos(phi), cs[i][1] + Rj * np.sin(phi), np.full(K, z)], axis=1)
            # the tube's squeeze (s_g) carried down the thighs, easing out over leg_squeeze_cm under the hem
            sec[:, 0] *= 1.0 - (1.0 - s_g) * float(L.smoothstep((z - (hem - gv["leg_squeeze_cm"])) / gv["leg_squeeze_cm"]))
            t = float(L.smoothstep((hem - z) / gv["blend_cm"]))
            P = (1 - t) * top + t * sec
            # the rings stay at their stations (the hip band a full 3 cm); the bridge's points keep falling: no fold
            P[:, 2] = np.where(is_arc, np.minimum(P[:, 2], grid[-1][:, 2] - 0.3), z)
            P[:, 0] = sg * np.maximum(sg * P[:, 0], min(0.5, (hem - z) * 0.15))   # the legs part under the bridge
            ids = list(range(nv, nv + K))
            nv += K
            verts.append(P)
            vz.append(np.full(K, z))
            grid.append(P)
            zm = (zl[i] + z) / 2
            for f in L.ring_faces(rings[-1], ids):
                faces.append(f)
                band = zm > d["hip_band_bottom_z"] or d["knee_band_bottom_z"] < zm < d["knee_band_top_z"]
                fmat.append(1 if band and not G else 0)           # step G: the hip and knee bands red
                zone.append("hip_band" if zm > d["hip_band_bottom_z"] else "knee_band" if band else "leg")
            rings.append(ids)
        legs[s] = {"grid": np.array(grid), "phi": phi, "rings": rings}
    TV = np.concatenate(verts)
    vz = np.concatenate(vz)
    free = ((vz > d["hip_band_bottom_z"] - gv["hip_blend_below_cm"]) & (vz < d["belt_bottom_z"])) | \
           ((vz > d["knee_band_bottom_z"]) & (vz < d["knee_band_top_z"] + gv["knee_blend_above_cm"]) & (vz < hem - 1))
    # the leg's front under each knee pad, from the pad's bottom to the knee + knee_hold_cm: 100 % LowerLeg (the pad
    # is rigid on it), so the surface under the pad turns with it and the band's blend runs above and behind
    held = {}
    # step V: a two-piece pad (rigid.parts.kneepad.split): the leg under the cap is LowerLeg up to the seam, under the
    # upper segment UpperLeg from the seam to its top + 1 cm, round the front and both sides (the pieces wrap them)
    sp = g2.get("rigid", {}).get("parts", {}).get("kneepad", {}).get("split")
    one_ = g2.get("rigid", {}).get("parts", {}).get("kneepad", {}).get("one")
    if one_:
        # step X: one pad, its dome rigid on LowerLeg and its top skinned like the leg: the leg's front under the dome
        # LowerLeg from 1 cm under the pad to the soft top's start (round the pad's arc, hold_sin); over it the leg's
        # own weights (the knee band's harmonic blend), which the pad's top takes
        sp = None
        for s, side in (("L", "Left"), ("R", "Right")):
            for i, z in enumerate(zl):
                if float(one_["z_bot"]) - 1.0 <= z <= float(one_["soft_z"][0]):
                    for j, vid in enumerate(legs[s]["rings"][i]):
                        if math.sin(legs[s]["phi"][j]) < float(one_.get("hold_sin", -0.2)):
                            held[vid] = {side + "LowerLeg": 1.0}
    if sp:
        seam = float(sp["seam_z"])
        z_lo = seam - float(sp["overlap_cm"]) / 2 - float(sp["low"]["h"]) - 1.0
        z_hi = seam + float(sp["overlap_cm"]) / 2 + float(sp["top"]["h"]) + 1.0
        # step W (V's knee self-intersections: the hard UpperLeg / LowerLeg split folded the suit at the seam): the
        # rows within blend_cm of the seam take both bones, LowerLeg's share eased from 1 under it to 0 over it
        bl_ = float(sp.get("blend_cm", 0.0))
        bz_ = float(sp.get("blend_z", seam))                    # W1 (blend round the seam): the cap's gap 3.1 in motion
        for s, side in (("L", "Left"), ("R", "Right")):
            for i, z in enumerate(zl):
                if z_lo <= z <= z_hi:
                    wl_ = float(L.smoothstep((bz_ + bl_ - z) / (2 * bl_))) if bl_ > 0 else float(z <= seam)
                    hw_ = {k_: v_ for k_, v_ in ((side + "LowerLeg", wl_), (side + "UpperLeg", 1.0 - wl_)) if v_ > 1e-4}
                    for j, vid in enumerate(legs[s]["rings"][i]):
                        if math.sin(legs[s]["phi"][j]) < float(sp.get("hold_sin", 0.25)):
                            held[vid] = dict(hw_)
    for s, side in (("L", "Left"), ("R", "Right")):
        for i, z in enumerate(zl):
            if sp or one_:
                break
            if d["knee_pad_bottom_z"] - 1.0 <= z <= d["knee_pad_top_z"] + gv["knee_hold_cm"]:
                for j, vid in enumerate(legs[s]["rings"][i]):
                    if math.sin(legs[s]["phi"][j]) < -0.1:
                        held[vid] = {side + "LowerLeg": 1.0}
    # the trunk's front under the chest plate (rigid on UpperChest): 100 % UpperChest, so the plate's edges, its top
    # corners by the shoulders included, stay on the volume
    w2_ = d["chest_plate_w"] / 2 + gv["plate_hold_margin_cm"]
    for i, z in enumerate(zt):
        if d["chest_plate_bottom_z"] + gv["plate_hold_from_cm"] <= z <= d["chest_plate_top_z"] + 0.5:
            for k in range(N):
                if math.sin(th[k]) < 0 and abs(TP[i, k, 0]) <= w2_:
                    held[i * N + k] = {"UpperChest": 1.0}
    wb2 = d["back_unit_w"] / 2 + gv["plate_hold_margin_cm"]
    for i, z in enumerate(zt):                                # step E: the back under the back unit, as the front
        if d["back_unit_bottom_z"] - 1.0 <= z <= d["back_unit_top_z"] + 0.5:
            for k in range(N):
                if math.sin(th[k]) > 0 and abs(TP[i, k, 0]) <= wb2:
                    held[i * N + k] = {"UpperChest": 1.0}
    rows = skin(B, body_faces, TV, faces, free, held)
    o = make_obj("trunk", TV, faces, arm, [tint, dark], face_mat=fmat, groups=rows, sharp=None,
                 crisp=(1, gv.get("crisp_deg")))
    outward(o)
    objs["trunk"] = o
    info["trunk"] = {"verts": TV, "zone": zone, "faces": faces}
    rep["trunk"] = {"stations": len(zt), "angles": N, "cap_x": cap, "dents": dents, "side_cols": sorted(side_cols),
                    "armpit_half_w": w_arm, "tube_squeeze_x": s_g, "inside_body_max_cm": inside_body,
                    "belt_half_w": float((Rb * np.abs(np.cos(th))).max()), "collar_pulled": collar_pulled,
                    "guard_flare": guard_flare,
                    "knee_held_vertices": len(held),
                    "leg_stations": len(zl), "crotch_dip": dip, "rib_rows": rib_rows}

    # ---- the arms: one loft each, from inside the trunk into the wrist ring
    Na = int(gv["arm_angles"])
    ps_ = np.linspace(0, 2 * math.pi, Na, endpoint=False)
    xs = np.array(stations(gv["arm_start_x"], d["wrist_ring_x"], gv["step_cm"],
                           [d["shoulder_band_in_x"], d["shoulder_band_out_x"], d["elbow_band_in_x"],
                            d["elbow_band_out_x"], 55.0, d["glove_cuff_x"], 18.0] +
                           ([float(x) for x in np.arange(gv["elbow_rib_in_x"], gv["elbow_rib_out_x"] + 1e-6,
                                                         gv["rib_pitch_cm"] / 4)] if G else []) +
                           # step Q: the shoulder strip's ribs (a dark ribbed strip over the shoulder's top)
                           ([float(x) for x in np.arange(gv["arm_start_x"], gv["shoulder_strip"]["x_cm"] + 1e-6,
                                                         gv["shoulder_strip"].get("pitch_cm", gv["rib_pitch_cm"]) / 4)]
                            if gv.get("shoulder_strip") else [])))
    sst = gv.get("shoulder_strip")
    arms = {}
    for s, sg in (("L", 1), ("R", -1)):
        hs, cs = [], []
        c = None
        first = None
        for x in xs:
            if x < 18.0:
                hs.append(None)
                cs.append(None)
                continue
            p = L.plane_cut(co, E, 0, sg * x)[:, 1:3]
            p = p[p[:, 1] >= ARM_Z_MIN - 2]
            if c is None:
                c = np.array([np.median(p[:, 0]), lm["arm_z"]])
            p = p[np.hypot(p[:, 0] - c[0], p[:, 1] - c[1]) < 9.0]
            clr = gv["arm_clear_cm"] - (gv["arm_clear_cm"] - 0.25) * float(np.clip((x - 55.0) / 5.0, 0, 1))
            h = L.offset_hull(L.hull2(p), clr)
            c = h.mean(axis=0)
            hs.append(h)
            cs.append(c)
            first = first if first is not None else len(hs) - 1
        for i in range(first):                                  # inside the trunk: the first measured section
            hs[i], cs[i] = hs[first], cs[first]
        cs = L.gauss_along(np.array(cs), 1.0)
        needa = np.array([L.radial(h, c, ps_) for h, c in zip(hs, cs)])
        Ra = L.smooth_along(np.array([L.smooth_round(r, int(gv["arm_harmonics"])) for r in needa]), needa, 1.0)
        AP = np.stack([np.repeat(sg * xs[:, None], Na, 1), cs[:, :1] + Ra * np.cos(ps_)[None],
                       cs[:, 1:] + Ra * np.sin(ps_)[None]], axis=2)
        e0, e1 = gv.get("elbow_rib_in_x", 0.0), gv.get("elbow_rib_out_x", 0.0)
        rin_ = 1.0 if gv.get("rib_inset") else 0.0              # step U: the ribs inside the outline (crests on it)
        if G:                                                   # step G: the elbow band's ribs, out along the radius
            for i, x in enumerate(xs):
                if e0 + 0.2 < x < e1 - 0.2:
                    rib = L.rib_profile((x - e0) / gv["rib_pitch_cm"], gv.get("rib_crisp", False))
                    if rin_:                                    # step U: flush with the sleeve, eased over 1 cm
                        rib = (rib - 1.0) * min(1.0, (x - e0) / 1.0, (e1 - x) / 1.0)
                    AP[i, :, 1] += gv["arm_rib_depth_cm"] * rib * np.cos(ps_)
                    AP[i, :, 2] += gv["arm_rib_depth_cm"] * rib * np.sin(ps_)
                elif sst and x < sst["x_cm"] - 0.2:            # step Q: the shoulder strip's ribs, on its columns
                    # step R: finer, shallower ribs (pitch_cm, depth_share), so none stands out of the outline
                    rib = L.rib_profile((x - gv["arm_start_x"]) / sst.get("pitch_cm", gv["rib_pitch_cm"]),
                                        gv.get("rib_crisp", False)) - rin_
                    w_ = np.clip((np.sin(ps_) - sst["sin"]) / 0.15, 0.0, 1.0) * min(1.0, (sst["x_cm"] - x) / 1.0)
                    dp_ = gv["arm_rib_depth_cm"] * sst.get("depth_share", 1.0)
                    AP[i, :, 1] += dp_ * rib * w_ * np.cos(ps_)
                    AP[i, :, 2] += dp_ * rib * w_ * np.sin(ps_)
        av = AP.reshape(-1, 3)
        af, am = [], []
        for i in range(len(xs) - 1):
            xm = (xs[i] + xs[i + 1]) / 2
            for f in L.ring_faces(list(range(i * Na, i * Na + Na)), list(range((i + 1) * Na, (i + 1) * Na + Na))):
                af.append(f)
                if G:                                           # step G: red, one dark band just below the elbow
                    top_ = bool(sst) and xm < sst["x_cm"] and \
                        float(np.mean([math.sin(ps_[v % Na]) for v in f])) > sst["sin"]
                    am.append(1 if e0 < xm < e1 or xm < gv.get("yoke_arm_x_cm", 0.0) or top_ else 0)
                    continue
                am.append(1 if xm < d["shoulder_band_out_x"] or d["elbow_band_in_x"] < xm < d["elbow_band_out_x"]
                          else 0)
        ax_ = np.repeat(xs, Na)
        free = ((ax_ > d["shoulder_band_in_x"]) & (ax_ < d["shoulder_band_out_x"])) | \
               ((ax_ > d["elbow_band_in_x"]) & (ax_ < d["elbow_band_out_x"]))
        o = make_obj("arm_" + s, av, af, arm, [tint, dark], face_mat=am, groups=skin(B, body_faces, av, af, free),
                     sharp=None, crisp=(1, gv.get("crisp_deg")))
        outward(o)
        objs["arm_" + s] = o
        info["arm_" + s] = {"verts": av, "faces": af}
        arms[s] = AP

    # step F: the dark shoulder strap (above): the trunk faces over the arm loft's meeting
    sm_ = gv.get("strap_margin_cm", 1.5)
    ap_ = np.vstack([a_.reshape(-1, 3) for a_ in arms.values()])
    ap_ = ap_[(np.abs(ap_[:, 0]) <= cap + 1.0) & (ap_[:, 2] > lm["armpit"] - 3)]
    ylo_, yhi_ = float(ap_[:, 1].min()) - sm_, float(ap_[:, 1].max()) + sm_
    strap_cols = {k for k in range(N) if abs(math.cos(th[k])) > 0.2 and ylo_ <= np.median(TP[hi_, k, 1]) <= yhi_}
    strap_cols |= side_cols
    mi_ = np.zeros(len(objs["trunk"].data.polygons), dtype=np.int32)
    objs["trunk"].data.polygons.foreach_get("material_index", mi_)
    for i in np.where(zt[:-1] >= lm["armpit"] + 4)[0] if not G else []:   # step G: the side panels are the strap
        if (zt[i] + zt[i + 1]) / 2 > d["chest_plate_top_z"]:
            continue
        for k in range(N):
            if k in strap_cols and (k + 1) % N in strap_cols:
                mi_[i * N + k] = 1
    objs["trunk"].data.polygons.foreach_set("material_index", mi_)
    objs["trunk"].data.update()
    rep["trunk"]["strap"] = {"y": [ylo_, yhi_], "columns": len(strap_cols)}
    # ---- the gloves and the boots: body A's own surface moved out (step B)
    glove = [i for i, (x, y, z) in enumerate(cen) if is_body[i] and abs(x) >= d["glove_cuff_x"] and z >= ARM_Z_MIN]
    boot = [i for i, (x, y, z) in enumerate(cen) if is_body[i] and z < d["boot_top_z"] and abs(x) < 30]

    def add(name, res):
        obj, v, tags, src, fc = res
        objs[name] = obj
        info[name] = {"verts": v, "tags": tags, "src": src, "faces": fc}
    goff, rep["glove_thin"] = glove_thin(arm, body, B, glove, d["glove_t"], gv)
    add("glove", shell(B, "glove", glove, None, d["glove_t"], arm, glove_m if gv.get("glove_rgb") else dark, off_fn=lambda P, N_: goff - d["glove_t"]))
    bv, bf, rep["boot"] = ((boot_i(B, E, d, lm, gv, arm) if I else boot_chunky(B, E, d, lm, gv)) if G else
                           boot_volume(B, E, body_faces, d, lm, gv, arm))
    objs["boot"] = make_obj("boot", bv, bf, arm, [dark], groups=rep["boot"].pop("rows"), sharp=60.0)
    outward(objs["boot"])
    info["boot"] = {"verts": bv, "faces": bf}

    # ---- the chest plate: one smooth convex surface in front of the trunk's volume (one arc in side view)
    pt, w2 = d["plate_t"], d["chest_plate_w"] / 2
    npr, npc = 34, 31                                        # step E: rows and columns, denser at the rims
    xg = w2 * L.edge_spacing(npc)
    zg = d["chest_plate_bottom_z"] + (d["chest_plate_top_z"] - d["chest_plate_bottom_z"]) * (L.edge_spacing(npr) + 1) / 2

    def half_y(sel_back: bool, xq, zq):
        Y = []
        for i in range(S):
            kk = [k for k in range(N) if (math.sin(th[k]) > 0) == sel_back]
            x_, y_ = TP[i, kk, 0], TP[i, kk, 1]
            o_ = np.argsort(x_)
            Y.append(np.interp(xq, x_[o_], y_[o_]))
        Y = np.array(Y)
        return np.array([[np.interp(z, zt, Y[:, j]) for j in range(len(xq))] for z in zq])
    # step D: the plate's inner face on the (smoothed) trunk volume's front, plate_gap_cm off it, the gap closing to
    # plate_top_gap_cm over the top plate_tuck_cm (its top edge tucked on the collar under the ring); each row no wider
    # than plate_side_share of the volume's front half there, the top corners rounded (radius plate_corner_cm)
    zt_top, rc = d["chest_plate_top_z"], gv["plate_corner_cm"]
    half_w = np.array([float(np.interp(z, zt, TP[:, :, 0].max(axis=1))) for z in zg])
    wz = np.minimum(w2 - gv["plate_edge_in_cm"], gv["plate_side_share"] * half_w)
    cz = zg > zt_top - rc
    wz[cz] = np.minimum(wz[cz], wz[cz] - rc + np.sqrt(np.maximum(rc ** 2 - (zg[cz] - (zt_top - rc)) ** 2, 0.0)))
    X = wz[:, None] * L.edge_spacing(npc)[None]
    Z = np.repeat(zg[:, None], len(xg), 1)
    Yraw = np.array([half_y(False, X[i], [zg[i]])[0] for i in range(len(zg))])
    # step F: the light line down the middle: the front's interpolated kinks (the trunk ring's corners read through
    # the plate's columns) smoothed across x (plate_x_sigma_cm) and the plate made exactly symmetric
    Ys_ = np.array([L.gauss_z(X[i], Yraw[i][:, None], gv.get("plate_x_sigma_cm", 1.0))[:, 0] for i in range(len(zg))])
    ws_ = 1.0 - L.smoothstep((np.abs(X) - (wz[:, None] - 3.0)) / 2.0)       # the rims keep the trunk's own line
    Yraw = ws_ * Ys_ + (1.0 - ws_) * Yraw
    Yraw = 0.5 * (Yraw + Yraw[:, ::-1])
    # step E: the z smoothing eased out over the top plate_tuck_cm (the top rows on the collar itself)
    wt_ = L.smoothstep((zg - (zt_top - gv["plate_tuck_cm"])) / gv["plate_tuck_cm"])[:, None]
    Yf = (1 - wt_) * L.gauss_z(zg, Yraw, 1.5) + wt_ * Yraw
    gap = gv["plate_gap_cm"] - (gv["plate_gap_cm"] - gv["plate_top_gap_cm"]) * \
        L.smoothstep((zg - (zt_top - gv["plate_tuck_cm"])) / gv["plate_tuck_cm"])
    # step E: the rim rounded onto the volume: gap and thickness fall to rim_gap_cm and rim_t_cm at the edge over
    # plate_rim_cm, so seen from the side no rim stands off the trunk
    rg, rt = gv.get("rim_gap_cm", 0.05), gv.get("rim_t_cm", 0.1)
    drim = np.minimum(np.minimum(wz[:, None] - np.abs(X), Z - zg[0]), zt_top - Z)
    q_ = L.rim_profile(drim, gv.get("plate_rim_cm", 1.5), 1.0, 0.0)
    gapE = rg + (np.maximum(gap[:, None], rg) - rg) * q_
    tE = rt + (pt - rt) * q_
    Yi = Yf - gapE
    gy, gx = np.gradient(Yi, zg, axis=0), np.gradient(Yi, axis=1) / np.gradient(X, axis=1)
    nrm = np.stack([gx, -np.ones_like(X), gy], axis=2)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    inner = np.stack([X, Yi, Z], axis=2)
    outer = inner + nrm * tE[..., None]
    v, f = slab(inner, outer)
    objs["chest_plate"] = make_obj("chest_plate", v, f, arm, [tint], bone="UpperChest", sharp=None)
    outward(objs["chest_plate"])
    info["chest_plate"] = {"verts": v, "inner": inner, "outer": outer, "core": q_ > 0.999}
    rep["chest_plate_grid"] = [npr, npc]
    rep["chest_plate_fit"] = {"gap_top": float(gap[-1]), "gap": float(gap[0]), "top_half_w": float(wz[-1]),
                              "gap_min": float((gap[:, None] + 0 * X).min())}
    if G:                                       # step G: no chest plate: the chest is the trunk's plain smooth tint
        bpy.data.objects.remove(objs.pop("chest_plate"))
        info.pop("chest_plate")
        rep.pop("chest_plate_grid")
        rep["chest_plate_fit"] = {"step_g": "no chest plate"}
    # ---- the back unit: on the trunk's back, flat across, one arc in side view, 2.0 at the spine
    # step E: ON the volume's back: its inner face 0.2 inside the back all over, its outer face the back + back_unit_t
    # along the surface's normal, the rim rounded down onto the back over back_rim_cm, the plan's corners rounded
    # (back_corner_cm): no gap and no slab edge anywhere round it
    # (the plan inset back_side_in_cm: the outer face, offset across the curved back, spreads its sides by about that)
    rcb, wb = gv.get("back_corner_cm", 2.0), d["back_unit_w"] / 2 - gv.get("back_side_in_cm", 0.35)
    zb_ = d["back_unit_bottom_z"] + (d["back_unit_top_z"] - d["back_unit_bottom_z"]) * (L.edge_spacing(29) + 1) / 2
    dzb = np.minimum(zb_ - zb_[0], zb_[-1] - zb_)
    wbz = wb - rcb + np.sqrt(np.maximum(rcb ** 2 - np.maximum(rcb - dzb, 0.0) ** 2, 0.0))
    Xb = wbz[:, None] * L.edge_spacing(25)[None]
    Zb = np.repeat(zb_[:, None], Xb.shape[1], 1)
    Yb = np.array([half_y(True, Xb[i], [zb_[i]])[0] for i in range(len(zb_))])
    by, bx = np.gradient(Yb, zb_, axis=0), np.gradient(Yb, axis=1) / np.gradient(Xb, axis=1)
    nb = np.stack([-bx, np.ones_like(Xb), 0.0 * by], axis=2)       # across only: its top and bottom stay level
    nb /= np.linalg.norm(nb, axis=2, keepdims=True)
    drb = np.minimum(np.minimum(wbz[:, None] - np.abs(Xb), Zb - zb_[0]), zb_[-1] - Zb)
    qb = L.rim_profile(drb, gv.get("back_rim_cm", 1.2), 1.0, 0.0)
    tb = gv.get("rim_t_cm", 0.1) + (d["back_unit_t"] + 0.2 - gv.get("rim_t_cm", 0.1)) * qb
    inner = np.stack([Xb, Yb - 0.2, Zb], axis=2)
    outer = inner + nb * tb[..., None]
    v, f = slab(inner, outer)
    objs["back_unit"] = make_obj("back_unit", v, f, arm, [tint], bone="UpperChest", sharp=None)
    outward(objs["back_unit"])
    info["back_unit"] = {"verts": v, "t_centre": float(np.median((outer[..., 1] - Yb)[qb > 0.999])),
                         "rim_out_max": float((outer[..., 1] - Yb)[drb < 1e-6].max())}
    rep["back_unit_fit"] = {"t_centre": info["back_unit"]["t_centre"], "rim_out_max": info["back_unit"]["rim_out_max"],
                            "bevel_cm": gv.get("back_rim_cm", 1.2)}
    # ---- the belt round the trunk's rings, the buckle on its front
    ib = [i for i, z in enumerate(zt) if d["belt_bottom_z"] - 1e-6 <= z <= d["belt_top_z"] + 1e-6]
    dirs = np.stack([np.cos(th), np.sin(th), np.zeros(N)], axis=1)
    v, f = ring_slab([TP[i] + dirs * 0.05 for i in ib], [TP[i] + dirs * gv.get("belt_t_cm", 0.6) for i in ib])
    objs["belt"] = make_obj("belt", v, f, arm, [dark], bone="Hips")
    outward(objs["belt"])
    info["belt"] = {"verts": v}
    front = v[np.abs(v[:, 0]) < 2.0]
    yb0 = float(front[:, 1].min())
    zb0 = (d["belt_top_z"] + d["belt_bottom_z"]) / 2
    v, f = box(-d["buckle_w"] / 2, d["buckle_w"] / 2, yb0 - gv.get("buckle_proud_cm", 0.5) if G else yb0 - 0.5,
               yb0 + 0.2, zb0 - d["buckle_h"] / 2, zb0 + d["buckle_h"] / 2, corner=0.6)
    objs["buckle"] = make_obj("buckle", v, f, arm, [dark], bone="Hips")
    info["buckle"] = {"verts": v}
    # ---- the knee pads on the legs' fronts
    for s, side in (("L", "Left"), ("R", "Right")):
        lg = legs[s]
        gz = zl
        ii = [i for i, z in enumerate(gz) if d["knee_pad_bottom_z"] - 1e-6 <= z <= d["knee_pad_top_z"] + 1e-6]
        ik = int(np.argmin(np.abs(gz - lm["knee"])))
        Pk = lg["grid"][ik]
        kx = float(Pk[:, 0].mean())
        jj = [j for j in range(len(lg["phi"])) if math.sin(lg["phi"][j]) < (gv["knee_wrap_sin"] if G else -0.3) and
              abs(Pk[j, 0] - kx) <= d["knee_pad_w"] / 2 - 0.6]
        order = sorted(jj, key=lambda j: Pk[j, 0])
        G0 = lg["grid"][ii][:, order]
        zr = G0[:, 0, 2]
        zn = zr[0] + (zr[-1] - zr[0]) * (L.edge_spacing(45 if G else 17) + 1) / 2    # step E: rows every ~0.8 cm, denser at the rims
        nc_ = G0.shape[1]
        ZN = np.repeat(zn[:, None], nc_, 1)
        if gv.get("step_h"):
            # step H: an oval cap, not a band: each column's height drawn in toward the pad's middle by a
            # superellipse across (knee_h_pow, never under knee_h_min_share), so its outline rounds at the sides
            uj = (np.arange(nc_) - (nc_ - 1) / 2) / ((nc_ - 1) / 2)
            sj = np.clip((1 - np.abs(uj) ** gv["knee_h_pow"]) ** (1 / gv["knee_h_pow"]), gv["knee_h_min_share"], 1.0)
            zc_ = (zn[0] + zn[-1]) / 2
            ZN = zc_ + (zn[:, None] - zc_) * sj[None, :]
        Gk = np.stack([np.stack([np.interp(-ZN[:, j], -zr, G0[:, j, c]) for c in range(3)], axis=1)
                      for j in range(nc_)], axis=1)
        hd = np.stack([np.cos(lg["phi"][order]), np.sin(lg["phi"][order]), np.zeros(len(order))], axis=1)
        arc_ = np.concatenate([np.zeros((len(zn), 1)), np.cumsum(np.linalg.norm(np.diff(Gk, axis=1), axis=2), axis=1)], 1)
        dk = np.minimum(np.minimum(arc_, arc_[:, -1:] - arc_), np.minimum(ZN[:1] - ZN, ZN - ZN[-1:]))
        qk = L.rim_profile(dk, gv.get("knee_rim_cm", 1.0), 1.0, 0.0)
        tk = gv.get("rim_t_cm", 0.1) + (d["knee_pad_t"] - gv.get("rim_t_cm", 0.1)) * qk
        if G:
            # step G: a domed pad (an ellipsoid's cap over its arc and height, the rims rounded as before) with its
            # upper knee_rib_cm ribbed (step H: along its rounded top edge)
            ua = (arc_ - arc_[:, -1:] / 2) / (arc_[:, -1:] / 2)
            uz = (ZN - (zn[0] + zn[-1]) / 2) / ((zn[0] - zn[-1]) / 2)
            dome = np.sqrt(np.clip(1.0 - 0.75 * ua ** 2 - 0.75 * uz ** 2, 0.0, 1.0))
            rib = np.where(ZN > ZN[:1] - gv["knee_rib_cm"],
                           0.5 - 0.5 * np.cos(2 * math.pi * (ZN[:1] - ZN) / gv["rib_pitch_cm"]), 0.0)
            tk = gv.get("rim_t_cm", 0.1) + (gv["knee_dome_cm"] * dome + gv["rib_depth_cm"] * rib -
                                            gv.get("rim_t_cm", 0.1)) * qk
            tk = np.maximum(tk, gv.get("rim_t_cm", 0.1))
        pin, pout = Gk + hd[None] * 0.1, Gk + hd[None] * (0.1 + tk[..., None])
        v, f = slab(pin, pout)
        objs["knee_pad_" + s] = make_obj("knee_pad_" + s, v, f, arm, [dark], bone=side + "LowerLeg", sharp=None)
        outward(objs["knee_pad_" + s])
        info["knee_pad_" + s] = {"verts": v, "inner": pin, "outer": pout, "core": qk > 0.999}

    # ---- the neck ring, the wrist rings (step B)
    wall = (d["ring_outer_w"] - d["ring_inner_w"]) / 2
    a, b = d["ring_inner_w"] / 2, d["ring_inner_d"] / 2
    z0, z1 = d["ring_bottom_z"], d["ring_top_z"]
    gw = d["ring_glow_w"]
    cy0 = ring_cy
    # step F: the glow is a band round the ring's outer face (ring_glow_w tall, standing ring_glow_proud_cm out, at
    # ring_glow_z_share of the ring's height), a lit stripe seen from every side; it was a strip on the top face
    pg = gv.get("ring_glow_proud_cm", 0.1)
    zgm = z0 + gv.get("ring_glow_z_share", 0.55) * (z1 - z0)
    zg0, zg1 = zgm - gw / 2, zgm + gw / 2
    prof = [(0.0, z0 + 0.3), (0.0, z1 - 0.2), (0.2, z1), (wall - 0.3, z1), (wall, z1 - 0.3), (wall, zg1),
            (wall + pg, zg1), (wall + pg, zg0), (wall, zg0), (wall, z0 + 0.6), (wall - 0.5, z0), (0.3, z0),
            (0.0, z0 + 0.3)]
    glow_j = (5, 6, 7)
    if G:
        # step G: the glow round the ring's top: its top face, the round and its outer face ring_top_glow_cm down,
        # standing ring_glow_proud_cm out; the dark base under it
        zt0 = z1 - 0.3 - gv["ring_top_glow_cm"]
        prof = [(0.0, z0 + 0.3), (0.0, z1 - 0.2), (0.2, z1), (wall - 0.3, z1), (wall + pg, z1 - 0.3), (wall + pg, zt0),
                (wall, zt0), (wall, z0 + 0.6), (wall - 0.5, z0), (0.3, z0), (0.0, z0 + 0.3)]
        glow_j = (2, 3, 4)
    if gv.get("step_h"):
        # step H: a slimmer dark ring with a round top (a half-round of the wall's width, inner to outer) and the glow
        # only a thin line round its upper outer edge (the round from ring_h_glow_from_deg to ring_h_glow_to_deg,
        # standing ring_h_glow_proud_cm out); the outer face dark under it
        wall = gv["ring_h_wall_cm"]
        rr, pg_ = wall / 2, gv["ring_h_glow_proud_cm"]
        g0_, g1_ = gv["ring_h_glow_from_deg"], gv["ring_h_glow_to_deg"]
        angs = [a_ for a_ in range(165, int(g0_), -15)] + [g0_, (2 * g0_ + g1_) / 3, (g0_ + 2 * g1_) / 3, g1_]
        prof = [(0.0, z0 + 0.3), (0.0, z1 - rr)]
        tin = 0.0
        if gv.get("ring_j_top_gap_cm") is not None:
            # step J: the opening drawn in at the top to body A's neck there + ring_j_top_gap_cm (the opening is fitted
            # to the neck's flare lower down, so a wide dark gap showed round the neck: a flat disc); the round spans
            # the thicker top, the inner face slanting in over ring_j_top_slant_cm. The neck skin and the ring are both
            # rigid on Neck inside it, so the gap holds in motion
            tin, rr0 = ring_top_in(B, E, a, b, cy0, z1, gv["ring_j_top_gap_cm"], wall), rr
            rr = (wall + tin) / 2
            prof = [(0.0, z0 + 0.3), (0.0, z1 - rr - gv.get("ring_j_top_slant_cm", 1.2)), (-tin, z1 - rr)]
            info["ring_top_in"] = {"in_cm": round(tin, 3), "round_r": round(rr, 3), "was": rr0}
        for a_ in angs:
            r_ = rr + (pg_ if g1_ <= a_ <= g0_ else 0.0)
            prof.append((rr - tin + r_ * math.cos(math.radians(a_)), z1 - rr + r_ * math.sin(math.radians(a_))))
        j0 = len(prof) - len(angs) + angs.index(g0_)
        glow_j = (j0, j0 + 1, j0 + 2)
        so_, sd_ = gv.get("ring_j_skirt_out_cm", 0.0), gv.get("ring_j_skirt_down_cm", 0.0)
        if sd_ > 0:
            # step J: the outer face a skirt, flaring so_ out from under the round to sd_ under the ring's bottom,
            # over the collar and the shoulders' slope, so a side face shows under the glow line; its underside
            # runs back in to the ring's bottom inside the collar
            prof += [(wall, z1 - rr - 0.3), (wall + so_ * 0.35, z0 + 0.4), (wall + so_, z0 - sd_ + 0.25),
                     (wall + so_ - 0.25, z0 - sd_), (wall - 0.4, z0 - 0.2), (0.3, z0), (0.0, z0 + 0.3)]
        else:
            prof += [(wall, z1 - rr - 0.3), (wall, z0 + 0.6), (wall - 0.5, z0), (0.3, z0), (0.0, z0 + 0.3)]
    rv, rf, rm = lathe((0.0, cy0), "z", a, b, prof, lambda j: 1 if j in glow_j else 0)
    objs["neck_ring"] = make_obj("neck_ring", rv, rf, arm, [dark, glow], face_mat=rm, bone="Neck")
    weld_outward(objs["neck_ring"])
    info["neck_ring"] = {"verts": rv, "ellipse": [0.0, cy0, a, b, z0, z1]}
    wt, gl = d["wrist_ring_t"], d["wrist_glow_w"]
    zs = co[:, 2]
    for s, side, sg in (("L", "Left", 1), ("R", "Right", -1)):
        sel = (np.abs(np.abs(co[:, 0]) - d["wrist_ring_x"]) < 0.5) & (co[:, 0] * sg > 0) & (zs > ARM_Z_MIN)
        yc = float((co[sel, 1].min() + co[sel, 1].max()) / 2)
        zc = float((co[sel, 2].min() + co[sel, 2].max()) / 2)
        x0, x1 = sg * (d["wrist_ring_x"] - d["wrist_ring_len"] / 2), sg * (d["wrist_ring_x"] + d["wrist_ring_len"] / 2)
        g0, g1 = sg * (d["wrist_ring_x"] - gl / 2), sg * (d["wrist_ring_x"] + gl / 2)
        # step F: a solid band: its whole outside face the glow (wrist_glow_w along the arm) between two small dark
        # bevels, over the glove's cuff join
        e_ = (d["wrist_ring_len"] - gl) / 2
        prof = [(0.0, x0), (wt - e_, x0), (wt, x0 + sg * e_), (wt, x1 - sg * e_), (wt - e_, x1), (0.0, x1), (0.0, x0)]
        wv, wf, wm = lathe((yc, zc), "x", d["wrist_ring_inner_d"] / 2, d["wrist_ring_inner_h"] / 2, prof,
                           lambda j: 1 if j == 2 else 0)
        if sg < 0:
            wf = [f_[::-1] for f_ in wf]
        objs["wrist_ring_" + s] = make_obj("wrist_ring_" + s, wv, wf, arm, [dark, glow], face_mat=wm,
                                           bone=side + "LowerArm")
        weld_outward(objs["wrist_ring_" + s])
        info["wrist_ring_" + s] = {"verts": wv, "centre": [yc, zc]}
        # step E: what the ring covers: the arm's end and the glove inside its length (their extents round its axis)
        AP_ = arms[s].reshape(-1, 3)
        gl_ = info["glove"]["verts"]
        under = np.vstack([AP_[np.abs(np.abs(AP_[:, 0]) - d["wrist_ring_x"]) <= d["wrist_ring_len"] / 2],
                           gl_[(np.abs(np.abs(gl_[:, 0]) - d["wrist_ring_x"]) <= d["wrist_ring_len"] / 2) & (gl_[:, 0] * sg > 0)]])
        rr_ = np.sqrt(((under[:, 1] - yc) / (d["wrist_ring_inner_d"] / 2)) ** 2 +
                      ((under[:, 2] - zc) / (d["wrist_ring_inner_h"] / 2)) ** 2)
        rep.setdefault("wrist_cover", {})[s] = {"under_max_share_of_inner": float(rr_.max()), "points": int(len(under))}

    # ---- the heads (step B), the neck rule on the heads and the collar (the trunk's top)
    ax_arm, ax_body = load(args.axolotl, keep_clips=False)
    amats = [m.name for m in ax_body.data.materials]
    ahi = next(i for i, n in enumerate(amats) if n.endswith("_static_skin"))
    hv = heads["chameleon"][1]
    head_tree = set(HEAD_BONES) | {b_.name for b_ in ax_arm.data.bones if b_.parent and
                                   any(p.name == "Head" for p in b_.parent_recursive)}
    probe = head_copy(ax_body, ahi, arm, "axolotl_probe", None, head_tree)
    shift = np.array([0.0, 0.0, hv[:, 2].min() - probe[1][:, 2].min()])
    bpy.data.objects.remove(probe[0])
    heads["axolotl"] = head_copy(ax_body, ahi, arm, "axolotl_head", shift, head_tree)
    bpy.data.objects.remove(ax_body)
    bpy.data.objects.remove(ax_arm)
    gn = g2["neck"]
    # step I: the neck's rule stays where it was (the spec's ring top + neck_full_over_ring_top_cm, over the head's
    # cut), so the heads and body A's own neck skin under them are 100 % Neck from the ring up past the cut
    z_full = (spec["dims"]["ring_top_z"]["cm"] if I else d["ring_top_z"]) + gn["neck_full_over_ring_top_cm"]
    neck_full = {k: neck_weights(o_, z_full, gn["ramp_cm"]) for k, (o_, _) in heads.items()}
    if I:
        # step I: body A's own neck skin shows between the ring's top and the head's cut (its body material, its
        # UVs); its faces from ring_i_skin_cm under the ring's top up (the collar under them), inside its outer wall x 1.15
        ns = body.copy()
        ns.data = body.data.copy()
        ns.name = "neck_skin"
        bpy.context.scene.collection.objects.link(ns)
        ao_, bo_ = d["ring_outer_w"] / 2 * 1.15, d["ring_outer_d"] / 2 * 1.15
        bm = bmesh.new()
        bm.from_mesh(ns.data)
        drop_f = []
        for f_ in bm.faces:
            c_ = f_.calc_center_median() / CM
            if f_.material_index == head_mi or c_.z < d["ring_top_z"] - gv["ring_i_skin_cm"] or                     (c_.x / ao_) ** 2 + ((c_.y - ring_cy) / bo_) ** 2 > 1.0:
                drop_f.append(f_)
        bmesh.ops.delete(bm, geom=drop_f, context="FACES")
        bm.to_mesh(ns.data)
        bm.free()
        bmi = next(i for i in range(len(mats)) if i != head_mi)
        bmat = ns.data.materials[bmi]
        for p_ in ns.data.polygons:
            p_.material_index = 0
        ns.data.materials.clear()
        ns.data.materials.append(bmat)
        ns.hide_render = False
        neck_full["neck_skin"] = neck_weights(ns, z_full, gn["ramp_cm"])
        nsv = np.array([v_.co[:] for v_ in ns.data.vertices]) / CM
        objs_neck = {"neck_skin": ns}
        rep_i["neck_skin"] = {"faces": len(ns.data.polygons), "z": [round(float(nsv[:, 2].min()), 2),
                                                                    round(float(nsv[:, 2].max()), 2)]}
    neck_full["collar"] = neck_weights(objs["trunk"], d["ring_bottom_z"] - gn["collar_full_under_ring_cm"],
                                       gn.get("collar_ramp_cm", gn["ramp_cm"]), up=False)
    body.hide_render = True
    body.name = "bodyA"
    rep.update({"hem_z": hem, "axolotl_shift_cm": shift.round(3).tolist(), "neck_all_neck_vertices": neck_full,
                "gate2": g2, "parts": {k: len(o_.data.vertices) for k, o_ in objs.items()}})
    log("trunk " + json.dumps(rep["trunk"]) + " chest plate " + json.dumps(rep["chest_plate_fit"]))
    rep["measured"] = measure(spec, d, lm, info, B, E, hem, TP, zt, th, cy, legs, zl, arms, xs, side_cols)
    rep["ring_top_in"] = info.get("ring_top_in")
    rep["neck_rest"] = {k: neck_gap(info["neck_ring"]["ellipse"], np.vstack([v_, nsv]) if I else v_)
                        for k, (o_, v_) in heads.items()}
    rep["step_i"] = rep_i
    rep["ankle_cm"] = lm["ankle"]
    # step H: how much neck shows over the ring from the front: the chin's lowest point (the head in front of the
    # ring's opening by 0.5 cm) over the ring's top
    _, cy_, _, b_, _, z1_ = info["neck_ring"]["ellipse"]
    rep["chin_over_ring_cm"] = {}
    for k, (o_, v_) in heads.items():
        fr_ = v_[(v_[:, 1] < cy_ - b_ - 0.5) & (v_[:, 2] > z1_ - 2.0)]
        rep["chin_over_ring_cm"][k] = round(float(fr_[:, 2].min()) - z1_, 2) if len(fr_) else None
    log("chin over the ring " + json.dumps(rep["chin_over_ring_cm"]))
    if I:
        heads["neck_skin"] = (objs_neck["neck_skin"], nsv)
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
def measure(spec, d, lm, info, B, E, hem, TP, zt, th, cy, legs, zl, arms, xs, side_cols) -> dict:
    """Every spec size on the build at rest (cm): the volumes' sizes from their rings at the spec's stations, the
    rigid parts' from their vertices; sizes that are a station or a zone edge by construction say so."""
    def span(p, ax):
        return float(p[:, ax].max() - p[:, ax].min()) if len(p) else float("nan")

    def ring_at(z):
        return TP[int(np.argmin(np.abs(zt - z)))]

    def body_at(z):
        return L.plane_cut(B["co"], E, 2, z)

    m, how = {}, {}
    ring = info["neck_ring"]["verts"]
    cx, cy0, a, b, z0, z1 = info["neck_ring"]["ellipse"]
    inner = ring[np.abs((ring[:, 0] - cx) ** 2 / a ** 2 + (ring[:, 1] - cy0) ** 2 / b ** 2 - 1) < 1e-6]
    wall_ = ring[ring[:, 2] >= z0 + 0.5]                         # step J: the ring's own wall, its skirt left out
    m.update(ring_top_z=ring[:, 2].max(), ring_bottom_z=z0, ring_inner_w=span(inner, 0),
             ring_inner_d=span(inner, 1), ring_outer_w=span(wall_, 0), ring_outer_d=span(wall_, 1))
    if ring[:, 2].min() < z0 - 0.1:
        how["ring_outer_w"] = (f"the wall over z0 + 0.5; its skirt (step J) reaches z {ring[:, 2].min():.2f}, "
                               f"{span(ring, 0):.2f} x {span(ring, 1):.2f} across")
    m["collar_top_z"] = float(TP[:, :, 2].max())
    if "chest_plate" in info:
        co_ = info["chest_plate"]["outer"]
        ci = info["chest_plate"]["inner"]
        m["chest_plate_top_z"] = float(co_[:, :, 2].max())
        m["chest_plate_bottom_z"] = float(co_[:, :, 2].min())
        m["chest_plate_w"] = span(co_.reshape(-1, 3), 0)
        bs = body_at(lm["bust"])
        bs = bs[(np.abs(bs[:, 0]) < 8) & (bs[:, 1] < 0)]
        k = int(np.argmin(np.abs(ci[:, 0, 2] - lm["bust"])))
        m["chest_plate_standoff"] = float(bs[:, 1].min() - ci[k][np.abs(ci[k][:, 0]) < 8][:, 1].min())
        m["plate_t"] = float(np.median(np.linalg.norm(co_ - ci, axis=2)[info["chest_plate"]["core"]]))
    else:                                       # step G: no plate (the concept's plain chest)
        for k_ in ("chest_plate_top_z", "chest_plate_bottom_z", "chest_plate_w", "chest_plate_standoff", "plate_t"):
            how[k_] = "step G: no chest plate (the concept's chest is plain tint)"
    r = ring_at(lm["armpit"] - 3.0)
    side = r[sorted(c for c in side_cols if math.cos(th[c]) > 0)]
    m["side_insert_side_w"] = m["side_insert_d"] = span(side, 1)
    bu = info["back_unit"]["verts"]
    m.update(back_unit_top_z=bu[:, 2].max(), back_unit_bottom_z=bu[:, 2].min(), back_unit_w=span(bu, 0),
             back_unit_t=info["back_unit"]["t_centre"])
    be = info["belt"]["verts"]
    m.update(belt_top_z=be[:, 2].max(), belt_bottom_z=be[:, 2].min(), belt_w=span(be, 0))
    bk = info["buckle"]["verts"]
    m.update(buckle_w=span(bk, 0), buckle_h=span(bk, 2))
    m["guard_top_z"] = float(be[:, 2].min())
    how["guard_top_z"] = "the belt's bottom: the guard's tint runs up under it"
    h0 = TP[0]
    m.update(guard_hem_z=float(h0[:, 2].mean()), guard_hem_w=span(h0, 0), guard_hem_d=span(h0, 1))
    bh = body_at(hem + 0.3)
    bh = bh[np.abs(bh[:, 0]) < 4]
    hr = ring_at(hem + 0.3)
    hr = hr[np.abs(hr[:, 0]) < 4]
    m["guard_standoff"] = float(min(bh[:, 1].min() - hr[:, 1].min(), hr[:, 1].max() - bh[:, 1].max()))
    m["hip_band_bottom_z"] = float(d["hip_band_bottom_z"])
    for k_ in ("hip_band_bottom_z", "shoulder_band_in_x", "shoulder_band_out_x", "elbow_band_in_x", "elbow_band_out_x",
               "knee_band_top_z", "knee_band_bottom_z"):
        m[k_] = float(d[k_])
        how[k_] = "a station of the volume: the zone's edge by construction"
    AL = arms["L"]

    def arm_at(x):
        return AL[int(np.argmin(np.abs(xs - x)))]
    p = arm_at(lm["shoulder_x"] + 0.4 * (lm["elbow_x"] - lm["shoulder_x"]))
    m.update(upper_arm_shell_d=span(p, 1), upper_arm_shell_h=span(p, 2))
    p = arm_at(lm["elbow_x"] + 0.45 * (lm["hand_x"] - lm["elbow_x"]))
    m.update(forearm_shell_d=span(p, 1), forearm_shell_h=span(p, 2))
    wr = info["wrist_ring_L"]["verts"]
    yc, zc = info["wrist_ring_L"]["centre"]
    wi = wr[np.abs(((wr[:, 1] - yc) / (d["wrist_ring_inner_d"] / 2)) ** 2 +
                   ((wr[:, 2] - zc) / (d["wrist_ring_inner_h"] / 2)) ** 2 - 1) < 1e-6]
    m.update(wrist_ring_x=(wr[:, 0].max() + wr[:, 0].min()) / 2, wrist_ring_len=span(wr, 0),
             wrist_ring_inner_d=span(wi, 1), wrist_ring_inner_h=span(wi, 2),
             wrist_ring_t=(span(wr, 1) - span(wi, 1)) / 2)
    gv_ = info["glove"]["verts"]
    m["glove_cuff_x"] = float(gv_[gv_[:, 0] > 0][:, 0].min())
    m["glove_t"] = float(np.median(np.linalg.norm(gv_ - info["glove"]["src"], axis=1)))
    LG = legs["L"]["grid"]

    def leg_at(z):
        return LG[int(np.argmin(np.abs(zl - z)))]
    p = leg_at(lm["crotch"] - 3.0)
    m.update(thigh_shell_w=span(p, 0), thigh_shell_d=span(p, 1))
    kp = info["knee_pad_L"]
    ko = kp["outer"].reshape(-1, 3)
    m.update(knee_pad_top_z=ko[:, 2].max(), knee_pad_bottom_z=ko[:, 2].min(), knee_pad_w=span(ko, 0),
             knee_pad_t=float(np.median(np.linalg.norm(kp["outer"] - kp["inner"], axis=2)[kp["core"]])))
    p = leg_at(lm["calf_z"])
    m.update(calf_shell_w=span(p, 0), calf_shell_d=span(p, 1))
    bo = info["boot"]["verts"]
    bo = bo[bo[:, 0] > 0]
    m["boot_top_z"] = float(bo[:, 2].max())
    m["boot_shaft_w"] = span(bo[np.abs(bo[:, 2] - lm["ankle"] - 4) < 0.6], 0)
    m.update(boot_l=span(bo[bo[:, 2] < 6], 1), boot_w=span(bo[bo[:, 2] < 6], 0))
    # the volume's standoff: its trunk rings between the belt and the plate, to body A's section at the same height
    gaps, cont = [], []
    for i, z in enumerate(zt):
        if d["belt_top_z"] < z < d["chest_plate_bottom_z"]:
            bsx = body_at(z)[:, :2]
            dd = np.sqrt(((TP[i][:, None, :2] - bsx[None]) ** 2).sum(axis=2)).min(axis=1)
            gaps.append(np.median(dd))
            cont.append(dd.min())
    m["suit_t"] = float(np.median(gaps)) if gaps else float("nan")
    m["suit_t_contact"] = float(np.median(cont)) if cont else float("nan")
    how["suit_t"] = ("the trunk volume's median standoff from body A between the belt and the plate; at the hull's "
                     f"contact points (each ring's least) {m['suit_t_contact']:.2f}")
    by_construction = {"ring_glow_w", "wrist_glow_w", "boot_cuff_h", "boot_rim_h"}
    out = {}
    for k_, spec_d in spec["dims"].items():
        row = {"spec": spec_d["cm"], "tol": spec_d["tol_cm"]}
        if k_ == "shell_t":
            row.update(built=None, ok=None, how="retired in step C: the shells are one volume's skin, no wall")
        elif k_ in by_construction:
            row.update(built=spec_d["cm"], ok=True, how="by construction")
        else:
            v_ = m.get(k_)
            if v_ is None or (isinstance(v_, float) and math.isnan(v_)):
                row.update(built=None, ok=False)
            else:
                row["built"] = round(float(v_), 2)
                row["ok"] = abs(float(v_) - spec_d["cm"]) <= spec_d["tol_cm"] + 1e-6
            if k_ in how:
                row["how"] = how[k_]
        out[k_] = row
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
    for o in (arm, suit, *[h_[0] for h_ in heads.values()]):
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
    ap.add_argument("--raw", type=Path, default=None, help="the raw root (the Meshy rigid parts of step K)")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rep, objs, heads, arm, mats = build(args)
    rigid = tomllib.loads(args.spec.read_text(encoding="utf-8"))["gate2"].get("rigid", {})
    if rigid.get("route") == "meshy":                       # step K (route A): the Meshy rigid parts
        import suit_rigid
        rep["rigid"] = suit_rigid.replace(objs, {}, arm, mats, rigid, args.raw / rigid["batch"], make_obj, log,
                                         neck_weights=neck_weights)
    bad = {k: v for k, v in rep["measured"].items() if v["ok"] is False}
    log(f"measured {len(rep['measured'])} sizes, {len(bad)} outside tolerance: " +
        ", ".join(f"{k} {v['built']} (spec {v['spec']} +-{v['tol']})" for k, v in bad.items()))
    log("neck at rest " + json.dumps(rep["neck_rest"]))
    log("ring top drawn in " + json.dumps(rep.get("ring_top_in")))
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "suit.blend"))
    rep["mesh_glb"] = str(export(args.out, arm, objs, heads))
    (args.out / "build.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log("done")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
