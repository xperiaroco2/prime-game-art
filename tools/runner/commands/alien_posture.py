"""`alien-posture`: a packaged alien's clips re-posed on its own skeleton (prime-game#1729, M8; `_alien_posture`,
docs/animations.md, "The alien's posture (M8)"): the Idle made symmetric with its feet planted under the hips, the
trunk and neck of the motion clips turned back, per clip from `tools/blender/anim_sets/alien_posture.toml`. Writes
`<out>/<glb name without a trailing _old>` (every byte but the edited clips' keys as the input had them, never onto
the input), `posture.json` (the measures before and after) and `posture.md` (the table). `--measure` only measures
the input."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .. import common
from . import _alien_posture as A, _foot_contact as C

NAME = "alien-posture"
HELP = "a packaged alien's clips re-posed: a symmetric Idle, the trunk and neck of the motion clips turned back"

GLB = common.ROOT / "assets" / "character" / "alien_chameleon" / "export" / "alien_chameleon.glb"
# The edit's input: the first package's GLB (art PR #398, sha256 e8a5c3bd...), kept beside the edit's output. The
# package has carried the edited clips since prime-game#1729: re-posing its GLB would turn them a second time.
SOURCE = Path("posture-m8") / "alien_chameleon_old.glb"
SETTINGS = common.ROOT / "tools" / "blender" / "anim_sets" / "alien_posture.toml"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, nargs="?", help="the GLB to re-pose (default: <raw>/posture-m8/"
                        "alien_chameleon_old.glb, the chameleon package's GLB before the edit)")
    parser.add_argument("--settings", type=Path, default=SETTINGS, help="per clip edits (default: alien_posture.toml)")
    parser.add_argument("--out", type=Path, help="output folder (default <raw>/posture-m8); the GLB is named as the "
                        "input without a trailing _old, never the input itself")
    parser.add_argument("--measure", action="store_true", help="only measure the input's clips (JSON to stdout)")
    parser.add_argument("--contact", action="store_true", help="only measure the foot contact (lowest toe, planted "
                        "toes' slip) of the input and every --beside GLB")
    parser.add_argument("--beside", type=Path, nargs="*", default=[], help="with --contact: more GLBs to measure")


def run(args: argparse.Namespace) -> int:
    glb = common.raw_dir() / SOURCE if args.glb is None else args.glb
    glb = glb if glb.is_absolute() else common.ROOT / glb
    if not glb.is_file():
        raise common.Failure(f"no GLB {glb.as_posix()}")
    if args.contact:
        rows = {}
        for path in [glb, *args.beside]:
            path = path if path.is_absolute() else common.ROOT / path
            rows[path.as_posix()] = C.glb_contact(path)
        print(C.table({Path(k).parent.name + "/" + Path(k).name: v for k, v in rows.items()}))
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "contact.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8",
                                                    newline="\n")
        return 0
    if args.measure:
        gltf, blob = A.R.read_glb(glb)
        rig = A.Rig(gltf)
        body = A.Body(rig)
        rows = {A.P.set_name(a["name"]): A.measure(rig, body, A.decode(gltf, blob, a, rig)[1])
                for a in gltf.get("animations", [])}
        print(json.dumps(rows, indent=1))
        return 0
    out = (args.out or common.raw_dir() / "posture-m8").resolve()
    dst = out / out_name(glb)
    check_paths(glb, dst)
    report = A.run(glb, dst, args.settings)
    (out / "posture.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "posture.md").write_text(A.table(report), encoding="utf-8", newline="\n")
    print(A.table(report))
    print(f"alien-posture: {dst.as_posix()} ({dst.stat().st_size} bytes)")
    return 0


def out_name(src: Path) -> str:
    """The edited GLB's file name: the input's without a trailing `_old` (alien_chameleon_old.glb ->
    alien_chameleon.glb, the manifest's [[raw]] entry)."""
    stem = src.stem[:-len("_old")] if src.stem.endswith("_old") else src.stem
    return stem + src.suffix


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_paths(src: Path, dst: Path, package: Path = GLB) -> None:
    """Refuses an input with the package GLB's bytes (wherever it lies: it already carries the edit and would be
    turned twice) and an output that would overwrite the input."""
    if dst.resolve() == src.resolve():
        raise common.Failure(f"the output {dst.as_posix()} is the input: it would overwrite the GLB before the edit "
                             "(pass --out another folder)")
    if package.is_file() and package.stat().st_size == src.stat().st_size and _sha256(src) == _sha256(package):
        raise common.Failure(f"{src.as_posix()} has the bytes of the package's {package.name}, which already "
                             "carries the posture edit (prime-game#1729); re-pose the GLB before it, "
                             f"<raw>/{SOURCE.as_posix()} (--measure reads either)")
