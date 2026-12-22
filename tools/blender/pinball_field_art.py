"""The pinball playfield's printed floor (art #412, Gate 3) in numpy, called by pinball_field_bake.py in headless Blender:
the Earth at night from orbit under smoked glass, as in the concept sheet (batch 2026-12-22-pinball-field-sheet) - its
blue limb across the field between the pops and the docking port, golden city lights and thin clouds below it, stars
above, up to the outer arch; the side lanes and the drain are near-black graphite. The star chart joins the three pops.

An orthographic view of a sphere, as pinball_art.py's: a point (east, north) cm from the sphere's middle is the point
(east, north) / r of the unit disc, turned to latitude and longitude about the sub-point, where NASA's night and cloud
maps are sampled, and the day map for where the land is (the lobby hall's cuts, no new download). Credit: "Earth imagery: NASA" (sources/nasa_earth_lobby.toml).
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
CAP = {"lat": (-8.0, 82.0), "lon": (-48.0, 72.0)}     # the maps' box (lobby --earth-tex)
GOLD = np.array([1.00, 0.62, 0.20], np.float32)
ATMO = np.array([0.18, 0.54, 1.00], np.float32)
TEAL = np.array([0.10, 0.80, 0.90], np.float32)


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


def earth(night: np.ndarray, clouds: np.ndarray, day: np.ndarray, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    e = D["earth"]
    r, (lat0, lon0) = e["r"], (math.radians(a) for a in e["sub"])
    ex, ny = (x - e["centre"][0]) / r, (e["centre"][1] - z) / r
    rho = np.sqrt(ex * ex + ny * ny)
    c = np.arcsin(np.clip(rho, 0.0, 1.0))
    sc, cc = np.sin(c), np.cos(c)
    lat = np.degrees(np.arcsin(np.clip(cc * math.sin(lat0) + ny * sc * math.cos(lat0) / np.maximum(rho, 1e-9), -1, 1)))
    lon = np.degrees(lon0 + np.arctan2(ex * sc, rho * cc * math.cos(lat0) - ny * sc * math.sin(lat0)))
    lon = (lon + 180.0) % 360.0 - 180.0
    h, w = night.shape[:2]
    u = (lon - CAP["lon"][0]) / (CAP["lon"][1] - CAP["lon"][0]) * w - 0.5
    v = (CAP["lat"][1] - lat) / (CAP["lat"][1] - CAP["lat"][0]) * h - 0.5
    lum_map = night @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = sample(lum_map, u, v)
    halo = sample(blur(np.clip(lum_map - 0.32, 0, 1), 5.0), u, v) + 0.7 * sample(blur(np.clip(lum_map - 0.32, 0, 1), 16.0), u, v)
    ch, cw = clouds.shape[:2]
    cl = sample(clouds.mean(-1), u * cw / w, v * ch / h)
    cl = cl * (1 - smooth(66.0, 74.0, lat))                              # the map smears toward the pole:
    # along the limb the same clouds from another sea, laid by the angle from the sub-point, so they thin out with the slant
    far = np.degrees(c)
    along = np.degrees(np.arctan2(ex, ny))
    lo, la = e["limb_clouds"]
    strip = sample(clouds.mean(-1), (lo + along * 1.1 - CAP["lon"][0]) / 120.0 * cw - 0.5, (CAP["lat"][1] - la + (90.0 - far)) / 90.0 * ch - 0.5)
    cl = np.maximum(cl, strip * smooth(50.0, 66.0, far))
    # and a bank of them over the desert, where the sheet has one
    bank = np.exp(-((x + 9.0) / 9.0) ** 2 - ((z - 37.0) / 5.5) ** 2)
    lo, la = e["bank"]
    cl = np.maximum(cl * (1 - bank), 1.25 * bank * sample(clouds.mean(-1), (lo + x + 9.0 - CAP["lon"][0]) / 120.0 * cw - 0.5,
                                                          (CAP["lat"][1] - la + z - 37.0) / 90.0 * ch - 0.5))
    dh, dw = day.shape[:2]
    land = sample(blur(smooth(-0.10, -0.02, day[..., 0] - day[..., 2]), 0.8), (lon + 180.0) / 360.0 * dw - 0.5, (90.0 - lat) / 180.0 * dh - 0.5)
    inside = smooth(0.0, 0.10, (1.0 - rho) * r)
    lam = np.sqrt(np.clip(1.0 - rho * rho, 0.0, 1.0))                  # the slant: 0 at the limb
    lights = np.clip((lum - e["light_from"]) / (1.0 - e["light_from"]), 0.0, 1.0)
    core = np.power(lights, 1.15) * e["light_gain"]
    web = np.power(smooth(e["web_from"], 0.42, lum), 1.3) * land          # the roads between the towns
    sea = np.array([0.010, 0.070, 0.120], np.float32)
    soil = np.array([0.046, 0.050, 0.062], np.float32) + np.clip(lum, 0, 1)[..., None] * np.array([0.16, 0.15, 0.14], np.float32)
    ground = sea * (1 - land[..., None]) + soil * land[..., None]
    coast = np.clip(1.0 - np.abs(land - 0.5) * 2.4, 0, 1)
    ground = ground + coast[..., None] * np.array([0.20, 0.140, 0.055], np.float32)
    haze = np.exp(-lam * 6.0)[..., None]
    near = np.exp(-lam * 2.4)
    cloud = np.power(smooth(e["cloud_from"] - 0.10 * near, 0.86, cl), 1.05) * (0.50 + 0.50 * near)
    img = ground + halo[..., None] * np.array([1.0, 0.58, 0.18], np.float32) * e["halo_gain"]
    img = img + web[..., None] * GOLD * e["web_gain"]
    img = img + core[..., None] * (GOLD + np.clip(core - 0.85, 0, 1)[..., None] * np.array([0.3, 0.6, 0.6], np.float32))
    img = img * (1 - 0.75 * cloud[..., None]) + cloud[..., None] * np.array([0.46, 0.54, 0.66], np.float32)
    img = img * (1 - 0.45 * haze) + haze * ATMO * 0.40
    d = (rho - 1.0) * r                                                   # cm past the limb
    fade = 0.55 + 0.45 * np.exp(-((x - e["centre"][0]) / 26.0) ** 2)       # brightest over the limb's top
    rim = (0.62 * np.exp(-np.maximum(d, 0) / 0.38) + 0.34 * np.exp(-np.maximum(d, 0) / 3.4)) * fade
    rng = np.random.default_rng(12)
    space = np.array([0.010, 0.020, 0.046], np.float32) + 0.0 * x[..., None]
    neb = noise(512, 5, 2.4)
    space = space + np.clip(sample(neb, x * 5.0, z * 5.0, True), 0, 1)[..., None] * np.array([0.010, 0.030, 0.055], np.float32)
    px = 72.0 / x.shape[1]
    stars = np.zeros(x.shape, np.float32)
    for n, size, lo, hi in ((1500, 0.034, 0.22, 0.6), (260, 0.055, 0.5, 1.0), (20, 0.085, 0.9, 1.3)):
        for sx, sz, br in zip(rng.uniform(-36, 36, n), rng.uniform(-65, -8, n), rng.uniform(lo, hi, n)):
            i, j = int((sx + 36) / px), int((sz + 65) / px)
            k = 3 + int(size * (9 if size > 0.07 else 3) / px)
            sl = np.s_[max(j - k, 0):j + k + 1, max(i - k, 0):i + k + 1]
            q = np.hypot(x[sl] - sx, z[sl] - sz)
            stars[sl] += br * (np.exp(-(q / size) ** 2) + (0.16 * np.exp(-q / (size * 2.5)) if size > 0.07 else 0))
    space = space + stars[..., None] * np.array([0.78, 0.92, 1.0], np.float32)
    space = space * (1 - np.clip(rim, 0, 1))[..., None] + rim[..., None] * (ATMO + np.clip(rim - 0.6, 0, 1)[..., None] * 0.9)
    rim_in = 0.40 * np.exp(np.minimum(d, 0) / 0.7) * fade
    img = img + rim_in[..., None] * ATMO
    return space * (1 - inside[..., None]) + img * inside[..., None]


def board(earth_dir: Path, width: int) -> dict:
    """{'art': the printed picture (stored sRGB values), 'band': 0..1 where the graphite band is}, the top row first."""
    w, h = width, round(width * geom.HZ / geom.HX / 4) * 4
    x = -geom.HX + (np.arange(w, dtype=np.float32) + 0.5) / w * 2 * geom.HX
    z = -geom.HZ + (np.arange(h, dtype=np.float32) + 0.5) / h * 2 * geom.HZ
    x, z = np.meshgrid(x, z)
    img = earth(*(load(earth_dir / f"{n}.jpg") for n in ("earth_night_cap", "earth_clouds_cap", "earth_day")), x, z)
    # the distance to the picture's edge, at a quarter of the size
    s = 4
    dq = signed(inner_outline(), x[::s, ::s], z[::s, ::s])
    jj, ii = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")
    d = sample(dq.astype(np.float32), ii / s, jj / s)
    # the picture sinks into the dark toward its edge, more at the flippers than at the top
    low = smooth(26.0, 50.0, z)
    sky = 1.0 - smooth(-52.0, -34.0, z)                                  # over the top lanes it runs on to the outer arch
    img = img * (0.12 + 0.88 * np.maximum(smooth(0.0, 2.2 + 6.8 * low, d), sky))[..., None]
    # the star chart: the pops joined
    pops = [(geom.BOD[f"Pop{i}"]["at"][0], geom.BOD[f"Pop{i}"]["at"][2]) for i in (1, 2, 3)]
    chart = np.zeros(x.shape, np.float32)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        q = seg(x, z, pops[a], pops[b])
        chart = np.maximum(chart, 0.55 * line(q, 0.045, 0.05) + 0.10 * np.exp(-q / 0.35))
    for p in pops:
        chart = chart * smooth(3.4, 3.8, np.hypot(x - p[0], z - p[1]))
    img = img + chart[..., None] * TEAL * 0.9
    # the graphite band
    grain = sample(noise(1024, 21, 1.0), x * 14.0, z * 14.0, True)
    brush = sample(noise(1024, 22, 0.9), x * 26.0, z * 1.1, True)
    bv = 0.088 + 0.012 * grain + 0.014 * brush
    band_col = bv[..., None] * np.array([0.90, 1.04, 1.10], np.float32)
    band = 1.0 - smooth(-0.62 - 1.5 * low, -0.55 + 8.0 * low, d)          # a hard edge at the rails, a soft one at the flippers
    band = band * (1.0 - sky)
    img = img * (1 - band[..., None]) + band_col * band[..., None]
    return {"art": np.clip(img, 0.0, 1.0).astype(np.float32), "band": band.astype(np.float32)}


if __name__ == "__main__":
    out, earth_dir = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:][:2])
    got = board(earth_dir, 1152)
    save(got["art"], out / "art.png")
    print("PINBALL_ART", got["art"].shape)
