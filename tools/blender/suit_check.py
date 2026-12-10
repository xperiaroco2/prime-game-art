"""The suit's motion checks (art #439, Gate 2), in headless Blender on suit_build.py's suit.blend: every clip, every
frame (or every --step-th), the parts skinned by the package's own keys.

Per frame, in cm:
- neck: each head's least gap to the neck ring's inner wall, measured in the ring's own frame (the ring is rigid on
  Neck: the head's points within the ring's height, moved back by Neck's pose, against the inner ellipse; negative =
  through the ring), and the collar's points outside the ring's outer wall (a poke through it);
- guard (four tassets, each rigid on a Hips/UpperLeg blend): the judged number, the thigh shells' points in front of
  a tasset's outer face (out through it, to 8 cm; 0 allowed); the hidden crossings (thigh-shell edges through a
  tasset's slab) counted; the largest opening between two neighbouring tassets past its rest (their shared or facing
  edges, the hem and the top left out);
- hip band: the thigh shell's outer face behind the hip band, beside body A's own thigh behind its own belly and hips
  in the same frame (the spec: band <= body + 0.3), the shell's top tucked inside the band (its top 1.5 cm) left out;
- joints: the shells' depth into their neighbours at the shoulder (upper arm shell into the trunk's plate and suit),
  the elbow (upper arm and forearm shells) and the knee (thigh shell, knee pad, shin shell), measured to the spec's
  joint_depth_cap_cm (10).

A point counts as behind a surface only where its nearest point is the foot of the surface's normal (|cos| >= 0.9),
so an open part's edge does not read as a depth. Writes motion.json and motion.md into --out.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

CM = 0.01
CAP = 3.0   # cm: deeper than this is another part of the body, not a contact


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


def depth(points: np.ndarray, tree: BVHTree, closed: bool, cap: float = CAP, front: bool = False) -> float:
    """The deepest point behind (open) or inside (closed) the surface, cm, 0 when none; only where the nearest point
    is the foot of the surface's normal (|cos| >= 0.9), so an edge or a hem's wall never reads as a depth."""
    worst = 0.0
    for p in points:
        loc, nrm, _, dist = tree.find_nearest(Vector(p), cap)
        if loc is None or dist < 1e-6:
            continue
        c = (Vector(p) - loc).dot(nrm) / dist
        if (c >= 0.9) if front else (c <= -0.9):
            worst = max(worst, dist)
    return worst


def crossings(verts: np.ndarray, edges, tree: BVHTree) -> int:
    """How many of a surface's edges pass through another surface (cm coordinates)."""
    n = 0
    for a, b in edges:
        pa, pb = Vector(verts[a]), Vector(verts[b])
        d = pb - pa
        ln = d.length
        if ln < 1e-6:
            continue
        hit = tree.ray_cast(pa, d / ln, ln)
        if hit[0] is not None:
            n += 1
    return n


def out_through(verts: np.ndarray, edges, adj, outer: BVHTree, cap: float = 8.0) -> tuple[float, int]:
    """How far a surface comes out through another's outer face (cm): its edges crossing that face seed a walk over
    its vertices in front of the face (along the face's normal); the deepest of them, and the crossing count. A
    surface that never crosses the outer face reads 0, however it lies in front of a face's plane."""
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


def tree(verts: np.ndarray, faces) -> BVHTree:
    return BVHTree.FromPolygons([tuple(v) for v in verts], faces)


def ring_gap(ell, wall, pts) -> tuple[float, int]:
    """In the ring's frame, the points within its height: the least gap of those inside the opening to the inner
    wall, and how many lie in the ring's solid (outside the opening, inside the outer wall: through the ring). A
    point outside the outer wall (a chin in front of the ring, under its lip's height) is clear of it."""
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
    ell = None
    ring = O["neck_ring"]
    rv = np.array([v.co[:] for v in ring.data.vertices]) / CM
    z0, z1 = rv[:, 2].min(), rv[:, 2].max()
    # the inner ellipse from the spec's numbers kept in build.json
    meas = build["measured"]
    a, b = meas["ring_inner_w"]["built"] / 2, meas["ring_inner_d"]["built"] / 2
    cy = float((rv[:, 1].min() + rv[:, 1].max()) / 2)
    ell = (0.0, cy, a, b, z0, z1)
    outer = (0.0, cy, meas["ring_outer_w"]["built"] / 2, meas["ring_outer_d"]["built"] / 2, z0, z1)
    wall = (meas["ring_outer_w"]["built"] - meas["ring_inner_w"]["built"]) / 2
    rest = {o.name: np.array([v.co[:] for v in o.data.vertices]) / CM for o in O if o.type == "MESH"}
    heads = {"chameleon": O["head_chameleon"], "axolotl": O["axolotl_head"]}
    near = {k: np.where(rest[o.name][:, 2] < z1 + 2.5)[0] for k, o in heads.items()}
    body = O["bodyA"]
    vg = {g.index: g.name for g in body.vertex_groups}
    bco = rest["bodyA"]
    dom = []
    for v in body.data.vertices:
        gs = sorted(((g.weight, vg[g.group]) for g in v.groups), reverse=True)
        dom.append(gs[0][1] if gs else "")
    dom = np.array(dom)
    thighs = {s: np.where((dom == side + "UpperLeg") & (bco[:, 2] < 80) & (bco[:, 2] > 62) & (bco[:, 1] < 0))[0][::2]
              for s, side in (("L", "Left"), ("R", "Right"))}
    belly = polys(body, lambda p: all(84 <= bco[i, 2] <= 102 and bco[i, 1] < 0 and dom[i] in ("Hips", "Spine")
                                      for i in p.vertices))
    band_front = polys(O["hip_band"], lambda p: all(rest["hip_band"][i, 1] < 0 for i in p.vertices))
    g2 = build["gate2"]
    jcap = g2["joint_depth_cap_cm"]
    hb_bottom = meas["hip_band_bottom_z"]["built"]
    TS = ["tasset_" + k for k in ("FL", "FR", "BL", "BR")]
    half = {n: len(rest[n]) // 2 for n in TS}
    outer_f = {n: polys(O[n], lambda p, n=n: all(i < half[n] for i in p.vertices)) for n in TS}
    seams = {}
    for a_, b_ in (("tasset_FL", "tasset_FR"), ("tasset_BL", "tasset_BR"), ("tasset_FL", "tasset_BL"),
                   ("tasset_FR", "tasset_BR")):
        ends = []
        for n in (a_, b_):
            cnt = {}
            for f in outer_f[n]:
                for u, v in zip(f, f[1:] + f[:1]):
                    k = (min(u, v), max(u, v))
                    cnt[k] = cnt.get(k, 0) + 1
            bv = np.array(sorted({i for k, c in cnt.items() if c == 1 for i in k}))
            z = rest[n][bv, 2]
            ends.append(bv[(z > z.min() + 0.3) & (z < z.max() - 0.3)])
        pa, pb = rest[a_][ends[0]], rest[b_][ends[1]]
        dd = np.linalg.norm(pa[:, None, :] - pb[None, :, :], axis=2)
        j = dd.argmin(axis=1)
        keep = dd[np.arange(len(j)), j] < 8.0
        seams[f"{a_[-2:]}-{b_[-2:]}"] = (a_, b_, ends[0][keep], ends[1][j[keep]], dd[np.arange(len(j)), j][keep])
    thigh_edges = {n: list({tuple(sorted(e)) for e in O[n].data.edge_keys}) for n in ("thigh_L", "thigh_R")}
    thigh_adj = {}
    for n, es in thigh_edges.items():
        adj = [[] for _ in range(len(rest[n]))]
        for a_, b_ in es:
            adj[a_].append(b_)
            adj[b_].append(a_)
        thigh_adj[n] = adj
    faces = {o.name: polys(o) for o in O if o.type == "MESH"}
    outer_idx = {}
    for n in ("thigh_L", "thigh_R"):
        k = len(rest[n]) // 2
        outer_idx[n] = np.where((rest[n][:k, 1] < 0) & (rest[n][:k, 2] < hb_bottom - 0.5))[0]
    pairs = [("upper_arm_L", "forearm_L", True), ("forearm_L", "upper_arm_L", True),
             ("upper_arm_R", "forearm_R", True), ("forearm_R", "upper_arm_R", True),
             ("upper_arm_L", "chest_plate", True), ("upper_arm_R", "chest_plate", True),
             ("upper_arm_L", "trunk", False), ("upper_arm_R", "trunk", False),
             ("thigh_L", "shin_L", True), ("shin_L", "thigh_L", True), ("thigh_R", "shin_R", True),
             ("shin_R", "thigh_R", True), ("thigh_L", "knee_pad_L", True), ("knee_pad_L", "thigh_L", True),
             ("thigh_R", "knee_pad_R", True), ("knee_pad_R", "thigh_R", True)]
    sub = {n: np.arange(len(rest[n]))[::3] for n in {p[0] for p in pairs}}
    # the trunk's suit as one surface: the midriff and back, the side inserts, the chest plate's outer face
    trunk_parts = [("trunk_tint", None), ("side_insert", None), ("chest_plate", len(rest["chest_plate"]) // 2)]
    faces["trunk"], off = [], 0
    for n, h in trunk_parts:
        faces["trunk"] += [tuple(i + off for i in f) for f in faces[n] if h is None or all(i < h for i in f)]
        off += len(rest[n])
    # body A's own arm into its own trunk, the baseline for the shoulder
    own_arm = np.where(np.isin(dom, ["LeftUpperArm", "RightUpperArm"]) & (np.abs(bco[:, 0]) > 24))[0][::3]
    own_trunk = polys(body, lambda p: all(dom[i] in ("Hips", "Spine", "Chest", "UpperChest") and abs(bco[i, 0]) < 17
                                          for i in p.vertices))
    neck = arm.pose.bones["Neck"]
    actions = sorted(bpy.data.actions, key=lambda x: x.name)
    want = set(args.clips.split(",")) if args.clips else None
    result = {}
    ad = arm.animation_data or arm.animation_data_create()
    import time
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
             "collar_out": 0, "guard_depth": 0.0, "guard_frame": None, "gaps": {k: 0.0 for k in seams}, "band": 0.0, "body": 0.0, "band_excess": -9.0,
             "band_frame": None, "pairs": {}}
        for f in range(f0, f1 + 1, args.step):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            r["frames"] += 1
            m = (neck.matrix @ neck.bone.matrix_local.inverted()).inverted()
            for k, o in heads.items():
                p = coords(o, dg)[near[k]] * CM
                pr = (np.c_[p, np.ones(len(p))] @ np.array(m).T)[:, :3] / CM
                g, through = ring_gap(ell, wall, pr)
                if g < r["neck"][k]["gap"]:
                    r["neck"][k].update(gap=g, frame=f)
                r["neck"][k]["through"] = max(r["neck"][k]["through"], through)
            cp = coords(O["collar"], dg) * CM
            cr = (np.c_[cp, np.ones(len(cp))] @ np.array(m).T)[:, :3] / CM
            hz = cr[(cr[:, 2] >= z0) & (cr[:, 2] <= z1)]
            out_n = int((((hz[:, 0] - outer[0]) / outer[2]) ** 2 + ((hz[:, 1] - outer[1]) / outer[3]) ** 2 > 1.0).sum())
            r["collar_out"] = max(r["collar_out"], out_n)
            cur = {}

            def C(n):
                if n not in cur:
                    cur[n] = (np.concatenate([C(k) for k, _ in trunk_parts]) if n == "trunk"
                              else coords(O[n], dg))
                return cur[n]

            gt = [tree(C(g), faces[g]) for g in TS]
            go = [tree(C(g), outer_f[g]) for g in TS]
            for s in ("L", "R"):
                pts = C("thigh_" + s)
                dd = max(out_through(pts, thigh_edges["thigh_" + s], thigh_adj["thigh_" + s], t)[0] for t in go)
                nx = sum(crossings(pts, thigh_edges["thigh_" + s], t) for t in gt)
                r["guard_cross"] = max(r.get("guard_cross", 0), nx)
                if dd > r["guard_depth"] or (nx and r.get("guard_cross_frame") is None):
                    if nx:
                        r["guard_cross_frame"] = f
                    if dd > r["guard_depth"]:
                        r["guard_depth"], r["guard_frame"] = dd, f
            for k, (a_, b_, ia, ib, d0) in seams.items():
                if len(ia):
                    gap = float((np.linalg.norm(C(a_)[ia] - C(b_)[ib], axis=1) - d0).max())
                    r["gaps"][k] = max(r["gaps"][k], gap)
            hb = tree(C("hip_band"), band_front)
            band = max(depth(C("thigh_" + s)[outer_idx["thigh_" + s]], hb, False) for s in ("L", "R"))
            bc = C("bodyA")
            bt = tree(bc, belly)
            own = max(depth(bc[thighs[s]], bt, False) for s in ("L", "R"))
            r["own_arm"] = max(r.get("own_arm", 0.0), depth(bc[own_arm], tree(bc, own_trunk), False, cap=jcap))
            r["band"] = max(r["band"], band)
            r["body"] = max(r["body"], own)
            if band - own > r["band_excess"]:
                r["band_excess"], r["band_frame"] = band - own, f
            trees = {}
            for p_, q_, closed in pairs:
                if q_ not in trees:
                    trees[q_] = tree(C(q_), faces[q_])
                dd = depth(C(p_)[sub[p_]], trees[q_], closed, cap=1.0 if closed else jcap)   # a slab: its wall
                key = f"{p_}>{q_}"
                if dd > r["pairs"].get(key, (0.0, None))[0]:
                    r["pairs"][key] = (dd, f)
        result[clip] = r
        log(f"{clip}: {r['frames']} frames, neck {', '.join(k + ' %.2f' % v['gap'] for k, v in r['neck'].items())}, "
            f"collar out {r['collar_out']}, tasset out {r['guard_depth']:.2f} hidden crossing edges "
            f"{r.get('guard_cross', 0)} gap {max(r['gaps'].values(), default=0):.2f}, band {r['band']:.2f} body {r['body']:.2f} excess {r['band_excess']:.2f}, "
            f"joints {max((v[0] for v in r['pairs'].values()), default=0):.2f}, {time.time() - t0:.0f} s")
    ad.action = None
    (args.out / "motion.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8", newline="\n")
    (args.out / "motion.md").write_text(table(result), encoding="utf-8", newline="\n")
    log("done")


def table(result: dict) -> str:
    lines = ["| Clip | frames | neck gap chameleon (cm) | neck gap axolotl (cm) | through | collar out "
             "| thigh out through a tasset (cm) / hidden crossing edges | widest tasset opening (cm) "
             "| hip band (cm) | body A's own (cm) | band - own (cm) | deepest joint pair (cm) | upper arm into the trunk "
             "L / R (cm) | body A's own arm into its trunk (cm) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for clip, r in result.items():
        worst = max(r["pairs"].items(), key=lambda kv: kv[1][0]) if r["pairs"] else ("-", (0.0, None))
        lines.append(f"| {clip} | {r['frames']} | {r['neck']['chameleon']['gap']:.2f} | {r['neck']['axolotl']['gap']:.2f} "
                     f"| {max(v['through'] for v in r['neck'].values())} | {r['collar_out']} | {r['guard_depth']:.2f} "
                     f"/ {r.get('guard_cross', 0)} | {max(r['gaps'].values(), default=0):.2f} "
                     f"{max(r['gaps'], key=r['gaps'].get) if r['gaps'] else ''} "
                     f"| {r['band']:.2f} | {r['body']:.2f} | {r['band_excess']:.2f} | {worst[0]} {worst[1][0]:.2f} "
                     f"| {r['pairs'].get('upper_arm_L>trunk', (0.0,))[0]:.2f} / "
                     f"{r['pairs'].get('upper_arm_R>trunk', (0.0,))[0]:.2f} | {r.get('own_arm', 0.0):.2f} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
