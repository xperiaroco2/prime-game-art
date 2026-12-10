"""The suit's motion checks (art #439, Gate 2 step C), in headless Blender on suit_build.py's suit.blend: every clip,
every frame (or every --step-th), the parts skinned by the package's own keys.

Per frame, in cm:
- neck: each head's least gap to the neck ring's inner wall, measured in the ring's own frame (the ring is rigid on
  Neck: the head's points within the ring's height, moved back by Neck's pose, against the inner ellipse; negative =
  through the ring), and the collar's points (the trunk volume's top) outside the ring's outer wall;
- the hem: how far the guard's hem ring leaves its level line (85.0), in the Hips bone's frame (reported, no limit);
- the guard: the legs' surface out through the guard (the pelvis volume under the belt): its edges crossing the guard
  seed a walk over the leg points in front of it (0 mm judged); one surface, so a crossing is a fold;
- self-intersections: the trunk volume's faces crossing its own non-neighbouring faces, at the groin (rest z 66-95)
  and at the knee (rest z 40-66), and each arm's at the elbow (rest x 30-53): pairs of faces (0 judged);
- joints: the arm volume (rest |x| >= 20) behind the trunk volume's surface (the shoulder; body A's own arm into its
  trunk beside it), the legs out through the knee pads' outer faces.

A point counts as behind a surface only where its nearest point is the foot of the surface's normal (|cos| >= 0.9),
so an open part's edge does not read as a depth. Writes motion.json and motion.md into --out.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

CM = 0.01


def log(msg: str) -> None:
    print("SUIT " + msg, flush=True)


def coords(obj, dg) -> np.ndarray:
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    a = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    ev.to_mesh_clear()
    return a.reshape(-1, 3) / CM


def polys(obj, keep=None) -> list[tuple[int, ...]]:
    return [tuple(p.vertices) for p in obj.data.polygons if keep is None or keep(p)]


def tree(verts: np.ndarray, faces) -> BVHTree:
    return BVHTree.FromPolygons([tuple(v) for v in verts], faces)


def depth(points: np.ndarray, t: BVHTree, cap: float) -> float:
    """The deepest point behind an open surface (cm), 0 when none; only where the nearest point is the foot of the
    surface's normal (|cos| >= 0.9)."""
    worst = 0.0
    for p in points:
        loc, nrm, _, dist = t.find_nearest(Vector(p), cap)
        if loc is None or dist < 1e-6:
            continue
        if (Vector(p) - loc).dot(nrm) / dist <= -0.9:
            worst = max(worst, dist)
    return worst


def out_through(verts: np.ndarray, edges, adj, outer: BVHTree, cap: float = 8.0) -> tuple[float, int]:
    """How far a surface comes out through another's outer face (cm): its edges crossing that face seed a walk over
    its vertices in front of the face (along the face's normal); the deepest of them, and the crossing count."""
    seeds = []
    for a, b in edges:
        pa, pb = Vector(verts[a]), Vector(verts[b])
        d = pb - pa
        ln = d.length
        if ln < 1e-6:
            continue
        hit = outer.ray_cast(pa, d / ln, ln)
        if hit[0] is not None:
            seeds.append(b if (pb - hit[0]).dot(hit[1]) > 0 else a)
    seen, stack, worst = set(seeds), list(seeds), 0.0
    while stack:
        v = stack.pop()
        loc, nrm, _, _ = outer.find_nearest(Vector(verts[v]), cap)
        if loc is None:
            continue
        s = (Vector(verts[v]) - loc).dot(nrm)
        if s <= 0:
            continue
        worst = max(worst, s)
        for u in adj[v]:
            if u not in seen:
                seen.add(u)
                stack.append(u)
    return worst, len(seeds)


def self_hits(verts: np.ndarray, faces, region: dict) -> dict:
    """Pairs of faces of one surface that cross each other and share no vertex, counted per region (a face's
    region mask by its rest position)."""
    t = tree(verts, faces)
    out = {k: 0 for k in region}
    fs = [set(f) for f in faces]
    for i, j in t.overlap(t):
        if i >= j or fs[i] & fs[j]:
            continue
        for k, m in region.items():
            if m[i] or m[j]:
                out[k] += 1
    return out


def ring_gap(ell, wall, pts) -> tuple[float, int]:
    """In the ring's frame, the points within its height: the least gap of those inside the opening to the inner
    wall, and how many lie in the ring's solid (outside the opening, inside the outer wall: through the ring)."""
    cx, cy, a, b, z0, z1 = ell
    p = pts[(pts[:, 2] >= z0) & (pts[:, 2] <= z1)]
    if not len(p):
        return float("inf"), 0
    t = np.linspace(0, 2 * math.pi, 720, endpoint=False)
    e = np.stack([cx + a * np.cos(t), cy + b * np.sin(t)], axis=1)
    q = p[:, :2]
    dist = np.sqrt(((q[:, None, :] - e[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    inside = ((q[:, 0] - cx) / a) ** 2 + ((q[:, 1] - cy) / b) ** 2 <= 1.0
    in_wall = ~inside & (dist <= wall)
    gap = float(dist[inside].min()) if inside.any() else float("inf")
    if in_wall.any():
        gap = -float(dist[in_wall].max())
    return gap, int(in_wall.sum())


def back(bone, pts):
    """Posed points (cm) into a bone's rest frame (its pose undone)."""
    m = np.array((bone.matrix @ bone.bone.matrix_local.inverted()).inverted())
    p = pts * CM
    return (np.c_[p, np.ones(len(p))] @ m.T)[:, :3] / CM


def main(argv) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--clips", default=None)
    ap.add_argument("--step", type=int, default=1)
    args = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=str(args.blend))
    build = json.loads((args.out / "build.json").read_text(encoding="utf-8"))
    sc = bpy.context.scene
    O = bpy.data.objects
    arm = next(o for o in O if o.type == "ARMATURE")
    meas = build["measured"]
    rv = np.array([v.co[:] for v in O["neck_ring"].data.vertices]) / CM
    z0, z1 = rv[:, 2].min(), rv[:, 2].max()
    cy = float((rv[:, 1].min() + rv[:, 1].max()) / 2)
    ell = (0.0, cy, meas["ring_inner_w"]["built"] / 2, meas["ring_inner_d"]["built"] / 2, z0, z1)
    outer = (0.0, cy, meas["ring_outer_w"]["built"] / 2, meas["ring_outer_d"]["built"] / 2, z0, z1)
    wall = (meas["ring_outer_w"]["built"] - meas["ring_inner_w"]["built"]) / 2
    rest = {o.name: np.array([v.co[:] for v in o.data.vertices]) / CM for o in O if o.type == "MESH"}
    heads = {"chameleon": O["head_chameleon"], "axolotl": O["axolotl_head"]}
    near = {k: np.where(rest[o.name][:, 2] < z1 + 2.5)[0] for k, o in heads.items()}
    hem = float(build["hem_z"])
    belt_bottom = meas["belt_bottom_z"]["built"]
    T = rest["trunk"]
    tf = polys(O["trunk"])
    collar = np.where(T[:, 2] > z0 - 2.0)[0]
    hem_ring = np.where(np.abs(T[:, 2] - hem) < 1e-3)[0]
    leg = T[:, 2] < hem - 1e-3
    guard_f = [f for f in tf if all(hem - 1e-3 <= T[i, 2] <= belt_bottom + 1e-3 for i in f)]
    leg_edges = [e for e in {tuple(sorted(k)) for k in O["trunk"].data.edge_keys} if leg[e[0]] and leg[e[1]]]
    adj = [[] for _ in range(len(T))]
    for a_, b_ in leg_edges:
        adj[a_].append(b_)
        adj[b_].append(a_)
    fc = np.array([T[list(f)].mean(axis=0) for f in tf])
    region = {"groin": (fc[:, 2] > 66) & (fc[:, 2] < 95), "knee": (fc[:, 2] > 40) & (fc[:, 2] <= 66)}
    arm_f = {s: polys(O["arm_" + s]) for s in ("L", "R")}
    arm_c = {s: np.array([rest["arm_" + s][list(f)].mean(axis=0) for f in arm_f[s]]) for s in ("L", "R")}
    elbow = {s: {"elbow": (np.abs(arm_c[s][:, 0]) > 30) & (np.abs(arm_c[s][:, 0]) < 53)} for s in ("L", "R")}
    arm_pts = {s: np.where(np.abs(rest["arm_" + s][:, 0]) >= 20)[0][::2] for s in ("L", "R")}
    trunk_up = [f for f in tf if all(T[i, 2] > belt_bottom for i in f)]
    pad_out = {s: polys(O["knee_pad_" + s], lambda p, s=s: all(i < len(rest["knee_pad_" + s]) // 2
                                                             for i in p.vertices)) for s in ("L", "R")}
    body = O["bodyA"]
    vg = {g.index: g.name for g in body.vertex_groups}
    bco = rest["bodyA"]
    dom = np.array([max(((g.weight, vg[g.group]) for g in v.groups), default=(0, ""))[1] for v in body.data.vertices])
    own_arm = {s: np.where((dom == side + "UpperArm") & (np.abs(bco[:, 0]) > 24))[0][::3]
               for s, side in (("L", "Left"), ("R", "Right"))}
    own_trunk = polys(body, lambda p: all(dom[i] in ("Hips", "Spine", "Chest", "UpperChest") and abs(bco[i, 0]) < 17
                                          for i in p.vertices))
    neck, hips = arm.pose.bones["Neck"], arm.pose.bones["Hips"]
    actions = sorted(bpy.data.actions, key=lambda x: x.name)
    want = set(args.clips.split(",")) if args.clips else None
    result = {}
    ad = arm.animation_data or arm.animation_data_create()
    for act in [None] + actions:
        clip = "rest" if act is None else act.name.split("|")[-1]
        if act is not None and want and not any(clip.startswith(w) for w in want):
            continue
        t0 = time.time()
        ad.action = act
        if act is not None and hasattr(ad, "action_slot") and len(getattr(act, "slots", [])):
            ad.action_slot = act.slots[0]
        if act is None:
            for pb in arm.pose.bones:
                pb.matrix_basis = Matrix.Identity(4)
        f0, f1 = (0, 0) if act is None else (int(act.frame_range[0]), int(act.frame_range[1]))
        r = {"frames": 0, "neck": {k: {"gap": float("inf"), "frame": None, "through": 0} for k in heads},
             "collar_out": 0, "hem": (0.0, None), "guard_out": (0.0, None), "guard_cross": 0,
             "self": {"groin": (0, None), "knee": (0, None), "elbow": (0, None)},
             "shoulder": {"L": 0.0, "R": 0.0}, "own_arm": {"L": 0.0, "R": 0.0}, "pad_out": (0.0, None)}
        for f in range(f0, f1 + 1, args.step):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            r["frames"] += 1
            for k, o in heads.items():
                g, through = ring_gap(ell, wall, back(neck, coords(o, dg)[near[k]]))
                if g < r["neck"][k]["gap"]:
                    r["neck"][k].update(gap=g, frame=f)
                r["neck"][k]["through"] = max(r["neck"][k]["through"], through)
            tc = coords(O["trunk"], dg)
            cr = back(neck, tc[collar])
            hz = cr[(cr[:, 2] >= z0) & (cr[:, 2] <= z1)]
            out_n = int((((hz[:, 0] - outer[0]) / outer[2]) ** 2 + ((hz[:, 1] - outer[1]) / outer[3]) ** 2 > 1.0).sum())
            r["collar_out"] = max(r["collar_out"], out_n)
            hm = float(np.abs(back(hips, tc[hem_ring])[:, 2] - hem).max())
            if hm > r["hem"][0]:
                r["hem"] = (hm, f)
            go, nx = out_through(tc, leg_edges, adj, tree(tc, guard_f))
            r["guard_cross"] = max(r["guard_cross"], nx)
            if go > r["guard_out"][0]:
                r["guard_out"] = (go, f)
            for k, n in self_hits(tc, tf, region).items():
                if n > r["self"][k][0]:
                    r["self"][k] = (n, f)
            tt = tree(tc, trunk_up)
            for s in ("L", "R"):
                ac = coords(O["arm_" + s], dg)
                n = self_hits(ac, arm_f[s], elbow[s])["elbow"]
                if n > r["self"]["elbow"][0]:
                    r["self"]["elbow"] = (n, f)
                r["shoulder"][s] = max(r["shoulder"][s], depth(ac[arm_pts[s]], tt, 10.0))
                po, _ = out_through(tc, leg_edges, adj, tree(coords(O["knee_pad_" + s], dg), pad_out[s]))
                if po > r["pad_out"][0]:
                    r["pad_out"] = (po, f)
            bc = coords(O["bodyA"], dg)
            bt = tree(bc, own_trunk)
            for s in ("L", "R"):
                r["own_arm"][s] = max(r["own_arm"][s], depth(bc[own_arm[s]], bt, 10.0))
        result[clip] = r
        log(f"{clip}: {r['frames']} frames, neck {', '.join(k + ' %.2f' % v['gap'] for k, v in r['neck'].items())}, "
            f"collar out {r['collar_out']}, hem off level {r['hem'][0]:.2f}, legs out through the guard "
            f"{r['guard_out'][0]:.2f} ({r['guard_cross']} edges), self groin/knee/elbow "
            f"{r['self']['groin'][0]}/{r['self']['knee'][0]}/{r['self']['elbow'][0]}, shoulder L/R "
            f"{r['shoulder']['L']:.2f}/{r['shoulder']['R']:.2f} (own {r['own_arm']['L']:.2f}/{r['own_arm']['R']:.2f}), "
            f"out through a knee pad {r['pad_out'][0]:.2f}, {time.time() - t0:.0f} s")
    ad.action = None
    (args.out / "motion.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8", newline="\n")
    (args.out / "motion.md").write_text(table(result), encoding="utf-8", newline="\n")
    log("done")


def table(result: dict) -> str:
    lines = ["| Clip | frames | neck gap chameleon (cm) | neck gap axolotl (cm) | through | collar out | hem off level "
             "(cm, frame) | legs out through the guard (cm) / crossing edges | self-intersections groin / knee / "
             "elbow (face pairs) | arm into the trunk L / R (cm) | body A's own arm L / R (cm) | out through a knee "
             "pad (cm) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for clip, r in result.items():
        s = r["self"]
        lines.append(f"| {clip} | {r['frames']} | {r['neck']['chameleon']['gap']:.2f} | {r['neck']['axolotl']['gap']:.2f} "
                     f"| {max(v['through'] for v in r['neck'].values())} | {r['collar_out']} "
                     f"| {r['hem'][0]:.2f} ({r['hem'][1]}) | {r['guard_out'][0]:.2f} / {r['guard_cross']} "
                     f"| {s['groin'][0]} / {s['knee'][0]} / {s['elbow'][0]} "
                     f"| {r['shoulder']['L']:.2f} / {r['shoulder']['R']:.2f} "
                     f"| {r['own_arm']['L']:.2f} / {r['own_arm']['R']:.2f} | {r['pad_out'][0]:.2f} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
