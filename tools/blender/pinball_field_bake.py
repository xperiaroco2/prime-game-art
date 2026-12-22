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
from mathutils import kdtree


import pinball_field_art as art
import pinball_field_geom as geom

D = geom.D
L = D["look"]
MATS = ("dark", "panel", "sheet", "steel", "knob", "groove", "rubber", "teal", "bar", "lens_teal", "lens_amber", "lens_rose")
LIT = {"teal": 1.0}          # the strips' light in the bake, relative
P0, PS = -80.0, 160.0                      # a place in cm as (p - P0) / PS, 0..1
MOVERS = ("Flipper", "Drop", "Spinner")


def moves(name: str) -> bool:
    return name.startswith(MOVERS) and name in geom.BOD


# --- one mesh of all the parts, unwrapped together --------------------------------------------------------------------
def joined(obs: dict) -> tuple:
    """(object, names): every part but the floor and the glass, in the table's frame; the face attribute `node` holds
    the part's index in names."""
    names = [n for n in obs if n not in ("Board", "Glass")]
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
    bpy.ops.uv.pack_islands(shape_method="AABB", rotate=True, margin_method="ADD", margin=L["margin"] / 2)
    bpy.ops.object.mode_set(mode="OBJECT")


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
    if mode == "light":
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (0.35, 0.35, 0.35, 1)
        p.inputs["Roughness"].default_value = 0.8
        if short in LIT:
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


def measure(parts: list, res: tuple, modes: dict, hidden: dict, out: Path, tag: str) -> dict:
    """Bakes each mode of `modes` {mode: samples} of the parts [(object, uv image shared)] into one float map each;
    hidden[object] are the objects no ray meets while it bakes. Saves <tag>_maps.npz and returns the maps, top row first."""
    sc = bpy.context.scene
    got = {}
    everything = list(hidden)            # the glass and the unjoined parts keep their materials
    for o in sc.objects:
        o.select_set(False)
    for mode, samples in modes.items():
        img = bpy.data.images.new(f"{tag}_{mode}", *res, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        for m in {m for o in everything for m in o.data.materials if m}:
            nodes_for(m, mode, m.name.removeprefix("field_"))
            t = m.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = img
            m.node_tree.nodes.active = t
        sc.cycles.samples = samples
        sc.render.bake.margin = 8
        sc.render.bake.use_pass_direct = sc.render.bake.use_pass_indirect = True
        sc.render.bake.use_pass_color = False
        for i, ob in enumerate(parts):
            for o in everything:
                o.hide_render = o in hidden[ob] and o != ob
                o.select_set(o == ob)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.bake(type="DIFFUSE" if mode == "light" else "EMIT", use_clear=i == 0, margin=8)
        a = np.empty(res[0] * res[1] * 4, np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(res[1], res[0], 4)[::-1, :, :3]
        got[mode] = (a if mode == "pos" or mode.startswith("mask") else a[..., 0]).astype(np.float16 if mode != "pos" else np.float32)
        bpy.data.images.remove(img)
        print("PINBALL_BAKE", tag, mode, flush=True)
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
    """Points along every edge where a light strip meets another material: how deep in its strip a texel lies."""
    me = ob.data
    is_teal = [m.name == "field_teal" for m in me.materials]
    seen = {}
    for p in me.polygons:
        for k in p.edge_keys:
            seen.setdefault(k, set()).add(is_teal[p.material_index])
    ends = [k for k, v in seen.items() if len(v) == 2]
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


def paint_parts(maps: dict, lit: float, edges: kdtree.KDTree) -> dict:
    pos = maps["pos"] * PS + P0
    x, y, z = pos[..., 0], pos[..., 2], -pos[..., 1]            # the table's frame, cm
    ao, wear = maps["ao"].astype(np.float32), np.clip(maps["wear"].astype(np.float32), 0, 1)
    light = maps["light"].astype(np.float32)
    w = np.concatenate([maps[f"mask{k}"] for k in range(4)], -1).astype(np.float32)
    total = np.maximum(w.sum(-1, keepdims=True), 1e-4)
    w /= total
    fine = art.sample(art.noise(1024, 31, 0.8), x * 17.0 + y * 9.0, z * 17.0 + y * 13.0, True)
    blot = art.sample(art.noise(1024, 32, 2.2), x * 6.0 + y * 5.0, z * 6.0 + y * 7.0, True)
    brush_n = art.noise(1024, 33, 0.7)
    s = 1.0 / math.sqrt(2)
    side = np.where(x < -2.5, 1.0, -1.0)                         # the aprons are brushed along their inlanes
    u, v = (x * side + z) * s, (z - x * side) * s
    brushed = art.sample(brush_n, u * 1.0, v * 34.0, True)
    shape = (*x.shape, 3)
    base, orm, emit = np.zeros(shape, np.float32), np.zeros(shape, np.float32), np.zeros(shape, np.float32)
    # a turned cap's cone of light: which way round its own middle a texel lies
    ang, rad = np.zeros(x.shape, np.float32), np.full(x.shape, 9.0, np.float32)
    tops = [(geom.BOD[f"Pop{i}"]["at"][0], geom.BOD[f"Pop{i}"]["at"][2]) for i in (1, 2, 3)]
    tops += [(sx * D["corner"]["boss"][0], D["corner"]["boss"][1]) for sx in (-1, 1)]
    for cx, cz in tops:
        q = np.hypot(x - cx, z - cz)
        near = (q < 3.4) & (q < rad)
        rad = np.where(near, q, rad)
        ang = np.where(near, np.arctan2(z - cz, x - cx), ang)
    cone = np.abs(np.cos(ang - 0.7)) ** 5
    rings = art.sample(brush_n, rad * 40.0, ang * 1.5 + 7.0, True)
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
            gain = gain + at * (0.30 * brushed + sheen(L["sheen"]["upper"]) - 0.0)
            rough = rough + 0.05 * brushed * at
        elif name == "bar":                                          # a polished round bar: dark flanks, a bright line on its crest
            t = (y - D["rail"]["bar_y"][0]) / (D["rail"]["bar_y"][1] - D["rail"]["bar_y"][0])
            gain = gain * (0.20 + 0.45 * art.smooth(0.15, 0.55, t) + 1.35 * art.smooth(0.66, 0.97, t))
        if name == "sheet":
            gain = gain + sheen(L["sheen"]["lower"])
            gain = gain + 0.24 * brushed
            rough = rough + 0.06 * brushed
            seams = np.zeros(x.shape, np.float32)
            for sz in L["seams"]:
                seams = np.maximum(seams, art.line(z - sz, 0.055, 0.05))
                gain = gain + 0.5 * art.line(z - sz - 0.13, 0.03, 0.05)
            gain = gain * (1 - 0.8 * seams)
        elif name == "knob":
            gain = gain + 0.22 * rings - 0.42 + 1.15 * cone * np.clip(rad / 0.5, 0, 1)
            rough = rough + 0.06 * rings
        elif name == "steel":
            gain = gain + 0.10 * art.sample(brush_n, (x + z) * 3.0, y * 40.0, True)
        c = c * np.clip(gain, 0.05, 4.0)[..., None]
        k = m.get("wear", 0.0) * wear
        c = c + k[..., None] * np.array([0.17, 0.19, 0.20], np.float32)
        rough = rough * (1 - 0.35 * k)
        base += w[..., i:i + 1] * c
        orm[..., 1] += w[..., i] * np.clip(rough, 0.06, 0.95)
        orm[..., 2] += w[..., i] * metal
        if "emit" in m:
            e = np.array(m["emit"], np.float32) * np.ones(shape, np.float32)
            if name == "teal":                                     # a tube of light: deep at its edges, bright in the middle
                sel = w[..., i] > 0.3
                deep = np.array([edges.find(p)[2] for p in pos[sel]], np.float32)
                core = art.smooth(0.0, L["tube"], deep)[..., None]
                e[sel] = np.array(L["tube_edge"], np.float32) * (1 - core) + e[sel] * core
                foot = (y < 0.6) & ~((np.abs(z + 30.0) < 1.6) & (x * side < -20.0))       # the walls' foot lights are faint
                e = e * np.where(foot, L["foot_light"], 1.0)[..., None]
            emit += w[..., i:i + 1] * e
    # the lenses: a dark glass dome with a bright rim and a ring of facets, dark when off
    for name, row in geom.INS.items():
        q = np.hypot(x - row["at"][0], z - row["at"][2])
        on = (q < 2.4) & (w[..., 9:].sum(-1) > 0.5)
        a = np.arctan2(z - row["at"][2], x - row["at"][0])
        cell = 0.80 + 0.35 * (np.cos(a * 12) * np.cos(q * 9.0) > 0) + 0.25 * np.exp(-(q / 0.5) ** 2)
        base = np.where(on[..., None], base * cell[..., None], base)
        size = next(v for k, v in D["lens"].items() if name.startswith(k))
        size = size if isinstance(size, float) else size[0] * 0.38
        core = np.exp(-(q / (0.5 * size)) ** 2)
        hue = np.array(L["lens_core"][next(k for k in L["lens_core"] if name[6:].startswith(k))], np.float32)       # a bright heart: lit, it tips the glow into bloom
        emit = np.where(on[..., None], emit + core[..., None] * hue, emit)
    shade = np.clip(L["ao"][0] + (1 - L["ao"][0]) * np.power(np.clip(ao, 0, 1), L["ao"][1]), 0, 1)
    base *= shade[..., None]
    teal = np.array(L["mat"]["teal"]["emit"], np.float32)
    emit += (base + 0.02) * (light * lit)[..., None] * teal / teal.max() * L["spill"] * (1 - w[..., 7:8])
    orm[..., 0] = np.clip(ao, 0, 1)
    return {"base": srgb(base), "orm": orm, "emit": srgb(emit / L["emit_scale"])}


def paint_board(maps: dict, res: tuple, lit: float) -> dict:
    earth = Path(L["earth_dir"])
    got = art.board(earth, res[0])
    pic, band = linear(got["art"]).astype(np.float32), got["band"]
    h, w = pic.shape[:2]
    mh, mw = maps["ao"].shape
    jj, ii = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")

    def up(a):
        return art.sample(soften(a, 1.2), (ii + 0.5) * mw / w - 0.5, (jj + 0.5) * mh / h - 0.5)
    ao, light = np.clip(up(maps["ao"]), 0, 1), np.clip(up(maps["light"]), 0, None)
    shade = L["ao"][0] + (1 - L["ao"][0]) * np.power(ao, L["ao"][1])
    base = pic * (L["board_base"][0] * (1 - band) + L["board_base"][1] * band)[..., None] * shade[..., None]
    teal = np.array(L["mat"]["teal"]["emit"], np.float32)
    emit = pic * (L["board_glow"] * (1 - band) + 0.0 * band)[..., None] * (0.5 + 0.5 * shade)[..., None]
    chart = np.clip(pic[..., 1] - 0.08, 0, 1) * band                          # the band's own teal lines glow a little
    emit += chart[..., None] * pic * 0.8
    emit += (0.035 + 0.6 * pic) * (light * lit)[..., None] * teal / teal.max() * L["spill"]
    orm = np.zeros((h, w, 3), np.float32)
    n = art.sample(art.noise(1024, 41, 1.6), ii * 0.9, jj * 0.9, True)
    orm[..., 0] = ao
    orm[..., 1] = np.clip((L["board_rough"][0] + 0.03 * n) * (1 - band) + (L["board_rough"][1] + 0.03 * n) * band, 0.05, 0.9)
    orm[..., 2] = 0.0
    return {"base": srgb(base), "orm": orm, "emit": srgb(emit / L["emit_scale"])}


def final(name: str, tex: dict, out: Path) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]

    def image(key: str, data: bool):
        path = out / f"{name}_{key}.jpg"
        art.save(tex[key], path)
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
    rep = {}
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
        modes = {"pos": 4, **{f"mask{k}": 8 for k in range(4)}, "wear": 16, "ao": n, "light": n * 4}
        hidden = {fixed: [*gone, movers], movers: gone, board: [*gone, movers]}
        parts_maps = measure([fixed, movers], (res, res), modes, hidden, out, "parts")
        board_maps = measure([board], (bres[0] // 2, bres[1] // 2), {"ao": n, "light": n * 4}, hidden, out, "board")
    lit = L["light"]
    m_parts = final("field", paint_parts(parts_maps, lit, teal_edges(every)), out)
    m_board = final("board", paint_board(board_maps, bres, lit), out)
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
