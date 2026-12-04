"""Foot contact per clip, plain Python on a GLB's baked keys (art body-b-m8 step 3; `alien-posture --contact`): how
high the lowest toe joint stays (the clip's floor contact; an alien on body B floated 2 cm in her runs) and how far a
planted toe slips.

A toe (the Toes joint's head) is planted while it lies within `TOL_M` of its own lowest height in the clip; runs of
at least three planted frames are trimmed by one frame at each end (touch-down and lift-off). The clips are in place
while the game moves the body, so a planted toe moves at the clip's ground speed: the median over all runs of each
run's least-squares line (x and z per frame). A run's slip is the larger of its residual span about its own line
(a foot that skids or jitters) and its speed's miss against the clip's ground speed over the run (a foot that drifts
against the others); the clip's slip is its worst run (mm). Coarse: a short run at a fast clip's speed is noisy (art
body-b-m8 step 2: Jog_Fwd and Strafe at about 145 mm a frame)."""

from __future__ import annotations

import math
from typing import Any, Sequence

TOL_M = 0.012
SIDES = ("Left", "Right")

Vec = tuple[float, float, float]


def planted_runs(heights: Sequence[float], loop: bool, tol: float = TOL_M) -> list[list[int]]:
    """The planted frames' runs (indices; a loop's last run joined onto its first, the wrapped indices negative),
    each of three frames or more and trimmed by one at each end."""
    lo = min(heights)
    flag = [h - lo < tol for h in heights]
    runs: list[list[int]] = []
    cur: list[int] = []
    for i, f in enumerate(flag):
        if f:
            cur.append(i)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        n = len(heights)
        if loop and runs and runs[0][0] == 0:
            runs[0] = [i - n for i in cur] + runs[0]
        else:
            runs.append(cur)
    return [r[1:-1] for r in runs if len(r) >= 3]


def _line(run: list[tuple[int, Vec]]) -> tuple[float, float]:
    """A run's ground velocity (x, z per frame): the least-squares line's slope."""
    ts = [i for i, _ in run]
    tm = sum(ts) / len(ts)
    den = sum((t - tm) ** 2 for t in ts) or 1.0
    return (sum((t - tm) * p[0] for t, p in run) / den, sum((t - tm) * p[2] for t, p in run) / den)


def _median(xs: list[float]) -> float:
    return sorted(xs)[len(xs) // 2] if xs else 0.0


def clip_contact(toes: dict[str, list[Vec]], loop: bool, tol: float = TOL_M) -> dict[str, Any]:
    """One clip: per side the toe's positions a frame (skeleton space, y up, metres). Its lowest toe (cm), per side
    the planted frames and the worst slip (mm), the clip's ground speed (mm a frame) and its worst slip."""
    runs: dict[str, list[list[tuple[int, Vec]]]] = {}
    per: dict[str, dict[str, Any]] = {}
    for side, ps in toes.items():
        idx = planted_runs([p[1] for p in ps], loop, tol)
        runs[side] = [[(i, ps[i]) for i in r] for r in idx]
        per[side] = {"low_cm": round(min(p[1] for p in ps) * 100.0, 2), "planted_frames": sum(len(r) for r in idx)}
    vels = [_line(r) for rs in runs.values() for r in rs if len(r) >= 2]
    vx, vz = _median([v[0] for v in vels]), _median([v[1] for v in vels])
    for side, rs in runs.items():
        worst = 0.0
        for run in rs:
            if len(run) < 2:
                continue
            v = _line(run)
            q = [(p[0] - v[0] * i, p[2] - v[1] * i) for i, p in run]
            span = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a in q for b in q)
            drift = math.hypot(v[0] - vx, v[1] - vz) * (len(run) - 1)
            worst = max(worst, span, drift)
        per[side]["slip_mm"] = round(worst * 1000.0, 1)
    return {"toe_low_cm": min(p["low_cm"] for p in per.values()),
            "ground_mm_per_frame": round(math.hypot(vx, vz) * 1000.0, 1),
            "slip_mm": max(p["slip_mm"] for p in per.values()), "per": per}


def glb_contact(path, clips: Sequence[str] | None = None) -> dict[str, dict[str, Any]]:
    """Every clip of a GLB (or only `clips`), by set name; a clip named *_Loop is a loop."""
    from . import _alien_posture as A
    gltf, blob = A.R.read_glb(path)
    rig = A.Rig(gltf)
    out: dict[str, dict[str, Any]] = {}
    for anim in gltf.get("animations", []):
        name = A.P.set_name(anim["name"])
        if clips and name not in clips:
            continue
        ws = [rig.fk(f) for f in A.decode(gltf, blob, anim, rig)[1]]
        out[name] = clip_contact({s: [w[f"{s}Toes"][0] for w in ws] for s in SIDES}, name.endswith("_Loop"))
    return out


def table(rows: dict[str, dict[str, dict[str, Any]]]) -> str:
    """Markdown: per clip, per GLB its lowest toe (cm) and worst slip (mm)."""
    names = list(rows)
    clips = sorted({c for r in rows.values() for c in r})
    out = ["| clip | " + " | ".join(f"{n} toe cm / slip mm" for n in names) + " |",
           "|---|" + "---|" * len(names)]
    for c in clips:
        cells = [f"{rows[n][c]['toe_low_cm']} / {rows[n][c]['slip_mm']}" if c in rows[n] else "-" for n in names]
        out.append(f"| {c} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"
