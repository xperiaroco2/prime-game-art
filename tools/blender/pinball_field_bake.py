"""The pinball playfield's look (art #412, Gate 3), called by pinball_field_build.py --mode bake in headless Blender.

Every part shares one atlas; the floor has its own picture (pinball_field_art.py). Cycles measures the parts once, per
texel: the place on the table, each material's share, the worn edges (the bevel's normal against the face's), the
ambient occlusion and the light of the teal strips on everything round them. numpy then paints the style guide's
materials (docs/research/2026-11-23-prop-style-guide.md) from those maps, so a change of a colour needs no new bake:
`--maps <dir>` takes the maps of an earlier bake of the same shape.

The flippers, the drops and the spinner's plate leave no shade or light baked on what stays when they move.
Out: field_{base,orm,emit}.jpg, board_{base,orm,emit}.jpg, pinball_table.glb, field.blend, build.json.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector, kdtree


import pinball_field_art as art
import pinball_field_geom as geom

D = geom.D
L = D["look"]
MATS = ("dark", "panel", "sheet", "steel", "knob", "groove", "rubber", "teal", "bar", "lens_teal", "lens_amber", "lens_rose",
        "gun", "blade", "rim", "foot")
LIT = {"teal": 1.0}          # the strips' light in the bake, relative
P0, PS = -80.0, 160.0                      # a place in cm as (p - P0) / PS, 0..1
PLAIN = ("dark", "rubber", "groove")
MASKS = -(-len(MATS) // 3)
MOVERS = ("Flipper", "Drop", "Spinner")


def moves(name: str) -> bool:
    return name.startswith(MOVERS) and name in geom.BOD


# --- one mesh of all the parts, unwrapped together --------------------------------------------------------------------
def joined(obs: dict) -> tuple:
    """(object, names): every part but the floor, in the table's frame; the face attribute `node` holds
    the part's index in names."""
    names = [n for n in obs if n != "Board"]
    bm = bmesh.new()
    layer = bm.faces.layers.int.new("node")
    slots = {}
    me_all = bpy.data.meshes.new("all")
    for i, n in enumerate(names):
        me = obs[n].data.copy()
        me.transform(obs[n].matrix_world)
        start = len(bm.faces)
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        own = [m.name for m in me.materials]
        for f in bm.faces[start:]:
            f[layer] = i
            mn = own[f.material_index]
            f.material_index = slots.setdefault(mn, len(slots))
        bpy.data.meshes.remove(me)
    bm.to_mesh(me_all)
    bm.free()
    for mn in slots:
        me_all.materials.append(bpy.data.materials[mn])
    ob = bpy.data.objects.new("all", me_all)
    bpy.context.scene.collection.objects.link(ob)
    return ob, names


def unwrap(ob) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    ob.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(58), island_margin=0.0, area_weight=0.0, correct_aspect=True)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = ob.data.uv_layers["UVMap"].data             # the plain black faces get less of the atlas, the bright metal more
    plain = {i for i, m in enumerate(ob.data.materials) if m.name.removeprefix("field_") in PLAIN}
    sheets = {i for i, m in enumerate(ob.data.materials) if m.name.removeprefix("field_") in ("panel", "sheet")}
    for p in ob.data.polygons:
        if p.material_index in plain or (ob.data.materials[p.material_index].name == "field_panel" and p.center.y > 0.0):      # and the corner plates
            for k in p.loop_indices:
                uv[k].uv = uv[k].uv * L["plain_scale"]
        # a long rail looks alike all along: its strips are squeezed that way, or they alone would set the atlas's scale
        ks = list(p.loop_indices)
        ends = [(ob.data.vertices[ob.data.loops[a].vertex_index].co - ob.data.vertices[ob.data.loops[b].vertex_index].co).length * 100.0
                for a, b in zip(ks, ks[1:] + ks[:1])]
        far = max(ends)
        if far > L["long"][0] and p.material_index not in sheets:
            i = ends.index(far)
            d = (uv[ks[(i + 1) % len(ks)]].uv - uv[ks[i]].uv).normalized()
            if (d.x, d.y) < (0.0, 0.0):
                d = -d
            for k in ks:
                t = uv[k].uv.dot(d)
                uv[k].uv = uv[k].uv + d * t * (L["long"][1] / far - 1.0)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(shape_method="CONCAVE", rotate=True, rotate_method="AXIS_ALIGNED", margin_method="ADD", margin=L["margin"] / 2)
    bpy.ops.object.mode_set(mode="OBJECT")


def heal_slivers(ob) -> None:
    """The aprons' black base fans out from its round corners in triangles thinner than a texel, which would show whatever
    lies beside them in the atlas: they take the middle of its largest triangle, whose black is as even."""
    me, wide = ob.data, []
    uv = me.uv_layers["UVMap"].data
    for p in me.polygons:
        if p.normal.z > 0.99 and abs(p.center.z * 100.0 - D["apron"]["y"]) < 0.12 and me.materials[p.material_index].name == "field_dark":
            a, b, c = (uv[k].uv.copy() for k in list(p.loop_indices)[:3])
            area = abs((b - a).cross(c - a))
            wide.append((area / max((b - a).length, (c - b).length, (a - c).length, 1e-9) * 1536.0, area, p, (a + b + c) / 3.0))
    middle = max(wide, key=lambda t: t[1])[3]
    for high, _, p, _ in wide:
        if high < 2.0:
            for k in p.loop_indices:
                uv[k].uv = middle
    # and so do the flippers' necks, black strips a few texels wide; the narrow faces round the ends of their rubber take the
    # middle of its longest one. At their outline, seen from afar, both would take in whatever light lies beside them
    reach = geom.BOD["FlipperLeft"]["box"][0] + 2.5
    for name in ("FlipperLeft", "FlipperRight"):
        a, rubber = geom.BOD[name]["at"], []
        for p in me.polygons:
            c = p.center * 100.0
            if abs(p.normal.z) > 0.5 or c.z > 4.1 or (c.x + 2.5) * (a[0] + 2.5) < 0.0 or math.hypot(c.x - a[0], -c.y - a[2]) > reach:
                continue
            mat = me.materials[p.material_index].name
            if mat == "field_rubber":
                rubber.append(p)
            elif mat == "field_dark" and c.z > D["flipper"]["band"][1] - 0.2:
                for k in p.loop_indices:
                    uv[k].uv = middle
        most = max(rubber, key=lambda p: p.area)
        ks = list(most.loop_indices)
        at = sum((uv[k].uv for k in ks[1:]), uv[ks[0]].uv.copy()) / len(ks)
        for p in rubber:
            if p.area < 0.3 * most.area:
                for k in p.loop_indices:
                    uv[k].uv = at


def part_of(ob, keep, name: str):
    """A copy of ob with only the faces whose node index keep() accepts."""
    me = ob.data.copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    layer = bm.faces.layers.int["node"]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(f[layer])], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")      # a lone point would stretch the bounds
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


# --- the measuring materials ------------------------------------------------------------------------------------------
def nodes_for(m, mode: str, short: str) -> None:
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if mode in ("light", "sun"):
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (0.35, 0.35, 0.35, 1)
        p.inputs["Roughness"].default_value = 0.8
        if short in LIT and mode == "light":
            p.inputs["Emission Color"].default_value = (1, 1, 1, 1)
            p.inputs["Emission Strength"].default_value = LIT[short]
        nt.links.new(p.outputs[0], out.inputs["Surface"])
        return
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    if mode == "pos":
        g = nt.nodes.new("ShaderNodeNewGeometry")
        v = nt.nodes.new("ShaderNodeVectorMath")
        v.operation = "MULTIPLY_ADD"
        v.inputs[1].default_value = (100.0 / PS,) * 3
        v.inputs[2].default_value = (-P0 / PS,) * 3
        nt.links.new(g.outputs["Position"], v.inputs[0])
        nt.links.new(v.outputs[0], em.inputs["Color"])
    elif mode == "nrm":                      # the way a surface faces, its edges rounded, as 0..1
        b, v = nt.nodes.new("ShaderNodeBevel"), nt.nodes.new("ShaderNodeVectorMath")
        b.samples = 8
        b.inputs["Radius"].default_value = L["round_r"] * 0.01
        v.operation = "MULTIPLY_ADD"
        v.inputs[1].default_value = v.inputs[2].default_value = (0.5,) * 3
        nt.links.new(b.outputs[0], v.inputs[0])
        nt.links.new(v.outputs[0], em.inputs["Color"])
    elif mode == "ao":
        a = nt.nodes.new("ShaderNodeAmbientOcclusion")
        a.inputs["Distance"].default_value = L["ao_reach"] * 0.01
        a.samples = 8
        nt.links.new(a.outputs["AO"], em.inputs["Color"])
    elif mode == "wear":
        b, g, d = (nt.nodes.new(t) for t in ("ShaderNodeBevel", "ShaderNodeNewGeometry", "ShaderNodeVectorMath"))
        b.samples = 8
        b.inputs["Radius"].default_value = L["wear_r"] * 0.01
        d.operation = "DOT_PRODUCT"
        nt.links.new(b.outputs[0], d.inputs[0])
        nt.links.new(g.outputs["Normal"], d.inputs[1])
        r = nt.nodes.new("ShaderNodeMapRange")
        r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = 0.999, 0.94
        nt.links.new(d.outputs["Value"], r.inputs["Value"])
        nt.links.new(r.outputs[0], em.inputs["Color"])
    else:      # mask<k>: three materials' shares in the three channels
        k = int(mode[4:]) * 3
        i = MATS.index(short) if short in MATS else -1
        em.inputs["Color"].default_value = (*[1.0 if i == k + c else 0.0 for c in range(3)], 1)


def device() -> str:
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    pr = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            pr.compute_device_type = kind
        except TypeError:
            continue
        pr.get_devices()
        got = [d for d in pr.devices if d.type == kind]
        if got:
            for d in pr.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            return kind
    sc.cycles.device = "CPU"
    return "CPU"


def grown(got: dict, on: np.ndarray, steps: int = 14) -> dict:
    """Every map with each island's own edge spread round it: Blender's margin takes the next face's instead, and black
    would creep into a bright edge, and the second object's margin would run over the first one's islands."""
    got, on = {k: a.astype(np.float32) for k, a in got.items()}, on.copy()
    for _ in range(steps):
        count = np.zeros(on.shape, np.float32)
        total = {k: np.zeros_like(a) for k, a in got.items()}
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            there = np.roll(on, (dy, dx), (0, 1)).astype(np.float32)
            count += there
            for k, a in got.items():
                total[k] += np.roll(a, (dy, dx), (0, 1)) * (there if a.ndim == 2 else there[..., None])
        new = ~on & (count > 0)
        for k, a in got.items():
            a[new] = total[k][new] / (count[new] if a.ndim == 2 else count[new][:, None])
        on |= new
    return got


def measure(parts: list, res: tuple, modes: dict, hidden: dict, out: Path, tag: str) -> dict:
    """Bakes each mode of `modes` {mode: samples} of the parts [(object, uv image shared)] into one float map each;
    hidden[object] are the objects no ray meets while it bakes. Saves <tag>_maps.npz and returns the maps, top row first."""
    sc = bpy.context.scene
    got = {}
    everything = list(hidden)            # the unjoined parts keep their materials
    for o in sc.objects:
        o.select_set(False)
    lamp = bpy.data.lights.new("sun", "SUN")
    sun = bpy.data.objects.new("sun", lamp)
    sc.collection.objects.link(sun)
    tx, tz, wide = L["sun"]
    sun.matrix_world = Vector((tx, -tz, 1.0)).to_track_quat("Z", "Y").to_matrix().to_4x4()
    lamp.angle, lamp.energy = math.radians(wide), 1.0
    for mode, samples in modes.items():
        sun.hide_render = mode != "sun"
        img = bpy.data.images.new(f"{tag}_{mode}", *res, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        for m in {m for o in everything for m in o.data.materials if m}:
            nodes_for(m, mode, m.name.removeprefix("field_"))
            t = m.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = img
            m.node_tree.nodes.active = t
        sc.cycles.samples = samples
        sc.render.bake.use_pass_direct = True
        sc.render.bake.use_pass_indirect = mode == "light"
        sc.render.bake.use_pass_color = False
        for i, ob in enumerate(parts):
            for o in everything:
                o.hide_render = o in hidden[ob] and o != ob
                o.select_set(o == ob)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.bake(type="DIFFUSE" if mode in ("light", "sun") else "EMIT", use_clear=i == 0, margin=0)
        a = np.empty(res[0] * res[1] * 4, np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(res[1], res[0], 4)[::-1, :, :3]
        got[mode] = (a if mode in ("pos", "nrm") or mode.startswith("mask") else a[..., 0]).astype(np.float16 if mode != "pos" else np.float32)
        bpy.data.images.remove(img)
        print("PINBALL_BAKE", tag, mode, flush=True)
    bpy.data.objects.remove(sun)
    if "pos" in got:
        got = grown(got, got["pos"].sum(-1) > 0.0)
    np.savez(out / f"{tag}_maps.npz", **got)
    return got


# --- the paint --------------------------------------------------------------------------------------------------------
def srgb(a: np.ndarray) -> np.ndarray:
    a = np.clip(a, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055)


def linear(a: np.ndarray) -> np.ndarray:
    return np.where(a <= 0.04045, a / 12.92, np.power((a + 0.055) / 1.055, 2.4))


def soften(a: np.ndarray, sigma: float) -> np.ndarray:
    return art.blur(a.astype(np.float32), sigma)


def teal_edges(ob) -> kdtree.KDTree:
    """Points along every edge where a light strip ends, at another material or at its own corner: how deep in its strip
    a texel lies."""
    me = ob.data
    is_teal = [m.name == "field_teal" for m in me.materials]
    seen = {}
    for p in me.polygons:
        for k in p.edge_keys:
            seen.setdefault(k, []).append((is_teal[p.material_index], p.normal.copy()))
    ends = [k for k, v in seen.items() if any(t for t, _ in v) and
            (len(v) == 1 or not all(t for t, _ in v) or v[0][1].dot(v[1][1]) < 0.5)]
    if not ends:
        raise SystemExit("no light strip found: is its material still field_teal?")
    pts = []
    for a, b in ends:
        a, b = me.vertices[a].co * 100.0, me.vertices[b].co * 100.0          # cm, as the baked places
        n = max(1, math.ceil((b - a).length / 0.05))
        pts += [a.lerp(b, k / n) for k in range(n + 1)]
    tree = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        tree.insert(p, i)
    tree.balance()
    return tree


def chrome(n: np.ndarray) -> np.ndarray:
    """The bright metal's value for the way it faces (x right, y up, z toward the player): a studio of one long strip light
    over the table, a dim room and a little light thrown up from below, so a round bar has a crisp line on a dark body."""
    c = L["chrome"]
    lamp = np.array(c["toward"], np.float32)
    lamp /= np.linalg.norm(lamp)
    # the strip light runs along whatever it lies over: a rail shows its line whichever way it goes, on the side of the lamp
    flat = np.maximum(np.hypot(n[..., 0], n[..., 2]), 1e-4)
    lean = np.tanh(3.0 * (n[..., 0] * lamp[0] + n[..., 2] * lamp[2]) / flat / math.hypot(lamp[0], lamp[2]))
    tilt = math.radians(c["tilt"]) * (1.0 + (np.abs(lean) - 1.0) * art.smooth(0.02, 0.10, flat))      # a flat top looks past the lamp: it stays dark
    k = n[..., 1] * np.cos(tilt) + flat * np.sin(tilt) * np.sign(lean)
    v = c["black"] + sum(gain * np.exp(-((k - at) / wide) ** 2) for at, wide, gain in (c["body"], c["low"], c["second"]))
    v = v + c["shine"][2] * art.smooth(c["shine"][0], c["shine"][1], k) + c["soft"][2] * art.smooth(c["soft"][0], c["soft"][1], k)
    # an upright side stays dark, with the lamp's tall narrow lines where a round one turns toward them
    up = 1.0 - art.smooth(0.15, 0.45, np.abs(n[..., 1]))
    way = np.degrees(np.arctan2(n[..., 0], n[..., 2]))                    # 0 faces the player, to the right positive
    return v * (1 - up) + up * (c["black"] + sum(gain * np.exp(-((way - at) / wide) ** 2) for at, wide, gain in c["upright"]))


def paint_parts(maps: dict, lit: float, edges: kdtree.KDTree) -> dict:
    pos = maps["pos"] * PS + P0
    x, y, z = pos[..., 0], pos[..., 2], -pos[..., 1]            # the table's frame, cm
    ao, wear = maps["ao"].astype(np.float32), np.clip(maps["wear"].astype(np.float32), 0, 1)
    w = np.concatenate([maps[f"mask{k}"] for k in range(MASKS)], -1)[..., :len(MATS)].astype(np.float32)
    light = np.minimum(np.power(np.clip(maps["light"].astype(np.float32) * lit, 0.0, None), 1.5), L["spill_most"]) / lit

    def around(names: tuple, r: float) -> np.ndarray:
        got = np.zeros(x.shape, bool)
        for n in names:
            got |= (np.abs(x - geom.BOD[n]["at"][0]) < r) & (np.abs(z - geom.BOD[n]["at"][2]) < r)
        return got
    drops = around(("Drop1", "Drop2", "Drop3"), 2.3)
    dim = 1.0 - 0.55 * (around(("Spinner",), 3.6) & (y > 4.0)) - 0.35 * around(("Dock",), 3.8)       # painted metal, not bare
    light = np.where(drops, light * 0.25, np.where(around(("FlipperLeft", "FlipperRight"), 11.0) & (y > 3.5) & (w[..., MATS.index("blade")] > 0.3), light * 0.35, light))
    facing = maps["nrm"].astype(np.float32) * 2.0 - 1.0
    facing = np.stack([facing[..., 0], facing[..., 2], -facing[..., 1]], -1)
    facing /= np.maximum(np.linalg.norm(facing, axis=-1, keepdims=True), 1e-4)
    # the aprons' black base shows only as thin steps between the plates over it: an even black there, for the measured
    # light under a plate would step along its edge
    under = (w[..., MATS.index("dark")] > 0.3) & (np.abs(y - D["apron"]["y"]) < 0.35) & (z > 20.0)
    ao, wear, light = np.where(under, 0.7, ao), np.where(under, 0.0, wear), np.where(under, 0.0, light)
    facing = np.where(under[..., None], np.array([0.0, 1.0, 0.0], np.float32), facing)
    mirror = chrome(facing)
    up = art.smooth(0.90, 0.985, facing[..., 1])
    total = np.maximum(w.sum(-1, keepdims=True), 1e-4)
    w /= total
    fine = art.sample(art.noise(1024, 31, 0.8), x * 17.0 + y * 9.0, z * 17.0 + y * 13.0, True)
    blot = art.sample(art.noise(1024, 32, 2.2), x * 6.0 + y * 5.0, z * 6.0 + y * 7.0, True)
    brush_n = art.noise(1024, 33, 0.7)
    side = np.where(x < -2.5, 1.0, -1.0)                         # the aprons are brushed slantwise, down toward the drain
    c, s = math.cos(math.radians(L["brush"]["slant"])), math.sin(math.radians(L["brush"]["slant"]))
    u, v = x * side * c + z * s, z * c - x * side * s
    grain = art.noise(1024, 34, 0.1)                              # no slow part, or it blotches
    grain /= grain.std()
    brushed = sum(gain * art.sample(grain, u * along + 37.0 * i, v * across, True) for i, (across, along, gain) in enumerate(L["brush"]["rows"]))
    shape = (*x.shape, 3)
    base, orm, emit = np.zeros(shape, np.float32), np.zeros(shape, np.float32), np.zeros(shape, np.float32)
    # a turned cap's cone of light: which way round its own middle a texel lies
    ang, rad = np.zeros(x.shape, np.float32), np.full(x.shape, 9.0, np.float32)
    tops = [(geom.BOD[f"Pop{i}"]["at"][0], geom.BOD[f"Pop{i}"]["at"][2]) for i in (1, 2, 3)]
    tops += [(sx * D["corner"]["boss"][0], D["corner"]["boss"][1]) for sx in (-1, 1)]
    tops += [(geom.BOD[f]["at"][0], geom.BOD[f]["at"][2]) for f in ("FlipperLeft", "FlipperRight")]
    for cx, cz in tops:
        q = np.hypot(x - cx, z - cz)
        near = (q < 3.4) & (q < rad)
        rad = np.where(near, q, rad)
        ang = np.where(near, np.arctan2(z - cz, x - cx), ang)
    cone = np.abs(np.cos(ang + 0.55)) ** 9 + 0.35 * np.abs(np.cos(ang - 1.0)) ** 14
    turned, cap_cone = np.zeros(x.shape, np.float32), np.zeros(x.shape, np.float32)          # the posts' caps, the same light on each
    for cx, cz, r in geom.TURNED:
        near = (np.hypot(x - cx, z - cz) < r) & (y > 4.2)
        a = np.arctan2(z - cz, x - cx)
        cap_cone = np.where(near, np.abs(np.cos(a + 0.55)) ** 8 + 0.3 * np.abs(np.cos(a - 1.0)) ** 14, cap_cone)
        turned = np.where(near, art.smooth(0.45, 0.75, facing[..., 1]), turned)
    boss = np.zeros(x.shape, np.float32)                         # the corner bosses' turned grooves
    for sx in (-1, 1):
        q = np.hypot(x - sx * D["corner"]["boss"][0], z - D["corner"]["boss"][1])
        boss = np.maximum(boss, np.maximum(art.line(q - 1.72, 0.035, 0.05), art.line(q - 1.05, 0.05, 0.05)))
    rings = art.sample(brush_n, rad * 9.0, np.full(rad.shape, 7.0, np.float32), True)
    mid = (-2.5 - side * 20.0)

    def sheen(rows: list) -> np.ndarray:
        """The broad bands of light a brushed sheet shows across its grain: [offset from the plate's middle, width, gain]."""
        t = (x - mid) * side + (z - 50.0) * 0.32
        return sum(k * np.exp(-((t - o) / b) ** 2) for o, b, k in rows)
    for i, name in enumerate(MATS):
        m = L["mat"][name]
        c = np.array(m["base"], np.float32) * np.ones(shape, np.float32)
        rough = np.full(x.shape, m["rough"], np.float32)
        metal = m["metal"]
        gain = 1.0 + 0.10 * fine + 0.12 * blot
        rough = rough + 0.05 * fine + 0.09 * blot
        if name == "panel":                                          # the aprons' upper plates are brushed too, darker
            at = art.smooth(4.74, 4.78, y) * art.smooth(5.0, 4.94, y) * art.smooth(20.0, 22.0, z)
            c = c + at[..., None] * np.array(L["mat"]["sheet"]["base"], np.float32) * 0.42         # a darker sheet of the same steel
            gain = (1 - at) * gain + at * (1.0 + brushed + sheen(L["sheen"]["upper"]))
            rough = rough + 0.15 * brushed * at
        if name == "sheet":
            gain = (1.0 + sheen(L["sheen"]["lower"])) * (1.0 + 0.8 * brushed)
            rim = art.smooth(0.0, 0.03, y - D["apron"]["y"] - D["apron"]["sheet"] + 0.02) * art.smooth(0.05, 0.03, y - D["apron"]["y"] - D["apron"]["sheet"])
            gain = gain + 0.75 * rim                                 # the raised border catches more light than its field
            rough = rough + 0.15 * brushed
            seams = np.zeros(x.shape, np.float32)
            for sz in L["seams"]:
                seams = np.maximum(seams, art.line(z - sz, 0.055, 0.05))
                gain = gain + 0.5 * art.line(z - sz - 0.13, 0.03, 0.05)
            gain = gain * (1 - 0.8 * seams)
        elif name == "knob":
            flat = art.smooth(0.78, 0.92, facing[..., 1])
            gain = (0.48 + 0.14 * rings + 2.3 * cone * np.clip(rad / 0.5, 0, 1)) * flat + (1 - flat) * 2.6 * mirror
            gain = gain * (1.0 - 0.75 * boss)
            rough = rough + 0.06 * rings
        elif name == "blade":                                        # the flippers' brushed tops
            gain = gain + 0.30 * art.sample(brush_n, z * 30.0, x * 1.5, True) + 1.1 * np.exp(-(((x + 2.5) * side + 10.5 + (z - 43.0) * 0.5) / 1.5) ** 2)
        if "chrome" in m:
            gain = gain * m["chrome"] * mirror if name not in ("dark", "rubber") else gain + m["chrome"] * mirror / c[..., 1]
        if name == "steel":                                          # a thin edge shows its light from any side
            gain = gain + L["chrome"]["edge"] * m["chrome"]
        if name in ("bar", "steel"):                                 # the bumpers' feet lie in the shade of their discs
            gain = gain * np.where(around(("Pop1", "Pop2", "Pop3"), 3.4) & (y < 1.0), 0.45, 1.0)
        if name == "gun":                                            # its upright sides stay near black
            gain = gain * (0.55 + 0.45 * np.clip(facing[..., 1] * 2.0, 0, 1))
        c = c * np.clip(gain, 0.02, 7.0 if name in ("sheet", "panel") else 4.0)[..., None]
        if name in ("steel", "gun"):
            c = c * (1 - 0.9 * turned)[..., None] + (up * L["chrome"]["flat"] * m["chrome"] * (1.0 + 0.10 * fine) * (1 - turned)
                                                     + turned * m["chrome"] * (0.030 + 0.55 * cap_cone))[..., None]
            c = c * dim[..., None]
        if name == "steel":                                          # the plates' bevels: bright up the table, dark toward the player
            lx, lz = -0.30, -0.95
            to = np.clip((facing[..., 0] * lx + facing[..., 2] * lz) / math.hypot(lx, lz), 0, 1)
            least, most = L["brush"]["bevel"]
            slope = (z > 20.0) & (y > D["apron"]["y"] - 0.25) & (y < D["apron"]["y"] + D["apron"]["sheet"] + 0.02) & (turned < 0.01) & (rad > 3.3) & (facing[..., 1] > 0.12)
            slope &= (np.abs(x + 2.5) > 12.6) | (z > 54.0)
            c = np.where(slope[..., None], (least + most * to ** 1.3 * (1.0 + 0.6 * brushed))[..., None] * np.ones(3, np.float32), c)
        k = m.get("wear", 0.0) * wear * (0.35 + 0.65 * np.clip(facing[..., 1] * 1.4, 0, 1))       # the edges that see the light
        c = c + k[..., None] * np.array([0.17, 0.19, 0.20], np.float32)
        rough = rough * (1 - 0.35 * k)
        base += w[..., i:i + 1] * c
        orm[..., 1] += w[..., i] * np.clip(rough, 0.06, 0.95)
        orm[..., 2] += w[..., i] * metal
        if "emit" in m:
            e = np.array(m["emit"], np.float32) * np.ones(shape, np.float32)
            if name == "teal":                                     # a tube of light: deep at its edges, bright in the middle
                sel = w[..., i] > 0.3
                deep = np.zeros(x.shape, np.float32)
                deep[sel] = [edges.find(p)[2] for p in pos[sel]]
                half = deep.copy()                                 # half its strip's own width: the deepest texel near by
                ways = [(s, a) for a in (0, 1) for s in (1, -1)]
                near = [sel & np.roll(sel, s, a) & (np.abs(pos - np.roll(pos, s, a)).max(-1) < 0.2) for s, a in ways]      # its own strip only
                for _ in range(30):
                    for (s, a), ok in zip(ways, near):
                        half = np.where(ok, np.maximum(half, np.roll(half, s, a)), half)
                t = np.clip(deep[sel] / np.maximum(half[sel], 0.03), 0.0, 1.0)
                pops = around(("Pop1", "Pop2", "Pop3"), 3.3)[sel] & (y[sel] > 3.9)          # small windows glow evenly
                t = np.where(pops, np.minimum(t * 1.5, 0.80), t)
                t = np.where(half[sel] < 0.055, np.minimum(t, 0.45), t)          # a strip's own low sides stay deep
                print("PINBALL_TEAL half widths, cm", np.round(np.percentile(half[sel], [2, 10, 25, 50, 75, 90, 98]), 3), "texels per cm",
                      round(1.0 / float(np.median(np.linalg.norm(pos - np.roll(pos, 1, 1), axis=-1)[near[2]])), 1), flush=True)
                stops = np.array(L["tube"], np.float32)
                e[sel] = np.stack([np.interp(t, stops[:, 0], stops[:, 1 + k]) for k in range(3)], -1)
            elif name == "foot":
                z0, z1, least = L["foot_fade"]
                e = e * (1.0 - (1.0 - least) * art.smooth(z0, z1, z))[..., None]
            emit += w[..., i:i + 1] * np.where(drops, np.where((y > 2.95) & (z < -1.7), 1.5, 1.0), 1.0)[..., None] * e
    # the lenses: a dark glass dome with a bright rim and a ring of facets, dark when off
    for name, row in geom.INS.items():
        q = np.hypot(x - row["at"][0], z - row["at"][2])
        on = (q < 2.6) & (w[..., 9:12].sum(-1) > 0.5)
        a = np.arctan2(z - row["at"][2], x - row["at"][0])
        cell = 0.80 + 0.35 * (np.cos(a * 12) * np.cos(q * 9.0) > 0) + 0.25 * np.exp(-(q / 0.5) ** 2)
        base = np.where(on[..., None], base * cell[..., None], base)
        size = next(v for k, v in D["lens"].items() if name.startswith(k))
        size = size if isinstance(size, float) else size[0] * 0.38
        core = np.exp(-(q / (0.5 * size)) ** 2)
        hue = np.array(L["lens_core"][next(k for k in L["lens_core"] if name[6:].startswith(k))], np.float32)
        emit = np.where(on[..., None], emit + core[..., None] * hue, emit)
        inner, outer = (np.array(c, np.float32) for c in L["lens_rim"][next(k for k in L["lens_rim"] if name[6:].startswith(k))])
        ring = (q < 2.9) & (w[..., MATS.index("rim")] > 0.5)
        t = art.smooth(size * (1 - D["lens"]["rim"]), size * 1.02, q)[..., None] if "Orbit" not in name else np.zeros((*q.shape, 1), np.float32)
        if "Orbit" in name and ring.any():
            sel = np.nonzero(ring)
            t[sel] = art.smooth(D["lens"]["rim"] * 1.0, 0.0, art.signed(geom.arrow(name), x[sel], z[sel]))[..., None]
        emit = np.where(ring[..., None], inner * (1 - t) + outer * t, emit)
    shade = np.clip(L["ao"][0] + (1 - L["ao"][0]) * np.power(np.clip(ao, 0, 1), L["ao"][1]), 0, 1)
    fall = maps["sun"].astype(np.float32) / max(float(np.percentile(maps["sun"].astype(np.float32), 98)), 1e-4)
    facing_sun = np.clip(facing @ (np.array([L["sun"][0], 1.0, L["sun"][1]], np.float32) / math.hypot(1.0, *L["sun"][:2])), 0.0, 1.0)
    cast = np.where(facing_sun > 0.3, np.clip(fall / np.maximum(facing_sun, 0.3), 0, 1), 1.0)        # another part's shadow, not its own back
    cast = np.where(under, 1.0, cast)
    shade = shade * (L["sun_dark"][1] + (1 - L["sun_dark"][1]) * cast)
    bright = sum(w[..., MATS.index(m)] for m in ("bar", "steel", "knob"))         # polished metal keeps its lights in the shade
    shade = shade * (1 - bright) + np.sqrt(shade) * bright
    base *= (shade * np.where(under, L["step"], 1.0))[..., None]
    base, light = plain_steel(x, y, z, facing, w, 0.5 * brushed, np.clip(ao, 0, 1), base, light, orm)
    lights = w[..., MATS.index("teal")] + w[..., MATS.index("rim")] + w[..., MATS.index("foot")]
    emit += L["self_lit"] * base * (1 - lights)[..., None]
    base *= L["lit_base"]
    teal = np.array(L["mat"]["teal"]["emit"], np.float32)
    emit += (base + L["spill_floor"]) * (light * lit)[..., None] * teal / teal.max() * L["spill"] * (1 - lights)[..., None]
    orm[..., 0] = np.clip(ao, 0, 1)
    return {"base": srgb(base), "orm": orm, "emit": srgb(emit / L["emit_scale"])}


def plain_steel(x, y, z, n, w, brushed, ao, base, light, orm) -> tuple:
    """The target bank, the plunger and the low lane wall, small parts whose measured shine breaks up: each side gets the
    sheet's own shade."""
    s, d, p = L["plain_steel"], D["drop"], D["plunger"]
    metal = w[..., MATS.index("gun")] + w[..., MATS.index("steel")] + w[..., MATS.index("blade")]
    bank = (np.abs(x + 2.5) < 7.75) & (z > -3.1) & (z < -0.9)
    up, toward = n[..., 1], n[..., 2]

    def put(on, tone, hue=(1.0, 1.0, 1.0)) -> None:
        base[on] = (np.broadcast_to(tone, x.shape)[on])[..., None] * np.array(hue, np.float32)
        light[on] = 0.0
        orm[on, 1] = np.maximum(orm[on, 1], s["rough"])              # no coloured glints from the room in parts this thin
    # the targets: the frame's face, its lit bevels, the head's sloping top, and the slot's back wall in the top's own steel
    on = bank & (y > 0.1) & (metal > 0.5)
    low, mid, high = s["face"]
    face = low + (mid - low) * art.smooth(0.6, 3.3, y) + (high - mid) * art.smooth(3.45, 3.6, y)
    edge = np.maximum(art.smooth(0.25, 0.70, up), 0.6 * art.smooth(0.30, 0.65, np.abs(n[..., 0])))
    tone = np.where(toward > 0.25, face + (s["bevel"] - face) * edge, np.where(up > 0.2, s["bevel"], s["side"]))
    top = (up > 0.7) & (toward < -0.35) & (np.abs(n[..., 0]) < 0.3) & (y > d["head_slot"][3])
    tone = np.where(top, s["top"] * (1.0 + brushed), tone)
    back = (toward > 0.6) & (y > d["head_slot"][3] - 0.02) & (z < -2.0)
    tone = np.where(back, s["top"], tone)
    put(on, tone * (0.75 + 0.25 * ao))
    put(on & (toward > 0.25), (tone * (0.75 + 0.25 * ao)), s["face_hue"])
    put(bank & (y > 0.1) & (w[..., MATS.index("dark")] > 0.5), s["side"] * 0.5)
    put(bank & (y < 0.1) & (metal > 0.5), np.where(up > 0.5, s["tray"], 0.6 * s["tray"]))
    # the plunger: a bright bevelled block over a dark underside, and a clean round spring
    bx, bz, _, hd, high, _ = p["block"]
    stop = (x > 31.0) & (x < 35.7) & (z > 59.2)
    left, right, near, far = s["block_bevels"]
    turn = np.where(np.abs(n[..., 0]) > np.abs(toward), np.where(n[..., 0] < 0, left, right), np.where(toward > 0, near, far))
    put(stop & (y > high - 0.5) & (z < bz + hd + 0.05) & (metal > 0.5), np.where(up > 0.93, s["block"] * (1.0 + 0.5 * brushed) * (0.80 + 0.20 * art.smooth(-1.6, 0.6, (x - bx) - 0.8 * (z - bz))), turn))
    put(stop & (y < high + 0.05) & (w[..., MATS.index("rubber")] > 0.5),
        s["side"] * 0.6 + np.where(z < bz - hd, s["tip"] * art.smooth(0.75, 1.0, up), 0.0))
    shine = np.exp(-((x - geom.BOD["ShooterStop"]["at"][0] + 0.05) / s["coil"][1]) ** 2)
    put(stop & (z > bz + hd + 0.02) & (w[..., MATS.index("steel")] > 0.5), (s["coil"][2] + s["coil"][0] * shine) * np.clip(up, 0, 1) ** 1.5 + 0.004)
    # the low lane wall: a line of light along the crown of each bar, and its two posts
    lw, wall = D["lane_wall"], geom.BOD["ShooterWall"]
    off, end = np.abs(x - wall["at"][0]), np.abs(np.abs(z - wall["at"][2]) - wall["box"][0] / 2)
    here = (off < 0.65) & (end > -1.0) & (np.abs(z - wall["at"][2]) < wall["box"][0] / 2 + 0.6) & (y < lw["post"][1] + 0.05)
    low, line = s["lane_bar"]
    crown = off - (wall["box"][2] / 2 + lw["bar_out"] + lw["bar_gap"] / 2) / 2
    put(here & (y > lw["bar_y"][0] - 0.05) & (w[..., MATS.index("bar")] > 0.4),
        low + (line - low) * np.exp(-(crown / 0.13) ** 2) * np.clip(up, 0, 1), s["lane_hue"])
    put(here & (end < 0.62) & (w[..., MATS.index("steel")] > 0.4),
        low + (line - low) * np.maximum(0.7 * art.smooth(0.3, 0.9, up), 0.6 * np.exp(-((n[..., 0] + 0.35) / 0.25) ** 2)), s["lane_hue"])
    # the flippers' rounded rims, two texels wide: one even fall of light, whichever way they lie in the atlas
    for name in ("FlipperLeft", "FlipperRight"):
        f = geom.BOD[name]
        a, e = f["at"], geom.yaw_frame(f["at"], f["yaw"])((f["box"][0], 0, 0))
        dx, dz = e[0] - a[0], e[2] - a[2]
        t = np.clip(((x - a[0]) * dx + (z - a[2]) * dz) / (dx * dx + dz * dz), 0, 1)
        r = f["box"][2] / 2 + (f["tip_r"] - f["box"][2] / 2) * t + D["flipper"]["cover_out"] + 0.1
        here = np.hypot(x - a[0] - t * dx, z - a[2] - t * dz) < r
        low, line, high = s["flipper_rim"]
        put(here & (y > 4.0) & (w[..., MATS.index("bar")] > 0.3),
            low + (line - low) * art.smooth(0.15, 0.55, up) + (high - line) * art.smooth(0.75, 0.98, up))
        sides = w[..., MATS.index("gun")] + w[..., MATS.index("dark")] + w[..., MATS.index("rubber")]
        light[here & (sides > 0.3) & (y > 0.2)] = 0.0                 # their black sides see none of the strips
    return base, light


def paint_board(maps: dict, res: tuple, lit: float, plate: Path) -> dict:
    got = art.board(plate, res[0])
    pic, band = linear(got["art"]).astype(np.float32), got["band"]
    h, w = pic.shape[:2]
    mh, mw = maps["ao"].shape
    jj, ii = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")

    def up(a):
        return art.sample(soften(a, 1.2), (ii + 0.5) * mw / w - 0.5, (jj + 0.5) * mh / h - 0.5)
    ao, light = np.clip(up(maps["ao"]), 0, 1), np.clip(up(maps["light"]), 0, None)
    sun = np.clip(up(maps["sun"]) / max(float(np.percentile(maps["sun"].astype(np.float32), 90)), 1e-4), 0, 1)
    shade = (L["ao"][0] + (1 - L["ao"][0]) * np.power(ao, L["ao"][1])) * (L["sun_dark"][0] + (1 - L["sun_dark"][0]) * sun)
    x, z = (ii / w * 2 - 1) * geom.HX, (jj / h * 2 - 1) * geom.HZ
    for gx, gz, bx, bz, gain in L["gloss"]:
        pic = pic + (gain * np.exp(-((x - gx) / bx) ** 2 - ((z - gz) / bz) ** 2))[..., None] * np.array([0.8, 0.95, 1.0], np.float32)
    base = pic * L["board_base"] * shade[..., None]
    teal = np.array(L["mat"]["teal"]["emit"], np.float32)
    emit = pic * L["board_glow"] * shade[..., None]
    emit += (L["halo"][0] + 0.5 * pic) * np.power(light * lit, L["halo"][1])[..., None] * teal / teal.max() * L["spill"]
    line = art.foot_line(x, z, *L["foot_line"])[..., None]
    emit = emit * (1.0 - line) + line * np.array(L["mat"]["foot"]["emit"], np.float32)
    orm = np.zeros((h, w, 3), np.float32)
    n = art.sample(art.noise(1024, 41, 1.6), ii * 0.9, jj * 0.9, True)
    orm[..., 0] = ao
    orm[..., 1] = np.clip((L["board_rough"][0] + 0.03 * n) * (1 - band) + (L["board_rough"][1] + 0.03 * n) * band, 0.05, 0.9)
    orm[..., 2] = L["board_metal"]
    return {"base": srgb(base), "orm": orm, "emit": srgb(emit / L["emit_scale"])}


def final(name: str, tex: dict, out: Path) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]

    def image(key: str, data: bool):
        path = out / f"{name}_{key}.jpg"
        a = tex[key]
        if name == "field" and key != "emit":        # the parts' own light carries their look: the rest at half its size
            a = (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
        art.save(a, path)
        im = bpy.data.images.load(str(path))
        im.colorspace_settings.name = "Non-Color" if data else "sRGB"
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = im
        return t
    b, o, e = image("base", False), image("orm", True), image("emit", False)
    nt.links.new(b.outputs["Color"], p.inputs["Base Color"])
    s = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(o.outputs["Color"], s.inputs["Color"])
    nt.links.new(s.outputs["Green"], p.inputs["Roughness"])
    nt.links.new(s.outputs["Blue"], p.inputs["Metallic"])
    nt.links.new(e.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = L["emit_scale"]
    return m


def run(build, obs: dict, out: Path, a: dict) -> None:
    kind = device()
    every, names = joined(obs)
    unwrap(every)
    fixed = part_of(every, lambda i: not moves(names[i]), "bake_fixed")
    movers = part_of(every, lambda i: moves(names[i]), "bake_movers")
    board = obs["Board"]
    res = int(a["res"])
    bres = tuple(L["board_px"])
    if a.get("maps"):
        parts_maps, board_maps = ({k: v for k, v in np.load(Path(a["maps"]) / f"{t}_maps.npz").items()} for t in ("parts", "board"))
    else:
        for o in bpy.context.scene.objects:
            if o.type == "MESH":
                o.hide_render = o not in (fixed, movers, board)
        gone = [o for o in bpy.context.scene.objects if o.type == "MESH" and o not in (fixed, movers, board)]
        w = bpy.data.worlds.new("dark")
        w.node_tree.nodes["Background"].inputs[1].default_value = 0.0
        bpy.context.scene.world = w
        n = int(a["samples"])
        modes = {"pos": 4, **{f"mask{k}": 8 for k in range(MASKS)}, "wear": 16, "nrm": 24, "ao": n * 2, "sun": n,
                 "light": n * 4}
        hidden = {fixed: [*gone, movers], movers: gone, board: [*gone, movers]}
        parts_maps = measure([fixed, movers], (res, res), modes, hidden, out, "parts")
        board_maps = measure([board], (bres[0] // 2, bres[1] // 2), {"ao": n * 3, "sun": n * 3, "light": n * 4}, hidden, out, "board")
    lit = L["light"]
    m_parts = final("field", paint_parts(parts_maps, lit, teal_edges(every)), out)
    m_board = final("board", paint_board(board_maps, bres, lit, Path(a["raw"]) / L["floor"]), out)
    heal_slivers(every)
    # the parts back at their nodes, with the atlas
    for i, n in enumerate(names):
        o = part_of(every, lambda k, i=i: k == i, "x")
        me = o.data
        bpy.data.objects.remove(o)
        me.transform(obs[n].matrix_world.inverted())
        me.materials.clear()
        me.materials.append(m_parts)
        me.polygons.foreach_set("material_index", [0] * len(me.polygons))
        me.attributes.remove(me.attributes["node"])
        me.name = n
        obs[n].data = me
    me = board.data
    me.materials.clear()
    me.materials.append(m_board)
    me.polygons.foreach_set("material_index", [0] * len(me.polygons))
    for o in (every, fixed, movers):
        bpy.data.objects.remove(o)
    build.join_board(obs)
    rep = build.measure(obs)
    rep["device"] = kind
    build.export([o for o in bpy.context.scene.objects], out / "pinball_table.glb")
    rep["bytes"] = (out / "pinball_table.glb").stat().st_size
    (out / "build.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "field.blend"))
    print("PINBALL_FIELD " + json.dumps({"triangles": rep["triangles"], "nodes": len(rep["nodes"]), "device": kind,
          "problems": rep["problems"], "mb": round(rep["bytes"] / 1e6, 2)}), flush=True)
