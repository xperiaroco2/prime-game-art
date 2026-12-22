extends SceneTree
## Motion frame sheets of an imported character, rendered by Godot itself in a real window for `tools/run.py frames`
## (docs/godot.md). Never headless and never minimized (Godot does not draw then, so frame_post_draw never fires); the
## runner opens the window off-screen like the game's `tools\run.cmd shot`:
##   PRIME_WINDOW=480x600 godot --path godot --position 30000,30000 --resolution 1x1 -s res://frames/frames.gd
##       -- <res://import/x.glb> <out folder> <spec.json>
## spec.json: {"character": id, "cell": [w, h], "yaw_deg": 35, "pitch_deg": 8, "light_turn_deg": 0, "fps": 24,
##             "clips": [{"name": animation, "label": short name, "times": [s, ...], "note": title text,
##                        "video_frames": n, "keep": bool, "video": bool}]}
## For each clip, one fixed orthographic three-quarter camera frames the whole character over all its sample times;
## each time is rendered (seek with update, then the next drawn frame), labelled, scaled to the cell and placed in
## sheets/<label>.png under a title band. "keep" also saves frames/<label>/<i>.png at window size, "video" saves every
## frame of one cycle at fps as video/<label>/<i>.png. frames.json records the cameras, the times and every joint's
## world position at each time, with each bone's two axis points (Character.axis_points). Prints FRAMES saved <path>, or FRAMES error <why> and exits 1.
## Optional: "face" (sheets/face.png, its own fixed light) and "closeups" (sheets/closeups.png: `frames --closeups
## 'label@x,y,z[~Bone]/size/yaw[/pitch];...'` (~Bone: the rest point carried with that bone into the pose) at --closeup-clip's --closeup-time (default its first frame), orthographic,
## two per row, the light turned with each shot's yaw); light_turn_deg comes from `frames --yaw`. "video_camera" (one
## such shot, `frames --video-camera`): the video frames from that close-up camera instead of the clip sheet's.
## A "closeups" entry with "cells_out" (`frames --closeup-cells`) also saves each close-up unlabelled at window size as
## closeups/<label>.png (the likeness gate's renders, prime-game#1799).
## "dress" (`frames --dress <id>_look.json`): the character in its game look before anything renders: the package's
## look file put on its `*_static_skin` and `*_body_skin` surfaces as the game's character_rig does (the package's
## alien_dress.gd: alien_static.gdshader, the mask, the constant maps, the base skin, the levers); the spec carries the
## look with its mask as an absolute path. A dress that finds no `*_static_skin` surface fails the run.

const Offscreen = preload("res://lib/offscreen.gd")
const AlienStatic = preload("res://alien/alien_static.gd")
const Character = preload("res://lib/character.gd")
const LookLights = preload("res://showroom/look_lights.gd")
const WATCHDOG_S: float = 600.0
const BACKGROUND: Color = Color(0.80, 0.80, 0.82)
const FLOOR: Color = Color(0.66, 0.66, 0.68)
const INK: Color = Color(0.12, 0.12, 0.14)
const TITLE_H: int = 52
const GAP: int = 4
const MARGIN: float = 1.10

var _label: Label
var _scene: Node
var _skeleton: Skeleton3D
var _player: AnimationPlayer
var _camera: Camera3D
var _rig: Node3D  # the three studio lights; turned by the spec's light_turn_deg so they keep their place to the camera


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if DisplayServer.get_name() == "headless":
		_fail("running headless; frames needs a real window")
		return
	var placed: String = Offscreen.place()  # first: Godot opened the window at the screen's corner (#214)
	if placed != "":
		_fail(placed)
		return
	if args.size() < 3:
		_fail("usage: -- <res://import/x.glb> <out folder> <spec.json>")
		return
	create_timer(WATCHDOG_S).timeout.connect(_fail.bind("not done within %d s" % WATCHDOG_S))
	print("FRAMES renderer ", RenderingServer.get_current_rendering_driver_name(), " ",
			RenderingServer.get_current_rendering_method())
	var spec: Variant = Character.read_json(args[2])
	if not (spec is Dictionary and spec.has("clips") and spec.has("cell")):
		_fail("%s is not a frames spec (give an absolute path)" % args[2])
		return
	_run(args[0], args[1], spec)


func _run(scene_path: String, out_dir: String, spec: Dictionary) -> void:
	_scene = Character.instance(scene_path, root)
	if _scene == null:
		_fail("cannot load %s" % scene_path)
		return
	var skeletons: Array[Node] = Character.nodes_of(_scene, "Skeleton3D")
	var players: Array[Node] = Character.nodes_of(_scene, "AnimationPlayer")
	if skeletons.size() != 1 or players.size() != 1:
		_fail("%d skeletons and %d animation players, not one each" % [skeletons.size(), players.size()])
		return
	_skeleton = skeletons[0] as Skeleton3D
	_player = players[0] as AnimationPlayer
	if spec.has("dress"):
		var dressed: int = _dress(spec["dress"] as Dictionary)
		if dressed == 0:
			_fail("dress: no *_static_skin surface to put the game look on")
			return
		print("FRAMES dressed ", dressed, " surfaces in the game look")
	if str(spec.get("lod", "")) == "off":
		root.mesh_lod_threshold = 0.0  # the full mesh at any distance (H1g: the fingers' facets)
	if str(spec.get("look", "")) == "high":
		_game_stage(str(spec.get("hdri", "")), spec.get("look_off", []), spec.get("look_env", {}))
	else:
		_stage()
	_rig.rotation.y = deg_to_rad(float(spec.get("light_turn_deg", 0.0)))
	await process_frame
	var size: Vector2i = root.get_visible_rect().size
	var cell: Vector2i = Vector2i(int(spec["cell"][0]), int(spec["cell"][1]))
	var record: Dictionary = {"character": spec["character"], "window": [size.x, size.y], "cell": [cell.x, cell.y],
			"godot": Engine.get_version_info()["string"], "clips": {}}
	for clip: Dictionary in spec["clips"]:
		var name: String = clip["name"]
		if not _player.has_animation(name):
			_fail("no animation %s" % name)
			return
		var times: Array = clip["times"]
		var cam: Dictionary = _frame(name, times, float(spec["yaw_deg"]), float(spec["pitch_deg"]), size)
		var entry: Dictionary = {"name": name, "label": clip["label"], "times": times, "camera": cam, "joints": []}
		var shots: Array[Image] = []
		for i: int in times.size():
			var t: float = times[i]
			var image: Image = await _shot(name, t, "%s   f%s   %.2f s" % [clip["label"], _frame_label(t, spec["fps"]), t])
			var joints: Dictionary = Character.joints(_skeleton)
			joints.merge(Character.axis_points(_skeleton))
			entry["joints"].append(joints)
			if clip.get("keep", false):
				_save(image, "%s/frames/%s/%02d.png" % [out_dir, clip["label"], i])
			shots.append(image)
		var title: String = "%s   %s   %d frames, %s   (Godot %s)" % [
				spec["character"], clip["label"], times.size(), clip["note"],
				Engine.get_version_info()["string"].get_slice("-", 0)]
		var sheet: Image = await _sheet(shots, cell, title)
		_save(sheet, "%s/sheets/%s.png" % [out_dir, clip["label"]])
		if clip.get("video", false):
			var n: int = int(clip["video_frames"])  # a closed loop's last frame is its first; else up to the last
			var vcam: Dictionary = spec.get("video_camera", {})
			for f: int in n:
				if not vcam.is_empty():  # a close-up video: the shot's camera each frame (a ~Bone target follows the pose)
					Character.pose_at(_player, _skeleton, name, f / float(spec["fps"]))
					entry["video_camera"] = _point_frame(vcam)
					_rig.rotation.y = deg_to_rad(float(vcam["light_turn_deg"]))
				var img: Image = await _shot(name, f / float(spec["fps"]), "%s   %s" % [spec["character"], clip["label"]])
				_save(img, "%s/video/%s/%04d.png" % [out_dir, clip["label"], f])
			entry["video_frames"] = n
			_rig.rotation.y = deg_to_rad(float(spec.get("light_turn_deg", 0.0)))
		record["clips"][clip["label"]] = entry
		print("FRAMES sheet ", clip["label"], " ", times.size(), " frames")
	if spec.has("face"):
		var face: Dictionary = spec["face"]
		if not _player.has_animation(face["clip"]):
			_fail("no animation %s for the face close-up" % face["clip"])
			return
		var shots: Array[Image] = []
		var beside: String = face.get("beside", "")
		if beside != "":
			var approved: Image = Image.load_from_file(beside)
			if approved == null:
				_fail("cannot read %s" % beside)
				return
			for r: Array in face["beside_rects"]:
				shots.append(approved.get_region(Rect2i(int(r[0]), int(r[1]), int(r[2]), int(r[3]))))
		var cams: Array = []
		_rig.rotation.y = 0.0  # the face sheet keeps the studio light as approved: --yaw turns only the clip sheets'
		for yaw: float in face["yaws"]:
			cams.append(_face_frame(face["clip"], float(face["t"]), float(yaw), float(face["pitch_deg"]), size))
			shots.append(await _shot(face["clip"], float(face["t"]), "Godot  yaw %d" % int(yaw)))
		_rig.rotation.y = deg_to_rad(float(spec.get("light_turn_deg", 0.0)))
		var sheet: Image = await _sheet(shots, Vector2i(int(face["cell"][0]), int(face["cell"][1])), face["title"])
		_save(sheet, "%s/sheets/face.png" % out_dir)
		record["face"] = {"clip": face["clip"], "t": face["t"], "cameras": cams, "beside": beside}
		print("FRAMES sheet face ", shots.size(), " cells")
	if spec.has("closeups"):
		var cu: Dictionary = spec["closeups"]
		if not _player.has_animation(cu["clip"]):
			_fail("no animation %s for the close-ups" % cu["clip"])
			return
		var shots: Array[Image] = []
		var cams: Array = []
		for s: Dictionary in cu["shots"]:
			if s.has("bone"):
				Character.pose_at(_player, _skeleton, cu["clip"], float(cu["t"]))
			cams.append(_point_frame(s))
			_rig.rotation.y = deg_to_rad(float(s["light_turn_deg"]))
			var cells_out: bool = bool(cu.get("cells_out", false))
			var text: String = "" if cells_out else "%s   %s" % [spec["character"], s["label"]]
			var shot: Image = await _shot(cu["clip"], float(cu["t"]), text)
			if cells_out:
				_save(shot, "%s/closeups/%s.png" % [out_dir, s["label"]])
			shots.append(shot)
		_rig.rotation.y = deg_to_rad(float(spec.get("light_turn_deg", 0.0)))
		var sheet: Image = await _sheet(shots, Vector2i(int(cu["cell"][0]), int(cu["cell"][1])), cu["title"],
				int(cu["cols"]))
		_save(sheet, "%s/sheets/closeups.png" % out_dir)
		record["closeups"] = {"clip": cu["clip"], "t": cu["t"], "cameras": cams}
		print("FRAMES sheet closeups ", shots.size(), " cells")
	var json_path: String = "%s/frames.json" % out_dir
	if not Character.write_json(json_path, record):
		_fail("cannot write %s" % json_path)
		return
	print("FRAMES saved ", json_path)
	quit(0)


## Studio-like light on a neutral background: a key light with soft shadows, a fill and a rim light, ambient light, a
## floor at y = 0, and a label in the lower left.
func _stage() -> void:
	var viewport: Viewport = root
	viewport.msaa_3d = Viewport.MSAA_4X
	var env: Environment = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = BACKGROUND
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(1, 1, 1)
	env.ambient_light_energy = 0.55
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	var world: WorldEnvironment = WorldEnvironment.new()
	world.environment = env
	root.add_child(world)
	_rig = Node3D.new()
	root.add_child(_rig)
	# Soft specular: the pack's materials are metallic 0.4, roughness 0.42, and a full-strength highlight turns single
	# flat faces white (a checkerboard of glints on dark clothes and faces) that hides the motion.
	_light(Vector3(-2.0, 3.2, 3.0), 1.05, true, 0.15)
	_light(Vector3(3.0, 1.6, 2.0), 0.35, false, 0.0)
	_light(Vector3(0.5, 2.5, -3.0), 0.30, false, 0.0)
	var floor_mesh: MeshInstance3D = MeshInstance3D.new()
	var plane: PlaneMesh = PlaneMesh.new()
	plane.size = Vector2(200, 200)  # its far edge stays out of the frame
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.albedo_color = FLOOR
	mat.roughness = 1.0
	plane.material = mat
	floor_mesh.mesh = plane
	root.add_child(floor_mesh)
	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.far = 100.0
	root.add_child(_camera)
	_camera.make_current()
	var layer: CanvasLayer = CanvasLayer.new()
	root.add_child(layer)
	_label = Label.new()
	_label.add_theme_font_size_override("font_size", 20)
	_label.add_theme_color_override("font_color", INK)
	_label.position = Vector2(12, 8)
	layer.add_child(_label)


## The game's look (art #196, E1b): look_presets.json's High preset (approved 2026-10-13, lights D since 10-19): AgX at
## exposure 0.9, the studio sky's ambient (0.12, half sky) and reflections, SSAO 0.6 / 1.5, soft shadows (filter
## quality 4, the key's angular distance 1.5), MSAA 4x, and the approved directional lights; the floor, background,
## camera and label as _stage's. hdri: the studio sky's .hdr (missing: a ProceduralSky). off: parts of the look
## The game look on _scene (the package's alien_dress.dress, step for step): alien_static.gdshader on the head's
## `*_static_skin` surfaces, apply_body on the `*_body_skin` ones, the look's levers on all. look: the package's
## <id>_look.json with "mask" (and "accent", "gill" when there) as absolute paths. Returns the surfaces dressed.
func _dress(look: Dictionary) -> int:
	var slots: Array[Texture2D] = []
	for k: String in ["accent", "gill"]:
		slots.append(AlienStatic.data_texture(str(look[k])) if look.has(k) else null)
	var bases: Dictionary = look.get("bases", {})
	var mats: Array[ShaderMaterial] = AlienStatic.apply(_scene, AlienStatic.data_texture(str(look["mask"])),
		_srgb(look["base_skin"] as Array), _const_tex(look["detail"] as Array), null, null, slots[0], bases, slots[1])
	if mats.is_empty():
		return 0
	mats.append_array(AlienStatic.apply_body(_scene, mats[0], _const_tex(look["body_mask"] as Array), null,
		_const_tex(look["body_detail"] as Array)))
	var params: Dictionary = look["params"]
	for sm: ShaderMaterial in mats:
		for k: String in params:
			sm.set_shader_parameter(k, params[k])
	if look.has("skin"):  # the look's own skin, darker than the build's paint (art #450)
		AlienStatic.set_own_skin(mats, _srgb(look["skin"] as Array), float(look.get("light_gain", 1.0)))
	return mats.size()


static func _srgb(a: Array) -> Color:
	return Color(float(a[0]), float(a[1]), float(a[2]))


## A constant map: a 4 x 4 texture of one value ([r, g, b(, a)], data, not colour), as alien_dress.gd makes it.
static func _const_tex(c: Array) -> Texture2D:
	var img := Image.create(4, 4, false, Image.FORMAT_RGBA8)
	img.fill(Color(float(c[0]), float(c[1]), float(c[2]), float(c[3]) if c.size() > 3 else 1.0))
	return ImageTexture.create_from_image(img)


## switched off for a diagnosis (`--look-off`: ssao, soft_shadows, shadows, msaa; art#431). env: the Environment's
## tonemap_exposure and glow_* set to a map's values (`--look-env`, the likeness gate's game look, prime-game#1799);
## glow is on when glow_intensity is above 0.
func _game_stage(hdri: String, off: Array = [], env_over: Dictionary = {}) -> void:
	root.msaa_3d = Viewport.MSAA_DISABLED if "msaa" in off else Viewport.MSAA_4X
	var env: Environment = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = BACKGROUND
	var sky: Sky = Sky.new()
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	var image: Image = Image.load_from_file(hdri) if hdri != "" and FileAccess.file_exists(hdri) else null
	if image != null and not image.is_empty():
		var pano: PanoramaSkyMaterial = PanoramaSkyMaterial.new()
		pano.panorama = ImageTexture.create_from_image(image)
		sky.sky_material = pano
	else:
		sky.sky_material = ProceduralSkyMaterial.new()
	env.sky = sky
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 0.9
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.5
	env.ambient_light_color = Color(1.0, 0.8, 0.62)
	env.ambient_light_energy = 0.12
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ssao_enabled = not "ssao" in off
	env.ssao_radius = 0.6
	env.ssao_intensity = 1.5
	env.ssao_light_affect = 0.2
	for key: String in env_over:
		env.set(key, float(env_over[key]))
	env.glow_enabled = float(env_over.get("glow_intensity", 0.0)) > 0.0
	var world: WorldEnvironment = WorldEnvironment.new()
	world.environment = env
	root.add_child(world)
	RenderingServer.directional_soft_shadow_filter_set_quality(
		RenderingServer.SHADOW_QUALITY_HARD if "soft_shadows" in off else RenderingServer.SHADOW_QUALITY_SOFT_ULTRA)
	RenderingServer.directional_shadow_atlas_set_size(4096, true)
	_rig = Node3D.new()
	root.add_child(_rig)
	for l: Dictionary in LookLights.directional():
		var at: Array = l["at"]
		var aim: Array = l.get("look_at", [0.0, 0.9, 0.0])
		var light: DirectionalLight3D = DirectionalLight3D.new()
		_rig.add_child(light)
		light.look_at_from_position(Vector3(at[0], at[1], at[2]), Vector3(aim[0], aim[1], aim[2]))
		light.light_energy = float(l["energy"])
		light.light_specular = float(l.get("specular", 0.0))
		light.shadow_enabled = bool(l.get("shadow", false)) and not "shadows" in off
		if light.shadow_enabled:
			light.light_angular_distance = 0.0 if "soft_shadows" in off else 1.5
			light.shadow_blur = 1.0
			light.directional_shadow_max_distance = 12.0
	var floor_mesh: MeshInstance3D = MeshInstance3D.new()
	var plane: PlaneMesh = PlaneMesh.new()
	plane.size = Vector2(200, 200)
	var mat: StandardMaterial3D = StandardMaterial3D.new()
	mat.albedo_color = FLOOR
	mat.roughness = 1.0
	plane.material = mat
	floor_mesh.mesh = plane
	root.add_child(floor_mesh)
	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.far = 100.0
	root.add_child(_camera)
	_camera.make_current()
	var layer: CanvasLayer = CanvasLayer.new()
	root.add_child(layer)
	_label = Label.new()
	_label.add_theme_font_size_override("font_size", 20)
	_label.add_theme_color_override("font_color", INK)
	_label.position = Vector2(12, 8)
	layer.add_child(_label)


func _light(at: Vector3, energy: float, shadow: bool, specular: float) -> void:
	var light: DirectionalLight3D = DirectionalLight3D.new()
	_rig.add_child(light)
	light.look_at_from_position(at, Vector3(0, 0.9, 0))
	light.light_energy = energy
	light.light_specular = specular
	light.shadow_enabled = shadow
	if shadow:
		light.shadow_blur = 2.0
		light.directional_shadow_max_distance = 12.0


## One fixed camera for the clip: yaw from the front (+Z) toward the character's left (+X), pitch up; its orthographic
## size fits the skinned vertices at every sample time, with a margin.
func _frame(name: String, times: Array, yaw_deg: float, pitch_deg: float, size: Vector2i) -> Dictionary:
	var yaw: float = deg_to_rad(yaw_deg)
	var pitch: float = deg_to_rad(pitch_deg)
	var back: Vector3 = Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch))
	var right: Vector3 = Vector3.UP.cross(back).normalized()
	var up: Vector3 = back.cross(right).normalized()
	var lo: Vector2 = Vector2(INF, INF)
	var hi: Vector2 = Vector2(-INF, -INF)
	var depth: float = 0.0
	var count: int = 0
	for t: float in times:
		Character.pose_at(_player, _skeleton, name, t)
		for mesh: MeshInstance3D in Character.meshes(_scene):
			for p: Vector3 in Character.skinned_points(mesh, 3):
				var q: Vector2 = Vector2(p.dot(right), p.dot(up))
				lo = lo.min(q)
				hi = hi.max(q)
				depth += p.dot(back)
				count += 1
	var mid: Vector2 = (lo + hi) * 0.5
	var extent: Vector2 = hi - lo
	var aspect: float = float(size.x) / float(size.y)
	var ortho: float = maxf(extent.y, extent.x / aspect) * MARGIN
	# room for the label above the head
	ortho += 40.0 / float(size.y) * ortho
	var centre: Vector3 = right * mid.x + up * mid.y + back * (depth / maxf(count, 1))
	centre += up * (20.0 / float(size.y) * ortho)
	_camera.size = ortho
	_camera.look_at_from_position(centre + back * 10.0, centre, up)
	return {"centre": Character.vec(centre), "back": Character.vec(back), "up": Character.vec(up),
			"right": Character.vec(right), "distance": 10.0, "ortho_size": snappedf(ortho, 0.00001),
			"yaw_deg": yaw_deg, "pitch_deg": pitch_deg, "projection": "orthogonal, size = the vertical extent"}


## A close-up camera on one point (spec closeups): orthographic, the view's height the shot's size, from its yaw
## and pitch, the light turned with it by the caller.
func _point_frame(s: Dictionary) -> Dictionary:
	var yaw: float = deg_to_rad(float(s["yaw_deg"]))
	var pitch: float = deg_to_rad(float(s["pitch_deg"]))
	var back: Vector3 = Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch))
	var right: Vector3 = Vector3.UP.cross(back).normalized()
	var up: Vector3 = back.cross(right).normalized()
	var at: Vector3 = Vector3(float(s["target"][0]), float(s["target"][1]), float(s["target"][2]))
	if s.has("bone"):  # a rest-pose point carried with the bone into the posed frame (the caller posed it)
		var b: int = _skeleton.find_bone(String(s["bone"]))
		if b < 0:
			_fail("no bone %s for the close-up %s" % [s["bone"], s["label"]])
		else:
			var sk: Transform3D = _skeleton.global_transform
			at = sk * _skeleton.get_bone_global_pose(b) * _skeleton.get_bone_global_rest(b).affine_inverse() 					* (sk.affine_inverse() * at)
	_camera.size = float(s["size"])
	_camera.look_at_from_position(at + back * 10.0, at, up)
	return {"label": s["label"], "target": Character.vec(at), "back": Character.vec(back),
			"ortho_size": float(s["size"]), "yaw_deg": float(s["yaw_deg"]), "pitch_deg": float(s["pitch_deg"])}


## A close-up camera on the head: it fits the skinned vertices above the Head bone's origin (face, hair, ears) at
## one time of one clip, with the window's aspect and a margin.
func _face_frame(name: String, t: float, yaw_deg: float, pitch_deg: float, size: Vector2i) -> Dictionary:
	var yaw: float = deg_to_rad(yaw_deg)
	var pitch: float = deg_to_rad(pitch_deg)
	var back: Vector3 = Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch))
	var right: Vector3 = Vector3.UP.cross(back).normalized()
	var up: Vector3 = back.cross(right).normalized()
	Character.pose_at(_player, _skeleton, name, t)
	var head: int = _skeleton.find_bone("Head")
	var floor_y: float = -INF
	if head >= 0:
		floor_y = (_skeleton.global_transform * _skeleton.get_bone_global_pose(head)).origin.y - 0.04
	var lo: Vector2 = Vector2(INF, INF)
	var hi: Vector2 = Vector2(-INF, -INF)
	var depth: float = 0.0
	var count: int = 0
	for mesh: MeshInstance3D in Character.meshes(_scene):
		for p: Vector3 in Character.skinned_points(mesh, 1):
			if p.y < floor_y:
				continue
			var q: Vector2 = Vector2(p.dot(right), p.dot(up))
			lo = lo.min(q)
			hi = hi.max(q)
			depth += p.dot(back)
			count += 1
	var mid: Vector2 = (lo + hi) * 0.5
	var extent: Vector2 = hi - lo
	var ortho: float = maxf(extent.y, extent.x / (float(size.x) / float(size.y))) * MARGIN
	var centre: Vector3 = right * mid.x + up * mid.y + back * (depth / maxf(count, 1))
	_camera.size = ortho
	_camera.look_at_from_position(centre + back * 10.0, centre, up)
	return {"centre": Character.vec(centre), "back": Character.vec(back), "ortho_size": snappedf(ortho, 0.00001),
			"yaw_deg": yaw_deg, "pitch_deg": pitch_deg, "above_y": snappedf(floor_y, 0.0001), "points": count}


func _shot(name: String, t: float, text: String) -> Image:
	Character.pose_at(_player, _skeleton, name, t)
	_label.text = text
	await process_frame
	await process_frame
	await RenderingServer.frame_post_draw
	return root.get_texture().get_image()


## The frames in a grid of cells (at most 6 per row) under a title band.
func _sheet(shots: Array[Image], cell: Vector2i, title: String, cols_wanted: int = 0) -> Image:
	var cols: int = mini(shots.size(), cols_wanted if cols_wanted > 0 else (6 if shots.size() > 8 else 4))
	var rows: int = int(ceil(shots.size() / float(cols)))
	var width: int = cols * cell.x + (cols + 1) * GAP
	var height: int = TITLE_H + rows * cell.y + (rows + 1) * GAP
	var sheet: Image = Image.create_empty(width, height, false, Image.FORMAT_RGB8)
	sheet.fill(Color(0.97, 0.97, 0.97))
	var band: Image = await _title(title, Vector2i(width, TITLE_H))
	sheet.blit_rect(band, Rect2i(Vector2i.ZERO, band.get_size()), Vector2i.ZERO)
	for i: int in shots.size():
		var img: Image = shots[i].duplicate() as Image
		img.convert(Image.FORMAT_RGB8)
		img.resize(cell.x, cell.y, Image.INTERPOLATE_LANCZOS)
		var at: Vector2i = Vector2i(GAP + (i % cols) * (cell.x + GAP), TITLE_H + GAP + (i / cols) * (cell.y + GAP))
		sheet.blit_rect(img, Rect2i(Vector2i.ZERO, cell), at)
	return sheet


## The title rendered by a 2D SubViewport as wide as the sheet.
func _title(text: String, size: Vector2i) -> Image:
	var sub: SubViewport = SubViewport.new()
	sub.size = size
	sub.render_target_update_mode = SubViewport.UPDATE_ONCE
	var bg: ColorRect = ColorRect.new()
	bg.color = Color(0.97, 0.97, 0.97)
	bg.size = Vector2(size)
	sub.add_child(bg)
	var label: Label = Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", 20)
	label.add_theme_color_override("font_color", INK)
	label.position = Vector2(12, 12)
	sub.add_child(label)
	root.add_child(sub)
	await RenderingServer.frame_post_draw
	var image: Image = sub.get_texture().get_image()
	image.convert(Image.FORMAT_RGB8)
	sub.queue_free()
	return image


func _frame_label(t: float, fps: Variant) -> String:
	var f: float = t * float(fps)
	return str(int(round(f))) if absf(f - round(f)) < 0.01 else "%.1f" % f


func _save(image: Image, path: String) -> void:
	DirAccess.make_dir_recursive_absolute(path.get_base_dir())
	var error: Error = image.save_png(path)
	if error != OK:
		_fail("cannot save %s: %s" % [path, error_string(error)])


func _fail(why: String) -> void:
	print("FRAMES error ", why)
	quit(1)
