"""The axolotl on body B for M8, the whole route in plain Python (body_b_axolotl.py's docstring has the why):

    python tools/blender/body_b_run.py [--out <raw>/body-b-m8]

1. `body_b_axolotl.py split`: her body out of the recovered axolotl (the bridge to the head left out), the map from
   the character's vertices to it, the chameleon's armature as the leg-fit donor;
2. `body_fit_blend.py dump` and `body_fit_run.py` (D3: her body to A.toml, then B's rest and the fit to B.toml);
   body_fit_run exits 1 on her own rest (her Neck turns 9 degrees against her H5 rest, the arm offsets 1.4-1.8 mm
   over the S4b-tuned 1 mm); the build keeps the fit's vertices and joints but takes every rest direction from the
   chameleon and measures the turn against it, so the run goes on when fit.json exists and says so;
3. `body_b_axolotl.py build`: <out>/b/axolotl_b.glb, .blend and build.json.
Since step 4 the fit gets her triangles (`--faces`, B's `leg_crease`), and her pale throat is faded after the build:
`body_b_throat.py --blend <out>/b/axolotl_b.blend --ring-z 1.3247 --out <new dir>`, then `alien-posture` with
`anim_sets/alien_posture_axolotl.toml`.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from runner import blender, common  # noqa: E402

CHAR = "recovered/artifact-Ff1dvJw6uG541Z6qvTnNcT/glb/axolotl.glb"
CLIPS = ROOT / "assets/character/alien_chameleon/export/alien_chameleon.glb"


def main() -> int:
    raw = common.raw_dir()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(raw) / "body-b-m8")
    a = ap.parse_args()
    out, char = a.out, (Path(raw) / CHAR).as_posix()
    split, fit, b = out / "split", out / "fit", out / "b"
    if any(p.exists() for p in (split, fit, b)):
        raise SystemExit(f"{out} holds a run already: never over raw files (pick another --out)")
    blender.run_script("body_b_axolotl.py", ["split", "--char", char, "--clips", CLIPS.as_posix(), "--out",
                                             split.as_posix()])
    blender.run_script("body_fit_blend.py", ["dump", "--body", (split / "body.blend").as_posix(), "--out",
                                             (split / "dump.json").as_posix()])
    r = subprocess.run([sys.executable, str(HERE / "body_fit_run.py"), "--dump", str(split / "dump.json"),
                        "--out", str(fit), "--ankle-blend-mm", "40", "--faces", str(split / "body_faces.json")],
                       capture_output=True, text=True)
    print("\n".join(r.stdout.splitlines()[-3:]))
    if r.returncode != 0:
        if not (fit / "B" / "fit.json").is_file():
            raise SystemExit(f"body_fit_run failed:\n{r.stderr[-2000:]}")
        print("body_fit_run exit 1 (her own rest's turns and arm offsets, B/rest.json): the build takes the "
              "chameleon's rest directions and measures against them")
    res = blender.run_script("body_b_axolotl.py", [
        "build", "--char", char, "--clips", CLIPS.as_posix(), "--fit", (fit / "B" / "fit.json").as_posix(), "--no-sole",
        "--map", (split / "map.json").as_posix(), "--donor", (split / "donor.blend").as_posix(),
        "--bob", (HERE / "anim_sets" / "alien.toml").as_posix(), "--out", b.as_posix()], timeout=1200)
    print("\n".join(x for x in res.stdout.splitlines() if x.startswith("BUILD"))[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
