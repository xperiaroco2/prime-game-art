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
    metres; own: covered() of the whole mesh; box: |x| and y ranges, the front surface there as z = z0 + slope * (y - y0),
    the depths behind it (from, to) between which a texel goes from open to dark, and `far`, the depth past which a
    triangle is no pit (the back of the head)."""
    out = bytearray(b"\xff" * (w * h))
    (x0, x1), (y0, y1), (d0, d1) = box["x"], box["y"], box["depth"]
    for t in tris:
        if not all(x0 <= abs(p[0]) <= x1 and y0 <= p[1] <= y1 for p, _ in t):
            continue
        dep = [box["z0"] + box["slope"] * (p[1] - y0) - p[2] for p, _ in t]
        if max(dep) <= d0 or min(dep) > box["far"]:
            continue
        for i, k, inside in texels(w, h, t):
            if own[i] and not inside:
                continue
            s = min(max((sum(a * b for a, b in zip(k, dep)) - d0) / (d1 - d0), 0.0), 1.0)
            out[i] = min(out[i], round(255 * (1 - s)))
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


def rim_curve(points: list, sigma: float):
    """An eye's edge as a smooth closed curve: from (angle round the eye's front, angle off it) pairs in radians, a
    function giving the second for any first (a local line under a Gaussian window of `sigma`, up to
    four times that where the points are sparse, in 1 degree steps)."""
    at = []
    for n in range(360):
        for width in (sigma, 2 * sigma, 4 * sigma):
            w = wx = wy = wxx = wxy = 0.0
            for a, v in points:
                x = (a - math.radians(n) + math.pi) % (2 * math.pi) - math.pi
                if abs(x) < 4 * width:
                    g = math.exp(-0.5 * (x / width) ** 2)
                    w, wx, wy, wxx, wxy = w + g, wx + g * x, wy + g * v, wxx + g * x * x, wxy + g * x * v
            det = w * wxx - wx * wx
            if w > 1.0 and det > 0.05 * w * w * width ** 2:
                break
        else:
            raise ValueError("an eye's edge has a gap wider than its smoothing")
        at.append((wy * wxx - wx * wxy) / det)

    def curve(a: float) -> float:
        d = math.degrees(a) % 360.0
        n = int(d)
        return at[n % 360] + (d - n) * (at[(n + 1) % 360] - at[n % 360])
    return curve


def cap(units: list) -> tuple[list, float]:
    """(axis, half angle) of the circle on the unit sphere through the points: the least-squares plane u . axis = cos,
    twice, the second time without the points over 0.02 off the first (the glint's edge)."""
    for _ in range(2):
        m = [[sum(u[a] * u[b] for u in units) for b in range(3)] + [sum(u[a] for u in units)] for a in range(3)]
        for i in range(3):
            k = max(range(i, 3), key=lambda n: abs(m[n][i]))
            m[i], m[k] = m[k], m[i]
            for n in range(3):
                if n != i:
                    f = m[n][i] / m[i][i]
                    m[n] = [x - f * y for x, y in zip(m[n], m[i])]
        v = [m[i][3] / m[i][i] for i in range(3)]
        size = math.hypot(*v)
        axis, cos = [x / size for x in v], 1 / size
        units = [u for u in units if abs(sum(x * y for x, y in zip(u, axis)) - cos) < 0.02]
    return axis, math.acos(cos)


def iris_field(u: list, axis: list, half: float, glint: tuple) -> float:
    """The iris at a direction of the eye: 0 outside it, up to 0.8 at its middle, and 0.8 to 1 in the glint (its place
    in iris radii toward +X and up, and its radius: 0.9 is its edge)."""
    off = math.acos(min(max(sum(a * b for a, b in zip(u, axis)), -1.0), 1.0)) / half
    if off >= 1.0:
        return 0.0
    far = math.hypot((u[0] - axis[0]) / half - glint[0], (u[1] - axis[1]) / half - glint[1])
    g = 1.0 - far / (2 * glint[2])
    return 0.8 + 0.2 * g if g > 0 else 0.8 * (1.0 - off)


def eye_layers(w: int, h: int, tris: list, own: bytes, red: bytes, dark: bytes, white: bytes,
               line: dict) -> tuple:
    """(R, iris, line, lids), one byte a texel each, of the head's two eyes, measured on the mesh. An eye is the sphere
    through its texels; its edge a smooth curve through the painted, ragged one (rim_curve), and R follows it. iris:
    iris_field (dark: 1 on the paint's iris and pupil; white: the paint's lowest channel). line: the contact line's
    alpha, 0 on the edge, 255 from `inner` metres on the eye's side and `reach` on the skin's, `soft` past the eye's
    stray paint. lids: 255 on the skin close over an eye's middle."""
    at = {}
    for t in tris:
        for i, k, inside in texels(w, h, t):
            if inside or (not own[i] and i not in at):
                at[i] = [sum(k[n] * t[n][0][a] for n in range(3)) for a in range(3)]
    r_out, iris, alpha, lids = bytearray(red), bytearray(w * h), bytearray(b"\xff" * (w * h)), bytearray(w * h)
    for side in (-1, 1):
        half = {i: q for i, q in at.items() if q[0] * side > 0}
        eye = [q for i, q in half.items() if red[i] < 128]
        if not eye:
            raise ValueError("no eye on one side of the head")
        mid, r = sphere(eye)
        for _ in range(3):  # without the mask's stray texels
            mid, r = sphere([q for q in eye if abs(math.dist(q, mid) - r) < 0.03 * r])
        unit, off = {}, {}
        for i, q in half.items():
            d = math.dist(q, mid)
            unit[i], off[i] = [(a - b) / d for a, b in zip(q, mid)], d - r
        near = [i for i in half if abs(off[i]) < 0.03 * r]
        f = [sum(unit[i][a] for i in near if red[i] < 128) for a in range(3)]
        f = [v / math.hypot(*f) for v in f]
        ex = [v / math.hypot(f[2], f[0]) for v in (f[2], 0.0, -f[0])]
        ey = [f[1] * ex[2] - f[2] * ex[1], f[2] * ex[0] - f[0] * ex[2], f[0] * ex[1] - f[1] * ex[0]]

        def polar(u: list) -> tuple:
            x, y, z = (sum(a * b for a, b in zip(u, e)) for e in (ex, ey, f))
            return math.atan2(y, x), math.acos(min(max(z, -1.0), 1.0))
        beside = {i: [i + d for d in (1, -1, w, -w) if i + d in half] for i in near}
        cells, step = {}, 0.0016  # neighbours on the mesh: the edge runs along a seam of the UV map in places
        for i in near:
            if red[i] < 128:
                cells.setdefault(tuple(int(c // step) for c in half[i]), []).append(half[i])
        edge = []
        for i in half:
            if red[i] >= 128 and abs(off[i]) < 0.06 * r:
                c = [int(v // step) for v in half[i]]
                if any(math.dist(half[i], q) < step for a in (-1, 0, 1) for b in (-1, 0, 1) for d in (-1, 0, 1)
                       for q in cells.get((c[0] + a, c[1] + b, c[2] + d), ())):
                    edge.append(polar(unit[i]))
        curve = rim_curve(edge, math.radians(line["smooth"]))
        axis, wide = cap([unit[i] for i in near if red[i] < 128 and dark[i]
                          and any(red[k] < 128 and not dark[k] for k in beside[i])])
        axis = [axis[0], axis[1] + line["up"] * wide, axis[2]]
        axis = [v / math.hypot(*axis) for v in axis]
        wall, soft = {}, line["soft"]
        for i, u in unit.items():
            a, v = polar(u)
            s = (v - curve(a)) * r  # metres past the edge, on the ball
            if abs(off[i]) < 0.05 * r:
                if s >= 0:
                    r_out[i] = 255
                elif s > -0.0025 and off[i] < 0.01 * r:  # not the socket's skin beside the ball
                    r_out[i] = 0
                if s < line["reach"]:
                    iris[i] = round(255 * iris_field(u, axis, wide * line["iris"], line["glint"]))
            t = -s / line["inner"]
            if s >= 0 or r_out[i] > 127:  # the skin; inside the curve it is the socket's, over the ball
                t = math.hypot(max(s, 0.0), max(abs(off[i]) - 0.02 * r, 0.0)) / line["reach"]
            t = min(t, 1.0)
            alpha[i] = round(255 * t * t * (3 - 2 * t))
            # the eye's paint past its edge or off its ball (the socket's wall; the outer corner's half-mixed paint too):
            # in the line's colour
            pale = red[i] < 128 or white[i] > 222 or (white[i] > 121 and u[0] * side > f[0] * side + 0.4)
            if pale and abs(off[i]) < 0.3 * r and (s >= 0 or off[i] >= 0.022 * r or off[i] <= -0.05 * r):
                r_out[i], alpha[i] = 255, 0
                if s < 2 * line["reach"]:
                    wall.setdefault(tuple(int(c // soft) for c in half[i]), []).append(half[i])
                else:
                    alpha[i] = 128  # a stray speck in the lid's crease
            if s >= 0 and half[i][1] > mid[1]:
                lids[i] = round(255 * min(max((line["lid"] - off[i]) / line["lid"], 0.0), 1.0))
        for i, q in half.items():  # the painted border is ragged: the line fades out past it
            if r_out[i] > 127 and alpha[i]:
                c = [int(v // soft) for v in q]
                far = [math.dist(q, p) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
                       for p in wall.get((c[0] + x, c[1] + y, c[2] + z), ())]
                t = min(min(far) / soft, 1.0) if len(far) > 12 else 1.0  # not past a lone speck
                alpha[i] = min(alpha[i], round(255 * t * t * (3 - 2 * t)))
    return r_out, iris, alpha, lids


def neck_share(q: tuple, seam: float, full: float, top: float, end: float, z: tuple) -> float:
    """The jaw's shade on the neck at a point: 0 at the head's seam with the body, 1 from `full` to `top`, 0 again by
    `end`; behind the chin only (fading out between the two z)."""
    up = min(max((q[1] - seam) / (full - seam), 0.0), 1.0)
    down = min(max((end - q[1]) / (end - top), 0.0), 1.0)
    back = min(max((z[1] - q[2]) / (z[1] - z[0]), 0.0), 1.0)
    s = up * down * back
    return s * s * (3 - 2 * s)


def with_depths(mask_png: bytes, albedo_png: bytes, glb: Path, material: str, box: dict, line: dict,
                neck: dict) -> bytes:
    """The mask with the head's drawn parts (art #450), from the GLB's mesh of that material. R: the eyes' edge smoothed
    (eye_layers). Alpha: the nostrils (pit_alpha: 0) and the contact line round the eyes (down to line's `floor`, so
    the shader draws it lighter). B: on the eyes the iris and its glint (iris_field); on the skin lowered under R by
    0.4 on the lids and 0.8 on the neck under the jaw (neck_share), for the shader's `lids`."""
    from runner.commands import _ragdoll
    g, blob = _ragdoll.read_glb(glb)
    tris = []
    for prim in (p for m in g["meshes"] for p in m["primitives"] if g["materials"][p["material"]]["name"] == material):
        pos, uv = (_ragdoll.accessor(g, blob, prim["attributes"][k]) for k in ("POSITION", "TEXCOORD_0"))
        idx = [i[0] for i in _ragdoll.accessor(g, blob, prim["indices"])]
        tris += [tuple((pos[i], uv[i]) for i in idx[k:k + 3]) for k in range(0, len(idx), 3)]
    w, h, ch, px = png_pixels(mask_png)
    aw, ah, ac, paint = png_pixels(albedo_png)
    if (aw, ah) != (w, h):
        raise ValueError(f"the albedo is {aw}x{ah}, the mask {w}x{h}")
    own = covered(w, h, tris)
    pits = pit_alpha(w, h, tris, own, box)
    if min(pits) > 0:
        raise ValueError(f"no pit of {material} in {box}")
    y0, y1 = line["y"]
    dark = bytes(sum(paint[k:k + 3]) < 270 for k in range(0, len(paint), ac))
    white = bytes(min(paint[k:k + 3]) for k in range(0, len(paint), ac))
    red, iris, rim, lids = eye_layers(w, h, [t for t in tris if all(y0 <= p[1] <= y1 and p[2] > line["z"] for p, _ in t)],
                                      own, px[0::ch], dark, white, line)
    lids = bytearray(v // 2 for v in lids)  # half the neck's shade
    for t in tris:
        if min(p[1] for p, _ in t) < neck["end"]:
            for i, k, inside in texels(w, h, t):
                if inside or not own[i]:
                    q = tuple(sum(k[n] * t[n][0][a] for n in range(3)) for a in range(3))
                    lids[i] = max(lids[i], round(255 * neck_share(q, **neck)))
    out = bytearray(4 * w * h)
    out[0::4], out[1::4] = red, px[1::ch]
    out[2::4] = bytes(e if r < 128 else r * (255 - 204 * v // 255) // 255 for r, v, e in zip(red, lids, iris))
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
