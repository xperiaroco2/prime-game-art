"""Packaged aliens side by side at one scale (art body-b-m8, steps 3-4), plain Python:

    python tools/blender/alien_beside_run.py --out DIR [--which all|clips|stills|closeups|beside] [--ids alien_axolotl,alien_chameleon]

Holds the heavy-run lock for the whole run (step 3 staged its packages unlocked and collided with another builder's
Godot import), stages each package under godot/import/pkg_<id>/ as `alien-package --check` does, imports, and runs
godot/alien/beside_shots.gd in the runner's off-screen window (`_godot.window`); the video shots' frames become MP4s
(encode_clips.py, headless Blender) in DIR/clips/. The first id is the character under review (the stills), the
second the reference beside it in the front/side Idle, Walk and Jog_Fwd shots. Shots: front and side Idle, Walk,
Jog_Fwd beside the reference; 3/4 and side Jog_Bwd, Crouch_Fwd, Crouch_Run, Sprint_Fwd and the jumps alone; --which
closeups (art#415): the gills and both hands close, hers above his, in eight clip moments (`close_gills.png`,
`close_hands.png`) and the neck and throat in Idle as lit and as albedo (`close_neck.png`); --which beside
(art#415): all 18 game clips with both, 3/4 front (MP4) and side; `--asset ID=DIR` stages a package from a scratch
asset folder; stills:
the throat (5 columns: as built, no shadow, albedo, geometry, normal map; front and 3/4), the thighs, the ankles
(Idle, Walk, Jog; four sides), the head over the chest (side, both characters, whole heads) and a turnaround.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from runner import blender, common  # noqa: E402
from runner.commands import _godot  # noqa: E402


CLOSE_CLIPS = (("Idle", 0.0), ("Idle", 1.5), ("Walk", 0.3), ("Jog_Fwd", 0.2), ("Talk_Upper", 1.0), ("Sprint_Fwd", 0.2),
               ("Crouch_Idle", 0.5), ("Jump_Air", 0.2))


def closeups(pair: bool) -> list:
    """art#415's parts in the game's renderer: per clip moment the gills (front, 3/4, side, back) and both hands (from
    outside and from the front), hers in the first row and his (the reference) below, one shot per part."""
    who = (0, 1) if pair else (0,)
    gills = [{"char": i, "clip": c, "t": t, "bone": "Head", "offset": [0, 0.14, 0], "height": 0.5, "yaw": y}
             for c, t in CLOSE_CLIPS for i in who for y in (0, 35, 90, 180)]
    hands = [{"char": i, "clip": c, "t": t, "bone": b, "offset": [0, -0.04, 0], "height": 0.24, "yaw": y}
             for c, t in CLOSE_CLIPS for i in who for b, ys in (("LeftHand", (90, 20)), ("RightHand", (-90, -20)))
             for y in ys]
    neck = [{"char": i, "clip": "Idle", "t": 0.0, "bone": "Neck", "offset": [0, 0.0, 0], "height": 0.34, "yaw": y,
             "debug": d} for i in who for d in (0, 3) for y in (0, 35, 90, 180)]
    return [{"kind": "stills", "name": "close_gills", "cols": 4, "cells": gills},
            {"kind": "stills", "name": "close_hands", "cols": 4, "cells": hands},
            {"kind": "stills", "name": "close_neck", "cols": 4, "cells": neck}]


ALL_CLIPS = ("Idle", "Walk", "Jog_Fwd", "Jog_Fwd_Left", "Jog_Fwd_Right", "Jog_Bwd", "Jog_Bwd_Left", "Jog_Bwd_Right",
             "Strafe_Left", "Strafe_Right", "Sprint_Fwd", "Crouch_Idle", "Crouch_Fwd", "Crouch_Run", "Jump_Start",
             "Jump_Air", "Jump_Land", "Talk_Upper")  # the package's 18 game clips


def beside(pair: bool) -> list:
    """art#415's review: every game clip with both characters at one scale, from 3/4 front (with an MP4) and the side."""
    return [{"kind": "clip", "name": f"{side}_{clip}", "clip": clip, "yaw": yaw, "chars": [0, 1] if pair else [0],
             "height": 2.0, "centre_y": 0.95, "gap": 0.9, "secs": 1.5 if "Jump" in clip else 3.0,
             "video": side == "q"} for clip in ALL_CLIPS for yaw, side in ((35, "q"), (90, "side"))]


def shots(which: str, pair: bool) -> list:
    out = []
    if which == "closeups":
        return closeups(pair)
    if which == "beside":
        return beside(pair)
    if which in ("all", "clips"):
        for clip in ("Idle", "Walk", "Jog_Fwd"):
            for yaw, side in ((0, "front"), (90, "side")):
                out.append({"kind": "clip", "name": f"{side}_{clip}", "clip": clip, "yaw": yaw,
                            "chars": [0, 1] if pair else [0], "height": 2.0, "centre_y": 0.95, "gap": 0.9,
                            "secs": 3.0, "video": True})
        for clip in ("Jog_Bwd", "Crouch_Fwd", "Crouch_Run", "Sprint_Fwd", "Jump_Start", "Jump_Air", "Jump_Land"):
            for yaw, side in ((35, "q"), (90, "side")):
                out.append({"kind": "clip", "name": f"{side}_{clip}", "clip": clip, "yaw": yaw, "chars": [0],
                            "height": 2.0, "centre_y": 0.95, "gap": 0.9, "secs": 1.5 if "Jump" in clip else 3.0,
                            "video": side == "side"})
    if which in ("all", "stills"):
        def row(bone, off, h, yaw, clip="Idle", t=0.0):
            return [{"char": 0, "clip": clip, "t": t, "bone": bone, "offset": off, "height": h, "yaw": yaw,
                     "debug": d, "shadow": s} for d, s in ((0, True), (0, False), (3, True), (2, True), (1, True))]
        # the throat: the neck seam to the chest's top (step 3 centred the chest)
        out.append({"kind": "stills", "name": "throat", "cols": 5,
                    "cells": row("Neck", [0, -0.05, 0], 0.30, 0) + row("Neck", [0, -0.05, 0], 0.30, 35)})
        out.append({"kind": "stills", "name": "thigh", "cols": 5,
                    "cells": row("Hips", [0, -0.22, 0], 0.5, 0) + row("Hips", [0, -0.22, 0], 0.5, 180)})
        ank = [{"char": i, "clip": clip, "t": t, "bone": "LeftFoot", "offset": [0, 0.03, 0], "height": 0.32, "yaw": y}
               for clip, t in (("Idle", 0.0), ("Walk", 0.3), ("Jog_Fwd", 0.2)) for i in ((0, 1) if pair else (0,))
               for y in (0, 90, 180, -60)]  # art#415: his row under hers
        out.append({"kind": "stills", "name": "ankle", "cols": 4, "cells": ank})
        if pair:  # whole heads: step 3's 0.15 m offset cut the head tops
            hoc = [{"char": i, "clip": clip, "t": t, "bone": "UpperChest", "offset": [0, 0.28, 0], "height": 0.9,
                    "yaw": 90} for clip, t in (("Idle", 0.0), ("Walk", 0.25), ("Jog_Fwd", 0.2)) for i in (0, 1)]
            out.append({"kind": "stills", "name": "head_over_chest", "cols": 2, "cells": hoc})
        out.append({"kind": "stills", "name": "turnaround", "cols": 4,
                    "cells": [{"char": 0, "clip": "Idle", "t": 0.0, "bone": "Hips", "offset": [0, 0.15, 0],
                               "height": 1.9, "yaw": y} for y in (0, 35, 90, 180)]})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--which", choices=("all", "clips", "stills", "closeups", "beside"), default="all")
    ap.add_argument("--ids", default="alien_axolotl,alien_chameleon")
    ap.add_argument("--asset", action="append", default=[], metavar="ID=DIR",
                    help="stage this id's package from DIR (an alien-package --asset folder) instead of assets/character")
    a = ap.parse_args()
    ids = [x for x in a.ids.split(",") if x]
    assets = {k: Path(v) for k, v in (x.split("=", 1) for x in a.asset)}
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    with common.heavy_lock("alien_beside_run: staging, import, shots, MP4s"):
        os.environ[common.HEAVY_HELD_ENV] = "1"  # the runs below are this holder's children
        chars = []
        for aid in ids:
            asset = assets.get(aid, ROOT / "assets" / "character" / aid)
            stage = _godot.IMPORT_DIR / f"pkg_{aid}"
            if stage.exists():
                shutil.rmtree(stage)
            shutil.copytree(asset / "export", stage)
            shutil.copyfile(asset / "package.json", stage / "package.json")
            glb = stage / f"{aid}.glb"
            (stage / f"{glb.name}.import").write_text(
                _godot.import_file({**_godot.IMPORT_PARAMS, "animation/fps": 24}, _godot.subresources()),
                encoding="utf-8", newline="\n")
            chars.append({"dir": f"res://import/pkg_{aid}", "id": aid})
        _godot.clear_staged({f"pkg_{x}" for x in ids})
        for line in _godot.import_project():
            print("import:", line)
        sh = shots(a.which, len(ids) > 1)
        job = {"chars": chars, "out": out.resolve().as_posix(), "shots": sh}
        (out / "job.json").write_text(json.dumps(job, indent=1), encoding="utf-8", newline="\n")
        code, output = _godot.window(["--audio-driver", "Dummy", "--path", _godot.PROJECT, "-s",
                                      "res://alien/beside_shots.gd", "--", (out / "job.json").as_posix()],
                                     (1280, 720), 1500, log=out / "godot.log")
        (out / "godot.log").write_text(output, encoding="utf-8", newline="\n")
        print("\n".join(x for x in output.splitlines() if x.startswith("BESIDE") or "ERROR" in x)[:4000])
        folders = [str(out / s["name"]) for s in sh if s.get("video") and (out / s["name"]).is_dir()]
        if folders:
            blender.run_script("encode_clips.py", ["--frames", *folders, "--out", str(out / "clips"), "--fps", "24"],
                               timeout=900)
    clips = sorted(x.name for x in (out / "clips").glob("*.mp4")) if (out / "clips").is_dir() else []
    print("BESIDE_RUN godot exit", code, "clips", clips)
    return code


if __name__ == "__main__":
    sys.exit(main())
