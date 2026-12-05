"""A synthetic character for garment_spec_probe.py's --clip (art #199, D1/D2: Gate 2 measures some rows in the stand):
an armature with one bone, a 2 cm cube skinned to it at z 1 m, and two actions: Idle_Loop lifts the bone 10 cm at its
first frame (frame 5), Walk_Loop 30 cm. Saved to the .blend given; tools/tests/test_clothes_gate2_stand_blender.py
then dumps it at rest, in Idle_Loop and in Walk_Loop.

    tools/runner/blender.py's run_script("garment_spec_probe_check.py", ["--out", <file.blend>])
"""
from __future__ import annotations

import argparse
import sys

import bpy


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm_data = bpy.data.armatures.new("rig")
    arm = bpy.data.objects.new("rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b = arm_data.edit_bones.new("Hips")
    b.head, b.tail = (0, 0, 0.9), (0, 0, 1.1)
    bpy.ops.object.mode_set(mode="OBJECT")
    me = bpy.data.meshes.new("Body")
    s = 0.01
    vs = [(x, y, 1.0 + z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(vs, [], fs)
    ob = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name="Hips")
    vg.add(list(range(len(vs))), 1.0, "REPLACE")
    mod = ob.modifiers.new("arm", "ARMATURE")
    mod.object = arm
    ob.parent = arm
    arm.animation_data_create()
    pb = arm.pose.bones["Hips"]
    for name, lift in (("Walk_Loop", 0.30), ("Idle_Loop", 0.10)):
        act = bpy.data.actions.new(name)
        arm.animation_data.action = act
        for f, v in ((5, lift), (15, 0.0)):
            pb.location = (0.0, v, 0.0)  # the bone's y is the world's z (the bone points up)
            pb.keyframe_insert("location", frame=f)
        act.use_fake_user = True
    arm.animation_data.action = None
    pb.location = (0.0, 0.0, 0.0)
    bpy.ops.wm.save_as_mainfile(filepath=args.out)
    print("SPEC_PROBE_CHECK saved " + args.out)


main()
