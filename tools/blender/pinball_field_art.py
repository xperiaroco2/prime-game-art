"""The pinball playfield's printed floor (art #412, Gate 3) in numpy, called by pinball_field_bake.py in headless Blender:
the Earth at night from orbit under smoked glass, as in the concept sheet (batch 2026-12-22-pinball-field-sheet-l1) - its
blue limb across the field between the pops and the docking port, golden city lights and thin clouds below it, stars
above, up to the outer arch; the side lanes and the drain are near-black graphite.

An orthographic view of a sphere: a point (east, north) cm from the sphere's middle is the point (east, north) / r of the
unit disc, turned to latitude and longitude about the sub-point, where NASA's night map is sampled, and the day map for
where the land is (the lobby hall's cuts, no new download). Toward the limb the globe is squeezed onto the sheet's flatter
arc; the clouds are laid by place; the golden web links the night map's own brightest towns. Credit: "Earth imagery: NASA" (sources/nasa_earth_lobby.toml).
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
GOLD = np.array([1.00, 0.62, 0.23], np.float32)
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


def limb(x):
    """The limb's z at x: the sheet's shallow arc."""
    cx, cz, r = D["earth"]["limb"]
    return cz - np.sqrt(r * r - (x - cx) ** 2)


def lay(x, z):
    """A place on the field -> the same place on the plain orthographic globe the continents are laid out on. Below `flat`
    they are one; above it the globe is squeezed so that its limb falls on the sheet's."""
    e = D["earth"]
    x0, z0, r = e["globe"]
    zl, gl, f = limb(x), z0 - np.sqrt(np.maximum(r * r - (x - x0) ** 2, 1.0)), e["flat"]
    s = np.clip((f - z) / (f - zl), 0.0, 1.2)
    return x, np.where(z > f, z, f - (f - zl) * s - ((f - gl) - (f - zl)) * s * s)


def to_globe(x, z) -> tuple:
    """A place on the field -> (latitude, longitude, the distance from the globe's middle in its radii)."""
    e = D["earth"]
    x0, z0, r = e["globe"]
    lat0, lon0, roll = (math.radians(a) for a in e["sub"])
    gx, gz = lay(x, z)
    dx, dy = (gx - x0) / r, (z0 - gz) / r
    ex, ny = dx * math.cos(roll) + dy * math.sin(roll), dy * math.cos(roll) - dx * math.sin(roll)
    rho = np.minimum(np.sqrt(ex * ex + ny * ny), 1.0)
    c = np.arcsin(rho)
    sc, cc = np.sin(c), np.cos(c)
    lat = np.degrees(np.arcsin(np.clip(cc * math.sin(lat0) + ny * sc * math.cos(lat0) / np.maximum(rho, 1e-9), -1, 1)))
    lon = np.degrees(lon0 + np.arctan2(ex * sc, rho * cc * math.cos(lat0) - ny * sc * math.sin(lat0)))
    return lat, (lon + 180.0) % 360.0 - 180.0, rho


def from_globe(lat: float, lon: float) -> tuple | None:
    """The place on the field of a latitude and longitude; None behind the limb."""
    e = D["earth"]
    x0, z0, r = e["globe"]
    lat0, lon0, roll = (math.radians(a) for a in e["sub"])
    a, b = math.radians(lat), math.radians(lon) - lon0
    if math.sin(lat0) * math.sin(a) + math.cos(lat0) * math.cos(a) * math.cos(b) < 0.05:
        return None
    ex, ny = math.cos(a) * math.sin(b), math.cos(lat0) * math.sin(a) - math.sin(lat0) * math.cos(a) * math.cos(b)
    gx, gz = x0 + r * (ex * math.cos(roll) - ny * math.sin(roll)), z0 - r * (ex * math.sin(roll) + ny * math.cos(roll))
    if gz > e["flat"]:
        return gx, gz
    lo, hi = float(limb(gx)), e["flat"]
    for _ in range(24):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if lay(gx, m)[1] < gz else (lo, m)
    return gx, (lo + hi) / 2


def towns(lum: np.ndarray, count: int, apart: float) -> list:
    """The brightest towns of the night map [(x, z, brightness)] on the field, no two nearer than `apart` cm."""
    h, w = lum.shape
    soft = blur(lum, 2.2)
    j, i = np.nonzero(soft > 0.07)
    order = np.argsort(-soft[j, i])
    got = []
    for k in order[::1]:
        lat = CAP["lat"][1] - (j[k] + 0.5) / h * (CAP["lat"][1] - CAP["lat"][0])
        lon = CAP["lon"][0] + (i[k] + 0.5) / w * (CAP["lon"][1] - CAP["lon"][0])
        if not (26.0 < lat < 68.0 and -14.0 < lon < 48.0):
            continue
        p = from_globe(lat, lon)
        if p is None or abs(p[0]) > 36 or any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < apart * apart for q in got):
            continue
        got.append((*p, float(soft[j[k], i[k]])))
        if len(got) >= count:
            break
    return got


def draw_web(x: np.ndarray, z: np.ndarray, nodes: list, land) -> tuple:
    """Thin roads from every town to its nearest few, bent a little, where they run over land; and the towns' own sparks."""
    e = D["earth"]
    rng = np.random.default_rng(9)
    px = float(x[0, 1] - x[0, 0])
    web, spark = np.zeros(x.shape, np.float32), np.zeros(x.shape, np.float32)
    done = set()

    def window(x0, x1, z0, z1):
        i0, i1 = int((x0 + geom.HX) / px), int((x1 + geom.HX) / px) + 1
        j0, j1 = int((z0 + geom.HZ) / px), int((z1 + geom.HZ) / px) + 1
        return np.s_[max(j0, 0):max(j1, 0), max(i0, 0):max(i1, 0)]
    for a, p in enumerate(nodes):
        near = sorted((math.dist(p[:2], q[:2]), b) for b, q in enumerate(nodes) if b != a)
        for dist, b in near[:e["web_links"] + (a < e["sparks"]) * 6]:
            if dist > e["web_reach"] * (1.6 if a < e["sparks"] else 1.0) or (min(a, b), max(a, b)) in done:
                continue
            done.add((min(a, b), max(a, b)))
            q = nodes[b]
            pts = [p[:2]]
            for t in (0.33, 0.67):
                pts.append((p[0] + (q[0] - p[0]) * t + rng.normal(0, 0.02) * dist, p[1] + (q[1] - p[1]) * t + rng.normal(0, 0.02) * dist))
            pts.append(q[:2])
            for u, v in zip(pts, pts[1:]):
                sl = window(min(u[0], v[0]) - 0.3, max(u[0], v[0]) + 0.3, min(u[1], v[1]) - 0.3, max(u[1], v[1]) + 0.3)
                if web[sl].size:
                    d = seg(x[sl], z[sl], u, v)
                    web[sl] = np.maximum(web[sl], np.exp(-(d / e["web_width"]) ** 2) * (0.6 + 0.4 * min(p[2], q[2])))
    for k, (sx, sz, br) in enumerate(nodes):
        size = 0.07 + 0.12 * br
        big = k < e["sparks"]
        reach = 2.4 if big else 0.5
        sl = window(sx - reach, sx + reach, sz - reach, sz + reach)
        if not spark[sl].size:
            continue
        dx, dz = x[sl] - sx, z[sl] - sz
        q = np.hypot(dx, dz)
        s = np.exp(-(q / size) ** 2) * (0.5 + 0.5 * br)
        if big:                                            # the largest towns glint: a soft halo and four thin rays
            a, b = (dx + dz) / math.sqrt(2), (dx - dz) / math.sqrt(2)
            s = s + 0.24 * np.exp(-q / 0.34) + 0.40 * (np.exp(-np.abs(dx) / 0.035 - np.abs(dz) / 0.45) + np.exp(-np.abs(dz) / 0.035 - np.abs(dx) / 0.45))
            s = s + 0.26 * (np.exp(-np.abs(a) / 0.03 - np.abs(b) / 0.36) + np.exp(-np.abs(b) / 0.03 - np.abs(a) / 0.36))
        spark[sl] = np.maximum(spark[sl], s)
    return web * land, spark


def cloud_cover(clouds: np.ndarray, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """NASA's clouds over the Atlantic laid along the limb where the sheet has them: broken fields of small ones, their
    rows bending with the globe and thinning into streaks toward its edge. rows: middle x, z, half widths, gain, the
    longitude and latitude taken from, cm per degree."""
    e = D["earth"]
    ch, cw = clouds.shape
    cx, cz, r = e["cloud_axis"]
    depth = r - np.hypot(x - cx, z - cz)                                        # cm inside the limb
    along = np.arctan2(x - cx, cz - z) * r
    steep = np.degrees(np.arccos(np.clip(1.0 - np.maximum(depth, 0.0) / 78.0, -1.0, 1.0)))       # the slant
    out = np.zeros(x.shape, np.float32)
    lon0, lon1, lat0, lat1 = e["cloud_box"]

    def fold(a, lo, hi):             # there and back inside the box of small clouds: it has no seam
        t = np.mod(a - lo, 2 * (hi - lo))
        return lo + np.minimum(t, 2 * (hi - lo) - t)
    ragged = sample(noise(512, 77, 1.9), x * 5.0, z * 5.0, True)
    for mx, mz, bx, bz, gain, lo, la, per in e["cloud_fields"]:
        m = np.exp(-(((x - mx) / bx) ** 2 + ((z - mz) / bz) ** 2) ** 1.5)
        m = smooth(0.10, 0.85, m + 0.45 * ragged)
        d0 = r - math.hypot(mx - cx, mz - cz)
        s0 = math.degrees(math.acos(max(-1.0, min(1.0, 1.0 - max(d0, 0.0) / 78.0))))
        a0 = math.atan2(mx - cx, cz - mz) * r
        u = (fold(lo + (along - a0) / per, lon0, lon1) - CAP["lon"][0]) / 120.0 * cw - 0.5
        v = (CAP["lat"][1] - fold(la - (steep - s0) * 1.34 / per, lat0, lat1)) / 90.0 * ch - 0.5
        out = np.maximum(out, gain * m * (0.42 + 0.58 * np.clip(1.6 * sample(clouds, u, v), 0, 1)))
    # the cover breaks into small puffs combed along the wind
    c, s = math.cos(math.radians(e["streak"])), math.sin(math.radians(e["streak"]))
    p, q = x * c - z * s, x * s + z * c
    puffs = [noise(1024, 78, 1.15), noise(1024, 80, 0.75)]
    puffs = [k / k.std() for k in puffs]
    g = 0.80 * sample(puffs[0], p * 6.0, q * 15.0, True) + 0.45 * sample(puffs[1], p * 12.0 + 300.0, q * 20.0, True)
    least = 2.15 - 2.15 * out
    return smooth(least, least + e["cloud_full"], g) * smooth(0.04, 0.35, out)


def earth(night: np.ndarray, clouds: np.ndarray, day: np.ndarray, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    e = D["earth"]
    rag = [sample(noise(1024, s, 1.25), x * 9.0, z * 9.0, True) * e["shore_rag"] for s in (81, 82)]      # broken shores
    lat, lon, rho = to_globe(x + rag[0], z + rag[1])
    h, w = night.shape[:2]
    u = (lon - CAP["lon"][0]) / (CAP["lon"][1] - CAP["lon"][0]) * w - 0.5
    v = (CAP["lat"][1] - lat) / (CAP["lat"][1] - CAP["lat"][0]) * h - 0.5
    lum_map = night @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = sample(lum_map, u, v)
    halo = sample(blur(np.clip(lum_map - 0.32, 0, 1), 5.0), u, v) + 0.7 * sample(blur(np.clip(lum_map - 0.32, 0, 1), 16.0), u, v)
    dh, dw = day.shape[:2]
    shore = blur(smooth(-0.10, -0.02, day[..., 0] - day[..., 2]), 0.8)
    land = sample(shore, (lon + 180.0) / 360.0 * dw - 0.5, (90.0 - lat) / 180.0 * dh - 0.5)
    # the day map's ice and haze read as specks of land: a plainer shore far north, none in the open Atlantic
    plain = smooth(0.35, 0.65, sample(blur(shore, 6.0), (lon + 180.0) / 360.0 * dw - 0.5, (90.0 - lat) / 180.0 * dh - 0.5))
    north = 1.0 - smooth(2.0, 8.0, z)
    land = (land * (1 - north) + plain * north) * np.maximum(smooth(-12.5, -11.0, lon), 1.0 - smooth(28.0, 30.0, lat))
    cx, cz, r = e["limb"]
    inward = r - np.hypot(x - cx, z - cz)                                  # cm inside the limb
    inside = smooth(0.0, 0.10, inward)
    slant = np.clip(inward / 30.0, 0.0, 1.0)
    # the towns' own land, not the ice near the limb; the lights thin out north and east, as on the sheet
    settled = smooth(e["web_north"][0], e["web_north"][1], z) * land
    settled = settled * (0.55 + 0.45 * smooth(2.0, 15.0, z)) * (1.0 - 0.32 * smooth(16.0, 31.0, x))
    web, spark = draw_web(x, z, towns(lum_map, e["towns"], e["towns_apart"]), settled)
    lights = np.clip((lum - e["light_from"]) / (1.0 - e["light_from"]), 0.0, 1.0)
    grit = sample(noise(1024, 83, 0.35), x * 17.0, z * 17.0, True)            # a city is a crowd of small lights
    core = np.power(lights, 1.15) * e["light_gain"] * settled * np.clip(0.62 + 2.2 * grit, 0.12, 1.6)
    sea = np.array([0.015, 0.100, 0.168], np.float32)
    soil = np.array(e["soil"], np.float32) * (1.0 + 0.5 * sample(noise(512, 62, 1.6), x * 6.0, z * 6.0, True))[..., None] + np.clip(lum, 0, 1)[..., None] * np.array([0.13, 0.11, 0.09], np.float32)
    swell = sample(noise(512, 61, 2.0), x * 4.0, z * 4.0, True)
    dry = land * smooth(-2.0, 13.0, z)                                       # the ice near the limb is no dark land
    ground = sea * (1.0 + 0.35 * swell)[..., None] * (1 - dry[..., None]) + soil * dry[..., None]
    px = float(x[0, 1] - x[0, 0])
    gz, gx = np.gradient(blur(land, 1.0), px)
    far = np.abs(land - 0.5) / np.maximum(np.hypot(gx, gz), 0.25)             # cm from the shore
    bead = np.clip(0.42 + 2.4 * sample(noise(1024, 84, 0.5), x * 13.0, z * 13.0, True), 0.05, 1.5)
    coast = (np.exp(-(far / e["coast_width"]) ** 2) * bead + 0.13 * np.exp(-far / 0.22)) * (settled > 0.02) * smooth(4.0, 14.0, z)
    coast = coast * (1.0 - 0.45 * smooth(16.0, 31.0, x))
    warm = np.clip(0.35 + 3.0 * sample(blur(lum_map, 10.0), u, v), 0.0, 1.0)     # a lit shore, not every shore
    ground = ground + (coast * warm)[..., None] * GOLD * e["coast_gain"]
    img = ground + (halo * settled)[..., None] * np.array([1.0, 0.58, 0.18], np.float32) * e["halo_gain"]
    img = img + (web * e["web_gain"] * np.clip(0.55 + 2.4 * grit, 0.10, 1.7))[..., None] * GOLD
    # the villages: a fine dust of lights, thick round the towns
    crowd = np.clip(0.004 + 0.30 * sample(blur(lum_map, 6.0), u, v) + 0.35 * lights, 0.0, 0.45)
    rng = np.random.default_rng(14)
    dust = np.zeros(x.shape, np.float32)
    for step, gain in ((19.0, 1.0), (12.0, 1.25)):
        seed, br = rng.random((1600, 1600), np.float32), rng.random((1600, 1600), np.float32) ** 2
        jj, ii = np.floor(z * step).astype(np.int32), np.floor(x * step).astype(np.int32)
        fx, fz = x * step - ii - 0.5, z * step - jj - 0.5
        on = seed[jj % 1600, ii % 1600] > 1.0 - crowd
        dust = np.maximum(dust, on * (0.25 + gain * br[jj % 1600, ii % 1600]) * np.exp(-(fx * fx + fz * fz) / 0.10))
    dust = dust * settled
    img = img + (dust * e["dust_gain"])[..., None] * GOLD
    glow = np.maximum(core, spark * e["spark_gain"] * settled)
    img = img + glow[..., None] * (GOLD + np.clip(glow - 0.35, 0, 1)[..., None] * np.array([0.3, 0.55, 0.65], np.float32))
    cl = cloud_cover(clouds.mean(-1), x, z)
    cloud = cl * e["cloud_gain"] * np.clip(0.85 + 0.50 * sample(noise(1024, 79, 1.5), x * 6.0, z * 8.0, True), 0.25, 1.25)
    img = img * (1 - 0.8 * cloud[..., None]) + cloud[..., None] * np.array(e["cloud_tint"], np.float32)
    haze = np.exp(-slant * 7.0)[..., None]
    img = img * (1 - 0.35 * haze) + haze * np.array([0.08, 0.30, 0.62], np.float32) * 0.55
    d = -inward                                                             # cm past the limb
    fade = 0.42 + 0.58 * np.exp(-((x - e["glow_at"]) / 24.0) ** 2)
    rim = (0.80 * np.exp(-np.maximum(d, 0) / 0.30) + 0.42 * np.exp(-np.maximum(d, 0) / 2.2) + 0.20 * np.exp(-np.maximum(d, 0) / 8.0)) * fade
    rng = np.random.default_rng(12)
    space = np.array([0.062, 0.082, 0.104], np.float32) + 0.0 * x[..., None]
    # a faint river of stars rising from the limb to the right, as on the sheet
    hx, hz, tx, tz, wide = e["river"]
    ln = math.hypot(tx - hx, tz - hz)
    ux, uz = (tx - hx) / ln, (tz - hz) / ln
    t, off = ((x - hx) * ux + (z - hz) * uz) / ln, (x - hx) * -uz + (z - hz) * ux
    puff = 0.5 + 0.9 * sample(noise(512, 5, 1.9), x * 4.0, z * 4.0, True) + 0.45 * sample(noise(512, 6, 1.2), x * 9.0, z * 9.0, True)
    river = np.exp(-(off / (wide * (0.6 + 0.5 * np.clip(t, 0, 1)))) ** 2) * smooth(-0.15, 0.1, t) * (1 - smooth(0.35, 1.05, t))
    space = space + (river * np.clip(puff, 0, 1.4))[..., None] * np.array([0.070, 0.140, 0.260], np.float32) * e["river_gain"]
    px = float(x[0, 1] - x[0, 0])
    stars = np.zeros(x.shape, np.float32)
    many = [(3600, 0.034, 0.18, 0.60, 0), (1300, 0.032, 0.25, 0.7, 1), (260, 0.055, 0.6, 1.0, 0), (18, 0.080, 0.9, 1.3, 0)]
    for n, size, lo, hi, in_river in many:
        if in_river:
            tt, oo = rng.uniform(0, 1, n), rng.normal(0, wide * 0.8, n)
            xs, zs = hx + ux * ln * tt - uz * oo, hz + uz * ln * tt + ux * oo
        else:
            xs, zs = rng.uniform(-36, 36, n), rng.uniform(-65, -8, n)
        for sx, sz, br in zip(xs, zs, rng.uniform(lo, hi, n)):
            i, j = int((sx + 36) / px), int((sz + 65) / px)
            k = 3 + int(size * (9 if size > 0.07 else 3) / px)
            sl = np.s_[max(j - k, 0):max(j + k + 1, 0), max(i - k, 0):max(i + k + 1, 0)]
            q = np.hypot(x[sl] - sx, z[sl] - sz)
            stars[sl] += br * (np.exp(-(q / size) ** 2) + (0.16 * np.exp(-q / (size * 2.5)) if size > 0.07 else 0))
    space = space + stars[..., None] * np.array([0.66, 0.84, 1.0], np.float32)
    space = space * (1 - np.clip(rim, 0, 1))[..., None] + rim[..., None] * (np.array([0.10, 0.42, 0.92], np.float32) + np.clip(rim - 0.7, 0, 1)[..., None] * 0.8)
    rim_in = 0.45 * np.exp(np.minimum(d, 0) / 0.6) * fade
    img = img + rim_in[..., None] * np.array([0.14, 0.50, 1.00], np.float32)
    return space * (1 - inside[..., None]) + img * inside[..., None]


def board(earth_dir: Path, width: int) -> dict:
    """{'art': the printed picture (stored sRGB values), 'band': 0..1 where the bare graphite is}, the top row first."""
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
    # under the lanes the same picture runs on behind near-black glass; low on the field it is clear again
    e = D["earth"]
    outside = 1.0 - smooth(-0.6, 1.6, d)
    clear = np.maximum(smooth(*e["lane_clear"], z), 1.0 - smooth(-56.0, -44.0, z))
    img = img * (1.0 - (1.0 - e["lane_dark"]) * outside * (1.0 - clear))[..., None]
    k = (outside * (1.0 - clear) * e["lane_grey"])[..., None]                  # the lane's own graphite shows through
    grain = sample(noise(1024, 21, 0.6), x * 14.0, z * 14.0, True)
    img = img * (1 - k) + k * (0.150 + 0.040 * grain)[..., None] * np.array([0.92, 1.03, 1.06], np.float32)
    low = smooth(30.0, 52.0, z)
    img = img * (1.0 - 0.40 * low * smooth(0.0, -14.0, d))[..., None]
    # the shooter lane's bare graphite
    bv = 0.135 + 0.050 * grain
    band = smooth(30.0, 30.5, x) * smooth(-35.5, -33.0, z)
    img = img * (1 - band[..., None]) + bv[..., None] * np.array([0.94, 1.02, 1.08], np.float32) * band[..., None]
    return {"art": np.clip(img, 0.0, 1.0).astype(np.float32), "band": band.astype(np.float32)}


if __name__ == "__main__":
    out, earth_dir = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:][:2])
    got = board(earth_dir, 2048)
    save(got["art"], out / "art.png")
    print("PINBALL_ART", got["art"].shape)
