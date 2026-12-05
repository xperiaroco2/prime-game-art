"""Dumps a character's rest for a garment spec drawing (art #196, Gate 1): the armature's bones (world head and
tail) and every visible mesh object's rest-pose evaluated vertices and triangles, each triangle with its material's
name. Plain Python (garment_spec.py, garment_drawing.py) projects, draws and measures them; no maths here.

    tools/runner/blender.py's run_script("garment_spec_probe.py", ["--blend", <character.blend>, "--out", <json>])
(headless Blender, as every Blender run here; never a window)

With --clip NAME (art #199, D1/D2: the engineer's option (a), 2026-12-05) the dump is of that clip's first frame
instead of the rest: the armature takes the action whose name matches NAME without the `_Loop` suffix
(garment_motion.clip_stem) and the meshes are evaluated in that pose (the stand, Idle's first frame); the dump then
records "pose": "<action> frame <n>" (absent: the rest).

With --aim "Bone=deg,..." as well (art #199 r12 AB, the director's D2 decision: the side silhouette in a pose matching
the concept's stride) each named bone, in the order given, is turned after that frame so that it points the given
angle from straight down in the side plane (y, z), positive towards her front (-y), its sideways (x) share kept: a
measurement-only pose, never saved. The dump then records "pose": "<action> frame <n> aim <the --aim text>".

Read only: the .blend is opened and never saved. The frame is the character's: x lateral, z up from the sole, the
front at -y. Coordinates in metres, rounded to 0.1 mm.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy


def clip_stem(name: str) -> str:
    """garment_motion.clip_stem (kept here: that module needs numpy): the name without the `CharacterArmature|`
    prefix and the `_Loop` suffix."""
    pre = "CharacterArmature|"
    return (name[len(pre):] if name.startswith(pre) else name).split("_Loop")[0]


def parse_aim(text: str) -> list[tuple[str, float]]:
    """"LeftUpperLeg=-14,LeftLowerLeg=-17" -> [(bone, degrees)] in order; empty: []."""
    out = []
    for part in filter(None, (t.strip() for t in text.split(","))):
        name, _, deg = part.partition("=")
        if not name or not deg:
            raise SystemExit(f"--aim: {part!r} is not Bone=degrees")
        out.append((name.strip(), float(deg)))
    return out


def aim_bone(arm, name: str, deg: float) -> None:
    """Turn the pose bone so its head-to-tail points deg from straight down in the side plane (+ to the front, -y),
    its x share kept; the turn is applied to its posed matrix, so its children follow."""
    from mathutils import Vector
    pb = arm.pose.bones.get(name)
    if pb is None:
        raise SystemExit(f"--aim: no bone {name!r}")
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    cur = (mw @ pb.tail - mw @ pb.head).normalized()
    a = math.radians(deg)
    r = math.sqrt(max(0.0, 1.0 - cur.x ** 2))
    tgt = Vector((cur.x, -math.sin(a) * r, -math.cos(a) * r))
    inv = mw.inverted().to_3x3()
    q = (inv @ cur).normalized().rotation_difference((inv @ tgt).normalized())
    m = pb.matrix.copy()
    n = (q.to_matrix() @ m.to_3x3()).to_4x4()
    n.translation = m.to_translation()
    pb.matrix = n
    bpy.context.view_layer.update()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip", default="", help="dump this clip's first frame instead of the rest (e.g. Idle_Loop)")
    ap.add_argument("--aim", default="", help="with --clip: Bone=degrees,... turned after that frame (a measurement "
                    "pose: degrees from straight down in the side plane, + to her front)")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.wm.open_mainfile(filepath=args.blend)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    pose = None
    if args.clip:
        if not arms:
            raise SystemExit("--clip: the .blend has no armature")
        act = next((a for a in bpy.data.actions if clip_stem(a.name) == clip_stem(args.clip)), None)
        if act is None:
            raise SystemExit(f"--clip: no action {args.clip!r} in {args.blend}")
        arm = arms[0]
        arm.data.pose_position = "POSE"
        if arm.animation_data is None:
            arm.animation_data_create()
        arm.animation_data.action = act
        f0 = int(round(act.frame_range[0]))
        bpy.context.scene.frame_set(f0)
        pose = f"{act.name} frame {f0}"
        aims = parse_aim(args.aim)
        if aims:  # the frame's pose kept as the bones' own values, the action off so it cannot re-apply
            arm.animation_data.action = None
            for name, deg in aims:
                aim_bone(arm, name, deg)
            pose += f" aim {args.aim}"
    elif args.aim:
        raise SystemExit("--aim needs --clip")
    else:
        for a in arms:
            a.data.pose_position = "REST"
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bones = {}
    if arms:
        arm = arms[0]
        if pose:  # the posed bones (pose bones' head and tail are in the armature's space)
            bones = {b.name: {"head": [round(c, 5) for c in arm.matrix_world @ b.head],
                              "tail": [round(c, 5) for c in arm.matrix_world @ b.tail]} for b in arm.pose.bones}
        else:
            bones = {b.name: {"head": [round(c, 5) for c in arm.matrix_world @ b.head_local],
                              "tail": [round(c, 5) for c in arm.matrix_world @ b.tail_local]} for b in arm.data.bones}
    meshes = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or o.hide_get():
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        mw = o.matrix_world
        verts = [[round(c, 4) for c in mw @ v.co] for v in me.vertices]
        mats = [m.name if m else "" for m in me.materials] or [""]
        tris = [[t.vertices[0], t.vertices[1], t.vertices[2], t.material_index] for t in me.loop_triangles]
        meshes.append({"name": o.name, "materials": mats, "vertices": verts, "tris": tris})
        ev.to_mesh_clear()
    import hashlib
    h = hashlib.sha256()
    with open(args.blend, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    out = {"blend": args.blend, "blend_sha256": h.hexdigest(), "bones": bones, "meshes": meshes}
    if pose:
        out["pose"] = pose
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print("probe: " + ", ".join(f"{m['name']} {len(m['vertices'])}v {len(m['tris'])}t {m['materials']}"
                                for m in meshes) + f" -> {args.out}")


main()
