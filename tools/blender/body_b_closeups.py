"""Gill and hand close-ups of an alien character at any stage of the body-B route (art#415's rejection, 2026-12-03),
one camera rule for every stage so a bisection compares like with like, in headless Blender's Workbench.

    blender -b --factory-startup --python-exit-code 1 --python tools/blender/body_b_closeups.py -- \
        --model <glb or blend> --tag <name> --out <dir> [--poses rest,Idle@0,Idle@0.5] [--res 384]

- The model: a GLB (imported) or a .blend (opened); one armature, the meshes skinned to it.
- Poses: `rest` (the armature's rest pose) or `<clip>@<fraction>` (the clip's action, `<clip>`, `<clip>_Loop` or with the
  `CharacterArmature|` prefix, at that fraction of its frame range).
- Parts: the gills (vertices whose largest weight is a Gill* bone, or Head when no gill bone exists), the left and
  the right hand (LeftHand/RightHand and their finger bones). Each part is framed by its deformed vertices' box, an
  orthographic camera in the part's own frame at that pose (gills: the Head's front, left side, 3/4, back, top;
  hands: back, palm, the thumb side, the finger tips), the same margin at every stage.
- <out>/<tag>_<part>.png: one row per pose: the part alone (a Mask modifier) in texture colours, the part alone in
  flat colour with cavity (shape), then the whole character around it (texture; front, 3/4, back);
  <tag>.json: the frames, the parts' vertex counts and boxes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alien_cage_review as R  # noqa: E402

PREFIX = "CharacterArmature|"
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")


def load(path: str):
    if path.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=str(Path(path).resolve()))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(Path(path).resolve()), disable_bone_shape=True)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if len(arms) != 1:
        raise SystemExit(f"{path}: {len(arms)} armatures")
    arm = arms[0]
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object == arm for m in o.modifiers) and not o.hide_render]
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in meshes:
            o.hide_render = True
    return arm, meshes


def action(name: str):
    for n in (f"{PREFIX}{name}_Loop", f"{PREFIX}{name}", f"{name}_Loop", name):
        if n in bpy.data.actions:
            return bpy.data.actions[n]
    raise SystemExit(f"no action for {name}: {sorted(a.name for a in bpy.data.actions)}")


def pose(arm, spec: str) -> dict:
    ad = arm.animation_data_create()
    for tr in ad.nla_tracks:
        tr.mute = True
    if spec == "rest":
        ad.action = None
        arm.data.pose_position = "REST"
        bpy.context.view_layer.update()
        return {"pose": "rest"}
    clip, frac = spec.split("@")
    act = action(clip)
    arm.data.pose_position = "POSE"
    ad.action = act
    if getattr(act, "slots", None) and len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = act.frame_range
    frame = int(round(f0 + float(frac) * (f1 - f0)))
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    return {"pose": spec, "action": act.name, "frame": frame}


def part_bones(arm) -> dict:
    names = {b.name for b in arm.data.bones}
    gills = {n for n in names if n.startswith("Gill")} or {"Head"}
    hands = {}
    for side in ("Left", "Right"):
        hands[side.lower() + "_hand"] = {n for n in names if n == side + "Hand" or (
            n.startswith(side) and any(n[len(side):].startswith(f) for f in FINGERS))}
    return {"gills": gills, **hands}


def part_verts(meshes, bones: set) -> dict:
    """{mesh name: [vertex index]} whose largest weight is one of bones."""
    out = {}
    for o in meshes:
        gn = {g.index: g.name for g in o.vertex_groups}
        sel = []
        for v in o.data.vertices:
            if not v.groups:
                continue
            g = max(v.groups, key=lambda x: x.weight)
            if gn.get(g.group) in bones:
                sel.append(v.index)
        if sel:
            out[o.name] = sel
    return out


def deformed_box(sel: dict) -> tuple[Vector, Vector]:
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for name, idx in sel.items():
        o = bpy.data.objects[name]
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = o.matrix_world
        for i in idx:
            p = mw @ me.vertices[i].co
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
        ev.to_mesh_clear()
    return lo, hi


def frame_of(arm, part: str):
    """(forward, left, up) of the part in world space at the current pose: gills from the Head (forward toward the
    eyes, up the Head bone); a hand from its bones (along the middle finger, the palm's normal, across)."""
    pb = arm.pose.bones
    W = lambda n, tail=False: arm.matrix_world @ (pb[n].tail if tail else pb[n].head)  # noqa: E731
    if part == "gills":
        up = (W("Head", True) - W("Head")).normalized()
        eyes = (W("LeftEye") + W("RightEye")) / 2 if "LeftEye" in pb else W("Head") + Vector((0, -1, 0))
        fwd = eyes - W("Head")
        fwd = (fwd - up * fwd.dot(up)).normalized()
        left = (W("LeftEye") - W("RightEye")) if "LeftEye" in pb else up.cross(fwd)
        left = (left - up * left.dot(up) - fwd * left.dot(fwd)).normalized()
        return fwd, left, up
    s = "Left" if part == "left_hand" else "Right"
    along = (W(s + "MiddleProximal") - W(s + "Hand")).normalized()
    across = W(s + "IndexProximal") - W(s + "LittleProximal")
    across = (across - along * across.dot(along)).normalized()
    back = along.cross(across) if s == "Left" else across.cross(along)  # the back of the hand, away from the palm
    return along, across, back


def views(arm, part: str) -> list:
    a, b, c = frame_of(arm, part)
    if part == "gills":
        fwd, left, up = a, b, c
        return [("front", fwd), ("left", left), ("34front", (fwd + left).normalized()), ("back", -fwd),
                ("top", (up + 0.15 * fwd).normalized())]
    along, across, back = a, b, c
    return [("back", back), ("palm", -back), ("thumb", across), ("tips", (along + 0.35 * back).normalized())]


def isolate(meshes, sel: dict, on: bool) -> None:
    """A Mask modifier after the armature shows only the part's vertices (on) or the whole character (off)."""
    for o in meshes:
        idx = sel.get(o.name, [])
        g = o.vertex_groups.get("_part") or o.vertex_groups.new(name="_part")
        g.remove(list(range(len(o.data.vertices))))
        if idx:
            g.add(idx, 1.0, "REPLACE")
        m = o.modifiers.get("_part") or o.modifiers.new("_part", "MASK")
        m.vertex_group = "_part"
        m.show_render = m.show_viewport = on
        if not idx and on:
            o.hide_render = True
        elif idx or not on:
            o.hide_render = False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--poses", default="rest,Idle@0,Idle@0.5")
    ap.add_argument("--res", type=int, default=384)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / f"_cells_{a.tag}"
    tmp.mkdir(exist_ok=True)
    arm, meshes = load(a.model)
    sc, cam = R.setup((a.res, a.res))
    sc.display.shading.cavity_type = "WORLD"
    sc.display.shading.single_color = (0.55, 0.62, 0.62)
    parts = part_bones(arm)
    sel = {p: part_verts(meshes, b) for p, b in parts.items()}
    log = {"model": a.model, "meshes": [o.name for o in meshes], "bones": {p: sorted(b) for p, b in parts.items()},
           "verts": {p: sum(len(v) for v in s.values()) for p, s in sel.items()}, "poses": [], "boxes": {}}
    rows = {p: [] for p in parts}
    for spec in a.poses.split(","):
        info = pose(arm, spec)
        log["poses"].append(info)
        for p in parts:
            if not sel[p]:
                continue
            lo, hi = deformed_box(sel[p])
            c, ext = (lo + hi) / 2, (hi - lo).length
            log["boxes"].setdefault(p, []).append({"pose": spec, "lo": list(lo), "hi": list(hi)})
            row = []
            for mode in ("tex", "shape", "context"):
                isolate(meshes, sel[p], mode != "context")
                sh = sc.display.shading
                sh.color_type = "SINGLE" if mode == "shape" else "TEXTURE"
                sh.show_cavity = mode == "shape"
                for name, d in views(arm, p):
                    if mode == "context" and name not in ("front", "back", "34front"):
                        continue
                    R.look(cam, c + d * 2.0, c, ortho=ext * (1.15 if mode != "context" else 2.0))
                    path = str(tmp / f"{p}_{spec.replace('@', '_')}_{name}_{mode}.png")
                    R.shot(sc, path)
                    row.append(R.load(path))
            isolate(meshes, sel[p], False)
            rows[p].append(row)
    for p, r in rows.items():
        if r:
            R.grid(r, str(out / f"{a.tag}_{p}.png"))
    (out / f"{a.tag}.json").write_text(json.dumps(log, indent=1), encoding="utf-8", newline="\n")
    for f in tmp.iterdir():
        os.remove(f)
    tmp.rmdir()
    print("CLOSEUPS", json.dumps(log["verts"]), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
