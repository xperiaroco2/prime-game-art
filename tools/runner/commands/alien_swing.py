"""`alien-swing`: a packaged alien's run clips with the swing legs' outlier keys eased (art #417, M8; `_alien_swing`,
docs/animations.md, "The swing keys (M8)"): the keys where a swing knee, ankle or toe reverses at speed within one key
moved toward their neighbours, per clip from `tools/blender/anim_sets/alien_swing.toml`. Writes `<out>/<glb name>`
(every byte but the eased clips' leg keys as the input had them, never onto the input), `swing.json` (the measures
before and after, every eased key) and `swing.md` (the table). `--measure` only measures the input."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import common
from . import _alien_swing as S

NAME = "alien-swing"
HELP = "a packaged alien's run clips with the swing legs' outlier keys eased (a knee or foot reversing at speed)"

# The ease's input: the posture edit's output that the chameleon package carried before art #417 (art #423's rerun,
# sha256 ffc0bc34...). The ease is idempotent (an eased clip has no key left over the threshold), so a rerun on its
# own output changes no key.
SOURCE = Path("posture-m8") / "r4-linear-423" / "alien_chameleon.glb"
OUT = Path("swing-418")
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_swing.toml"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, nargs="?", help=f"the GLB to ease (default: <raw>/{SOURCE.as_posix()}, the "
                        "chameleon package's GLB before art #417)")
    parser.add_argument("--settings", type=Path, default=SETTINGS,
                        help="per clip thresholds (default: alien_swing.toml)")
    parser.add_argument("--out", type=Path, help=f"output folder (default <raw>/{OUT.as_posix()}); the GLB keeps the "
                        "input's name and never lands on the input")
    parser.add_argument("--measure", action="store_true", help="only measure the input's listed clips (JSON to stdout)")


def run(args: argparse.Namespace) -> int:
    glb = common.raw_dir() / SOURCE if args.glb is None else args.glb
    glb = glb if glb.is_absolute() else common.ROOT / glb
    if not glb.is_file():
        raise common.Failure(f"no GLB {glb.as_posix()}")
    if args.measure:
        gltf, blob = S.A.R.read_glb(glb)
        rig = S.A.Rig(gltf)
        per = S.settings(args.settings)
        rows = {}
        for anim in gltf.get("animations", []):
            name = S.A.P.set_name(anim["name"])
            if name in per:
                times, frames = S.A.decode(gltf, blob, anim, rig)
                rows[name] = S.measure(rig, frames, round((len(times) - 1) / (times[-1] - times[0])), per[name])
        print(json.dumps(rows, indent=1))
        return 0
    out = (args.out or common.raw_dir() / OUT).resolve()
    dst = out / glb.name
    if dst.resolve() == glb.resolve():
        raise common.Failure(f"the output {dst.as_posix()} is the input (pass --out another folder)")
    report = S.run(glb, dst, args.settings)
    (out / "swing.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "swing.md").write_text(S.table(report), encoding="utf-8", newline="\n")
    print(S.table(report))
    print(f"alien-swing: {dst.as_posix()} ({dst.stat().st_size} bytes)")
    for line in S.left_over(report):
        print(f"alien-swing: warning: still over the turn limit after the ease, {line}", file=sys.stderr)
    return 0
