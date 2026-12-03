extends "res://alien/char_shots.gd"
## Packaged aliens beside each other at one scale (art body-b-m8 step 3: the axolotl on body B beside the chameleon
## v2), in the runner's off-screen window (1280x720), char_shots.gd's studio stage over a grey floor. Each package
## staged as alien-package --check does (res://import/pkg_<id>/) and dressed with its own look/alien_dress.gd.
## Job "chars": [{"dir", "id"}]; "out"; "shots": a list of
## - {"kind": "clip", "name", "clip", "yaw", "secs", "chars": [indices], "height", "centre_y", "gap", "video"}: the
##   clip played on every listed character at the same time, side by side across the view (`gap` metres apart), an
##   orthographic camera `height` metres tall (one scale for all) at `yaw` degrees (0 the front, 90 their left side);
##   <name>.png, six phases over the shot (two rows of three, 1280 px); with "video" also <name>/0000.png... at 24 fps;
## - {"kind": "stills", "name", "cols", "cells": [{"char", "clip", "t", "bone", "offset", "height", "yaw", "debug",
##   "shadow"}]}: close-ups (square 420 px), each at its clip's time, centred on a bone's place plus an offset, the
##   alien shader's debug_mode (0 as built, 3 albedo only, 2 geometry only, 1 the normal map only) and the key light's
##   shadow on or off. <name>.png.
## Prints "BESIDE <name> ok" per shot. Args after "--": <job.json>

const STILL := Vector2i(420, 420)

var _chars: Array = []  # [{node, ap, sk, mats}]


func _clip_name(ap: AnimationPlayer, clip: String) -> String:
	for n: String in [clip, clip + "_Loop"]:
		if ap.has_animation(n):
			return n
	return ""


func _run() -> void:
	var job: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
	var out: String = job["out"]
	_stage("")
	_apply_fix({})
	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(60.0, 60.0)
	var gm := StandardMaterial3D.new()
	gm.albedo_color = Color(0.33, 0.34, 0.36)
	gm.roughness = 0.9
	plane.material = gm
	ground.mesh = plane
	root.add_child(ground)
	for c: Dictionary in job["chars"]:
		var scene: PackedScene = load(String(c["dir"]).path_join(String(c["id"]) + ".glb"))
		var node: Node3D = scene.instantiate()
		root.add_child(node)
		var dress: GDScript = load(String(c["dir"]).path_join("look/alien_dress.gd"))
		var mats: Array[ShaderMaterial] = dress.dress_from(node, String(c["dir"]).path_join("look/%s_look.json" % c["id"]))
		var ap: AnimationPlayer = node.find_children("*", "AnimationPlayer", true, false)[0]
		ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
		var sk: Skeleton3D = node.find_children("*", "Skeleton3D", true, false)[0]
		_chars.append({"node": node, "ap": ap, "sk": sk, "mats": mats})
		print("BESIDE clips %s: %s" % [c["id"], ", ".join(Array(ap.get_animation_list()))])
	for shot: Dictionary in job["shots"]:
		if shot["kind"] == "clip":
			await _clip(shot, out)
		else:
			await _stills(shot, out)
		print("BESIDE %s ok" % shot["name"])
	quit(0)


func _show(only: Array) -> void:
	for i: int in _chars.size():
		(_chars[i]["node"] as Node3D).visible = only.has(i)


func _pose(i: int, clip: String, t: float) -> bool:
	var ap: AnimationPlayer = _chars[i]["ap"]
	var n := _clip_name(ap, clip)
	if n == "":
		return false
	if ap.current_animation != n:
		ap.play(n)
	ap.seek(fmod(t, ap.get_animation(n).length) if ap.get_animation(n).loop_mode != Animation.LOOP_NONE
		else minf(t, ap.get_animation(n).length), true)
	return true


func _clip(shot: Dictionary, out: String) -> void:
	var idx: Array = []
	for v: Variant in shot["chars"]:  # JSON numbers are floats; Array.has() compares by type
		idx.append(int(v))
	var yaw := deg_to_rad(float(shot.get("yaw", 0.0)))
	var right := Vector3(cos(yaw), 0.0, -sin(yaw))
	var gap: float = float(shot.get("gap", 0.9))
	_show(idx)
	for k: int in idx.size():
		(_chars[idx[k]]["node"] as Node3D).position = right * gap * (float(k) - (idx.size() - 1) * 0.5)
	var length := 0.0
	for i: int in idx:
		var ap: AnimationPlayer = _chars[i]["ap"]
		var n := _clip_name(ap, shot["clip"])
		if n != "":
			length = maxf(length, ap.get_animation(n).length)
	var secs: float = float(shot.get("secs", maxf(length, 1.0)))
	var count: int = int(round(secs * FPS))
	_cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	_cam.size = float(shot.get("height", 2.0))
	var c := Vector3(0.0, float(shot.get("centre_y", 0.95)), 0.0)
	_cam.position = c + Vector3(sin(yaw), 0.0, cos(yaw)) * 6.0
	_cam.look_at(c)
	var video: bool = bool(shot.get("video", false))
	if video:
		DirAccess.make_dir_recursive_absolute(out.path_join(shot["name"]))
	var picks: Array[int] = []
	for p: int in 6:
		picks.append(int(float(p) * count / 6.0))
	var cells: Array[Image] = []
	for f: int in count:
		for i: int in idx:
			_pose(i, shot["clip"], f / FPS)
		if not video and not picks.has(f):
			continue
		await process_frame
		await RenderingServer.frame_post_draw
		var img: Image = root.get_texture().get_image()
		img.convert(Image.FORMAT_RGB8)
		if video:
			img.save_png(out.path_join(shot["name"]).path_join("%04d.png" % f))
		if picks.has(f):
			var small: Image = img.duplicate()
			small.resize(424, 238, Image.INTERPOLATE_LANCZOS)
			cells.append(small)
	_sheet(cells, Vector2i(424, 238), 3).save_png(out.path_join(shot["name"] + ".png"))
	_cam.projection = Camera3D.PROJECTION_PERSPECTIVE
	for i: int in _chars.size():
		(_chars[i]["node"] as Node3D).position = Vector3.ZERO


func _stills(shot: Dictionary, out: String) -> void:
	var cells: Array[Image] = []
	for cell: Dictionary in shot["cells"]:
		var i: int = int(cell.get("char", 0))
		_show([i])
		_pose(i, cell.get("clip", "Idle"), float(cell.get("t", 0.0)))
		var sk: Skeleton3D = _chars[i]["sk"]
		var b: int = sk.find_bone(cell.get("bone", "Hips"))
		var at: Vector3 = sk.global_transform * sk.get_bone_global_pose(maxi(b, 0)).origin
		var off: Array = cell.get("offset", [0.0, 0.0, 0.0])
		at += Vector3(float(off[0]), float(off[1]), float(off[2]))
		for sm: ShaderMaterial in _chars[i]["mats"]:
			sm.set_shader_parameter("debug_mode", int(cell.get("debug", 0)))
		_key.shadow_enabled = bool(cell.get("shadow", true))
		_cam.projection = Camera3D.PROJECTION_ORTHOGONAL
		_cam.size = float(cell.get("height", 0.4))
		var yaw := deg_to_rad(float(cell.get("yaw", 0.0)))
		_cam.position = at + Vector3(sin(yaw), float(cell.get("pitch_y", 0.0)), cos(yaw)).normalized() * 4.0
		_cam.look_at(at)
		cells.append(await _grab(STILL))
		for sm: ShaderMaterial in _chars[i]["mats"]:
			sm.set_shader_parameter("debug_mode", 0)
		_key.shadow_enabled = true
	_cam.projection = Camera3D.PROJECTION_PERSPECTIVE
	_sheet(cells, STILL, int(shot.get("cols", 4))).save_png(out.path_join(shot["name"] + ".png"))
