"""The alien's four-digit hand on a packaged body (art#431): runs inside headless Blender.

    blender -b --factory-startup --python-exit-code 1 --python tools/blender/alien_hand4.py -- \
        --glb <package.glb> --spec specs/alien_hand_dims.toml --body A|B --out <dir> \
        [--variant NAME] [--shots] [--grips relaxed,runfist] [--export]

The packaged bodies (the chameleon, body A; the axolotl, body B) came back from the D: loss with the old five-digit
hand (docs/research/2026-11-18-d-loss.md), against the engineer's rule of four digits (a thumb and three fingers;
contract.toml `[kinds.alien] fingers_unweighted = ["Little"]`). Their build inputs are lost, so the hand is replaced
on the package's own mesh:

- **The new hand** is the approved first-person hand's design (specs/fp_hand_dims.toml, concept A refined, the
  engineer's pick of 2026-11-11 and four digits of 2026-11-20): fp_hand_model.Hand's signed distance field (palm,
  three fingers, thumb, mounds), meshed by surface nets on a `grid_mm` grid in the field's own space and relaxed onto
  it, then scaled uniformly to the body (`k` = the body's old hand length, wrist to the farthest tip along the
  forearm, over the design's `hand_len_mm`; or `[body.X] scale`). A variant (`[variants.NAME]`) scales the fingers'
  width and length and the thumb's width before the field is built.
- **The hand's space** per side: the wrist the side's Hand head, u along the forearm (LowerArm head to the wrist),
  w the back of the hand (square to u, away from the old thumb), v toward the thumb. The left frame is the right's
  mirror, so one right-hand design makes both hands (the faces turned).
- **The graft**: the body's skin past `u_cut_mm` (the design's mm, scaled) on that arm is removed (the vertices
  weighted more than half to the side's LowerArm, Hand and finger bones; the UV-seam duplicates merged first), the
  new hand's surface is cut at the same station, its end ring is fitted to the body's cut ring (radius per angle
  about the forearm's centre, eased out over `blend_mm`), the two rings are bridged and the band smoothed.
- **The weights** of the new vertices are the design's (fp_hand_model.weights, smooth_thumb, the largest four),
  on the side's LowerArm, Hand, Index, Middle, Ring and Thumb bones; the Little chain keeps its bones and no weight.
- **The bones**: the Index, Middle, Ring and Thumb chains' heads and tails move to the design's joints; each keeps
  its old roll as near as its new direction allows (`align_roll` to the old z), so a grip's curl about x bends the
  new finger toward the palm as it bent the old one. The Little chain, the Hand and everything else stay.

Writes <out>/hand4.blend, <out>/hand4.json (the scale, the cut, the rings' fit, counts, the bones' old and new heads
and tails in glTF world space, the roll check), and with --shots <out>/shots/: per pose (rest, then each --grips
grip of anim_sets/alien_hands.toml or alien_poses.toml) the left hand from six sides (the hand's +-u, +-v, +-w) and a
3/4 close-up of the palm, and the whole body at game distance (front, 3/4), Workbench clay. With --export,
<out>/hand4_mesh.glb: the armature and the skin alone (no clips, no images), for tools/run.py alien-hand4's splice.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import tomllib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import alien_pose_math as PM  # noqa: E402
import fp_hand_model as FH  # noqa: E402

SIDES = ("Left", "Right")
CHAINS = {"Index": ("Proximal", "Intermediate", "Distal"), "Middle": ("Proximal", "Intermediate", "Distal"),
          "Ring": ("Proximal", "Intermediate", "Distal"), "Thumb": ("Metacarpal", "Proximal", "Distal")}
OLD_FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
T0 = time.time()


def log(msg: str) -> None:
    print(f"H4 {time.time() - T0:6.1f}s {msg}", flush=True)


# ------------------------------------------------------------------------------------------------ the spec
def load_spec(path: Path, variant: str | None) -> tuple[dict, dict]:
    """(the design's spec with the variant applied, this file's own settings); no variant: the blueprint's (the
    approved hand), or the design as it is when the blueprint names none."""
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    design = tomllib.loads((ROOT / cfg["hand"]["shape"]).read_text(encoding="utf-8"))
    variant = variant or cfg.get("blueprint", {}).get("variant")
    chain = []
    while variant:   # a variant's `like` names the variant applied before it (the thumb variants on sketch_1r's)
        if variant not in cfg.get("variants", {}) or variant in chain:
            raise SystemExit(f"no variant {variant!r} in {path}, or a loop of `like`")
        chain.append(variant)
        variant = cfg["variants"][variant].get("like")
    for name in reversed(chain):
        apply_variant(design, cfg["variants"][name])
    return design, cfg


def merge(dst: dict, src: dict) -> None:
    """src's values into dst, table by table (a value replaces, a table merges)."""
    for key, val in src.items():
        if isinstance(val, dict) and isinstance(dst.get(key), dict):
            merge(dst[key], val)
        else:
            dst[key] = val


def apply_variant(design: dict, var: dict) -> None:
    """First the variant's `design` table merged into the design's spec (any of its sizes, e.g. the centred
    layout's knuckles, palm outline and thumb, art#431), then the three fingers' width and thickness scaled
    (`finger_width`), their knuckle-to-tip length (`finger_len`; the crotch stays a share of it) and the thumb's width
    (`thumb_width`), in the design's mm."""
    merge(design, var.get("design", {}))
    fw, fl, tw = float(var.get("finger_width", 1.0)), float(var.get("finger_len", 1.0)), float(var.get("thumb_width", 1.0))
    for name in FH.DIGITS:
        f = design["fingers"][name]
        f["width"] = float(f["width"]) * fw
        f["thickness"] = float(f["thickness"]) * fw
        ku = float(f["knuckle_u"])
        f["crotch_u"] = ku + (float(f["crotch_u"]) - ku) * fl
        f["tip_u"] = ku + (float(f["tip_u"]) - ku) * fl
        if "spread_v" in var:   # the tips further apart (+) or closer (-), mm at the tip, the index and ring only
            if name != "middle":
                sgn = 1.0 if name == "index" else -1.0
                f["centre_v"] = [f["centre_v"][0], float(f["centre_v"][1]) + sgn * float(var["spread_v"])]
    t = design["fingers"]["thumb"]
    t["width"] = float(t["width"]) * tw


# ------------------------------------------------------------------------------------------------ the frames
class Frame:
    """The hand's space of one side: design mm (u along the forearm, v toward the thumb, w the back of the hand) to
    the armature object's world (m), scaled by k."""

    def __init__(self, arm, side: str, k: float = 1.0):
        b, mw = arm.data.bones, arm.matrix_world
        self.side = side
        wrist = mw @ b[side + "Hand"].head_local
        elbow = mw @ b[side + "LowerArm"].head_local
        u = (wrist - elbow).normalized()
        thumb = mw @ b[side + "ThumbMetacarpal"].head_local
        idx = mw @ b[side + "IndexProximal"].head_local
        lit = mw @ b[side + "LittleProximal"].head_local
        across = idx - lit
        across = (across - u * across.dot(u)).normalized()      # toward the thumb's side
        w = u.cross(across)
        if (thumb - wrist).dot(w) > 0.0:                         # the thumb hangs on the palm's side
            w = -w
        v = across
        self.mirror = Matrix((u, v, w)).transposed().determinant() < 0.0
        self.wrist, self.u, self.v, self.w = wrist, u, v, w
        self.set_k(k)

    def set_k(self, k: float) -> None:
        self.k = k
        R = Matrix((self.u, self.v, self.w)).transposed()
        self.M = Matrix.Translation(self.wrist) @ R.to_4x4() @ Matrix.Diagonal((0.001 * k, 0.001 * k, 0.001 * k, 1.0))
        self.Mi = self.M.inverted()
        self.np, self.npi = np.array(self.M), np.array(self.Mi)

    def to_world(self, p: np.ndarray) -> np.ndarray:
        return p @ self.np[:3, :3].T + self.np[:3, 3]

    def to_hand(self, p: np.ndarray) -> np.ndarray:
        return p @ self.npi[:3, :3].T + self.npi[:3, 3]


# ------------------------------------------------------------------------------------------------ the body
def scene_objects():
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    rigged = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == arm]
    # the skin: the mesh with a *_body_skin material, as the splice finds it (_alien_hand4.body_primitive); a dressed
    # character's garments can be larger than the body (art#199: the M8 dungarees' shirt), so size alone is not enough
    skin = [o for o in rigged if any(s.material and s.material.name.endswith("_body_skin") for s in o.material_slots)]
    body = max(skin or rigged, key=lambda o: len(o.data.vertices))
    return arm, body


def side_groups(body, side: str) -> dict[str, int]:
    keep = {}
    for g in body.vertex_groups:
        n = g.name
        if n in (side + "LowerArm", side + "Hand") or (n.startswith(side) and any(n[len(side):].startswith(f)
                                                                                   for f in OLD_FINGERS)):
            keep[n] = g.index
    return keep


def arm_share(bm, deform, groups: dict[str, int]) -> np.ndarray:
    idx = set(groups.values())
    out = np.zeros(len(bm.verts))
    for v in bm.verts:
        d = v[deform]
        tot = sum(d.values())
        if tot > 0:
            out[v.index] = sum(w for g, w in d.items() if g in idx) / tot
    return out


def hand_share(bm, deform, body, side: str) -> np.ndarray:
    idx = {g.index for g in body.vertex_groups if g.name == side + "Hand"
           or (g.name.startswith(side) and any(g.name[len(side):].startswith(f) for f in OLD_FINGERS))}
    out = np.zeros(len(bm.verts))
    for v in bm.verts:
        d = v[deform]
        tot = sum(d.values())
        if tot > 0:
            out[v.index] = sum(w for g, w in d.items() if g in idx) / tot
    return out


def ring_fn(points_vw: np.ndarray, centre: np.ndarray, bins: int = 72) -> np.ndarray:
    """The ring's radius per angle (bins over a turn) about centre: the farthest point per bin (the cut's outer
    edge), gaps filled by periodic interpolation, smoothed over 5 bins."""
    d = points_vw - centre
    ang = np.arctan2(d[:, 1], d[:, 0])
    r = np.linalg.norm(d, axis=1)
    b = ((ang + math.pi) / (2 * math.pi) * bins).astype(int) % bins
    out = np.full(bins, np.nan)
    for i in range(bins):
        m = b == i
        if m.any():
            out[i] = r[m].max()
    ok = ~np.isnan(out)
    xs = np.arange(bins)
    out = np.interp(xs, xs[ok], out[ok], period=bins)
    ker = np.ones(5) / 5.0
    return np.convolve(np.concatenate([out[-2:], out, out[:2]]), ker, mode="valid")


def ring_at(fn_bins: np.ndarray, ang: np.ndarray) -> np.ndarray:
    bins = len(fn_bins)
    x = (ang + math.pi) / (2 * math.pi) * bins - 0.5
    return np.interp(x, np.arange(bins), fn_bins, period=bins)


# ------------------------------------------------------------------------------------------------ the new hand
def hand_mesh(hand, cfg: dict) -> tuple[np.ndarray, np.ndarray]:
    """The design's surface, closed by a cap at the cut, in the design's mm: (vertices, quads)."""
    h = float(cfg["hand"]["grid_mm"])
    u_cut = float(cfg["hand"]["u_cut_mm"])

    def fn(p):
        return np.maximum(hand.sdf(p), (u_cut - 6.0) - p[:, 0])

    # (v wide enough for a thumb angled far out: the centred layout's sketch_2 at 130 cut its tip open, and the
    # straight thumb thumb_br reaches 158; art#431)
    lo, hi = [u_cut - 12.0, -150.0, -95.0], [245.0, 190.0, 80.0]
    F = FH.grid_eval(fn, lo, hi, h)
    v, f = FH.surface_nets(F, lo, h)
    v = FH.relax(v, f, fn, 6)
    return v, f, fn


def crop(v: np.ndarray, f: np.ndarray, u_cut: float) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Faces with every vertex past u_cut kept (the cap and the rows by it dropped), unused vertices removed; the
    boundary loop at the cut as an ordered list of the kept vertices' indices."""
    keep = (v[f][:, :, 0] >= u_cut).all(1)
    f = f[keep]
    used = np.unique(f)
    remap = -np.ones(len(v), np.int64)
    remap[used] = np.arange(len(used))
    v, f = v[used], remap[f]
    # boundary edges: on one face
    e = np.concatenate([f[:, [i, (i + 1) % 4]] for i in range(4)])
    key = np.sort(e, 1)
    uniq, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    bnd = e[cnt[inv.ravel()] == 1]
    nxt = {}
    for a, b in bnd:
        nxt.setdefault(int(a), []).append(int(b))
    # the loop at the cut: the boundary component with the smallest mean u
    seen, loops = set(), []
    for s in nxt:
        if s in seen:
            continue
        comp, st = [], [s]
        while st:
            q = st.pop()
            if q in seen:
                continue
            seen.add(q)
            comp.append(q)
            st.extend(nxt.get(q, []))
            st.extend(a for a, bs in nxt.items() if q in bs and a not in seen)
        loops.append(comp)
    loops.sort(key=lambda c: v[c, 0].mean())
    return v, f, loops[0] if loops else []


def cut_loops(bm, in_cut) -> list:
    """The open edges of every connected open boundary most of whose vertices pass `in_cut` (the arm's cut): whole
    loops, so a vertex the test drops at a loop's edge does not leave the ring open."""
    seen, out = set(), []
    for e0 in bm.edges:
        if not e0.is_boundary or e0 in seen:
            continue
        comp, stack = [], [e0]
        seen.add(e0)
        while stack:
            e = stack.pop()
            comp.append(e)
            for v in e.verts:
                for f in v.link_edges:
                    if f.is_boundary and f not in seen:
                        seen.add(f)
                        stack.append(f)
        verts = {v for e in comp for v in e.verts}
        if sum(1 for v in verts if in_cut(v)) > 0.5 * len(verts):
            out += comp
    return out


def loop_order(ring: list) -> list:
    """A ring's vertices in their order round its open boundary (each one's two boundary edges to ring vertices)."""
    rs = set(ring)
    nbr = {x: [e.other_vert(x) for e in x.link_edges if e.is_boundary and e.other_vert(x) in rs] for x in ring}
    bad = [x for x in ring if len(nbr[x]) != 2]
    if bad:
        raise SystemExit(f"zipper: {len(bad)} ring vertices without exactly two boundary neighbours")
    out, prev, cur = [ring[0]], None, ring[0]
    while True:
        nxt = nbr[cur][0] if nbr[cur][0] is not prev else nbr[cur][1]
        if nxt is ring[0]:
            break
        out.append(nxt)
        prev, cur = cur, nxt
        if len(out) > len(ring):
            raise SystemExit("zipper: the ring's boundary does not close")
    if len(out) != len(ring):
        raise SystemExit(f"zipper: the boundary loop has {len(out)} of the ring's {len(ring)} vertices")
    return out


def seam_state(faces: list) -> tuple[int, int]:
    """The strip's edges (and the rings') that are open or carry other than two faces, and those whose two faces run
    them the same way (a flipped neighbour): both 0 on a clean seam."""
    edges = {e for f in faces for e in f.edges}
    bad = sum(1 for e in edges if len(e.link_faces) != 2)
    same = 0
    for e in edges:
        if len(e.link_faces) == 2:
            a, b = (next(lp for lp in f.loops if lp.edge is e) for f in e.link_faces)
            same += a.vert is b.vert
    return bad, same


def zipper(bm, fr: Frame, ring_a: list, ring_b: list, body) -> list:
    """Triangles between two open rings round the forearm (the body's cut and the new hand's end), any vertex
    counts: each ring taken in its boundary's order, both turned the same way about the forearm's axis, started
    at matching angles and walked together by arc length (each step advances the ring whose next vertex comes
    first). Every triangle is wound one way, the way that runs each body ring edge against its body face, so the
    strip's winding agrees with both sides (no flipped neighbour, no edge with three faces)."""
    mw = body.matrix_world
    A, B = loop_order(list(ring_a)), loop_order(list(ring_b))

    def turned(ring):
        P = fr.to_hand(np.array([tuple(mw @ x.co) for x in ring]))
        c = P[:, 1:].mean(0)
        t = np.unwrap(np.arctan2(P[:, 2] - c[1], P[:, 1] - c[0]))
        return ring if t[-1] - t[0] > 0 else ring[::-1]

    def params(ring):
        P = np.array([tuple(mw @ x.co) for x in ring])
        d = np.linalg.norm(np.roll(P, -1, axis=0) - P, axis=1)
        return np.concatenate([[0.0], np.cumsum(d)[:-1]]) / d.sum()

    A, B = turned(A), turned(B)

    PA = fr.to_hand(np.array([tuple(mw @ x.co) for x in A]))
    PB = fr.to_hand(np.array([tuple(mw @ x.co) for x in B]))
    ca, cb = PA[:, 1:].mean(0), PB[:, 1:].mean(0)
    a0 = math.atan2(PA[0, 2] - ca[1], PA[0, 1] - ca[0])
    tb = np.arctan2(PB[:, 2] - cb[1], PB[:, 1] - cb[0])
    j0 = int(np.argmin(np.abs(np.angle(np.exp(1j * (tb - a0))))))
    B = B[j0:] + B[:j0]
    sa, sb = params(A), params(B)
    n, m = len(A), len(B)
    sa_e, sb_e = np.concatenate([sa, [1.0]]), np.concatenate([sb, [1.0]])
    tris = []
    i = j = 0
    while i < n or j < m:
        if j >= m or (i < n and sa_e[i + 1] <= sb_e[j + 1]):
            tris.append((A[i], A[(i + 1) % n], B[j % m]))
            i += 1
        else:
            tris.append((A[i % n], B[(j + 1) % m], B[j % m]))
            j += 1
    # the winding: a body face runs its boundary edge A[0] -> A[1] one way; the strip runs it the other
    # (the triangles above run it A[0] -> A[1])
    e = bm.edges.get((A[0], A[1]))
    if e is None or len(e.link_faces) != 1:
        raise SystemExit("zipper: the body ring's first edge is not an open boundary edge")
    flip = next(lp for lp in e.link_faces[0].loops if lp.edge is e).vert is A[0]
    faces = []
    for t in tris:
        if len(set(t)) < 3:
            continue
        t = t[::-1] if flip else t
        f = bm.faces.new(t)
        f.normal_update()
        faces.append(f)
    return faces


def largest_shell(ob) -> int:
    """Keeps the mesh's largest connected shell (a voxel remesh can leave a closed pocket inside or a crumb beside
    it, which QuadriFlow refuses as non-manifold) with its faces' normals made consistent; returns the vertices
    dropped."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    seen, shells = set(), []
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        stack, shell = [v0], []
        seen.add(v0.index)
        while stack:
            v = stack.pop()
            shell.append(v)
            for e in v.link_edges:
                o = e.other_vert(v)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
        shells.append(shell)
    shells.sort(key=len, reverse=True)
    drop = [v for s in shells[1:] for v in s]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    if drop:
        log(f"voxel remesh: {len(shells) - 1} shell(s) besides the hand's dropped ({len(drop)} vertices)")
    return len(drop)


def quadriflow(v: np.ndarray, f: np.ndarray, fn, target_faces: int, u_cut: float):
    """The design's closed surface (with its cap at the cut) retopologised into even quads by Blender's QuadriFlow
    (about `target_faces`), every vertex projected back onto the field (`fn`), then cut at u_cut as `crop` does:
    (vertices, faces as lists, the cut loop's indices)."""
    # the voxel remesh first (the design's mm: surface nets' sheets that touch made it non-manifold); QuadriFlow
    # refuses a remesh it reads as non-manifold now and then (a deep crotch, the centred layout's sketch_2, art#431),
    # so a few voxel sizes and seeds are tried in turn, the first that finishes taken
    r = None
    for voxel, seed in ((1.2, 1), (1.0, 1), (1.4, 1), (1.2, 2), (1.1, 3)):
        ob = FH.make_mesh("h4qf", v, np.asarray(f))
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        ob.data.remesh_voxel_size = voxel
        ob.data.use_remesh_preserve_volume = False
        bpy.ops.object.voxel_remesh()
        largest_shell(ob)
        r = bpy.ops.object.quadriflow_remesh(target_faces=int(target_faces), use_mesh_symmetry=False,
                                             use_preserve_sharp=False, use_preserve_boundary=False,
                                             smooth_normals=False, mode="FACES", seed=seed)
        if "FINISHED" in r:
            break
        log(f"quadriflow {r} at voxel {voxel} mm, seed {seed}: the next")
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(me)
    if "FINISHED" not in r:
        raise SystemExit(f"quadriflow: {r} at every voxel size and seed tried")
    me = ob.data
    nv = np.array([tuple(x.co) for x in me.vertices])
    faces = [list(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob)
    nv = FH.project(nv, fn, 4)
    keep = [q for q in faces if all(nv[i, 0] >= u_cut for i in q)]
    used = sorted({i for q in keep for i in q})
    remap = {o: k for k, o in enumerate(used)}
    nv = nv[used]
    faces = [[remap[i] for i in q] for q in keep]
    from collections import Counter
    ec = Counter()
    for q in faces:
        for i in range(len(q)):
            ec[tuple(sorted((q[i], q[(i + 1) % len(q)])))] += 1
    adj = {}
    for (a, b), c in ec.items():
        if c == 1:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    seen, loops = set(), []
    for s0 in adj:
        if s0 in seen:
            continue
        comp, st = [], [s0]
        while st:
            q = st.pop()
            if q in seen:
                continue
            seen.add(q)
            comp.append(q)
            st.extend(adj[q])
        loops.append(comp)
    loops.sort(key=lambda c: nv[c, 0].mean())
    if len(loops) != 1:
        log(f"quadriflow: {len(loops)} boundary loops after the cut (sizes {[len(c) for c in loops]})")
    return nv, faces, (loops[0] if loops else [])


def mixed_edges(faces) -> np.ndarray:
    """The unique edges of faces of any size."""
    e = {tuple(sorted((q[i], q[(i + 1) % len(q)]))) for q in faces for i in range(len(q))}
    return np.array(sorted(e), np.int64)


def decimate(v: np.ndarray, f, target: int):
    """The design's dense surface collapsed to about `target` vertices (Blender's Decimate, collapse, triangulated
    where it must be), its cut loop found again: (vertices, faces as lists, the loop's ordered indices)."""
    ob = FH.make_mesh("h4tmp", v, np.asarray(f))
    mod = ob.modifiers.new("dec", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = min(1.0, target / max(len(v), 1))
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    nv = np.array([tuple(x.co) for x in me.vertices])
    faces = [list(p.vertices) for p in me.polygons]
    ob.evaluated_get(dg).to_mesh_clear()
    bpy.data.objects.remove(ob)
    from collections import Counter
    ec = Counter()
    for q in faces:
        for i in range(len(q)):
            ec[tuple(sorted((q[i], q[(i + 1) % len(q)])))] += 1
    adj = {}
    for (a, b), c in ec.items():
        if c == 1:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    seen, loops = set(), []
    for s0 in adj:
        if s0 in seen:
            continue
        comp, st = [], [s0]
        while st:
            q = st.pop()
            if q in seen:
                continue
            seen.add(q)
            comp.append(q)
            st.extend(adj[q])
        loops.append(comp)
    loops.sort(key=lambda c: nv[c, 0].mean())
    return nv, faces, (loops[0] if loops else [])


# ------------------------------------------------------------------------------------------------ the build
def build(args, design: dict, cfg: dict) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(args.glb))
    arm, body = scene_objects()
    if arm.animation_data:   # the import plays the first clip: the build and the shots are at rest
        arm.animation_data.action = None
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
    bpy.context.view_layer.objects.active = body
    report: dict = {"glb": str(args.glb), "body": args.body, "variant": args.variant, "sides": {}}
    bodycfg = cfg.get("body", {}).get(args.body, {})
    u_cut = float(cfg["hand"]["u_cut_mm"])
    blend = float(cfg["hand"]["blend_mm"])
    hand = FH.Hand(design)
    log("design field built")
    hv, hf, fn = hand_mesh(hand, cfg)
    log(f"design mesh {len(hv)} v {len(hf)} f (closed)")
    if cfg["hand"].get("mesher", "quadriflow") == "quadriflow":
        hv, hf, hloop = quadriflow(hv, hf, fn, int(cfg["hand"]["hand_quads"]), u_cut)
    else:
        hv, hf, hloop = crop(hv, hf, u_cut)
        hv, hf, hloop = decimate(hv, hf, int(cfg["hand"].get("hand_verts", 3200)))
    log(f"hand mesh {len(hv)} v {len(hf)} f, cut loop {len(hloop)}")
    names, W = FH.weights(hand, hv)
    W, smoothed = FH.smooth_thumb(names, W, mixed_edges(hf), design)
    stub = names.index("UpperArm") if "UpperArm" in names else None
    if stub is not None:
        W[:, stub] = 0.0
    order, top = FH.top4(W)
    design_len = float(design["hand"]["hand_len_mm"])
    win = float(cfg["hand"].get("ring_window_mm", 40.0))

    me = body.data
    mw_b = body.matrix_world
    body_slot = next((i for i, s in enumerate(body.material_slots) if s.material and "body" in s.material.name), 0)
    bm = bmesh.new()
    bm.from_mesh(me)
    deform = bm.verts.layers.deform.verify()
    uvl = bm.loops.layers.uv.active
    fresh = bm.verts.layers.int.new("h4_fresh")   # the vertices whose normals are recomputed (hand, bridge, band)
    old_bones = {b.name: (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local,
                          (arm.matrix_world.to_3x3() @ b.z_axis).normalized()) for b in arm.data.bones}
    frames = {}
    for side in SIDES:
        fr = Frame(arm, side, 1.0)
        groups = side_groups(body, side)
        bm.verts.ensure_lookup_table()
        co = np.array([tuple(v.co) for v in bm.verts])
        world = co @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
        share = arm_share(bm, deform, groups)
        hshare = hand_share(bm, deform, body, side)
        P = fr.to_hand(world)                       # mm, k = 1
        old_hand = hshare > 0.5
        old_len = float(P[old_hand, 0].max())
        k = float(bodycfg.get("scale", old_len / design_len))
        fr.set_k(k)
        frames[side] = fr
        P = fr.to_hand(world)                       # design mm
        arm_v = share > 0.5
        # the UV seams' duplicates on the arm merged, so the cut leaves one loop
        near = [bm.verts[i] for i in np.nonzero(arm_v)[0]]
        bmesh.ops.remove_doubles(bm, verts=near, dist=1e-6)
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        co = np.array([tuple(v.co) for v in bm.verts])
        world = co @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
        share = arm_share(bm, deform, groups)
        P = fr.to_hand(world)
        cut_v = (share > 0.5) & (P[:, 0] > u_cut)
        dead = [f for f in bm.faces if any(cut_v[v.index] for v in f.verts)]
        bmesh.ops.delete(bm, geom=dead, context="FACES_ONLY")
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        co = np.array([tuple(v.co) for v in bm.verts])
        world = co @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
        P = fr.to_hand(world)
        share = arm_share(bm, deform, groups)
        # the cut cleaned into one simple loop: a vertex the cut pinches (two loops touching, 4 open edges) or a face
        # hanging on two open edges goes with its faces on the hand's side (body B's cut left two pinches)
        cleaned = 0
        for _ in range(20):
            # the ring's window before the cut (design mm): 40 on the bare packages (body B's cut is irregular); a
            # dressed body (art#199) has the cut sleeve's hole a few cm before it, whose rim joined the ring
            bedges = cut_loops(bm, lambda v: share[v.index] > 0.3 and P[v.index, 0] > u_cut - win)
            deg: dict = {}
            for e in bedges:
                for v in e.verts:
                    deg[v] = deg.get(v, 0) + 1
            pinch = [v for v, d in deg.items() if d != 2]
            ears = {f for e in bedges for f in e.link_faces if sum(x.is_boundary for x in f.edges) >= 2}
            if not pinch and not ears:
                break
            kill = set(ears)
            for v in pinch:
                kill |= {f for f in v.link_faces
                         if np.mean([P[x.index, 0] for x in f.verts]) >= P[v.index, 0] - 1.0}
            if not kill:
                raise SystemExit(f"{side}: the cut ring has {len(pinch)} pinched vertices that no face can free")
            bmesh.ops.delete(bm, geom=list(kill), context="FACES_ONLY")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
            cleaned += len(kill)
            bm.verts.ensure_lookup_table()
            bm.verts.index_update()
            co = np.array([tuple(v.co) for v in bm.verts])
            world = co @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
            P = fr.to_hand(world)
            share = arm_share(bm, deform, groups)
        else:
            raise SystemExit(f"{side}: the cut ring is still pinched after 20 rounds")
        bverts = sorted({v.index for e in bedges for v in e.verts})
        if not bverts:
            raise SystemExit(f"{side}: no cut ring on the body")
        ring_b = P[bverts]
        c_b = ring_b[:, 1:].mean(0)
        r_b = ring_fn(ring_b[:, 1:], c_b)
        # the design's hand on this side, its cut ring fitted to the body's
        v = hv.copy()
        ring_h = v[hloop]
        c_h = ring_h[:, 1:].mean(0)
        r_h = ring_fn(ring_h[:, 1:], c_h)
        u0 = float(ring_h[:, 0].mean())
        s = np.clip(1.0 - (v[:, 0] - u0) / blend, 0.0, 1.0)
        s = s * s * (3.0 - 2.0 * s)
        d = v[:, 1:] - c_h
        ang = np.arctan2(d[:, 1], d[:, 0])
        r = np.linalg.norm(d, axis=1)
        r_new = r + (ring_at(r_b, ang) - ring_at(r_h, ang)) * s
        c_new = c_h + (c_b - c_h) * s[:, None]
        v[:, 1:] = c_new + d / np.maximum(r, 1e-9)[:, None] * r_new[:, None]
        # the hand's ring brought to the body ring's station (the gap one row)
        gap = float(np.median(np.diff(np.sort(ring_b[:, 0])))) if len(ring_b) > 1 else 0.0
        u_b = float(ring_b[:, 0].max())
        v[:, 0] += ((u_b + float(cfg["hand"].get("gap_mm", 2.0))) - u0) * s
        wv = fr.to_world(v)
        mwi = np.array(body.matrix_world.inverted())
        lv = wv @ mwi[:3, :3].T + mwi[:3, 3]
        base = len(bm.verts)
        bm.verts.ensure_lookup_table()
        ring_set = {bm.verts[i] for i in bverts}
        new = [bm.verts.new(tuple(p)) for p in lv]
        new_set = set(new)
        for x in new + list(ring_set):
            x[fresh] = 1
        bm.verts.ensure_lookup_table()
        gidx = {n: body.vertex_groups[side + n].index for n in names if (side + n) in body.vertex_groups}
        for i, bv in enumerate(new):
            dv = bv[deform]
            for kk in range(4):
                if top[i, kk] > 0 and names[order[i, kk]] in gidx:
                    dv[gidx[names[order[i, kk]]]] = float(top[i, kk])
        newf = []
        for q in hf:
            vs = [new[j] for j in (list(q)[::-1] if fr.mirror else q)]
            try:
                newf.append(bm.faces.new(vs))
            except ValueError:
                pass
        for f in newf:
            f.smooth = True
            f.material_index = body_slot
        bm.verts.index_update()
        bridge_faces = zipper(bm, fr, sorted(ring_set, key=lambda x: x.index), [new[j] for j in hloop], body)
        for f in bridge_faces:
            f.smooth = True
            f.material_index = body_slot
        bridged = len(bridge_faces)
        res = {"faces": bridge_faces}
        seam = seam_state(bridge_faces)
        # the band smoothed: within band_mm of the bridge on both sides (design mm), eased, the rest held
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        co = np.array([tuple(x.co) for x in bm.verts])
        world = co @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
        P = fr.to_hand(world)
        share = arm_share(bm, deform, groups | gidx)
        band = float(cfg["hand"].get("band_mm", 14.0))
        mid = u_b + 1.0
        wgt = np.clip(1.0 - np.abs(P[:, 0] - mid) / band, 0.0, 1.0) * (share > 0.3)
        adj = [[e.other_vert(x).index for e in x.link_edges] for x in bm.verts]
        for _ in range(int(cfg["hand"].get("band_rounds", 12))):
            avg = np.array([co[a].mean(0) if a else co[i] for i, a in enumerate(adj)])
            co = co + 0.5 * wgt[:, None] * (avg - co)
        for i, x in enumerate(bm.verts):
            if wgt[i] > 0:
                x.co = Vector(tuple(co[i]))
                x[fresh] = 1
        # the new faces' UVs: the design's (u, v) laid flat into `uv_rect` of the body's atlas, a corner of plain
        # skin (the body's albedo is one teal, std under 0.02, and its normal map flat: no paint is lost)
        if uvl is not None:
            x0, y0, x1, y1 = (float(t) for t in cfg["hand"]["uv_rect"])
            bridge_set = set(res.get("faces", []))
            co_all = np.array([tuple(mw_b @ x.co) for x in bm.verts])
            Pv = fr.to_hand(co_all)
            for f in bm.faces:
                if f in bridge_set or all(x[fresh] and x not in ring_set for x in f.verts):
                    for lp in f.loops:
                        q = Pv[lp.vert.index]
                        su = min(max((q[0] - (u_cut - 20.0)) / (250.0 - (u_cut - 20.0)), 0.0), 1.0)
                        sv = min(max((q[1] + 130.0) / 260.0, 0.0), 1.0)
                        lp[uvl].uv = (x0 + (x1 - x0) * sv, y0 + (y1 - y0) * su)
        report["sides"][side] = {"uv_rect": cfg["hand"]["uv_rect"], "k": round(k, 4), "old_len_mm": round(old_len, 1), "mirror": fr.mirror,
                                 "body_ring_verts": len(bverts), "hand_ring_verts": len(hloop),
                                 "ring_radius_body_mm": [round(float(r_b.min()), 1), round(float(r_b.max()), 1)],
                                 "ring_radius_hand_mm": [round(float(r_h.min()), 1), round(float(r_h.max()), 1)],
                                 "centre_shift_mm": round(float(np.linalg.norm(c_b - c_h)), 2),
                                 "ring_gap_mm": round(gap, 2), "bridge_faces": bridged, "seam_open_edges": seam[0],
                                 "seam_flipped_edges": seam[1],
                                 "new_verts": len(new), "removed_faces": len(dead) + cleaned,
                                 "cut_cleaned_faces": cleaned}
        log(f"{side}: k {k:.3f}, old hand {old_len:.0f} mm, ring {len(bverts)} / {len(hloop)}, bridged {bridged}")
    bm.to_mesh(me)
    bm.free()
    me.update()
    renormal(me)
    report["joints_gltf"], report["joint_moves_mm"] = new_joints(arm, hand, frames, old_bones)
    report["counts"] = {"verts": len(me.vertices), "faces": len(me.polygons)}
    report["smoothed_thumb_verts"] = smoothed
    return report, arm, body, frames


def renormal(me) -> None:
    """The custom normals the package carried kept everywhere but on the hand, the bridge and the smoothed band
    (`h4_fresh`), whose corners take the mesh's own smooth normals; the marker attribute removed."""
    att = me.attributes.get("h4_fresh")
    flag = [0] * len(me.vertices)
    if att is not None:
        att.data.foreach_get("value", flag)
    cn = [tuple(c.vector) for c in me.corner_normals]
    loops = [lp.vertex_index for lp in me.loops]
    custom = [(0.0, 0.0, 0.0) if flag[v] else cn[i] for i, v in enumerate(loops)]
    me.normals_split_custom_set(custom)
    if att is not None:
        me.attributes.remove(att)


def to_gltf(p: Vector) -> list[float]:
    """Blender's world (Z up) to glTF's (Y up), as the importer placed it."""
    return [float(p.x), float(p.z), float(-p.y)]


def new_joints(arm, hand, frames: dict, old: dict) -> tuple[dict, dict]:
    """The four digits' joints at the design's places, glTF space (the splice moves them; Blender's bones stay)."""
    out, moves = {}, {}
    for side, fr in frames.items():
        for chain, phs in CHAINS.items():
            for ph in phs:
                name = side + chain + ph
                hd = fr.M @ Vector(tuple(float(x) for x in hand.joints[chain + ph][0]))
                out[name] = to_gltf(hd)
                moves[name] = round((hd - old[name][0]).length * 1000.0, 1)
    return out, moves


def clear_clip(arm) -> None:
    if arm.animation_data:
        arm.animation_data.action = None
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)


def play(arm, clip: str | None, share: float) -> None:
    """The armature at rest (clip None) or at a share of a clip's frames (the action named like the clip)."""
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    clear_clip(arm)
    sc = bpy.context.scene
    if clip:
        acts = [a for a in bpy.data.actions if a.name == clip or a.name.startswith(clip)]
        if not acts:
            raise SystemExit(f"no action for {clip}: {[a.name for a in bpy.data.actions][:30]}")
        act = sorted(acts, key=lambda a: len(a.name))[0]
        arm.animation_data_create()
        arm.animation_data.action = act
        if getattr(act, "slots", None) and len(act.slots):
            arm.animation_data.action_slot = act.slots[0]
        f0, f1 = act.frame_range
        sc.frame_set(int(round(f0 + (f1 - f0) * share)))
    else:
        sc.frame_set(0)
    bpy.context.view_layer.update()


def stage() -> None:
    sc = bpy.context.scene
    for o in bpy.data.objects:   # the recovered GLB's 2 m Icosphere round the character (no skin) hides it
        if o.type == "MESH" and o.find_armature() is None:
            o.hide_render = True
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "SINGLE"
    sh.single_color = (0.42, 0.72, 0.70)
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_specular_highlight = True
    sc.display.render_aa = "16"
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    w = bpy.data.worlds.new("w") if not sc.world else sc.world
    sc.world = w
    w.color = (0.32, 0.32, 0.32)


def hand_points(body, arm, side: str) -> np.ndarray:
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    names = {g.index: g.name for g in body.vertex_groups}
    pts = []
    for v in body.data.vertices:
        hw = sum(g.weight for g in v.groups if names[g.group] == side + "Hand"
                 or any(names[g.group] == side + c + p for c, ps in CHAINS.items() for p in ps))
        if hw > 0.5:
            pts.append(tuple(body.matrix_world @ me.vertices[v.index].co))
    ev.to_mesh_clear()
    return np.array(pts)


def shoot(cam, path: Path, res: tuple[int, int]) -> None:
    sc = bpy.context.scene
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def look_cam(name: str, loc: Vector, target: Vector, up: Vector, ortho: float | None, lens: float = 50.0):
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(cam)
    fwd = (target - loc).normalized()
    right = fwd.cross(up).normalized()
    upv = right.cross(fwd)
    m = Matrix((right, upv, -fwd)).transposed().to_4x4()
    m.translation = loc
    cam.matrix_world = m
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    else:
        cd.lens = lens
    cd.clip_start = 0.01
    cd.clip_end = 100.0
    return cam


VIEWS = (("back", "w", 1), ("palm", "w", -1), ("thumb", "v", 1), ("outer", "v", -1), ("tips", "u", 1),
         ("wrist", "u", -1))


VIEW_NOTE = {"wrist": "a cutaway: the camera sits up the arm, so its near plane cuts the forearm open (not a hole in "
                      "the mesh)"}


def shots(out: Path, arm, body, poses: list, side: str = "Left") -> list[str]:
    """Per pose (label, clip or None for the rest, share of the clip) the side's hand from its six sides (the
    hand's +-u, +-v, +-w, orthographic, framed on the posed hand), the palm's 3/4 close-up (perspective, 0.45 m) and
    the whole body from 4.5 m (front and 3/4, lens 50, 1280x720, the game's distance)."""
    stage()
    files = []
    sd = out / "shots"
    sd.mkdir(parents=True, exist_ok=True)
    play(arm, None, 0.0)
    fr = Frame(arm, side, 1.0)   # the rest's frame; each pose turns it by the Hand bone's turn
    for label, clip, share in poses:
        play(arm, clip, share)
        pts = hand_points(body, arm, side)
        if not len(pts):
            raise SystemExit(f"{label}: no hand vertices to frame")
        c = Vector(tuple(pts.mean(0)))
        ext = float(np.ptp(pts, 0).max())
        pb = arm.pose.bones[side + "Hand"]
        rot = arm.matrix_world.to_3x3() @ (pb.matrix.to_3x3() @ pb.bone.matrix_local.to_3x3().inverted())
        axes = {"u": (rot @ fr.u).normalized(), "v": (rot @ fr.v).normalized(), "w": (rot @ fr.w).normalized()}
        for vname, ax, sgn in VIEWS:
            d = axes[ax] * sgn
            up = axes["u"] if ax != "u" else axes["w"]
            dist = 1.5 if ax != "u" else ext * 0.75
            cam = look_cam(f"c_{vname}", c + d * dist, c, up, ext * 1.3)
            p = sd / f"{label}_{vname}.png"
            shoot(cam, p, (640, 640))
            files.append(str(p))
        d = (-axes["w"] + axes["v"] * 0.7 + axes["u"] * 0.4).normalized()
        cam = look_cam("c_palm34", c + d * 0.45, c, axes["u"], None, 50.0)
        p = sd / f"{label}_palm34.png"
        shoot(cam, p, (640, 640))
        files.append(str(p))
        top = max((body.matrix_world @ x.co).z for x in body.data.vertices)
        for vname, yaw in (("game_front", 0.0), ("game_34", 40.0)):
            a = math.radians(yaw)
            loc = Vector((4.5 * math.sin(a), -4.5 * math.cos(a), 1.6))
            cam = look_cam("c_" + vname, loc, Vector((0.0, 0.0, top * 0.55)), Vector((0, 0, 1)), None, 50.0)
            p = sd / f"{label}_{vname}.png"
            shoot(cam, p, (1280, 720))
            files.append(str(p))
        log(f"shots {label}: centre {tuple(round(x, 3) for x in c)} extent {ext:.3f} m")
    play(arm, None, 0.0)
    return files


DEFAULT_POSES = ("rest:-:0,Idle:Idle_Loop:0,Walk:Walk_Loop:0.3,Jog:Jog_Fwd_Loop:0.25,Sprint:Sprint_Fwd_Loop:0.25,"
                 "Crouch:Crouch_Fwd_Loop:0.5,Talk:Talk_Upper_Loop:0.5,JumpStart:Jump_Start:0.6,"
                 "JumpAir:Jump_Air_Loop:0.5,JumpLand:Jump_Land:0.3")


def parse_poses(text: str) -> list:
    out = []
    for item in text.split(","):
        label, clip, share = item.split(":")
        out.append((label, None if clip == "-" else clip, float(share)))
    return out


def export_mesh(out: Path, arm, body) -> Path:
    path = out / "hand4_mesh.glb"
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = arm
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_animations=False,
                              export_skins=True, export_morph=False, export_image_format="NONE",
                              export_apply=False, export_yup=True, export_tangents=True, export_normals=True,
                              export_texcoords=True)
    return path


def main(argv) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", type=Path, required=True)
    ap.add_argument("--spec", type=Path, default=ROOT / "specs" / "alien_hand_dims.toml")
    ap.add_argument("--body", choices=("A", "B"), help="build: the body's settings in the spec")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--shots", action="store_true", help="build: the rest's shots")
    ap.add_argument("--export", action="store_true", help="build: the mesh GLB for the splice")
    ap.add_argument("--clips", default=None, help="shots of a spliced GLB's clips instead of a build: "
                    "label:clip:share,... ('-' for the rest; 'default' for every clip that poses the fingers)")
    ap.add_argument("--side", default="Left", choices=SIDES)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.clips:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(args.glb))
        arm, body = scene_objects()
        poses = parse_poses(DEFAULT_POSES if args.clips == "default" else args.clips)
        files = shots(args.out, arm, body, poses, args.side)
        (args.out / "shots.json").write_text(json.dumps({"glb": str(args.glb), "poses": poses, "files": files,
                                                         "notes": VIEW_NOTE}, indent=1), encoding="utf-8")
        log("done")
        return
    if not args.body:
        raise SystemExit("--body is needed for a build")
    design, cfg = load_spec(args.spec, args.variant)
    report, arm, body, frames = build(args, design, cfg)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "hand4.blend"))
    if args.shots:
        report["shots"] = shots(args.out, arm, body, [("rest", None, 0.0)], "Left")
    if args.export:
        report["mesh_glb"] = str(export_mesh(args.out, arm, body))
    (args.out / "hand4.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    log("done")
    print("HAND4 " + json.dumps({s: report["sides"][s] for s in report["sides"]}))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
