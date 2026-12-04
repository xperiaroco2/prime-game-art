"""`alien-grips`: a packaged alien's listed clips with their finger bones set to the Hands H1 grips (art #196,
`tools/blender/anim_sets/alien_hands.toml`) on the baked keys, optionally the trunk facing forward, the hands held
apart and the fingers out of the thighs (art #419, #422, M8; `_alien_grips`, docs/animations.md, "The H1 grips on the
package (M8)"), per clip from `tools/blender/anim_sets/alien_grips.toml`. Writes `<out>/<glb name>` (every byte but
the edited clips' keys as the input had them, never onto the input), `grips.json` (the measures before and after, the
turns made) and `grips.md` (the table). `--measure` only measures the input."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import common
from . import _alien_grips as H

NAME = "alien-grips"
HELP = ("a packaged alien's clips with the Hands H1 grips on their baked keys, the trunk forward, the hands apart, "
        "the fingers out of the thighs")

# The edit's input: the chameleon package's GLB version 4 (art #418's swing keys, sha256 1d33a8ac...).
SOURCE = Path("swing-418") / "alien_chameleon.glb"
OUT = Path("grips-422r2")  # art #422's run with the jumps' spread capped (grips-422: uncapped; grips-419: Talk alone)
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_grips.toml"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, nargs="?", help=f"the GLB to edit (default: <raw>/{SOURCE.as_posix()}, the "
                        "chameleon package's GLB version 4)")
    parser.add_argument("--settings", type=Path, default=SETTINGS, help="per clip settings (default: alien_grips.toml)")
    parser.add_argument("--out", type=Path, help=f"output folder (default <raw>/{OUT.as_posix()}); the GLB keeps the "
                        "input's name and never lands on the input")
    parser.add_argument("--measure", action="store_true", help="only measure the input's listed clips (JSON to stdout)")


def run(args: argparse.Namespace) -> int:
    glb = common.raw_dir() / SOURCE if args.glb is None else args.glb
    glb = glb if glb.is_absolute() else common.ROOT / glb
    if not glb.is_file():
        raise common.Failure(f"no GLB {glb.as_posix()}")
    if args.measure:
        gltf, blob = H.A.R.read_glb(glb)
        rig = H.A.Rig(gltf)
        per = H.settings(args.settings)
        anims = {H.A.P.set_name(a["name"]): a for a in gltf.get("animations", [])}
        axes = H.bend_axes(rig, [H.A.decode(gltf, blob, a, rig)[1] for a in anims.values()])
        skin = H.Skin(gltf, blob, rig)
        rows = {}
        for n in per:
            if n in anims:
                frames = H.A.decode(gltf, blob, anims[n], rig)[1]
                rows[n] = {**H.measure(rig, frames, axes), "thighs": H.thigh_depths(rig, skin, frames)}
        print(json.dumps(rows, indent=1))
        return 0
    out = (args.out or common.raw_dir() / OUT).resolve()
    dst = out / glb.name
    if dst.resolve() == glb.resolve():
        raise common.Failure(f"the output {dst.as_posix()} is the input (pass --out another folder)")
    report = H.run(glb, dst, args.settings)
    (out / "grips.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "grips.md").write_text(H.table(report), encoding="utf-8", newline="\n")
    print(H.table(report))
    print(f"alien-grips: {dst.as_posix()} ({dst.stat().st_size} bytes)")
    return 0
