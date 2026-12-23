"""The pinball playfield's printed floor (art #412, Gate 3) in numpy, called by pinball_field_bake.py in headless Blender:
the Earth at night from orbit under smoked glass. The picture is the approved concept sheet's own floor with the table's
parts taken away (batch 2026-12-23-pinball-floor-plate, the engineer's answer of 2026-12-23 on art #412), laid where the
sheet has it; here its light is set, the one mark the parts left is healed, and the side lanes go behind near-black graphite.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import pinball_field_geom as geom  # noqa: E402  (beside this file)

D = geom.D


def load(path: Path) -> np.ndarray:
    im = bpy.data.images.load(str(path), check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1, :, :3].copy()      # the top row first, the stored sRGB values


def save(rgb: np.ndarray, path: Path) -> None:
    """The array's stored values (top row first) as a PNG, or a JPEG at quality 93 by the path's ending."""
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(path.stem, w, h, alpha=False)
    a = np.ones((h, w, 4), dtype=np.float32)
    a[..., :3] = np.clip(rgb, 0.0, 1.0)
    im.pixels.foreach_set(np.ascontiguousarray(a[::-1]).ravel())
    im.filepath_raw = str(path)
    im.file_format = "JPEG" if path.suffix == ".jpg" else "PNG"
    im.save(quality=93)
    bpy.data.images.remove(im)


def sample(img: np.ndarray, u: np.ndarray, v: np.ndarray, wrap: bool = False) -> np.ndarray:
    """Bilinear, u and v in pixels."""
    h, w = img.shape[:2]
    u0, v0 = np.floor(u), np.floor(v)
    fu, fv = (u - u0).astype(np.float32), (v - v0).astype(np.float32)
    u0, v0 = u0.astype(np.int32), v0.astype(np.int32)
    if img.ndim == 3:
        fu, fv = fu[..., None], fv[..., None]

    def at(i, j):
        return img[j % h, i % w] if wrap else img[np.clip(j, 0, h - 1), np.clip(i, 0, w - 1)]
    return (at(u0, v0) * (1 - fu) + at(u0 + 1, v0) * fu) * (1 - fv) + (at(u0, v0 + 1) * (1 - fu) + at(u0 + 1, v0 + 1) * fu) * fv


def noise(n: int, seed: int, power: float) -> np.ndarray:
    """A tiling 1/f^power noise, mean 0, about -1..1."""
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(n)[:, None] ** 2 + np.fft.fftfreq(n)[None, :] ** 2
    k[0, 0] = 1.0
    a = np.real(np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) / k ** (power / 2)))
    a -= a.mean()
    return (a / (np.abs(a).max() + 1e-9)).astype(np.float32)


def blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """A Gaussian blur of a 2D map (its edges wrap, far from the field's part)."""
    fy, fx = np.fft.fftfreq(a.shape[0])[:, None], np.fft.rfftfreq(a.shape[1])[None, :]
    k = np.exp(-2 * (math.pi * sigma) ** 2 * (fx * fx + fy * fy))
    return np.fft.irfft2(np.fft.rfft2(a) * k, a.shape).astype(np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def line(d, half, soft):
    return 1.0 - smooth(half, half + soft, np.abs(d))


def seg(x, z, a, b):
    """The distance to the segment a-b."""
    ax, az, dx, dz = a[0], a[1], b[0] - a[0], b[1] - a[1]
    t = np.clip(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz), 0.0, 1.0)
    return np.hypot(x - ax - t * dx, z - az - t * dz)


def inner_outline() -> list:
    """The picture's edge: the inner rails' own line, closed over the top lanes and down round the flippers."""
    p = [(-29.0, 18.87), (-29.0, -35.0)]
    p += [(-6 + 23 * math.cos(math.radians(a)), -35 + 23 * math.sin(math.radians(a))) for a in range(184, 271, 4)]
    q = [(-2.0, -58.0), (9.0, -58.0), (15.6, -51.57), (19.8, -46.57)]
    p += [tuple(sum(c * v[i] for c, v in zip(((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3), q))
                for i in (0, 1)) for t in (k / 12 for k in range(13))]
    p += [(6 + 18 * math.cos(math.radians(a)), -35 + 18 * math.sin(math.radians(a))) for a in range(-36, 1, 4)]
    p += [(24.0, 18.87), (15.0, 28.6), (12.6, 38.0), (12.4, 45.5), (4.6, 52.5), (-9.6, 52.5), (-17.4, 45.5), (-17.6, 38.0),
          (-20.0, 28.6)]
    return p


def signed(p: list, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """The distance to the closed outline, positive inside."""
    d = np.full(x.shape, 1e9, np.float32)
    ins = np.zeros(x.shape, bool)
    for a, b in zip(p, p[1:] + p[:1]):
        d = np.minimum(d, seg(x, z, a, b))
        if a[1] != b[1]:
            ins ^= ((a[1] > z) != (b[1] > z)) & (x < (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]) + a[0])
    return np.where(ins, d, -d)


def floor(plate: np.ndarray, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """The picture's stored values at the places x, z (cm)."""
    f = D["floor"]
    h, w = plate.shape[:2]

    def at(px, pz):
        return sample(plate, (px + f["shift"][0] + geom.HX) / (2 * geom.HX) * w - 0.5, (pz + f["shift"][1] + geom.HZ) / (2 * geom.HZ) * h - 0.5)
    img = at(x, z)
    for hx, hz, r, dx, dz in f["heal"]:                                    # a mark painted over with the picture beside it
        k = 1.0 - smooth(0.7 * r, r, np.hypot(x - hx, z - hz))
        if k.any():
            img = img * (1 - k[..., None]) + at(x + dx, z + dz) * k[..., None]
    img = img + f["crisp"] * (img - np.stack([blur(img[..., c], 1.1) for c in range(3)], -1))        # it is stretched a little
    img = np.clip(img, 0.0, 1.0)
    town = smooth(0.02, 0.22, img[..., 0] - img[..., 2])                    # the golden lights are the only warm thing in it
    lum = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    cx, cz, r = f["limb"]
    space = smooth(0.5, 5.0, np.hypot(x - cx, z - cz) - r)                    # cm above the Earth's edge
    gain = f["gain"] * (1.0 - (1.0 - f["cloud"]) * smooth(0.20, 0.50, lum)) * (1 - space) + f["space"] * space
    cool = img * gain[..., None] + space[..., None] * np.array(f["black"], np.float32)
    # the star river held down to the sheet's: where the sky round a place is bright, far from the Earth's edge
    level, least, points = f["river"]
    sky = blur(lum * space, 14.0)
    far = space * smooth(3.0, 11.0, np.hypot(x - cx, z - cz) - r)
    cool = cool * (1.0 - far * ((1.0 - least) * smooth(level[0], level[1], sky) + points * smooth(0.15, 0.45, lum)))[..., None]
    # the web's threads finer than the picture's, its towns as bright
    fine = np.power(np.clip(lum / 0.72, 0.0, 1.0), f["threads"])
    return cool * (1 - town[..., None]) + img * (np.array(f["towns"], np.float32) * fine[..., None]) * town[..., None]


def foot_line(x: np.ndarray, z: np.ndarray, wide: float, z0: float, z1: float) -> np.ndarray:
    """0..1: the light the arch's and the orbit rails' feet lay on the floor beside them where they run up the table. The feet
    are thinner than a pixel from the seat and break into dots there; this line is one, and fades down the field."""
    lin, half, out = geom.D["field"]["liner"] * 0.8, 0.5, np.zeros(x.shape, np.float32)
    # (the arc's middle x, its radius at the drawn foot's face, how far round from the side it runs in degrees)
    for cx, r, most in ((-6.0, 30.0 - lin, 90.0), (6.0, 30.0 - lin, 90.0), (-6.0, 23.0 - half, 40.0), (6.0, 18.0 - half, 40.0)):
        dx, dz = (x - cx) * math.copysign(1.0, cx), np.minimum(z + 35.0, 0.0)
        q = np.hypot(dx, dz)
        steep = smooth(0.35, 0.80, dx / np.maximum(q, 1e-3))              # across the table the foot itself is wide enough
        on = (dx > 0) & (np.degrees(np.arctan2(-dz, np.maximum(dx, 1e-3))) <= most)
        d = r - q                                                         # from the body's face into the field; the foot is 0.12 in
        out = np.maximum(out, on * smooth(-0.16, -0.12, d) * smooth(wide * steep + 0.03, wide * steep - 0.03, d) * smooth(0.05, 0.3, steep))
    return (out * (1.0 - smooth(z0, z1, z))).astype(np.float32)


def board(plate: Path, width: int) -> dict:
    """{'art': the printed picture (stored sRGB values), 'band': 0..1 where the bare graphite is}, the top row first."""
    w, h = width, round(width * geom.HZ / geom.HX / 4) * 4
    x = -geom.HX + (np.arange(w, dtype=np.float32) + 0.5) / w * 2 * geom.HX
    z = -geom.HZ + (np.arange(h, dtype=np.float32) + 0.5) / h * 2 * geom.HZ
    x, z = np.meshgrid(x, z)
    img = floor(load(plate), x, z)
    # the distance to the picture's edge, at a quarter of the size
    s = 4
    dq = signed(inner_outline(), x[::s, ::s], z[::s, ::s])
    jj, ii = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")
    d = sample(dq.astype(np.float32), ii / s, jj / s)
    # under the lanes the same picture runs on behind near-black glass; low on the field it is clear again
    e = D["floor"]
    outside = 1.0 - smooth(-0.6, 1.6, d)
    clear = np.maximum(smooth(*e["lane_clear"], z), 1.0 - smooth(-56.0, -44.0, z))
    img = img * (1.0 - (1.0 - e["lane_dark"]) * outside * (1.0 - clear))[..., None]
    k = (outside * (1.0 - clear) * e["lane_grey"])[..., None]                  # the lane's own graphite shows through
    grain = sample(noise(1024, 21, 0.6), x * 14.0, z * 14.0, True)
    img = img * (1 - k) + k * (0.150 + 0.040 * grain)[..., None] * np.array([0.92, 1.03, 1.06], np.float32)
    low = smooth(30.0, 52.0, z)
    img = img * (1.0 - 0.15 * low * smooth(0.0, -14.0, d))[..., None]
    # what the sheet has darker: behind the slings, the towns on the right, the clouds round the flippers
    gold = smooth(0.02, 0.22, img[..., 0] - img[..., 2])
    behind, right, cloud = e["dim"]
    img = img * (1.0 - (1.0 - behind) * outside * smooth(-8.0, 2.0, z))[..., None]
    img = img * (1.0 - (1.0 - right) * outside * gold * smooth(12.0, 16.0, x))[..., None]
    img = img * (1.0 - (1.0 - cloud) * smooth(24.0, 34.0, z) * smooth(0.12, 0.40, img.mean(-1)) * (1.0 - gold))[..., None]
    for qx, qz, rx, rz, share in e["quiet"]:                       # and the two places where the towns run together
        near = np.exp(-(((x - qx) / rx) ** 2 + ((z - qz) / rz) ** 2) ** 2)
        img = img * (1.0 - (1.0 - share) * near * gold)[..., None]
    # the shooter lane's bare graphite
    bv = 0.157 + 0.052 * grain
    band = smooth(30.0, 30.5, x) * smooth(-35.5, -33.0, z)
    img = img * (1 - band[..., None]) + bv[..., None] * np.array([0.94, 1.02, 1.08], np.float32) * band[..., None]
    return {"art": np.clip(img, 0.0, 1.0).astype(np.float32), "band": band.astype(np.float32)}


if __name__ == "__main__":
    out, plate = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:][:2])
    got = board(plate, 2048)
    save(got["art"], out / "art.png")
    print("PINBALL_ART", got["art"].shape)
