"""The suit (art #439) spliced into the chameleon package's GLB, plain Python.

`tools/blender/suit_build.py` builds the suit and the axolotl's placed head on the package's body in headless Blender
and exports them with the armature (`suit_mesh.glb`). Blender's importer turns the bones' frames, so its bones never
reach the package: `splice` writes the package's own GLB (its nodes, skin, inverse bind matrices and clips byte for
byte) with the body's primitive replaced by the suit's (one primitive per material: suit_tint, suit_dark, suit_glow;
the joints mapped by name onto the package's skin) and the head's primitive replaced: the chameleon's by its own surface
re-weighted at the neck (its material kept; the package's when the export has no `head_chameleon`), the axolotl's
with the axolotl package's head material and its textures. `same_rig` proves the skeleton, the
inverse bind matrices and every clip's keys unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import _alien_hand4 as H
from . import _alien_package as P
from . import _ragdoll as R

# the glow rings' emission (art #439, Gate 2 step E): a real emitter, read by Godot as its emission energy
GLOW_STRENGTH = 8.0   # step X (the director: barely visible on the sheets; the concept's rings are bright): 0.55 cm bands
# GLOW_STRENGTH = 6.0   # step W (V's 4.5 still read as a thin dim white line): one 0.4-0.45 cm band, warmer, at T's 6
# GLOW_STRENGTH = 4.5   # step V (both critics: "a thin white line, no glow, trim not a light"): a warm light that
#                       blooms a little under the likeness glow, between U's 3.0 and T's 6.0 (E-T: 6.0)
SUIT_MATERIALS = {
    "suit_tint": {"pbrMetallicRoughness": {"baseColorFactor": [0.42, 0.045, 0.04, 1.0], "metallicFactor": 0.0,
                                           "roughnessFactor": 0.55}},
    "suit_dark": {"pbrMetallicRoughness": {"baseColorFactor": [0.032, 0.032, 0.036, 1.0], "metallicFactor": 0.0,
                                           "roughnessFactor": 0.6}},
    "suit_glove": {"pbrMetallicRoughness": {"baseColorFactor": [0.032, 0.032, 0.036, 1.0], "metallicFactor": 0.0,
                                            "roughnessFactor": 0.6}},
    "suit_pad": {"pbrMetallicRoughness": {"baseColorFactor": [0.05, 0.05, 0.054, 1.0], "metallicFactor": 0.0,
                                          "roughnessFactor": 0.5}},
    "suit_glow": {"pbrMetallicRoughness": {"baseColorFactor": [0.95, 0.72, 0.36, 1.0], "metallicFactor": 0.0,
                                           "roughnessFactor": 0.4}, "emissiveFactor": [1.0, 0.72, 0.38],
                  "extensions": {"KHR_materials_emissive_strength": {"emissiveStrength": GLOW_STRENGTH}}},
}
HEAD_TAG = "_static_skin"


def suit_materials(mesh_materials: list[dict]) -> dict[str, dict]:
    """The spliced suit materials: SUIT_MATERIALS, with suit_tint's base colour and roughness taken from the build's
    own export when it has them (step H: the spec's tint_rgb never reached the game GLB before)."""
    mats = json.loads(json.dumps(SUIT_MATERIALS))
    for name in ("suit_tint", "suit_glove", "suit_pad"):  # step L: the gloves' own charcoal too; R: the pads' grey
        own = next((m for m in mesh_materials if m.get("name") == name), None)
        pbr = (own or {}).get("pbrMetallicRoughness", {})
        if "baseColorFactor" in pbr:
            mats[name]["pbrMetallicRoughness"]["baseColorFactor"] = [round(float(c), 6) for c in pbr["baseColorFactor"]]
        if "roughnessFactor" in pbr:
            mats[name]["pbrMetallicRoughness"]["roughnessFactor"] = round(float(pbr["roughnessFactor"]), 6)
    return mats


def remap_weights(jts, wts, remap: list[int | None]) -> tuple[list, list]:
    """Joints mapped by name onto the package's skin; zero weights to joint 0; each row normalised."""
    new_j, new_w = [], []
    for jj, ww in zip(jts, wts):
        row_j, row_w = [], []
        for j, w in zip(jj, ww):
            if w <= 0.0:
                row_j.append(0)
                row_w.append(0.0)
                continue
            k = remap[int(j)]
            if k is None:
                raise ValueError(f"a weight on joint {int(j)}, which the package has not")
            row_j.append(k)
            row_w.append(float(w))
        tot = sum(row_w)
        new_j.append(tuple(row_j))
        new_w.append(tuple(x / tot for x in row_w) if tot > 0 else (1.0, 0.0, 0.0, 0.0))
    return new_j, new_w


def _prim(g: dict, out: bytearray, mg: dict, mb: bytes, prim: dict, names: list[str], material: int) -> dict:
    mnames = [mg["nodes"][j]["name"] for j in mg["skins"][0]["joints"]]
    remap = [names.index(n) if n in names else None for n in mnames]
    at = prim["attributes"]
    jts, wts = remap_weights(R.accessor(mg, mb, at["JOINTS_0"]), R.accessor(mg, mb, at["WEIGHTS_0"]), remap)
    attrs = {"POSITION": H._append(g, out, R.accessor(mg, mb, at["POSITION"]), "VEC3", 5126, 34962, minmax=True),
             "NORMAL": H._append(g, out, R.accessor(mg, mb, at["NORMAL"]), "VEC3", 5126, 34962)}
    if "TEXCOORD_0" in at:
        attrs["TEXCOORD_0"] = H._append(g, out, R.accessor(mg, mb, at["TEXCOORD_0"]), "VEC2", 5126, 34962)
    if "TANGENT" in at:
        attrs["TANGENT"] = H._append(g, out, R.accessor(mg, mb, at["TANGENT"]), "VEC4", 5126, 34962)
    attrs["JOINTS_0"] = H._append(g, out, jts, "VEC4", 5123, 34962)
    attrs["WEIGHTS_0"] = H._append(g, out, wts, "VEC4", 5126, 34962)
    idx = [v[0] for v in R.accessor(mg, mb, prim["indices"])]
    return {"attributes": attrs, "indices": H._append(g, out, idx, "SCALAR", 5125, 34963), "material": material,
            "mode": 4}


def copy_material(g: dict, out: bytearray, sg: dict, sb: bytes, mi: int) -> int:
    """Material mi of another GLB (sg, sb) appended to g with its textures, images and samplers."""
    done: dict[int, int] = {}

    def texture(ti: int) -> int:
        if ti in done:
            return done[ti]
        t = dict(sg["textures"][ti])
        if "sampler" in t:
            g.setdefault("samplers", []).append(dict(sg["samplers"][t["sampler"]]))
            t["sampler"] = len(g["samplers"]) - 1
        im = dict(sg["images"][t["source"]])
        v = sg["bufferViews"][im["bufferView"]]
        data = sb[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
        out.extend(b"\0" * (-len(out) % 4))
        g["bufferViews"].append({"buffer": 0, "byteOffset": len(out), "byteLength": len(data)})
        out.extend(data)
        im["bufferView"] = len(g["bufferViews"]) - 1
        g.setdefault("images", []).append(im)
        t["source"] = len(g["images"]) - 1
        g.setdefault("textures", []).append(t)
        done[ti] = len(g["textures"]) - 1
        return done[ti]

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k.endswith("Texture") and isinstance(v, dict) and "index" in v:
                    v["index"] = texture(v["index"])
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    m = json.loads(json.dumps(sg["materials"][mi]))
    walk(m)
    used = set(g.get("extensionsUsed", [])) | set(sg.get("extensionsUsed", []))
    if used:
        g["extensionsUsed"] = sorted(used)
    g["materials"].append(m)
    return len(g["materials"]) - 1


def splice(pkg: Path, mesh_glb: Path, dst: Path, head: str, axolotl_glb: Path | None = None) -> dict[str, Any]:
    """The package's GLB with the suit for its body; head 'chameleon' keeps the package's head, 'axolotl' takes the
    export's `axolotl_head` with the axolotl package's head material."""
    g, blob = R.read_glb(pkg)
    mg, mb = R.read_glb(mesh_glb)
    out = bytearray(blob)
    names = [g["nodes"][j]["name"] for j in g["skins"][0]["joints"]]
    mi, bpi = H.body_primitive(g)
    prims = g["meshes"][mi]["primitives"]
    hpi = next(i for i, p in enumerate(prims) if g["materials"][p["material"]].get("name", "").endswith(HEAD_TAG))
    mat_index: dict[str, int] = {}
    for name, m in suit_materials(mg.get("materials", [])).items():
        g["materials"].append({"name": name, **m})
        mat_index[name] = len(g["materials"]) - 1
    used = g.setdefault("extensionsUsed", [])
    if "KHR_materials_emissive_strength" not in used:
        used.append("KHR_materials_emissive_strength")
    new_prims, report = [], {"head": head, "primitives": {}}
    by_node = {n.get("name"): n for n in mg["nodes"]}
    suit_mesh = mg["meshes"][by_node["suit"]["mesh"]]
    if head == "chameleon":
        if "head_chameleon" in by_node:   # its neck re-weighted to Neck (art #439, Gate 2), its own material kept
            ch = mg["meshes"][by_node["head_chameleon"]["mesh"]]["primitives"][0]
            new_prims.append(_prim(g, out, mg, mb, ch, names, prims[hpi]["material"]))
            report["primitives"]["head_chameleon"] = mg["accessors"][ch["attributes"]["POSITION"]]["count"]
        else:
            new_prims.append(prims[hpi])
    else:
        if axolotl_glb is None:
            raise ValueError("the axolotl head needs the axolotl package's GLB for its material")
        ag, ab = R.read_glb(axolotl_glb)
        ami = next(i for i, m in enumerate(ag["materials"]) if m.get("name", "").endswith(HEAD_TAG))
        hm = copy_material(g, out, ag, ab, ami)
        ah = mg["meshes"][by_node["axolotl_head"]["mesh"]]["primitives"][0]
        new_prims.append(_prim(g, out, mg, mb, ah, names, hm))
        report["primitives"]["axolotl_head"] = mg["accessors"][ah["attributes"]["POSITION"]]["count"]
    if "neck_skin" in by_node:            # step I: body A's own neck skin over the ring, the body's own material
        ns = mg["meshes"][by_node["neck_skin"]["mesh"]]["primitives"][0]
        new_prims.append(_prim(g, out, mg, mb, ns, names, prims[bpi]["material"]))
        report["primitives"]["neck_skin"] = mg["accessors"][ns["attributes"]["POSITION"]]["count"]
    for p in suit_mesh["primitives"]:
        mname = mg["materials"][p["material"]]["name"]
        if mname not in mat_index:
            raise ValueError(f"the suit's primitive has material {mname!r}, not one of {sorted(mat_index)}")
        new_prims.append(_prim(g, out, mg, mb, p, names, mat_index[mname]))
        report["primitives"][mname] = mg["accessors"][p["attributes"]["POSITION"]]["count"]
    g["meshes"][mi]["primitives"] = new_prims
    g["meshes"][mi]["name"] = f"suit_{head}"
    for n in g["nodes"]:
        if n.get("mesh") == mi:
            n["name"] = f"suit_{head}"
    gc, bc, _ = P.clean(g, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(P.glb_bytes(gc, bc))
    report["glb"] = dst.as_posix()
    report["bytes"] = dst.stat().st_size
    return report


def same_rig(pkg: Path, dst: Path) -> dict[str, Any]:
    """The skeleton (every joint node's name, parent, translation, rotation, scale), the inverse bind matrices and
    every clip's channels (target, path, interpolation, times, values) of dst against the package's."""
    a, ab = R.read_glb(pkg)
    b, bb = R.read_glb(dst)
    fails: list[str] = []

    def joints(g):
        return [g["nodes"][j] for j in g["skins"][0]["joints"]]

    ja, jb = joints(a), joints(b)
    if [n["name"] for n in ja] != [n["name"] for n in jb]:
        fails.append("the skin's joints differ")
    else:
        for x, y in zip(ja, jb):
            for k in ("translation", "rotation", "scale"):
                if x.get(k) != y.get(k):
                    fails.append(f"{x['name']}.{k}")
            ca = sorted(a["nodes"][c]["name"] for c in x.get("children", []) if "name" in a["nodes"][c])
            cb = sorted(b["nodes"][c]["name"] for c in y.get("children", []) if "name" in b["nodes"][c])
            if ca != cb:
                fails.append(f"{x['name']}.children")
    if R.accessor(a, ab, a["skins"][0]["inverseBindMatrices"]) != R.accessor(b, bb, b["skins"][0]["inverseBindMatrices"]):
        fails.append("inverse bind matrices")
    clips = 0
    keys = 0
    an = {x["name"]: x for x in a.get("animations", [])}
    bn = {x["name"]: x for x in b.get("animations", [])}
    if sorted(an) != sorted(bn):
        fails.append("clip names")
    for name in sorted(set(an) & set(bn)):
        x, y = an[name], bn[name]
        rows = []
        for g, gb, anim in ((a, ab, x), (b, bb, y)):
            r = []
            for ch in anim["channels"]:
                s = anim["samplers"][ch["sampler"]]
                r.append((g["nodes"][ch["target"]["node"]]["name"], ch["target"]["path"],
                          s.get("interpolation", "LINEAR"), R.accessor(g, gb, s["input"]),
                          R.accessor(g, gb, s["output"])))
            rows.append(sorted(r, key=lambda t: (t[0], t[1])))
        if rows[0] != rows[1]:
            fails.append(f"clip {name}")
        clips += 1
        keys += sum(len(r[4]) for r in rows[0])
    return {"ok": not fails, "fails": fails, "joints": len(jb), "clips": clips, "keys": keys}
