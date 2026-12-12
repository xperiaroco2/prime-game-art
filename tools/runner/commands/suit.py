"""`suit`: the suit's rough build (art #439, Gate 2; docs/clothes.md, "The suit").

`--build`: `tools/blender/suit_build.py` builds the suit on the chameleon package's body in headless Blender
(`suit.blend`, `suit_mesh.glb`, `build.json`: every spec size measured on the build), then `_suit.splice` writes two
characters on the package's own skeleton and clips, `suit_chameleon.glb` (its own head) and `suit_axolotl.glb` (the
axolotl's head on body A's neck), and `_suit.same_rig` proves the skeleton, the inverse bind matrices and every
clip's keys unchanged (`splice.json`).

`--check`: `tools/blender/suit_check.py` plays every clip of the build in headless Blender and measures per frame the
neck ring's gap to both heads, the thigh shells in the guard, the hip band against body A's own belly-to-thigh
contact and the shells at the shoulder, elbow and knee (`motion.json`, `motion.md`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import blender, common
from . import _suit as S

NAME = "suit"
HELP = "the suit's rough build on the chameleon package's skeleton (art #439): build, splice, motion check"

PACKAGE = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
AXOLOTL = common.ROOT / "assets" / "character" / "alien_axolotl" / "export" / "alien_axolotl.glb"
SPEC = common.ROOT / "specs" / "suit_dims.toml"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, default=None, help="output folder (default <raw>/439-suit/gate2/build)")
    parser.add_argument("--build", action="store_true", help="build in Blender, splice both characters, compare")
    parser.add_argument("--check", action="store_true", help="the per-frame motion checks on the build")
    parser.add_argument("--hem", type=float, default=None, help="the guard's hem z in cm (default the spec's)")
    parser.add_argument("--guard-extra", type=float, default=0.0, help="cm added to the guard's standoff")
    parser.add_argument("--clips", default=None, help="comma-separated clip names for --check (default all)")
    parser.add_argument("--step", type=int, default=1, help="--check: every n-th frame")


def run(args: argparse.Namespace) -> int:
    out = (args.out or common.raw_dir() / "439-suit" / "gate2" / "build").resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not (args.build or args.check):
        raise common.Failure("pass --build and/or --check")
    if args.build:
        cmd = ["--glb", str(PACKAGE), "--axolotl", str(AXOLOTL), "--spec", str(SPEC), "--out", str(out),
               "--guard-extra", str(args.guard_extra), "--raw", str(common.raw_dir())]
        if args.hem is not None:
            cmd += ["--hem", str(args.hem)]
        res = blender.run_script("suit_build.py", cmd, timeout=900)
        for line in (res.stdout or "").splitlines():
            if line.startswith("SUIT "):
                print(line)
        report = {}
        for head in ("chameleon", "axolotl"):
            dst = out / f"suit_{head}.glb"
            rep = S.splice(PACKAGE, out / "suit_mesh.glb", dst, head, AXOLOTL)
            rep["same_rig"] = S.same_rig(PACKAGE, dst)
            report[head] = rep
            print(f"suit: {dst.as_posix()} {rep['bytes']} bytes, primitives {rep['primitives']}, "
                  f"rig {'unchanged' if rep['same_rig']['ok'] else 'CHANGED ' + str(rep['same_rig']['fails'][:5])} "
                  f"({rep['same_rig']['joints']} joints, {rep['same_rig']['clips']} clips, "
                  f"{rep['same_rig']['keys']} keys)")
        (out / "splice.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
        if not all(r["same_rig"]["ok"] for r in report.values()):
            raise common.Failure("the splice changed the rig")
    if args.check:
        cmd = ["--blend", str(out / "suit.blend"), "--out", str(out), "--step", str(args.step)]
        if args.clips:
            cmd += ["--clips", args.clips]
        res = blender.run_script("suit_check.py", cmd, timeout=3000)
        for line in (res.stdout or "").splitlines():
            if line.startswith("SUIT "):
                print(line)
    return 0
