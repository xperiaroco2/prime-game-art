"""The alien's posture edit (prime-game#1729, M8), plain Python: a packaged alien GLB's baked clips re-posed on its own
skeleton, every other byte of the model kept.

The chameleon's clip sources and build inputs were lost with D: (docs/research/2026-11-18-d-loss.md), so the edit
works on the package GLB's own keys (one key a frame, on the contract skeleton) rather than on a rebuild:

- `symmetric` (the Idle): each frame averaged with its own mirror image (left and right bones swapped, every local
  transform reflected across the body's middle plane), so the hips sit centred, the arms hang level with the same
  bends and the head looks straight ahead, while the breathing, which is symmetric, stays;
- `trunk_back_deg`, `neck_back_deg`, `head_keep`: the trunk (Spine, Chest, UpperChest by `TRUNK_SHARE`) and the
  Neck turned back about the clip's lean axis (one side axis a clip, square to the trunk's own mean lean, so a
  strafe or a diagonal leans less without tipping sideways; round 3); the Head keeps each frame's own turn in the
  world and its face tips up by (1 - `head_keep`) of the sum about the face's own side axis, so the head's motion
  (its sway, its look ahead while the hips turn toward a strafe's travel) stays;
- `head_over_chest_cm`, `face_pitch_deg` (round 2): targets solved per clip, one turn for the whole clip: the Neck
  until the eyes' mean lead over the UpperChest is the first, the face's tip until its mean aim is the second
  (replacing `head_keep`);
- `stance_half_cm`, `toe_out_deg`, `sway_cm` (the Idle, after `symmetric`): both ankles held still at one place a
  frame (no slide), `stance_half_cm` either side of the middle at the mean height and depth the clip had, each foot
  turned out by `toe_out_deg` from the body's forward at the mean pitch the mirrored pose has; the Hips moved sideways
  by up to `sway_cm` once to each side over the loop (a sine: the seam stays closed); both legs solved again on every
  frame (two bones, each knee bending over its own foot's forward: the mirrored pose's knees, out where the old
  right leg splayed, bowed the legs);
- `thumb_curl`, `finger_curl`, `finger_spread_deg` (first, art#415): a finger's bones brought to a share of their
  keyed turn from the rest, and its knuckle turned away from the middle finger about the palm's normal: body B's
  thicker fingers, on his fists' keys, sank into each other (`part-check`);
- `toes_floor_cm` (last, art body-b-m8 step 3): the whole body moved up or down by one constant for the clip (the
  Hips' key, vertical in the skeleton's space) until the clip's lowest toe joint lies this high: a body whose leg fit
  left her floating in her runs is set down onto the floor her Idle stands on, every stride and planted foot's speed
  kept (`_foot_contact` measures both).

The lower body is untouched in every clip without `symmetric` (but for `toes_floor_cm`'s constant height), so the strides, the foot contacts and the planted
feet's speeds that the game compensates (prime-game `CharacterProfile.alien()`) stay as they were. `measure` gives
per clip the torso pitch and neck lean (degrees, + forward), the head's lead over the Hips, the left/right symmetry
(the hips' shift, the feet's spread and turn, the hands' heights and the elbows' bends), the ankles' slide and the
loop seam. Tested in `tools/tests/test_alien_posture.py`; docs/animations.md, "The alien's posture (M8)".
"""

from __future__ import annotations

import json
import math
import struct
import tomllib
from pathlib import Path
from typing import Any

from . import _alien_package as P, _ragdoll as R

TRUNK_SHARE = {"Spine": 0.4, "Chest": 0.3, "UpperChest": 0.3}
KEYS = {"symmetric", "trunk_back_deg", "neck_back_deg", "head_keep", "head_over_chest_cm", "face_pitch_deg",
        "stance_half_cm", "toe_out_deg", "sway_cm", "toes_floor_cm", "thumb_curl", "finger_curl", "finger_spread_deg"}
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
LEAN_MIN_M = 0.03  # a trunk leaning less than this (Hips to Neck, horizontal) turns about the Hips' side axis
REACH = 0.9995  # a leg is stretched to at most this share of its length

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]  # x, y, z, w (glTF)


# ---- vectors and quaternions ----------------------------------------------------------------------------------------

def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def scale(a, k): return tuple(x * k for x in a)
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def length(a): return math.sqrt(dot(a, a))


def unit(a):
    n = length(a)
    return tuple(x / n for x in a) if n > 1e-12 else tuple(a)


def q_mul(a: Quat, b: Quat) -> Quat:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def q_inv(q: Quat) -> Quat:
    return (-q[0], -q[1], -q[2], q[3])


def q_rot(q: Quat, v: Vec) -> Vec:
    return q_mul(q_mul(q, (v[0], v[1], v[2], 0.0)), q_inv(q))[:3]


def q_axis(axis: Vec, deg: float) -> Quat:
    a = unit(axis)
    h = math.radians(deg) / 2.0
    return (a[0] * math.sin(h), a[1] * math.sin(h), a[2] * math.sin(h), math.cos(h))


def q_norm(q: Quat) -> Quat:
    n = math.sqrt(sum(x * x for x in q)) or 1.0
    return tuple(x / n for x in q)


def q_between(u: Vec, v: Vec) -> Quat:
    """The shortest turn taking direction u to direction v."""
    u, v = unit(u), unit(v)
    c = dot(u, v)
    if c < -0.999999:
        side = cross(u, (1.0, 0.0, 0.0))
        if length(side) < 1e-6:
            side = cross(u, (0.0, 1.0, 0.0))
        return q_axis(side, 180.0)
    x = cross(u, v)
    return q_norm((x[0], x[1], x[2], 1.0 + c))


def q_mean(qs: list[Quat]) -> Quat:
    """The normalised sum, each aligned with the first (rotations close to each other)."""
    s = [0.0, 0.0, 0.0, 0.0]
    for q in qs:
        k = 1.0 if dot(q, qs[0]) >= 0.0 else -1.0
        s = [a + k * b for a, b in zip(s, q)]
    return q_norm(tuple(s))


def q_angle(a: Quat, b: Quat) -> float:
    """Degrees between two rotations."""
    return math.degrees(2.0 * math.acos(min(1.0, abs(dot(a, b)))))


# ---- the mirror -----------------------------------------------------------------------------------------------------

def mirror_name(name: str) -> str:
    if name.startswith("Left"):
        return "Right" + name[4:]
    if name.startswith("Right"):
        return "Left" + name[5:]
    if name.endswith("Eye") or not name.startswith(("Left", "Right")):
        return name
    return name


def mirror_local(t: Vec, q: Quat) -> tuple[Vec, Quat]:
    """A local transform reflected across the x = 0 plane of frames whose x is the body's side axis (the contract
    skeleton: the left and right bones' rests are each other's images under exactly this rule)."""
    return (-t[0], t[1], t[2]), (q[0], -q[1], -q[2], q[3])


CENTRE_M = 1e-4  # a bone with no Left/Right twin is on the centre line when its rest's local x is within this


def symmetric(frame: dict[str, list], rest: dict[str, list] | None = None) -> dict[str, list]:
    """One frame averaged with its mirror image: an exactly symmetric pose. A bone with no Left/Right twin is its own
    mirror only when it sits on the centre line (its rest's local x within CENTRE_M): an off-centre bone without a
    twin by name (the axolotl's GillL1-3/GillR1-3) keeps its keys, since averaging it with its own image would pull it
    onto the centre line (art#415: her gills folded together over the head in Idle)."""
    out = {}
    for name, (t, q) in frame.items():
        twin = mirror_name(name)
        if twin == name and rest is not None and abs(rest[name][0][0]) > CENTRE_M:
            out[name] = [tuple(t), tuple(q)]
            continue
        mt, mq = mirror_local(*frame[twin])
        out[name] = [scale(add(t, mt), 0.5), q_mean([q, mq])]
    return out


# ---- the clips ------------------------------------------------------------------------------------------------------

class Rig:
    """The skin's joints: parents, the joint order (parents first) and the rest's local transforms."""

    def __init__(self, gltf: dict[str, Any]):
        skel = R.skeleton(gltf)
        self.parents: dict[str, str | None] = skel["parents"]
        self.index = {gltf["nodes"][j]["name"]: j for j in skel["joints"]}
        order: list[str] = []

        def visit(n: str) -> None:
            if n in order:
                return
            if self.parents[n]:
                visit(self.parents[n])
            order.append(n)

        for n in skel["names"]:
            visit(n)
        self.order = order
        self.rest = {n: [tuple(gltf["nodes"][j].get("translation", (0.0, 0.0, 0.0))),
                         tuple(gltf["nodes"][j].get("rotation", (0.0, 0.0, 0.0, 1.0)))] for n, j in self.index.items()}

    def fk(self, frame: dict[str, list]) -> dict[str, tuple[Vec, Quat]]:
        """name -> (position, rotation) in skeleton space."""
        w: dict[str, tuple[Vec, Quat]] = {}
        for n in self.order:
            t, q = frame[n]
            p = self.parents[n]
            if p is None:
                w[n] = (tuple(t), tuple(q))
            else:
                pp, pq = w[p]
                w[n] = (add(pp, q_rot(pq, t)), q_norm(q_mul(pq, q)))
        return w


def decode(gltf: dict[str, Any], blob: bytes, anim: dict[str, Any], rig: Rig) -> tuple[list[float], list[dict]]:
    """A clip's key times (the union of its channels') and per key every joint's local [translation, rotation]."""
    chans = P._channels(gltf, blob, anim)
    times = sorted({t for ts, _, _ in chans.values() for t in ts})
    frames = []
    for t in times:
        f = {}
        for n, j in rig.index.items():
            tr, ro = chans.get((j, "translation")), chans.get((j, "rotation"))
            f[n] = [tuple(P._sample(*tr, t, False)) if tr else rig.rest[n][0],
                    q_norm(tuple(P._sample(*ro, t, True))) if ro else rig.rest[n][1]]
        frames.append(f)
    return times, frames


def _append(gltf: dict[str, Any], blob: bytearray, values: list[tuple[float, ...]], kind: str) -> int:
    blob.extend(b"\0" * (-len(blob) % 4))
    start = len(blob)
    for v in values:
        blob.extend(struct.pack("<" + "f" * len(v), *v))
    gltf["bufferViews"].append({"buffer": 0, "byteOffset": start, "byteLength": len(blob) - start})
    acc: dict[str, Any] = {"bufferView": len(gltf["bufferViews"]) - 1, "componentType": 5126, "count": len(values),
                           "type": kind}
    if kind == "SCALAR":
        acc["min"], acc["max"] = [min(v[0] for v in values)], [max(v[0] for v in values)]
    gltf["accessors"].append(acc)
    return len(gltf["accessors"]) - 1


def encode(gltf: dict[str, Any], blob: bytearray, anim: dict[str, Any], rig: Rig, times: list[float],
           before: list[dict], after: list[dict], tol: float = 1e-6) -> list[str]:
    """Writes the changed channels (any key moved over `tol`) back into the clip: each as a new output on the clip's
    full key times, LINEAR (written STEP, an edited bone held each 24 fps key and jumped to the next in the game,
    art #423). Returns the changed channels as `bone.path`."""
    changed = []
    full_input = None
    for ch in anim["channels"]:
        name = gltf["nodes"][ch["target"]["node"]]["name"]
        path = ch["target"]["path"]
        if name not in rig.index or path not in ("translation", "rotation"):
            continue
        k = 0 if path == "translation" else 1
        if all(max(abs(a - b) for a, b in zip(f0[name][k], f1[name][k])) <= tol for f0, f1 in zip(before, after)):
            continue
        values = []
        for f in after:
            v = f[name][k]
            if k == 1 and values and dot(v, values[-1]) < 0.0:
                v = tuple(-x for x in v)
            values.append(tuple(v))
        if full_input is None:
            full_input = _append(gltf, blob, [(t,) for t in times], "SCALAR")
        s = anim["samplers"][ch["sampler"]]
        if sum(1 for c in anim["channels"] if c["sampler"] == ch["sampler"]) > 1:
            anim["samplers"].append(dict(s))
            ch["sampler"] = len(anim["samplers"]) - 1
            s = anim["samplers"][-1]
        s["input"] = full_input
        s["output"] = _append(gltf, blob, values, "VEC3" if k == 0 else "VEC4")
        s["interpolation"] = "LINEAR"
        changed.append(f"{name}.{path}")
    return changed


def relinear(gltf: dict[str, Any], blob: bytes, anim: dict[str, Any], rig: Rig, times: list[float]) -> list[str]:
    """Writes LINEAR every moving STEP channel keyed on the clip's full key times (art #423): this tool wrote its edited
    channels STEP before, and body B's leg fit carried the chameleon's so into her clips (her Spine, Chest and
    UpperChest in every motion clip, the Idle's arms), so in the game they held each 24 fps key and jumped. A STEP
    channel that holds still, or is keyed on fewer times (a held pose), stays. The keys are untouched. Returns the
    channels as `bone.path`."""
    out = []
    for ch in anim["channels"]:
        name = gltf["nodes"][ch["target"]["node"]]["name"]
        s = anim["samplers"][ch["sampler"]]
        if name not in rig.index or s.get("interpolation", "LINEAR") != "STEP":
            continue
        ts = [v[0] for v in R.accessor(gltf, blob, s["input"])]
        vals = R.accessor(gltf, blob, s["output"])
        if len(ts) != len(times) or any(abs(a - b) > 1e-6 for a, b in zip(ts, times)):
            continue
        if all(max(abs(x - y) for x, y in zip(v, vals[0])) <= 1e-4 for v in vals):  # the exporter's float noise
            continue
        if sum(1 for c in anim["channels"] if c["sampler"] == ch["sampler"]) > 1:  # this channel's own copy, as encode
            anim["samplers"].append(dict(s))
            ch["sampler"] = len(anim["samplers"]) - 1
            s = anim["samplers"][-1]
        s["interpolation"] = "LINEAR"
        out.append(f"{name}.{ch['target']['path']}")
    return out


# ---- the body's axes ------------------------------------------------------------------------------------------------

UP: Vec = (0.0, 1.0, 0.0)


def horizontal(v: Vec) -> Vec:
    return unit((v[0], 0.0, v[2]))


class Body:
    """The body's forward in the Hips' frame, found at rest (from the ankles to the toes)."""

    def __init__(self, rig: Rig):
        w = rig.fk({n: list(v) for n, v in rig.rest.items()})
        fwd = horizontal(add(sub(w["LeftToes"][0], w["LeftFoot"][0]), sub(w["RightToes"][0], w["RightFoot"][0])))
        self.fwd_hips = q_rot(q_inv(w["Hips"][1]), fwd)
        self.fwd_head = q_rot(q_inv(w["Head"][1]), fwd)  # the face's forward in the Head's frame (level at rest)
        self.up_head = q_rot(q_inv(w["Head"][1]), UP)  # the head's up in its own frame (upright at rest)
        self.rest_world = w

    def forward(self, w: dict[str, tuple[Vec, Quat]]) -> Vec:
        return horizontal(q_rot(w["Hips"][1], self.fwd_hips))

    def face_pitch_deg(self, w: dict[str, tuple[Vec, Quat]]) -> float:
        """The face's aim above the horizontal (degrees, + up; 0 as at rest)."""
        d = q_rot(w["Head"][1], self.fwd_head)
        return math.degrees(math.asin(max(-1.0, min(1.0, dot(d, UP)))))

    def head_roll_deg(self, w: dict[str, tuple[Vec, Quat]]) -> float:
        """The head's tilt about the face's own forward (degrees, + toward its left ear; 0 upright as at rest)."""
        f = horizontal(q_rot(w["Head"][1], self.fwd_head))
        u = q_rot(w["Head"][1], self.up_head)
        return math.degrees(math.atan2(dot(u, cross(UP, f)), dot(u, UP)))

    def chest_lead_cm(self, w: dict[str, tuple[Vec, Quat]]) -> float:
        """The head's lead over the UpperChest joint along the body's forward (cm): the head over the sternum. The
        head is the eyes' midpoint (the Head joint, at the skull's base, stays back while the face pushes forward)."""
        head = scale(add(w["LeftEye"][0], w["RightEye"][0]), 0.5) if "LeftEye" in w and "RightEye" in w else w["Head"][0]
        return dot(sub(head, w["UpperChest"][0]), self.forward(w)) * 100.0

    def lean_axis(self, rig: Rig, frames: list[dict]) -> Vec:
        """The clip's one side axis about which a positive turn tips the trunk backwards: square to the trunk's own
        mean lean (Hips to Neck, horizontal), or to the Hips' mean forward when the trunk barely leans. A strafe runs
        with the Hips turned 60 degrees toward its travel and the trunk leaning 42 degrees off the facing, so the
        Hips' axis tipped it sideways too (round 3)."""
        ws = [rig.fk(f) for f in frames]
        lean = _mean([sub(w["Neck"][0], w["Hips"][0]) for w in ws])
        flat = (lean[0], 0.0, lean[2])
        d = horizontal(flat) if length(flat) > LEAN_MIN_M else horizontal(_mean([self.forward(w) for w in ws]))
        if length(d) < 0.5:  # unit() leaves a zero vector as it is: a zero axis would skip the trunk's turn silently
            raise ValueError("no lean axis: the trunk barely leans and the Hips' mean forward is vertical or "
                             "cancels out")
        return unit(cross(d, UP))


def sagittal_deg(v: Vec, fwd: Vec) -> float:
    """The angle of v from the vertical in the body's forward-up plane, + forward."""
    return math.degrees(math.atan2(dot(v, fwd), dot(v, UP)))


# ---- the edits ------------------------------------------------------------------------------------------------------

def _turn_world(rig: Rig, frame: dict[str, list], w: dict, bone: str, turn: Quat) -> None:
    """Turns a bone in the world by `turn` about its own joint (its children follow), in place."""
    parent = rig.parents[bone]
    wq = q_mul(turn, w[bone][1])
    frame[bone][1] = q_norm(q_mul(q_inv(w[parent][1]), wq))


def posture(rig: Rig, body: Body, frame: dict[str, list], trunk_deg: float, neck_deg: float,
            head_keep: float, head_deg: float | None = None, axis: Vec | None = None) -> dict[str, list]:
    """The trunk and Neck turned back about `axis` (the clip's lean axis; without it the Hips' side axis); the Head
    keeps the frame's own turn in the world and only tips its face up by `head_deg` about the face's own side axis,
    or by (1 - `head_keep`) of the trunk's and neck's sum. So the head's own motion (its sway, its look ahead while
    the body swings) stays (round 3)."""
    f = {n: list(v) for n, v in frame.items()}
    head = (1.0 - head_keep) * (trunk_deg + neck_deg) if head_deg is None else head_deg
    if not trunk_deg and not neck_deg and not head:
        return f
    w = rig.fk(f)
    head_q = w["Head"][1]
    if axis is None:
        axis = unit(cross(body.forward(w), UP))
    for bone, deg in [(b, trunk_deg * s) for b, s in TRUNK_SHARE.items()] + [("Neck", neck_deg)]:
        if deg:
            _turn_world(rig, f, w, bone, q_axis(axis, deg))
            w = rig.fk(f)
    face_side = unit(cross(horizontal(q_rot(head_q, body.fwd_head)), UP))
    wq = q_mul(q_axis(face_side, head), head_q)
    f["Head"][1] = q_norm(q_mul(q_inv(w[rig.parents["Head"]][1]), wq))
    return f


SOLVE_TOL = 0.05  # the secant stops within this of the target (cm or degrees)
SOLVE_FAIL = 0.1  # and refuses an answer further off than this


def _solve(f, target: float, x0: float, x1: float, what: str = "target") -> float:
    """x with f(x) = target by the secant method (f smooth and monotonic near the answer); a ValueError when 8 steps
    leave it more than SOLVE_FAIL off (an unreachable target or a flat f)."""
    y0, y1 = f(x0) - target, f(x1) - target
    for _ in range(8):
        if abs(y1) < SOLVE_TOL or y1 == y0:
            break
        x0, x1 = x1, x1 - y1 * (x1 - x0) / (y1 - y0)
        y0, y1 = y1, f(x1) - target
    if not abs(y1) <= SOLVE_FAIL:
        raise ValueError(f"{what} {target}: not reached, {y1:+.3f} off after 8 secant steps")
    return x1


def solve_posture(rig: Rig, body: Body, frames: list[dict], s: dict[str, Any]) -> tuple[float, float | None, Vec]:
    """The clip's Neck turn and the face's tip (degrees) from `head_over_chest_cm` (the eyes' mean lead over the
    UpperChest after the trunk's turn) and `face_pitch_deg` (the face's mean aim), and the clip's lean axis; the
    toml's neck_back_deg and head_keep when a target is not set. One turn for the whole clip, so its own motion
    stays."""
    trunk, neck = s.get("trunk_back_deg", 0.0), s.get("neck_back_deg", 0.0)
    keep = s.get("head_keep", 0.7)
    axis = body.lean_axis(rig, frames)
    sample = frames[::max(1, len(frames) // 16)]

    def mean_of(fn, n: float, h: float | None) -> float:
        ws = [rig.fk(posture(rig, body, f, trunk, n, keep, h, axis)) for f in sample]
        return sum(fn(w) for w in ws) / len(ws)

    face = "face_pitch_deg" in s
    head = (_solve(lambda h: mean_of(body.face_pitch_deg, neck, h), s["face_pitch_deg"], 0.0, 10.0, "face_pitch_deg")
            if face else None)
    if "head_over_chest_cm" in s:
        # the face's tip moves the eyes about the Head joint and the Neck's turn moves the face's aim little:
        # solved in turn until both hold
        for _ in range(3):
            neck = _solve(lambda n: mean_of(body.chest_lead_cm, n, head), s["head_over_chest_cm"], neck, neck + 10.0,
                          "head_over_chest_cm")
            if face:
                head = _solve(lambda h: mean_of(body.face_pitch_deg, neck, h), s["face_pitch_deg"], head, head + 2.0,
                              "face_pitch_deg")
    return neck, head, axis


def two_bone(hip: Vec, knee: Vec, target: Vec, l1: float, l2: float) -> Vec:
    """The new knee for an ankle at `target`, in the plane of the hip, the target and the old knee."""
    d_vec = sub(target, hip)
    d = min(length(d_vec), (l1 + l2) * REACH)
    u = unit(d_vec)
    side = sub(sub(knee, hip), scale(u, dot(sub(knee, hip), u)))
    v = unit(side) if length(side) > 1e-9 else unit(cross(u, (1.0, 0.0, 0.0)))
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    return add(hip, scale(add(scale(u, cos_a), scale(v, math.sqrt(max(0.0, 1.0 - cos_a * cos_a)))), l1))


def solve_leg(rig: Rig, frame: dict[str, list], side: str, ankle: Vec, foot_q: Quat, toward: Vec | None = None) -> None:
    """The leg's UpperLeg, LowerLeg and Foot so that the ankle is at `ankle` and the foot turned `foot_q` (world); the
    knee bends toward the horizontal direction `toward` (the foot's forward) or, without it, in its own plane."""
    up, low, foot = f"{side}UpperLeg", f"{side}LowerLeg", f"{side}Foot"
    w = rig.fk(frame)
    l1, l2 = length(frame[low][0]), length(frame[foot][0])
    hip, knee, ank = w[up][0], w[low][0], w[foot][0]
    hint = knee if toward is None else add(scale(add(hip, ankle), 0.5), scale(toward, 0.25))
    new_knee = two_bone(hip, hint, ankle, l1, l2)
    _turn_world(rig, frame, w, up, q_between(sub(knee, hip), sub(new_knee, hip)))
    w = rig.fk(frame)
    _turn_world(rig, frame, w, low, q_between(sub(w[foot][0], w[low][0]), sub(ankle, w[low][0])))
    w = rig.fk(frame)
    frame[foot][1] = q_norm(q_mul(q_inv(w[low][1]), foot_q))


def toe_out_deg(w: dict, side: str, fwd: Vec) -> float:
    """How far a foot is turned out from the body's forward (degrees; + out, either side)."""
    d = horizontal(sub(w[f"{side}Toes"][0], w[f"{side}Foot"][0]))
    ang = math.degrees(math.atan2(dot(cross(fwd, d), UP), dot(fwd, d)))  # + to the body's left (counter-clockwise)
    left_of_body = dot(sub(w["LeftUpperLeg"][0], w["RightUpperLeg"][0]), cross(UP, fwd)) > 0.0
    out_sign = 1.0 if (side == "Left") == left_of_body else -1.0
    return ang * out_sign


def stance(rig: Rig, body: Body, frames: list[dict], half_m: float, toe_out: float, sway_m: float,
           ankle_y: float) -> list[dict]:
    """Both ankles held still (`half_m` either side of the middle, at `ankle_y` and the mean depth), the feet turned
    out `toe_out`, the Hips swayed by up to `sway_m`, both legs solved on every frame."""
    ws = [rig.fk(f) for f in frames]
    fwd = body.forward(ws[0])
    side_axis = cross(UP, fwd)  # the body's left... or right: only the signs below use it
    n = len(frames)
    mid = scale(add(_mean([w["LeftFoot"][0] for w in ws]), _mean([w["RightFoot"][0] for w in ws])), 0.5)
    targets, turns, aims = {}, {}, {}
    for side in ("Left", "Right"):
        hip_side = 1.0 if dot(sub(ws[0][f"{side}UpperLeg"][0], mid), side_axis) > 0.0 else -1.0
        p = add(mid, scale(side_axis, hip_side * half_m))
        targets[side] = (p[0], ankle_y, p[2])
        q = q_mean([w[f"{side}Foot"][1] for w in ws])
        wq = {f"{side}Foot": (ws[0][f"{side}Foot"][0], q),
              f"{side}Toes": (add(ws[0][f"{side}Foot"][0], q_rot(q, frames[0][f"{side}Toes"][0])), q)}
        wq["LeftUpperLeg"], wq["RightUpperLeg"] = ws[0]["LeftUpperLeg"], ws[0]["RightUpperLeg"]
        now = toe_out_deg(wq, side, fwd)
        yaw = (toe_out - now) * (1.0 if hip_side > 0.0 else -1.0)
        turns[side] = q_norm(q_mul(q_axis(UP, yaw), q))
        aims[side] = horizontal(q_rot(turns[side], frames[0][f"{side}Toes"][0]))
    out = []
    for k, f in enumerate(frames):
        g = {b: list(v) for b, v in f.items()}
        if sway_m:
            wk = rig.fk(g)
            shift = scale(side_axis, sway_m * math.sin(2.0 * math.pi * k / max(1, n - 1)))
            parent_q = wk[rig.parents["Hips"]][1] if rig.parents["Hips"] else (0.0, 0.0, 0.0, 1.0)
            g["Hips"][0] = add(g["Hips"][0], q_rot(q_inv(parent_q), shift))
        for side in ("Left", "Right"):
            solve_leg(rig, g, side, targets[side], turns[side], aims[side])
        out.append(g)
    return out


def _mean(ps):
    return scale(tuple(map(sum, zip(*ps))), 1.0 / len(ps))


# ---- the measures ---------------------------------------------------------------------------------------------------

def _bend(w, a, b, c) -> float:
    u, v = sub(w[a][0], w[b][0]), sub(w[c][0], w[b][0])
    return 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, dot(unit(u), unit(v))))))


def measure(rig: Rig, body: Body, frames: list[dict]) -> dict[str, Any]:
    ws = [rig.fk(f) for f in frames]
    pitch, neck, lead, chest, face, roll = [], [], [], [], [], []
    for w in ws:
        fwd = body.forward(w)
        chest.append(body.chest_lead_cm(w))
        face.append(body.face_pitch_deg(w))
        roll.append(body.head_roll_deg(w))
        pitch.append(sagittal_deg(sub(w["Neck"][0], w["Hips"][0]), fwd))
        neck.append(sagittal_deg(sub(w["Head"][0], w["Neck"][0]), fwd))
        lead.append(dot(sub(w["Head"][0], w["Hips"][0]), fwd) * 100.0)
    fwd0 = body.forward(ws[0])
    side = unit(cross(UP, fwd0))
    left_sign = 1.0 if dot(sub(ws[0]["LeftUpperLeg"][0], ws[0]["RightUpperLeg"][0]), side) > 0.0 else -1.0
    side = scale(side, left_sign)  # + to the body's left

    def mean(xs): return sum(xs) / len(xs)

    ank_mid = [scale(add(w["LeftFoot"][0], w["RightFoot"][0]), 0.5) for w in ws]
    slide = {}
    for s in ("Left", "Right"):
        for b in ("Foot", "Toes"):
            pts = [w[f"{s}{b}"][0] for w in ws]
            slide[f"{s}{b}"] = round(max(length(sub(p, pts[0])) for p in pts) * 1000.0, 1)
    seam = max(length(sub(ws[-1][n][0], ws[0][n][0])) for n in rig.order) * 1000.0
    steps = sorted(max(length(sub(b[n][0], a[n][0])) for n in rig.order) for a, b in zip(ws, ws[1:]))
    return {
        "frames": len(frames),
        "torso_pitch_deg": round(mean(pitch), 1), "torso_pitch_max_deg": round(max(pitch), 1),
        "neck_lean_deg": round(mean(neck), 1), "neck_lean_max_deg": round(max(neck), 1),
        "head_lead_cm": round(mean(lead), 1),
        "head_over_chest_cm": round(mean(chest), 1), "head_over_chest_max_cm": round(max(chest), 1),
        "face_pitch_deg": round(mean(face), 1),
        "head_roll_deg": round(mean(roll), 1), "head_roll_range_deg": [round(min(roll), 1), round(max(roll), 1)],
        "hip_shift_cm": round(mean([dot(sub(w["Hips"][0], m), side) for w, m in zip(ws, ank_mid)]) * 100.0, 1),
        "foot_spread_cm": round(mean([abs(dot(sub(w["LeftFoot"][0], w["RightFoot"][0]), side)) for w in ws]) * 100, 1),
        "ankle_out_cm": {s: round(mean([dot(sub(w[f"{s}Foot"][0], w[f"{s}UpperLeg"][0]), side) * (1 if s == "Left" else -1)
                                       for w in ws]) * 100.0, 1) for s in ("Left", "Right")},
        "toe_out_deg": {s: round(mean([toe_out_deg(w, s, body.forward(w)) for w in ws]), 1) for s in ("Left", "Right")},
        "hand_y_cm": {s: round(mean([w[f"{s}Hand"][0][1] for w in ws]) * 100.0, 1) for s in ("Left", "Right")},
        "elbow_bend_deg": {s: round(mean([_bend(w, f"{s}UpperArm", f"{s}LowerArm", f"{s}Hand") for w in ws]), 1)
                           for s in ("Left", "Right")},
        "ankle_y_cm": round(mean([min(w["LeftFoot"][0][1], w["RightFoot"][0][1]) for w in ws]) * 100.0, 1),
        "toes_y_cm": round(min(min(w["LeftToes"][0][1], w["RightToes"][0][1]) for w in ws) * 100.0, 1),
        "slide_mm": slide,
        "seam_mm": round(seam, 1), "step_median_mm": round(steps[len(steps) // 2] * 1000.0, 1) if steps else 0.0,
    }


def lower_body_change_mm(rig: Rig, before: list[dict], after: list[dict]) -> float:
    """How far the edit moved any leg joint (mm; 0 when the legs are untouched)."""
    legs = [n for n in rig.order if "Leg" in n or "Foot" in n or "Toes" in n]
    out = 0.0
    for a, b in zip(before, after):
        wa, wb = rig.fk(a), rig.fk(b)
        out = max(out, max(length(sub(wa[n][0], wb[n][0])) for n in legs))
    return round(out * 1000.0, 2)


# ---- the settings and the run ---------------------------------------------------------------------------------------

def settings(path: Path) -> dict[str, dict[str, Any]]:
    """Per clip its keys: `[defaults]` under every `[clips.<name>]` (only the listed clips are edited)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    base = data.get("defaults", {})
    out = {}
    for name, keys in data.get("clips", {}).items():
        merged = {**base, **keys}
        bad = set(merged) - KEYS
        if bad:
            raise ValueError(f"{path.name} [clips.{name}]: unknown keys {sorted(bad)}")
        out[name] = merged
    return out


def thumb_curl(rig: Rig, frame: dict[str, list], k: float) -> dict[str, list]:
    """The frame with every thumb bone's local turn brought to share k of its turn from the rest (k 1: as keyed, 0:
    the rest): body B's thicker thumb closed onto her index in his Walk (part-check, art#415)."""
    out = {n: list(v) for n, v in frame.items()}
    for n, (t, q) in frame.items():
        if "Thumb" not in n:
            continue
        r = rig.rest[n][1]
        sign = 1.0 if dot(q, r) >= 0.0 else -1.0
        out[n] = [tuple(t), q_norm(tuple(a * (1.0 - k) + sign * b * k for a, b in zip(r, q)))]
    return out


def finger_match(name: str, key: str) -> bool:
    """A finger table's key names bones by their name without Left/Right (`Little`, `ThumbDistal`: both hands) or
    with it (`RightLittle`: one hand), always as a prefix."""
    return name.startswith(key) or (name.startswith(("Left", "Right")) and
                                    name.removeprefix("Left").removeprefix("Right").startswith(key))


def finger_bones(rig: Rig, key: str) -> list[str]:
    bones = [n for n in rig.order if any(f in n for f in FINGERS) and finger_match(n, key)]
    if not bones:
        raise ValueError(f"finger table: no finger bone matches {key!r}")
    return bones


def finger_curl(rig: Rig, frame: dict[str, list], table: dict[str, float]) -> dict[str, list]:
    """The frame with each matched finger bone's local turn brought to share k of its turn from the rest (1: as
    keyed, 0: the rest, above 1 further): the fists her clips carry from body A close her thicker fingers into each
    other (part-check, art#415). A bone matched by several keys takes the most specific (longest) one. Runs after
    `thumb_curl`, on its result. The blend is a normalised linear one (as `thumb_curl`'s): exact at 0 and 1, close
    between, and above 1 only for small turns (k 1.2 of a 90 degree turn gives 52.6 rather than 54; near 160 degrees
    it breaks down), so k is kept within 0 to 1.5."""
    out = {n: list(v) for n, v in frame.items()}
    best: dict[str, tuple[int, float]] = {}
    for key, k in table.items():
        if not 0.0 <= float(k) <= 1.5:
            raise ValueError(f"finger_curl: {key} = {k}: a share within 0 to 1.5")
        for n in finger_bones(rig, key):
            if n not in best or len(key) > best[n][0]:
                best[n] = (len(key), float(k))
    for n, (_, k) in best.items():
        t, q = frame[n]
        r = rig.rest[n][1]
        sign = 1.0 if dot(q, r) >= 0.0 else -1.0
        out[n] = [tuple(t), q_norm(tuple(a * (1.0 - k) + sign * b * k for a, b in zip(r, q)))]
    return out


def spread_axes(rig: Rig) -> dict[str, Vec]:
    """Per proximal finger bone (and thumb metacarpal) the axis, in its parent's rest space, that turns it away from
    the middle finger for a positive angle: the palm's normal at rest (index and little knuckles from the wrist),
    signed per finger by which way the turn moves its knuckle-to-tip line from the middle finger's."""
    rest = rig.fk({n: list(v) for n, v in rig.rest.items()})
    axes: dict[str, Vec] = {}
    for side in ("Left", "Right"):
        hand = rest[side + "Hand"][0]
        n_w = unit(cross(sub(rest[side + "IndexProximal"][0], hand), sub(rest[side + "LittleProximal"][0], hand)))
        mid = rest[side + "MiddleProximal"][0]
        for f in FINGERS:
            if f == "Middle":
                continue
            b = side + ("ThumbMetacarpal" if f == "Thumb" else f + "Proximal")
            kid = next(c for c in rig.order if rig.parents.get(c) == b)
            pos, tip = rest[b][0], rest[kid][0]
            lateral = sub(pos, mid)
            moved = q_rot(q_axis(n_w, 5.0), sub(tip, pos))
            s_ = 1.0 if dot(sub(moved, sub(tip, pos)), lateral) > 0.0 else -1.0
            pq = rest[rig.parents[b]][1]
            axes[b] = scale(q_rot(q_inv(pq), n_w), s_)
    return axes


def finger_spread(rig: Rig, frame: dict[str, list], table: dict[str, float]) -> dict[str, list]:
    """The frame with each matched finger turned away from the middle finger by its angle (degrees) at its knuckle,
    about the palm's normal in the hand's frame, before its keyed bend (the knuckle's side-to-side turn): a curled
    little finger kept off the ring finger's side (part-check, art#415)."""
    out = {n: list(v) for n, v in frame.items()}
    axes = spread_axes(rig)
    for key, deg in table.items():
        hit = [n for n in finger_bones(rig, key) if n in axes]
        if not hit:
            raise ValueError(f"finger_spread_deg: {key!r} names no knuckle bone")
        for n in hit:
            t, q = out[n]
            out[n] = [tuple(t), q_norm(q_mul(q_axis(axes[n], float(deg)), tuple(q)))]
    return out


def edit_clip(rig: Rig, body: Body, frames: list[dict], s: dict[str, Any]) -> list[dict]:
    out = [{n: list(v) for n, v in f.items()} for f in frames]
    if "thumb_curl" in s:
        out = [thumb_curl(rig, f, s["thumb_curl"]) for f in out]
    if "finger_curl" in s:
        out = [finger_curl(rig, f, s["finger_curl"]) for f in out]
    if "finger_spread_deg" in s:
        out = [finger_spread(rig, f, s["finger_spread_deg"]) for f in out]
    if s.get("symmetric"):
        ankle_y = sum(min(w["LeftFoot"][0][1], w["RightFoot"][0][1]) for w in map(rig.fk, frames)) / len(frames)
        out = [symmetric(f, rig.rest) for f in out]
        out = stance(rig, body, out, s.get("stance_half_cm", 11.0) / 100.0, s.get("toe_out_deg", 6.0),
                     s.get("sway_cm", 0.0) / 100.0, ankle_y)
    trunk = s.get("trunk_back_deg", 0.0)
    neck, head, axis = solve_posture(rig, body, out, s)
    s["solved"] = {"neck_back_deg": round(neck, 2), "face_tip_deg": None if head is None else round(head, 2),
                   "lean_axis": [round(x, 3) for x in axis]}
    if trunk or neck or head:
        out = [posture(rig, body, f, trunk, neck, s.get("head_keep", 0.7), head, axis) for f in out]
    if "toes_floor_cm" in s:
        dy = s["toes_floor_cm"] / 100.0 - lowest_toe_m(rig, out)
        s["solved"]["hips_dy_cm"] = round(dy * 100.0, 2)
        out = [lift(rig, f, dy) for f in out]
    return out


def lowest_toe_m(rig: Rig, frames: list[dict]) -> float:
    """The clip's lowest toe joint (metres, skeleton space)."""
    return min(min(w["LeftToes"][0][1], w["RightToes"][0][1]) for w in map(rig.fk, frames))


def lift(rig: Rig, frame: dict[str, list], dy: float) -> dict[str, list]:
    """The frame with the whole body moved `dy` metres up (the Hips' local key, the move turned into its parent's
    space)."""
    out = {n: list(v) for n, v in frame.items()}
    move: Vec = (0.0, dy, 0.0)
    parent = rig.parents["Hips"]
    if parent is not None:
        move = q_rot(q_inv(rig.fk(frame)[parent][1]), move)
    out["Hips"][0] = add(tuple(out["Hips"][0]), move)
    return out


def run(src: Path, dst: Path, settings_path: Path) -> dict[str, Any]:
    gltf, blob = R.read_glb(src)
    rig, body = Rig(gltf), Body(Rig(gltf))
    per = settings(settings_path)
    names = {P.set_name(a["name"]) for a in gltf.get("animations", [])}
    missing = sorted(set(per) - names)
    if missing:
        raise ValueError(f"no such clips in {src.name}: {missing}")
    out = bytearray(blob)
    report: dict[str, Any] = {"source": src.as_posix(), "settings": per, "clips": {}}
    for anim in gltf.get("animations", []):
        name = P.set_name(anim["name"])
        times, frames = decode(gltf, blob, anim, rig)
        row: dict[str, Any] = {"before": measure(rig, body, frames)}
        if name in per:
            new = edit_clip(rig, body, frames, per[name])
            row["after"] = measure(rig, body, new)
            row["legs_moved_mm"] = lower_body_change_mm(rig, frames, new)
            row["changed"] = len(encode(gltf, out, anim, rig, times, frames, new))
        row["relinear"] = len(relinear(gltf, bytes(out), anim, rig, times))
        report["clips"][name] = row
    g, b, _ = P.clean(gltf, bytes(out))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(P.glb_bytes(g, b))
    return report


def _roll(m: dict[str, Any]) -> str:
    lo, hi = m["head_roll_range_deg"]
    return f"{m['head_roll_deg']} [{lo}..{hi}]"


def table(report: dict[str, Any]) -> str:
    """The measure table (markdown): per edited clip before -> after."""
    rows = ["| clip | torso pitch deg | neck lean deg | head lead cm | head over chest cm | face pitch deg | "
            "head roll deg [range] | legs moved mm | seam mm (median step) |", "|---|---|---|---|---|---|---|---|---|"]
    for name, r in report["clips"].items():
        if "after" not in r:
            continue
        a, b = r["before"], r["after"]
        rows.append(f"| {name} | {a['torso_pitch_deg']} -> {b['torso_pitch_deg']} | {a['neck_lean_deg']} -> "
                    f"{b['neck_lean_deg']} | {a['head_lead_cm']} -> {b['head_lead_cm']} | "
                    f"{a['head_over_chest_cm']} -> {b['head_over_chest_cm']} | {a['face_pitch_deg']} -> "
                    f"{b['face_pitch_deg']} | {_roll(a)} -> {_roll(b)} | {r['legs_moved_mm']} | "
                    f"{a['seam_mm']} ({a['step_median_mm']}) -> {b['seam_mm']} ({b['step_median_mm']}) |")
    idle = report["clips"].get("Idle_Loop", {})
    if "after" in idle:
        rows += ["", "| Idle | before | after |", "|---|---|---|"]
        for k in ("hip_shift_cm", "foot_spread_cm", "ankle_out_cm", "toe_out_deg", "hand_y_cm", "elbow_bend_deg",
                  "ankle_y_cm", "toes_y_cm", "slide_mm"):
            rows.append(f"| {k} | {json.dumps(idle['before'][k])} | {json.dumps(idle['after'][k])} |")
    return "\n".join(rows) + "\n"
