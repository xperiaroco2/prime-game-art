"""Body B on the axolotl, round 3 (art#415): the pale front's edge on her throat softened and the dark specks under
the chin taken out, in her body albedo, after body_b_throat.py.

    blender -b --python body_b_neck.py -- --blend <throat>/axolotl_b.blend --out DIR [--soften MM] [--z0 M] [--z1 M]

Round 2's throat kept the recovered texture's hard cream-to-teal edge down the side of the neck and onto the chest,
and a small dark speck under the chin (the director, 2026-12-03). Every body-material texel inside the region (rest
height z0..z1 m, eased over `ease` m at both ends, the front half: y < `y_back`) is drawn at its rest position (world
space). Its colour is read as teal + p (pale - teal) + rest: p how far it lies from the back of the neck's teal to the
front's cream (both medians of the region), rest what neither explains (freckles, shading painted in). The edge:
p is replaced, by the region's weight, with its average over the surface around it (a Gaussian of `soften` mm over a
3 mm voxel grid, so the UV islands' seams do not matter); the rest is kept. The specks: a texel more than `speck`
darker (luma) than its 5 mm surroundings above `speck_z` m takes their colour. The teal speck under the chin is not
in the texture: two triangles of the neck ring's weld have their UVs collapsed onto a teal texel; a collapsed-UV
triangle whose texel differs from its surroundings takes the UV of its nearest triangle with a UV area. Writes DIR/axolotl_b.blend, .glb (the
build's export options), the albedo `<image name>.png` and neck.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body_b_throat  # noqa: E402
import export_glb  # noqa: E402

VOXEL = 0.003  # m


def raster_xyz(me, mat: int, w: int, h: int, mw) -> np.ndarray:
    """Per texel the rest position (world, m) of the material's triangle covering it; NaN where none."""
    me.calc_loop_triangles()
    wp = np.array([tuple(mw @ v.co) for v in me.vertices])
    uv = me.uv_layers.active.data
    out = np.full((h, w, 3), np.nan, dtype=np.float32)
    for t in me.loop_triangles:
        if t.material_index != mat:
            continue
        p = np.array([[uv[li].uv[0] * w, uv[li].uv[1] * h] for li in t.loops])
        q = wp[list(t.vertices)]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w - 1), min(y1, h - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
        sub = out[y0:y1 + 1, x0:x1 + 1]
        for k in range(3):
            sub[..., k][inside] = (l1 * q[0, k] + l2 * q[1, k] + l3 * q[2, k])[inside]
    return out


def blur3(grid: np.ndarray, sigma_vox: float) -> np.ndarray:
    """A separable Gaussian over a 3D grid."""
    r = max(1, int(3 * sigma_vox))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma_vox) ** 2)
    k /= k.sum()
    for ax in range(3):
        grid = np.apply_along_axis(lambda m: np.convolve(m, k, mode="same"), ax, grid)
    return grid


def surface_average(pos: np.ndarray, vals: np.ndarray, sigma: float) -> np.ndarray:
    """Per point the Gaussian (sigma, m) average of vals (n, c) over the points round it, on a voxel grid."""
    lo = pos.min(0) - 4 * sigma
    idx = np.floor((pos - lo) / VOXEL).astype(int)
    shape = tuple(idx.max(0) + int(8 * sigma / VOXEL) + 2)
    wsum = np.zeros(shape)
    np.add.at(wsum, tuple(idx.T), 1.0)
    wb = blur3(wsum, sigma / VOXEL)
    out = np.empty_like(vals, dtype=np.float64)
    for c in range(vals.shape[1]):
        g = np.zeros(shape)
        np.add.at(g, tuple(idx.T), vals[:, c])
        gb = blur3(g, sigma / VOXEL)
        out[:, c] = gb[tuple(idx.T)] / np.maximum(wb[tuple(idx.T)], 1e-9)
    return out


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--z0", type=float, default=1.17, help="m: the region's bottom")
    ap.add_argument("--z1", type=float, default=1.345, help="m: the region's top (the head's underside starts over it)")
    ap.add_argument("--ease", type=float, default=0.03, help="m: the region eased in at both ends")
    ap.add_argument("--y-back", type=float, default=0.07, help="m: the region's back (the front at -y; the neck's "
                    "middle is at +0.05)")
    ap.add_argument("--uv-speck", type=float, default=0.3, help="paleness: a collapsed-UV triangle's step from around it")
    ap.add_argument("--soften", type=float, default=18.0, help="mm: the edge's Gaussian")
    ap.add_argument("--speck", type=float, default=0.035, help="luma: a speck's darkness under its surroundings")
    ap.add_argument("--speck-z", type=float, default=1.28, help="m: specks are looked for above this height")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    char = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_char")][0]
    me = char.data
    body_mat = len(me.materials) - 1
    mat, img = body_b_throat.body_image(me)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    xyz = raster_xyz(me, body_mat, w, h, char.matrix_world)
    have = ~np.isnan(xyz[..., 0])
    z, y = np.nan_to_num(xyz[..., 2]), np.nan_to_num(xyz[..., 1])
    s = body_b_throat.smooth
    region = (s((z - a.z0) / a.ease) * s((a.z1 - z) / a.ease) * s((a.y_back - y) / a.ease)) * have
    sel = region > 1e-4
    rgb = px[..., :3]
    back = sel & (y > 0.05) & (z > a.z0 + a.ease)
    xs = np.abs(np.nan_to_num(xyz[..., 0]))
    frontc = sel & (xs < 0.015) & (y < -0.03) & (z > 1.27)
    if back.sum() < 30 or frontc.sum() < 30:
        raise SystemExit(f"reference texels: back {int(back.sum())}, front {int(frontc.sum())}")
    teal = np.median(rgb[back], axis=0)
    pale = np.median(rgb[frontc], axis=0)
    d = pale - teal
    p = np.clip(((rgb - teal) @ d) / float(d @ d), 0.0, 1.0)
    rest = rgb - (teal + p[..., None] * d)
    pos = xyz[sel].astype(np.float64)
    ps = surface_average(pos, p[sel][:, None], a.soften / 1000.0)[:, 0]
    newp = p.copy()
    newp[sel] = p[sel] + region[sel] * (ps - p[sel])
    new = rgb.copy()
    new[sel] = teal + newp[sel][:, None] * d + rest[sel]
    # the specks: darker than their 5 mm surroundings
    luma = lambda c: c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722  # noqa: E731
    avg = surface_average(pos, new[sel].astype(np.float64), 0.005)
    dark = (luma(avg) - luma(new[sel])) > a.speck
    dark &= (pos[:, 2] > a.speck_z) & (pos[:, 1] < a.y_back)
    flat = new[sel]
    flat[dark] = avg[dark]
    new[sel] = flat
    speck_at = [[round(float(c) * 1000, 1) for c in q] for q in pos[dark][:: max(1, int(dark.sum()) // 12)]]
    # the weld's specks: triangles of the neck ring's bridge carry their UVs collapsed onto one texel (zero UV area);
    # where that texel is teal on the pale front, the triangle is a teal speck under the chin (round 2). Each such
    # triangle (under one texel of UV area), inside the region, whose texel's paleness differs from its 3D
    # surroundings' by more than `uv_speck`, takes the UV centre of the nearest body triangle with a UV area of its own.
    me.calc_loop_triangles()
    uvd = me.uv_layers.active.data
    wp = np.array([tuple(char.matrix_world @ v.co) for v in me.vertices])
    tri = [t for t in me.loop_triangles if t.material_index == body_mat]
    cen = np.array([wp[list(t.vertices)].mean(0) for t in tri])
    uvs = np.array([[tuple(uvd[li].uv) for li in t.loops] for t in tri])
    uarea = np.abs(np.cross(uvs[:, 1] - uvs[:, 0], uvs[:, 2] - uvs[:, 0])) * 0.5 * w * h
    good = uarea > 1.0  # texels: a weld triangle under one texel is collapsed
    tex = lambda u: rgb[min(h - 1, int(u[1] * h)), min(w - 1, int(u[0] * w))]  # noqa: E731
    fixed = []
    in_reg = (cen[:, 2] > a.z0) & (cen[:, 2] < a.z1) & (cen[:, 1] < a.y_back)
    for k in np.nonzero(~good & in_reg)[0]:
        pk = float(np.clip((tex(uvs[k].mean(0)) - teal) @ d / float(d @ d), 0.0, 1.0))
        dist = np.linalg.norm(cen - cen[k], axis=1)
        near_ok = np.nonzero(good & (dist < 0.015))[0]
        if len(near_ok) == 0:
            continue
        around = np.median([float(np.clip((tex(uvs[j].mean(0)) - teal) @ d / float(d @ d), 0, 1)) for j in near_ok])
        if abs(pk - around) <= a.uv_speck:
            continue
        j = near_ok[np.argmin(dist[near_ok])]
        uc = uvs[j].mean(0)
        for li in tri[k].loops:
            uvd[li].uv = (float(uc[0]), float(uc[1]))
        fixed.append({"at_mm": [round(float(c) * 1000, 1) for c in cen[k]], "paleness": round(pk, 2),
                      "around": round(float(around), 2)})
    out_px = px.copy()
    out_px[..., :3] = np.clip(new, 0.0, 1.0)
    changed = int((np.abs(out_px - px).max(-1) > 1.0 / 255).sum())
    img.pixels.foreach_set(out_px.ravel())
    img.update()
    png = out / f"{img.name}.png"
    img.filepath_raw = str(png)
    img.file_format = "PNG"
    img.save()
    img.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "axolotl_b.blend"))
    opts = dict(export_glb.options(False), export_image_format="AUTO", export_vertex_color="ACTIVE",
                export_tangents=True, export_extras=True)
    res = bpy.ops.export_scene.gltf(filepath=str(out / "axolotl_b.glb"), **opts)
    if res != {"FINISHED"}:
        raise SystemExit(f"export: {res}")
    edge = sel & (p > 0.2) & (p < 0.8)
    rep = {"blend": a.blend, "image": img.name, "size": [w, h], "z_m": [a.z0, a.z1], "ease_m": a.ease,
           "y_back_m": a.y_back, "soften_mm": a.soften, "speck": a.speck, "speck_z_m": a.speck_z,
           "teal_rgb": [round(float(c), 4) for c in teal], "pale_rgb": [round(float(c), 4) for c in pale],
           "region_texels": int(sel.sum()), "edge_texels_before": int(edge.sum()),
           "edge_texels_after": int((sel & (newp > 0.2) & (newp < 0.8)).sum()),
           "max_p_step_before": round(float(np.abs(np.diff(p, axis=1))[sel[:, 1:] & sel[:, :-1]].max()), 3),
           "max_p_step_after": round(float(np.abs(np.diff(newp, axis=1))[sel[:, 1:] & sel[:, :-1]].max()), 3),
           "speck_texels": int(dark.sum()), "speck_at_mm": speck_at, "texels_changed": changed,
           "uv_specks_fixed": fixed}
    (out / "neck.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("NECK", json.dumps(rep), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if e.code not in (0, None):
            print(f"FAILED: {e.code}", flush=True)
        raise
