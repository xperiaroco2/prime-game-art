"""`part-check`: the gills' and hands' shape check of an alien character against its head's source and body A
(art#415; docs/godot.md, "Part check"). godot-check passed body B with her gills folded together over her head in
Idle, fins at her wrists and her fingers crossing in his curls: it checks bones, clips and sizes, never a part's
shape. This command measures them in headless Blender (`tools/blender/part_check.py`) and judges:

- the gills ride the head rigidly in every clip (no gill vertex moves over GILL_DRIFT_MM in the Head bone's frame);
- the gills' rest shape is the source's (largest nearest-point distance both ways at most GILL_SHAPE_MM);
- the hands and wrists are no rougher than the source's (99th percentile and largest of each vertex's distance from
  its neighbours' mean, at most ROUGH_P99_MM and ROUGH_MAX_MM over the source's);
- per clip, the fingers' tips inside a neighbouring finger: the share at most PEN_SHARE and the deepest at most
  PEN_MM, absolute (2026-12-04: the limits were over body A's in the same clip, but A's own fists sink 12-14 mm, so
  her fists passed with 6-8 mm; the engineer saw them). Body A's numbers are still measured and shown beside hers;
- per clip, every digit's tip (the thumb's too) inside the rest of its hand's mesh (the palm and the thumb's base,
  the other digits, its own base, the forearm): the same limits (prime-game#1782: a curled digit sank into the palm,
  and the finger test measures a tip against the other fingers only). Body A's numbers beside them.

Writes <out>/parts.json (every measure) and parts.md (the table); exit 1 when any check fails.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import blender, common

NAME = "part-check"
HELP = ("the gills' and hands' shape against the head's source, fingers and tips in the hand absolute, body A shown "
        "(art#415, prime-game#1782): exit 1 on a failure")

SOURCE = Path("recovered") / "artifact-Ff1dvJw6uG541Z6qvTnNcT" / "glb" / "axolotl.glb"
REF = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"

GILL_DRIFT_MM = 1.0
GILL_SHAPE_MM = 2.0
ROUGH_P99_MM = 1.0
ROUGH_MAX_MM = 2.0
PEN_SHARE = 0.05
PEN_MM = 2.0
FRAMES = 24  # 2026-12-04: at 6 a clip her Talk_Upper's thumb read 1.4 mm, at 24 3.0 (a pass between samples)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, help="the character's GLB (a package's export/<id>.glb or a build's)")
    parser.add_argument("--source", type=Path, help="the head's source GLB (default: <raw>/" + SOURCE.as_posix() + ")")
    parser.add_argument("--ref", type=Path, default=REF, help="body A's GLB (default: the chameleon package's)")
    parser.add_argument("--out", type=Path, required=True, help="the folder for parts.json and parts.md")
    parser.add_argument("--frames", type=int, default=FRAMES, help=f"sampled frames per clip (default {FRAMES})")


def judge(m: dict) -> list[str]:
    """The failed checks, each a line (empty: all pass)."""
    bad = []
    g = m["gills"]
    if g.get("present"):
        for clip, mm in g["drift_mm"].items():
            if mm > GILL_DRIFT_MM:
                bad.append(f"gills: {clip}: a gill moves {mm} mm on the head (max {GILL_DRIFT_MM})")
        if g["shape_mm"] > GILL_SHAPE_MM:
            bad.append(f"gills: the rest shape is {g['shape_mm']} mm off the source's (max {GILL_SHAPE_MM})")
    h = m["hands"]
    if h["rough_p99_mm"] > h["source_rough_p99_mm"] + ROUGH_P99_MM:
        bad.append(f"hands: roughness p99 {h['rough_p99_mm']} mm against the source's {h['source_rough_p99_mm']} "
                   f"(max +{ROUGH_P99_MM})")
    if h["rough_max_mm"] > h["source_rough_max_mm"] + ROUGH_MAX_MM:
        bad.append(f"hands: roughness max {h['rough_max_mm']} mm against the source's {h['source_rough_max_mm']} "
                   f"(max +{ROUGH_MAX_MM}: fins)")
    for clip, p in h["pen"].items():
        r = h.get("ref_pen", {}).get(clip, {"share": 0.0, "deepest_mm": 0.0})
        if p["share"] > PEN_SHARE or p["deepest_mm"] > PEN_MM:
            bad.append(f"fingers: {clip}: {p['share']:.1%} of the tips inside a neighbour, {p['deepest_mm']} mm deep "
                       f"(max {PEN_SHARE:.0%}, {PEN_MM} mm; {p.get('deepest_at', '')}; body A {r['share']:.1%}, "
                       f"{r['deepest_mm']} mm)")
    if "digits" in h:  # a blind spot of the tips-in-the-hand test fails, not passes as all zeros
        for side in ("Left", "Right"):
            if not any(d.startswith(side) for d in h["digits"]):
                bad.append(f"hand: no {side} digit is tested (no {side}Hand bone with weighted children in the rig)")
        for d, n in sorted(h["digits"].items()):
            if not n["tested"]:
                bad.append(f"hand: {d}: none of its tip vertices is tested ({n['root']} skipped as its root)")
    for clip, p in h.get("part_pen", {}).items():
        r = h.get("ref_part_pen", {}).get(clip, {"share": 0.0, "deepest_mm": 0.0})
        if p["share"] > PEN_SHARE or p["deepest_mm"] > PEN_MM:
            bad.append(f"hand: {clip}: {p['share']:.1%} of the tips inside the rest of the hand, {p['deepest_mm']} mm "
                       f"deep (max {PEN_SHARE:.0%}, {PEN_MM} mm; {p.get('deepest_at', '')}; body A {r['share']:.1%}, "
                       f"{r['deepest_mm']} mm)")
    return bad


def table(m: dict, bad: list[str]) -> str:
    g, h = m["gills"], m["hands"]
    rows = ["| clip | gill drift mm | finger tips inside | deepest mm | A: inside | A: deepest mm "
            "| tips in the hand | deepest mm | A: in the hand | A: deepest mm |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for clip in sorted(h["pen"]):
        p, r = h["pen"][clip], h["ref_pen"].get(clip, {})
        q, rq = h.get("part_pen", {}).get(clip, {}), h.get("ref_part_pen", {}).get(clip, {})
        rows.append(f"| {clip} | {g.get('drift_mm', {}).get(clip, '-')} | {p['share']:.1%} | {p['deepest_mm']} | "
                    f"{r.get('share', 0):.1%} | {r.get('deepest_mm', '-')} | {q.get('share', 0):.1%} | "
                    f"{q.get('deepest_mm', '-')} | {rq.get('share', 0):.1%} | {rq.get('deepest_mm', '-')} |")
    head = [f"# part-check: {Path(m['glb']).name}", "",
            f"- gills: {g.get('vertices', 0)} vertices, rest shape {g.get('shape_mm', '-')} mm off the source's",
            f"- hands and wrists, roughness p99 / max: {h['rough_p99_mm']} / {h['rough_max_mm']} mm "
            f"(source {h['source_rough_p99_mm']} / {h['source_rough_max_mm']})",
            "- tip vertices tested in the hand (skipped as the root): "
            + (", ".join(f"{d} {n['tested']} ({n['root']})" for d, n in sorted(h.get("digits", {}).items())) or "-"),
            f"- verdict: {'PASS' if not bad else 'FAIL'}", *[f"  - {b}" for b in bad], ""]
    return "\n".join(head + rows) + "\n"


def run(args: argparse.Namespace) -> int:
    glb = args.glb if args.glb.is_absolute() else common.ROOT / args.glb
    src = args.source or common.raw_dir() / SOURCE
    for p in (glb, src, args.ref):
        if not Path(p).is_file():
            raise common.Failure(f"no GLB {Path(p).as_posix()}")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    res = blender.run_script("part_check.py", ["--glb", str(glb), "--source", str(src), "--ref", str(args.ref),
                                               "--out", str(out / "parts.json"), "--frames", str(args.frames)],
                             timeout=1500)
    if not (out / "parts.json").is_file():
        raise common.Failure("part_check.py wrote no parts.json:\n" + res.stdout[-2000:])
    m = json.loads((out / "parts.json").read_text(encoding="utf-8"))
    bad = judge(m)
    md = table(m, bad)
    (out / "parts.md").write_text(md, encoding="utf-8", newline="\n")
    print(md)
    return 1 if bad else 0
