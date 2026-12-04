"""The swing keys' ease (art #417, M8), plain Python: a packaged alien GLB's run clips with the swing legs' outlier keys
eased, every other byte of the model kept.

The M8 visual review measured the runs at 120 Hz in the game: at key 5 (the left leg) and key 16 (the right) of
`Jog_Fwd`, its diagonals and the strafes built from it, the swing knee, ankle or toe reverses by 130-142 degrees within
one 24 fps key at speed. Just after the toe leaves the floor the foot goes back 5-10 cm in one key, forward 6-7 cm in
the next, then back again for four keys before the swing: a flick a still frame does not show. The keys came that way
from the lost build (docs/research/2026-11-18-d-loss.md), so like the posture edit this works on the package's own
baked keys (`_alien_posture`'s `Rig`, `decode` and `encode`).

`ease` takes one looping clip and, per leg, the key where a knee (`LowerLeg`), ankle (`Foot`) or toe (`Toes`) joint
turns most between the step into the key and the step out of it, both faster than `speed_min_m_s`. While that turn is
over `turn_max_deg` the key's leg chain (`UpperLeg`, `LowerLeg`, `Foot`, `Toes`, local rotations) moves toward the
halfway pose of its two neighbours (slerp), and so may one neighbouring key where the foot is not down, first, toward
the halfway pose of its own neighbours: the least total share (a grid of 0.05) that brings every turn near the key to
`target_deg` or under and keeps every velocity change near it (`velocity_change`: a joint's step out of a key less its
step into it, m/s) at or under the larger of its own before and the clip's largest elsewhere. Easing the flick key
alone braked the foot just after toe-off harder than anywhere else in the clip (the review's finding: the toe from 6.5
to 1.8 m/s in one key); the neighbour's share spreads that brake. "Near" is the key and the two keys on each side. The
turns that count are those of every joint that moved faster than `speed_min_m_s` both ways before the move, measured
at any speed after it: the ease lowers the turn itself, and a step slowed under the gate hides nothing. A key whose
bounds are out of reach takes the shares that come closest (the least ratio of a turn or a velocity change to its
bound), once. A key where that foot is down (its ankle or `Toes` joint within `down_cm` of its lowest in the clip) is
never moved: the contacts, the planted feet and their speeds that the game compensates (prime-game
`CharacterProfile.alien()`) stay, as do the Hips, the trunk, the arms and every key not named in the report (within
float rounding: `encode` writes every key of a changed channel back). `measure` counts every key, contacts too.
Tested in `tools/tests/test_alien_swing.py`; docs/animations.md, "The swing keys (M8)".
"""

from __future__ import annotations

import math
import tomllib
from pathlib import Path
from typing import Any

from . import _alien_posture as A

CHAIN = ("UpperLeg", "LowerLeg", "Foot", "Toes")  # the leg's bones whose rotations an eased key moves
JOINTS = ("LowerLeg", "Foot", "Toes")  # the joints whose paths are measured: the knee, the ankle, the ball of the foot
SIDES = ("Left", "Right")
KEYS = {"turn_max_deg", "target_deg", "speed_min_m_s", "down_cm"}
DEFAULTS = {"turn_max_deg": 90.0, "target_deg": 85.0, "speed_min_m_s": 1.0, "down_cm": 3.0}
GRID = 20  # shares tried per moved key: 0, 0.05 .. 1
NEAR = 2  # the keys on each side of an eased key whose turns and velocity changes are bounded


def slerp(a: A.Quat, b: A.Quat, t: float) -> A.Quat:
    """`a` turned toward `b` by the share `t` (normalised lerp on the near hemisphere: neighbouring keys are close)."""
    if A.dot(a, b) < 0.0:
        b = tuple(-x for x in b)
    return A.q_norm(tuple(x * (1.0 - t) + y * t for x, y in zip(a, b)))


def joint_turns(ws: list[dict], fps: float, side: str, k: int) -> list[tuple[float, str, float, float]]:
    """At key `k` of a closed loop (`ws`: each key's FK, the closing key left out), per knee, ankle and toe joint of
    `side`: its turn (degrees) between the step into the key and the step out of it, the joint, both steps' speeds
    (m/s)."""
    n = len(ws)
    out = []
    for j in JOINTS:
        b = side + j
        p0, p1, p2 = ws[(k - 1) % n][b][0], ws[k % n][b][0], ws[(k + 1) % n][b][0]
        a, c = A.sub(p1, p0), A.sub(p2, p1)
        la, lc = A.length(a), A.length(c)
        deg = math.degrees(math.acos(max(-1.0, min(1.0, A.dot(a, c) / (la * lc))))) if la > 0.0 and lc > 0.0 else 0.0
        out.append((deg, b, la * fps, lc * fps))
    return out


def turns(ws: list[dict], fps: float, side: str, speed_min: float) -> list[tuple[float, str, float, float]]:
    """Per key, the largest of `joint_turns` where both steps are faster than `speed_min` (0 where none is)."""
    return [max([x for x in joint_turns(ws, fps, side, k) if x[2] > speed_min and x[3] > speed_min],
                default=(0.0, "", 0.0, 0.0)) for k in range(len(ws))]


def down_keys(ws: list[dict], side: str, down_cm: float) -> list[bool]:
    """Per key whether `side`'s foot is down: its ankle (`Foot` joint) or its `Toes` joint within `down_cm` of its
    lowest in the clip (a contact, docs/animations.md's measure; the key before a landing is one by its ankle)."""
    down = [False] * len(ws)
    for j in ("Foot", "Toes"):
        ys = [w[side + j][0][1] for w in ws]
        lo = min(ys)
        down = [d or y <= lo + down_cm / 100.0 for d, y in zip(down, ys)]
    return down


def velocity_change(ws: list[dict], fps: float, bone: str, k: int) -> float:
    """At key `k` of a closed loop, how much the joint at `bone`'s head changes its velocity (m/s): its step out of the
    key less its step into it."""
    n = len(ws)
    p0, p1, p2 = ws[(k - 1) % n][bone][0], ws[k % n][bone][0], ws[(k + 1) % n][bone][0]
    return A.length(A.sub(A.sub(p2, p1), A.sub(p1, p0))) * fps


def ease(rig: A.Rig, frames: list[dict], fps: float, s: dict[str, Any]) -> tuple[list[dict], list[dict[str, Any]]]:
    """A closed loop's keys (`frames`, the last one the first again) with its swing legs' outlier keys eased; returns
    the new keys and one row per eased key (side, key, the turn before, the shares moved). See the module's doc."""
    s = {**DEFAULTS, **s}
    if any(abs(x - y) > 1e-6 for n in rig.index for k in (0, 1) for x, y in zip(frames[0][n][k], frames[-1][n][k])):
        raise ValueError("not a closed loop: the last key is not the first")
    keys = [{n: list(v) for n, v in f.items()} for f in frames[:-1]]
    n = len(keys)
    log: list[dict[str, Any]] = []
    for side in SIDES:
        down = down_keys([rig.fk(f) for f in keys], side, s["down_cm"])
        bones = [side + j for j in CHAIN]
        spent: set[int] = set()  # keys whose bounds were out of reach: eased once, as close as they come
        for _ in range(n):
            ws = [rig.fk(f) for f in keys]
            row = turns(ws, fps, side, s["speed_min_m_s"])
            free = [(row[k][0], k) for k in range(n) if not down[k] and k not in spent]
            worst, k = max(free) if free else (0.0, 0)
            if worst <= s["turn_max_deg"]:
                break
            near = [(k + d) % n for d in range(-NEAR, NEAR + 1)]
            # the bounds: the turns of every joint that moved faster than `speed_min_m_s` both ways before the move,
            # at any speed after it (slowing a step under the gate hides nothing), and each velocity change near the
            # key no more than its own before or the clip's largest elsewhere, whichever is larger
            counted = [(q, i) for q in near for i, x in enumerate(joint_turns(ws, fps, side, q))
                       if x[2] > s["speed_min_m_s"] and x[3] > s["speed_min_m_s"]]
            cap = {}
            for j in JOINTS:
                elsewhere = max(velocity_change(ws, fps, side + j, q) for q in range(n) if q not in near)
                for q in near:
                    cap[j, q] = max(elsewhere, velocity_change(ws, fps, side + j, q), 1e-9)

            def at(m: int | None, a: float, b: float) -> list[dict]:
                out = list(keys)
                if m is not None:  # the neighbour first, toward its own neighbours' halfway pose
                    out[m] = {**keys[m], **{x: [keys[m][x][0], slerp(keys[m][x][1], slerp(
                        keys[m - 1][x][1], keys[(m + 1) % n][x][1], 0.5), a)] for x in bones}}
                out[k] = {**keys[k], **{x: [keys[k][x][0], slerp(keys[k][x][1], slerp(
                    out[k - 1][x][1], out[(k + 1) % n][x][1], 0.5), b)] for x in bones}}
                return out

            def ratio(m: int | None, a: float, b: float) -> float:
                f = at(m, a, b)
                w = list(ws)
                for q in {k, m} - {None}:
                    w[q] = rig.fk(f[q])
                t = max([joint_turns(w, fps, side, q)[i][0] for q, i in counted], default=0.0) / s["target_deg"]
                return max(t, max(velocity_change(w, fps, side + j, q) / cap[j, q] for j in JOINTS for q in near))

            tried = []
            for m in [None] + [(k + d) % n for d in (-1, 1) if not down[(k + d) % n]]:
                for ai in range(GRID + 1 if m is not None else 1):
                    for bi in range(GRID + 1):
                        a, b = ai / GRID, bi / GRID
                        r = ratio(m, a, b)
                        # in reach: the least total share (then the least ratio); else the least ratio
                        tried.append((r > 1.0, a + b if r <= 1.0 else r, r, a, b, -1 if m is None else m))
            out_of_reach, _, r, a, b, m1 = min(tried)
            m = None if m1 < 0 else m1
            if out_of_reach:
                spent.add(k)
            before = {q: rig.fk(keys[q])[side + "Foot"][0] for q in {k, m} - {None}}
            keys = at(m, a, b)
            moved = {q: round(A.length(A.sub(rig.fk(keys[q])[side + "Foot"][0], p)) * 100, 1)
                     for q, p in before.items()}
            log.append({"side": side, "key": k, "joint": row[k][1], "turn_deg": round(worst, 1),
                        "speeds_m_s": [round(row[k][2], 2), round(row[k][3], 2)], "share": b,
                        "ankle_moved_cm": moved[k],
                        "with_key": m, "with_share": a if m is not None else 0.0,
                        "with_ankle_moved_cm": moved.get(m, 0.0) if m is not None else 0.0,
                        "bound_ratio": round(r, 3), "in_reach": not out_of_reach})
    return keys + [keys[0]], log


def measure(rig: A.Rig, frames: list[dict], fps: float, s: dict[str, Any]) -> dict[str, Any]:
    """A closed loop's worst leg turns at speed (`speed_min_m_s`): per side the largest turn at any key, contacts
    included, its key and joint, every key over `turn_max_deg`, and the largest velocity change (any key, any of the
    three joints), its key and joint."""
    s = {**DEFAULTS, **s}
    ws = [rig.fk(f) for f in frames[:-1]]
    out: dict[str, Any] = {}
    for side in SIDES:
        row = turns(ws, fps, side, s["speed_min_m_s"])
        free = [(row[k][0], k) for k in range(len(ws))]
        worst, k = max(free) if free else (0.0, 0)
        dv = max((velocity_change(ws, fps, side + j, q), q, side + j) for j in JOINTS for q in range(len(ws)))
        out[side] = {"worst_deg": round(worst, 1), "key": k, "joint": row[k][1],
                     "over": [k2 for t, k2 in sorted(free, reverse=True) if t > s["turn_max_deg"]],
                     "worst_dv_m_s": round(dv[0], 2), "dv_key": dv[1], "dv_joint": dv[2]}
    return out


def settings(path: Path) -> dict[str, dict[str, Any]]:
    """Per clip its keys: `[defaults]` under every `[clips.<name>]` (only the listed clips are eased)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = data.get("defaults", {})
    out = {}
    for name, keys in data.get("clips", {}).items():
        merged = {**base, **keys}
        bad = set(merged) - KEYS
        if bad:
            raise ValueError(f"{path.name} [clips.{name}]: unknown keys {sorted(bad)}")
        if not name.endswith("_Loop"):
            raise ValueError(f"{path.name} [clips.{name}]: only looping clips (named *_Loop) are eased")
        out[name] = merged
    return out


def run(src: Path, dst: Path, settings_path: Path) -> dict[str, Any]:
    gltf, blob = A.R.read_glb(src)
    rig = A.Rig(gltf)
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
        fps = round((len(times) - 1) / (times[-1] - times[0]))
        new, log = ease(rig, frames, fps, per[name])
        report["clips"][name] = {"fps": fps, "keys": len(times) - 1, "before": measure(rig, frames, fps, per[name]),
                                 "after": measure(rig, new, fps, per[name]), "eased": log,
                                 "changed": A.encode(gltf, out, anim, rig, times, frames, new)}
    g, b, _ = A.P.clean(gltf, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(A.P.glb_bytes(g, b))
    return report


def table(report: dict[str, Any]) -> str:
    rows = ["| clip | worst turn before (L / R, key) | after | worst velocity change before (L / R, m/s) | after | "
            "eased keys (side key: turn -> share, ankle cm; + the neighbour key: share, ankle cm) |",
            "|---|---|---|---|---|---|"]
    for name, r in report["clips"].items():
        b, a = r["before"], r["after"]
        eased = ", ".join(f"{e['side'][0]}{e['key']}: {e['turn_deg']} -> {e['share']}, {e['ankle_moved_cm']}"
                          + (f" + k{e['with_key']}: {e['with_share']}, {e['with_ankle_moved_cm']}"
                             if e["with_key"] is not None else "") + ("" if e["in_reach"] else " (out of reach)")
                          for e in r["eased"]) or "none"
        rows.append(f"| {name} | {b['Left']['worst_deg']} (k{b['Left']['key']}) / {b['Right']['worst_deg']} "
                    f"(k{b['Right']['key']}) | {a['Left']['worst_deg']} / {a['Right']['worst_deg']} | "
                    f"{b['Left']['worst_dv_m_s']} (k{b['Left']['dv_key']}) / {b['Right']['worst_dv_m_s']} "
                    f"(k{b['Right']['dv_key']}) | {a['Left']['worst_dv_m_s']} (k{a['Left']['dv_key']}) / "
                    f"{a['Right']['worst_dv_m_s']} (k{a['Right']['dv_key']}) | {eased} |")
    return "\n".join(rows) + "\n"


def left_over(report: dict[str, Any]) -> list[str]:
    """The clips and sides with a key still over `turn_max_deg` after the ease (a warning for the run)."""
    return [f"{name} {side}: keys {r['after'][side]['over']}" for name, r in report["clips"].items()
            for side in SIDES if r["after"][side]["over"]]
