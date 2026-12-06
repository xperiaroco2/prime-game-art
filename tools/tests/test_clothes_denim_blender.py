"""The code-made denim (tools/blender/clothes_denim_tex.py, art #199 r4) in headless Blender's numpy: the noise is
smooth and repeatable, the twill's lines run at its pitch, the denim's median is its base colour, the edge chains
walk open and closed edges, the stitching's rows and dashes land where asked, and the outseam's arc distance; r8:
the top's seams welded and its pokes cleared.

This file is also the Blender side of the test: run inside Blender it writes its numbers to <out>/denim.json, which
the unittest reads. Skipped when Blender is missing."""

from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

IN_BLENDER = "bpy" in sys.modules

if IN_BLENDER:
    import numpy as np

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
    import clothes_denim_tex as D  # noqa: E402

    def blender_side(out: Path) -> None:
        r = {}
        rng = np.random.default_rng(1)
        p = rng.uniform(-0.2, 0.2, (4000, 3))
        n1, n2 = D.value_noise(p, 0.05, 3), D.value_noise(p, 0.05, 3)
        r["noise_same"] = bool(np.array_equal(n1, n2))
        r["noise_range"] = [float(n1.min()), float(n1.max())]
        q = p + 1e-5
        r["noise_smooth"] = float(np.abs(D.value_noise(q, 0.05, 3) - n1).max())
        d = np.array(D.TWILL_DIR) / np.linalg.norm(D.TWILL_DIR)
        line = np.outer(np.arange(0, 5) * 0.003, d)
        r["twill_on_lines"] = D.twill(line, 0.003).round(6).tolist()
        r["twill_between"] = float(D.twill(line[:1] + d * 0.0015, 0.003)[0])
        g = D.twill_grid(10, 5).reshape(10, 10)  # art #199 r12 AG: the twill in the texture's grid
        r["grid"] = [float(g[0, 0]), float(g[2, 3]), float(g[4, 6]), float(np.abs(g[:, :5] - g[:, 5:]).max()),
                     float(np.abs(g[1:, :-1] - g[:-1, 1:]).max())]
        k = 0.003 * 2 ** 0.5  # twill_wrap: one line per pitch * sqrt 2 of s + z
        w = D.twill_wrap(np.array([[0.0, 0.17, 2 * k], [0.0, 0.17, 2.5 * k], [0.1, 0.12, 0.3], [0.1, -0.08, 0.3]]),
                         0.003, yc=0.02)
        r["wrap"] = [round(float(x), 6) for x in w]
        # r12 AH: the side panels' twill runs on through the flank (no fold at y = yc): just in front of and behind
        # the side the phase moves the same way with y; without `through` it folds back
        fl = np.array([[0.12, 0.02 - 0.002, 0.3], [0.12, 0.02, 0.3], [0.12, 0.02 + 0.002, 0.3]])
        r["wrap_s"] = [float(D.twill_wrap(fl, 1.0, yc=0.02, through=np.ones(3, bool))[i]) for i in range(3)]
        r["wrap_fold"] = [float(D.twill_wrap(fl, 1.0, yc=0.02)[i]) for i in range(3)]
        alt = np.array([1.0, 0.0, 1.0, 0.0])  # per point: the median's scaling keeps the difference
        r["grid_t"] = float(np.abs(D.denim(p[:4], (0.157, 0.192, 0.259), (0.62, 0.66, 0.72), 0.003, t=alt)
                                   - D.denim(p[:4], (0.157, 0.192, 0.259), (0.62, 0.66, 0.72), 0.003, t=1 - alt)).max())
        base = (0.157, 0.192, 0.259)
        col = D.denim(p, base, (0.62, 0.66, 0.72), 0.003)
        r["denim_median_srgb"] = D.to_srgb(np.median(col, axis=0)).round(4).tolist()
        r["denim_spread"] = float(D.to_srgb(col)[:, 2].std())
        r["chains_open"] = D.chains([(0, 1), (1, 2), (2, 3)])
        r["chains_loop"] = D.chains([(0, 1), (1, 2), (2, 0)])
        pts, s = D.sample_chain(np.array([[0, 0, 0], [0.01, 0, 0], [0.01, 0.01, 0]], float), 0.001)
        r["sample"] = [len(pts), round(float(s[-1]), 6), pts[15].round(6).tolist()]
        dd = np.array([0.0045, 0.0045, 0.0045, 0.0010, 0.0045])
        ss = np.array([0.0016, 0.0040, 0.0066, 0.0016, 0.0050 + 0.0016])
        r["stitch"] = D.stitch(dd, ss, [0.0045], 0.0014, 0.0032, 0.0018, 0.0006).round(4).tolist()
        cen = np.array([[0.0, -0.1, 0.0], [1.0, -0.1, 0.0]])
        pp = np.array([[-0.15, 0.0, 0.5], [-0.1, 0.05, 0.5], [-0.1, -0.05, 0.5]])
        a, rr = D.around_leg(pp, cen)
        r["around"] = [a.round(5).tolist(), rr.round(5).tolist()]
        # r12 R: the wash on a leg of radius 0.05 round x -0.1: front (-y), back (+y), outseam; at the knee, far above it
        wp = np.array([[-0.1, -0.05, 0.5], [-0.1, 0.05, 0.5], [-0.15, 0.0, 0.5], [-0.1, -0.05, 0.9]])
        wa, wr = D.around_leg(wp, cen)
        r["wash"] = D.wash_weight(wa, wr, wp[:, 2], wp, (0.2, 0.5, 0.06, 0.7, 0.05, 0.8)).round(5).tolist()
        r["stretch"] = D.to_srgb(D.stretch_to(D.to_linear([0.2, 0.2, 0.2]), [0.4, 0.4, 0.4], [0.2, 0.3, 0.4])).round(4).tolist()
        zz = np.array([[k * 0.01, 0.0, 0.004 * (-1) ** k] for k in range(12)])  # a zigzag row, both ends pinned
        nb = [np.array([j for j in (k - 1, k + 1) if 0 <= j < 12]) for k in range(12)]
        w = np.ones(12)
        w[[0, 11]] = 0
        sm = D.smooth_points(zz, nb, w, 12)
        r["smooth"] = [float(np.abs(zz[1:-1, 2]).max()), float(np.abs(sm[1:-1, 2]).max()), sm[0].tolist(),
                       float(np.abs(sm[:, 0] - zz[:, 0]).max())]
        pd, ps = D.polyline_dist(np.array([[0.0, 0.5], [1.0, 0.5], [2.0, 2.0]]), [(0, 0), (0, 1), (1, 1)])
        r["polyline"] = [pd.round(6).tolist(), ps.round(6).tolist(), D.parse_lines("0:1/0.1:0.9;;1:2/3:4")]
        import clothes_denim as CDW
        cp = [(-0.003, -0.09, 1.02), (0.003, -0.09, 1.0205), (-0.005, -0.08, 1.05), (0.005, -0.08, 1.05),
              (-0.002, -0.088, 1.03), (0.0021, -0.088, 1.03), (0.0025, -0.088, 1.0301), (-0.004, 0.07, 1.02)]
        r["centre_pairs"] = [list(p) for p in CDW.centre_pairs(cp, [True, True, False, False, True, True, True, True],
                                                                0.006, (0.98, 1.10))]
        r["centre_pairs_parts"] = [list(p) for p in CDW.centre_pairs(
            cp, [True, True, False, False, True, True, True, True], 0.006, (0.98, 1.10),
            labels=["band", "band", "band", "band", "band", "legs", "band", "legs"])]
        r["chain_length"] = D.chain_length(np.array([[0, 0, 0], [0.03, 0, 0], [0.03, 0.04, 0]], float))
        tn, cnt = D.tame_normals(np.array([[0.9, 0.5, 0.55], [0.9, 0.5, 0.55], [0.5, 0.5, 1.0]]),
                                 np.array([True, True, True]), np.array([True, False, False]), 50.0)
        r["tame"] = [tn.round(4).tolist(), cnt]
        r["stiff"], r["lift"] = stiff_and_lift()
        r["weld"], r["clear"] = weld_and_clear()
        r["wire"] = drop_wire()
        r["uv_repair"] = uv_repair_case()
        r["polish"] = bridge_and_unfold()
        r["hide"] = flip_and_hide()
        r["body_top"] = body_top_case(out)
        import clothes_denim as CDW
        r["front_weight"] = [round(CDW.front_weight(y), 4) for y in (-0.08, 0.0, 0.03, 0.06, 0.15)]
        r["front_weight_back"] = [round(CDW.front_weight(y, 0.05, 0.11), 4) for y in (0.0, 0.08, 0.12)]
        # a path 0-1-2-3-4 with one spike at 2, and vertex 5 off the set's edges
        e = [type("E", (), {"vertices": (i, i + 1)})() for i in range(5)]
        sm = CDW.smooth_on_mesh({0: 0.0, 1: 0.0, 2: 1.0, 3: 0.0, 4: 0.0}, e, 1)
        r["smooth_on_mesh"] = [round(sm[i], 4) for i in range(5)] + [CDW.smooth_on_mesh({0: 2.0}, e, 3)[0]]
        (out / "denim.json").write_text(json.dumps(r), encoding="utf-8")


    def body_top_case(out: Path):
        """r11: body_top on a sphere split along a meridian (as glTF splits at a UV seam), weighted to Chest, cut at
        a hem below and a neck above: one welded piece with two openings, every vertex out of the skin, no fold, the
        weights the body's, the skin under it gone except near the openings."""
        import bpy
        import bmesh
        from types import SimpleNamespace
        import clothes_denim as CD
        from mathutils import Vector
        for n in ("top", "body_removed"):
            if bpy.data.objects.get(n):
                bpy.data.objects.remove(bpy.data.objects[n])
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.1)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 1.0))
        seam = [e for e in bm.edges if all(v.co.x > 1e-6 and abs(v.co.y) < 1e-6 for v in e.verts)]
        bmesh.ops.split_edges(bm, edges=seam)
        n_split = len(bm.verts)
        me = bpy.data.meshes.new("bt_body_t")
        bm.to_mesh(me)
        bm.free()
        body = bpy.data.objects.new("bt_body_t", me)
        bpy.context.scene.collection.objects.link(body)
        body.vertex_groups.new(name="Chest").add(list(range(len(me.vertices))), 1.0, "REPLACE")
        src = out / "bt_src.blend"
        bpy.data.libraries.write(str(src), {me})
        (out / "bt").mkdir(exist_ok=True)
        (out / "bt" / "dress.json").write_text(json.dumps({"planes": {
            "cuff_x": 10.0, "seam_x": 10.0, "arm_z": 10.0, "arm_axis": [0.0, 1.0], "neck": [-0.1, 1.07, 0.1, 1.07]}}))
        mt = bpy.data.meshes.new("top")
        mt.from_pydata([(5, 0, 0), (5.1, 0, 0), (5, 0.1, 0)], [], [(0, 1, 2)])
        mt.materials.append(bpy.data.materials.new("top_cotton_t"))
        old = bpy.data.objects.new("top", mt)
        bpy.context.scene.collection.objects.link(old)
        mg = bpy.data.meshes.new("bt_gar_t")
        mg.from_pydata([(9, 0, 0), (9.1, 0, 0), (9, 0.1, 0)], [], [(0, 1, 2)])
        gar = bpy.data.objects.new("bt_gar_t", mg)
        bpy.context.scene.collection.objects.link(gar)
        bpy.context.view_layer.update()
        n_faces = len(me.polygons)
        args = SimpleNamespace(top_body=str(src), blend=str(out / "bt" / "x.blend"),
                               top_body_cfg="hem=0.93,full=0.94,neck_r=1,follow=0,ao=0")
        rep = {}
        top = CD.body_top(args, rep, body, gar, None)
        t = rep["top_body"]
        tm = top.data
        radii = [(v.co - Vector((0, 0, 1.0))).length for v in tm.vertices]
        chest = top.vertex_groups["Chest"].index
        ws = [sum(g.weight for g in v.groups if g.group == chest) for v in tm.vertices]
        edges = {}
        for pg in tm.polygons:
            for ek in pg.edge_keys:
                edges[ek] = edges.get(ek, 0) + 1
        import clothes_shell as H
        loops = H.edge_loops([ek for ek, c in edges.items() if c == 1])
        rem = bpy.data.objects.get("body_removed")
        return {"welded": t["welded_verts"], "split_extra": n_split - (24 * 15 + 2), "openings": t["openings"],
                "non_manifold": t["non_manifold_edges"], "folds": t["folds_after"]["faces"],
                "min_r": min(radii), "max_r": max(radii), "w_min": min(ws), "loops_after_lip": len(loops),
                "name": top.name, "mat": tm.materials[0].name, "removed": t["body_faces_removed"],
                "body_left": len(me.polygons), "body_n0": n_faces, "rem": len(rem.data.polygons) if rem else -1,
                "body_zs": [min((body.matrix_world @ pg.center).z for pg in me.polygons),
                            max((body.matrix_world @ pg.center).z for pg in me.polygons)]}

    def flip_and_hide():
        """r10: flip_inverted on two quads over a skin plane (the one wound into the skin turned over, no vertex
        moved); hide_under on a skin grid weighted to LeftUpperArm under a cover square, at rest and in a two-frame
        clip: the covered middle goes (into body_removed), the rim beyond the cover and the erosion stays."""
        import bpy
        import bmesh
        import clothes_denim as CD
        ms = bpy.data.meshes.new("skin3_t")
        ms.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        ms.update()
        os_ = bpy.data.objects.new("skin3_t", ms)
        bpy.context.scene.collection.objects.link(os_)
        mc = bpy.data.meshes.new("flip_t")
        mc.from_pydata([(0, 0, 0.01), (0.1, 0, 0.01), (0.1, 0.1, 0.01), (0, 0.1, 0.01),
                        (0.2, 0, 0.01), (0.3, 0, 0.01), (0.3, 0.1, 0.01), (0.2, 0.1, 0.01),
                        (0.5, 0, 0.01), (0.6, 0, 0.01), (0.6, 0.1, 0.01), (0.5, 0.1, 0.01)], [],
                       [(0, 1, 2, 3), (7, 6, 5, 4), (11, 10, 9, 8)])   # up, down, down (the last outside keep)
        mc.update()
        oc = bpy.data.objects.new("flip_t", mc)
        bpy.context.scene.collection.objects.link(oc)
        bpy.context.view_layer.update()
        fl = CD.flip_inverted(oc, os_, lambda c: c.x < 0.4)
        ups = [round(p.normal.z, 3) for p in mc.polygons]
        arm_d = bpy.data.armatures.new("hide_arm_t")
        arm = bpy.data.objects.new("hide_arm_t", arm_d)
        bpy.context.scene.collection.objects.link(arm)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        b = arm_d.edit_bones.new("LeftUpperArm")
        b.head, b.tail = (0, 0, -0.2), (0, 0, -0.1)
        bpy.ops.object.mode_set(mode="OBJECT")
        arm.animation_data_create()
        act = bpy.data.actions.new("Walk_t")
        arm.animation_data.action = act
        pb = arm.pose.bones["LeftUpperArm"]
        for f, dz in ((1, 0.0), (5, 0.005)):
            pb.location = (0, dz, 0)
            pb.keyframe_insert("location", frame=f)
        pb.location = (0, 0, 0)

        def skinned(name, bm):
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new(name, me)
            bpy.context.scene.collection.objects.link(ob)
            ob.parent = arm
            ob.vertex_groups.new(name="LeftUpperArm").add(list(range(len(me.vertices))), 1.0, "REPLACE")
            ob.modifiers.new("arm", "ARMATURE").object = arm
            return ob

        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=12, y_segments=12, size=0.06)   # 0.12 m, 1 cm cells, normals +z
        body = skinned("hide_body_t", bm)
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=0.04)     # the cover: 8 cm square
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.01))
        cover = skinned("hide_cover_t", bm)
        n0 = len(body.data.polygons)
        bpy.context.view_layer.update()
        hd = CD.hide_under(body, [cover], arm, ["Walk_t"], 2, 0.03, 1, 4, ("UpperArm",))
        rem = bpy.data.objects.get("body_removed")
        return [fl, ups, hd["faces_removed"], n0, len(body.data.polygons), len(rem.data.polygons) if rem else -1,
                max(abs(v.co.x) for v in rem.data.vertices) if rem else -1, hd["poses"]]

    def bridge_and_unfold():
        """r9: bridge_seams on two quads 3 mm apart (one new face, no vertex moved); unfold on a grid with a row
        pushed 4 cm down over a skin plane (the crease flattened)."""
        import bpy
        import bmesh
        import clothes_denim as CD
        gv = [(0, 0, 0), (0.1, 0, 0), (0.1, 0.1, 0), (0, 0.1, 0),
              (0.103, 0, 0), (0.2, 0, 0), (0.2, 0.1, 0), (0.103, 0.1, 0)]
        mg = bpy.data.meshes.new("bridge_t")
        mg.from_pydata(gv, [], [(0, 1, 2, 3), (4, 5, 6, 7)])
        mg.update()
        mg.uv_layers.new(name="UVMap")
        og = bpy.data.objects.new("bridge_t", mg)
        bpy.context.scene.collection.objects.link(og)
        br = CD.bridge_seams(og, 0.008)
        xs = sorted({round(v.co.x, 4) for v in mg.vertices})
        ups = [round(p.normal.z, 3) for p in mg.polygons]
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=6, y_segments=6, size=0.03)
        bm.verts.ensure_lookup_table()
        y0 = min(abs(v.co.y) for v in bm.verts)
        for v in bm.verts:
            if abs(abs(v.co.y) - y0) < 1e-6 and abs(v.co.y) < 0.004 + y0:
                v.co.z = -0.04   # a row pushed 4 cm down: a sharp crease along it (a fold)
        mu = bpy.data.meshes.new("fold_t")
        bm.to_mesh(mu)
        bm.free()
        ou = bpy.data.objects.new("fold_t", mu)
        bpy.context.scene.collection.objects.link(ou)
        mb = bpy.data.meshes.new("skin2_t")
        mb.from_pydata([(-1, -1, -0.05), (1, -1, -0.05), (1, 1, -0.05), (-1, 1, -0.05)], [], [(0, 1, 2, 3)])
        mb.update()
        ob = bpy.data.objects.new("skin2_t", mb)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        uf = CD.unfold(ou, ob, lambda c: True, 12)
        zmin = min(p.normal.z for p in mu.polygons)
        n = CD.smooth_normals(ou, lambda p: True)
        return [br, len(mg.vertices), len(mg.polygons), xs, ups, uf, round(zmin, 4), [n, 4 * len(mu.polygons)]]

    def stiff_and_lift():
        """r6: clothes_denim.stiff_weights on a bib quad and a band quad, lift_onto a patch sunk behind the bib."""
        import bpy
        import clothes_denim as CD
        import clothes_stiff_geom as S
        vs = [(-0.1, -0.1, 1.10), (0.1, -0.1, 1.10), (0.1, -0.1, 1.20), (-0.1, -0.1, 1.20),   # bib, facing -y
              (-0.1, -0.1, 1.00), (0.1, -0.1, 1.00), (0.1, -0.1, 1.05), (-0.1, -0.1, 1.05),   # band
              (-0.02, -0.099, 1.14), (0.02, -0.099, 1.14), (0.02, -0.099, 1.16), (-0.02, -0.099, 1.16)]  # patch, sunk
        me = bpy.data.meshes.new("stiff_t")
        me.from_pydata(vs, [], [(0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11)])
        me.update()
        ob = bpy.data.objects.new("stiff_t", me)
        bpy.context.scene.collection.objects.link(ob)
        for n in ("Spine", "Chest"):
            ob.vertex_groups.new(name=n).add(list(range(12)), 0.5, "REPLACE")
        cfg = S.parse_config("bib=UpperChest:1;back=UpperChest:1;band=Hips:1;peak=UpperChest:1;hinge=1.054,1.064;"
                             "legs=0.95,1.0;strap_end=1.246,1.287;strap_top=1.40")
        cnt = CD.stiff_weights(ob, [[0], [1]], ["bib_front", "band"], [], cfg)
        gn = {g.index: g.name for g in ob.vertex_groups}
        w = [{gn[g.group]: round(g.weight, 4) for g in me.vertices[i].groups if g.weight > 0} for i in (0, 4, 8)]
        flip = me.polygons[0].normal.y > 0   # the patch is lifted along the bib's own normal
        lift = CD.lift_onto(ob, [0], [2], 0.002)
        ys = [round(me.vertices[i].co.y, 5) for i in (8, 9, 10, 11)]
        return [cnt, w], [lift, ys, flip]

    def uv_repair_case():
        """r12 AD: uv_repair on a 4 x 4 grid of 1 cm quads with UV = position x 10, one inner quad's corner thrown
        across the atlas (as close_band_slit's hole fill did): that quad is mapped again from a neighbour, exactly."""
        import bpy
        import clothes_denim as CD
        vs = [(i * 0.01, j * 0.01, 0.0) for j in range(5) for i in range(5)]
        fs = [(j * 5 + i, j * 5 + i + 1, (j + 1) * 5 + i + 1, (j + 1) * 5 + i) for j in range(4) for i in range(4)]
        me = bpy.data.meshes.new("uvr_t")
        me.from_pydata(vs, [], fs)
        uv = me.uv_layers.new(name="UVMap")
        for lp in me.loops:
            co = me.vertices[lp.vertex_index].co
            uv.data[lp.index].uv = (co.x * 10, co.y * 10)
        bad = me.polygons[5]  # inner: i 1, j 1
        uv.data[bad.loop_indices[2]].uv = (0.9, 0.95)
        me.update()
        ob = bpy.data.objects.new("uvr_t", me)
        bpy.context.scene.collection.objects.link(ob)
        rep = CD.uv_repair(ob, 0, 3.0)
        err = max((uv.data[li].uv - me.vertices[me.loops[li].vertex_index].co.xy * 10).length
                  for li in me.polygons[5].loop_indices)
        return [rep["repaired"], rep["worst_ratio_left"], round(err, 6)]

    def drop_wire():
        """r12 Q: drop_wire on a triangle with a wire edge hanging off it near the weld (dropped) and one far (kept)."""
        import bmesh
        from mathutils import Vector
        import clothes_denim as CD
        bm = bmesh.new()
        a, b, c = (bm.verts.new(p) for p in ((0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)))
        bm.faces.new((a, b, c))
        w1, w2 = bm.verts.new((0.003, 0, 0.001)), bm.verts.new((0.5, 0, 0))
        bm.edges.new((a, w1))
        bm.edges.new((b, w2))
        n = CD.drop_wire(bm, [Vector((0, 0, 0))], 0.01)
        out = [n, len(bm.verts), len(bm.edges), len(bm.faces)]
        bm.free()
        return out

    def weld_and_clear():
        """r8: weld_seams on two split quads (welded) and a folded layer (kept); clear_pokes on a closed box with
        skin poking 5 mm out of its top (pushed) and skin facing the other way there (left alone)."""
        import bpy
        import bmesh
        import clothes_denim as CD
        vs = [(0, 0, 0), (0.1, 0, 0), (0.1, 0.1, 0), (0, 0.1, 0),            # quad A, facing +z
              (0.1, 0, 0), (0.2, 0, 0), (0.2, 0.1, 0), (0.1, 0.1, 0),        # quad B, split from A at x 0.1
              (0, 0, 0), (0, 0.1, 0), (-0.1, 0.1, 0), (-0.1, 0, 0)]          # quad C, A's fold: facing -z
        me = bpy.data.meshes.new("weld_t")
        me.from_pydata(vs, [], [(0, 1, 2, 3), (4, 5, 6, 7), (8, 11, 10, 9)])
        me.update()
        ob = bpy.data.objects.new("weld_t", me)
        bpy.context.scene.collection.objects.link(ob)
        weld = CD.weld_seams(ob, 0.0005)
        gv = [(0, 0, 0), (0.1, 0, 0), (0.1, 0.05, 0), (0.1, 0.1, 0), (0, 0.1, 0), (0, 0.05, 0),   # strip D, +z
              (0.103, 0, 0), (0.2, 0, 0), (0.2, 0.05, 0), (0.2, 0.1, 0), (0.103, 0.1, 0), (0.103, 0.05, 0)]  # E
        mg = bpy.data.meshes.new("gap_t")   # E 3 mm away: an open seam; its corners turn (left), its middle pair closes
        mg.from_pydata(gv, [], [(0, 1, 2, 5), (5, 2, 3, 4), (6, 7, 8, 11), (11, 8, 9, 10)])
        mg.update()
        og = bpy.data.objects.new("gap_t", mg)
        bpy.context.scene.collection.objects.link(og)
        gapw = CD.weld_seams(og, 0.0005, gap=0.004)
        gapw["xs"] = sorted({round(v.co.x, 4) for v in mg.vertices})
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=0.2)
        me2 = bpy.data.meshes.new("box_t")
        bm.to_mesh(me2)
        bm.free()
        top = bpy.data.objects.new("box_t", me2)
        bpy.context.scene.collection.objects.link(top)
        skin = [(-0.01, -0.01, 0.105), (0.01, -0.01, 0.105), (0.0, 0.01, 0.105),
                (-0.01, -0.01, 0.104), (0.0, 0.01, 0.104), (0.01, -0.01, 0.104)]
        me3 = bpy.data.meshes.new("skin_t")
        me3.from_pydata(skin, [], [(0, 1, 2), (3, 4, 5)])
        me3.update()
        body = bpy.data.objects.new("skin_t", me3)
        bpy.context.scene.collection.objects.link(body)
        bpy.context.view_layer.update()
        clear = CD.clear_pokes(top, body, 0.2, 0.003)
        zs = sorted(round(v.co.z, 4) for v in me2.vertices)
        return [weld, len(me.vertices), gapw], [clear, zs[0], zs[-1]]

    blender_side(Path(sys.argv[sys.argv.index("--") + 1]))

else:
    from runner import blender, common, pins

    OUT = common.OUT / "tests" / "clothes_denim"
    HAVE_BLENDER = bool((path := common.tool_path(pins.BLENDER_ENV, pins.BLENDER_DEFAULT)) and path.is_file())

    @unittest.skipUnless(HAVE_BLENDER, "needs Blender")
    class ClothesDenimBlenderTest(unittest.TestCase):
        r: dict = {}

        @classmethod
        def setUpClass(cls) -> None:
            shutil.rmtree(OUT, ignore_errors=True)
            OUT.mkdir(parents=True)
            blender.run_script(Path(__file__).resolve(), [str(OUT)], timeout=300)
            cls.r = json.loads((OUT / "denim.json").read_text(encoding="utf-8"))

        def test_centre_pairs(self) -> None:  # art #199 r12 N: the band's centre slit
            # the band's top edge (not vertical) and the back point without a partner stay; nearest partner first
            self.assertEqual(self.r["centre_pairs"], [[4, 5], [0, 1]])
            # r12 P: a pair only within one part: 4 takes 6 (band), not 5 (legs)
            self.assertEqual(self.r["centre_pairs_parts"], [[4, 6], [0, 1]])

        def test_polyline(self) -> None:  # art #199 r12 N: the front's stitched lines
            d, a, lines = self.r["polyline"]
            self.assertEqual(d, [0.0, 0.5, round(2 ** 0.5, 6)])
            self.assertEqual(a, [0.5, 2.0, 2.0])
            self.assertEqual(lines, [[[0.0, 1.0], [0.1, 0.9]], [[1.0, 2.0], [3.0, 4.0]]])

        def test_noise(self) -> None:
            self.assertTrue(self.r["noise_same"])
            lo, hi = self.r["noise_range"]
            self.assertGreaterEqual(lo, 0.0)
            self.assertLessEqual(hi, 1.0)
            self.assertLess(self.r["noise_smooth"], 0.01)  # continuous: no jump at a lattice cell, no texel seam

        def test_twill(self) -> None:
            for v in self.r["twill_on_lines"]:
                self.assertAlmostEqual(v, 1.0, places=4)
            self.assertAlmostEqual(self.r["twill_between"], 0.0, places=4)

        def test_twill_grid(self) -> None:  # art #199 r12 AG
            on, off, on2, period, diag = self.r["grid"]
            self.assertAlmostEqual(on, 1.0, places=6)  # a line through texel (0, 0)
            self.assertAlmostEqual(off, 1.0, places=6)  # i + j = 5: the next line
            self.assertAlmostEqual(on2, 1.0, places=6)  # i + j = 10
            self.assertLess(period, 1e-9)  # whole: the same every 5 texels along a row
            self.assertLess(diag, 1e-9)  # the lines run along the anti-diagonal (i + 1, j - 1)
            self.assertGreater(self.r["grid_t"], 0.005)  # denim takes the given twill values
            on, off, back, front = self.r["wrap"]
            self.assertAlmostEqual(on, 1.0, places=6)  # the back's centre, a line
            self.assertAlmostEqual(off, 0.0, places=6)  # half a period up
            self.assertAlmostEqual(back, front, places=6)  # the front mirrors the back: the halves meet at the sides
            a, m, b = self.r["wrap_fold"]
            self.assertAlmostEqual(a, b, places=6)  # without `through`: the lines fold back at the side
            a, m, b = self.r["wrap_s"]
            self.assertTrue(a < m < b or a > m > b)  # r12 AH, the side panels: the phase runs on through the side

        def test_denim_median_is_the_base(self) -> None:
            for got, want in zip(self.r["denim_median_srgb"], (0.157, 0.192, 0.259)):
                self.assertAlmostEqual(got, want, delta=0.002)
            self.assertGreater(self.r["denim_spread"], 0.005)  # a weave, not a flat fill

        def test_chains(self) -> None:
            self.assertEqual(self.r["chains_open"], [[0, 1, 2, 3]])
            self.assertEqual(len(self.r["chains_loop"]), 1)
            loop = self.r["chains_loop"][0]
            self.assertEqual(loop[0], loop[-1])
            self.assertEqual(len(loop), 4)

        def test_sample_chain(self) -> None:
            n, length, p15 = self.r["sample"]
            self.assertEqual(n, 21)
            self.assertAlmostEqual(length, 0.02, places=6)
            self.assertEqual(p15, [0.01, 0.005, 0.0])

        def test_stitch(self) -> None:
            on, gap, second, off_row, next_dash = self.r["stitch"]
            self.assertEqual(on, 1.0)  # on the row, inside a dash
            self.assertEqual(gap, 0.0)  # on the row, in the gap between dashes
            self.assertEqual(second, 1.0)
            self.assertEqual(off_row, 0.0)  # 3.5 mm off the row
            self.assertEqual(next_dash, 1.0)

        def test_wash_weight_on_the_front_at_the_knee_only(self) -> None:
            front, back, side, high = self.r["wash"]
            self.assertGreater(front, 0.05)  # the knee's front fades
            self.assertLessEqual(front, 0.2)  # never past amount
            self.assertEqual(back, 0.0)  # the back keeps the dark denim
            self.assertAlmostEqual(side, 0.0, places=4)  # the outseam: a quarter turn from the front
            self.assertAlmostEqual(high, 0.0, places=4)  # far from both bands

        def test_around_leg(self) -> None:
            a, r = self.r["around"]
            self.assertAlmostEqual(a[0], 0.0, places=5)  # the outermost side is the outseam
            self.assertGreater(a[1], 0.0)  # toward the back
            self.assertLess(a[2], 0.0)  # toward the front
            self.assertAlmostEqual(r[0], 0.05, places=5)

        def test_smooth_points(self) -> None:
            before, after, first, along = self.r["smooth"]
            self.assertLess(after, before * 0.5)  # the zigzag mostly gone
            self.assertEqual(first, [0.0, 0.0, 0.004])  # a pinned end stays
            self.assertLess(along, 0.002)  # the row keeps its spacing (Taubin: no shrink)

        def test_tame_normals(self) -> None:
            tn, cnt = self.r["tame"]
            self.assertEqual(tn[0], [0.5, 0.5, 1.0])  # a built panel's texel: flat
            self.assertAlmostEqual(tn[1][2], (0.6428 + 1) / 2, places=3)  # clamped to 50 degrees
            self.assertAlmostEqual(tn[1][1], 0.5, places=4)  # in its own direction
            self.assertEqual(tn[2], [0.5, 0.5, 1.0])
            self.assertEqual(cnt, {"flat": 1, "flat_were_steep": 1, "clamped": 1})

        def test_stiff_weights(self) -> None:
            cnt, w = self.r["stiff"]
            self.assertEqual(cnt, {"bib": 4, "band": 4})
            self.assertEqual(w[0], {"UpperChest": 1.0})   # a bib vertex: the plate's one bone
            self.assertEqual(w[1], {"Hips": 1.0})         # a band vertex
            self.assertEqual(w[2], {"Spine": 0.5, "Chest": 0.5})   # the patch's quad was not a stiff part here

        def test_lift_onto(self) -> None:
            lift, ys, flip = self.r["lift"]
            self.assertEqual(lift["moved"], 4)
            want = -0.1 + (0.002 if flip else -0.002)
            for y in ys:
                self.assertAlmostEqual(y, want, places=5)

        def test_weld_seams(self) -> None:
            weld, verts, gapw = self.r["weld"]
            self.assertEqual(weld["welded"], 2)   # B's two split vertices onto A's; C's folded layer kept
            self.assertEqual(verts, 10)
            self.assertEqual(gapw["gaps_closed"], 1)   # the 3 mm seam's middle pair closed, the corners kept
            self.assertEqual(gapw["xs"], [0.0, 0.1, 0.1015, 0.103, 0.2])

        def test_uv_repair(self) -> None:  # art #199 r12 AD: the centre back's faces spanning the atlas
            repaired, worst, err = self.r["uv_repair"]
            self.assertEqual(repaired, 1)
            self.assertLess(worst, 1.01)
            self.assertLess(err, 1e-5)

        def test_drop_wire(self) -> None:   # r12 Q: the weld's faceless leftovers by the welded points only
            self.assertEqual(self.r["wire"], [1, 4, 4, 1])

        def test_clear_pokes(self) -> None:
            clear, z_low, z_high = self.r["clear"]
            self.assertEqual(clear["body_pokes"], 3)   # the outward skin triangle; the inward one left alone
            self.assertEqual(clear["moved"], 4)        # the box's top corners, within the radius
            self.assertEqual(z_low, -0.1)
            self.assertGreater(z_high, 0.1)

        def test_flip_and_hide(self) -> None:
            fl, ups, gone, n0, left, rem, xmax, poses = self.r["hide"]
            self.assertEqual(fl["flipped"], 1)          # only the quad wound into the skin within keep
            self.assertEqual(ups, [1.0, 1.0, -1.0])     # it now faces out; the one outside keep stays
            self.assertEqual(poses, 3)                  # rest and two frames of the clip
            self.assertGreater(gone, 0)
            self.assertEqual(left + gone, n0)           # the body lost exactly the removed faces
            self.assertEqual(rem, gone)                 # and body_removed holds them
            self.assertLess(xmax, 0.04)                 # all under the cover square (8 cm), inside the erosion

        def test_body_top(self) -> None:
            r = self.r["body_top"]
            self.assertGreater(r["welded"], 0)                 # the meridian's split vertices welded back
            self.assertEqual(len(r["openings"]), 2)            # the hem and the neck, no seam
            self.assertEqual(r["loops_after_lip"], 2)
            self.assertEqual(r["non_manifold"], 0)
            self.assertEqual(r["folds"], 0)
            self.assertGreater(r["min_r"], 0.1 + 0.0010)       # out of the skin everywhere (the lip ends 1.2 mm over)
            self.assertLess(r["max_r"], 0.1 + 0.0065)
            self.assertAlmostEqual(r["w_min"], 1.0)             # the body's weights
            self.assertEqual((r["name"], r["mat"]), ("top", "top_cotton_t"))
            self.assertGreater(r["removed"], 0)
            self.assertEqual(r["body_left"] + r["removed"], r["body_n0"])
            self.assertEqual(r["rem"], r["removed"])
            self.assertLess(r["body_zs"][0], 0.95)              # the skin below the hem and above the neck stays
            self.assertGreater(r["body_zs"][1], 1.05)

        def test_bridge_and_unfold(self) -> None:
            br, nv, nf, xs, ups, uf, zmin, n = self.r["polish"]
            self.assertEqual(br["bridged"], 1)          # one quad across the 3 mm seam
            self.assertEqual((nv, nf), (8, 3))          # no vertex added or welded
            self.assertEqual(xs, [0.0, 0.1, 0.103, 0.2])  # none moved
            self.assertEqual(ups, [1.0, 1.0, 1.0])      # the bridge faces as its neighbours
            self.assertGreater(uf["folded_faces"], 0)
            self.assertLess(uf["left"], uf["folded_faces"] / 2)   # the row's ends lie on the open rim: held
            self.assertGreater(zmin, 0.0)               # no face folded under
            self.assertEqual(n[0], n[1])                # every corner's normal set (quads)

        def test_chain_length(self) -> None:
            self.assertAlmostEqual(self.r["chain_length"], 0.07, places=9)

        def test_front_weight(self) -> None:
            # r12 D (idle_v=3): the stand's stripes on the front, the rest's on the back, smooth round the sides
            self.assertEqual(self.r["front_weight"], [1.0, 1.0, 0.5, 0.0, 0.0])
            self.assertEqual(self.r["front_weight_back"], [1.0, 0.5, 0.0])  # r12 E: the band moved back

        def test_smooth_on_mesh(self) -> None:
            # r12 E (vsmooth): a spike spreads half to its neighbours' mean; a vertex without neighbours keeps its value
            self.assertEqual(self.r["smooth_on_mesh"], [0.0, 0.25, 0.5, 0.25, 0.0, 2.0])

        def test_stretch(self) -> None:
            self.assertAlmostEqual(self.r["stretch"][0], 0.0879, delta=0.002)  # 0.2 * 0.2 / 0.4 in linear


if __name__ == "__main__" and not IN_BLENDER:
    unittest.main()
