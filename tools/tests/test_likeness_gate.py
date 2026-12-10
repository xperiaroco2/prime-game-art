"""The likeness gate (prime-game#1799, docs/likeness.md): its images (PNG in and out, the figure's box, scaling, the
decoy, labels), its settings, the critics' answers, the verdict, the route stop and the PR check, all without Godot,
Blender or the network."""

import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from runner.commands import _frames
from runner.commands import _likeness as lk
from runner.commands import _likeness_img as im

GREY = (192, 192, 192)


def figure(w: int = 40, h: int = 60) -> im.Img:
    """A red 10x30 block with a dark 10x4 band on a grey ground: a stand-in figure."""
    img = im.Img.blank(w, h, GREY)
    im.fill_rect(img, (15, 20, 25, 50), (200, 40, 40))
    im.fill_rect(img, (15, 30, 25, 34), (40, 40, 40))
    return img


def filtered_png(rows: list[bytes], width: int, filt: int, bpp: int = 3) -> bytes:
    """An RGB PNG whose every row uses filter filt (0-4), encoded here by the PNG rules."""
    def paeth(a: int, b: int, c: int) -> int:
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        return a if pa <= pb and pa <= pc else (b if pb <= pc else c)

    raw, prev = b"", bytes(len(rows[0]))
    for row in rows:
        enc = bytearray()
        for i, v in enumerate(row):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            pred = {0: 0, 1: a, 2: b, 3: (a + b) >> 1, 4: paeth(a, b, c)}[filt]
            enc.append((v - pred) & 0xFF)
        raw += bytes([filt]) + bytes(enc)
        prev = row

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    head = struct.pack(">IIBBBBB", width, len(rows), 8, 2, 0, 0, 0)
    return im.SIGNATURE + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


CFG = {"threshold": 8, "decoy_max": 4, "critics": 2, "critic_model": "opus", "max_fails": 2,
       "render": {"window": "960x1200", "look": "high", "clip": "Idle", "time": 0.0, "views": "front@0,0.86,0/1.85/0"},
       "sheet": {"figure_h": 90, "long_side_max": 1568, "tolerance": 28},
       "routes": [{"id": "method", "text": "another method"}, {"id": "base", "text": "a base model"},
                  {"id": "image-to-3d", "text": "image-to-3D (costs money)"}]}
KEY = {"i01.png": "three-quarter", "i02.png": "decoy", "i03.png": "front"}


def answer(front: float, tq: float, decoy: float, verdict: str = "fail") -> dict:
    files = {"i01.png": tq, "i02.png": decoy, "i03.png": front}
    images = [{"file": f, "score": s, "verdict": verdict if f != "i02.png" else "fail",
               "differences": [{"where": "pelvis", "reference": "a short tunic hem", "build": "a wide drum",
                                "severity": "blocker"}] if s < 8 else []} for f, s in files.items()]
    return lk.parse_answer(json.dumps({"images": images}), sorted(KEY))


class ImagesTest(unittest.TestCase):
    def test_every_row_filter_reads_back(self) -> None:
        width = 7
        rows = [bytes((x * 37 + y * 11 + c * 5) % 256 for x in range(width) for c in range(3)) for y in range(5)]
        with tempfile.TemporaryDirectory() as tmp:
            for filt in range(5):
                path = Path(tmp) / f"f{filt}.png"
                path.write_bytes(filtered_png(rows, width, filt))
                img = im.read_png(path)
                self.assertEqual((img.w, img.h), (width, 5))
                self.assertEqual(bytes(img.px), b"".join(rows), f"filter {filt}")

    def test_write_and_read_round_trip(self) -> None:
        img = figure()
        with tempfile.TemporaryDirectory() as tmp:
            back = im.read_png(im.write_png(Path(tmp) / "a.png", img))
        self.assertEqual((back.w, back.h, back.px), (img.w, img.h, img.px))

    def test_the_figure_box_ignores_the_ground_and_a_lone_speck(self) -> None:
        img = figure()
        im.fill_rect(img, (2, 2, 3, 3), (0, 0, 0))  # one dark pixel: noise, not the figure
        self.assertEqual(im.background(img), GREY)
        self.assertEqual(im.figure_box(img), (15, 20, 25, 50))
        self.assertEqual(im.figure_box(img, region=(0, 0, 20, 60)), (15, 20, 20, 50))
        with self.assertRaises(ValueError):
            im.figure_box(im.Img.blank(20, 20, GREY))

    def test_scale_keeps_colours_and_size(self) -> None:
        small = im.scale(im.crop(figure(), (15, 20, 25, 50)), 5, 15)
        self.assertEqual((small.w, small.h), (5, 15))
        self.assertEqual(small.get(2, 1), (200, 40, 40))
        big = im.scale(im.Img.blank(4, 4, (10, 20, 30)), 9, 9)
        self.assertEqual(big.get(8, 8), (10, 20, 30))

    def test_the_decoy_keeps_the_outline_and_loses_the_detail(self) -> None:
        flat = im.silhouette(figure())
        self.assertEqual(im.figure_box(flat), (15, 20, 25, 50))
        self.assertEqual(flat.get(20, 25), flat.get(20, 32))  # the band is gone
        self.assertEqual(flat.get(2, 2), GREY)

    def test_labels_print_in_the_box_they_claim(self) -> None:
        img = im.Img.blank(200, 40, (255, 255, 255))
        im.text(img, 4, 4, "build 1/2", 2, (0, 0, 0))
        box = im.figure_box(img, min_run=1)
        self.assertLessEqual(box[2], 4 + im.text_width("BUILD 1/2", 2))
        self.assertEqual(box[1], 4)


class SettingsTest(unittest.TestCase):
    def test_the_repos_settings_load(self) -> None:
        cfg = lk.load_config()
        self.assertEqual(cfg["threshold"], 8)
        self.assertLess(cfg["decoy_max"], cfg["threshold"])
        self.assertEqual({r["id"] for r in cfg["routes"]}, {"method", "base", "image-to-3d"})
        self.assertEqual(len(_frames.parse_closeups(cfg["render"]["views"])), 2)
        w, h = _frames.parse_window(cfg["render"]["window"])
        self.assertEqual(w * 5, h * 4)  # frames' 4:5, so the close-ups keep their framing

    def test_bad_settings_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "l.toml"
            path.write_text("threshold = 11\ndecoy_max = 4\ncritics = 1\nmax_fails = 2\n", encoding="utf-8")
            with self.assertRaises(ValueError) as e:
                lk.load_config(path)
        self.assertIn("threshold", str(e.exception))
        self.assertIn("critics", str(e.exception))

    def test_window_and_boxes(self) -> None:
        self.assertEqual(_frames.parse_window("960x1200"), (960, 1200))
        for bad in ("960", "10x10", "ax2"):
            with self.assertRaises(ValueError):
                _frames.parse_window(bad)
        self.assertEqual(lk.parse_boxes("1,2,3,4; 5,6,7,8"), [(1, 2, 4, 6), (5, 6, 12, 14)])
        self.assertEqual(lk.strips(1536, 1024, 2), [(0, 0, 768, 1024), (768, 0, 1536, 1024)])


class SheetTest(unittest.TestCase):
    @staticmethod
    def fig(img: im.Img) -> lk.Figure:
        return img, im.figure_box(img), (0, 0, img.w, img.h)

    def test_both_figures_stand_at_one_height(self) -> None:
        small, big = figure(), im.scale(figure(), 120, 180)  # the same figure at two sizes
        sheet = lk.pair_sheet(self.fig(small), self.fig(big), "front", CFG)
        half, top, bottom = sheet.w // 2, 86, sheet.h - 10  # inside the panels, under the label band
        heights = []
        for box in ((10, top, half - 6, bottom), (half + 6, top, sheet.w - 10, bottom)):
            fig = im.figure_box(im.crop(sheet, box))  # each panel on its own figure's ground
            heights.append(fig[3] - fig[1])
        for h in heights:  # within the bilinear edge's 2 px of a 30 px figure scaled threefold
            self.assertAlmostEqual(h, CFG["sheet"]["figure_h"], delta=2)

    def test_a_panel_never_reaches_past_its_views_region(self) -> None:
        img = figure(80, 60)
        im.fill_rect(img, (45, 20, 55, 50), (40, 160, 40))  # a neighbour figure, right of x = 40
        p = lk.panel((img, im.figure_box(img, region=(0, 0, 40, 60)), (0, 0, 40, 60)), 90, 200, 10)
        colours = {p.get(x, y) for x in range(p.w) for y in range(p.h)}
        self.assertNotIn((40, 160, 40), colours)

    def test_a_large_sheet_shrinks_under_the_limit(self) -> None:
        cfg = {**CFG, "sheet": {**CFG["sheet"], "figure_h": 2000, "long_side_max": 1000}}
        sheet = lk.pair_sheet(self.fig(figure()), self.fig(figure()), "front", cfg)
        self.assertLessEqual(max(sheet.w, sheet.h), 1000)

    def test_neutral_names_shuffle_by_build(self) -> None:
        a = lk.neutral_names(["front", "three-quarter", "decoy"], "sha-a")
        self.assertEqual(sorted(a), ["i01.png", "i02.png", "i03.png"])
        self.assertEqual(sorted(a.values()), ["decoy", "front", "three-quarter"])
        self.assertEqual(a, lk.neutral_names(["front", "three-quarter", "decoy"], "sha-a"))

    def test_the_prompt_names_only_the_files_and_the_one_line(self) -> None:
        text = lk.prompt("a suit on an alien", "C:/x/critic", ["i01.png", "i02.png"])
        self.assertIn("i01.png, i02.png", text)
        self.assertIn("a suit on an alien", text)
        self.assertIn('labelled "reference"', text)
        self.assertNotIn("decoy", text)
        self.assertNotIn("drum", text)


class VerdictTest(unittest.TestCase):
    def test_answers_are_checked(self) -> None:
        good = json.dumps({"images": [{"file": f, "score": 5, "verdict": "fail", "differences": []} for f in KEY]})
        self.assertEqual(len(lk.parse_answer("```json\n" + good + "\n```", sorted(KEY))), 3)
        for bad, why in ((good.replace('"score": 5', '"score": 11', 1), "1 to 10"),
                         (json.dumps({"images": []}), "no answer"),
                         (good.replace('"verdict": "fail"', '"verdict": "maybe"', 1), "pass or fail"),
                         ("no json here", "no JSON")):
            with self.assertRaises(ValueError) as e:
                lk.parse_answer(bad, sorted(KEY))
            self.assertIn(why, str(e.exception))

    def test_the_lowest_score_decides(self) -> None:
        v = lk.judge({"a": answer(9, 9, 2, "pass"), "b": answer(9, 7, 3, "pass")}, KEY, CFG)
        self.assertEqual((v["status"], v["score"]), ("fail", 7))
        self.assertEqual(v["differences"][0]["view"], "three-quarter")
        v = lk.judge({"a": answer(9, 8, 2, "pass"), "b": answer(9, 9, 1, "pass")}, KEY, CFG)
        self.assertEqual((v["status"], v["score"]), ("pass", 8))

    def test_a_critics_fail_word_fails_even_at_the_threshold(self) -> None:
        v = lk.judge({"a": answer(9, 8, 2, "fail"), "b": answer(9, 9, 1, "pass")}, KEY, CFG)
        self.assertEqual(v["status"], "fail")

    def test_a_lenient_critic_gives_no_verdict(self) -> None:
        v = lk.judge({"a": answer(9, 9, 7, "pass"), "b": answer(9, 9, 2, "pass")}, KEY, CFG)
        self.assertEqual(v["status"], "no-verdict")
        self.assertIn("decoy 7", v["reasons"][0])

    def test_too_few_critics_give_no_verdict(self) -> None:
        v = lk.judge({"a": answer(9, 9, 2, "pass")}, KEY, CFG)
        self.assertEqual(v["status"], "no-verdict")


class RouteTest(unittest.TestCase):
    def test_two_fails_stop_the_loop_until_a_new_route(self) -> None:
        h = {"rounds": [{"status": "fail", "at": "2026-12-10T10:00:00Z"}], "routes": []}
        self.assertEqual(lk.route_stop("suit", h, CFG), "")
        h["rounds"].append({"status": "no-verdict", "at": "2026-12-10T11:00:00Z"})
        self.assertEqual(lk.route_stop("suit", h, CFG), "")
        h["rounds"].append({"status": "fail", "at": "2026-12-10T12:00:00Z"})
        stop = lk.route_stop("suit", h, CFG)
        self.assertIn("route change", stop)
        self.assertIn("image-to-3d", stop)
        self.assertIn("costs money", stop)
        h["routes"].append({"id": "method", "ref": "https://x", "at": "2026-12-10T13:00:00Z"})
        self.assertEqual(lk.fails_on_route(h), 0)
        self.assertEqual(lk.route_stop("suit", h, CFG), "")


class PrCheckTest(unittest.TestCase):
    HEAD = "a" * 40

    def verdict(self, status: str, head: str) -> dict:
        return {"piece": "suit", "status": status, "score": 9 if status == "pass" else 5, "threshold": 8,
                "head": head, "critics": [], "differences": [], "reasons": [],
                "build": {"path": "C:/r/suit.glb", "sha256": "b" * 64}, "sheet": {"path": "C:/r/sheet.png",
                                                                                  "sha256": "c" * 64},
                "concept": {"path": "C:/r/concept.png", "sha256": "d" * 64}}

    def test_a_pass_for_the_head_lets_it_through(self) -> None:
        body = lk.comment(self.verdict("pass", self.HEAD))
        self.assertEqual(lk.blocks(body)[0]["status"], "pass")
        passed, why = lk.pr_check(self.HEAD, "", ["hello", body])
        self.assertTrue(passed, why)

    def test_a_pass_for_an_older_head_does_not(self) -> None:
        passed, why = lk.pr_check(self.HEAD, "", [lk.comment(self.verdict("pass", "e" * 40))])
        self.assertFalse(passed)
        self.assertIn("no likeness verdict for its head", why)

    def test_the_newest_verdict_for_the_head_wins(self) -> None:
        old, new = lk.comment(self.verdict("pass", self.HEAD)), lk.comment(self.verdict("fail", self.HEAD))
        self.assertFalse(lk.pr_check(self.HEAD, "", [old, new])[0])
        self.assertTrue(lk.pr_check(self.HEAD, "", [new, old])[0])

    def test_no_verdict_and_no_exemption_is_refused(self) -> None:
        passed, why = lk.pr_check(self.HEAD, "Closes #1", [])
        self.assertFalse(passed)
        self.assertIn("not a player-facing piece", why)

    def test_an_exemption_needs_its_reason(self) -> None:
        self.assertTrue(lk.pr_check(self.HEAD, "Likeness: not a player-facing piece (docs only)", [])[0])
        self.assertFalse(lk.pr_check(self.HEAD, "Likeness: not a player-facing piece", [])[0])


if __name__ == "__main__":
    unittest.main()
