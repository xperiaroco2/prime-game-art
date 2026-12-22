"""The recovered aliens under the approved static look (art #393; the look of art #196, char_shots.gd): plain-Python
driver. Takes each character's GLB (one skinned mesh, `<name>_static_skin` and `<name>_body_skin`), extracts its
embedded images, stands in for the sidecar maps lost with D: (2026-11-18, #136), stages the GLBs, runs
godot/alien/look_shots.gd in the runner's off-screen window and encodes the videos with Blender's FFmpeg.

    $PYTHON_BIN tools/blender/alien_look_run.py --glb chameleon=<glb> --glb axolotl=<glb> --out <dir>
        [--shots default|<json file>] [--only NAMES]

The sidecar maps (char_shots.gd's head job) and what stands in for each when only the GLB is left:
- mask (R the skin tint mask, G roughness, B the subsurface and sheen weight): G from the GLB's own `<name>_mask`
  image (the head material's metallicRoughness texture). Its R and B are lost there: Blender's glTF export wrote 255
  into both (a metallicRoughness texture has no use for them), so the look read the eyes as skin and drew them pale,
  with the skin's subsurface and sheen and no wet coat (art #450). The eyes survive in `<name>_coat` (the clear coat,
  R 255 on the eyes: the build saved it as 1 - the skin mask), so R and B are 255 - coat R (`head_mask`);
- body mask: R 1 (all skin) and the head mask's median G and B over its skin texels (the build took the median at
  the neck cut, alien_char_build.py);
- detail (R cavity, G thinness, B flush, A the limbal ring) and the body's: a constant [1, 0, 0, 0] (no crease, thick:
  no transmission, no flush, no painted limbal ring); the shader's white default would read the whole skin as thin;
- accent, gill, body accent and the regions' bases: none (black; every base the skin's), so the build's own paint
  (preset 0, the identity recolour) is exact and the colour presets are not available;
- base skin: the body albedo's median (the body was painted from the head's skin base);
- the alive levers: alien_static_review.PICK through column F (the static_v5 pick without a build's pick.json);
- the studio HDRI: missing, so char_shots.gd's procedural sky stands in.
Writes <out>/<shot>.png, <out>/mp4/<shot>.mp4, looks.json and inputs.json. Long: run it in the background.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "blender"))
from runner import blender, common  # noqa: E402
from runner.commands import _godot, _likeness_img  # noqa: E402

DETAIL = [1.0, 0.0, 0.0, 0.0]
DEFAULT_SHOTS = [
    {"name": "chameleon_idle_front", "char": "chameleon", "kind": "sheet", "clip": "Idle", "yaw": 0},
    {"name": "chameleon_jog_34", "char": "chameleon", "kind": "sheet", "clip": "Jog_Fwd", "yaw": 35},
    {"name": "chameleon_walk_side", "char": "chameleon", "kind": "sheet", "clip": "Walk", "yaw": 90},
    {"name": "chameleon_jog_back", "char": "chameleon", "kind": "sheet", "clip": "Jog_Fwd", "yaw": 180},
    {"name": "chameleon_turn", "char": "chameleon", "kind": "turn", "clip": "Idle"},
    {"name": "axolotl_idle_34", "char": "axolotl", "kind": "sheet", "clip": "Idle", "yaw": 35},
    {"name": "axolotl_jog_34", "char": "axolotl", "kind": "sheet", "clip": "Jog_Fwd", "yaw": 35},
    {"name": "axolotl_turn", "char": "axolotl", "kind": "turn", "clip": "Idle"},
    {"name": "chameleon_jog", "char": "chameleon", "kind": "video", "clip": "Jog_Fwd", "yaw": 35},
    {"name": "chameleon_idle", "char": "chameleon", "kind": "video", "clip": "Idle", "yaw": 35},
    {"name": "chameleon_thigh_diag", "char": "chameleon", "kind": "diag", "clip": "Idle"},
]


def glb_images(path: Path) -> dict[str, bytes]:
    """The GLB's embedded images by name (their bytes as stored)."""
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + n])
    base = 20 + n + 8
    out = {}
    for i, im in enumerate(gltf.get("images", [])):
        if "bufferView" not in im or im.get("mimeType", "image/png") != "image/png":
            continue   # only embedded PNGs (the recovered aliens' kind); png_pixels reads nothing else
        bv = gltf["bufferViews"][im["bufferView"]]
        s = base + bv.get("byteOffset", 0)
        out[im.get("name", f"image_{i}")] = data[s:s + bv["byteLength"]]
    return out


def png_pixels(png: bytes) -> tuple[int, int, int, bytes]:
    """An 8-bit RGB or RGBA PNG (not interlaced) as (width, height, channels, raw pixel bytes)."""
    i, idat, w, h, ch = 8, b"", 0, 0, 0
    while i < len(png):
        n, kind = struct.unpack(">I4s", png[i:i + 8])
        body = png[i + 8:i + 8 + n]
        i += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            if depth != 8 or ctype not in (2, 6) or body[12] != 0:
                raise ValueError(f"only 8-bit RGB/RGBA non-interlaced PNGs (depth {depth}, type {ctype})")
            ch = 3 if ctype == 2 else 4
        elif kind == b"IDAT":
            idat += body
    raw = zlib.decompress(idat)
    stride = w * ch
    out = bytearray()
    prev = bytearray(stride)
    p = 0
    for _ in range(h):
        f = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if f == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif f:
            for x in range(stride):
                a = line[x - ch] if x >= ch else 0
                b = prev[x]
                c = prev[x - ch] if x >= ch else 0
                if f == 1:
                    line[x] = (line[x] + a) & 255
                elif f == 3:
                    line[x] = (line[x] + (a + b) // 2) & 255
                else:
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return w, h, ch, bytes(out)


def head_mask(mask_png: bytes, coat_png: bytes) -> bytes:
    """The head's mask PNG as the build had it: R (1 skin, 0 the eyes) and B (the subsurface and sheen weight) from the
    coat map's R (1 on the eyes), G (roughness) from the GLB's mask (art #450). The build's B was also 20 % lower on
    the lips; that is lost."""
    w, h, ch, mask = png_pixels(mask_png)
    cw, chh, cch, coat = png_pixels(coat_png)
    if (cw, chh) != (w, h):
        raise ValueError(f"the coat map is {cw}x{chh}, the mask {w}x{h}")
    skin = coat[0::cch].translate(bytes(255 - v for v in range(256)))
    if min(skin) > 0:
        raise ValueError("the coat map has no eye texel (R 255): the look would draw the eyes as skin")
    out = bytearray(3 * w * h)
    out[0::3], out[1::3], out[2::3] = skin, mask[1::ch], skin
    return _likeness_img.png_bytes(_likeness_img.Img(w, h, out))


def png_rgba(w: int, h: int, px: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\0" + px[y * 4 * w:(y + 1) * 4 * w] for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def texels(w: int, h: int, tri: tuple):
    """(index, barycentric weights, inside) of every texel a UV triangle covers, and of those within about a texel."""
    (ax, ay), (bx, by), (cx, cy) = [(u * w - 0.5, v * h - 0.5) for _, (u, v) in tri]
    area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
    if abs(area) < 1e-9:
        return
    for py in range(max(int(min(ay, by, cy)) - 1, 0), min(int(max(ay, by, cy)) + 2, h - 1) + 1):
        for px in range(max(int(min(ax, bx, cx)) - 1, 0), min(int(max(ax, bx, cx)) + 2, w - 1) + 1):
            q = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / area
            r = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / area
            k = [min(max(v, 0.0), 1.0) for v in (1 - q - r, q, r)]  # a texel just outside takes the edge's values
            t = sum(k)
            k = [v / t for v in k]
            nx, ny = (sum(a * b for a, b in zip(k, c)) for c in ((ax, bx, cx), (ay, by, cy)))
            if (nx - px) ** 2 + (ny - py) ** 2 <= 2.0:
                yield py * w + px, k, min(1 - q - r, q, r) > -1e-6


def covered(w: int, h: int, tris: list) -> bytearray:
    """1 on every texel inside a triangle: a neighbour island's margin must not write there."""
    out = bytearray(w * h)
    for t in tris:
        for i, _, inside in texels(w, h, t):
            if inside:
                out[i] = 1
    return out


def pit_alpha(w: int, h: int, tris: list, own: bytes, box: dict) -> bytearray:
    """The mask's alpha: 255, down to 0 on the texels deep inside a pit (the nostrils). tris: ((position, uv) x 3) in
    metres; own: covered() of the whole mesh; box: |x| and y ranges, the front surface there as z = z0 + slope * (y - y0), and the depths behind it
    (from, to) between which a texel goes from open to dark."""
    out = bytearray(b"\xff" * (w * h))
    (x0, x1), (y0, y1), (d0, d1) = box["x"], box["y"], box["depth"]
    for t in tris:
        if not all(x0 <= abs(p[0]) <= x1 and y0 <= p[1] <= y1 for p, _ in t):
            continue
        dep = [box["z0"] + box["slope"] * (p[1] - y0) - p[2] for p, _ in t]
        if max(dep) <= d0:
            continue
        for i, k, inside in texels(w, h, t):
            if own[i] and not inside:
                continue
            s = min(max((sum(a * b for a, b in zip(k, dep)) - d0) / (d1 - d0), 0.0), 1.0)
            out[i] = min(out[i], round(255 * (1 - s)))
    return out


def line_alpha(w: int, h: int, tris: list, own: bytes, red: bytes, core: float, reach: float,
               least: int) -> bytearray:
    """The mask's alpha round the eyes: 0 within `core` metres of the eyes' edge (red: the mask's R, 0 on an eye), 255
    from `reach` on; an edge texel with fewer than `least` others in reach is a stray. Measured on the mesh, not in the UV map, so nothing leaks over an island's border."""
    out = bytearray(b"\xff" * (w * h))
    edge, at = {}, {}
    for t in tris:
        p, seen = [c[0] for c in t], {}
        for i, k, inside in texels(w, h, t):
            seen[i] = [sum(k[n] * p[n][a] for n in range(3)) for a in range(3)]
            if inside or not own[i]:  # a texel outside every triangle takes the nearest edge's place
                at[i] = seen[i]
        reds = [red[i] for i in seen]
        if not reds or min(reds) > 127 or max(reds) < 128:
            continue
        for i, q in seen.items():
            x, y = i % w, i // w
            around = [red[b * w + a] < 128 for b in range(max(y - 3, 0), min(y + 4, h))
                      for a in range(max(x - 3, 0), min(x + 4, w))]
            if red[i] >= 128 and any((i + d) in seen and red[i + d] < 128 for d in (1, -1, w, -w)) \
                    and sum(around) > 0.25 * len(around):  # an eye beside it, not a stray texel
                edge.setdefault(tuple(int(c // reach) for c in q), []).append(q)

    def beside(q: list) -> list:
        c = [int(v // reach) for v in q]
        return [r for e in (edge.get((c[0] + a, c[1] + b, c[2] + d), ()) for a in (-1, 0, 1) for b in (-1, 0, 1)
                            for d in (-1, 0, 1)) for r in (math.dist(q, x) for x in e) if r < reach]
    lone = {k: [q for q in v if len(beside(q)) < least] for k, v in edge.items()}  # a stray bit of the mask: no edge
    edge = {k: [q for q in v if q not in lone[k]] for k, v in edge.items()}
    for i, q in at.items():
        s = min(max((min(beside(q), default=reach) - core) / (reach - core), 0.0), 1.0)
        out[i] = round(255 * s * s * (3 - 2 * s))
    return out


def sphere(points: list) -> tuple:
    """(centre, radius) of the least-squares sphere through the points."""
    m = [[0.0] * 5 for _ in range(4)]
    for q in points:
        r = [2 * v for v in q] + [1.0]
        t = sum(v * v for v in q)
        for i in range(4):
            for j in range(4):
                m[i][j] += r[i] * r[j]
            m[i][4] += r[i] * t
    for i in range(4):
        k = max(range(i, 4), key=lambda n: abs(m[n][i]))
        m[i], m[k] = m[k], m[i]
        for n in range(4):
            if n != i:
                f = m[n][i] / m[i][i]
                m[n] = [a - f * b for a, b in zip(m[n], m[i])]
    s = [m[i][4] / m[i][i] for i in range(4)]
    return s[:3], math.sqrt(s[3] + sum(v * v for v in s[:3]))


def lid_shares(w: int, h: int, tris: list, own: bytes, red: bytes, swell: float) -> bytearray:
    """255 on the skin that covers an eyeball closely (the lids), 0 elsewhere. Each eye (x < 0, x > 0) is the sphere
    through its texels; skin over its middle within `swell` metres of it is a lid."""
    at = {}
    for t in tris:
        for i, k, inside in texels(w, h, t):
            if inside or not own[i]:
                at[i] = [sum(k[n] * t[n][0][a] for n in range(3)) for a in range(3)]
    out = bytearray(w * h)
    for side in (-1, 1):
        eye = [q for i, q in at.items() if red[i] < 128 and q[0] * side > 0]
        if not eye:
            raise ValueError("no eye on one side of the head")
        mid, r = sphere(eye)
        mid, r = sphere([q for q in eye if abs(math.dist(q, mid) - r) < 0.1 * r])  # without the mask's stray texels
        for i, q in at.items():
            if red[i] >= 128 and q[0] * side > 0 and q[1] > mid[1]:
                s = min(max((swell - (math.dist(q, mid) - r)) / (0.3 * swell), 0.0), 1.0)
                out[i] = max(out[i], round(255 * s))
    return out


def neck_share(q: tuple, seam: float, full: float, top: float, end: float, z: tuple) -> float:
    """The jaw's shade on the neck at a point: 0 at the head's seam with the body, 1 from `full` to `top`, 0 again by
    `end`; behind the chin only (fading out between the two z)."""
    up = min(max((q[1] - seam) / (full - seam), 0.0), 1.0)
    down = min(max((end - q[1]) / (end - top), 0.0), 1.0)
    back = min(max((z[1] - q[2]) / (z[1] - z[0]), 0.0), 1.0)
    s = up * down * back
    return s * s * (3 - 2 * s)


def with_depths(mask_png: bytes, glb: Path, material: str, box: dict, line: dict, neck: dict) -> bytes:
    """The mask with the head's dark places in its alpha channel (art #450), from the GLB's mesh of that material: the
    nostrils (pit_alpha) and the contact line round the eyes (line_alpha; line: its core and reach, the heights
    between which the eyes are, and its lowest alpha: over the nostrils' 0, so the shader draws it lighter). Its B is
    lowered under its R on the lids (lid_shares) and on the neck under the jaw (neck_share), for the shader's `lids`."""
    from runner.commands import _ragdoll
    g, blob = _ragdoll.read_glb(glb)
    tris = []
    for prim in (p for m in g["meshes"] for p in m["primitives"] if g["materials"][p["material"]]["name"] == material):
        pos, uv = (_ragdoll.accessor(g, blob, prim["attributes"][k]) for k in ("POSITION", "TEXCOORD_0"))
        idx = [i[0] for i in _ragdoll.accessor(g, blob, prim["indices"])]
        tris += [tuple((pos[i], uv[i]) for i in idx[k:k + 3]) for k in range(0, len(idx), 3)]
    w, h, ch, px = png_pixels(mask_png)
    own = covered(w, h, tris)
    pits = pit_alpha(w, h, tris, own, box)
    if min(pits) > 0:
        raise ValueError(f"no pit of {material} in {box}")
    y0, y1 = line["y"]
    rim = line_alpha(w, h, [t for t in tris if all(y0 <= p[1] <= y1 and p[2] > line["z"] for p, _ in t)], own, px[0::ch],
                     line["core"], line["reach"], line["least"])
    if min(rim) > 0:
        raise ValueError(f"no eye of {material} in {line}")
    lids = lid_shares(w, h, [t for t in tris if all(y0 <= p[1] <= y1 and p[2] > line["z"] for p, _ in t)], own,
                      px[0::ch], line["lid"])
    lids = bytearray(v // 2 for v in lids)  # half the neck's shade
    for t in tris:
        if min(p[1] for p, _ in t) < neck["end"]:
            for i, k, inside in texels(w, h, t):
                if inside or not own[i]:
                    q = tuple(sum(k[n] * t[n][0][a] for n in range(3)) for a in range(3))
                    lids[i] = max(lids[i], round(255 * neck_share(q, **neck)))
    out = bytearray(4 * w * h)
    for c in range(3):
        out[c::4] = px[c::ch]
    out[2::4] = bytes(b * (255 - 204 * v // 255) // 255 for b, v in zip(px[2::ch], lids))
    out[3::4] = bytes(min(p, max(r, line["floor"])) for p, r in zip(pits, rim))
    return png_rgba(w, h, bytes(out))


def _median(hist: list[int]) -> float:
    total, run = sum(hist), 0
    for v, n in enumerate(hist):
        run += n
        if run * 2 >= total:
            return v / 255.0
    return 0.0


def body_mask(mask_png: bytes) -> list[float]:
    """The body's mask constant: R 1 (all skin), G and B the head mask's medians over its skin texels (R >= 0.5)."""
    _, _, ch, px = png_pixels(mask_png)
    g, b = [0] * 256, [0] * 256
    for k in range(0, len(px), ch):
        if px[k] >= 128:
            g[px[k + 1]] += 1
            b[px[k + 2]] += 1
    return [1.0, _median(g), _median(b), 1.0]


def median_rgb(png: bytes) -> list[float]:
    """Each channel's median (sRGB, 0-1)."""
    _, _, ch, px = png_pixels(png)
    hists = [[0] * 256 for _ in range(3)]
    for k in range(0, len(px), ch):
        for c in range(3):
            hists[c][px[k + c]] += 1
    return [_median(h) for h in hists]


def alive_params() -> dict:
    import alien_static_review as R  # the static_v5 lever grid (plain Python)
    return R.column("F", dict(R.PICK))


def char_entry(name: str, glb: Path, tex: Path) -> dict:
    """One character's job entry and the inputs it got; writes the GLB's images into tex."""
    images = glb_images(glb)
    tex.mkdir(parents=True, exist_ok=True)
    for k, v in images.items():
        (tex / f"{k}.png").write_bytes(v)
    missing = [k for k in (f"{name}_mask", f"{name}_coat", f"{name}_body_albedo") if k not in images]
    if missing:
        raise common.Failure(f"{glb.name}: no embedded PNG {', '.join(missing)} (is '{name}' the materials' name?)")
    mask = head_mask(images[f"{name}_mask"], images[f"{name}_coat"])
    (tex / f"{name}_mask.png").write_bytes(mask)
    return {"glb": _godot.stage(glb, f"look_{name}"), "mask": str(tex / f"{name}_mask.png"), "detail": DETAIL,
            "body_mask": body_mask(mask), "body_detail": DETAIL, "accent": "", "gill": "", "body_accent": "",
            "bases": {}, "base_skin": median_rgb(images[f"{name}_body_albedo"]), "params": alive_params()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", action="append", required=True, help="name=path, the name the materials carry")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots", default="default")
    ap.add_argument("--only", default="", help="shot names, comma separated")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    shots = DEFAULT_SHOTS if a.shots == "default" else json.loads(Path(a.shots).read_text(encoding="utf-8"))
    if a.only:
        shots = [s for s in shots if s["name"] in a.only.split(",")]
    chars = {}
    for spec in a.glb:
        name, path = spec.split("=", 1)
        chars[name] = char_entry(name, Path(path), out / "tex" / name)
    shots = [s for s in shots if s["char"] in chars]   # the default shots name both aliens; keep the given ones'
    if not shots:
        raise common.Failure(f"no shot for {', '.join(chars)}{' among --only ' + a.only if a.only else ''}")
    (out / "inputs.json").write_text(json.dumps(chars, indent=1), encoding="utf-8", newline="\n")
    job = {"out": str(out), "hdri": "", "fix": {"shadow_quality": 5}, "chars": chars, "shots": shots}
    (out / "look_job.json").write_text(json.dumps(job, indent=1), encoding="utf-8", newline="\n")
    _godot.import_project()
    code, output = _godot.window(["--path", str(_godot.PROJECT), "-s", "res://alien/look_shots.gd", "--",
                                  str(out / "look_job.json")], (1280, 720), 3000, log=out / "look_godot.log")
    (out / "look_godot.log").write_text(output, encoding="utf-8", newline="\n")
    print(f"godot: exit {code}", *[x for x in output.splitlines() if "LOOK" in x or "ERROR" in x][-30:], sep="\n",
          flush=True)
    if code != 0:
        return 1
    videos = [str(out / "frames" / s["name"]) for s in shots if s["kind"] == "video"]
    if videos:
        res = blender.run_script("encode_clips.py", ["--frames", *videos, "--out", str(out / "mp4"), "--fps", "24",
                                                     "--repeat", "1"], timeout=1200)
        print(*[x for x in (res.stdout or "").splitlines() if x.startswith("ENCODED")], sep="\n", flush=True)
        shutil.rmtree(out / "frames", ignore_errors=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except common.Failure as e:
        print(e, file=sys.stderr)
        sys.exit(1)
