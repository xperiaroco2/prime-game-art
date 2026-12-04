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
##   shadow on or off. <name>.png. A cell may instead hold "dist" (art#415 r3, the game distance): a perspective
##   camera of "fov" degrees (75) `dist` metres away at "eye_y" (1.6 m), aimed at the place, its centre `STILL` pixels
##   cut from the window unscaled (the pixels she has in the game's 720p window); "at_y" sets the place's height
##   (world, m) instead of the bone's; or "image" (a PNG path) and "rect" [x, y, w, h], scaled by "scale" and centred
##   on the cell (a reference, e.g. the approved concept, beside the shots). "cells_out": true also writes each cell as
##   <name>/<k>.png. A cell's clip "rest" shows the rest pose.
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
	if clip == "rest":  # art#415 r3: the rest pose, the shape without the clips' skinning
		ap.stop()
		(_chars[i]["sk"] as Skeleton3D).reset_bone_poses()
		return true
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
		if cell.has("image"):
			cells.append(_ref_cell(cell))
			continue
		var i: int = int(cell.get("char", 0))
		_show([i])
		_pose(i, cell.get("clip", "Idle"), float(cell.get("t", 0.0)))
		var sk: Skeleton3D = _chars[i]["sk"]
		var b: int = sk.find_bone(cell.get("bone", "Hips"))
		var at: Vector3 = sk.global_transform * sk.get_bone_global_pose(maxi(b, 0)).origin
		var off: Array = cell.get("offset", [0.0, 0.0, 0.0])
		at += Vector3(float(off[0]), float(off[1]), float(off[2]))
		if cell.has("at_y"):
			at.y = float(cell["at_y"])
		for sm: ShaderMaterial in _chars[i]["mats"]:
			sm.set_shader_parameter("debug_mode", int(cell.get("debug", 0)))
		_key.shadow_enabled = bool(cell.get("shadow", true))
		var yaw := deg_to_rad(float(cell.get("yaw", 0.0)))
		if cell.has("dist"):
			_cam.projection = Camera3D.PROJECTION_PERSPECTIVE
			_cam.fov = float(cell.get("fov", 75.0))
			var d: float = float(cell["dist"])
			_cam.position = Vector3(at.x + sin(yaw) * d, float(cell.get("eye_y", 1.6)), at.z + cos(yaw) * d)
			_cam.look_at(at)
			cells.append(await _grab_native(STILL))
			_cam.fov = 22.0
		else:
			_cam.projection = Camera3D.PROJECTION_ORTHOGONAL
			_cam.size = float(cell.get("height", 0.4))
			_cam.position = at + Vector3(sin(yaw), float(cell.get("pitch_y", 0.0)), cos(yaw)).normalized() * 4.0
			_cam.look_at(at)
			cells.append(await _grab(STILL))
		for sm: ShaderMaterial in _chars[i]["mats"]:
			sm.set_shader_parameter("debug_mode", 0)
		_key.shadow_enabled = true
	_cam.projection = Camera3D.PROJECTION_PERSPECTIVE
	_sheet(cells, STILL, int(shot.get("cols", 4))).save_png(out.path_join(shot["name"] + ".png"))
	if bool(shot.get("cells_out", false)):
		DirAccess.make_dir_recursive_absolute(out.path_join(shot["name"]))
		for k: int in cells.size():
			cells[k].save_png(out.path_join(shot["name"]).path_join("%02d.png" % k))


## The window's centre, `size` pixels, unscaled: what a camera at game distance gives her on screen.
func _grab_native(size: Vector2i) -> Image:
	for _i: int in 6:
		await process_frame
	await RenderingServer.frame_post_draw
	var img: Image = root.get_texture().get_image()
	img.convert(Image.FORMAT_RGB8)
	return img.get_region(Rect2i((img.get_width() - size.x) / 2, (img.get_height() - size.y) / 2, size.x, size.y))


## A reference cell: a rectangle of a PNG, scaled and centred on the studio's background.
func _ref_cell(cell: Dictionary) -> Image:
	var src: Image = Image.load_from_file(String(cell["image"]))
	src.convert(Image.FORMAT_RGB8)
	var r: Array = cell["rect"]
	var sub: Image = src.get_region(Rect2i(int(r[0]), int(r[1]), int(r[2]), int(r[3])))
	var k: float = float(cell.get("scale", 1.0))
	sub.resize(maxi(1, roundi(sub.get_width() * k)), maxi(1, roundi(sub.get_height() * k)), Image.INTERPOLATE_LANCZOS)
	var img := Image.create(STILL.x, STILL.y, false, Image.FORMAT_RGB8)
	img.fill(BACKGROUND)
	var w: int = mini(sub.get_width(), STILL.x)
	var h: int = mini(sub.get_height(), STILL.y)
	img.blit_rect(sub, Rect2i((sub.get_width() - w) / 2, (sub.get_height() - h) / 2, w, h),
		Vector2i((STILL.x - w) / 2, (STILL.y - h) / 2))
	return img
