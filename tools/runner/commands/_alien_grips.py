"""The H1 grips on a package's baked keys (art #419, M8), plain Python: a packaged alien GLB's listed clips with their
finger bones set to the hand shapes of Hands H1 (art #196: `tools/blender/anim_sets/alien_hands.toml`,
`alien_hands_math`), optionally the trunk turned to face forward and the hands held apart, every other byte of the
model kept.

The M8 visual review found `Talk_Upper` with crooked, hooked fingers that partly fuse, hands that touch each other and
an upper body turned 13-18 degrees to the right. The chameleon package's GLB was recovered from a review page made
before Hands H1 (its build inputs were lost with D:, docs/research/2026-11-18-d-loss.md): its clips carry the older
finger cap (`finger_cap_deg`, art #196 A3), the mocap's fingers held at most 22-50 degrees per joint. In
`Talk_Upper` (34) a source fist became three equal bends (a hook, the tip curled as hard as the root), the left index
stayed straight all clip long while the other fingers curled 100 degrees, the proximal joints kept 10-12 degrees of
sideways and twist (neighbouring fingers lean into each other) and a joint leaving the cap dropped up to 12 degrees in
one key. H1 is the hand design made for this: each clip's finger bones take one grip per hand (or keyed grips) from
`alien_hands.toml` (`relaxed` for Talk, the curl growing from the index to the outer finger, the tips nearly
straight). The Blender side (`tools/blender/alien_hands.py`) needs the lost build's inputs; this applies the same
grips to the package's own baked keys (`_alien_posture`'s `Rig`, `decode` and `encode`). The rig's finger bones are
Blender's (each bone's Y along it, the curl about its X), so `alien_hands_math.keyed` and `grip_pose` give the local
rotations directly: rest times the grip's basis rotation.

Per listed clip, in this order:
- `face_forward` (on request): the Hips turned about the vertical by the clip's mean yaw from the rest's forward, the
  Spine by what is left of the shoulders' yaw, both once for the whole clip (its own sway stays); the legs solved
  again so each ankle and foot stays where and as it was and each knee bends the way it did
  (`_alien_posture.solve_leg`).
- `grips`: every finger bone of both hands (the five chains, the thumb's too) from the clip's H1 plan
  (`alien_hands_math.clip_plan`: the first `[clips]` pattern of `alien_hands.toml` matching the clip, else its
  default grip), keyed grips turned between their keys (slerp by key; H1 in Blender eased them on BEZIER curves).
- `hands_apart` (on request, loops only): where the two hands' finger chains (the joints' axes, `hand_gap`) come
  closer than `hands_gap_cm`, both upper arms turn outward about the vertical (the elbows and hands swing apart in
  front of the body) by the least angle (a grid of 0.5 degrees) that opens the gap, eased over `abduct_reach` keys
  each side (a running maximum, then a mean); a key that needs more than `abduct_max_deg` stops the run. Turning them
  up and out about the body's forward instead took up to 20 degrees where the forearms point forward; about the
  vertical 6.5 degrees.

Everything else stays: the arms' own motion, the neck and head (they follow the trunk's turn) and every clip not
listed. Tested in `tools/tests/test_alien_grips.py`; docs/animations.md, "The H1 grips on the package (M8)".
"""

from __future__ import annotations

import math
import sys
import tomllib
from pathlib import Path
from typing import Any

from . import _alien_posture as A

BLENDER = Path(__file__).resolve().parents[2] / "blender"
if str(BLENDER) not in sys.path:
    sys.path.insert(0, str(BLENDER))
import alien_hands_math as HM  # noqa: E402  (pure Python, no bpy)

SIDES = ("Left", "Right")
FINGERS = ("Index", "Middle", "Ring", "Little")
SEGMENTS = ("Proximal", "Intermediate", "Distal")
KEYS = {"face_forward", "hands_gap_cm", "abduct_max_deg", "abduct_reach"}
DEFAULTS: dict[str, Any] = {"face_forward": False, "hands_gap_cm": 0.0, "abduct_max_deg": 15.0, "abduct_reach": 3}
ABDUCT_STEP = 0.5  # degrees per step of the upper arms' search
# A loop's last key is its first again, within these (the package's Talk_Upper closes within 0.42 degrees, its left
# upper arm); the edited loop closes exactly: its last key is written as its first
SEAM_DEG = 1.0
SEAM_M = 0.001


# ---- measures -------------------------------------------------------------------------------------------------------

def bend_axes(rig: A.Rig, clips: list[list[dict]]) -> dict[str, A.Vec]:
    """Per finger joint (thumbs too) its bend axis in its own rest frame: the axis of its largest turn from rest over
    every key of `clips` (the package's fists curl the fingers about their bend, each bone's X)."""
    out: dict[str, A.Vec] = {}
    for side in SIDES:
        for bone in HM.finger_bones(side):
            best, axis = -1.0, (1.0, 0.0, 0.0)
            for frames in clips:
                for fr in frames:
                    d = A.q_mul(A.q_inv(rig.rest[bone][1]), fr[bone][1])
                    d = d if d[3] >= 0 else tuple(-x for x in d)
                    s = A.length(d[:3])
                    if s > best and s > 1e-6:
                        best, axis = s, A.unit(d[:3])
            out[bone] = axis
    return out


def bend_deg(rig: A.Rig, frame: dict[str, list], n: str, axis: A.Vec) -> float:
    """A joint's signed turn from rest about `axis` (the twist part of a swing-twist split, degrees)."""
    d = A.q_mul(A.q_inv(rig.rest[n][1]), frame[n][1])
    d = d if d[3] >= 0 else tuple(-x for x in d)
    return 2.0 * math.degrees(math.atan2(A.dot(d[:3], axis), d[3]))


def off_axis_deg(rig: A.Rig, frame: dict[str, list], n: str, axis: A.Vec) -> float:
    """How far a joint's turn from rest is off its bend axis (the swing part, degrees)."""
    d = A.q_mul(A.q_inv(rig.rest[n][1]), frame[n][1])
    twist = A.q_axis(axis, bend_deg(rig, frame, n, axis))
    swing = A.q_mul(d, A.q_inv(twist))
    return 2.0 * math.degrees(math.acos(min(1.0, abs(swing[3]))))


def chain(w: dict, side: str, finger: str) -> list[A.Vec]:
    """A digit's joints from its root to a tip as far past the last joint as the last bone is long."""
    pts = [w[b][0] for b in (side + finger + seg for seg in HM.CHAINS[finger]) if b in w]
    return pts + [A.add(pts[-1], A.sub(pts[-1], pts[-2]))]


def _seg_gap(p: A.Vec, q: A.Vec, r: A.Vec, s: A.Vec) -> float:
    """The least distance between the segments pq and rs."""
    d1, d2, d0 = A.sub(q, p), A.sub(s, r), A.sub(p, r)
    a, e, f = A.dot(d1, d1), A.dot(d2, d2), A.dot(d2, d0)
    b, c = A.dot(d1, d2), A.dot(d1, d0)
    den = a * e - b * b
    t = min(1.0, max(0.0, (b * f - c * e) / den)) if den > 1e-12 else 0.0
    u = (b * t + f) / e if e > 1e-12 else 0.0
    if u < 0.0 or u > 1.0:
        u = min(1.0, max(0.0, u))
        t = min(1.0, max(0.0, (b * u - c) / a)) if a > 1e-12 else 0.0
    return A.length(A.sub(A.add(p, A.scale(d1, t)), A.add(r, A.scale(d2, u))))


def _poly_gap(c1: list[A.Vec], c2: list[A.Vec]) -> float:
    return min(_seg_gap(c1[i], c1[i + 1], c2[j], c2[j + 1]) for i in range(len(c1) - 1) for j in range(len(c2) - 1))


def hand_gap(w: dict) -> float:
    """The least distance (m) between any finger or thumb chain of the left hand and any of the right."""
    left = [chain(w, "Left", f) for f in FINGERS + ("Thumb",)]
    right = [chain(w, "Right", f) for f in FINGERS + ("Thumb",)]
    return min(_poly_gap(a, b) for a in left for b in right)


def finger_gap(w: dict, side: str) -> float:
    """The least distance (m) between neighbouring fingers' chains past their roots (index to little)."""
    return min(_poly_gap(chain(w, side, FINGERS[i])[1:], chain(w, side, FINGERS[i + 1])[1:]) for i in range(3))


def yaw_deg(v: A.Vec, rest: A.Vec) -> float:
    """The signed turn about the vertical from `rest` to `v` (both horizontal, degrees)."""
    return math.degrees(math.atan2(A.dot(A.cross(rest, v), A.UP), A.dot(rest, v)))


def _line(w: dict, a: str, b: str) -> A.Vec:
    return A.horizontal(A.sub(w[b][0], w[a][0]))


def trunk_yaw(rest_w: dict, w: dict) -> tuple[float, float]:
    """The hips' and the shoulders' yaw from rest (degrees): the line from the left joint to the right."""
    return (yaw_deg(_line(w, "LeftUpperLeg", "RightUpperLeg"), _line(rest_w, "LeftUpperLeg", "RightUpperLeg")),
            yaw_deg(_line(w, "LeftUpperArm", "RightUpperArm"), _line(rest_w, "LeftUpperArm", "RightUpperArm")))


def measure(rig: A.Rig, frames: list[dict], axes: dict[str, A.Vec]) -> dict[str, Any]:
    """A clip's hands and trunk over every key (a loop's closing key, a copy of its first, counted too): the hips'
    and shoulders' mean and largest yaw from rest, the least gap between the hands (cm, its key), per hand the least
    gap between neighbouring fingers, the most backward bend of a finger joint, the most a finger's tip bends past
    its middle joint (a hook), the largest bend change between keys and the largest off-axis turn of a finger joint
    (thumbs left out of the last four)."""
    rest_w = rig.fk({n: list(v) for n, v in rig.rest.items()})
    ws = [rig.fk(f) for f in frames]
    yaws = [trunk_yaw(rest_w, w) for w in ws]
    gaps = [hand_gap(w) for w in ws]
    out: dict[str, Any] = {
        "hips_yaw_deg": round(sum(y[0] for y in yaws) / len(yaws), 1),
        "shoulders_yaw_deg": round(sum(y[1] for y in yaws) / len(yaws), 1),
        "shoulders_yaw_max_deg": round(max(abs(y[1]) for y in yaws), 1),
        "hands_gap_cm": round(min(gaps) * 100, 1), "hands_gap_key": gaps.index(min(gaps))}
    for side in SIDES:
        backward = hook = step = off = 0.0
        for f in FINGERS:
            names = [side + f + seg for seg in SEGMENTS]
            prev: list[float] | None = None
            for fr in frames:
                b = [bend_deg(rig, fr, n, axes[n]) for n in names]
                backward = max(backward, -min(b))
                hook = max(hook, b[2] - b[1])
                off = max(off, max(off_axis_deg(rig, fr, n, axes[n]) for n in names))
                if prev is not None:
                    step = max(step, max(abs(x - y) for x, y in zip(b, prev)))
                prev = b
        out[side] = {"finger_gap_cm": round(min(finger_gap(w, side) for w in ws) * 100, 2),
                     "backward_deg": round(backward, 1), "hook_deg": round(hook, 1), "bend_step_deg": round(step, 1),
                     "off_axis_deg": round(off, 1)}
    return out


# ---- edits ----------------------------------------------------------------------------------------------------------

def face_forward(rig: A.Rig, keys: list[dict]) -> tuple[float, float]:
    """In place: the Hips turned back by the keys' mean hip yaw, the Spine by what is left of the shoulders' mean yaw,
    the legs solved again to their ankles and feet as they were, each knee bending the way it did. Returns the two
    turns (degrees)."""
    rest_w = rig.fk({n: list(v) for n, v in rig.rest.items()})
    before = [rig.fk(f) for f in keys]
    hips = -sum(trunk_yaw(rest_w, w)[0] for w in before) / len(before)
    for f, w in zip(keys, before):
        A._turn_world(rig, f, w, "Hips", A.q_axis(A.UP, hips))
    spine = -sum(trunk_yaw(rest_w, rig.fk(f))[1] for f in keys) / len(keys)
    for f, w0 in zip(keys, before):
        A._turn_world(rig, f, rig.fk(f), "Spine", A.q_axis(A.UP, spine))
        for side in SIDES:
            A.solve_leg(rig, f, side, w0[side + "Foot"][0], w0[side + "Foot"][1], _knee_way(w0, side))
            w = rig.fk(f)
            f[side + "Toes"][1] = A.q_norm(A.q_mul(A.q_inv(w[side + "Foot"][1]), w0[side + "Toes"][1]))
    return hips, spine


def _slerp(a: A.Quat, b: A.Quat, t: float) -> A.Quat:
    if A.dot(a, b) < 0.0:
        b = tuple(-x for x in b)
    d = min(1.0, A.dot(a, b))
    th = math.acos(d)
    if th < 1e-6:
        return A.q_norm(tuple(x + (y - x) * t for x, y in zip(a, b)))
    s = math.sin(th)
    return A.q_norm(tuple(x * math.sin((1.0 - t) * th) / s + y * math.sin(t * th) / s for x, y in zip(a, b)))


def _at(rows: list[tuple[int, tuple]], k: int) -> A.Quat:
    """A keyed bone's basis rotation at key `k` (rows: (frame, (w, x, y, z)), rising), as x, y, z, w."""
    def xyzw(q: tuple) -> A.Quat:
        return (q[1], q[2], q[3], q[0])
    if k <= rows[0][0]:
        return xyzw(rows[0][1])
    for (f0, q0), (f1, q1) in zip(rows, rows[1:]):
        if f0 <= k <= f1:
            return _slerp(xyzw(q0), xyzw(q1), (k - f0) / (f1 - f0) if f1 > f0 else 1.0)
    return xyzw(rows[-1][1])


def grips(rig: A.Rig, keys: list[dict], cfg: dict, name: str) -> str:
    """In place: every finger bone of both hands set to the clip's H1 plan, over keys 0 .. len(keys) - 1. Returns the
    `[clips]` pattern the clip took (or "default")."""
    found = HM.clip_plan(cfg, name)
    if found is None:
        raise ValueError(f"{name}: skipped by alien_hands.toml ([set] skip), it has no grip")
    pattern, plan = found
    for side in SIDES:
        for bone, rows in HM.keyed(cfg, plan[side], side, (0, len(keys) - 1)).items():
            if bone not in rig.index:
                raise ValueError(f"{name}: the rig has no finger bone {bone}")
            for k, fr in enumerate(keys):
                fr[bone][1] = A.q_norm(A.q_mul(rig.rest[bone][1], _at(rows, k)))
    return pattern


def _loop_mean(values: list[float], reach: int) -> list[float]:
    n = len(values)
    return [sum(values[(k + d) % n] for d in range(-reach, reach + 1)) / (2 * reach + 1) for k in range(n)]


def _abduct(rig: A.Rig, frame: dict[str, list], axis: A.Vec, deg: float) -> dict[str, list]:
    """A copy of `frame` with the left upper arm turned by `deg` about `axis` (world) and the right by `-deg`."""
    fr = {n: list(v) for n, v in frame.items()}
    for side, sign in (("Left", 1.0), ("Right", -1.0)):
        A._turn_world(rig, fr, rig.fk(fr), side + "UpperArm", A.q_axis(axis, sign * deg))
    return fr


def _outward(rig: A.Rig, frame: dict[str, list]) -> A.Vec:
    """The vertical signed so that a positive turn of the left upper arm (and a negative of the right) moves the
    hands apart."""
    w = rig.fk(frame)
    gap = A.length(A.sub(w["LeftHand"][0], w["RightHand"][0]))
    w2 = rig.fk(_abduct(rig, frame, A.UP, 5.0))
    return A.UP if A.length(A.sub(w2["LeftHand"][0], w2["RightHand"][0])) > gap else A.scale(A.UP, -1.0)


def _knee_way(w: dict, side: str) -> A.Vec | None:
    """The way a leg's knee points off its hip-ankle line, square to it (None for a straight leg)."""
    hip, ankle = w[side + "UpperLeg"][0], w[side + "Foot"][0]
    line = A.unit(A.sub(ankle, hip))
    off = A.sub(w[side + "LowerLeg"][0], hip)
    off = A.sub(off, A.scale(line, A.dot(off, line)))
    size = A.length(off)
    return A.scale(off, 1.0 / size) if size > 1e-4 else None


def hands_apart(rig: A.Rig, keys: list[dict], s: dict[str, Any]) -> list[float]:
    """In place, on a loop's keys (the closing key left out): both upper arms turned outward where the hands come too
    close (see the module's doc). Returns each key's turn (degrees)."""
    need = []
    for fr in keys:
        axis = _outward(rig, fr)
        deg = 0.0
        while hand_gap(rig.fk(_abduct(rig, fr, axis, deg))) * 100 < s["hands_gap_cm"]:
            if deg >= s["abduct_max_deg"]:
                raise ValueError(f"key {len(need)}: the hands are under {s['hands_gap_cm']} cm apart with the arms "
                                 f"turned out abduct_max_deg ({s['abduct_max_deg']})")
            deg += ABDUCT_STEP
        need.append(deg)
    reach, n = int(s["abduct_reach"]), len(need)
    peak = [max(need[(k + d) % n] for d in range(-reach, reach + 1)) for k in range(n)]
    turn = _loop_mean(peak, reach)
    for k, fr in enumerate(keys):
        if turn[k] > 0.0:
            keys[k] = _abduct(rig, fr, _outward(rig, fr), turn[k])
    return [round(t, 2) for t in turn]


def edit(rig: A.Rig, frames: list[dict], cfg: dict, name: str, s: dict[str, Any]) -> tuple[list[dict], dict]:
    """A clip's keys (a loop's last one its first again) with the edits of the module's doc; returns the new keys and
    the log."""
    s = {**DEFAULTS, **s}
    loop = name.endswith("_Loop")
    if loop and any(A.q_angle(frames[0][n][1], frames[-1][n][1]) > SEAM_DEG
                    or A.length(A.sub(frames[0][n][0], frames[-1][n][0])) > SEAM_M for n in rig.index):
        raise ValueError(f"{name}: not a closed loop: the last key is not the first")
    keys = [{n: list(v) for n, v in f.items()} for f in frames]
    log: dict[str, Any] = {}
    if s["face_forward"]:
        hips, spine = face_forward(rig, keys)
        log["hips_turn_deg"], log["spine_turn_deg"] = round(hips, 1), round(spine, 1)
    log["grip"] = grips(rig, keys, cfg, name)
    if loop:
        body = keys[:-1]
        if s["hands_gap_cm"] > 0.0:
            turn = hands_apart(rig, body, s)
            log["abduct_max_deg"], log["abducted_keys"] = max(turn), sum(1 for t in turn if t > 0.0)
        keys = body + [{n: list(v) for n, v in body[0].items()}]
    return keys, log


# ---- the run --------------------------------------------------------------------------------------------------------

def settings(path: Path) -> dict[str, dict[str, Any]]:
    """Per clip its keys: `[defaults]` under every `[clips.<name>]` (only the listed clips are edited)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = data.get("defaults", {})
    out = {}
    for name, keys in data.get("clips", {}).items():
        merged = {**DEFAULTS, **base, **keys}
        bad = set(merged) - KEYS
        if bad:
            raise ValueError(f"{path.name} [clips.{name}]: unknown keys {sorted(bad)}")
        if merged["hands_gap_cm"] > 0.0 and not name.endswith("_Loop"):
            raise ValueError(f"{path.name} [clips.{name}]: hands_gap_cm only on looping clips (named *_Loop)")
        out[name] = merged
    return out


def run(src: Path, dst: Path, settings_path: Path, hands_path: Path = HM.DATA) -> dict[str, Any]:
    gltf, blob = A.R.read_glb(src)
    rig = A.Rig(gltf)
    per = settings(settings_path)
    cfg = HM.load(hands_path)
    anims = {A.P.set_name(a["name"]): a for a in gltf.get("animations", [])}
    missing = sorted(set(per) - set(anims))
    if missing:
        raise ValueError(f"no such clips in {src.name}: {missing}")
    axes = bend_axes(rig, [A.decode(gltf, blob, a, rig)[1] for a in anims.values()])
    out = bytearray(blob)
    report: dict[str, Any] = {"source": src.as_posix(), "settings": per, "clips": {}}
    for name, anim in anims.items():
        if name not in per:
            continue
        times, frames = A.decode(gltf, blob, anim, rig)
        new, log = edit(rig, frames, cfg, name, per[name])
        report["clips"][name] = {"keys": len(times), "before": measure(rig, frames, axes),
                                 "after": measure(rig, new, axes), "log": log,
                                 "changed": A.encode(gltf, out, anim, rig, times, frames, new)}
    g, b, _ = A.P.clean(gltf, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(A.P.glb_bytes(g, b))
    return report


def table(report: dict[str, Any]) -> str:
    rows = ["| clip | grip | hips / shoulders yaw (deg) | hands' least gap (cm, key) | finger gap L / R (cm) | "
            "backward L / R (deg) | hook L / R (deg) | bend step L / R (deg) | off-axis L / R (deg) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for name, r in report["clips"].items():
        for when in ("before", "after"):
            m = r[when]
            rows.append(f"| {name} {when} | {r['log']['grip'] if when == 'after' else ''} | {m['hips_yaw_deg']} / "
                        f"{m['shoulders_yaw_deg']} | {m['hands_gap_cm']} (k{m['hands_gap_key']}) | " + " | ".join(
                            f"{m['Left'][k]} / {m['Right'][k]}"
                            for k in ("finger_gap_cm", "backward_deg", "hook_deg", "bend_step_deg", "off_axis_deg"))
                        + " |")
    return "\n".join(rows) + "\n"
