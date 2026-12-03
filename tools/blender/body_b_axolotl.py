"""The axolotl on body B for M8 (art #196 lineage; the engineer's pick, art#199 comment 7293098856), in Blender.
The D: loss left no body-B GLB; the recovered axolotl (`<raw>/recovered/artifact-Ff1dvJw6uG541Z6qvTnNcT/glb/
axolotl.glb`, 2026-10-28) is her head welded on her own refit body (alien_body.py's axolotl_h5: ring at the standard
1.390 m, 11,537 body positions), not on the M8 chameleon's (chameleon_a: ring 1.443 m, 14,526 positions; no position
in common). So B is rebuilt by D3's fit from her own body (`body_fit_run.py`), her head kept and moved with the ring.

    blender -b ... body_b_axolotl.py -- split --char <axolotl.glb> --clips <alien_chameleon.glb> --out DIR
        DIR/body.blend: "Body" (her body below the weld, merged by position, the bridge to the head left out, so its one
        open loop is the ring) on "CharacterArmature"; DIR/map.json: each character vertex's body index or -1;
        DIR/body_faces.json: the body's faces; DIR/donor.blend: the chameleon's armature alone (the rig the M8 clips
        were made on, for alien_leg_fit).
    blender -b ... body_b_axolotl.py -- build --char <axolotl.glb> --clips <alien_chameleon.glb> --fit <B/fit.json>
        --map DIR/map.json --donor DIR/donor.blend --bob anim_sets/alien.toml --out DIR
        DIR/axolotl_b.glb, axolotl_b.blend, build.json:
        - the body's vertices are the fit's (the ring's x and y kept, its height B's); every other vertex (the head,
          the gills, the bridge's head side) moves rigidly by the ring's mean move: the head is never reshaped;
        - the normals: the head's own, the body's from the fitted body's smooth vertex normals;
        - B's rest: the fit's joints, the Head and its children (Jaw, eyes, gills) moved with the head; every bone
          the chameleon has keeps the chameleon's rest direction and roll (the ADR: a bone-local rotation means the
          same on A and B), its length B's; `rest_turn_max_deg` measured against the chameleon's rest;
        - the clips: her 37 old actions dropped; the chameleon package's 18 (with the posture fix) on her armature,
          the Crest channels dropped (her spring bones are the gills, never keyed), fitted to her legs by the leg-fit
          rule (`alien_leg_fit.fit`, mode ik, each clip's `leg_fit_bob` from --bob);
        - the GLB with alien_m6's options, the actions without the `CharacterArmature|` prefix (the package's names).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import alien_leg_fit  # noqa: E402
import export_glb  # noqa: E402

RING_BLEND_M = 0.03  # below the neck ring the normals blend from her own into the fitted body's (art#415)
KEY_DIGITS = 5  # positions equal to 1e-5 m are one vertex (the GLB splits a vertex at UV and normal seams)
PREFIX = "CharacterArmature|"
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")  # the finger bones (--fingers)


def key(co) -> tuple:
    return tuple(round(c, KEY_DIGITS) for c in co)


def load_char(path: str):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    char = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_char")]
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if len(char) != 1 or len(arms) != 1:
        raise SystemExit(f"{path}: {len(char)} *_char meshes and {len(arms)} armatures, expected one each")
    return char[0], arms[0]


def body_part(me) -> tuple[list, list, dict]:
    """(positions, faces over them, {character vertex: body index}): the faces on the body material (the last) that
    touch no position of the head's faces (the bridge left out), merged by position, in first-seen order."""
    body_mat = len(me.materials) - 1
    head = {key(me.vertices[i].co) for p in me.polygons if p.material_index != body_mat for i in p.vertices}
    index, pos, faces = {}, [], []
    for p in me.polygons:
        if p.material_index != body_mat:
            continue
        ks = [key(me.vertices[i].co) for i in p.vertices]
        if any(k in head for k in ks):
            continue
        f = []
        for k, vi in zip(ks, p.vertices):
            if k not in index:
                index[k] = len(pos)
                pos.append(tuple(me.vertices[vi].co))
            f.append(index[k])
        faces.append(f)
    vmap = {v.index: index.get(key(v.co), -1) for v in me.vertices}
    return pos, faces, vmap


def split(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    char, arm = load_char(a.char)
    me = char.data
    pos, faces, vmap = body_part(me)
    groups = [g.name for g in char.vertex_groups]
    first = {}
    for vi, bi in vmap.items():
        if bi >= 0 and bi not in first:
            first[bi] = vi
    body_me = bpy.data.meshes.new("Body")
    body_me.from_pydata(pos, [], faces)
    body_me.update()
    body = bpy.data.objects.new("Body", body_me)
    bpy.context.scene.collection.objects.link(body)
    for g in groups:
        body.vertex_groups.new(name=g)
    for bi, vi in first.items():
        for g in me.vertices[vi].groups:
            if g.weight > 0:
                body.vertex_groups[groups[g.group]].add([bi], g.weight, "REPLACE")
    body.parent = arm
    body.modifiers.new("Armature", "ARMATURE").object = arm
    for o in [o for o in bpy.data.objects if o not in (body, arm)]:
        bpy.data.objects.remove(o)
    arm.animation_data_clear()
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "body.blend"))
    (out / "map.json").write_text(json.dumps([vmap[i] for i in range(len(me.vertices))]), encoding="utf-8")
    (out / "body_faces.json").write_text(json.dumps(faces), encoding="utf-8")
    rep = {"char_vertices": len(me.vertices), "body_vertices": len(pos), "body_faces": len(faces),
           "unmapped": sum(1 for v in vmap.values() if v < 0)}
    # the donor: the chameleon's armature alone
    _, darm = load_char(a.clips)
    for o in [o for o in bpy.data.objects if o is not darm]:
        bpy.data.objects.remove(o)
    darm.animation_data_clear()
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "donor.blend"))
    rep["donor_bones"] = len(darm.data.bones)
    (out / "split.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("SPLIT", json.dumps(rep), flush=True)
    return 0


def channelbags(act) -> list:
    return [cb for layer in act.layers for strip in layer.strips for cb in strip.channelbags]


def import_clips(path: str, bones: set) -> tuple[list, dict]:
    """The package's actions in this file (renamed with the prefix), the other objects it brings removed; channels
    of bones the armature lacks dropped (the chameleon's Crest). Returns (actions, the chameleon's rest by bone)."""
    before = set(bpy.data.objects)
    old_actions = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    carm = [o for o in new if o.type == "ARMATURE"][0]
    rest = {b.name: (carm.matrix_world @ b.matrix_local) for b in carm.data.bones}
    for o in new:
        bpy.data.objects.remove(o)
    acts, dropped = [], 0
    for act in [x for x in bpy.data.actions if x not in old_actions]:
        for cb in channelbags(act):
            for fc in list(cb.fcurves):
                if fc.data_path.startswith('pose.bones["'):
                    b = fc.data_path.split('"')[1]
                    if b not in bones:
                        cb.fcurves.remove(fc)
                        dropped += 1
        act.name = PREFIX + act.name
        act.use_fake_user = False
        acts.append(act)
    return acts, {"rest": rest, "dropped_fcurves": dropped}


def descendants(arm, name: str) -> set:
    return {b.name for b in arm.data.bones[name].children_recursive} | {name}


def bake_fingers(arm, char, his: dict) -> dict:
    """Her fingers onto his finger bones' rest turns (art#415). The finger bones stand at her fit's joints with her
    own turn, along her finger meshes; each is posed (parents first) to his rest turn at its posed head, the skinned
    mesh and its corner normals are baked from that pose into her rest shape, and the finger bones' rest becomes the
    posed one (his turn, the posed heads). So a bone-local finger key bends her finger about the axis it bends his
    (the ADR's rule), where his turn on her own finger shape rotated her fingers about foreign axes and crossed them
    in his curls. Returns the per-bone turn applied (degrees) and the largest vertex move (mm)."""
    names = sorted((b.name for b in arm.data.bones if any(f in b.name for f in FINGERS)),
                   key=lambda n: len(arm.data.bones[n].parent_recursive))  # parents first
    arm.data.pose_position = "POSE"
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    turned = {}
    for n in names:
        bpy.context.view_layer.update()
        pb = arm.pose.bones[n]
        rot = his[n].to_3x3().normalized()
        turned[n] = round(math.degrees(pb.matrix.to_3x3().normalized().to_quaternion().rotation_difference(
            rot.to_quaternion()).angle), 2)
        m = rot.to_4x4()
        m.translation = pb.head.copy()
        pb.matrix = m
    bpy.context.view_layer.update()
    posed = {n: (arm.pose.bones[n].head.copy(), arm.pose.bones[n].length) for n in names}
    dg = bpy.context.evaluated_depsgraph_get()
    ev = char.evaluated_get(dg)
    em = ev.to_mesh()
    me = char.data
    if len(em.vertices) != len(me.vertices):
        raise SystemExit(f"bake: the evaluated mesh has {len(em.vertices)} vertices, the character {len(me.vertices)}")
    cos = [v.co.copy() for v in em.vertices]
    nrm = [tuple(cn.vector) for cn in em.corner_normals]
    ev.to_mesh_clear()
    worst = max((cos[i] - me.vertices[i].co).length for i in range(len(cos)))
    for i, c in enumerate(cos):
        me.vertices[i].co = c
    me.normals_split_custom_set(nrm)
    me.update()
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n in names:
        eb = arm.data.edit_bones[n]
        m = his[n].to_3x3().normalized().to_4x4()
        m.translation = posed[n][0]
        eb.matrix = m
        eb.length = posed[n][1]
    bpy.ops.object.mode_set(mode="OBJECT")
    return {"turn_deg": turned, "max_turn_deg": max(turned.values()), "max_vertex_move_mm": round(worst * 1000, 2)}


ANKLE_BAND_M = (-0.05, 0.09, 0.09)  # the ankle band: from 5 cm under the Foot joint to 9 cm over it, within 9 cm across
ANKLE_EDGE_M = 0.015  # the profile eased in over this at the band's ends
# his Foot share (of Foot + LowerLeg) against the height over his ankle joint, cm: the mean of his front half's
# vertices per cm (alien_chameleon.glb, measured 2026-12-03 for art#415)
HIS_ANKLE = ((-4, 0.89), (-3, 0.84), (-2, 0.77), (-1, 0.69), (0, 0.58), (1, 0.49), (2, 0.38), (3, 0.27), (4, 0.24),
             (5, 0.16), (6, 0.11), (7, 0.07), (8, 0.07))
LEG_RATIO = 0.828  # her leg length over his (the leg fit's)


def his_ankle(dz_cm: float) -> float:
    """His Foot share at dz_cm over the ankle joint (linear between his rows, held past the ends)."""
    if dz_cm <= HIS_ANKLE[0][0]:
        return HIS_ANKLE[0][1]
    for (z0, s0), (z1, s1) in zip(HIS_ANKLE, HIS_ANKLE[1:]):
        if dz_cm <= z1:
            return s0 + (s1 - s0) * (dz_cm - z0) / (z1 - z0)
    return HIS_ANKLE[-1][1]


def ankle_profile(arm, char) -> dict:
    """art#415: her shin-to-foot weights changed over 3 cm (the Foot's share 0.80 at the joint, 0.30 3 cm up, the
    instep all Foot) where his change over 8 cm, and her ankle's front folded into a crease in Jog. In the band round
    each ankle joint the Foot's share of each vertex's Foot + LowerLeg weight becomes his at the same height over the
    joint scaled by her leg ratio, eased in at the band's ends; the sum is kept."""
    me = char.data
    gi = {g.name: g.index for g in char.vertex_groups}
    lo, hi, across = ANKLE_BAND_M
    rep = {}
    for side in ("Left", "Right"):
        foot, shin = gi[side + "Foot"], gi[side + "LowerLeg"]
        j = arm.matrix_world @ arm.data.bones[side + "Foot"].head_local
        n, worst = 0, 0.0
        for v in me.vertices:
            p = char.matrix_world @ v.co
            dz = p.z - j.z
            if not lo < dz < hi or math.hypot(p.x - j.x, p.y - j.y) >= across:
                continue
            w = {g.group: g.weight for g in v.groups}
            f, sh = w.get(foot, 0.0), w.get(shin, 0.0)
            if f + sh <= 1e-6:
                continue
            ease = min(1.0, (dz - lo) / ANKLE_EDGE_M, (hi - dz) / ANKLE_EDGE_M)
            share = f / (f + sh)
            new = share + (his_ankle(dz * 100.0 / LEG_RATIO) - share) * ease
            char.vertex_groups[side + "Foot"].add([v.index], new * (f + sh), "REPLACE")
            char.vertex_groups[side + "LowerLeg"].add([v.index], (1.0 - new) * (f + sh), "REPLACE")
            n += 1
            worst = max(worst, abs(new - share))
        rep[side] = {"vertices": n, "largest_change": round(worst, 3)}
    return rep


def build(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fit = json.loads(Path(a.fit).read_text(encoding="utf-8"))
    vmap = json.loads(Path(a.map).read_text(encoding="utf-8"))
    char, arm = load_char(a.char)
    me = char.data
    if len(vmap) != len(me.vertices):
        raise SystemExit(f"map has {len(vmap)} vertices, the character {len(me.vertices)}")
    fv = [Vector(p) for p in fit["verts"]]
    ring = fit["ring"]
    old = {}
    for vi, bi in enumerate(vmap):
        if bi >= 0 and bi not in old:
            old[bi] = me.vertices[vi].co.copy()
    move = sum((fv[i] - old[i] for i in ring), Vector()) / len(ring)
    spread = max((fv[i] - old[i] - move).length for i in ring)
    # the body's smooth normals from the fitted body
    body_faces = json.loads(Path(a.map).with_name("body_faces.json").read_text(encoding="utf-8"))
    tmp = bpy.data.meshes.new("fit_body")
    tmp.from_pydata([tuple(v) for v in fv], [], body_faces)
    tmp.update()
    bnorm = [v.normal.copy() for v in tmp.vertices]
    vnorm = [Vector() for _ in me.vertices]
    for li, lp in enumerate(me.loops):
        vnorm[lp.vertex_index] = Vector(me.corner_normals[li].vector)
    # the ring is the fitted body's open edge: its normals there lean out (no faces above) while the head's side of
    # the weld keeps its own, so the neck showed a lit seam line all round (art#415). Below the ring the character's
    # own normal (smooth across the weld; the ring moves rigidly) blends into the fitted body's over RING_BLEND_M.
    ring_z = sum(fv[i].z for i in ring) / len(ring)
    for vi, bi in enumerate(vmap):
        if bi >= 0:
            me.vertices[vi].co = fv[bi]
            k = min(1.0, max(0.0, (ring_z - fv[bi].z) / RING_BLEND_M))
            vnorm[vi] = vnorm[vi].normalized() * (1.0 - k) + bnorm[bi] * k if vnorm[vi].length else bnorm[bi]
        else:
            me.vertices[vi].co = me.vertices[vi].co + move
    me.normals_split_custom_set_from_vertices([tuple(n.normalized()) for n in vnorm])
    me.update()
    # B's rest
    acts_old = list(bpy.data.actions)
    arm.animation_data_clear()
    for act in acts_old:
        bpy.data.actions.remove(act)
    acts, clip_rep = import_clips(a.clips, {b.name for b in arm.data.bones})
    crest = clip_rep.pop("rest")
    head_set = descendants(arm, "Head")
    a_rest = {b.name: (arm.matrix_world @ b.matrix_local) for b in arm.data.bones}
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in arm.data.edit_bones:
        n = eb.name
        if n in head_set:
            h = a_rest[n].to_translation() + move
            ln = eb.length
        else:
            r = fit["rest"][n]
            h, ln = Vector(r["head"]), (Vector(r["tail"]) - Vector(r["head"])).length
        own = a.fingers != "his" and any(f in n for f in FINGERS)
        rot = (crest[n] if n in crest and not own else a_rest[n]).to_3x3().normalized()
        m = rot.to_4x4()
        m.translation = h
        eb.matrix = m
        eb.length = ln
    bpy.ops.object.mode_set(mode="OBJECT")
    finger_bake = bake_fingers(arm, char, crest) if a.fingers == "bake" else {}
    ankles = ankle_profile(arm, char) if a.ankles == "his" else {}
    b_rest ={b.name: (arm.matrix_world @ b.matrix_local) for b in arm.data.bones}

    def turn(ma, mb) -> float:
        q = ma.to_3x3().normalized().to_quaternion().rotation_difference(mb.to_3x3().normalized().to_quaternion())
        return math.degrees(abs(q.angle if q.angle <= math.pi else 2 * math.pi - q.angle))

    turns = {n: turn(crest[n] if n in crest else a_rest[n], b_rest[n]) for n in b_rest}
    finger_turns = {}
    if a.fingers == "own":  # measured against her own rest, which they keep; their turn from his is reported apart
        finger_turns = {n: round(t, 3) for n, t in turns.items() if any(f in n for f in FINGERS)}
        turns.update({n: turn(a_rest[n], b_rest[n]) for n in finger_turns})
    worst = max(turns, key=turns.get)
    mirror = {}
    for n in b_rest:
        if n.startswith("Left") and "Right" + n[4:] in b_rest:
            lh, rh = b_rest[n].to_translation(), b_rest["Right" + n[4:]].to_translation()
            ly, ry = b_rest[n].to_3x3().col[1], b_rest["Right" + n[4:]].to_3x3().col[1]
            mirror[n[4:]] = {"head_mm": round((lh - Vector((-rh.x, rh.y, rh.z))).length * 1000, 3),
                             "dir_deg": round(math.degrees(ly.angle(Vector((-ry.x, ry.y, ry.z)), 0.0)), 3)}
    bob = {}
    if a.bob:
        clips = tomllib.loads(Path(a.bob).read_text(encoding="utf-8")).get("clips", {})
        bob = {n: float(c["leg_fit_bob"]) for n, c in clips.items() if "leg_fit_bob" in c}
    arm.data.pose_position = "POSE"
    leg = alien_leg_fit.fit(arm, a.donor, acts, mode="ik", bob=bob, sole=not a.no_sole)
    for act in acts:
        act.name = act.name[len(PREFIX):]
    arm.animation_data_clear()
    ad = arm.animation_data_create()
    for act in acts:  # one muted NLA track each, as the glTF importer leaves them: the exporter's ACTIONS mode takes
        tr = ad.nla_tracks.new()  # the armature's tracks (an action only in bpy.data, with a slot named for the
        tr.name = act.name  # chameleon's armature, is not exported)
        st = tr.strips.new(act.name, int(act.frame_range[0]), act)
        st.action_slot = act.slots[0]
        tr.mute = True
    bpy.context.view_layer.update()
    verts = [char.matrix_world @ v.co for v in me.vertices]
    rep = {"char": a.char, "clips": a.clips, "fit": a.fit, "donor": a.donor,
           "ring_move_mm": [round(c * 1000, 2) for c in move], "ring_spread_mm": round(spread * 1000, 3),
           "rest_turn_max_deg": round(turns[worst], 4), "rest_turn_worst": worst,
           "rest_turns_over_0_01": {n: round(t, 3) for n, t in turns.items() if t > 0.01},
           "mirror_worst": {"head_mm": max(m["head_mm"] for m in mirror.values()),
                            "dir_deg": max(m["dir_deg"] for m in mirror.values())}, "mirror": mirror,
           "top_m": round(max(v.z for v in verts), 4), "bottom_m": round(min(v.z for v in verts), 4),
           "fingers": a.fingers, "finger_turn_from_his_deg": finger_turns, "finger_bake": finger_bake,
           "ankles": a.ankles, "ankle_profile": ankles,
           "bones": len(arm.data.bones), "actions": sorted(x.name for x in acts), **clip_rep, "leg_fit": leg}
    for n in ("Hips", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "Neck", "Head", "LeftEye", "LeftUpperArm"):
        rep.setdefault("joints_mm", {})[n] = [round(c * 1000, 1) for c in b_rest[n].to_translation()]
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "axolotl_b.blend"))
    opts = dict(export_glb.options(False), export_image_format="AUTO", export_vertex_color="ACTIVE",
                export_tangents=True, export_extras=True)
    res = bpy.ops.export_scene.gltf(filepath=str(out / "axolotl_b.glb"), **opts)
    if res != {"FINISHED"}:
        raise SystemExit(f"export: {res}")
    (out / "build.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("BUILD", json.dumps({k: v for k, v in rep.items() if k not in ("leg_fit", "mirror")}), flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("split", "build"))
    ap.add_argument("--char", required=True)
    ap.add_argument("--clips", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fit", default="")
    ap.add_argument("--map", default="")
    ap.add_argument("--donor", default="")
    ap.add_argument("--bob", default="")
    ap.add_argument("--ankles", choices=("his", "own"), default="his",
                    help="the Foot/LowerLeg weights round each ankle: his profile (art#415, the default) or her own")
    ap.add_argument("--no-sole", action="store_true", help="the leg fit without B1d's second solve (step 2)")
    ap.add_argument("--fingers", choices=("his", "own", "bake"), default="bake",
                    help="the finger bones' rest turn: his (step 1-4: his turn on her fingers, which crossed them in "
                         "his curls, art#415), own (hers: breaks the contract's B rest turn), bake (her fingers posed "
                         "onto his bones' turns and baked into her rest shape, then his turn: the contract holds; "
                         "the default)")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    return split(a) if a.mode == "split" else build(a)


if __name__ == "__main__":
    sys.exit(main())
