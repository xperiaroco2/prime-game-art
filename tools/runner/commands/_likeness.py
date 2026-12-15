"""The likeness gate's rules (prime-game#1799, docs/likeness.md), plain logic with no Godot, Blender or network: the
settings, the sheets' layout, the critics' prompt and answers, the verdict, the per-piece history with its route
rule, and the verdict block an art PR carries for the merge gate."""

from __future__ import annotations

import hashlib
import json
import random
import re
import struct
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import common
from . import _frames
from . import _likeness_img as im

SKIN = "_static_skin"  # the head surface the game dresses in its look (the package's alien_dress.gd)

CONFIG = Path(__file__).resolve().parents[2] / "likeness.toml"
VERSION = 1
BLOCK_RE = re.compile(r"<!--\s*likeness-verdict\s+(\{.*?\})\s*-->", re.S)
# An art PR that is no player-facing piece says so in its body, with the reason in brackets.
EXEMPT_RE = re.compile(r"(?im)^\s*Likeness:\s*not a player-facing piece\s*\((?P<why>[^)]*)\)")
SEVERITIES = ("blocker", "visible", "minor")
LOOK_OFF = ("ssao", "soft_shadows", "shadows", "msaa")  # frames --look-off
PAPER = (246, 246, 246)
INK = (30, 30, 34)
REF_INK = (40, 90, 160)
BUILD_INK = (170, 60, 40)


# ---------------------------------------------------------------- settings


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    cfg = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    problems = []
    if not 1 <= int(cfg.get("threshold", 0)) <= 10:
        problems.append("threshold is a score from 1 to 10")
    if not 1 <= int(cfg.get("decoy_max", 0)) < int(cfg.get("threshold", 0)):
        problems.append("decoy_max is at least 1 and under the threshold")
    d = cfg.get("decoy", {})
    try:
        if not (0.2 <= float(d["keep"]) <= 0.7 and 90 <= float(d["hue_turn_deg"]) <= 270
                and 0 < float(d["grey_below"]) < 1 and 0 <= float(d["grey_hue_deg"]) < 360
                and 0.3 <= float(d["grey_sat"]) <= 1 and 0.5 <= float(d["min_unlike"]) < 1):
            problems.append("[decoy]: keep 0.2 to 0.7, hue_turn_deg 90 to 270, grey_below 0 to 1, grey_hue_deg 0 to 360, "
                            "grey_sat 0.3 to 1, min_unlike 0.5 to 1")
    except (KeyError, TypeError, ValueError) as e:
        problems.append(f"[decoy] needs keep, hue_turn_deg, grey_below, grey_hue_deg, grey_sat, min_unlike: {e}")
    if not 2 <= int(cfg.get("critics", 0)) <= 3:
        problems.append("critics is 2 or 3 (the critic protocol, rule 4)")
    if int(cfg.get("max_fails", 0)) < 1:
        problems.append("max_fails is at least 1")
    if not cfg.get("routes"):
        problems.append("no [[routes]]")
    for key in ("window", "look", "clip", "views"):
        if key not in cfg.get("render", {}):
            problems.append(f"[render] has no {key}")
    for key in ("figure_h", "long_side_max", "tolerance"):
        if key not in cfg.get("sheet", {}):
            problems.append(f"[sheet] has no {key}")
    try:
        _frames.parse_look_env(look_env(cfg))
    except (ValueError, TypeError) as e:
        problems.append(f"[render.env]: {e}")
    if cfg.get("render", {}).get("dress", "auto") not in ("auto", "off"):
        problems.append("[render] dress is auto or off")
    off = [p.strip() for p in str(cfg.get("render", {}).get("look_off", "")).split(",") if p.strip()]
    bad = [p for p in off if p not in LOOK_OFF]
    if bad:
        problems.append(f"[render] look_off takes {', '.join(LOOK_OFF)}; unknown: {', '.join(bad)}")
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    return cfg


def glb_materials(glb: Path) -> list[str]:
    """The material names in a binary glTF's JSON chunk."""
    with glb.open("rb") as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b"glTF":
            raise ValueError(f"{glb.name} is no binary glTF")
        size, kind = struct.unpack("<II", head[12:20])
        if kind != 0x4E4F534A:  # "JSON"
            raise ValueError(f"{glb.name}: its first chunk is not JSON")
        doc = json.loads(f.read(size))
    return [str(m.get("name", "")) for m in doc.get("materials", [])]


def game_look(glb: Path, root: Path | None = None) -> Path | None:
    """The package look the game dresses this build in: for a `<id>_static_skin` material (the alien's head),
    assets/character/alien_<id>/export/look/alien_<id>_look.json; None for a build with no such surface. A head
    surface whose look file is missing raises ValueError: the build cannot be shown as the game shows it."""
    ids = sorted({name[:-len(SKIN)] for name in glb_materials(glb) if name.endswith(SKIN)})
    if not ids:
        return None
    if len(ids) > 1:
        raise ValueError(f"{glb.name} has the heads of {', '.join(ids)}: one look per build")
    look = (root or common.ROOT) / "assets" / "character" / f"alien_{ids[0]}" / "export" / "look" / \
        f"alien_{ids[0]}_look.json"
    if not look.is_file():
        raise ValueError(f"{glb.name}'s head {ids[0]}{SKIN} has no game look {look.as_posix()}")
    return look


def look_env(cfg: dict[str, Any]) -> str:
    """[render.env] as frames' --look-env 'key=value,...'."""
    return ",".join(f"{k}={float(v):g}" for k, v in sorted(cfg.get("render", {}).get("env", {}).items()))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_boxes(text: str) -> list[tuple[int, int, int, int]]:
    """'x,y,w,h;...' -> [(x0, y0, x1, y1)] (the concept's figure per view, when the automatic split cannot find it)."""
    boxes = []
    for part in (p.strip() for p in text.split(";") if p.strip()):
        vals = [int(v) for v in part.split(",")]
        if len(vals) != 4 or vals[2] <= 0 or vals[3] <= 0:
            raise ValueError(f"not x,y,w,h: {part!r}")
        x, y, w, h = vals
        boxes.append((x, y, x + w, y + h))
    return boxes


def strips(width: int, height: int, n: int) -> list[tuple[int, int, int, int]]:
    """The concept cut into n equal vertical strips, one per view, left to right (a concept sheet's figures stand side
    by side in the views' order)."""
    return [(width * k // n, 0, width * (k + 1) // n, height) for k in range(n)]


# ---------------------------------------------------------------- sheets


Figure = tuple[im.Img, tuple[int, int, int, int], tuple[int, int, int, int]]  # (image, figure box, its view's region)


def panel(fig: Figure, height: int, width: int, pad: int) -> im.Img:
    """The figure scaled to `height` px on a panel of width x (height + 2 pad), cut from its own image around it (its
    own background, no seam), never past its view's region (a concept's neighbour figure stays out); what the image
    lacks is its background colour."""
    src, (x0, y0, x1, y1), (rx0, ry0, rx1, ry1) = fig
    s = height / (y1 - y0)
    cx = (x0 + x1) / 2
    want = (round(cx - width / 2 / s), round(y0 - pad / s), round(cx + width / 2 / s), round(y1 + pad / s))
    got = (max(want[0], rx0, 0), max(want[1], ry0, 0), min(want[2], rx1, src.w), min(want[3], ry1, src.h))
    out = im.Img.blank(width, height + 2 * pad, im.background(src))
    part = im.crop(src, got)
    im.paste(out, im.scale(part, max(1, round(part.w * s)), max(1, round(part.h * s))),
             round((got[0] - want[0]) * s), round((got[1] - want[1]) * s))
    return out


def pair_sheet(reference: Figure, build: Figure, view: str, cfg: dict[str, Any]) -> im.Img:
    """One view: the concept's figure left, labelled REFERENCE, the build's right, labelled BUILD, both figures the
    same height (one scale) on their own backgrounds, the view named under the labels; scaled down as a whole when it
    is over the long-side limit."""
    fh = int(cfg["sheet"]["figure_h"])
    pad, band, size, gap = 24, 84, 4, 8
    widths = [round((f[1][2] - f[1][0]) * fh / (f[1][3] - f[1][1])) for f in (reference, build)]
    col = max(*widths, im.text_width("REFERENCE", size)) + 2 * pad
    sheet = im.Img.blank(2 * col + 3 * gap, band + fh + 2 * pad + gap, PAPER)
    for k, (fig, label, ink) in enumerate(((reference, "REFERENCE", REF_INK), (build, "BUILD", BUILD_INK))):
        x0 = gap + k * (col + gap)
        im.paste(sheet, panel(fig, fh, col, pad), x0, band)
        im.text(sheet, x0 + (col - im.text_width(label, size)) // 2, 12, label, size, ink)
    words = f"VIEW: {view}"
    im.text(sheet, (sheet.w - im.text_width(words, 2)) // 2, 56, words, 2, INK)
    return shrink(sheet, int(cfg["sheet"]["long_side_max"]))


def shrink(img: im.Img, long_side: int) -> im.Img:
    side = max(img.w, img.h)
    if side <= long_side:
        return img
    return im.scale(img, round(img.w * long_side / side), round(img.h * long_side / side))


def row_sheet(pairs: list[im.Img], title: str) -> im.Img:
    """The engineer's and the PR's sheet: every view's pair side by side under a title band."""
    band, gap = 56, 12
    h = max(p.h for p in pairs)
    sheet = im.Img.blank(sum(p.w for p in pairs) + gap * (len(pairs) + 1), band + h + gap, PAPER)
    im.text(sheet, gap, 16, title, 3, INK)
    x = gap
    for p in pairs:
        im.paste(sheet, p, x, band)
        x += p.w + gap
    return sheet


# ---------------------------------------------------------------- the critics


def neutral_names(kinds: list[str], seed: str) -> dict[str, str]:
    """{i01.png: kind, ...}: the critic's files in an order shuffled by seed (the build's hash: the same build gives
    the same order, a new build a new one)."""
    order = list(kinds)
    random.Random(seed).shuffle(order)
    return {f"i{k + 1:02d}.png": kind for k, kind in enumerate(order)}


def prompt(description: str, folder: str, files: list[str], fixed: list[str] | tuple[str, ...] = ()) -> str:
    """The critic's prompt: the critic protocol's open question in an art lead's role (prime-game
    docs/critic/README.md), asked as a likeness question against the reference; never the build's notes, its history
    or a known defect. fixed: the parts that are approved and that this build cannot change (an approved head, a body's
    proportions, the pose): named so the critics score only the rest. The critic answers in JSON."""
    listed = ", ".join(files)
    named = "; ".join(f.strip() for f in fixed if f.strip())
    fixed_text = (f"""

These parts are approved and fixed: {named}. This build cannot change them. Do not score them and list no difference
about them; judge and score only the rest of the build against the reference.""" if named else "")
    return f"""You are the art lead of a polished stylised game: a first-person 3D social deduction game, stylized
low-poly. Players will see what these images show. Read only; edit nothing. Open only the image files listed below;
read no other file or doc.

The images: {folder}, files {listed}. Each image shows {description}. In each image the picture on the left,
labelled "reference", is the approved concept: the target. The picture on the right, labelled "build", is the 3D
build that is meant to be that concept made real, shown at the same scale and from the same angle.{fixed_text}

For each image, judge how far the build looks like the reference, part by part, as a player would see it: the
overall silhouette and proportions; the shape of every part (each garment piece, hem, band, plate, pad, ring, boot,
glove); the colour zones and where they meet; every detail the reference shows (ribs, seams, insets, glowing parts,
buckles); what reads as designed and what reads as removed, simplified, bloated or bolted on. Then anything on the
build that looks broken or unfinished (joins, gaps, things poking through, shading). Be strict: say what differs
even when it is small. Never round a score up.

The likeness score, 1 to 10:
- 10: the build is the reference made 3D; every part, zone and detail matches.
- 8: the same design; only small differences a player would not notice at a glance.
- 6: the same idea, but some parts read clearly differently or a visible detail is missing.
- 4: the main shapes differ; it reads as a simpler or different design.
- 1 to 2: a raw simplification or a different thing altogether.

"pass" means you would sign the build off as the reference built; otherwise "fail".

Look at every image; no command runs longer than 170 s. Answer with one JSON object and nothing else:
{{"images": [{{"file": "i01.png", "score": 6, "verdict": "fail",
  "differences": [{{"where": "the region and the view", "reference": "what the reference has there",
                    "build": "what the build has instead", "severity": "blocker | visible | minor"}}],
  "clean": ["a region that matches, with the reason"]}}]}}
One entry per image file, in file order. A difference names one region; list every one you see."""


def parse_answer(text: str, files: list[str]) -> dict[str, dict[str, Any]]:
    """A critic's answer -> {file: {score, verdict, differences}}; the JSON may sit in a code fence or after words.
    Raises ValueError for an answer that misses a file, scores outside 1-10 or lacks its fields."""
    data = None
    decoder = json.JSONDecoder()
    at = text.find("{")
    while at >= 0:
        try:
            found, _ = decoder.raw_decode(text, at)
        except ValueError:
            found = None
        if isinstance(found, dict) and "images" in found:
            data = found
            break
        at = text.find("{", at + 1)
    if data is None:
        raise ValueError('no JSON object with "images" in the answer')
    out: dict[str, dict[str, Any]] = {}
    for entry in data.get("images") or []:
        name = str(entry.get("file", ""))
        if name in out:
            raise ValueError(f"two answers for {name}")
        score = entry.get("score")
        verdict = str(entry.get("verdict", "")).lower()
        if name not in files:
            raise ValueError(f"an answer for {name!r}, which the critic was not given")
        if not isinstance(score, (int, float)) or not 1 <= score <= 10:
            raise ValueError(f"{name}: score {score!r} is not 1 to 10")
        if verdict not in ("pass", "fail"):
            raise ValueError(f"{name}: verdict {verdict!r} is not pass or fail")
        diffs = []
        for d in entry.get("differences", []) or []:
            sev = str(d.get("severity", "")).lower().strip()
            if sev not in SEVERITIES:
                sev = "visible"
            diffs.append({"where": str(d.get("where", "")).strip(), "reference": str(d.get("reference", "")).strip(),
                          "build": str(d.get("build", "")).strip(), "severity": sev})
        out[name] = {"score": float(score), "verdict": verdict, "differences": diffs}
    missing = [f for f in files if f not in out]
    if missing:
        raise ValueError(f"no answer for {', '.join(missing)}")
    return out


def judge(answers: dict[str, dict[str, dict[str, Any]]], key: dict[str, str], cfg: dict[str, Any]) -> dict[str, Any]:
    """The round's verdict from every critic's parsed answer. key maps each file to its view or "decoy".
    - no-verdict: fewer critics than the settings ask, or a critic scored the decoy over decoy_max (too lenient);
    - pass: every critic passed every view and the lowest score is at the threshold or above;
    - fail: otherwise. The score is the lowest any critic gave any view."""
    need, threshold, decoy_max = int(cfg["critics"]), int(cfg["threshold"]), int(cfg["decoy_max"])
    per, diffs, lenient = [], [], []
    for critic, ans in sorted(answers.items()):
        views = {f: a for f, a in ans.items() if key[f] != "decoy"}
        decoys = [a["score"] for f, a in ans.items() if key[f] == "decoy"]
        decoy = max(decoys) if decoys else None
        if decoy is None or decoy > decoy_max:
            lenient.append(critic)
        low = min(a["score"] for a in views.values())
        per.append({"critic": critic, "score": low, "decoy_score": decoy,
                    "passed": all(a["verdict"] == "pass" for a in views.values()),
                    "views": {key[f]: a["score"] for f, a in sorted(views.items())}})
        for f, a in sorted(views.items()):
            diffs += [{"view": key[f], "critic": critic, **d} for d in a["differences"]]
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    diffs.sort(key=lambda d: (rank[d["severity"]], d["view"], d["critic"]))
    score = min(p["score"] for p in per) if per else 0.0
    reasons = []
    if len(per) < need:
        reasons.append(f"{len(per)} critic answer{'s' if len(per) != 1 else ''}, the settings ask for {need}")
    for critic in lenient:
        got = next(p["decoy_score"] for p in per if p["critic"] == critic)
        if got is None:
            reasons.append(f"critic {critic} did not score the decoy: its scores do not count; run the round again")
            continue
        reasons.append(f"critic {critic} scored the decoy {got:g} (at most {decoy_max} counts): too lenient, its "
                       "scores do not count; change the images or the prompt and run the round again")
    if reasons:
        status = "no-verdict"
    elif score >= threshold and all(p["passed"] for p in per):
        status = "pass"
    else:
        status = "fail"
    return {"status": status, "score": score, "threshold": threshold, "decoy_max": decoy_max, "critics": per,
            "differences": diffs, "reasons": reasons}


# ---------------------------------------------------------------- history and routes


def load_history(path: Path) -> dict[str, Any]:
    """The piece's history; a round recorded before its build's hash went into the history gets it from its
    verdict.json."""
    if not path.is_file():
        return {"rounds": [], "routes": []}
    history = json.loads(path.read_text(encoding="utf-8"))
    for r in history.get("rounds", []):
        if r.get("build_sha256") or not r.get("dir"):
            continue
        try:
            verdict = json.loads((Path(r["dir"]) / "verdict.json").read_text(encoding="utf-8"))
            r["build_sha256"] = verdict["build"]["sha256"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return history


def fails_on_route(history: dict[str, Any]) -> int:
    """The builds that failed on the current route (a no-verdict round counts for nothing; one build judged again
    counts once). Each round carries the number of route changes before it (`route_index`, render writes it), so a
    round made in the same second as its route change still counts on the new route."""
    current = len(history.get("routes") or [])
    return len({r.get("build_sha256") or f"round {i}" for i, r in enumerate(history.get("rounds", []))
                if r.get("status") == "fail" and int(r.get("route_index", 0)) == current})


def route_stop(piece: str, history: dict[str, Any], cfg: dict[str, Any]) -> str:
    """The message that stops the loop after max_fails failures on one route ("" when the loop may go on)."""
    fails = fails_on_route(history)
    if fails < int(cfg["max_fails"]):
        return ""
    options = "\n".join(f"  - {r['id']}: {r['text']}" for r in cfg["routes"])
    return (f"likeness: {piece} failed the likeness gate with {fails} builds on its current route; the loop stops "
            "here (two failed steps on one defect change the route). Ask the director for a route change, with the "
            f"sheets and the differences, choosing one of:\n{options}\nThen run `likeness render ... --route <id> "
            "--route-ref <the director's or the engineer's answer, a link>`.")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- the verdict block and the PR check


def comment(verdict: dict[str, Any], page: str = "") -> str:
    """The comment that carries a verdict to an issue or a PR: a readable summary and the machine block the merge
    gate reads (BLOCK_RE)."""
    mark = {"pass": "PASS", "fail": "FAIL", "no-verdict": "NO VERDICT"}[verdict["status"]]
    head = (verdict.get("head") or "no commit given")[:12]

    def decoy(p: dict[str, Any]) -> str:
        return "-" if p["decoy_score"] is None else format(p["decoy_score"], "g")

    lines = [f"## Likeness gate: {mark} ({verdict['score']:g}/10, pass at {verdict['threshold']})", "",
             f"- Piece: `{verdict['piece']}`; build `{Path(verdict['build']['path']).name}` "
             f"(sha256 `{verdict['build']['sha256'][:12]}`), made at `{head}`",
             f"- Concept: `{verdict['concept']['path']}`",
             f"- Sheet: `{verdict['sheet']['path']}`" + (f"; page: {page}" if page else ""),
             *([f"- Fixed, not scored: {'; '.join(verdict['fixed'])}"] if verdict.get("fixed") else []),
             "- Critics: " + "; ".join(f"{p['critic']} {p['score']:g} (decoy {decoy(p)})" for p in verdict["critics"])]
    lines += [f"- {r}" for r in verdict.get("reasons", [])]
    if verdict.get("stop"):
        lines += ["", "**The loop stops: a route change is needed.**", "", "```text", verdict["stop"], "```"]
    if verdict["differences"]:
        lines += ["", "| View | Severity | Where | The concept has | The build has |", "|---|---|---|---|---|"]
        for d in verdict["differences"]:
            cells = [d["view"], d["severity"], d["where"], d["reference"], d["build"]]
            lines.append("| " + " | ".join(c.replace("|", "/").replace("\n", " ") for c in cells) + " |")
    block = {"v": VERSION, "piece": verdict["piece"], "status": verdict["status"], "score": verdict["score"],
             "threshold": verdict["threshold"], "head": verdict.get("head", ""),
             "build_sha256": verdict["build"]["sha256"], "sheet_sha256": verdict["sheet"]["sha256"]}
    lines += ["", f"<!-- likeness-verdict {json.dumps(block, separators=(',', ':'))} -->"]
    return "\n".join(lines) + "\n"


def blocks(text: str) -> list[dict[str, Any]]:
    out = []
    for m in BLOCK_RE.finditer(text or ""):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("v") == VERSION:
            out.append(data)
    return out


def exemption(body: str) -> str:
    """The reason in the body's `Likeness: not a player-facing piece (<why>)` line; "" when there is none, it is blank
    or it is still the placeholder. The game repo's merge gate reads it the same way."""
    for m in EXEMPT_RE.finditer(body or ""):
        why = m.group("why").strip()
        if why and why != "<why>":
            return why
    return ""


def pr_check(head: str, body: str, comments: list[str]) -> tuple[bool, str]:
    """Whether an art PR may leave draft and merge: its body says it is no player-facing piece (EXEMPT_RE, with the
    reason) and no verdict was ever posted on it, or its newest likeness verdict for its current head passed.
    comments in posting order."""
    found = [b for c in comments for b in blocks(c)]
    why = exemption(body)
    if why and found:
        return False, (f"its body says it is not a player-facing piece ({why}), but its comments carry a likeness "
                       "verdict: a piece that went through the critics merges on a pass for its head")
    if why:
        return True, f"not a player-facing piece ({why}): no likeness verdict needed"
    if not found:
        return False, ("no likeness verdict: run `likeness render` and `likeness record --comment pr:<n>` on its "
                       "build, or say in the body `Likeness: not a player-facing piece (<why>)`")
    mine = [b for b in found if b.get("head") == head]
    if not mine:
        return False, (f"no likeness verdict for its head {head[:10]} (the newest is for "
                       f"{str(found[-1].get('head') or 'no commit')[:10]}): run the gate on the current head's build")
    last = mine[-1]
    if last.get("status") != "pass":
        return False, (f"its newest likeness verdict for {head[:10]} is {last.get('status')} "
                       f"({last.get('score')}/10, pass at {last.get('threshold')})")
    return True, f"likeness passed for {head[:10]} ({last.get('score')}/10, pass at {last.get('threshold')})"
