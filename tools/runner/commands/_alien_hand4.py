"""The four-digit hand spliced into a packaged alien GLB (art#431), plain Python.

`tools/blender/alien_hand4.py` builds the new hand on the package's body in headless Blender and exports the
armature and the skin alone (`hand4_mesh.glb`) with the four digits' new joint positions (`hand4.json`, glTF
space). Blender's importer turns the bones' frames (its bone heuristic), so its bones are never exported into the
package: this module writes the package's own GLB with

- the body's primitive (the material named `*_body_skin`) replaced by the export's: positions, normals, UVs,
  tangents, weights, and the joints mapped by name onto the package's skin; the head's primitive, the images, the
  materials and every clip's rotation keys kept byte for byte;
- the Index, Middle, Ring and Thumb chains' joints moved to the design's joints: each joint keeps its rest rotation
  (so every rotation key of every clip turns the new finger about the same axes, in its parent's frame, as it
  turned the old one: the clips' fists, curls and spreads mean what they meant), only its translation changes (the
  new position in its parent's rest frame); each clip's translation keys on those joints move by the same step;
  their inverse bind matrices are the new rest's inverse;
- the Little chain kept as it was, with no vertex weighted to it (the contract's `fingers_unweighted`).

`check` proves it on the written GLB: the skin's joints and the clips' channels as the package's, no weight on a
Little bone, the moved joints' rotations unchanged, every inverse bind matrix the rest's inverse, the unchanged body
vertices (away from both hands) where the package had them.
"""

from __future__ import annotations

import json
import math
import re
import struct
from pathlib import Path
from typing import Any

from . import _alien_package as P
from . import _alien_posture as A
from . import _ragdoll as R

CHAINS = {"Index": ("Proximal", "Intermediate", "Distal"), "Middle": ("Proximal", "Intermediate", "Distal"),
          "Ring": ("Proximal", "Intermediate", "Distal"), "Thumb": ("Metacarpal", "Proximal", "Distal")}
SIDES = ("Left", "Right")
MOVED = tuple(s + c + p for s in SIDES for c, ps in CHAINS.items() for p in ps)
LITTLE = tuple(s + "Little" + p for s in SIDES for p in ("Proximal", "Intermediate", "Distal"))
# the joints whose rest frames turn onto the new fingers (new_rest): the three fingers, the thumb kept as it was (its
# grips are tuned to its old frames, the first-person rig's)
ALIGNED = tuple(s + c + p for s in SIDES for c in ("Index", "Middle", "Ring") for p in CHAINS[c])
BODY_TAG = "_body_skin"


def body_primitive(gltf: dict[str, Any]) -> tuple[int, int]:
    """(mesh, primitive) index of the body's skin: the primitive whose material ends in `_body_skin`."""
    for mi, mesh in enumerate(gltf["meshes"]):
        for pi, prim in enumerate(mesh["primitives"]):
            name = gltf["materials"][prim["material"]].get("name", "") if "material" in prim else ""
            if name.endswith(BODY_TAG):
                return mi, pi
    raise ValueError("no primitive with a *_body_skin material")


def _append(gltf: dict[str, Any], blob: bytearray, values, kind: str, ctype: int, target: int | None = None,
            minmax: bool = False, normalized: bool = False) -> int:
    code = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}[ctype]
    blob.extend(b"\0" * (-len(blob) % 4))
    start = len(blob)
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[kind]
    fmt = "<" + code * width
    for v in values:
        blob.extend(struct.pack(fmt, *(v if width > 1 else (v,) if not isinstance(v, (tuple, list)) else v)))
    view: dict[str, Any] = {"buffer": 0, "byteOffset": start, "byteLength": len(blob) - start}
    if target is not None:
        view["target"] = target
    gltf["bufferViews"].append(view)
    acc: dict[str, Any] = {"bufferView": len(gltf["bufferViews"]) - 1, "componentType": ctype, "count": len(values),
                           "type": kind}
    if normalized:
        acc["normalized"] = True
    if minmax:
        cols = list(zip(*values))
        acc["min"], acc["max"] = [min(c) for c in cols], [max(c) for c in cols]
    gltf["accessors"].append(acc)
    return len(gltf["accessors"]) - 1


def _inv(m: list[list[float]]) -> list[list[float]]:
    return R.rigid_inverse(m)


def _col_major(m: list[list[float]]) -> tuple[float, ...]:
    return tuple(m[r][c] for c in range(4) for r in range(4))


def _from_col_major(v) -> list[list[float]]:
    return [[v[c * 4 + r] for c in range(4)] for r in range(4)]


def new_rest(rig: A.Rig, joints: dict[str, list[float]], align: tuple[str, ...] = ()) -> tuple[dict, dict, dict]:
    """The new rest: per moved joint (and any joint whose parent moved) its translation, its new position (or its old
    world position, kept) in its parent's new rest frame; per joint in `align` a rotation whose Y runs along
    its new bone (to its child joint; a Distal along its parent's bone), turned from the old by the least angle, so its
    curl axis (X) lies square to the new finger. Returns (translations, rotations, G): G per aligned joint the turn
    from its old rest frame to its new one in its own frame (world rest' = world rest * G)."""
    rest = {n: list(v) for n, v in rig.rest.items()}
    w = rig.fk(rest)
    pos = {n: tuple(joints[n]) if n in joints else w[n][0] for n in rig.order}
    kids: dict[str, list[str]] = {}
    for n in rig.order:
        if rig.parents[n]:
            kids.setdefault(rig.parents[n], []).append(n)
    G: dict[str, tuple] = {}
    wrot: dict[str, tuple] = {}
    for n in rig.order:
        wq = w[n][1]
        if n in align:
            child = next((c for c in kids.get(n, []) if c in joints), None)
            d = A.sub(pos[child], pos[n]) if child else A.sub(pos[n], pos[rig.parents[n]])
            local = A.q_rot(A.q_inv(wq), A.unit(d))
            G[n] = A.q_between((0.0, 1.0, 0.0), local)
            wq = A.q_norm(A.q_mul(wq, G[n]))
        wrot[n] = wq
    trans, rots = {}, {}
    for n in rig.order:
        p = rig.parents[n]
        if p is None:
            continue
        if n in align or p in align:
            rots[n] = A.q_norm(A.q_mul(A.q_inv(wrot[p]), wrot[n]))
        if n in joints or p in joints or p in align:
            trans[n] = A.q_rot(A.q_inv(wrot[p]), A.sub(pos[n], pos[p]))
    return trans, rots, G


def splice(src: Path, mesh_glb: Path, joints_json: Path, dst: Path, align: tuple[str, ...] = ALIGNED) -> dict[str, Any]:
    gltf, blob = R.read_glb(src)
    mg, mb = R.read_glb(mesh_glb)
    data = json.loads(joints_json.read_text(encoding="utf-8"))
    joints = {n: v for n, v in data["joints_gltf"].items() if n in MOVED}
    missing = sorted(set(MOVED) - set(joints))
    if missing:
        raise ValueError(f"{joints_json}: no new position for {missing}")
    rig = A.Rig(gltf)
    out = bytearray(blob)
    report: dict[str, Any] = {"source": src.as_posix(), "mesh": mesh_glb.as_posix()}

    # --- the joints: rests, inverse bind matrices, keys
    tnew, rnew, G = new_rest(rig, joints, align)
    skin = gltf["skins"][0]
    names = [gltf["nodes"][j]["name"] for j in skin["joints"]]
    frame = {n: list(v) for n, v in rig.rest.items()}
    for n, t in tnew.items():
        frame[n][0] = t
    for n, q in rnew.items():
        frame[n][1] = q
    wn = rig.fk(frame)
    ibm_old = R.accessor(gltf, blob, skin["inverseBindMatrices"])
    ibm = []
    worst_ibm = 0.0
    w_old = rig.fk({n: list(v) for n, v in rig.rest.items()})
    changed = set(tnew) | set(rnew)
    for i, n in enumerate(names):
        m_old = R.mat(w_old[n][0], w_old[n][1])
        check = R.mul(_from_col_major(ibm_old[i]), m_old)
        worst_ibm = max(worst_ibm, max(abs(check[r][c] - (1.0 if r == c else 0.0)) for r in range(4) for c in range(4)))
        ibm.append(_col_major(_inv(R.mat(wn[n][0], wn[n][1]))) if n in changed else tuple(ibm_old[i]))
    if worst_ibm > 1e-3:
        raise ValueError(f"the package's inverse bind matrices are not its rest's inverse ({worst_ibm:.2e}): "
                         "the splice assumes the bind pose is the rest")
    skin["inverseBindMatrices"] = _append(gltf, out, ibm, "MAT4", 5126)
    for n in changed:
        gltf["nodes"][rig.index[n]]["translation"] = [float(x) for x in frame[n][0]]
        gltf["nodes"][rig.index[n]]["rotation"] = [float(x) for x in frame[n][1]]
    ident = (0.0, 0.0, 0.0, 1.0)
    moved_t = moved_r = 0
    for anim in gltf.get("animations", []):
        for ch in anim["channels"]:
            name = gltf["nodes"][ch["target"]["node"]]["name"]
            path = ch["target"]["path"]
            if name not in changed or path not in ("translation", "rotation"):
                continue
            gp = G.get(rig.parents[name], ident)
            if anim["samplers"][ch["sampler"]].get("interpolation", "LINEAR") not in ("LINEAR", "STEP"):
                raise ValueError(f"{anim['name']}: {name}'s {path} is not LINEAR or STEP (a cubic spline's tangents "
                                 "cannot be carried over as keys)")
            if path == "translation":
                t0 = rig.rest[name][0]
                vals = [A.add(A.q_rot(A.q_inv(gp), A.sub(v, t0)), frame[name][0])
                        for v in R.accessor(gltf, blob, anim["samplers"][ch["sampler"]]["output"])]
                kind = "VEC3"
                moved_t += 1
            else:
                if name not in G and rig.parents[name] not in G:
                    continue
                gn = G.get(name, ident)
                vals = [A.q_norm(A.q_mul(A.q_mul(A.q_inv(gp), tuple(v)), gn))
                        for v in R.accessor(gltf, blob, anim["samplers"][ch["sampler"]]["output"])]
                kind = "VEC4"
                moved_r += 1
            s = anim["samplers"][ch["sampler"]]
            if sum(1 for c in anim["channels"] if c["sampler"] == ch["sampler"]) > 1:
                anim["samplers"].append(dict(s))
                ch["sampler"] = len(anim["samplers"]) - 1
                s = anim["samplers"][-1]
            s["output"] = _append(gltf, out, vals, kind, 5126)
    report["joints_moved"] = {n: round(A.length(A.sub(wn[n][0], w_old[n][0])) * 1000.0, 1) for n in MOVED}
    report["frames_aligned_deg"] = {n: round(2.0 * math.degrees(math.acos(min(1.0, abs(q[3])))), 1)
                                    for n, q in G.items()}
    report["translation_channels_moved"] = moved_t
    report["rotation_channels_turned"] = moved_r
    report["package_ibm_rest_error"] = worst_ibm
    report["aligned"] = list(align)

    # --- the body's primitive
    mi, pi = body_primitive(gltf)
    mmi, mpi = body_primitive(mg)
    src_prim = mg["meshes"][mmi]["primitives"][mpi]
    mnames = [mg["nodes"][j]["name"] for j in mg["skins"][0]["joints"]]
    remap = []
    for n in mnames:
        if n not in names:
            remap.append(None)
        else:
            remap.append(names.index(n))
    attrs = src_prim["attributes"]
    need = ("POSITION", "NORMAL", "TEXCOORD_0", "TANGENT", "JOINTS_0", "WEIGHTS_0")
    lacking = [a for a in need if a not in attrs]
    if lacking:
        raise ValueError(f"{mesh_glb}: the body's primitive lacks {lacking}")
    pos = R.accessor(mg, mb, attrs["POSITION"])
    nrm = R.accessor(mg, mb, attrs["NORMAL"])
    uv = R.accessor(mg, mb, attrs["TEXCOORD_0"])
    tan = R.accessor(mg, mb, attrs["TANGENT"])
    jts = R.accessor(mg, mb, attrs["JOINTS_0"])
    wts = R.accessor(mg, mb, attrs["WEIGHTS_0"])
    idx = [v[0] for v in R.accessor(mg, mb, src_prim["indices"])]
    little = {names.index(n) for n in LITTLE if n in names}
    new_j, new_w = [], []
    unmapped = 0
    for jj, ww in zip(jts, wts):
        row_j, row_w = [], []
        for j, w in zip(jj, ww):
            if w <= 0.0:
                row_j.append(0)
                row_w.append(0.0)
                continue
            k = remap[int(j)]
            if k is None:
                unmapped += 1
                k = 0
            row_j.append(k)
            row_w.append(float(w))
        tot = sum(row_w)
        new_j.append(tuple(row_j))
        new_w.append(tuple(x / tot for x in row_w) if tot > 0 else (1.0, 0.0, 0.0, 0.0))
    if unmapped:
        raise ValueError(f"{unmapped} weights on joints the package has not")
    on_little = sum(1 for jj, ww in zip(new_j, new_w) for j, w in zip(jj, ww) if w > 0 and j in little)
    prim = gltf["meshes"][mi]["primitives"][pi]
    prim["attributes"] = {
        "POSITION": _append(gltf, out, pos, "VEC3", 5126, 34962, minmax=True),
        "NORMAL": _append(gltf, out, nrm, "VEC3", 5126, 34962),
        "TEXCOORD_0": _append(gltf, out, uv, "VEC2", 5126, 34962),
        "TANGENT": _append(gltf, out, tan, "VEC4", 5126, 34962),
        "JOINTS_0": _append(gltf, out, new_j, "VEC4", 5123, 34962),
        "WEIGHTS_0": _append(gltf, out, new_w, "VEC4", 5126, 34962),
    }
    prim["indices"] = _append(gltf, out, idx, "SCALAR", 5125, 34963)
    report["body"] = {"vertices": len(pos), "triangles": len(idx) // 3, "weights_on_little": on_little}
    g, b, _ = P.clean(gltf, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(P.glb_bytes(g, b))
    report["glb"] = dst.as_posix()
    report["bytes"] = dst.stat().st_size
    return report


FINGER = re.compile(r"(Thumb|Index|Middle|Ring|Little)(Metacarpal|Proximal|Intermediate|Distal)$")
ARMS = ("LeftUpperArm", "RightUpperArm")


def keep_body(src: Path, graded: Path, dst: Path, arm_clips: tuple[str, ...] = ()) -> dict[str, Any]:
    """The grips' GLB with every channel but the fingers' put back from src, the spliced GLB, key for key: alien-grips
    closes each loop on its first key, which moved the Idle's legs and hips by up to 0.1 mm and 0.1 degrees where its
    last key was not quite its first. The upper arms stay as the grips left them in arm_clips (Talk's hands kept apart,
    the jumps' fingers out of the thighs). Writes dst; returns per clip the channels put back and their largest
    change (a quaternion's or a translation's component)."""
    g0, b0 = R.read_glb(src)
    g1, b1 = R.read_glb(graded)
    out = bytearray(b1)
    before = {a["name"]: a for a in g0.get("animations", [])}
    report: dict[str, Any] = {}
    for anim in g1.get("animations", []):
        a0 = before.get(anim["name"])
        if a0 is None:
            raise ValueError(f"{anim['name']}: not in {src.name}")
        old = {(g0["nodes"][c["target"]["node"]]["name"], c["target"]["path"]): a0["samplers"][c["sampler"]]
               for c in a0["channels"]}
        put, worst = 0, 0.0
        for ch in anim["channels"]:
            name, path = g1["nodes"][ch["target"]["node"]]["name"], ch["target"]["path"]
            if FINGER.search(name) or (anim["name"] in arm_clips and name in ARMS):
                continue
            s0 = old.get((name, path))
            if s0 is None:
                raise ValueError(f"{anim['name']}: {name}'s {path} is not in {src.name}")
            s1 = anim["samplers"][ch["sampler"]]
            t0, v0 = R.accessor(g0, b0, s0["input"]), R.accessor(g0, b0, s0["output"])
            t1, v1 = R.accessor(g1, b1, s1["input"]), R.accessor(g1, b1, s1["output"])
            if t0 == t1 and v0 == v1 and s0.get("interpolation") == s1.get("interpolation"):
                continue
            if len(v0) == len(v1):
                worst = max(worst, max((abs(x - y) for p, q in zip(v0, v1) for x, y in zip(p, q)), default=0.0))
            kind = {3: "VEC3", 4: "VEC4"}[len(v0[0])]
            anim["samplers"].append({"input": _append(g1, out, t0, "SCALAR", 5126, minmax=True),
                                     "output": _append(g1, out, v0, kind, 5126),
                                     "interpolation": s0.get("interpolation", "LINEAR")})
            ch["sampler"] = len(anim["samplers"]) - 1
            put += 1
        if put:
            report[anim["name"]] = {"channels_put_back": put, "largest_change": round(worst, 7)}
    g, b, _ = P.clean(g1, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(P.glb_bytes(g, b))
    return report


def check(src: Path, dst: Path, hand_radius_m: float = 0.32) -> dict[str, Any]:
    """The written GLB against the package it came from (the module's docstring); `ok` false on a failure."""
    g0, b0 = R.read_glb(src)
    g1, b1 = R.read_glb(dst)
    r0, r1 = A.Rig(g0), A.Rig(g1)
    fails = []
    n0 = [g0["nodes"][j]["name"] for j in g0["skins"][0]["joints"]]
    n1 = [g1["nodes"][j]["name"] for j in g1["skins"][0]["joints"]]
    if n0 != n1:
        fails.append("the skin's joints differ")
    w0r = r0.fk({n: list(v) for n, v in r0.rest.items()})
    w1r = r1.fk({n: list(v) for n, v in r1.rest.items()})
    # each joint's turn from its old rest frame to its new one (world rest' = world rest * G): only the aligned
    # fingers' may turn, and theirs must lay Y along the new bone
    G = {n: A.q_norm(A.q_mul(A.q_inv(w0r[n][1]), w1r[n][1])) for n in r1.index}
    aligned_off = 0.0
    for n, g in G.items():
        turned = 2.0 * math.degrees(math.acos(min(1.0, abs(g[3]))))
        if n not in ALIGNED and turned > 1e-3:
            fails.append(f"{n}: rest frame turned {turned:.3f} degrees")
        if n in ALIGNED and turned > 1e-3:
            kid = next((c for c in r1.order if r1.parents[c] == n and c in MOVED), None)
            d = A.sub(w1r[kid][0], w1r[n][0]) if kid else A.sub(w1r[n][0], w1r[r1.parents[n]][0])
            y = A.q_rot(w1r[n][1], (0.0, 1.0, 0.0))
            aligned_off = max(aligned_off, math.degrees(math.acos(max(-1.0, min(1.0, A.dot(A.unit(d), y))))))
    if aligned_off > 0.5:
        fails.append(f"an aligned finger's frame is {aligned_off:.2f} degrees off its bone")
    c0 = {(a["name"], g0["nodes"][c["target"]["node"]]["name"], c["target"]["path"]) for a in g0.get("animations", [])
          for c in a["channels"]}
    c1 = {(a["name"], g1["nodes"][c["target"]["node"]]["name"], c["target"]["path"]) for a in g1.get("animations", [])
          for c in a["channels"]}
    if c0 != c1:
        fails.append("the clips' channels differ")
    # rotation keys: the old ones, carried over a turned rest frame (k' = Gp^-1 k Gn: the bones move as they did)
    rot_diff = trans_diff = 0.0
    ident = (0.0, 0.0, 0.0, 1.0)
    for a0, a1 in zip(g0.get("animations", []), g1.get("animations", [])):
        for ch0, ch1 in zip(a0["channels"], a1["channels"]):
            n = g1["nodes"][ch1["target"]["node"]]["name"]
            if ch0["target"]["path"] == "translation":
                # translation keys: the old ones moved with the joint, t' = Gp^-1 (t - t0) + t0' (rest t0, t0')
                gp = G.get(r1.parents.get(n) or "", ident)
                t0, t1 = r0.rest[n][0], r1.rest[n][0]
                v0 = R.accessor(g0, b0, a0["samplers"][ch0["sampler"]]["output"])
                v1 = R.accessor(g1, b1, a1["samplers"][ch1["sampler"]]["output"])
                if len(v0) != len(v1):
                    fails.append(f"{a1['name']}: {n}'s translation has {len(v1)} keys, was {len(v0)}")
                    continue
                for p, q in zip(v0, v1):
                    want = A.add(A.q_rot(A.q_inv(gp), A.sub(p, t0)), t1)
                    trans_diff = max(trans_diff, max(abs(x - y) for x, y in zip(want, q)))
                continue
            if ch0["target"]["path"] != "rotation":
                continue
            gp, gn = G.get(r1.parents.get(n) or "", ident), G.get(n, ident)
            v0 = R.accessor(g0, b0, a0["samplers"][ch0["sampler"]]["output"])
            v1 = R.accessor(g1, b1, a1["samplers"][ch1["sampler"]]["output"])
            if len(v0) != len(v1):
                fails.append(f"{a1['name']}: {n}'s rotation has {len(v1)} keys, was {len(v0)}")
                continue
            for p, q in zip(v0, v1):
                want = A.q_mul(A.q_mul(A.q_inv(gp), tuple(p)), gn)
                rot_diff = max(rot_diff, min(max(abs(x - y) for x, y in zip(want, q)),
                                             max(abs(x + y) for x, y in zip(want, q))))
    if rot_diff > 1e-5:
        fails.append(f"rotation keys changed ({rot_diff:.2e} off the old ones carried over, per component)")
    if trans_diff > 1e-5:
        fails.append(f"translation keys changed ({trans_diff * 1000:.3f} mm off the old ones moved with the joint)")
    # inverse bind matrices against the rest
    skin = g1["skins"][0]
    ibm = R.accessor(g1, b1, skin["inverseBindMatrices"])
    w = r1.fk({n: list(v) for n, v in r1.rest.items()})
    worst = 0.0
    for i, n in enumerate(n1):
        m = R.mul(_from_col_major(ibm[i]), R.mat(w[n][0], w[n][1]))
        worst = max(worst, max(abs(m[r][c] - (1.0 if r == c else 0.0)) for r in range(4) for c in range(4)))
    if worst > 1e-4:
        fails.append(f"an inverse bind matrix is not its rest's inverse ({worst:.2e})")
    # no weight on Little, the unchanged body where it was
    mi, pi = body_primitive(g1)
    prim = g1["meshes"][mi]["primitives"][pi]
    jts = R.accessor(g1, b1, prim["attributes"]["JOINTS_0"])
    wts = R.accessor(g1, b1, prim["attributes"]["WEIGHTS_0"])
    little = {n1.index(n) for n in LITTLE}
    on_little = sum(1 for jj, ww in zip(jts, wts) for j, x in zip(jj, ww) if x > 0 and j in little)
    if on_little:
        fails.append(f"{on_little} weights on the Little chain")
    w0 = r0.fk({n: list(v) for n, v in r0.rest.items()})
    hands = [w0[s + "Hand"][0] for s in SIDES]
    m0, p0 = body_primitive(g0)
    old = R.accessor(g0, b0, g0["meshes"][m0]["primitives"][p0]["attributes"]["POSITION"])
    new = R.accessor(g1, b1, prim["attributes"]["POSITION"])

    def key(p):
        return (round(p[0] / 0.01), round(p[1] / 0.01), round(p[2] / 0.01))

    grid: dict[tuple, list] = {}
    for p in new:
        grid.setdefault(key(p), []).append(p)
    far = 0.0
    counted = 0
    for p in old:
        if min(A.length(A.sub(p, h)) for h in hands) < hand_radius_m:
            continue
        k = key(p)
        best = min((A.length(A.sub(p, q)) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                    for q in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), [])), default=1.0)
        far = max(far, best)
        counted += 1
    if far > 1e-4:
        fails.append(f"a body vertex away from the hands moved {far * 1000:.2f} mm")
    return {"ok": not fails, "fails": fails, "rotation_key_change": rot_diff, "translation_key_change": trans_diff,
            "ibm_error": worst,
            "aligned_frames_off_deg": round(aligned_off, 4),
            "weights_on_little": on_little, "body_far_from_hands_moved_mm": round(far * 1000.0, 4),
            "body_vertices_checked": counted}
