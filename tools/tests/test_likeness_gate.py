"""The likeness gate (prime-game#1799, docs/likeness.md): its images (PNG in and out, the figure's box, scaling, the
decoy, labels), its settings, the critics' answers, the verdict, the route stop and the PR check, all without Godot,
Blender or the network."""

import argparse
import json
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from runner import common
from runner.commands import _frames
from runner.commands import _likeness as lk
from runner.commands import _likeness_img as im
from runner.commands import likeness

GREY = (192, 192, 192)


def figure(w: int = 40, h: int = 60) -> im.Img:
    """A red 10x30 block with a dark 10x4 band on a grey ground: a stand-in figure."""
    img = im.Img.blank(w, h, GREY)
    im.fill_rect(img, (15, 20, 25, 50), (200, 40, 40))
    im.fill_rect(img, (15, 30, 25, 34), (40, 40, 40))
    return img


def glb(path: Path, materials: list[str]) -> Path:
    """A binary glTF with only a JSON chunk naming materials: enough for the game look's lookup."""
    doc = json.dumps({"asset": {"version": "2.0"}, "materials": [{"name": m} for m in materials]}).encode()
    doc += b" " * (-len(doc) % 4)
    path.write_bytes(b"glTF" + struct.pack("<II", 2, 20 + len(doc)) + struct.pack("<II", len(doc), 0x4E4F534A) + doc)
    return path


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


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png(colour: int, width: int, rows: list[bytes], extra: tuple[tuple[bytes, bytes], ...] = ()) -> bytes:
    """An 8-bit PNG of colour type colour (0 grey, 2 RGB, 3 palette, 4 grey+alpha, 6 RGBA), rows unfiltered."""
    raw = b"".join(b"\x00" + r for r in rows)
    head = struct.pack(">IIBBBBB", width, len(rows), 8, colour, 0, 0, 0)
    return (im.SIGNATURE + _chunk(b"IHDR", head) + b"".join(_chunk(k, b) for k, b in extra)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


def raw_answer(front: float, tq: float, decoy: float, verdict: str = "fail") -> str:
    files = {"i01.png": tq, "i02.png": decoy, "i03.png": front}
    return json.dumps({"images": [{"file": f, "score": s, "verdict": verdict if f != "i02.png" else "fail",
                                   "differences": []} for f, s in files.items()]})


CFG = {"threshold": 8, "decoy_max": 4, "critics": 2, "critic_model": "opus", "max_fails": 2,
       "render": {"window": "960x1200", "look": "high", "clip": "Idle", "time": 0.0, "views": "front@0,0.86,0/1.85/0"},
       "sheet": {"figure_h": 90, "long_side_max": 1568, "tolerance": 28},
       "routes": [{"id": "method", "text": "another method"}, {"id": "base", "text": "a base model"},
                  {"id": "image-to-3d", "text": "image-to-3D (costs money)"}]}
KEY = {"i01.png": "three-quarter", "i02.png": "decoy", "i03.png": "front"}
CFG["decoy"] = {"keep": 0.45, "hue_turn_deg": 180, "grey_below": 0.15, "grey_hue_deg": 120, "grey_sat": 0.6,
                "min_unlike": 0.8}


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

    def test_the_silhouette_keeps_the_outline_and_loses_the_detail(self) -> None:
        flat = im.silhouette(figure())
        self.assertEqual(im.figure_box(flat), (15, 20, 25, 50))
        self.assertEqual(flat.get(20, 25), flat.get(20, 32))  # the band is gone
        self.assertEqual(flat.get(2, 2), GREY)

    def test_the_decoy_differs_from_the_build(self) -> None:
        # the lower part gone, the red turned cyan, the dark band coloured: unlike the build however good it is
        d = lk.load_config()["decoy"]
        build = figure()
        broken = im.decoy(build, d["keep"], d["hue_turn_deg"], d["grey_below"], d["grey_hue_deg"], d["grey_sat"])
        self.assertEqual(im.figure_box(broken), (15, 20, 25, 20 + round(d["keep"] * 30)))
        self.assertEqual(broken.get(20, 40), GREY)  # the legs are background
        r, g, b = broken.get(20, 22)
        self.assertTrue(r < 80 and g > 150 and b > 150, (r, g, b))  # red turned cyan
        r, g, b = broken.get(20, 31)
        self.assertTrue(g > r + 10 and g > b + 10, (r, g, b))  # the grey band coloured green
        self.assertGreaterEqual(im.unlike(build, broken), d["min_unlike"])
        self.assertEqual(im.unlike(build, build), 0.0)

    def test_a_build_the_decoy_cannot_change_is_refused(self) -> None:
        black = im.Img.blank(40, 60, GREY)
        im.fill_rect(black, (15, 20, 25, 50), (4, 4, 4))
        refs = [(figure(), im.figure_box(figure()), (0, 0, 40, 60))]
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(common.Failure) as e:
            likeness.sheets(Path(tmp) / "out", refs, {"front": im.write_png(Path(tmp) / "black.png", black)},
                            "suit", CFG)
        self.assertIn("the decoy keeps too much", str(e.exception))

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

    def test_the_render_has_no_cast_shadows(self) -> None:
        # The key light's shadows put a hand's shadow across a thigh, scored as the build's (art#446).
        self.assertEqual(lk.load_config()["render"]["look_off"], "shadows")

    def test_the_render_has_the_games_tone_and_glow(self) -> None:
        # prime-game's lobby_env.tres: AgX at 1.15, glow 0.5 above 1.2 (art#446).
        env = _frames.parse_look_env(lk.look_env(lk.load_config()))
        self.assertEqual(env, {"glow_hdr_luminance_cap": 6.0, "glow_hdr_scale": 1.5, "glow_hdr_threshold": 1.2,
                               "glow_intensity": 0.5, "tonemap_exposure": 1.15})

    def test_the_render_dresses_the_build_in_its_game_look(self) -> None:
        # the game's character_rig puts the package's look (alien_static.gdshader) on every alien; the GLB's own head
        # material under the HDRI is not what players see (art#445's head, prime-game#1799)
        self.assertEqual(lk.load_config()["render"]["dress"], "auto")
        look = Path("assets/character/alien_chameleon/export/look/alien_chameleon_look.json")
        argv = likeness.frames_argv(Path("suit.glb"), Path("out"), lk.load_config(), "front@0,1,0/2/0", "Idle", 0.0,
                                    "high", "shadows", look)
        self.assertEqual(argv[argv.index("--dress") + 1], str(look))
        self.assertNotIn("--dress", likeness.frames_argv(Path("mug.glb"), Path("out"), lk.load_config(),
                                                         "front@0,1,0/2/0", "Idle", 0.0, "high", "", None))

    def test_the_game_look_is_found_by_the_head_material(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            look = root / "assets/character/alien_chameleon/export/look/alien_chameleon_look.json"
            look.parent.mkdir(parents=True)
            look.write_text("{}", encoding="utf-8")
            suit = glb(root / "suit.glb", ["chameleon_static_skin", "chameleon_body_skin", "suit_tint"])
            self.assertEqual(lk.game_look(suit, root), look)
            self.assertIsNone(lk.game_look(glb(root / "mug.glb", ["mug_glass"]), root))
            with self.assertRaises(ValueError) as e:
                lk.game_look(glb(root / "x.glb", ["axolotl_static_skin"]), root)
            self.assertIn("has no game look", str(e.exception))
            with self.assertRaises(ValueError):
                lk.game_look(glb(root / "two.glb", ["chameleon_static_skin", "axolotl_static_skin"]), root)

    def test_the_dress_spec_carries_the_shipped_look_with_absolute_masks(self) -> None:
        # the shipped look file, the one the game reads (text, so it is on CI)
        path = Path(lk.common.ROOT / "assets/character/alien_chameleon/export/look/alien_chameleon_look.json")
        spec = _frames.dress_spec(path)
        self.assertTrue(Path(spec["mask"]).is_absolute())
        self.assertEqual(Path(spec["mask"]).name, "alien_chameleon_mask.png")
        self.assertIn("params", spec)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "x_look.json"
            bad.write_text('{"mask": "none.png"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                _frames.dress_spec(bad)

    def test_look_env_is_checked(self) -> None:
        self.assertEqual(_frames.parse_look_env("tonemap_exposure=1,glow_intensity=0"),
                         {"tonemap_exposure": 1.0, "glow_intensity": 0.0})
        for bad in ("fog_density=1", "glow_intensity", "glow_intensity=-1", "glow_intensity=x"):
            with self.subTest(bad), self.assertRaises(ValueError):
                _frames.parse_look_env(bad)

    def test_an_unknown_look_off_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "likeness.toml"
            text = lk.CONFIG.read_text(encoding="utf-8").replace('look_off = "shadows"', 'look_off = "shadows,fog"')
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError) as e:
                lk.load_config(path)
        self.assertIn("unknown: fog", str(e.exception))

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

    def test_fixed_parts_are_named_in_the_prompt_and_the_comment(self) -> None:
        text = lk.prompt("a suit", "C:/r/critic", ["i01.png"], ["the approved head", " ", "the Idle pose"])
        self.assertIn("These parts are approved and fixed: the approved head; the Idle pose.", text)
        self.assertIn("Do not score them", text)
        self.assertNotIn("approved and fixed", lk.prompt("a suit", "C:/r/critic", ["i01.png"]))
        verdict = {**PrCheckTest().verdict("fail", "a" * 40), "fixed": ["the approved head"]}
        self.assertIn("- Fixed, not scored: the approved head", lk.comment(verdict))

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


class AlphaTest(unittest.TestCase):
    """Godot's closeups and generated concepts often carry alpha: every kind is composited over white."""

    def read(self, data: bytes) -> list[tuple[int, int, int]]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.png"
            path.write_bytes(data)
            img = im.read_png(path)
        return [tuple(img.px[i:i + 3]) for i in range(0, len(img.px), 3)]

    def test_rgba(self) -> None:
        row = bytes([200, 0, 0, 255, 0, 0, 0, 0, 100, 100, 100, 128])
        self.assertEqual(self.read(png(6, 3, [row])), [(200, 0, 0), (255, 255, 255), (177, 177, 177)])

    def test_grey_with_alpha(self) -> None:
        self.assertEqual(self.read(png(4, 2, [bytes([50, 255, 50, 0])])), [(50, 50, 50), (255, 255, 255)])

    def test_palette_with_and_without_trns(self) -> None:
        plte = (b"PLTE", bytes([10, 20, 30, 0, 0, 0]))
        self.assertEqual(self.read(png(3, 2, [bytes([0, 1])], (plte,))), [(10, 20, 30), (0, 0, 0)])
        trns = (b"tRNS", bytes([255, 0]))
        self.assertEqual(self.read(png(3, 2, [bytes([0, 1])], (plte, trns))), [(10, 20, 30), (255, 255, 255)])

    def test_grey_and_rgb_with_a_transparent_colour(self) -> None:
        self.assertEqual(self.read(png(0, 2, [bytes([0, 90])], ((b"tRNS", bytes([0, 0])),))),
                         [(255, 255, 255), (90, 90, 90)])
        key = (b"tRNS", bytes([0, 1, 0, 2, 0, 3]))
        self.assertEqual(self.read(png(2, 2, [bytes([1, 2, 3, 4, 5, 6])], (key,))), [(255, 255, 255), (4, 5, 6)])


class AnswerAndBlockTest(unittest.TestCase):
    def test_braces_in_the_prose_and_a_twice_answered_file(self) -> None:
        good = raw_answer(5, 5, 2)
        self.assertEqual(len(lk.parse_answer("The {hem} differs.\n" + good + "\nAll {done}.", sorted(KEY))), 3)
        twice = json.loads(good)
        twice["images"].append(dict(twice["images"][0]))
        with self.assertRaises(ValueError) as e:
            lk.parse_answer(json.dumps(twice), sorted(KEY))
        self.assertIn("two answers for i01.png", str(e.exception))

    def test_a_missing_decoy_score_is_named(self) -> None:
        ans = lk.parse_answer(raw_answer(9, 9, 2, "pass"), sorted(KEY))
        no_decoy = {f: a for f, a in ans.items() if f != "i02.png"}
        verdict = lk.judge({"a": no_decoy, "b": ans}, KEY, CFG)
        self.assertEqual(verdict["status"], "no-verdict")
        self.assertIn("critic a did not score the decoy", verdict["reasons"][0])

    def test_blocks_skip_broken_and_other_versions(self) -> None:
        text = ('<!-- likeness-verdict {not json} -->\n<!-- likeness-verdict {"v": 2, "status": "pass"} -->\n'
                '<!-- likeness-verdict {"v": 1, "status": "fail"} -->')
        self.assertEqual([b["status"] for b in lk.blocks(text)], ["fail"])


class ExemptionTest(unittest.TestCase):
    HEAD = "a" * 40

    def test_a_placeholder_or_blank_reason_is_no_exemption(self) -> None:
        for body in ("Likeness: not a player-facing piece (<why>)", "Likeness: not a player-facing piece ( )",
                     "see: Likeness: not a player-facing piece (docs)"):
            with self.subTest(body):
                self.assertFalse(lk.pr_check(self.HEAD, body, [])[0])

    def test_a_piece_with_a_verdict_cannot_be_exempted(self) -> None:
        fail = lk.comment(PrCheckTest().verdict("fail", self.HEAD))
        passed, why = lk.pr_check(self.HEAD, "Likeness: not a player-facing piece (docs only)", [fail])
        self.assertFalse(passed)
        self.assertIn("carry a likeness verdict", why)


class RouteOrderTest(unittest.TestCase):
    def test_a_fail_in_the_same_second_as_its_route_change_counts(self) -> None:
        at = "2026-12-10T10:00:00Z"
        h = {"routes": [{"id": "method", "ref": "https://x", "at": at}],
             "rounds": [{"status": "fail", "at": "2026-12-09T10:00:00Z"},
                        {"status": "fail", "at": "2026-12-09T11:00:00Z"},
                        {"status": "fail", "at": at, "route_index": 1}]}
        self.assertEqual(lk.fails_on_route(h), 1)
        h["rounds"].append({"status": "fail", "at": at, "route_index": 1})
        self.assertIn("route change", lk.route_stop("suit", h, CFG))

    def test_one_build_judged_twice_fails_once(self) -> None:
        h = {"routes": [], "rounds": [{"status": "fail", "build_sha256": "b" * 64},
                                      {"status": "fail", "build_sha256": "b" * 64}]}
        self.assertEqual(lk.fails_on_route(h), 1)
        h["rounds"].append({"status": "fail", "build_sha256": "c" * 64})
        self.assertEqual(lk.fails_on_route(h), 2)

    def test_an_older_round_takes_its_builds_hash_from_its_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            r1 = Path(tmp) / "r1"
            r1.mkdir()
            (r1 / "verdict.json").write_text(json.dumps({"build": {"sha256": "b" * 64}}), encoding="utf-8")
            path = Path(tmp) / "history.json"
            path.write_text(json.dumps({"routes": [], "rounds": [{"status": "fail", "dir": r1.as_posix()}]}),
                            encoding="utf-8")
            h = lk.load_history(path)
        self.assertEqual(h["rounds"][0]["build_sha256"], "b" * 64)


def done(stdout: str, rc: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], rc, stdout, "error" if rc else "")


class CommandTest(unittest.TestCase):
    """record, check and the commit's resolution with the raw folder in a temp dir and git or gh stubbed."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        patch = mock.patch.object(common, "raw_dir", return_value=root)
        patch.start()
        self.addCleanup(patch.stop)
        self.home = root / "likeness" / "suit"
        self.round = self.home / "r1"
        (self.round / "answers").mkdir(parents=True)
        at = "2026-12-10T10:00:00Z"
        sha = {"sha256": "b" * 64}
        (self.round / "round.json").write_text(json.dumps({
            "piece": "suit", "made_at": at, "head": "a" * 40, "route": "method", "route_index": 1,
            "concept": {"path": "c.png", **sha}, "build": {"path": "b.glb", **sha}, "sheet": {"path": "s.png", **sha},
        }), encoding="utf-8")
        (self.round / "key.json").write_text(json.dumps(KEY), encoding="utf-8")
        (self.home / "history.json").write_text(json.dumps({
            "routes": [{"id": "method", "ref": "https://x", "at": at}], "rounds": []}), encoding="utf-8")

    def record(self, *comments: str) -> int:
        return likeness.record(argparse.Namespace(dir=self.round, comment=list(comments), page=""), CFG)

    def test_record_refuses_what_it_cannot_do_before_writing(self) -> None:
        with self.assertRaises(common.Failure) as e:
            self.record()
        self.assertIn("no answers", str(e.exception))
        (self.round / "answers" / "a.json").write_text(raw_answer(3, 3, 2), encoding="utf-8")
        with self.assertRaises(common.Failure) as e:
            self.record("pr:x")
        self.assertIn("issue:<n> or pr:<n>", str(e.exception))
        (self.round / "answers" / "a.txt").write_text(raw_answer(3, 3, 2), encoding="utf-8")
        with self.assertRaises(common.Failure) as e:
            self.record()
        self.assertIn("two answers from critic 'a'", str(e.exception))
        self.assertFalse((self.round / "verdict.json").exists())
        self.assertEqual(lk.load_history(self.home / "history.json")["rounds"], [])

    def test_a_fail_counts_on_its_route_and_is_never_rewritten(self) -> None:
        for critic in "ab":
            (self.round / "answers" / f"{critic}.json").write_text(raw_answer(3, 3, 2), encoding="utf-8")
        self.assertEqual(self.record(), likeness.EXIT["fail"])
        history = lk.load_history(self.home / "history.json")
        self.assertEqual(lk.fails_on_route(history), 1)
        self.assertEqual(history["rounds"][0]["dir"], self.round.resolve().as_posix())
        (self.round / "answers" / "b.json").write_text(raw_answer(9, 9, 2, "pass"), encoding="utf-8")
        with self.assertRaises(common.Failure) as e:
            self.record()
        self.assertIn("recorded already", str(e.exception))
        self.assertEqual(json.loads((self.round / "verdict.json").read_text(encoding="utf-8"))["status"], "fail")

    def test_check_reads_comments_by_their_time(self) -> None:
        head = "a" * 40
        ok = {"body": lk.comment(PrCheckTest().verdict("pass", head)), "createdAt": "2026-12-10T10:00:00Z"}
        late = {"body": lk.comment(PrCheckTest().verdict("fail", head)), "createdAt": "2026-12-10T11:00:00Z"}
        for comments, code in (([late, ok], 1), ([ok], 0)):
            answer = json.dumps({"headRefOid": head, "body": "", "comments": comments, "state": "OPEN"})
            with self.subTest(code=code), mock.patch.object(common, "run", return_value=done(answer)):
                self.assertEqual(likeness.check(7), code)
        with mock.patch.object(common, "run", return_value=done("", 1)):
            self.assertEqual(likeness.run(argparse.Namespace(action="check", pr=7)), likeness.TOOL_EXIT)

    def test_the_commit_resolves_to_its_full_sha(self) -> None:
        with mock.patch.object(common, "run", return_value=done("e" * 40 + "\n")):
            self.assertEqual(likeness.resolve_commit("eeeeeee"), "e" * 40)
        for stdout, rc in (("", 1), ("eeee\n", 0)):
            with self.subTest(stdout=stdout), mock.patch.object(common, "run", return_value=done(stdout, rc)):
                with self.assertRaises(common.Failure):
                    likeness.resolve_commit("eeeeeee")
        with self.assertRaises(common.Failure):
            likeness.resolve_commit(" ")

    def test_a_cut_figure_is_refused(self) -> None:
        src = figure()
        refs = [(src, im.figure_box(src), (0, 0, src.w, src.h))]
        whole = im.write_png(self.round / "whole.png", figure())
        files, sheet = likeness.sheets(self.round / "out", refs, {"front": whole}, "suit", CFG)
        self.assertTrue(sheet.is_file() and files["decoy"].is_file())
        cut = figure()
        im.fill_rect(cut, (15, 20, 25, cut.h), (200, 40, 40))
        with self.assertRaises(common.Failure) as e:
            likeness.sheets(self.round / "out2", refs, {"front": im.write_png(self.round / "cut.png", cut)}, "suit",
                            CFG)
        self.assertIn("touches the edge", str(e.exception))


if __name__ == "__main__":
    unittest.main()
