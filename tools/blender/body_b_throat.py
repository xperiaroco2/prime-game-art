"""Body B on the axolotl, step 4 (art body-b-m8): her body albedo's pale throat faded below the collarbones.

    blender -b --python body_b_throat.py -- --blend <b>/axolotl_b.blend --ring-z 1.3247 --out <dir>

The recovered axolotl's body texture carries a pale ventral throat down to the upper chest (step 3's `throat.png`:
the patch is in the albedo, not the light or the normals). Every body-material triangle is drawn into UV space with
its rest position; a pixel at height z takes `w(z)` x `pale` of the way to the chest's own colour: w is 1 from
`full` m under the ring down and eases to 0 at `start` m under it (smoothstep), `pale` how much lighter the pixel is
than that colour (0 at its luma, 1 at +`pale_span`), so the teal and the darker details stay. The chest colour is
the median of the front pixels `ref` m under the ring. Writes <out>/axolotl_b.blend, .glb (the build's export
options), the new albedo `<image name>.png` and `throat.json` (the settings, the pixels changed, the colour).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_glb  # noqa: E402


def body_image(me):
    """The body material's (the last) base colour image."""
    mat = me.materials[len(me.materials) - 1]
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            for link in n.inputs["Base Color"].links:
                node = link.from_node
                while node.type != "TEX_IMAGE" and node.inputs and node.inputs[0].links:
                    node = node.inputs[0].links[0].from_node
                if node.type == "TEX_IMAGE":
                    return mat, node.image
    raise SystemExit(f"{mat.name}: no base colour image")


def raster(me, body_mat: int, w: int, h: int, mw):
    """Per pixel the rest height (world z) and the face normal's world y of the body triangle covering it (NaN where
    none), in world space: the ring height is a world height (the build's character has an identity transform today,
    checked in the report's matrix_world, art#415)."""
    me.calc_loop_triangles()
    wz = [(mw @ v.co).z for v in me.vertices]
    nm = mw.to_3x3()
    uv = me.uv_layers.active.data
    zmap = np.full((h, w), np.nan, dtype=np.float32)
    nymap = np.full((h, w), np.nan, dtype=np.float32)
    for t in me.loop_triangles:
        if t.material_index != body_mat:
            continue
        p = np.array([[uv[li].uv[0] * w, uv[li].uv[1] * h] for li in t.loops])
        z = np.array([wz[vi] for vi in t.vertices])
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
        zz = l1 * z[0] + l2 * z[1] + l3 * z[2]
        sub = zmap[y0:y1 + 1, x0:x1 + 1]
        sub[inside] = zz[inside]
        nsub = nymap[y0:y1 + 1, x0:x1 + 1]
        nsub[inside] = (nm @ t.normal).normalized().y
    return zmap, nymap


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--ring-z", type=float, required=True, help="the neck ring's height (m)")
    ap.add_argument("--start", type=float, default=0.015, help="m under the ring where the fade begins")
    ap.add_argument("--full", type=float, default=0.07, help="m under the ring from where the chest colour is full")
    ap.add_argument("--ref", type=float, nargs=2, default=(0.14, 0.22), help="m under the ring: the chest colour")
    ap.add_argument("--pale-span", type=float, default=0.06, help="luma over the chest colour for a full fade")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    char = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_char")][0]
    me = char.data
    body_mat = len(me.materials) - 1
    mat, img = body_image(me)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    zmap, nymap = raster(me, body_mat, w, h, char.matrix_world)
    ring = a.ring_z
    ref = (zmap < ring - a.ref[0]) & (zmap > ring - a.ref[1]) & (nymap < -0.5)
    if ref.sum() < 50:
        raise SystemExit(f"only {int(ref.sum())} reference pixels")
    target = np.median(px[ref][:, :3], axis=0)
    luma = lambda c: c[..., 0] * 0.2126 + c[..., 1] * 0.7152 + c[..., 2] * 0.0722  # noqa: E731
    lt = float(luma(target))
    wz = np.where(np.isnan(zmap), 0.0, smooth(((ring - a.start) - np.nan_to_num(zmap)) / (a.full - a.start)))
    wz[np.isnan(zmap)] = 0.0
    pale = np.clip((luma(px[..., :3]) - lt) / a.pale_span, 0.0, 1.0)
    k = (wz * pale)[..., None]
    new = px.copy()
    new[..., :3] = px[..., :3] + k * (target[None, None, :] - px[..., :3])
    changed = int((k[..., 0] > 0.01).sum())
    img.pixels.foreach_set(new.ravel())
    img.update()
    png = out / f"{img.name}.png"  # the GLB names the image by its file: alien-package finds the albedo by name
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
    rep = {"blend": a.blend, "matrix_world": [list(r) for r in char.matrix_world], "material": mat.name,
           "image": img.name, "size": [w, h], "ring_z": ring,
           "start_m": a.start, "full_m": a.full, "ref_m": list(a.ref), "pale_span": a.pale_span,
           "target_rgb": [round(float(c), 4) for c in target], "pixels_changed": changed,
           "max_change": round(float(np.abs(new - px).max()), 4)}
    (out / "throat.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("THROAT", json.dumps(rep), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if e.code not in (0, None):
            print(f"FAILED: {e.code}", flush=True)
        raise
