"""The backpedal's feet (art #422 item 3, M8), plain Python: a packaged alien GLB's listed clips with each foot set on
the floor while it is planted and carried over it while it swings, every other byte of the model kept.

The M8 visual review saw `Jog_Bwd` shuffle: the swinging foot's sole stays 0.6-3.7 cm over the floor (the forward jog
lifts it 25 cm), so in the game the left foot reads as touching down three times a cycle (its sole within 1.5 cm of
the floor at keys 0-5, 7 and 10-11 of 14), and the planted soles sink up to 0.7 (left) and 1.2 cm (right) under it. The keys came that way from
the lost build (docs/research/2026-11-18-d-loss.md), so like the posture edit this works on the package's own baked
keys (`_alien_posture`'s `Rig`, `decode` and `encode`).

Per clip and foot (`feet`):
- the foot's sole height per key is its skinned vertices' lowest (those weighted at least half to its `Foot` and
  `Toes` bones, posed by linear blend skinning as the game draws them; the skeleton's space, whose floor is 0);
- the planted keys are the run around its lowest key (the loop wraps) whose sole is within `stance_cm` of that lowest;
  a planted key under `floor_cm` lifts to it, one over it stays;
- the swing keys (all others, in loop order from the last planted key) lift by `lift_m` * sin(pi * s), s their place
  between the planted runs (0 and 1 at them), so the lift is smooth and nothing at the contacts moves.
Each moved key's ankle goes straight up by its lift: two-bone IK on the thigh and the shin
(`_alien_posture.solve_leg`), the foot's world rotation kept, so the sole moves by exactly that lift and the toes keep
their bend. The Hips, the trunk, the arms, the other clips and every planted key not under the floor stay (within float
rounding: `encode` writes every key of a changed channel back).

`measure` reports per foot each key's sole height (cm), the planted keys, how many times a cycle the sole comes within
`touch_cm` of the floor (runs of such keys, the loop wrapping: one is a clean step) and the swing's lowest clearance.
The swing's lift adds to the key's height, so a GLB that already carries the edit would be lifted twice:
`alien_feet.check_paths` refuses the package's own keys. Tested in `tools/tests/test_alien_feet.py`; docs/animations.md,
"The backpedal's feet (M8, art #422 item 3)".
"""

from __future__ import annotations

import math
import tomllib
from pathlib import Path
from typing import Any

from . import _alien_posture as A

SIDES = ("Left", "Right")
KEYS = {"stance_cm", "floor_cm", "lift_m", "touch_cm"}
DEFAULTS = {"stance_cm": 1.5, "floor_cm": 0.0, "lift_m": 0.05, "touch_cm": 1.5}
SOLE_BONES = ("Foot", "Toes")  # a vertex weighted at least half to these of one side is that foot's
LEG_BONES = ("UpperLeg", "LowerLeg", "Foot")  # what `solve_leg` turns
BIND_TOL = 1e-4  # the skin's bind pose must be the rest pose within this (m, and per matrix entry)


class Soles:
    """Each foot's skinned vertices (rest positions and bone weights) and their lowest posed height."""

    def __init__(self, gltf: dict[str, Any], blob: bytes, rig: A.Rig):
        skel = A.R.skeleton(gltf)
        names = skel["names"]
        # the mesh's positions are read as skeleton space at rest: true only where each joint's global rest matrix
        # times its inverse bind matrix is the identity (no stray transform on the skinned node or the armature)
        ibm = A.R.accessor(gltf, blob, gltf["skins"][0]["inverseBindMatrices"])
        for n, m in zip(names, ibm):
            prod = A.R.mul(skel["global"][n], [[m[c * 4 + r] for c in range(4)] for r in range(4)])
            off = max(abs(prod[i][j] - (1.0 if i == j else 0.0)) for i in range(4) for j in range(4))
            if off > BIND_TOL:
                raise ValueError(f"the skin's bind pose is not the rest pose at {n} (off by {off:.2g}): the soles "
                                 "would be measured in the wrong space")
        self.rest_w = rig.fk({n: list(v) for n, v in rig.rest.items()})
        self.verts: dict[str, list] = {s: [] for s in SIDES}
        for node in gltf["nodes"]:
            if "mesh" not in node or "skin" not in node:
                continue
            for prim in gltf["meshes"][node["mesh"]]["primitives"]:
                a = prim["attributes"]
                rows = zip(*(A.R.accessor(gltf, blob, a[k]) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0")))
                for pos, joints, weights in rows:
                    inf = [(names[j], w) for j, w in zip(joints, weights) if w > 0.0]
                    for side in SIDES:
                        if sum(w for n, w in inf if n in (side + b for b in SOLE_BONES)) >= 0.5:
                            self.verts[side].append((pos, inf))
        for side in SIDES:
            if not self.verts[side]:
                raise ValueError(f"no skinned vertex weighted to the {side} foot")

    def lowest(self, w: dict, side: str) -> float:
        """The foot's lowest skinned vertex height (m) in the pose `w` (`Rig.fk`)."""
        turns = {}
        low = math.inf
        for pos, inf in self.verts[side]:
            y = 0.0
            for bone, wt in inf:
                if bone not in turns:
                    p0, q0 = self.rest_w[bone]
                    turns[bone] = (p0, w[bone][0], A.q_mul(w[bone][1], A.q_inv(q0)))
                p0, p1, r = turns[bone]
                y += (p1[1] + A.q_rot(r, A.sub(pos, p0))[1]) * wt
            low = min(low, y)
        return low


def soles_cm(rig: A.Rig, soles: Soles, keys: list[dict]) -> dict[str, list[float]]:
    """Per foot, each key's sole height (cm)."""
    out: dict[str, list[float]] = {s: [] for s in SIDES}
    for f in keys:
        w = rig.fk(f)
        for side in SIDES:
            out[side].append(soles.lowest(w, side) * 100.0)
    return out


def planted(lows: list[float], stance_cm: float) -> list[int]:
    """The planted keys of a closed loop (`lows`: sole heights, cm, the closing key left out): the run around the
    lowest key, wrapping, whose sole is within `stance_cm` of that lowest, in loop order."""
    n = len(lows)
    k0 = min(range(n), key=lambda k: lows[k])
    limit = lows[k0] + stance_cm
    run = [k0]
    k = (k0 - 1) % n
    while k != k0 and lows[k] <= limit and len(run) < n:
        run.insert(0, k)
        k = (k - 1) % n
    k = (k0 + 1) % n
    while k not in run and lows[k] <= limit and len(run) < n:
        run.append(k)
        k = (k + 1) % n
    return run


def touches(lows: list[float], touch_cm: float) -> int:
    """How many times a cycle the sole comes within `touch_cm` of the floor: runs of such keys, the loop wrapping."""
    n = len(lows)
    near = [y <= touch_cm for y in lows]
    if all(near):
        return 1
    return sum(1 for k in range(n) if near[k] and not near[k - 1])


def lifts(lows: list[float], s: dict[str, Any]) -> list[float]:
    """Per key the sole's lift (m): a planted key under `floor_cm` to it, a swing key by `lift_m` * sin(pi * s)."""
    n = len(lows)
    run = planted(lows, s["stance_cm"])
    out = [0.0] * n
    for k in run:
        out[k] = max(0.0, s["floor_cm"] - lows[k]) / 100.0
    swing = [(run[-1] + 1 + i) % n for i in range(n - len(run))]
    for i, k in enumerate(swing):
        out[k] = s["lift_m"] * math.sin(math.pi * (i + 1) / (len(swing) + 1))
    return out


def feet(rig: A.Rig, soles: Soles, frames: list[dict], s: dict[str, Any]) -> tuple[list[dict], dict[str, list[float]]]:
    """A closed loop's keys with each foot lifted by `lifts` (the ankle straight up, the foot's world rotation kept).
    Returns the new keys (the closing key the input's, its legs those of the new first key) and per foot each key's
    lift (m)."""
    s = {**DEFAULTS, **s}
    keys = [{n: list(v) for n, v in f.items()} for f in frames[:-1]]
    before = soles_cm(rig, soles, keys)
    moved = {side: lifts(before[side], s) for side in SIDES}
    for k, f in enumerate(keys):
        for side in SIDES:
            dy = moved[side][k]
            if dy <= 0.0:
                continue
            w = rig.fk(f)
            ankle, foot_q = w[side + "Foot"]
            A.solve_leg(rig, f, side, A.add(ankle, (0.0, dy, 0.0)), foot_q)
    last = {n: list(v) for n, v in frames[-1].items()}
    for side in SIDES:
        for b in LEG_BONES:
            last[side + b] = list(keys[0][side + b])
    return keys + [last], moved


def measure(rig: A.Rig, soles: Soles, frames: list[dict], s: dict[str, Any]) -> dict[str, Any]:
    """Per foot: each key's sole (cm), the planted keys, the planted soles' range, the touches a cycle and the swing's
    lowest clearance (cm)."""
    s = {**DEFAULTS, **s}
    lows = soles_cm(rig, soles, frames[:-1])
    out: dict[str, Any] = {}
    for side in SIDES:
        ys = lows[side]
        run = planted(ys, s["stance_cm"])
        swing = [ys[k] for k in range(len(ys)) if k not in run]
        out[side] = {"sole_cm": [round(y, 2) for y in ys], "planted": run,
                     "planted_cm": [round(min(ys[k] for k in run), 2), round(max(ys[k] for k in run), 2)],
                     "touches": touches(ys, s["touch_cm"]),
                     "swing_low_cm": round(min(swing), 2) if swing else None,
                     "swing_high_cm": round(max(swing), 2) if swing else None}
    return out


def settings(path: Path) -> dict[str, dict[str, Any]]:
    """Per clip its keys: `[defaults]` under every `[clips.<name>]` (only the listed clips are edited)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    extra = set(data) - {"defaults", "clips"}
    if extra:
        raise ValueError(f"{path.name}: unknown tables {sorted(extra)} (only [defaults] and [clips.<name>])")
    base = data.get("defaults", {})
    out = {}
    for name, keys in data.get("clips", {}).items():
        merged = {**DEFAULTS, **base, **keys}
        bad = set(merged) - KEYS
        if bad:
            raise ValueError(f"{path.name} [clips.{name}]: unknown keys {sorted(bad)}")
        if not name.endswith("_Loop"):
            raise ValueError(f"{path.name} [clips.{name}]: only looping clips (named *_Loop) are edited")
        for key in KEYS:
            v = merged[key]
            if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
                raise ValueError(f"{path.name} [clips.{name}]: {key} is a finite number of 0 or more")
        out[name] = merged
    return out


def run(src: Path, dst: Path, settings_path: Path) -> dict[str, Any]:
    gltf, blob = A.R.read_glb(src)
    rig = A.Rig(gltf)
    soles = Soles(gltf, blob, rig)
    per = settings(settings_path)
    names = {A.P.set_name(a["name"]) for a in gltf.get("animations", [])}
    missing = sorted(set(per) - names)
    if missing:
        raise ValueError(f"no such clips in {src.name}: {missing}")
    out = bytearray(blob)
    report: dict[str, Any] = {"source": src.as_posix(), "settings": per, "clips": {}}
    for anim in gltf.get("animations", []):
        name = A.P.set_name(anim["name"])
        if name not in per:
            continue
        times, frames = A.decode(gltf, blob, anim, rig)
        new, moved = feet(rig, soles, frames, per[name])
        report["clips"][name] = {"keys": len(times) - 1, "before": measure(rig, soles, frames, per[name]),
                                 "after": measure(rig, soles, new, per[name]),
                                 "lift_cm": {side: [round(v * 100.0, 2) for v in moved[side]] for side in SIDES},
                                 "changed": A.encode(gltf, out, anim, rig, times, frames, new)}
    g, b, _ = A.P.clean(gltf, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(A.P.glb_bytes(g, b))
    return report


def table(report: dict[str, Any]) -> str:
    rows = ["| clip | foot | touches a cycle before -> after | planted sole cm before -> after | swing clearance cm "
            "(lowest-highest) before -> after | lift cm per key |",
            "|---|---|---|---|---|---|"]
    for name, r in report["clips"].items():
        for side in SIDES:
            b, a = r["before"][side], r["after"][side]
            rows.append(f"| {name} | {side} | {b['touches']} -> {a['touches']} | {b['planted_cm'][0]}..{b['planted_cm'][1]}"
                        f" -> {a['planted_cm'][0]}..{a['planted_cm'][1]} | {b['swing_low_cm']}-{b['swing_high_cm']} -> "
                        f"{a['swing_low_cm']}-{a['swing_high_cm']} | {' '.join(str(v) for v in r['lift_cm'][side])} |")
    return "\n".join(rows) + "\n"
