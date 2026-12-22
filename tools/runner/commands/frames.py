"""`frames`: motion frame sheets of an exported character rendered by Godot 4.7.2 itself in an off-screen window (never
headless, never minimized), one labelled sheet per animation; optionally Blender's renders of the same frames beside
Godot's with a joint-by-joint comparison, and short looping MP4 clips (docs/godot.md)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from .. import blender, common
from . import _frames, _godot

NAME = "frames"
HELP = "Godot-rendered motion frame sheets of an exported character (off-screen window); Blender comparison; MP4 clips"
TIMEOUT = 1800


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("glb", type=Path, help="a GLB from `export` (its .export.json beside it names the .blend)")
    parser.add_argument("--out", type=Path, help="output folder (default tools/out/frames/<stem>/)")
    parser.add_argument("--clips", default="", help="comma list of animations without the CharacterArmature| prefix (default: all)")
    parser.add_argument("--compare", default="all",
                        help="clips Blender renders beside Godot's frames, joints compared (default all the rendered clips; '' for none)")
    parser.add_argument("--video", default="", help=f"clips to encode as looping MP4 (e.g. {','.join(_frames.VIDEO)}; default none)")
    parser.add_argument("--video-camera", default="",
                        help="the --video clips' camera, one close-up 'label@x,y,z[~Bone]/size/yaw[/pitch]' as --closeups "
                        "(e.g. the torso from the front carried with the Chest: 'torso@0,1.06,0~Chest/0.55/0', "
                        "docs/clothes.md's Gate 2; one shot only); default "
                        "the clip sheet's whole-body camera (art #196, Gate 2's close-up Walk and Jog)")
    parser.add_argument("--yaw", type=float, default=_frames.YAW_DEG,
                        help="the clip sheets' camera yaw in degrees: 0 the front, 90 the character's left side, -90 its "
                             "right, 180 its back (default the three-quarter, 35); the studio light turns with the camera")
    parser.add_argument("--look", choices=("studio", "high"), default="studio",
                        help="studio: the linear review light; high: the game's look, look_presets.json's High preset "
                             "with the approved lights and the studio sky (art #196, E1b)")
    parser.add_argument("--dress", type=Path, default=None,
                        help="the package's <id>_look.json: the character in its game look (alien_static.gdshader on "
                             "its *_static_skin and *_body_skin surfaces, as the game dresses it)")
    parser.add_argument("--look-env", default="",
                        help="with --look high, the Environment's tonemap_exposure and glow_* set to a map's values, "
                             "'key=value,...' (the likeness gate: the game's lobby, prime-game#1799)")
    parser.add_argument("--look-off", default="",
                        help="with --look high, a diagnosis: these parts of the look switched off, comma-separated from "
                             "ssao, soft_shadows (hard shadow edges), shadows, msaa (art#431: the dotted dark between the "
                             "curled fingers)")
    parser.add_argument("--lod", choices=("auto", "off"), default="auto",
                        help="auto: the importer's mesh LODs as the game draws them; off: always the full mesh (the "
                             "viewport's mesh_lod_threshold 0; art #196 H1g, the fingers' facets)")
    parser.add_argument("--blend", type=Path, help="the character .blend for the comparison (default: the one the export names)")
    parser.add_argument("--face", default="", help="also a face close-up sheet (sheets/face.png, front and three-quarter) "
                        "at the first frame of this clip, e.g. Idle")
    parser.add_argument("--closeups", default="", help="also a close-up sheet (sheets/closeups.png, two per row): "
                        "'label@x,y,z[~Bone]/size/yaw[/pitch];...', the target in Godot's frame (y up, the character facing +z; ~Bone: the rest point carried with that bone), "
                        "the orthographic view's height in metres, yaw and pitch in degrees")
    parser.add_argument("--closeup-clip", default="Idle", help="the clip whose frame the close-ups show")
    parser.add_argument("--closeup-time", type=float, default=0.0,
                        help="the close-ups' time in --closeup-clip in seconds (default 0, its first frame)")
    parser.add_argument("--closeup-cells", action="store_true",
                        help="also save each close-up unlabelled at window size as closeups/<label>.png (the likeness "
                             "gate's renders, prime-game#1799); sheets/closeups.png is then unlabelled too")
    parser.add_argument("--window", default="",
                        help="the off-screen window WxH (default %dx%d); the close-ups keep their view height, so keep "
                             "the 4:5 aspect for the same framing" % _frames.WINDOW)
    parser.add_argument("--face-beside", type=Path, help="an approved face sheet whose crops go left of Godot's close-ups")
    parser.add_argument("--face-rects", default="", help="the crops of --face-beside in pixels: 'x,y,w,h;x,y,w,h'")


def run(args: argparse.Namespace) -> int:
    glb = args.glb if args.glb.is_file() else common.ROOT / args.glb
    if not glb.is_file() or glb.suffix.lower() != ".glb":
        raise common.Failure(f"no GLB {args.glb.as_posix()}")
    glb = glb.resolve()
    expect = _godot.expectations(glb)
    animations = expect["animations"]
    wanted = [c for c in args.clips.split(",") if c]
    by_label = {_frames.label(n): n for n in animations}
    unknown = [c for c in wanted if c not in by_label]
    compare = [c for c in args.compare.split(",") if c and c != "all"]
    video = [c for c in args.video.split(",") if c]
    unknown += [c for c in compare + video if c not in by_label]
    if unknown:
        raise common.Failure(f"unknown clips {', '.join(unknown)}; {glb.name} has: {', '.join(sorted(by_label))}")
    if wanted:
        animations = {by_label[c]: animations[by_label[c]] for c in dict.fromkeys(wanted + compare + video)}
    if args.compare == "all":
        compare = sorted(_frames.label(n) for n in animations)
    out = (args.out or _frames.OUT / glb.stem).resolve()
    try:
        window = _frames.parse_window(args.window) if args.window else _frames.WINDOW
    except ValueError as e:
        raise common.Failure(str(e)) from e
    for sub in ("sheets", "frames", "video", "compare", "clips", "closeups"):
        shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    spec = _frames.spec(glb.stem, animations, compare, video, expect.get("seams"), expect.get("fps", _frames.FPS),
                        set(expect.get("loop_suffix", [])), yaw_deg=args.yaw)
    if args.look == "high":
        from . import _showroom
        spec["look"] = "high"
        spec["hdri"] = (common.raw_dir() / _showroom.HDRI).as_posix()
    off = [o for o in args.look_off.split(",") if o]
    if off:
        bad = sorted(set(off) - {"ssao", "soft_shadows", "shadows", "msaa"})
        if bad:
            raise common.Failure(f"--look-off takes ssao, soft_shadows, shadows, msaa; unknown: {', '.join(bad)}")
        if args.look != "high":
            raise common.Failure(f"--look-off needs --look high (got --look {args.look})")
        spec["look_off"] = off
    if args.look_env:
        if args.look != "high":
            raise common.Failure(f"--look-env needs --look high (got --look {args.look})")
        try:
            spec["look_env"] = _frames.parse_look_env(args.look_env)
        except ValueError as e:
            raise common.Failure(str(e)) from e
    if args.lod == "off":
        spec["lod"] = "off"
    if args.dress:
        try:
            spec["dress"] = _frames.dress_spec(args.dress.resolve())
        except ValueError as e:
            raise common.Failure(str(e)) from e
    if args.face:
        if args.face not in by_label:
            raise common.Failure(f"unknown clip {args.face} for --face; {glb.name} has: {', '.join(sorted(by_label))}")
        beside = ""
        if args.face_beside:
            if not args.face_beside.is_file():
                raise common.Failure(f"no approved sheet {args.face_beside.as_posix()}")
            beside = args.face_beside.resolve().as_posix()
        try:
            spec["face"] = _frames.face_spec(glb.stem, by_label[args.face], beside, _frames.parse_rects(args.face_rects))
        except ValueError as e:
            raise common.Failure(f"--face: {e}") from e
    if args.video_camera:
        if not video:
            raise common.Failure("--video-camera needs --video")
        try:
            shots = _frames.parse_closeups(args.video_camera)
        except ValueError as e:
            raise common.Failure(f"--video-camera: {e}") from e
        if len(shots) != 1:
            raise common.Failure(f"--video-camera takes one shot, not {len(shots)}: the videos have one camera")
        spec["video_camera"] = shots[0]
    if args.closeups:
        if args.closeup_clip not in by_label:
            raise common.Failure(f"unknown clip {args.closeup_clip} for --closeups; {glb.name} has: "
                                 f"{', '.join(sorted(by_label))}")
        try:
            spec["closeups"] = _frames.closeup_spec(glb.stem, by_label[args.closeup_clip],
                                                    _frames.parse_closeups(args.closeups), args.closeup_time)
        except ValueError as e:
            raise common.Failure(f"--closeups: {e}") from e
        spec["closeups"]["cells_out"] = bool(args.closeup_cells)
    elif args.closeup_cells:
        raise common.Failure("--closeup-cells needs --closeups")
    for clip in spec["clips"]:
        if clip["open_cycle"]:
            common.warn(f"{clip['label']}: its last key does not repeat its first; one cycle is {clip['cycle_s']:.3f} s, "
                        f"one frame longer than its keys")
    spec["source"] = _source(glb, args.blend)   # the build id Gate 2 checks the videos by (art #196)
    spec_path = out / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=1), encoding="utf-8")

    _godot.clear_staged({glb.stem})
    res_path = _godot.stage(glb, params=_godot.import_params(glb))
    import_lines = _godot.import_project()
    common.say(f"frames: {len(spec['clips'])} animations of {glb.name} in an off-screen Godot window -> {out.as_posix()}")
    w, h = window
    # no sound: with no audio output device Godot's WASAPI logs an ERROR (art #69), and a frame sheet needs none
    code, output = _godot.window(["--path", _godot.PROJECT, "--audio-driver", "Dummy", "-s", _frames.SCRIPT, "--",
                                  res_path, out.as_posix(), spec_path.as_posix()], (w, h), TIMEOUT,
                                  log=out / "godot.log")
    (out / "godot.log").write_text(output, encoding="utf-8")
    lines = _godot.noteworthy(output)
    errors = [ln for ln in output.splitlines() if "FRAMES error" in ln] + [ln for ln in lines if "ERROR" in ln]
    record_path = out / "frames.json"
    if code != 0 or errors or not record_path.is_file():
        raise common.Failure(f"frames.gd failed (exit code {code}): {'; '.join(errors[:5]) or 'see ' + (out / 'godot.log').as_posix()}")
    renderer = next((ln.split("FRAMES renderer ", 1)[1] for ln in output.splitlines() if "FRAMES renderer " in ln), "?")
    common.ok(f"{len(spec['clips'])} sheets in {(out / 'sheets').as_posix()} (renderer {renderer})")
    for line in import_lines + lines:
        common.warn(f"godot: {line}")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    actions = expect.get("actions", {})  # Blender's action of each Godot animation (a loop suffix dropped, art #33)
    for clip in record.get("clips", {}).values():
        clip["action"] = actions.get(clip["name"], clip["name"])
    record_path.write_text(json.dumps(record, indent=1), encoding="utf-8")

    failed = False
    if compare:
        failed |= not _compare(args, glb, out, compare, record)
    if video:
        folders = [str(out / "video" / c) for c in video]
        blender.run_script("encode_clips.py", ["--frames", *folders, "--out", str(out / "clips"), "--fps", str(_frames.FPS)],
                           timeout=TIMEOUT)
        for c in video:
            clip = out / "clips" / f"{c}.mp4"
            if not clip.is_file():
                raise common.Failure(f"encode_clips.py wrote no {clip}")
            common.ok(f"clip {clip.as_posix()} ({clip.stat().st_size // 1024} KB)")
    return 1 if failed else 0


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _source(glb: Path, blend: Path | None) -> dict:
    """The GLB the frames come from and its .blend (--blend, else the one its .export.json names), with their
    SHA-256."""
    if blend is None:
        info = glb.with_name(f"{glb.stem}.export.json")
        if info.is_file():
            blend = Path(json.loads(info.read_text(encoding="utf-8"))["blend"])
    src = {"glb": glb.resolve().as_posix(), "glb_sha256": _sha256(glb), "blend": None, "blend_sha256": None}
    if blend is not None and blend.is_file():
        src["blend"], src["blend_sha256"] = blend.resolve().as_posix(), _sha256(blend)
    return src


def _compare(args: argparse.Namespace, glb: Path, out: Path, compare: list[str], record: dict) -> bool:
    blend = args.blend
    if blend is None:
        info = glb.with_name(f"{glb.stem}.export.json")
        if info.is_file():
            blend = Path(json.loads(info.read_text(encoding="utf-8"))["blend"])
    if blend is None or not blend.is_file():
        raise common.Failure(f"no character .blend for the comparison ({blend}); pass --blend or --compare ''")
    folder = out / "compare"
    blender.run_script("compare_frames.py", ["--blend", str(blend), "--frames", str(out / "frames.json"),
                                             "--clips", ",".join(compare), "--out", str(folder)], timeout=TIMEOUT)
    joints = json.loads((folder / "blender_joints.json").read_text(encoding="utf-8"))
    result = _frames.compare_joints(record, joints)
    (folder / "compare.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    good = True
    for short, r in result.items():
        text = (f"{short}: {r['joints']} joints and {r['axis_points']} axis points at {len(r['per_time_mm'])} times, "
                f"Godot and Blender within {r['max_mm']:.3f} mm "
                f"(worst {r['where']}; allowed {_frames.JOINT_TOLERANCE_M * 1000:.0f} mm) -> {(folder / (short + '.png')).as_posix()}")
        (common.ok if r["match"] else common.bad)(text)
        good &= r["match"]
    return good
