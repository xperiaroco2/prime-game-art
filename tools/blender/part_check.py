"""The gills' and hands' shape check of an alien character (art#415: body B passed godot-check with her gills folded
together over her head in Idle, fins at her wrists and her fingers crossing in his curls), in headless Blender.
Run by the `part-check` command (tools/runner/commands/part_check.py, docs/godot.md "Part check").

    blender -b --factory-startup --python-exit-code 1 --python tools/blender/part_check.py -- \
        --glb <character.glb> --source <the head's source glb> --ref <body A's glb> --out <measure.json> [--frames 24]

Measures, written to --out (the command judges them):
- `gills.drift_mm` per clip: the largest move of a gill vertex in its Head bone's frame between the rest and any
  sampled frame (the package keys no spring: the gills ride the head rigidly);
- `gills.shape_mm`: the gills' rest shape against the source's, both in their Head bone's rest frame, the source's
  centred on the character's (the head moves rigidly with the neck ring): the largest nearest-point distance (both
  ways, so a gill folded, cut or stretched shows);
- `hands.rough_*`: the hand and wrist surface's roughness at rest (each vertex's distance from its neighbours' mean;
  99th percentile and largest) on the character and on the source (the fit's fins at the wrist: 12-16 mm);
- `hands.pen` per clip, on the character and on body A: the fingers' tips (their intermediate and distal vertices)
  inside a neighbouring finger (their distance to that finger's bone segment under its rest radius), as the share
  of tip vertices and the deepest in mm, over the sampled frames; the thumb is left out both ways
  (`part_digits.CAPSULE_SKIP`: its capsules are as thick as the thumb; the engineer on art#431, "Так, винось
  палець"), to `hands.part_pen` and the thumb-tucked check;
- `hands.part_pen` per clip, on the character and on body A (prime-game#1782: a curled digit's tip sank into the palm,
  which `pen` does not test): every digit's tip (its last two bones: the thumb's proximal and distal) against the rest
  of its hand's mesh (the palm and the thumb's base, the other digits, its own base, the forearm), as the share of tip
  vertices inside and the deepest in mm (the distance to that surface) over the sampled frames. A tip vertex is inside
  where it lies behind the nearest triangle and its generalized winding number about those triangles is over a half (the
  digit's own opening in the surface keeps a vertex near it from reading as inside); tip vertices within TIP_ROOT_MM of
  the palm or the digit's own base at rest are its root and are not tested. The digits are read from the rig (every
  child chain of the Hand bone, `part_digits.py`), so a hand with four digits is tested as it is.
- `hands.tuck` per clip and side, at every frame of the clip (the engineer on art PR #434: in the runs the folded thumb
  stood up out of the fist, a hook over the back of the hand, and stills from the fist's best side hid it): the thumb's
  tip (its last phalanx's vertices within TUCK_CAP_MM of its end at rest) against the fist's envelope. `above_mm`: the
  tip's highest vertex over the back of the hand's plane through the index's and middle finger's knuckles (their first
  phalanges' heads; the plane holds the line from the wrist to the knuckles and the line across them, its normal
  toward the back of the hand); `gap_mm`: the tip's least distance to the index's and middle finger's surface;
  `out_mm`: how far the tip reaches past the index finger's outer side (toward the thumb; the hook along the index's
  side); `point`: the last phalanx's direction toward the back of the hand (1 straight up out of the fist, -1 into
  the palm). The command judges them on the clips whose grip closes the hand.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import kdtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import part_digits  # noqa: E402  (plain Python, no bpy)

PREFIX = "CharacterArmature|"
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
NEIGHBOURS = (("Thumb", "Index"), ("Index", "Middle"), ("Middle", "Ring"), ("Ring", "Little"))
HAND_RADIUS_M = 0.05  # the wrist band in the roughness measure: within this of the Hand bone's head, forearm side
TIP_ROOT_MM = 8.0  # part_pen: a tip vertex this close to the palm or its own base at rest is its root, not tested
TUCK_CAP_MM = 10.0  # tuck: the thumb's tip is its last phalanx's vertices within this of its end at rest


def load(path: str):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(Path(path).resolve()), disable_bone_shape=True)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]
    char = max(meshes, key=lambda o: len(o.data.vertices))
    ad = arm.animation_data_create()
    for tr in ad.nla_tracks:
        tr.mute = True
    return arm, char


def dominant(char) -> np.ndarray:
    """Each vertex's largest-weight group name ('' without weights)."""
    gn = {g.index: g.name for g in char.vertex_groups}
    out = []
    for v in char.data.vertices:
        out.append(gn[max(v.groups, key=lambda g: g.weight).group] if v.groups else "")
    return np.array(out, dtype=object)


def coords(char) -> np.ndarray:
    """The deformed vertices in world space at the current pose."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = char.evaluated_get(dg)
    me = ev.to_mesh()
    a = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", a)
    ev.to_mesh_clear()
    a = a.reshape(-1, 3)
    m = np.array(char.matrix_world)
    return a @ m[:3, :3].T + m[:3, 3]


def rest(arm) -> None:
    arm.animation_data.action = None
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()


def clips() -> list:
    return sorted(bpy.data.actions, key=lambda a: a.name)


def clip_name(act) -> str:
    n = act.name[len(PREFIX):] if act.name.startswith(PREFIX) else act.name
    return n[:-5] if n.endswith("_Loop") else n


def frames_of(act, n: int) -> list:
    f0, f1 = act.frame_range
    return sorted({int(round(f0 + (f1 - f0) * k / max(1, n - 1))) for k in range(n)})


def play(arm, act, frame: int) -> None:
    arm.data.pose_position = "POSE"
    ad = arm.animation_data
    ad.action = act
    if getattr(act, "slots", None) and len(act.slots):
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()


def bone_world(arm, name: str, posed: bool) -> np.ndarray:
    m = arm.pose.bones[name].matrix if posed else arm.data.bones[name].matrix_local
    return np.array(arm.matrix_world @ m)


def local(points: np.ndarray, m: np.ndarray) -> np.ndarray:
    inv = np.linalg.inv(m)
    return points @ inv[:3, :3].T + inv[:3, 3]


def segment_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = b - a
    t = np.clip(((p - a) @ d) / max(float(d @ d), 1e-12), 0.0, 1.0)
    return np.linalg.norm(p - (a + t[:, None] * d), axis=1)


def segments(arm, posed: bool) -> dict:
    out = {}
    for b in arm.data.bones:
        pb = arm.pose.bones[b.name]
        h, t = (pb.head, pb.tail) if posed else (b.head_local, b.tail_local)
        mw = arm.matrix_world
        out[b.name] = (np.array(mw @ h), np.array(mw @ t))
    return out


def finger_bones(arm, side: str, finger: str) -> list:
    return [b.name for b in arm.data.bones if b.name.startswith(side + finger)]


def roughness(char, sel: np.ndarray, co: np.ndarray) -> np.ndarray:
    me = char.data
    e = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    n = len(co)
    s, c = np.zeros((n, 3)), np.zeros(n)
    np.add.at(s, e[:, 0], co[e[:, 1]])
    np.add.at(s, e[:, 1], co[e[:, 0]])
    np.add.at(c, e[:, 0], 1)
    np.add.at(c, e[:, 1], 1)
    ok = sel & (c > 0)
    return np.linalg.norm(co[ok] - s[ok] / c[ok][:, None], axis=1)


def hand_zone(arm, dom: np.ndarray, co: np.ndarray) -> np.ndarray:
    """The hands' vertices and the forearms' within HAND_RADIUS_M of the wrist joint."""
    sel = np.zeros(len(dom), dtype=bool)
    for side in ("Left", "Right"):
        hb = [n for n in (b.name for b in arm.data.bones) if n == side + "Hand" or any(
            n.startswith(side + f) for f in FINGERS)]
        sel |= np.isin(dom, hb)
        w = np.array(arm.matrix_world @ arm.data.bones[side + "Hand"].head_local)
        sel |= (dom == side + "LowerArm") & (np.linalg.norm(co - w, axis=1) < HAND_RADIUS_M)
    return sel


def penetration(arm, char, dom: np.ndarray, n_frames: int) -> dict:
    """Per clip the fingers' tips inside a neighbouring finger (see the module's docstring)."""
    rest(arm)
    co0 = coords(char)
    seg0 = segments(arm, False)
    radius, tips = {}, {}
    names = [b.name for b in arm.data.bones]
    for side in ("Left", "Right"):
        for f in FINGERS:
            for b in finger_bones(arm, side, f):
                idx = np.nonzero(dom == b)[0]
                if len(idx):
                    radius[b] = float(np.median(segment_dist(co0[idx], *seg0[b])))
            tips[side + f] = np.nonzero(np.isin(dom, [b for b in finger_bones(arm, side, f)
                                                      if b.endswith(("Intermediate", "Distal"))]))[0]
    out = {}
    for act in clips():
        worst_share, worst_mm, where = 0.0, 0.0, ""
        for fr in frames_of(act, n_frames):
            play(arm, act, fr)
            co = coords(char)
            seg = segments(arm, True)
            inside, total = 0, 0
            for side in ("Left", "Right"):
                for a, b in NEIGHBOURS:
                    for f, g in ((a, b), (b, a)):
                        p = co[tips[side + f]]
                        bones = part_digits.capsule_bones(names, side, f, g)
                        if not len(p) or not bones:  # no tips, or a pair left out (CAPSULE_SKIP): not counted
                            continue
                        depth, deep_bone = np.zeros(len(p)), ""
                        for gb in bones:
                            if gb in radius:
                                d = radius[gb] - segment_dist(p, *seg[gb])
                                if float(d.max()) > float(depth.max()):
                                    deep_bone = gb
                                depth = np.maximum(depth, d)
                        inside += int((depth > 0).sum())
                        total += len(p)
                        if float(depth.max()) * 1000 > worst_mm:
                            worst_mm, where = float(depth.max()) * 1000, f"{side}{f} in {deep_bone}, frame {fr}"
            worst_share = max(worst_share, inside / max(1, total))
        out[clip_name(act)] = {"share": round(worst_share, 4), "deepest_mm": round(worst_mm, 2), "deepest_at": where}
    return out


def triangles(char) -> np.ndarray:
    """The mesh's triangles as vertex index triples (the evaluated mesh keeps them: an armature only)."""
    me = char.data
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", t)
    return t.reshape(-1, 3)


def winding(p: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """Each point's generalized winding number about the triangles (m, 3, 3): about 1 inside a closed surface, 0
    outside; a surface with a hole loses the hole's solid angle (Jacobson et al. 2013; Van Oosterom-Strackee)."""
    out = np.empty(len(p))
    for i in range(0, len(p), 32):
        q = p[i:i + 32, None, :]
        a, b, c = (tri[None, :, k, :] - q for k in range(3))
        la, lb, lc = (np.linalg.norm(v, axis=2) for v in (a, b, c))
        num = np.einsum("nmk,nmk->nm", a, np.cross(b, c))
        den = (la * lb * lc + np.einsum("nmk,nmk->nm", a, b) * lc + np.einsum("nmk,nmk->nm", a, c) * lb
               + np.einsum("nmk,nmk->nm", b, c) * la)
        out[i:i + 32] = np.arctan2(num, den).sum(axis=1) / (2 * np.pi)
    return out


def nearest(co: np.ndarray, tris: np.ndarray, p: np.ndarray) -> tuple:
    """Each point's distance to the triangles (vertex indices into co), the nearest triangle and whether the point
    lies behind that triangle's face."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    used, inv = np.unique(tris, return_inverse=True)
    bvh = BVHTree.FromPolygons([tuple(v) for v in co[used]], inv.reshape(-1, 3).tolist())
    dist, idx, behind = np.empty(len(p)), np.zeros(len(p), dtype=np.int64), np.zeros(len(p), dtype=bool)
    for i, q in enumerate(p):
        loc, nor, k, d = bvh.find_nearest(Vector(q))
        dist[i], idx[i] = d, k
        behind[i] = (Vector(q) - loc).dot(nor) < 0
    return dist, idx, behind


def hand_parts(arm, char, dom: np.ndarray) -> dict:
    """Per side and digit (read from the rig: part_digits.digits) what part_pen tests: the digit's tip vertices
    (part_digits.tip_bones: its two outer phalanges'), and the triangles of the rest of its hand (the palm
    and the thumb's base, the other digits, its own base, the forearm) with each one's bone."""
    tris = triangles(char)
    rest(arm)
    co0 = coords(char)
    parents = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
    out = {}
    for side in ("Left", "Right"):
        chains = part_digits.digits(parents, side, weighted={str(b) for b in np.unique(dom)})
        hand = {side + "Hand", side + "LowerArm"} | {b for c in chains.values() for b in c}
        for name, chain in chains.items():
            tip_bones = set(part_digits.tip_bones(chain))
            t = tris[np.isin(dom, sorted(hand - tip_bones))[tris].all(axis=1)]
            base = tris[np.isin(dom, sorted({side + "Hand", side + "LowerArm"} | (set(chain) - tip_bones)))[tris]
                        .all(axis=1)]
            tip = np.nonzero(np.isin(dom, sorted(tip_bones)))[0]
            if not len(tip) or not len(t):
                continue  # a digit the mesh does not weight, or a hand with nothing else
            # a tip vertex within TIP_ROOT_MM of the palm or its digit's own base at rest is the tip's root (body A's
            # little finger has no Proximal vertices): it lies on the hole the tip leaves in the rest of the hand,
            # neither in nor out, and bends in its own crease
            root = (nearest(co0, base, co0[tip])[0] * 1000 < TIP_ROOT_MM) if len(base) else np.zeros(len(tip), bool)
            out[side + name] = {"tip": tip[~root], "tris": t, "bone": dom[t[:, 0]], "roots": int(root.sum())}
    return out


def digit_report(parts: dict) -> dict:
    """Per digit part_pen tests, read from the rig, its tip vertices tested and the ones skipped as its root, for the
    report: a digit missing here, or with most of its tip skipped, is a blind spot of the test."""
    return {d: {"tested": len(pt["tip"]), "root": pt["roots"]} for d, pt in parts.items()}


def part_pen(arm, char, parts: dict, n_frames: int) -> dict:
    """Per clip every digit's tip (hand_parts) inside the rest of its hand's mesh (see the module's docstring)."""
    out = {}
    for act in clips():
        worst_share, worst_mm, where = 0.0, 0.0, ""
        for fr in frames_of(act, n_frames):
            play(arm, act, fr)
            co = coords(char)
            inside, total = 0, 0
            for digit, pt in parts.items():
                p = co[pt["tip"]]
                total += len(p)
                if not len(p):
                    continue
                dist, idx, behind = nearest(co, pt["tris"], p)
                depth = np.zeros(len(p))
                cand = np.nonzero(behind)[0]
                if len(cand):
                    deep = cand[np.abs(winding(p[cand], co[pt["tris"]])) > 0.5]
                    depth[deep] = dist[deep]
                inside += int((depth > 0).sum())
                if float(depth.max()) * 1000 > worst_mm:
                    k = int(depth.argmax())
                    worst_mm, where = float(depth[k]) * 1000, f"{digit} in {pt['bone'][idx[k]]}, frame {fr}"
            worst_share = max(worst_share, inside / max(1, total))
        out[clip_name(act)] = {"share": round(worst_share, 4), "deepest_mm": round(worst_mm, 2), "deepest_at": where}
    return out


def tuck_parts(arm, char, dom: np.ndarray) -> dict:
    """Per side what `tuck` measures (the module's docstring): the thumb's tip vertices, the index's and middle
    finger's triangles and their first bones (the knuckles are their heads), read from the rig (part_digits)."""
    tris = triangles(char)
    rest(arm)
    co0 = coords(char)
    parents = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
    out = {}
    for side in ("Left", "Right"):
        chains = part_digits.digits(parents, side, weighted={str(b) for b in np.unique(dom)})
        if not {"Thumb", "Index", "Middle"} <= set(chains):
            continue
        last = chains["Thumb"][-1]
        tip = np.nonzero(dom == last)[0]
        if not len(tip):
            continue
        h, t = (np.array(arm.matrix_world @ v) for v in (arm.data.bones[last].head_local,
                                                         arm.data.bones[last].tail_local))
        along = (co0[tip] - h) @ ((t - h) / max(1e-9, float(np.linalg.norm(t - h))))
        fingers = chains["Index"] + chains["Middle"]
        out[side] = {"tip": tip[along >= along.max() - TUCK_CAP_MM / 1000],
                     "tris": tris[np.isin(dom, fingers)[tris].all(axis=1)],
                     "index": np.nonzero(np.isin(dom, chains["Index"]))[0], "last": last,
                     "knuckles": (chains["Index"][0], chains["Middle"][0])}
    return out


def tuck(arm, char, parts: dict) -> dict:
    """Per clip and side, at every frame of the clip, the thumb's tip against the fist's envelope (the module's
    docstring): {clip: {side: {"frames", "above_mm", "gap_mm", "out_mm", "point"}}}. The back of the hand is u x v on the right hand and
    v x u on the left (u from the wrist to the knuckles, v from the middle finger's knuckle to the index's): a closed
    fist's fingertips lie on the other side (art#431, both bodies' runs)."""
    out = {}
    mw = arm.matrix_world
    for act in clips():
        f0, f1 = (int(round(x)) for x in act.frame_range)
        rec = {side: {"frames": [], "above_mm": [], "gap_mm": [], "out_mm": [], "point": []} for side in parts}
        for fr in range(f0, f1 + 1):
            play(arm, act, fr)
            co = coords(char)
            for side, pt in parts.items():
                pb = arm.pose.bones
                ki, km = (np.array(mw @ pb[b].head) for b in pt["knuckles"])
                mid = (ki + km) / 2
                u = mid - np.array(mw @ pb[side + "Hand"].head)
                u /= np.linalg.norm(u)
                v = ki - km
                v -= (v @ u) * u
                v /= np.linalg.norm(v)
                back = np.cross(u, v) * (-1.0 if side == "Left" else 1.0)
                p = co[pt["tip"]]
                r = rec[side]
                r["frames"].append(fr)
                r["above_mm"].append(round(float(((p - mid) @ back).max()) * 1000, 1))
                r["gap_mm"].append(round(float(nearest(co, pt["tris"], p)[0].min()) * 1000, 1))
                r["out_mm"].append(round(float((p @ v).max() - (co[pt["index"]] @ v).max()) * 1000, 1))
                d = np.array(mw @ pb[pt["last"]].tail) - np.array(mw @ pb[pt["last"]].head)
                r["point"].append(round(float(d @ back) / max(1e-9, float(np.linalg.norm(d))), 2))
        out[clip_name(act)] = rec
    return out


def gills(arm, char, dom: np.ndarray, n_frames: int, source: str) -> dict:
    gill = np.array([d.startswith("Gill") for d in dom])
    if not gill.any():
        return {"present": False}
    rest(arm)
    co0 = coords(char)
    h0 = bone_world(arm, "Head", False)
    g0 = local(co0[gill], h0)
    drift = {}
    for act in clips():
        worst = 0.0
        for fr in frames_of(act, n_frames):
            play(arm, act, fr)
            g = local(coords(char)[gill], bone_world(arm, "Head", True))
            worst = max(worst, float(np.linalg.norm(g - g0, axis=1).max()))
        drift[clip_name(act)] = round(worst * 1000, 2)
    mine = co0[gill]
    sarm, schar = load(source)
    sdom = dominant(schar)
    rest(sarm)
    theirs = coords(schar)[np.array([d.startswith("Gill") for d in sdom])]
    theirs = theirs - theirs.mean(axis=0) + mine.mean(axis=0)  # the head moves rigidly with the ring

    def far(a: np.ndarray, b: np.ndarray) -> float:
        kd = kdtree.KDTree(len(b))
        for i, p in enumerate(b):
            kd.insert(p, i)
        kd.balance()
        return max(kd.find(p)[2] for p in a)

    shape = max(far(mine, theirs), far(theirs, mine))
    return {"present": True, "vertices": int(gill.sum()), "source_vertices": len(theirs),
            "drift_mm": drift, "shape_mm": round(shape * 1000, 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", type=int, default=6)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    rep = {"glb": a.glb, "source": a.source, "ref": a.ref, "frames": a.frames}
    # the source's hands first (roughness at rest)
    sarm, schar = load(a.source)
    sdom = dominant(schar)
    rest(sarm)
    sco = coords(schar)
    srough = roughness(schar, hand_zone(sarm, sdom, sco), sco)
    # body A's fingers in its own clips
    rarm, rchar = load(a.ref)
    rdom = dominant(rchar)
    ref_pen = penetration(rarm, rchar, rdom, a.frames)
    rparts = hand_parts(rarm, rchar, rdom)
    ref_part_pen = part_pen(rarm, rchar, rparts, a.frames)
    # the character
    arm, char = load(a.glb)
    dom = dominant(char)
    pen = penetration(arm, char, dom, a.frames)
    parts = hand_parts(arm, char, dom)
    ppen = part_pen(arm, char, parts, a.frames)
    tucked = tuck(arm, char, tuck_parts(arm, char, dom))
    rest(arm)
    co = coords(char)
    rough = roughness(char, hand_zone(arm, dom, co), co)
    rep["hands"] = {"rough_p99_mm": round(float(np.percentile(rough, 99)) * 1000, 2),
                    "rough_max_mm": round(float(rough.max()) * 1000, 2),
                    "source_rough_p99_mm": round(float(np.percentile(srough, 99)) * 1000, 2),
                    "source_rough_max_mm": round(float(srough.max()) * 1000, 2),
                    "pen": pen, "ref_pen": ref_pen, "part_pen": ppen, "ref_part_pen": ref_part_pen,
                    "digits": digit_report(parts), "ref_digits": digit_report(rparts), "tuck": tucked}
    rep["gills"] = gills(arm, char, dom, a.frames, a.source)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("PARTS", json.dumps({"hands": {k: v for k, v in rep["hands"].items() if "pen" not in k and k != "tuck"},
                               "gills_shape_mm": rep["gills"].get("shape_mm")}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
