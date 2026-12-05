"""`alien-hand4`: a packaged alien's hands rebuilt with four digits, a thumb and three fingers (art#431;
`tools/blender/alien_hand4.py` builds the hand on the package's own body in headless Blender, `_alien_hand4` splices
it into the package's GLB and checks it; docs/animations.md, "The four-digit hand on the packages").

Then every clip's fingers take the four-digit grips (`alien_hand4_hands.toml`) through `alien-grips`' edit
(`_alien_grips.run`, per clip from `alien_hand4_grips.toml`): the package's keys were made for five slim digits.

Writes into `--out` (never onto the input): the Blender build (`hand4.blend`, `hand4.json`, `hand4_mesh.glb`), the
spliced GLB (`spliced/<glb name>`), `splice.json` (the joints' moves, the body's counts, the check), the gripped
`<glb name>` with `grips.json` and `grips.md`, and, with `--shots`, the clip shots of it (`clips/shots/`: each pose's
hand from six sides, its palm close up and the body at game distance)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import blender, common
from . import _alien_grips as G
from . import _alien_hand4 as H

NAME = "alien-hand4"
HELP = "a packaged alien's hands rebuilt with four digits (a thumb and three fingers), spliced into its GLB"

SPEC = common.ROOT / "specs" / "alien_hand_dims.toml"
SETS = common.ROOT / "tools" / "blender" / "anim_sets"
GRIPS = SETS / "alien_hand4_grips.toml"
HANDS = SETS / "alien_hand4_hands.toml"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, help="the package's GLB")
    parser.add_argument("--body", required=True, choices=("A", "B"), help="the body's settings in the spec")
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument("--spec", type=Path, default=SPEC, help="the hand's settings (default specs/alien_hand_dims.toml)")
    parser.add_argument("--variant", default=None, help="a [variants] entry of the spec (default: the blueprint's, the approved hand)")
    parser.add_argument("--shots", default=None, help="clip shots of the result: 'default' or label:clip:share,...")
    parser.add_argument("--side", default="Left", choices=("Left", "Right"))
    parser.add_argument("--grips", type=Path, default=GRIPS, help="per clip grip settings (alien_hand4_grips.toml)")
    parser.add_argument("--hands", type=Path, default=HANDS, help="the four-digit grips (alien_hand4_hands.toml)")
    parser.add_argument("--no-grips", action="store_true", help="keep the package's finger keys (the splice alone)")
    parser.add_argument("--shots-only", action="store_true",
                        help="only shoot --shots of the given GLB (a built one) into <out>/clips")


def run(args: argparse.Namespace) -> int:
    glb = args.glb if args.glb.is_absolute() else common.ROOT / args.glb
    if not glb.is_file():
        raise common.Failure(f"no GLB {glb.as_posix()}")
    out = args.out.resolve()
    if args.shots_only:
        if not args.shots:
            raise common.Failure("--shots-only needs --shots")
        shoot(glb, out / "clips", args.shots, args.side)
        return 0
    dst = out / glb.name
    if dst.resolve() == glb.resolve():
        raise common.Failure(f"the output {dst.as_posix()} is the input (pass --out another folder)")
    out.mkdir(parents=True, exist_ok=True)
    build = ["--glb", str(glb), "--spec", str(args.spec), "--body", args.body, "--out", str(out), "--export",
             "--shots"]
    if args.variant:
        build += ["--variant", args.variant]
    blender.run_script("alien_hand4.py", build, timeout=900)
    spliced = out / "spliced" / glb.name
    report = H.splice(glb, out / "hand4_mesh.glb", out / "hand4.json", spliced)
    report["check"] = H.check(glb, spliced)
    (out / "splice.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("body", "translation_channels_moved", "check")}, indent=1))
    if not report["check"]["ok"]:
        raise common.Failure(f"the splice's check failed (no grips, no output): {report['check']['fails']}")
    if args.no_grips:
        dst.write_bytes(spliced.read_bytes())
    else:
        graded = out / "graded" / glb.name
        grips = G.run(spliced, graded, args.grips, args.hands)
        per = G.settings(args.grips)
        arm_clips = tuple(n for n, v in per.items() if v["hands_gap_cm"] > 0.0 or v["thighs_clear"])
        grips["kept_body"] = H.keep_body(spliced, graded, dst, arm_clips)
        (out / "grips.json").write_text(json.dumps(grips, indent=1) + "\n", encoding="utf-8", newline="\n")
        (out / "grips.md").write_text(G.table(grips), encoding="utf-8", newline="\n")
    if args.shots:
        shoot(dst, out / "clips", args.shots, args.side)
    print(f"alien-hand4: {dst.as_posix()} ({dst.stat().st_size} bytes)")
    return 0


def shoot(glb: Path, out: Path, shots: str, side: str) -> None:
    blender.run_script("alien_hand4.py", ["--glb", str(glb), "--out", str(out), "--clips", shots, "--side", side],
                       timeout=1800)
