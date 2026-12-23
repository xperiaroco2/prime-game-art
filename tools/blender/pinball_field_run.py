"""The lobby pinball's playfield (art #412): the driver (plain Python, outside Blender), as pinball_run.py is for the
cabinet. Everything goes under <raw>/412-pinball-field/<tag>/.

    $PYTHON_BIN tools/blender/pinball_field_run.py <step> [--tag g1] ...

grey    the contract check, then the grey shape and its renders (pinball_field_build.py --mode grey)
bake    the contract check, then the painted table (--mode bake); --maps <tag> paints over an earlier bake's maps
shots   the tag's pinball_table.glb in the approved cabinet in our lobby hall (godot/pinball/field_shots.gd, an off-screen
        window): the seat, the bystander, straight down, the states and the likeness gate's two views, in <tag>/shots
cost    the seated frame's GPU and CPU ms and draw calls with and without the field, and what each saving would give
check   the contract check, then the package in the game's own PinballTableView, headless (godot/pinball/package_check.gd in a scratch project of
        the game's scripts under <raw>, read from its repository by `git archive`), then glTF-Validator
like    the concept sheet's and the shots' two views on one plain ground, for the likeness gate, in <tag>/like
asset   the tag's package into assets/prop/pinball_field (export, source, manifest, report)
turn    the turntable's frames and its mp4 (<tag>/turntable.mp4)
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from runner import blender, common, lobby_layout, pins  # noqa: E402
from runner.commands import _export, _godot, lobby as lobby_cmd  # noqa: E402

import pinball_field_contract  # noqa: E402  (beside this file)
import pinball_run  # noqa: E402  (beside this file: the cabinet in our hall)

RAW = common.raw_dir()
BASE = RAW / "412-pinball-field"
SHEET = RAW / "2026-12-22-pinball-field-sheet-l1"
ASSET = ROOT / "assets" / "prop" / "pinball_field"
VIDEO = {"size": [1280, 720], "fps": 30, "seconds": 10.0}
CABINET = RAW / "lobby" / "pinball" / "v6" / "pinball.glb"      # the approved cabinet (art #374), unchanged


def contract(ref: str) -> int:
    """The dims against the table scene of the game's commit `ref`, read afresh from its repository."""
    path = tomllib.loads(pinball_field_contract.DIMS.read_text(encoding="utf-8"))["scene"]["path"]
    text = subprocess.run(["git", "-C", str(GAME), "show", f"{ref}:{path}"], capture_output=True, check=True).stdout
    now = common.OUT / "pinball" / "pinball_table.tscn"
    now.parent.mkdir(parents=True, exist_ok=True)
    now.write_bytes(text)
    return subprocess.run([sys.executable, str(Path(__file__).with_name("pinball_field_contract.py")), "--scene", str(now)],
                          check=False).returncode


def godot(mode: str, out: Path, trials: bool = False) -> int:
    layout = lobby_layout.load()
    req, staged = pinball_run.request(layout, mode, out)
    staged["pinball_pinball"], staged["pinball_pinball_table"] = CABINET, out / "pinball_table.glb"
    req["pinball"].update({"ball_r": 0.02, "svgs": [], "video": VIDEO, "trials": trials})
    errors = lobby_cmd._stage(staged)
    for line in errors[:5]:
        print(f"  import: {line}")
    folder = out / ("shots" if mode == "shoot" else "turn")
    folder.mkdir(parents=True, exist_ok=True)
    path = common.OUT / "pinball" / f"field_{mode}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(req, indent=1), encoding="utf-8", newline="\n")
    code, output = _godot.window(["--path", str(_godot.PROJECT), "--audio-driver", "Dummy", "-s", "res://pinball/field_shots.gd",
                                  "--", path.as_posix(), folder.as_posix()], (640, 360), 600, log=out / f"godot_{mode}.log")
    (out / f"godot_{mode}.log").write_text(output, encoding="utf-8")
    print(*[x for x in output.splitlines() if x.startswith("PINBALL") or "ERROR" in x][:20], sep="\n")
    print(f"godot {mode}: exit {code} {folder.as_posix()}", flush=True)
    return code


GAME = Path("C:/prime-game")
GAME_PARTS = ("client", "core", "net", "server", "content", "levels/pinball", "assets/ui")
THEME = """class_name GameUi
extends Control
## A stand-in: the table's view reads only the theme, the real one pulls in the whole client.
const THEME := preload("res://client/ui/theme/game_theme.tres")
"""


def dressed(glb: Path, work: Path) -> tuple[dict, int, str]:
    """package_check.gd on the GLB in a ready scratch copy of the game's scripts: (what it found, its exit code, its output)."""
    shutil.copyfile(ROOT / "godot" / "pinball" / "package_check.gd", work / "package_check.gd")
    r = subprocess.run([os.environ[pins.GODOT_ENV], "--headless", "--path", str(work), "-s", "res://package_check.gd", "--", str(glb)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    lines = [x for x in r.stdout.splitlines() if x.startswith("PACKAGE ")]
    return json.loads(lines[0][8:]) if lines else {}, r.returncode, lines[0] if lines else r.stdout[-1500:] + r.stderr[-1500:]


def check(glb: Path, ref: str) -> int:
    """The game's own view wears the GLB; `ref`: the game's commit."""
    sha = subprocess.run(["git", "-C", str(GAME), "rev-parse", ref], capture_output=True, text=True, check=True).stdout.strip()
    if contract(sha):
        return 1
    work = BASE / "pkg" / sha[:9]
    exe = os.environ[pins.GODOT_ENV]
    if not (work / "ready").is_file():
        work.mkdir(parents=True, exist_ok=True)
        tar = work.with_suffix(".tar")
        subprocess.run(["git", "-C", str(GAME), "archive", "-o", str(tar), sha, *GAME_PARTS], check=True)
        with tarfile.open(tar) as t:
            t.extractall(work, filter="data")
        tar.unlink()
        (work / "project.godot").write_text('config_version=5\n\n[application]\n\nconfig/name="PinballPackageCheck"\n'
                                            'config/features=PackedStringArray("4.7", "Forward Plus")\n', encoding="utf-8")
        (work / "client" / "ui" / "game_ui.gd").write_text(THEME, encoding="utf-8")
        subprocess.run([exe, "--headless", "--path", str(work), "--import"], capture_output=True, timeout=170, check=False)
        (work / "ready").write_text(sha + "\n", encoding="utf-8")
    found, code, text = dressed(glb, work)
    print(f"game {sha[:9]}:", text, sep="\n", flush=True)
    passed, text = _export.verdict(_export.validate(glb, glb.with_suffix(".validator.json")))
    print(f"validator: {text}", flush=True)
    if found:
        (glb.parent / "package.json").write_text(json.dumps({"game": sha, "glb_sha256": sha256(glb), **found}, indent=1) + "\n", encoding="utf-8")
    return 0 if found and code == 0 and passed else 1


def like(out: Path) -> int:
    r = blender.run_script("pinball_field_like.py", [str(SHEET / "field_top" / "image-0.png"), str(SHEET / "field_seat" / "image-0.png"),
                                                     str(out / "shots" / "like_top.png"), str(out / "shots" / "like_seat.png"), str(out / "like")])
    print(*[x for x in (r.stdout or "").splitlines() if x.startswith("PINBALL_")], sep="\n")
    return 0


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def asset(out: Path, tag: str) -> int:
    """The package folder from a checked build: refuses one whose package.json is missing, names a problem or is of another GLB."""
    package = json.loads((out / "package.json").read_text(encoding="utf-8"))
    build = json.loads((out / "build.json").read_text(encoding="utf-8"))
    if package["problems"] or build["problems"]:
        print("not packaged:", package["problems"], build["problems"])
        return 1
    issues = json.loads((out / "pinball_table.validator.json").read_text(encoding="utf-8")).get("issues", {})
    if package.get("glb_sha256") != sha256(out / "pinball_table.glb") or issues.get("numErrors", 1):
        print("not packaged: the check is of another GLB, or glTF-Validator has errors; run check again")
        return 1
    for sub in ("export", "source"):
        (ASSET / sub).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(out / "pinball_table.glb", ASSET / "export" / "pinball_table.glb")
    shutil.copyfile(out / "field.blend", ASSET / "source" / "pinball_field.blend")
    report = {"asset": "pinball_field", "built_by": f"tools/blender/pinball_field_run.py bake, check, asset --tag {tag}",
              "triangles": build["triangles"], "nodes": {n: r["triangles"] for n, r in build["nodes"].items()},
              "package_check": package, "gltf_validator": {k: issues.get(k, 0) for k in ("numErrors", "numWarnings", "numInfos")},
              "review": f"<raw>/412-pinball-field/{tag}/"}
    (ASSET / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    raws = [f"412-pinball-field/{tag}/pinball_table.glb", f"412-pinball-field/{tag}/field.blend",
            "2026-12-01-pinball-playfield-concepts/l1_orbits/image-0.png", "2026-12-22-pinball-field-sheet-l1/field_top/image-0.png",
            "2026-12-22-pinball-field-sheet-l1/field_seat/image-0.png", "2026-12-23-pinball-floor-plate/floor_top/image-0.png",
            "412-pinball-field/ref/pinball_table.tscn"]
    plate = json.loads((RAW / "2026-12-23-pinball-floor-plate" / "floor_top" / "generation.json").read_text(encoding="utf-8"))
    notes = ("The lobby pinball's new playfield for prime-game's table scene levels/pinball/pinball_table.tscn (prime-game#1741, #1753): "
             f"export/pinball_table.glb, one mesh per body and insert of the scene plus Playfield ({build['triangles']:,} "
             "triangles, two texture sets), in the table's frame. It replaces assets/prop/pinball/export/pinball_table.glb; the "
             "cabinet there stays. Built from code in headless Blender (tools/blender/pinball_field_*.py) from its numbers "
             "tools/blender/pinball_field_dims.toml. The shape and the parts' textures are own work. The floor's picture (the Earth, "
             "clouds, city lights and stars) is an OpenAI generation: the approved concept sheet's own floor with the parts taken away "
             "(batches/2026-12-23-pinball-floor-plate.toml). No NASA data is left in it.")
    lines = ["# The lobby pinball's playfield (art #412).",
             f"# Built by tools/blender/pinball_field_run.py --tag {tag} (bake, check, asset); a rebuild changes the hashes below.",
             'id = "pinball_field"', 'kind = "prop"', 'slot = ""', "title = \"The lobby pinball's playfield\"",
             f'notes = "{notes}"',
             'tools = ["blender 5.2.2", "prime-game-art pinball_field_run.py", "glTF-Validator 2.0.0-dev.3.10", "Godot 4.7.2 (shots, check)", "gpt-image-2.5-sunburst (the floor\'s picture)"]',
             'licence = "owned-paid-output"', f'licence_url = "{plate["terms_url"]}"',
             "public_repo_ok = true", "ai_generated = true", "approved_by = []", 'approved_at = ""', 'approval_pr = ""', "",
             "[source]", 'service = "openai-images"', f'plan = "{plate["plan"]}"',
             f'model_version = "{plate["model"]}"', f'task_ids = ["{plate["requests"][-1]["request_id"]}"]',
             f'generated_at = {plate["finished_at"]}', 'url = "https://github.com/xperiaroco2/prime-game-art/issues/412"']
    for rel in raws:
        lines += ["", "[[raw]]", f'file = "{rel}"', f'sha256 = "{sha256(RAW / rel)}"']
    (ASSET / "manifest.toml").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"asset: {ASSET.as_posix()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("grey", "bake", "shots", "cost", "check", "like", "asset", "turn"))
    ap.add_argument("--tag", default="g1")
    ap.add_argument("--maps", default="", help="bake: the tag whose measured maps to paint over (the same shape)")
    ap.add_argument("--res", default="3072")
    ap.add_argument("--samples", default="48")
    ap.add_argument("--game", default="origin/main", help="the game's commit whose table scene and view count")
    args = ap.parse_args()
    out = BASE / args.tag
    out.mkdir(parents=True, exist_ok=True)
    if args.step == "check":
        return check(out / "pinball_table.glb", args.game)
    if args.step == "like":
        return like(out)
    if args.step == "asset":
        return asset(out, args.tag)
    if args.step == "cost":
        return godot("shoot", out, trials=True)
    if args.step in ("shots", "turn"):
        code = godot("shoot" if args.step == "shots" else "video", out)
        if args.step == "turn" and code == 0:
            r = blender.run_script(lobby_cmd.VIDEO_SCRIPT, ["--frames", str(out / "turn" / "frames"), "--out", str(out / "turntable.mp4"),
                                                            "--fps", str(VIDEO["fps"]), "--max-mb", "15"], timeout=600)
            print(*[x for x in (r.stdout or "").splitlines() if x.startswith("ENCODED")], sep="\n")
        return code
    if contract(args.game):
        return 1
    more = ["--cabinet", str(CABINET)] if args.step == "grey" else ["--res", args.res, "--samples", args.samples, "--raw", str(RAW)]
    if args.maps:
        more += ["--maps", str(BASE / args.maps)]
    r = blender.run_script("pinball_field_build.py", ["--out", str(out), "--mode", args.step, *more], timeout=3400)
    print(*[x for x in (r.stdout or "").splitlines() if x.startswith("PINBALL_")], sep="\n", flush=True)
    print(out.as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
