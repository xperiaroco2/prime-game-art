"""`alien-feet`: a packaged alien's listed clips with each foot set on the floor while planted and carried over it in
the swing (art #422 item 3, M8; `_alien_feet`, docs/animations.md, "The backpedal's feet (M8, art #422 item 3)"), per clip from
`tools/blender/anim_sets/alien_feet.toml`. Writes `<out>/<glb name>` (every byte but the edited clips' leg keys as the
input had them, never onto the input), `feet.json` (the measures before and after, every key's lift) and `feet.md`
(the table). `--measure` only measures the input."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import common
from . import _alien_feet as F

NAME = "alien-feet"
HELP = "a packaged alien's listed clips with the planted feet on the floor and the swinging feet lifted over it"

# The edit's input: the grips' output that the chameleon package carries as version 6 (art #422 item 1, PR #428; its
# fingers' spread capped).
SOURCE = Path("grips-422r2") / "alien_chameleon.glb"
OUT = Path("feet-422r2")  # on the capped version 6 (feet-422: on its first, uncapped run)
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_feet.toml"
GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"


def check_paths(src: Path, dst: Path, package: Path = GLB) -> None:
    """Refuses an output onto the input and an input with the package GLB's keys (wherever it lies): it already
    carries the edit, and the swing's lift adds to a key's height, so it would be lifted twice. `--measure` reads
    either."""
    if dst.resolve() == src.resolve():
        raise common.Failure(f"the output {dst.as_posix()} is the input (pass --out another folder)")
    if package.is_file() and F.A.R.read_glb(src)[1] == F.A.R.read_glb(package)[1]:
        raise common.Failure(f"{src.as_posix()} has the keys of the package's {package.name}, which already carries "
                             f"the feet edit (art #422); edit the GLB before it, <raw>/{SOURCE.as_posix()}")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, nargs="?", help=f"the GLB to edit (default: <raw>/{SOURCE.as_posix()}, the "
                        "chameleon package's version 6)")
    parser.add_argument("--settings", type=Path, default=SETTINGS, help="per clip settings (default: alien_feet.toml)")
    parser.add_argument("--out", type=Path, help=f"output folder (default <raw>/{OUT.as_posix()}); the GLB keeps the "
                        "input's name and never lands on the input")
    parser.add_argument("--measure", action="store_true", help="only measure the input's listed clips (JSON to stdout)")


def run(args: argparse.Namespace) -> int:
    glb = common.raw_dir() / SOURCE if args.glb is None else args.glb
    glb = glb if glb.is_absolute() else common.ROOT / glb
    if not glb.is_file():
        raise common.Failure(f"no GLB {glb.as_posix()}")
    if args.measure:
        gltf, blob = F.A.R.read_glb(glb)
        rig = F.A.Rig(gltf)
        soles = F.Soles(gltf, blob, rig)
        per = F.settings(args.settings)
        rows = {}
        for anim in gltf.get("animations", []):
            name = F.A.P.set_name(anim["name"])
            if name in per:
                _, frames = F.A.decode(gltf, blob, anim, rig)
                rows[name] = F.measure(rig, soles, frames, per[name])
        print(json.dumps(rows, indent=1))
        return 0
    out = (args.out or common.raw_dir() / OUT).resolve()
    dst = out / glb.name
    check_paths(glb, dst)
    report = F.run(glb, dst, args.settings)
    (out / "feet.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "feet.md").write_text(F.table(report), encoding="utf-8", newline="\n")
    print(F.table(report))
    print(f"alien-feet: {dst.as_posix()} ({dst.stat().st_size} bytes)")
    return 0
