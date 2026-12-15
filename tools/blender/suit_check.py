"""The suit's motion checks (art #439, Gate 2 step C), in headless Blender on suit_build.py's suit.blend: every clip,
every frame (or every --step-th), the parts skinned by the package's own keys.

Per frame, in cm:
- neck: each head's least gap to the neck ring's inner wall, measured in the ring's own frame (the ring is rigid on
  Neck: the head's points within the ring's height, moved back by Neck's pose, against the inner ellipse; negative =
  through the ring), and the collar's points (the trunk volume's top) outside the ring's outer wall;
- the hem: how far the guard's hem ring leaves its level line (85.0), in the Hips bone's frame (reported, no limit);
- the guard: the legs' surface out through the guard (the pelvis volume under the belt): its edges crossing the guard
  seed a walk over the leg points in front of it (0 mm judged); one surface, so a crossing is a fold;
- self-intersections (step D: judged only where a ray from a turnaround direction or a close-up camera
  reaches them, `visible`; every pair still counted): the trunk volume's faces crossing its own non-neighbouring faces, at the groin (rest z 66-95)
  and at the knee (rest z 40-66), and each arm's at the elbow (rest x 30-53): pairs of faces (0 judged);
- joints: the arm volume (rest |x| >= 20) behind the trunk volume's surface (the shoulder; body A's own arm into its
  trunk beside it), the legs out through the knee pads' outer faces.

Step O (one continuous boot mesh per foot, body A's lower leg and foot hidden in it): the shin through the shaft
rule is retired, there is no shin inside any more. Instead: (a) the suit's leg end inside the cuff (its points under
the boot's top) out through its own boot's shaft wall (cm, 0), and how many of those out points a camera sees
(`visible`, 0); (b) the boot's own faces crossing each other at the ankle band (rest z 4-20), seen (0); (c) the
boot's sole to body A's sole (rest z under 2).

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


def out_through(verts: np.ndarray, edges, adj, outer: BVHTree, cap: float = 8.0, where=None) -> tuple[float, int]:
    """How far a surface comes out through another's outer face (cm): its edges crossing that face seed a walk over
    its vertices in front of the face (along the face's normal); the deepest of them, and the crossing count. `where`
    (a list) collects the crossing points."""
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
            if where is not None:
                where.append(np.array(hit[0][:]))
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


def self_hits(verts: np.ndarray, faces, region: dict, where: dict | None = None) -> dict:
    """Pairs of faces of one surface that cross each other and share no vertex, counted per region (a face's
    region mask by its rest position). `where` (region -> list) collects each pair's point (the mean of the two
    faces' centres)."""
    t = tree(verts, faces)
    out = {k: 0 for k in region}
    fs = [set(f) for f in faces]
    for i, j in t.overlap(t):
        if i >= j or fs[i] & fs[j]:
            continue
        for k, m in region.items():
            if m[i] or m[j]:
                out[k] += 1
                if where is not None:
                    where.setdefault(k, []).append((verts[list(faces[i])].mean(axis=0) + verts[list(faces[j])].mean(axis=0)) / 2)
    return out


def cameras(arm) -> list[np.ndarray]:
    """The viewpoints a defect is judged from (cm): the turnaround's 8 directions (far points, 45 degrees apart, at the
    hips' and the knees' height and level), and the review close-ups' cameras (frames --video-camera: the front at
    1.25 m from 1.0 m on Hips, the hips at 0.7 m from 0.85 m on Hips turned 30 degrees, the neck at 0.32 m from 1.45 m
    on Neck turned 30 degrees), each following its bone's posed head. The front is -y."""
    out = []
    for k in range(8):                                        # parallel rays: an orthographic turnaround view
        a = math.radians(45 * k)
        out.append(("dir", np.array([math.sin(a), -math.cos(a), 0.0])))
    for bone, h, dist, yaw in (("Hips", 100.0, 125.0, 0.0), ("Hips", 85.0, 70.0, 30.0), ("Hips", 85.0, 70.0, -30.0),
                               ("Neck", 145.0, 32.0, 30.0)):
        pb = arm.pose.bones[bone]
        moved = (np.array(pb.head[:]) - np.array(pb.bone.head_local[:])) / CM
        a = math.radians(yaw)
        out.append(("pos", np.array([dist * math.sin(a), -dist * math.cos(a), h]) + moved))
    return out


def visible(points, scene: BVHTree, cams, near: float = 1.0) -> int:
    """How many points a ray from some camera reaches: the first surface hit on the way lies within `near` cm of the
    point (so the defect itself, not something in front of it, is what the camera sees)."""
    n = 0
    for p in points:
        P = Vector(p)
        for kind, c in cams:
            C = P + Vector(c) * 800.0 if kind == "dir" else Vector(c)
            d = P - C
            ln = d.length
            hit = scene.ray_cast(C, d / ln, ln + near)
            if hit[0] is None or (hit[0] - P).length <= near:
                n += 1
                break
    return n


def outside_down(t: BVHTree, q, eps: float = 1e-4) -> bool:
    """True when q is outside a mesh closed but for its top: a ray straight down crosses it an even number of
    times."""
    o, d, n = Vector(q), Vector((0.0, 0.0, -1.0)), 0
    while n < 64:
        loc, _, _, dist = t.ray_cast(o, d)
        if loc is None:
            break
        n += 1
        o = loc + d * eps
    return n % 2 == 0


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


def mesh_ring_gap(t: BVHTree, z0: float, z1: float, pts) -> tuple[float, int]:
    """Step L: against the ring's own mesh (a Meshy ring), in its frame: the points within its height (+-0.5 cm): their
    least distance to its surface, and how many lie inside its solid (a ray each way along x crosses it an odd number
    of times both ways); a point inside makes the gap negative (its depth)."""
    p = pts[(pts[:, 2] >= z0 - 0.5) & (pts[:, 2] <= z1 + 0.5)]
    gap, n_in, deep = float("inf"), 0, 0.0
    for q in p:
        loc, _, _, dist = t.find_nearest(Vector(q), 20.0)
        if loc is None:
            continue
        odd = []
        for d in ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)):
            o, dv, n = Vector(q), Vector(d), 0
            while n < 64:
                hit = t.ray_cast(o, dv)
                if hit[0] is None:
                    break
                n += 1
                o = hit[0] + dv * 1e-4
            odd.append(n % 2 == 1)
        if all(odd):
            n_in += 1
            deep = max(deep, dist)
        else:
            gap = min(gap, dist)
    return (-deep if n_in else gap), n_in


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
    # step L: a Meshy ring is measured against its own mesh (rigid on Neck: its rest is its frame)
    ring_t = tree(rest["neck_ring"], polys(O["neck_ring"])) if O["neck_ring"].get("meshy") else None
    if ring_t:
        # step P: the collar-out check against the ring's own mesh: its outer face's ellipse from its rest vertices
        # (the measured sizes are the scripted ring's), and the collar's points inside its solid counted apart
        outer = (0.0, cy, float(np.abs(rv[:, 0]).max()), float(np.ptp(rv[:, 1])) / 2, z0, z1)
        log(f"ring mesh: outer {2 * outer[2]:.2f} x {2 * outer[3]:.2f} cm, z {z0:.2f} to {z1:.2f}")
    # step I: body A's own neck skin (shared by both heads) sits in the lowered ring under each head
    heads = {k: [O[n]] + ([O["neck_skin"]] if "neck_skin" in O else [])
             for k, n in (("chameleon", "head_chameleon"), ("axolotl", "axolotl_head"))}
    near = {o.name: np.where(rest[o.name][:, 2] < z1 + 2.5)[0] for os_ in heads.values() for o in os_}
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
    # step K: a Meshy pad (its "meshy" property) is one closed mesh: all of it is its outside and its inside
    meshy_pad = {s: bool(O["knee_pad_" + s].get("meshy")) for s in ("L", "R")}
    # step L: only the pad's back (its faces turned to the knee, normal +y), turned round: how far the leg passes
    # through them into the pad
    pad_out = {s: ([f[::-1] for f in polys(O["knee_pad_" + s], lambda p: p.normal.y > 0.3)] if meshy_pad[s] else
                   polys(O["knee_pad_" + s], lambda p, s=s: all(i < len(rest["knee_pad_" + s]) // 2 for i in p.vertices)))
               for s in ("L", "R")}
    # step V: a two-piece pad (pad_upper_n: the upper segment's vertex count) wraps the sides too: its back is every
    # face turned toward the suit leg's own axis (the leg's middle at the face's height), not only the +y ones; the
    # seam zone is the suit leg's front (within 80 degrees of -y round its axis) from 1 cm under the upper segment's
    # bottom to 1 cm over the cap's top, hidden at rest: a point of it seen from the knee's front is red showing between
    split = {s: O["knee_pad_" + s].get("pad_upper_n") is not None for s in ("L", "R")}
    seam_pts, pad_ends = {}, {}
    for s in ("L", "R"):
        if not split[s]:
            continue
        sg = 1.0 if rest["knee_pad_" + s][:, 0].mean() > 0 else -1.0
        lo_, hi_ = (float(x) for x in O["knee_pad_" + s]["pad_seam"])
        legr = T[(sg * T[:, 0] > 1.0) & (T[:, 2] > lo_ - 12.0) & (T[:, 2] < hi_ + 12.0)]

        def leg_mid(z, legr=legr):
            q = legr[np.abs(legr[:, 2] - z) < 1.5]
            return q[:, :2].mean(axis=0) if len(q) else legr[:, :2].mean(axis=0)
        me_ = O["knee_pad_" + s].data
        pad_out[s] = [tuple(p.vertices)[::-1] for p in me_.polygons
                      if float(np.dot(np.array(p.normal[:2]), leg_mid(p.center[2] / CM) - np.array(p.center[:2]) / CM))
                      > 0.3 * float(np.linalg.norm(leg_mid(p.center[2] / CM) - np.array(p.center[:2]) / CM))]
        zs = (T[:, 2] > lo_ - 1.0) & (T[:, 2] < hi_ + 1.0) & (sg * T[:, 0] > 1.0)
        ids = np.where(zs)[0]
        mid = np.array([leg_mid(z) for z in T[ids, 2]])
        ang = np.degrees(np.arctan2(T[ids, 1] - mid[:, 1], T[ids, 0] - mid[:, 0]))
        # step W: the pieces cover only the front (pad_arc, the narrower's): the zone is that arc less 5 degrees a side
        # (outside it the red leg is the suit's own side, not a gap between the pieces); V's 190-degree wraps: 80
        half_ = min(80.0, float(O["knee_pad_" + s].get("pad_arc", 200.0)) / 2 - 5.0)
        seam_pts[s] = ids[np.abs(((ang + 90.0) + 180.0) % 360.0 - 180.0) < half_]
        nu, nv = int(O["knee_pad_" + s]["pad_upper_n"]), len(rest["knee_pad_" + s])
        pad_ends[s] = (0, nu - 1, nu, nv - 1)                  # each piece's front and back pole (knee_wrap)
    body = O["bodyA"]
    vg = {g.index: g.name for g in body.vertex_groups}
    bco = rest["bodyA"]
    dom = np.array([max(((g.weight, vg[g.group]) for g in v.groups), default=(0, ""))[1] for v in body.data.vertices])
    own_arm = {s: np.where((dom == side + "UpperArm") & (np.abs(bco[:, 0]) > 24))[0][::3]
               for s, side in (("L", "Left"), ("R", "Right"))}
    own_trunk = polys(body, lambda p: all(dom[i] in ("Hips", "Spine", "Chest", "UpperChest") and abs(bco[i, 0]) < 17
                                          for i in p.vertices))
    neck, hips = arm.pose.bones["Neck"], arm.pose.bones["Hips"]
    # step E: body A's feet and ankles inside the boots (under the lip), and the boots' faces
    foot_ids = np.where((bco[:, 2] < build["measured"]["boot_top_z"]["spec"] - 3.0) & (np.abs(bco[:, 0]) < 30))[0]
    if build["gate2"]["volumes"].get("step_i"):
        # step I: the foot is hidden in its own boot (nothing of it renders); the rule is the shin through the shaft:
        # body A's shin from the ankle + 1 to the boot's top - 3, and the suit's leg ends inside the boot
        foot_ids = np.where((bco[:, 2] > build["ankle_cm"] + 1.0) &
                            (bco[:, 2] < build["measured"]["boot_top_z"]["spec"] - 3.0) & (np.abs(bco[:, 0]) < 30))[0]
    boot_f = polys(O["boot"])
    # step M: a scripted shaft tube on the Meshy foot: the shin is measured against the tube's wall alone (outward
    # faces: a point in front of its nearest face is out through it, by that distance)
    tw = list(O["boot"].get("tube_wall", []))
    tube_f = [boot_f[i] for a, b in zip(tw[::2], tw[1::2]) for i in range(a, b)]
    # step N: each side's shin against its own tube only (the side by the rest x of the tube's and the shin's points)
    tube_side = []
    for a, b in zip(tw[::2], tw[1::2]):
        fs = [boot_f[i] for i in range(a, b)]
        sx = float(np.mean([rest["boot"][i][0] for f in fs[:200] for i in f]))
        tube_side.append((1.0 if sx > 0 else -1.0, fs))
    one = bool(O["boot"].get("boot_one"))
    if one:                                                    # step O: body A's sole, and the suit's leg end
        foot_ids = np.where((bco[:, 2] < 2.0) & (np.abs(bco[:, 0]) < 30))[0]
        btop = build["measured"]["boot_top_z"]["built"]
        leg_end = np.where((T[:, 2] < btop - 0.3) & (np.abs(T[:, 0]) > 2.0))[0]
        leg_side = np.where(T[leg_end, 0] > 0, 1.0, -1.0)
        bfc = np.array([rest["boot"][list(f_)].mean(axis=0) for f_ in boot_f])
        boot_region = {"ankle": (bfc[:, 2] > 4.0) & (bfc[:, 2] < 20.0)}
    foot_side = np.where(bco[foot_ids, 0] > 0, 1.0, -1.0)
    seen_parts = [n for n in ("trunk", "arm_L", "arm_R", "chest_plate", "back_unit", "belt", "buckle", "knee_pad_L",
                              "knee_pad_R", "neck_ring", "wrist_ring_L", "wrist_ring_R", "glove", "boot") if n in O]
    seen_f, off = [], 0
    for n in seen_parts:
        seen_f += [tuple(i + off for i in f) for f in polys(O[n])]
        off += len(rest[n])
    pr, pc = build.get("chest_plate_grid", [30, 23])          # the chest plate's grid (suit_build: rows x columns)
    plate_top = [pr * pc + (pr - 1) * pc + j for j in range(pc)]
    pad_in = {s_: (sorted({i for f in pad_out[s_] for i in f}) if meshy_pad[s_] else
                   list(range(len(rest["knee_pad_" + s_]) // 2, len(rest["knee_pad_" + s_])))) for s_ in ("L", "R")}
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
             "collar_out": 0, "collar_in_wall": 0, "hem": (0.0, None), "guard_out": (0.0, None), "guard_cross": 0,
             "self": {"groin": (0, None), "knee": (0, None), "elbow": (0, None)},
             "shoulder": {"L": 0.0, "R": 0.0}, "own_arm": {"L": 0.0, "R": 0.0}, "pad_out": (0.0, None),
             "vis": {"groin": (0, None), "knee": (0, None), "elbow": (0, None), "guard": (0, None)},
             "plate_top_gap": (0.0, None), "pad_gap": (0.0, None), "toe_out": (0.0, None), "sole_dz": (0.0, None),
             "leg_out": (0.0, None), "leg_seen": (0, None), "boot_fold": (0, None), "boot_cross": 0,
             "seam_seen": (0, None), "pad_piece_gap": {"upper": 0.0, "lower": 0.0}}
        for f in range(f0, f1 + 1, args.step):
            sc.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            r["frames"] += 1
            cur = {n: coords(O[n], dg) for n in seen_parts}
            scene = tree(np.concatenate([cur[n] for n in seen_parts]), seen_f)
            cams = cameras(arm)
            where = {}

            def keep(key, n):
                if n > r["vis"][key][0]:
                    r["vis"][key] = (n, f)
            for k, o in heads.items():
                pts_ = back(neck, np.concatenate([coords(o_, dg)[near[o_.name]] for o_ in o]))
                g, through = mesh_ring_gap(ring_t, z0, z1, pts_) if ring_t else ring_gap(ell, wall, pts_)
                if g < r["neck"][k]["gap"]:
                    r["neck"][k].update(gap=g, frame=f)
                r["neck"][k]["through"] = max(r["neck"][k]["through"], through)
            tc = coords(O["trunk"], dg)
            cr = back(neck, tc[collar])
            hz = cr[(cr[:, 2] >= z0) & (cr[:, 2] <= z1)]
            out_n = int((((hz[:, 0] - outer[0]) / outer[2]) ** 2 + ((hz[:, 1] - outer[1]) / outer[3]) ** 2 > 1.0).sum())
            r["collar_out"] = max(r["collar_out"], out_n)
            if ring_t:
                r["collar_in_wall"] = max(r["collar_in_wall"], mesh_ring_gap(ring_t, z0, z1, hz)[1])
            hm = float(np.abs(back(hips, tc[hem_ring])[:, 2] - hem).max())
            if hm > r["hem"][0]:
                r["hem"] = (hm, f)
            gw = []
            go, nx = out_through(tc, leg_edges, adj, tree(tc, guard_f), where=gw)
            keep("guard", visible(gw, scene, cams))
            r["guard_cross"] = max(r["guard_cross"], nx)
            if go > r["guard_out"][0]:
                r["guard_out"] = (go, f)
            for k, n in self_hits(tc, tf, region, where).items():
                if n > r["self"][k][0]:
                    r["self"][k] = (n, f)
                keep(k, visible(where.get(k, []), scene, cams))
            tt = tree(tc, trunk_up)
            ttall = tree(tc, tf)
            if "chest_plate" in cur:                             # step G builds have no chest plate
                pg = max(ttall.find_nearest(Vector(q))[3] for q in cur["chest_plate"][plate_top])
                if pg > r["plate_top_gap"][0]:
                    r["plate_top_gap"] = (pg, f)
            pq_all = {}
            for s_ in ("L", "R"):
                pq_ = cur["knee_pad_" + s_][pad_in[s_]]
                dg_ = np.array([ttall.find_nearest(Vector(q))[3] for q in pq_])
                pq_all[s_] = dg_
                kg = float(dg_.max())
                if kg > r["pad_gap"][0]:
                    r["pad_gap"] = (kg, f)
                    # step U: where the worst back vertex sits on the pad (its share across x and up z of the back's
                    # bounding box) and how much of the back stands off over 0.5 cm: the rim or the middle
                    lo_, hi_ = pq_.min(axis=0), np.maximum(pq_.max(axis=0) - pq_.min(axis=0), 1e-6)
                    w_ = (pq_[int(dg_.argmax())] - lo_) / hi_
                    r["pad_gap_where"] = {"x": round(float(w_[0]), 2), "z": round(float(w_[2]), 2),
                                          "p50": round(float(np.median(dg_)), 2),
                                          "p90": round(float(np.percentile(dg_, 90)), 2),
                                          "over_0.5": round(float((dg_ > 0.5).mean()), 3), "n": int(len(dg_))}
            for s_ in seam_pts:                                  # step V: red seen between the pad's two pieces
                pc_ = cur["knee_pad_" + s_]
                a0, a1, b0, b1 = pad_ends[s_]
                du, dl = pc_[a0] - pc_[a1], pc_[b0] - pc_[b1]
                du, dl = du / np.linalg.norm(du), dl / np.linalg.norm(dl)
                db = (du + dl) / np.linalg.norm(du + dl)
                ns = visible(tc[seam_pts[s_]], scene, [("dir", du), ("dir", dl), ("dir", db),
                                                       ("dir", np.array([0.0, -1.0, 0.0]))], near=0.15)
                if ns > r["seam_seen"][0]:
                    r["seam_seen"] = (ns, f)
                pg_ = {"upper": [], "lower": []}
                for i_, q in zip(pad_in[s_], pq_all[s_]):
                    sz_ = O["knee_pad_" + s_].get("pad_soft_z")          # step X: one pad, split at its soft top
                    up_ = rest["knee_pad_" + s_][i_, 2] > sz_ if sz_ is not None else i_ < pad_ends[s_][2]
                    pg_["upper" if up_ else "lower"].append(q)
                for k_, v_ in pg_.items():
                    if v_:
                        r["pad_piece_gap"][k_] = max(r["pad_piece_gap"][k_], max(v_))
            for s in ("L", "R"):
                ac = coords(O["arm_" + s], dg)
                ew = {}
                n = self_hits(ac, arm_f[s], elbow[s], ew)["elbow"]
                if n > r["self"]["elbow"][0]:
                    r["self"]["elbow"] = (n, f)
                keep("elbow", visible(ew.get("elbow", []), scene, cams))
                r["shoulder"][s] = max(r["shoulder"][s], depth(ac[arm_pts[s]], tt, 10.0))
                po, _ = out_through(tc, leg_edges, adj, tree(coords(O["knee_pad_" + s], dg), pad_out[s]))
                if po > r["pad_out"][0]:
                    r["pad_out"] = (po, f)
            bc = coords(O["bodyA"], dg)
            bt = tree(bc, own_trunk)
            for s in ("L", "R"):
                r["own_arm"][s] = max(r["own_arm"][s], depth(bc[own_arm[s]], bt, 10.0))
            bt_ = tree(cur["boot"], boot_f)                     # a toe (or the foot) out through its boot
            to, tz = 0.0, None
            if one:                                             # step O: (a) the leg end; (b) the boot's ankle
                seen_out = []
                for sg_, fs_ in tube_side:
                    tt_ = tree(cur["boot"], fs_)
                    for q in tc[leg_end[leg_side == sg_]]:
                        loc, nrm, _, dist = tt_.find_nearest(Vector(q), 8.0)
                        if loc is None:
                            continue
                        sd = (Vector(q) - loc).dot(nrm)
                        if sd > 0.0:
                            seen_out.append(q)
                        if sd > r["leg_out"][0]:
                            r["leg_out"] = (sd, f)
                            r["leg_out_at"] = [round(float(x), 1) for x in q]
                ns_ = visible(seen_out, scene, cams, near=0.15)
                if ns_ > r["leg_seen"][0]:
                    r["leg_seen"] = (ns_, f)
                bw = {}
                nb_ = self_hits(cur["boot"], boot_f, boot_region, bw)["ankle"]
                r["boot_cross"] = max(r["boot_cross"], nb_)
                vb_ = visible(bw.get("ankle", []), scene, cams)
                if vb_ > r["boot_fold"][0]:
                    r["boot_fold"] = (vb_, f)
            elif tube_f:
                for sg_, fs_ in tube_side:
                    tt_ = tree(cur["boot"], fs_)
                    for q in bc[foot_ids[foot_side == sg_]]:
                        loc, nrm, _, dist = tt_.find_nearest(Vector(q), 8.0)
                        if loc is None:
                            continue
                        sd = (Vector(q) - loc).dot(nrm)
                        if sd > to:
                            to, tz = sd, [round(float(x), 1) for x in q]
            for q in ([] if (tube_f or one) else bc[foot_ids]):
                # step G: inside by parity, not by the nearest face's side (that misread concave corners and the lip
                # as outside at rest): a ray straight down from a point inside the boot (closed but for its top)
                # crosses it an odd number of times; an outside point's depth is its distance to the surface
                if not outside_down(bt_, q):
                    continue
                loc, nrm, _, dist = bt_.find_nearest(Vector(q), 8.0)
                if loc is not None and dist > to:
                    to, tz = dist, [round(float(x), 1) for x in q]
            if to > r["toe_out"][0]:
                r["toe_out"] = (to, f)
                r["toe_out_at"] = tz
            sd = float(cur["boot"][:, 2].min() - bc[foot_ids][:, 2].min())   # the boot's sole to the foot's
            if abs(sd) > abs(r["sole_dz"][0]):
                r["sole_dz"] = (sd, f)
        result[clip] = r
        log(f"{clip}: {r['frames']} frames, neck {', '.join(k + ' %.2f' % v['gap'] for k, v in r['neck'].items())}, "
            f"collar out {r['collar_out']} (in the wall {r['collar_in_wall']}), hem off level {r['hem'][0]:.2f}, legs out through the guard "
            f"{r['guard_out'][0]:.2f} ({r['guard_cross']} edges), self groin/knee/elbow "
            f"{r['self']['groin'][0]}/{r['self']['knee'][0]}/{r['self']['elbow'][0]}, shoulder L/R "
            f"{r['shoulder']['L']:.2f}/{r['shoulder']['R']:.2f} (own {r['own_arm']['L']:.2f}/{r['own_arm']['R']:.2f}), "
            f"out through a knee pad {r['pad_out'][0]:.2f}, visible groin/knee/elbow/guard "
            f"{r['vis']['groin'][0]}/{r['vis']['knee'][0]}/{r['vis']['elbow'][0]}/{r['vis']['guard'][0]}, plate top gap "
            f"{r['plate_top_gap'][0]:.2f}, pad gap {r['pad_gap'][0]:.2f} {r.get('pad_gap_where', {})} (upper/lower {r['pad_piece_gap']['upper']:.2f}/{r['pad_piece_gap']['lower']:.2f}), pad seam seen {r['seam_seen'][0]} ({r['seam_seen'][1]}), toe out {r['toe_out'][0]:.2f}, sole dz "
            f"{r['sole_dz'][0]:.2f}, leg end out {r['leg_out'][0]:.2f} (seen {r['leg_seen'][0]}), boot ankle crossings "
            f"{r['boot_cross']} (seen {r['boot_fold'][0]}), {time.time() - t0:.0f} s")
    ad.action = None
    (args.out / "motion.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8", newline="\n")
    (args.out / "motion.md").write_text(table(result), encoding="utf-8", newline="\n")
    log("done")


def table(result: dict) -> str:
    lines = ["| Clip | frames | neck gap chameleon (cm) | neck gap axolotl (cm) | through | collar out (the ring mesh) / in its wall | hem off level "
             "(cm, frame) | legs out through the guard (cm) / crossing edges | self-intersections groin / knee / "
             "elbow (face pairs) | arm into the trunk L / R (cm) | body A's own arm L / R (cm) | out through a knee "
             "pad (cm) | VISIBLE groin / knee / elbow / guard crossings (judged, 0) | plate top gap (cm, max 0.3) "
             "| knee pad gap (cm) | out through a boot (cm, 0; retired in step O) | boot sole to the foot's (cm) "
             "| leg end out through the shaft (cm, 0) / seen (0) | boot ankle crossings / seen (0) "
             "| knee pad upper / lower gap (cm, 0.5) | knee pad seam seen (0) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for clip, r in result.items():
        s, v = r["self"], r["vis"]
        lines.append(f"| {clip} | {r['frames']} | {r['neck']['chameleon']['gap']:.2f} | {r['neck']['axolotl']['gap']:.2f} "
                     f"| {max(v['through'] for v in r['neck'].values())} | {r['collar_out']} / {r.get('collar_in_wall', 0)} "
                     f"| {r['hem'][0]:.2f} ({r['hem'][1]}) | {r['guard_out'][0]:.2f} / {r['guard_cross']} "
                     f"| {s['groin'][0]} / {s['knee'][0]} / {s['elbow'][0]} "
                     f"| {r['shoulder']['L']:.2f} / {r['shoulder']['R']:.2f} "
                     f"| {r['own_arm']['L']:.2f} / {r['own_arm']['R']:.2f} | {r['pad_out'][0]:.2f} "
                     f"| {v['groin'][0]} / {v['knee'][0]} / {v['elbow'][0]} / {v['guard'][0]} "
                     f"| {r['plate_top_gap'][0]:.2f} ({r['plate_top_gap'][1]}) | {r['pad_gap'][0]:.2f} ({r['pad_gap'][1]}) "
                     f"| {r['toe_out'][0]:.2f} ({r['toe_out'][1]}) | {r['sole_dz'][0]:.2f} ({r['sole_dz'][1]}) "
                     f"| {r['leg_out'][0]:.2f} ({r['leg_out'][1]}) / {r['leg_seen'][0]} "
                     f"| {r['boot_cross']} / {r['boot_fold'][0]} ({r['boot_fold'][1]}) "
                     f"| {r['pad_piece_gap']['upper']:.2f} / {r['pad_piece_gap']['lower']:.2f} "
                     f"| {r['seam_seen'][0]} ({r['seam_seen'][1]}) |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
