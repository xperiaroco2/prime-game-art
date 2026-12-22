"""The lobby pinball's playfield (art #412): the driver (plain Python, outside Blender), as pinball_run.py is for the
cabinet. Everything goes under <raw>/412-pinball-field/<tag>/.

    $PYTHON_BIN tools/blender/pinball_field_run.py <step> [--tag g1] ...

grey    the contract check, then the grey shape and its three renders (pinball_field_build.py --mode grey)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from runner import blender, common  # noqa: E402

RAW = common.raw_dir()
BASE = RAW / "412-pinball-field"
SCENE = BASE / "ref" / "pinball_table.tscn"
CABINET = RAW / "lobby" / "pinball" / "v6" / "pinball.glb"      # the approved cabinet (art #374), unchanged


def contract() -> int:
    return subprocess.run([sys.executable, str(Path(__file__).with_name("pinball_field_contract.py")), "--scene", str(SCENE)],
                          check=False).returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("grey",))
    ap.add_argument("--tag", default="g1")
    args = ap.parse_args()
    out = BASE / args.tag
    out.mkdir(parents=True, exist_ok=True)
    if contract():
        return 1
    r = blender.run_script("pinball_field_build.py", ["--out", str(out), "--mode", args.step, "--cabinet", str(CABINET)], timeout=600)
    print(*[x for x in (r.stdout or "").splitlines() if x.startswith("PINBALL_")], sep="\n", flush=True)
    print(out.as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
