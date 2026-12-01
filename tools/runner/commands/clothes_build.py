"""`clothes-build`: a garment's committed build recipe (recipes/<id>.toml, art #199) run in headless Blender: the dress
stage, then the denim stage, into one folder, with build.json (the resolved command lines, the inputs' SHA-256)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import time
import tomllib
from pathlib import Path

from .. import blender, common

NAME = "clothes-build"
HELP = "build a garment from its committed recipe (recipes/<id>.toml): the dress and denim stages in headless Blender"

STAGES = ("dress", "denim")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("recipe", type=Path, help="the recipe, e.g. recipes/dungarees_m8.toml")
    parser.add_argument("--out", type=Path, required=True, help="the build folder (writes dress/, den/, build.json)")
    parser.add_argument("--dress-extra", default="", help="flags appended to the dress stage's (a try; last wins)")
    parser.add_argument("--denim-extra", default="", help="flags appended to the denim stage's (a try; last wins)")
    parser.add_argument("--from-dress", type=Path, default=None,
                        help="skip the dress stage: take this folder's dress/chameleon_char.blend (a denim-only try)")


def load(path: Path) -> dict:
    """The recipe with its stages checked: each a script and a flat list of strings."""
    recipe = tomllib.loads(path.read_text(encoding="utf-8"))
    for key in ("id", "inputs", *STAGES):
        if key not in recipe:
            raise common.Failure(f"{path}: no '{key}'")
    for stage in STAGES:
        args = recipe[stage].get("args")
        if not recipe[stage].get("script") or not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise common.Failure(f"{path}: [{stage}] needs a script and args, a list of strings")
    return recipe


def flags(args: list[str]) -> list[str]:
    """The flag names in a command line (`--a=b` counts as `--a`), in order."""
    return [a.split("=", 1)[0] for a in args if a.startswith("--")]


def repeated(args: list[str]) -> list[str]:
    seen: set[str] = set()
    return sorted({f for f in flags(args) if f in seen or seen.add(f)})


def command_lines(recipe: dict, out: Path, raw: Path, extra: dict[str, str] | None = None,
                  dress_from: Path | None = None) -> dict[str, list[str]]:
    """Each stage's arguments with {char}, {fit} (the inputs under the raw root) and {out} filled in, the extras
    appended; with dress_from the denim stage reads that folder's dress instead of {out}'s."""
    names = {k: (raw / v).as_posix() for k, v in recipe["inputs"].items()}
    names["out"] = out.as_posix()
    lines = {}
    for stage in STAGES:
        args = [a.format(**names) for a in recipe[stage]["args"]]
        if stage == "denim" and dress_from is not None:
            i = args.index("--blend")
            args[i + 1] = (dress_from / "dress" / "chameleon_char.blend").as_posix()
        lines[stage] = args + shlex.split((extra or {}).get(stage, ""))
    return lines


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(args: argparse.Namespace) -> int:
    recipe_path = args.recipe.resolve()
    recipe = load(recipe_path)
    raw = common.raw_dir()
    out = args.out.resolve()
    for stage in STAGES:
        if repeated(recipe[stage]["args"]):
            raise common.Failure(f"{recipe_path}: [{stage}] repeats {', '.join(repeated(recipe[stage]['args']))}")
    inputs = {}
    for key, rel in recipe["inputs"].items():
        path = raw / rel
        if not path.is_file():
            raise common.Failure(f"input {key} missing: {path}")
        inputs[key] = {"path": rel, "sha256": sha256(path)}
    extra = {"dress": args.dress_extra, "denim": args.denim_extra}
    lines = command_lines(recipe, out, raw, extra, args.from_dress.resolve() if args.from_dress else None)
    out.mkdir(parents=True, exist_ok=True)
    report = {"recipe": recipe_path.relative_to(common.ROOT).as_posix() if recipe_path.is_relative_to(common.ROOT)
              else recipe_path.as_posix(), "id": recipe["id"], "inputs": inputs, "stages": {}}
    for stage in STAGES:
        if stage == "dress" and args.from_dress:
            report["stages"][stage] = {"skipped": f"from {args.from_dress}"}
            continue
        common.say(f"== {stage}: {recipe[stage]['script']}")
        t0 = time.time()
        result = blender.run_script(recipe[stage]["script"], lines[stage], timeout=1800)
        tail = [ln for ln in (result.stdout or "").splitlines() if "wrote" in ln][-2:]
        for ln in tail:
            common.say(ln[:300])
        report["stages"][stage] = {"script": recipe[stage]["script"], "args": lines[stage],
                                   "seconds": round(time.time() - t0, 1)}
    glb = out / "den" / "chameleon_char.glb"
    if not glb.is_file():
        raise common.Failure(f"the denim stage wrote no {glb}")
    report["glb"] = {"path": glb.as_posix(), "sha256": sha256(glb)}
    (out / "build.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    common.ok(f"{recipe['id']}: {glb}")
    return 0
