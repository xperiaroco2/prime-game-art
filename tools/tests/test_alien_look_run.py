"""The plain-Python parts of the recovered aliens' look driver (tools/blender/alien_look_run.py, art #393): the GLB's
embedded images, the PNG reader under every row filter, the body mask and the median."""
import json
import math
import struct
import sys
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import alien_look_run as L  # noqa: E402


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def encode(rows, ch, filters):
    """A PNG of the pixel rows (lists of channel bytes), each row under its own filter type."""
    w = len(rows[0]) // ch
    raw, prev = b"", [0] * (w * ch)
    for row, f in zip(rows, filters):
        out = []
        for x, v in enumerate(row):
            a = row[x - ch] if x >= ch else 0
            c = prev[x - ch] if x >= ch else 0
            pred = [0, a, prev[x], (a + prev[x]) // 2, paeth(a, prev[x], c)][f]
            out.append((v - pred) & 255)
        raw += bytes([f]) + bytes(out)
        prev = row

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    ihdr = struct.pack(">IIBBBBB", w, len(rows), 8, 2 if ch == 3 else 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


ROWS = [[(x * 37 + y * 91 + c * 13) % 256 for x in range(6) for c in range(3)] for y in range(5)]


class HeadMask(unittest.TestCase):
    """art #450: the GLB's metallicRoughness texture lost the mask's R and B; the coat map has the eyes."""

    def test_the_eyes_come_from_the_coat(self):
        mask = encode([[255, 10, 255, 255, 128, 255, 255, 60, 255]], 3, [0])
        coat = encode([[255, 0, 0, 0, 0, 0, 55, 0, 0]], 3, [0])
        self.assertEqual(L.png_pixels(L.head_mask(mask, coat)),
                         (3, 1, 3, bytes([0, 10, 0, 255, 128, 255, 200, 60, 200])))

    def test_a_coat_without_eyes_or_of_another_size_is_refused(self):
        mask = encode([[255, 10, 255, 255, 128, 255]], 3, [0])
        with self.assertRaises(ValueError):
            L.head_mask(mask, encode([[0] * 6], 3, [0]))
        with self.assertRaises(ValueError):
            L.head_mask(mask, encode([[255, 0, 0]], 3, [0]))


class Pits(unittest.TestCase):
    """art #450: the nostrils' insides in the mask's alpha."""
    BOX = {"x": (0.0, 1.0), "y": (0.0, 1.0), "z0": 0.0, "slope": 0.0, "depth": (0.1, 0.3), "far": 1.0}

    @staticmethod
    def quad(z, x=0.5):
        a, b, c, d = [((x, 0.5, z), uv) for uv in ((0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0))]
        return [(a, b, c), (a, c, d)]

    def test_depth_to_alpha(self):
        for z, want in ((0.0, 255), (-0.1, 255), (-0.2, 128), (-0.5, 0)):
            a = L.pit_alpha(8, 4, self.quad(z), bytes(32), self.BOX)
            self.assertAlmostEqual(a[1], want, delta=1)
            self.assertEqual(a[7], 255)  # outside the island
        a = L.pit_alpha(8, 4, self.quad(-0.5), b"\1" * 32, self.BOX)
        self.assertEqual((a[1], a[4]), (0, 255))  # the margin leaves another island's texel alone

    def test_a_ragged_edge_becomes_a_smooth_curve(self):
        pts = [(math.radians(d), 1.0 + (0.05 if d % 2 else -0.05)) for d in range(360)]
        curve = L.rim_curve(pts, math.radians(4))
        self.assertTrue(all(abs(curve(math.radians(d)) - 1.0) < 0.002 for d in range(-180, 180, 7)))
        with self.assertRaisesRegex(ValueError, "gap"):
            L.rim_curve(pts[:180], math.radians(4))

    def test_the_iris_s_circle_and_its_field(self):
        ring = [(math.sin(0.3) * math.cos(a), math.sin(0.3) * math.sin(a), math.cos(0.3)) for a in range(30)]
        axis, half = L.cap(ring + [(0.0, 0.1, math.sqrt(0.99))])  # one point off it: the glint's
        self.assertAlmostEqual(half, 0.3, places=5)
        self.assertAlmostEqual(axis[2], 1.0, places=5)
        glint = (0.3, 0.0, 0.1)
        self.assertAlmostEqual(L.iris_field([0, 0, 1], axis, half, glint), 0.8, places=5)
        self.assertEqual(L.iris_field([1, 0, 0], axis, half, glint), 0.0)
        self.assertAlmostEqual(L.iris_field([0.09, 0, math.sqrt(1 - 0.0081)], axis, half, glint), 1.0, places=3)

    def test_outside_the_box_nothing(self):
        self.assertEqual(min(L.pit_alpha(8, 4, self.quad(-0.5, x=2.0), bytes(32), self.BOX)), 255)
        self.assertEqual(min(L.pit_alpha(8, 4, self.quad(-2.0), bytes(32), self.BOX)), 255)  # the head's back

    def test_the_neck_s_shade_is_none_at_the_body_s_seam(self):
        neck = {"seam": 1.0, "full": 1.1, "top": 1.2, "end": 1.3, "z": (0.0, 0.1)}
        at = [L.neck_share(q, **neck) for q in ((0, 1.0, 0), (0, 1.15, 0), (0, 1.3, 0), (0, 1.15, 0.1))]
        self.assertEqual(at, [0, 1, 0, 0])

    def test_the_sphere_of_an_eye(self):
        pts = [(1 + 2 * x, 2 + 2 * y, 3 + 2 * z) for x, y, z in
               ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0.6, 0.8, 0))]
        mid, r = L.sphere(pts)
        self.assertEqual([round(v, 6) for v in (*mid, r)], [1, 2, 3, 2])

    def test_rgba_round_trip(self):
        px = bytes(range(24))
        self.assertEqual(L.png_pixels(L.png_rgba(3, 2, px)), (3, 2, 4, px))


class Png(unittest.TestCase):
    def test_every_filter(self):
        for ch in (3, 4):
            rows = [[(v * 7 + k) % 256 for k, v in enumerate(r[:4 * ch])] for r in ROWS]
            w, h, got_ch, px = L.png_pixels(encode(rows, ch, [0, 1, 2, 3, 4]))
            self.assertEqual((w, h, got_ch), (4, 5, ch))
            self.assertEqual(px, bytes(v for r in rows for v in r))

    def test_body_mask_skin_only(self):
        # two skin texels (R >= 128) with G 100 and 120, one eye texel (R 0) with G 250: the eye stays out
        png = encode([[200, 100, 30, 255, 120, 30, 0, 250, 250]], 3, [0])
        bm = L.body_mask(png)
        self.assertEqual(bm[0], 1.0)
        self.assertAlmostEqual(bm[1], 100 / 255)  # the lower median of two
        self.assertAlmostEqual(bm[2], 30 / 255)

    def test_median_rgb(self):
        png = encode([[10, 20, 30, 50, 60, 70, 90, 100, 110]], 3, [1])
        self.assertEqual([round(v * 255) for v in L.median_rgb(png)], [50, 60, 70])


class Glb(unittest.TestCase):
    def test_images_by_name(self):
        a, b = b"first-image", b"second"
        gltf = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 20}],
                "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(a)},
                                {"buffer": 0, "byteOffset": 12, "byteLength": len(b)}],
                "images": [{"name": "x_mask", "bufferView": 0, "mimeType": "image/png"},
                           {"bufferView": 1, "mimeType": "image/png"}]}
        js = json.dumps(gltf).encode()
        js += b" " * (-len(js) % 4)
        binary = a + b"\0" + b + b"\0\0"
        data = (struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(binary)) + struct.pack("<I4s", len(js), b"JSON")
                + js + struct.pack("<I4s", len(binary), b"BIN\0") + binary)
        with TemporaryDirectory() as d:
            p = Path(d) / "t.glb"
            p.write_bytes(data)
            self.assertEqual(L.glb_images(p), {"x_mask": a, "image_1": b})

    def test_alive_params_are_the_static_v5_pick(self):
        p = L.alive_params()
        self.assertEqual(p["transmission"], 1.5)
        self.assertEqual(p["specular_level"], 0.18)
        self.assertEqual(p["limbal"], 0.8)


if __name__ == "__main__":
    unittest.main()
