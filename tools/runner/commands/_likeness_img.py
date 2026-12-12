"""Images for the likeness gate (prime-game#1799), standard library only: read any 8-bit non-interlaced PNG (grey, RGB,
palette, with or without alpha; every row filter), write RGB PNGs, find a figure on a plain background, crop, scale,
paste, flatten a figure to its silhouette, make the decoy and print labels in a small bitmap font. An image is RGB,
row-major."""

from __future__ import annotations

import colorsys
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass
class Img:
    w: int
    h: int
    px: bytearray  # RGB, row-major, 3 * w * h bytes

    @staticmethod
    def blank(w: int, h: int, rgb: tuple[int, int, int]) -> "Img":
        return Img(w, h, bytearray(bytes(rgb) * (w * h)))

    def get(self, x: int, y: int) -> tuple[int, int, int]:
        i = 3 * (y * self.w + x)
        return self.px[i], self.px[i + 1], self.px[i + 2]


# ---------------------------------------------------------------- PNG


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, height: int, stride: int, bpp: int) -> list[bytearray]:
    rows: list[bytearray] = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        kind = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if kind == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif kind == 2:
            line = bytearray((a + b) & 0xFF for a, b in zip(line, prev))
        elif kind == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif kind == 4:
            for i in range(stride):
                if i >= bpp:
                    line[i] = (line[i] + _paeth(line[i - bpp], prev[i], prev[i - bpp])) & 0xFF
                else:
                    line[i] = (line[i] + prev[i]) & 0xFF
        elif kind != 0:
            raise ValueError(f"unknown PNG row filter {kind}")
        rows.append(line)
        prev = line
    return rows


def read_png(path: Path) -> Img:
    """Any 8-bit, non-interlaced PNG as RGB; alpha (an alpha channel or tRNS) is composited over white."""
    data = Path(path).read_bytes()
    if data[:8] != SIGNATURE:
        raise ValueError(f"{path} is not a PNG")
    pos, idat, palette, trns = 8, bytearray(), b"", b""
    width = height = depth = colour = interlace = 0
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body[:13])
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
        pos += 12 + n
    if depth != 8 or interlace:
        raise ValueError(f"{path}: only 8-bit, non-interlaced PNGs (bit depth {depth}, interlace {interlace})")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour)
    if channels is None:
        raise ValueError(f"{path}: PNG colour type {colour}")
    rows = _unfilter(zlib.decompress(bytes(idat)), height, width * channels, channels)
    if colour == 3:  # tRNS: an alpha per palette entry, the rest opaque; composited over white like colour type 6
        alphas = trns + b"\xff" * (len(palette) // 3 - len(trns))
        palette = b"".join(bytes((palette[3 * i + c] * a + 255 * (255 - a)) // 255 for c in range(3))
                           for i, a in enumerate(alphas[:len(palette) // 3]))
    key = None  # tRNS of a grey or RGB image: the one colour that is fully transparent
    if colour == 0 and len(trns) >= 2:
        key = bytes([struct.unpack(">H", trns[:2])[0] & 0xFF] * 3)
    elif colour == 2 and len(trns) >= 6:
        key = bytes(struct.unpack(">H", trns[i:i + 2])[0] & 0xFF for i in (0, 2, 4))
    px = bytearray(3 * width * height)
    out = 0
    for line in rows:
        if colour == 2:
            px[out:out + 3 * width] = line
        elif colour == 6:
            rgb = bytearray(3 * width)
            for c in range(3):
                src = line[c::4]
                alpha = line[3::4]
                rgb[c::3] = bytes((v * a + 255 * (255 - a)) // 255 for v, a in zip(src, alpha))
            px[out:out + 3 * width] = rgb
        elif colour in (0, 4):
            grey = line[::channels]
            if colour == 4:
                grey = bytes((v * a + 255 * (255 - a)) // 255 for v, a in zip(grey, line[1::2]))
            rgb = bytearray(3 * width)
            for c in range(3):
                rgb[c::3] = grey
            px[out:out + 3 * width] = rgb
        else:
            px[out:out + 3 * width] = b"".join(palette[3 * i:3 * i + 3] for i in line)
        if key is not None:
            for x in range(width):
                if px[out + 3 * x:out + 3 * x + 3] == key:
                    px[out + 3 * x:out + 3 * x + 3] = b"\xff\xff\xff"
        out += 3 * width
    return Img(width, height, px)


def png_bytes(img: Img) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    stride = 3 * img.w
    raw = b"".join(b"\x00" + bytes(img.px[y * stride:(y + 1) * stride]) for y in range(img.h))
    head = struct.pack(">IIBBBBB", img.w, img.h, 8, 2, 0, 0, 0)
    return SIGNATURE + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def write_png(path: Path, img: Img) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes(img))
    return path


# ---------------------------------------------------------------- the figure


def background(img: Img) -> tuple[int, int, int]:
    """The plain background's colour: the per-channel median of the border pixels."""
    pts = [img.get(x, y) for x in range(0, img.w, 4) for y in (0, img.h - 1)]
    pts += [img.get(x, y) for y in range(0, img.h, 4) for x in (0, img.w - 1)]
    return tuple(sorted(p[c] for p in pts)[len(pts) // 2] for c in range(3))  # type: ignore[return-value]


def mask(img: Img, bg: tuple[int, int, int], tol: int) -> bytearray:
    """1 where a pixel differs from bg by more than tol in some channel."""
    br, bgg, bb = bg
    px = img.px
    return bytearray(
        1 if max(abs(px[i] - br), abs(px[i + 1] - bgg), abs(px[i + 2] - bb)) > tol else 0
        for i in range(0, len(px), 3)
    )


def figure_box(img: Img, tol: int = 28, region: tuple[int, int, int, int] | None = None,
               min_run: int = 3) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1), x1 and y1 exclusive: the bounding box of the figure inside region (default the whole image),
    the rows and columns with at least min_run pixels unlike the background (so noise and a faint floor shadow at the
    edges do not count). Raises ValueError when nothing is there."""
    rx0, ry0, rx1, ry1 = region or (0, 0, img.w, img.h)
    m = mask(img, background(img), tol)
    rows = [sum(m[y * img.w + rx0:y * img.w + rx1]) for y in range(ry0, ry1)]
    cols = [sum(m[y * img.w + x] for y in range(ry0, ry1)) for x in range(rx0, rx1)]
    ys = [ry0 + i for i, n in enumerate(rows) if n >= min_run]
    xs = [rx0 + i for i, n in enumerate(cols) if n >= min_run]
    if not ys or not xs:
        raise ValueError("no figure on the background")
    return xs[0], ys[0], xs[-1] + 1, ys[-1] + 1


def crop(img: Img, box: tuple[int, int, int, int]) -> Img:
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.w, x1), min(img.h, y1)
    w = x1 - x0
    px = bytearray()
    for y in range(y0, y1):
        px += img.px[3 * (y * img.w + x0):3 * (y * img.w + x0 + w)]
    return Img(w, y1 - y0, px)


def scale(img: Img, w: int, h: int) -> Img:
    """Bilinear, with a box pre-pass halving the image while it is over twice the target (no aliasing)."""
    while img.w >= 2 * w and img.h >= 2 * h:
        img = _half(img)
    out = bytearray(3 * w * h)
    sx = img.w / w
    sy = img.h / h
    src = img.px
    xs = []
    for x in range(w):
        fx = min(max((x + 0.5) * sx - 0.5, 0.0), img.w - 1.0)
        x0 = int(fx)
        x1 = min(x0 + 1, img.w - 1)
        xs.append((3 * x0, 3 * x1, fx - x0))
    o = 0
    for y in range(h):
        fy = min(max((y + 0.5) * sy - 0.5, 0.0), img.h - 1.0)
        y0 = int(fy)
        y1 = min(y0 + 1, img.h - 1)
        ty = fy - y0
        r0, r1 = 3 * y0 * img.w, 3 * y1 * img.w
        for a, b, tx in xs:
            for c in range(3):
                top = src[r0 + a + c] + (src[r0 + b + c] - src[r0 + a + c]) * tx
                bot = src[r1 + a + c] + (src[r1 + b + c] - src[r1 + a + c]) * tx
                out[o] = int(top + (bot - top) * ty + 0.5)
                o += 1
    return Img(w, h, out)


def _half(img: Img) -> Img:
    w, h = img.w // 2, img.h // 2
    out = bytearray(3 * w * h)
    src, stride = img.px, 3 * img.w
    o = 0
    for y in range(h):
        r0, r1 = 2 * y * stride, (2 * y + 1) * stride
        for x in range(w):
            i = 6 * x
            for c in range(3):
                out[o] = (src[r0 + i + c] + src[r0 + i + 3 + c] + src[r1 + i + c] + src[r1 + i + 3 + c] + 2) >> 2
                o += 1
    return Img(w, h, out)


def paste(dst: Img, src: Img, x: int, y: int) -> None:
    for row in range(src.h):
        ty = y + row
        if not 0 <= ty < dst.h:
            continue
        sx0 = max(0, -x)
        sx1 = min(src.w, dst.w - x)
        if sx1 <= sx0:
            continue
        d = 3 * (ty * dst.w + x + sx0)
        s = 3 * (row * src.w + sx0)
        dst.px[d:d + 3 * (sx1 - sx0)] = src.px[s:s + 3 * (sx1 - sx0)]


def outside(img: Img, tol: int) -> bytearray:
    """1 for the background reached from the image's border through pixels within tol of the background colour (a
    flood fill): what is not reached is the figure, its pale parts and its holes included."""
    bg = background(img)
    near = mask(img, bg, tol)  # 1: unlike the background
    w, h = img.w, img.h
    seen = bytearray(w * h)
    stack = [i for i in list(range(w)) + list(range((h - 1) * w, h * w)) + list(range(0, h * w, w))
             + list(range(w - 1, h * w, w)) if not near[i]]
    for i in stack:
        seen[i] = 1
    while stack:
        i = stack.pop()
        x = i % w
        for j in (i - w, i + w, i - 1 if x else -1, i + 1 if x < w - 1 else -1):
            if 0 <= j < w * h and not seen[j] and not near[j]:
                seen[j] = 1
                stack.append(j)
    return seen


def silhouette(img: Img, tol: int = 8, fill: tuple[int, int, int] = (128, 128, 130)) -> Img:
    """The figure flattened to one flat grey on its own background: every detail, colour zone and shading gone, only
    its outline kept (the decoy: the "raw simplification" a likeness critic must score low). tol is small: a render's
    background is one flat colour."""
    out_ = outside(img, tol)
    out = Img(img.w, img.h, bytearray(img.px))
    colour = bytes(fill)
    for i, bg in enumerate(out_):
        if not bg:
            out.px[3 * i:3 * i + 3] = colour
    return out


def decoy(img: Img, keep: float, hue_turn_deg: float, grey_below: float, grey_hue_deg: float, grey_sat: float,
          tol: int = 8) -> Img:
    """The build's render with its design broken, so it stays unlike the concept however good the build gets: only the
    top `keep` of the figure's height is kept (the rest is background: parts missing, and on a sheet, scaled to the
    figure's height, a different silhouette class), every colour's hue is turned by hue_turn_deg, and a grey part
    is coloured grey_hue_deg at grey_sat, blended in as the saturation falls under grey_below (a wrong colour scheme;
    the figure's anti-aliased edge keeps its colour). The render's light,
    shading and finish stay, so it looks like a real build: a lenient critic still rates its polish."""
    bg = background(img)
    out_ = outside(img, tol)
    x0, y0, x1, y1 = figure_box(img, tol)
    cut = y0 + max(1, round(keep * (y1 - y0)))
    out = Img(img.w, img.h, bytearray(img.px))
    turn = hue_turn_deg / 360.0
    for i, is_bg in enumerate(out_):
        if is_bg:
            continue
        if i // img.w >= cut:
            out.px[3 * i:3 * i + 3] = bytes(bg)
            continue
        src = img.px[3 * i:3 * i + 3]
        h, l, s = colorsys.rgb_to_hls(*(c / 255.0 for c in src))
        turned = colorsys.hls_to_rgb((h + turn) % 1.0, l, s)
        grey = colorsys.hls_to_rgb(grey_hue_deg / 360.0, l, grey_sat)
        # blended, never switched: a part's colour moves smoothly from turned to grey_hue as it greys, so a pale skin
        # near the limit gets no blotches, and an anti-aliased edge (near the background) keeps its own colour, so the
        # outline gets no halo
        w = max(0.0, 1.0 - s / grey_below)
        edge = min(1.0, max(abs(src[c] - bg[c]) for c in range(3)) / 48.0)
        out.px[3 * i:3 * i + 3] = bytes(
            round(255 * ((1 - edge) * src[c] / 255.0 + edge * ((1 - w) * turned[c] + w * grey[c]))) for c in range(3))
    return out


def unlike(build: Img, other: Img, tol: int = 8, step: int = 16) -> float:
    """The share of the build's figure pixels that other no longer shows: gone to its background, or a channel moved by
    more than step (16: a pale skin turned from pale teal to pale pink moves its channels by about 20). 1.0: nothing
    of the build's look is left; 0.0: the same picture."""
    out_ = outside(build, tol)
    bg = background(other)
    total = changed = 0
    for i, is_bg in enumerate(out_):
        if is_bg:
            continue
        total += 1
        a, b = build.px[3 * i:3 * i + 3], other.px[3 * i:3 * i + 3]
        if tuple(b) == bg or max(abs(a[c] - b[c]) for c in range(3)) > step:
            changed += 1
    return changed / total if total else 0.0


# ---------------------------------------------------------------- labels

# 5 x 7 glyphs, each row 5 bits from the left (only what the gate prints: capitals, digits, a little punctuation).
FONT: dict[str, tuple[int, ...]] = {
    "A": (14, 17, 17, 31, 17, 17, 17), "B": (30, 17, 17, 30, 17, 17, 30), "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30), "E": (31, 16, 16, 30, 16, 16, 31), "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15), "H": (17, 17, 17, 31, 17, 17, 17), "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12), "K": (17, 18, 20, 24, 20, 18, 17), "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17), "N": (17, 17, 25, 21, 19, 17, 17), "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16), "Q": (14, 17, 17, 17, 21, 18, 13), "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30), "T": (31, 4, 4, 4, 4, 4, 4), "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4), "W": (17, 17, 17, 21, 21, 21, 10), "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4), "Z": (31, 1, 2, 4, 8, 16, 31),
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14), "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (31, 2, 4, 2, 1, 17, 14), "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8), "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    " ": (0, 0, 0, 0, 0, 0, 0), "-": (0, 0, 0, 31, 0, 0, 0), ".": (0, 0, 0, 0, 0, 12, 12),
    ":": (0, 12, 12, 0, 12, 12, 0), "/": (1, 1, 2, 4, 8, 16, 16), "(": (2, 4, 8, 8, 8, 4, 2),
    ")": (8, 4, 2, 2, 2, 4, 8), "#": (10, 10, 31, 10, 31, 10, 10), "_": (0, 0, 0, 0, 0, 0, 31),
    "=": (0, 0, 31, 0, 31, 0, 0), ",": (0, 0, 0, 0, 12, 4, 8), "+": (0, 4, 4, 31, 4, 4, 0),
}


def text_width(text: str, size: int) -> int:
    return max(0, len(text) * 6 * size - size)


def text(img: Img, x: int, y: int, words: str, size: int, rgb: tuple[int, int, int]) -> None:
    """Prints words (upper-cased; an unknown character as a space) with its top left at (x, y), each font pixel a
    size x size square."""
    colour = bytes(rgb) * size
    for k, ch in enumerate(words.upper()):
        rows = FONT.get(ch, FONT[" "])
        for r, bits in enumerate(rows):
            for c in range(5):
                if bits & (16 >> c):
                    px = x + (6 * k + c) * size
                    for dy in range(size):
                        py = y + r * size + dy
                        if 0 <= py < img.h and 0 <= px and px + size <= img.w:
                            i = 3 * (py * img.w + px)
                            img.px[i:i + 3 * size] = colour


def fill_rect(img: Img, box: tuple[int, int, int, int], rgb: tuple[int, int, int]) -> None:
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.w, x1), min(img.h, y1)
    line = bytes(rgb) * (x1 - x0)
    for y in range(y0, y1):
        i = 3 * (y * img.w + x0)
        img.px[i:i + len(line)] = line
