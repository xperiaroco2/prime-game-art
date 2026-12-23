"""The lobby pinball's new playfield (art #412) from code in headless Blender: the shapes of pinball_field_geom.py as one
mesh per node of the game's table scene, named and placed as the node, plus the drawn-only Playfield.

  blender -b --factory-startup --python-exit-code 1 --python tools/blender/pinball_field_build.py -- --out <dir>
      [--mode grey|bake] [--cabinet <pinball.glb>] [--raw <the raw root> --res 3072 --samples 48 [--maps <an earlier out>]]

grey (Gate 2's shape): plain materials, pinball_table_grey.glb, field_grey.blend, build.json (triangles and bounds per
node, the checks) and, with --cabinet, three renders in the approved cabinet: seat.png (its CloseUp marker, fov 50),
bystander.png (a 1.6 m eye 2 m away) and top.png (straight down, orthographic, the field alone).

bake (Gate 3's look, pinball_field_bake.py): the measured maps (--maps: an earlier bake's), both texture sets,
pinball_table.glb, field.blend, build.json; --raw is where [look] floor lies.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon

sys.path.insert(0, str(Path(__file__).parent))
import pinball_field_geom as geom  # noqa: E402  (beside this file)

D = geom.D
CM = 0.01
G2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # Godot (x, y, z) -> Blender (x, -z, y)
B2G = G2B.inverted()
GREY = {   # the grey shape's plain materials: base (linear), metallic, roughness, emission
    "dark": ((0.10, 0.12, 0.13), 0.1, 0.55, 0.0), "panel": ((0.14, 0.17, 0.18), 0.1, 0.55, 0.0),
    "sheet": ((0.33, 0.35, 0.36), 0.3, 0.45, 0.0), "steel": ((0.48, 0.50, 0.52), 0.4, 0.40, 0.0),
    "knob": ((0.55, 0.57, 0.59), 0.4, 0.35, 0.0), "groove": ((0.03, 0.035, 0.04), 0.0, 0.7, 0.0),
    "rubber": ((0.04, 0.04, 0.045), 0.0, 0.8, 0.0), "teal": ((0.05, 0.62, 0.72), 0.0, 0.4, 0.5),
    "bar": ((0.60, 0.62, 0.64), 0.6, 0.25, 0.0), "lens_teal": ((0.03, 0.42, 0.52), 0.0, 0.25, 0.15),
    "lens_amber": ((0.62, 0.33, 0.08), 0.0, 0.25, 0.15), "lens_rose": ((0.62, 0.16, 0.2), 0.0, 0.25, 0.15),
    "gun": ((0.20, 0.21, 0.22), 0.4, 0.40, 0.0), "blade": ((0.45, 0.46, 0.47), 0.4, 0.40, 0.0),
    "rim": ((0.02, 0.20, 0.26), 0.0, 0.25, 0.10), "foot": ((0.03, 0.25, 0.40), 0.0, 0.4, 0.2),
    "board": ((0.22, 0.24, 0.25), 0.0, 0.6, 0.0), "board_side": ((0.05, 0.05, 0.05), 0.0, 0.8, 0.0),
}


def argv() -> dict:
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"mode": "grey", "cabinet": "", "samples": "48", "res": "2048"}
    for i in range(0, len(a) - 1, 2):
        out[a[i].lstrip("-")] = a[i + 1]
    return out


def material(name: str) -> bpy.types.Material:
    m = bpy.data.materials.get("field_" + name)
    if m:
        return m
    rgb, metal, rough, emit = GREY[name]
    m = bpy.data.materials.new("field_" + name)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if emit:
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*rgb, 1)
    return m


def node_matrix(name: str) -> Matrix:
    """The node's place in the table's frame (Godot axes, metres), as the game's scene has it."""
    row = geom.BOD.get(name) or geom.INS.get(name)
    if row is None:
        return Matrix.Identity(4)
    m = Matrix.Rotation(math.radians(row.get("yaw", 0.0)), 4, "Y")
    m.translation = Vector(row["at"]) * CM
    return m


def round_bars(me) -> None:
    """A rail's tube has few sides: its corners along the tube shade as one round."""
    mats = [m.name for m in me.materials]
    met = {}
    for p in me.polygons:
        for k in p.edge_keys:
            met.setdefault(k, []).append((mats[p.material_index], p.normal.copy()))
    sharp = me.attributes.get("sharp_edge")
    if sharp is None:
        return
    for e in me.edges:
        v = met.get(tuple(sorted(e.vertices)), [])
        if len(v) == 2 and all(m == "field_bar" for m, _ in v) and v[0][1].dot(v[1][1]) > 0.17:
            sharp.data[e.index].value = False


def solids_to_mesh(name: str, solids: list, place: Matrix) -> bpy.types.Mesh:
    """All solids (table frame, cm) in one mesh in the node's own frame (Blender axes), their faces turned outward."""
    bm = bmesh.new()
    mats: list[str] = []
    for verts, faces, names in solids:
        vs = [bm.verts.new(Vector(v) * CM) for v in verts]
        made = []
        for f, mn in zip(faces, names):
            if mn not in mats:
                mats.append(mn)
            try:
                face = bm.faces.new([vs[i] for i in f])
            except ValueError:      # the same face twice (a degenerate step)
                continue
            face.material_index = mats.index(mn)
            face.smooth = True
            made.append(face)
        bmesh.ops.remove_doubles(bm, verts=[v for v in vs if v.is_valid], dist=1e-6)
        made = [f for f in made if f.is_valid]
        bmesh.ops.recalc_face_normals(bm, faces=made)
        # an open shell (a bowl, a rail without its underside) is seen from above: its faces must sum to up
        if sum(f.normal.y * f.calc_area() for f in made) < -1e-9:
            bmesh.ops.reverse_faces(bm, faces=made)
    bm.transform(G2B @ place.inverted())
    bm.normal_update()
    for face in [f for f in bm.faces if len(f.verts) > 4]:       # concave tops too
        vs, mi, n = list(face.verts), face.material_index, face.normal.copy()
        bm.faces.remove(face)
        for t in tessellate_polygon([[v.co for v in vs]]):
            tri = bm.faces.new([vs[i] for i in t])
            tri.material_index, tri.smooth = mi, True
            tri.normal_update()
            if tri.normal.dot(n) < 0:
                tri.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for mn in mats:
        me.materials.append(material(mn))
    me.set_sharp_from_angle(angle=math.radians(41))
    round_bars(me)
    return me


def board_mesh() -> bpy.types.Mesh:
    """The field's board: its top at y 0 with the holes cut out, UVs over the whole field (u right, v up the table)."""
    pts, edges = [], []

    def ring(o):
        k = len(pts)
        pts.extend(o)
        edges.extend((k + i, k + (i + 1) % len(o)) for i in range(len(o)))
    hx, hz, t = geom.HX, geom.HZ, D["field"]["thick"]
    ring([(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)])
    holes = geom.board_holes()
    for h in holes:
        ring(h)
    out = delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 1, 1e-5)
    co, tris = out[0], out[2]

    def inside(p, poly):
        c = False
        for a, b in zip(poly, poly[1:] + poly[:1]):
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
                c = not c
        return c
    verts = [(p.x, 0.0, p.y) for p in co]
    faces, mats = [], []
    for tri in tris:
        c = sum((co[i] for i in tri), Vector((0, 0))) / len(tri)
        if not any(inside(c, h) for h in holes):
            faces.append(tuple(tri))
            mats.append("board")
    k = len(verts)
    q = [(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)]
    verts += [(x, y, z) for y in (0.0, -t) for x, z in q]
    faces += [(k + i, k + (i + 1) % 4, k + 4 + (i + 1) % 4, k + 4 + i) for i in range(4)]
    mats += ["board_side"] * 4
    bm = bmesh.new()
    vs = [bm.verts.new(Vector(v) * CM) for v in verts]
    uvl = bm.loops.layers.uv.new("UVMap")
    for f, mn in zip(faces, mats):
        face = bm.faces.new([vs[i] for i in f])
        face.normal_update()
        want = Vector((0, 1, 0)) if mn == "board" else face.calc_center_median() * Vector((1, 0, 1))
        if face.normal.dot(want) < 0:
            face.normal_flip()
        face.material_index = 0 if mn == "board" else 1
        for lp in face.loops:
            p = lp.vert.co / CM
            lp[uvl].uv = ((p.x + hx) / (2 * hx), (hz - p.z) / (2 * hz))
    bm.transform(G2B)
    me = bpy.data.meshes.new("board")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material("board"))
    me.materials.append(material("board_side"))
    return me


def build() -> dict:
    """{node name: object}, each at its node's place."""
    obs = {}
    for name, shape in geom.nodes().items():
        place = node_matrix(name)
        ob = bpy.data.objects.new(name, solids_to_mesh(name, shape.solids, place))
        ob.matrix_world = G2B @ place @ B2G
        bpy.context.scene.collection.objects.link(ob)
        obs[name] = ob
    obs["Board"] = bpy.data.objects.new("Board", board_mesh())
    bpy.context.scene.collection.objects.link(obs["Board"])
    for name, row in D["markers"].items():
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = 0.02
        e.matrix_world = G2B @ Matrix.Translation(Vector(row["at"]) * CM) @ B2G
        bpy.context.scene.collection.objects.link(e)
    bpy.context.view_layer.update()
    return obs


def join_board(obs: dict) -> None:
    """The board under the fixed parts: the node Playfield."""
    pf, bo = obs["Playfield"], obs.pop("Board")
    if not pf.data.uv_layers:
        pf.data.uv_layers.new(name="UVMap")
    with bpy.context.temp_override(active_object=pf, selected_editable_objects=[pf, bo], object=pf):
        bpy.ops.object.join()
    pf.data.name = "Playfield"


def tris(ob) -> int:
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def measure(obs: dict) -> dict:
    """Per node the triangles, the bounds in the table's frame (cm) and how far its drawn part reaches out of its
    collision under the ball's top; the problems the dims' tolerances name."""
    tol, out, problems = D["tolerance"], {}, []
    for name, ob in obs.items():
        if name in ("Playfield", "Board"):
            pts = [B2G @ (ob.matrix_world @ v.co) / CM for v in ob.data.vertices]
            reach = 0.0
        else:
            pts = [B2G @ (ob.matrix_world @ v.co) / CM for v in ob.data.vertices]
            reach = 0.0
            b = geom.BOD.get(name)
            if b and b["kind"] in ("wall", "pop", "sling", "drop", "flipper"):
                inv = (node_matrix(name)).inverted()
                sa = b.get("shape_at", [0, 0, 0])
                for p in pts:
                    if p.y > tol["ball_top"] or p.y < 0.05:
                        continue
                    q = inv @ (p * CM) / CM
                    if name.startswith("InlaneInner"):       # with the island behind the sling, which no ball enters
                        m = 1 if name.endswith("Left") else -1
                        x = p.x if m > 0 else -5.0 - p.x
                        d = max(-29.0 - x, *(((x - a0[0]) * (b0[1] - a0[1]) - (p.z - a0[1]) * (b0[0] - a0[0]))
                                             / math.dist(a0, b0) * s_ for a0, b0, s_ in
                                             (((-29.0, 10.0), (-20.0, 28.6), 1), ((-29.0, 18.87), (-20.0, 28.6), -1)))) - 0.5
                    elif name == "ShooterStop":              # behind its face no ball comes
                        d = b["at"][2] - b["box"][2] / 2 - p.z
                    elif "cyl" in b:
                        d = math.hypot(q.x, q.z) - b["cyl"][0]
                    elif b["kind"] == "flipper":
                        ln, r0, r1 = b["box"][0], b["box"][2] / 2, b["tip_r"]
                        t = min(1.0, max(0.0, q.x / ln))
                        d = math.hypot(q.x - t * ln, q.z) - (r0 + (r1 - r0) * t)
                    else:      # a thin wall is a capsule to the ball: its ends are round
                        hx, hz = b["box"][0] / 2, b["box"][2] / 2
                        r = min(hx, hz)
                        dx = max(abs(q.x - sa[0]) - (hx if hx > hz else 0.0), 0.0) if hx > hz else abs(q.x)
                        dz = abs(q.z) if hx > hz else max(abs(q.z) - hz, 0.0)
                        d = math.hypot(dx, dz) - r
                    reach = max(reach, d)
                if reach > tol["reach"] + 1e-3:
                    problems.append(f"{name} reaches {reach:.2f} cm out of its collision")
        lo = [min(p[i] for p in pts) for i in range(3)]
        hi = [max(p[i] for p in pts) for i in range(3)]
        if lo[0] < -geom.HX - 1e-3 or hi[0] > geom.HX + 1e-3 or lo[2] < -geom.HZ - 1e-3 or hi[2] > geom.HZ + 1e-3:
            problems.append(f"{name} lies off the field: x {lo[0]:.2f}..{hi[0]:.2f}, z {lo[2]:.2f}..{hi[2]:.2f}")
        if hi[1] > D["field"]["glass"][0] - 0.1:
            problems.append(f"{name} touches the glass: y {hi[1]:.2f}")
        out[name] = {"triangles": tris(ob), "min": [round(v, 2) for v in lo], "max": [round(v, 2) for v in hi],
                     "reach": round(reach, 3)}
    total = sum(r["triangles"] for r in out.values())
    if total > D["budget"]["triangles"]:
        problems.append(f"{total} triangles, over the budget of {D['budget']['triangles']}")
    missing = [n for n in (*geom.BOD, *geom.INS, "Playfield") if n not in obs]
    problems += [f"no mesh for {n}" for n in missing]
    return {"triangles": total, "nodes": out, "problems": problems}


def export(objects: list, path: Path, fmt: str = "AUTO") -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=True,
                              export_texcoords=True, export_normals=True, export_materials="EXPORT", export_image_format=fmt,
                              export_vertex_color="NONE", export_extras=False, export_cameras=False, export_lights=False)


# --- the grey shape's renders -------------------------------------------------------------------------------------------
def renders(out: Path, cabinet: str, obs: dict) -> None:
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 24
    sc.eevee.use_shadows = True
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.36, 0.40, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    sc.world = w
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=cabinet)
    cab = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    mount = next(o for o in cab if o.name.startswith("TableMount")).matrix_world.copy()
    close = next(o for o in cab if o.name.startswith("CloseUp")).matrix_world.copy()
    ball = bpy.data.meshes.new("ball")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=D["scene"]["ball_r"] * CM)
    bm.to_mesh(ball)
    bm.free()
    ball.shade_smooth()
    ball.materials.append(material("knob"))
    bo = bpy.data.objects.new("ball", ball)
    sc.collection.objects.link(bo)
    bo.matrix_world = Matrix.Translation(G2B @ (Vector((2.0, 2.0, 27.0)) * CM))
    root = bpy.data.objects.new("mount", None)
    sc.collection.objects.link(root)
    table = [*obs.values(), bo]
    for o in table:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    sun = bpy.data.lights.new("key", "AREA")
    sun.energy, sun.size = 60, 2.0
    so = bpy.data.objects.new("key", sun)
    sc.collection.objects.link(so)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.clip_start = 0.02

    def shoot(name: str, w_: int, h: int) -> None:
        sc.render.resolution_x, sc.render.resolution_y = w_, h
        sc.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
    # straight down on the field alone
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 1.34
    cam.matrix_world = Matrix.Translation((0, 0, 2.0))
    so.matrix_world = Matrix.Translation((-0.9, 0.9, 2.2)) @ Matrix.Rotation(math.radians(-30), 4, (1, 1, 0))
    for o in cab:
        o.hide_render = True
    shoot("top", 824, 1474)
    bo.hide_render = True          # the concept sheet's layout: the field alone, filling the picture
    cam.data.ortho_scale = 2 * geom.HZ * CM
    shoot("field_top", 1152, 2080)
    bo.hide_render = False
    # in the cabinet
    for o in cab:
        o.hide_render = False
    root.matrix_world = mount
    cam.data.type = "PERSP"
    cam.data.sensor_fit = "VERTICAL"
    cam.data.angle = math.radians(50)
    # the marker is a Godot basis exported as a node: Blender's camera looks down its own -z, as Godot's does along -z
    cam.matrix_world = close @ G2B
    so.matrix_world = Matrix.Translation((-1.2, 1.4, 2.6)) @ Matrix.Rotation(math.radians(-32), 4, (1, 0.8, 0))
    shoot("seat", 1600, 900)
    for o in cab:
        o.hide_render = True
    bo.hide_render = True          # the field alone from the seat, framed closer
    cam.data.angle = math.radians(38)
    turn = cam.matrix_world.copy()
    cam.matrix_world = turn @ Matrix.Rotation(math.radians(-7), 4, "X")
    shoot("field_seat", 1536, 1536)
    cam.matrix_world, cam.data.angle = turn, math.radians(50)
    bo.hide_render = False
    for o in cab:
        o.hide_render = False
    eye = Vector((0.75, 2.2, 1.62))
    aim = mount.translation + Vector((0, 0.05, 0.05))
    cam.matrix_world = Matrix.Translation(eye) @ (aim - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    cam.data.angle = math.radians(45)
    shoot("bystander", 1600, 900)


def main() -> None:
    a = argv()
    out = Path(a["out"])
    out.mkdir(parents=True, exist_ok=True)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    obs = build()
    if a["mode"] == "bake":
        import pinball_field_bake
        pinball_field_bake.run(sys.modules[__name__], obs, out, a)
        return
    join_board(obs)
    rep = measure(obs)
    (out / "build.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    export([o for o in bpy.context.scene.objects], out / "pinball_table_grey.glb")
    print("PINBALL_FIELD " + json.dumps({"triangles": rep["triangles"], "nodes": len(rep["nodes"]), "problems": rep["problems"],
          "heaviest": sorted(((r["triangles"], n) for n, r in rep["nodes"].items()), reverse=True)[:8]}), flush=True)
    if a["cabinet"]:
        renders(out, a["cabinet"], obs)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "field_grey.blend"))


if __name__ == "__main__":
    main()
