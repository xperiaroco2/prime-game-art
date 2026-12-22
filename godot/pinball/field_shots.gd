extends "res://pinball/shots.gd"
## The pinball's playfield (art #412) in its approved cabinet in our lobby hall: shots.gd's scene with the new table under
## TableMount and the inserts lit as the game lights them (PinballTableView: an additive unshaded overlay in the
## blueprint's colours). Started only by tools/blender/pinball_field_run.py through `_godot.window()`, never by hand.
## Every picture comes from an own SubViewport on the same world, so its size is free of the window's.
## mode "shoot": seat.png and seat_off.png (the CloseUp marker's camera, lights on and off), bystander.png (a 1.6 m eye
##   2 m away), top.png (straight down, the field alone); like_top.png and like_seat.png (the concept sheet's two views on a
##   plain ground, for the likeness gate); states.png (the drops down, the flippers up); shots.json.
## mode "video": <out>/frames/%05d.png, the turntable: the machine from a walk round it, then the seat.

const COLOURS: Dictionary = {"InsertLane": Color(0.16, 0.84, 0.93), "InsertDrop": Color(0.94, 0.48, 0.53),
	"InsertDock": Color(0.95, 0.71, 0.36), "InsertMultiplier": Color(0.16, 0.84, 0.93),
	"InsertOrbit": Color(0.16, 0.84, 0.93), "InsertSave": Color(0.95, 0.71, 0.36)}
const SWING: float = 55.0          # the game's PinballTableView.SWING_DEG
var _view: SubViewport
var _eye: Camera3D
var _hidden: Array = []
var _studio: Array = []            # the concept's own soft light: a key and a fill, no shadow, for the field alone


func _stage_view(size: Vector2i) -> void:
	if _view == null:
		_view = SubViewport.new()
		_view.world_3d = root.world_3d
		_view.msaa_3d = Viewport.MSAA_4X
		_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		root.add_child(_view)
		_eye = Camera3D.new()
		_eye.near = 0.02
		_eye.far = _far
		_view.add_child(_eye)
		_eye.make_current()
	_view.size = size


func _snap(name: String, size: Vector2i, at: Transform3D, fov: float, shots: Dictionary, ortho: float = 0.0) -> Image:
	_stage_view(size)
	_eye.global_transform = at
	if ortho > 0.0:
		_eye.set_orthogonal(ortho, 0.02, 10.0)
	else:
		_eye.set_perspective(fov, 0.02, _far)
	for i: int in 12:
		await process_frame
	await RenderingServer.frame_post_draw
	var image: Image = _view.get_texture().get_image()
	image.convert(Image.FORMAT_RGB8)
	_save(image, _out.path_join(name + ".png"))
	shots[name] = [size.x, size.y]
	return image


func _light_all(on: bool) -> void:
	for n: Node in _table.find_children("Insert*", "MeshInstance3D", true, false):
		var mesh: MeshInstance3D = n as MeshInstance3D
		mesh.material_overlay = null
		if not on:
			continue
		for prefix: String in COLOURS:
			if (n.name as String).begins_with(prefix):
				var m: StandardMaterial3D = StandardMaterial3D.new()
				m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
				m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
				m.albedo_color = COLOURS[prefix]
				mesh.material_overlay = m


## What the field and the cabinet each cost at the seat, 1920x1080, MSAA 4x: the median GPU ms and the draw calls of a frame with
## both, without the field and without the cabinet.
func _cost() -> Dictionary:
	var vp: RID = _view.get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(vp, true)
	var cab: Array = []
	for n: Node in _cab.find_children("*", "VisualInstance3D", true, false):
		if not _table.is_ancestor_of(n) and (n as Node3D).visible:
			cab.append(n)
	var got: Dictionary = {"both": [], "no_field": [], "no_cabinet": []}
	var calls: Dictionary = {}
	for lap: int in 3:                     # in turns, so a slow drift of the clock falls on all three alike
		for state: String in got:
			_table.visible = state != "no_field"
			for n: Node3D in cab:
				n.visible = state != "no_cabinet"
			for i: int in 50:
				await RenderingServer.frame_post_draw
				if i >= 10:
					(got[state] as Array).append(RenderingServer.viewport_get_measured_render_time_gpu(vp))
			calls[state] = RenderingServer.viewport_get_render_info(vp, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE,
					RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME)
	_table.visible = true
	for n: Node3D in cab:
		n.visible = true
	RenderingServer.viewport_set_measure_render_time(vp, false)
	var out: Dictionary = {}
	for state: String in got:
		var ms: Array = got[state]
		ms.sort()
		out[state] = {"gpu_ms": snappedf(ms[ms.size() / 2], 0.001), "draw_calls": calls[state]}
	print("PINBALL field cost ", out)
	return out


## Only the table is drawn, on a plain grey card behind it.
func _alone(on: bool) -> void:
	for h: Node3D in _hidden:
		h.visible = true
	_hidden.clear()
	for l: Node in _studio:
		l.free()
	_studio.clear()
	if not on:
		return
	for n: Node in root.find_children("*", "VisualInstance3D", true, false):
		var v: Node3D = n as Node3D
		if v is ReflectionProbe or _table.is_ancestor_of(v) or not v.visible:
			continue
		v.visible = false
		_hidden.append(v)
	var glass: Node3D = _table.find_child("Glass", true, false) as Node3D
	glass.visible = false
	for spec: Array in [[Vector3(-58, -32, 0), 0.8, Color(0.93, 0.97, 1.0)], [Vector3(-40, 140, 0), 0.3, Color(0.8, 0.92, 1.0)]]:
		var sun: DirectionalLight3D = DirectionalLight3D.new()
		sun.light_energy = spec[1]
		sun.light_specular = 0.3        # a soft box, not a point: no hot spot on the steel
		sun.light_color = spec[2]
		root.add_child(sun)
		sun.rotation_degrees = spec[0]
		_studio.append(sun)
	_hidden.append(glass)


func _card(at: Transform3D, distance: float) -> MeshInstance3D:
	var card: MeshInstance3D = MeshInstance3D.new()
	var q: QuadMesh = QuadMesh.new()
	q.size = Vector2(12, 12)
	card.mesh = q
	var m: StandardMaterial3D = StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = Color(0.42, 0.45, 0.48)
	card.material_override = m
	card.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(card)
	card.global_transform = at * Transform3D(Basis(), Vector3(0, 0, -distance))
	return card


func _down() -> Transform3D:
	return _mount.global_transform * Transform3D(Basis(Vector3.RIGHT, -PI / 2.0), Vector3(0, 1.2, 0))


## The table stands as its GLB has it: shots.gd's old rest angles and ball path are the old table's.
func _animate(_t: float) -> void:
	pass


func _shoot() -> void:
	await process_frame          # the tree is not running in _initialize: every global place would read as none
	_pinball_scene()
	await process_frame
	_label.visible = false
	var shots: Dictionary = {}
	var cu: Node3D = _cab.find_child("CloseUp", true, false) as Node3D
	var seat: Transform3D = cu.global_transform
	var fov: float = float(_pb["fov"])
	var mid: Vector3 = _mount.global_position
	var ahead: Vector3 = _mount.global_basis.z      # toward the player
	ahead.y = 0.0
	ahead = ahead.normalized()
	var sideways: Vector3 = ahead.cross(Vector3.UP)
	_ball.position = Vector3(0.02, float(_pb["ball_r"]), 0.27)
	_light_all(false)
	await _snap("seat_off", Vector2i(1920, 1080), seat, fov, shots)
	_light_all(true)
	await _snap("seat", Vector2i(1920, 1080), seat, fov, shots)
	var cost: Dictionary = await _cost()
	var floor_y: float = (_cab as Node3D).global_position.y
	var eye: Vector3 = Vector3(mid.x, floor_y + 1.6, mid.z) + ahead * 1.65 + sideways * 0.90
	var by: Transform3D = Transform3D(Basis(), eye).looking_at(mid + Vector3(0, 0.05, 0), Vector3.UP)
	await _snap("bystander", Vector2i(1920, 1080), by, 45.0, shots)
	var flips: Dictionary = {}
	for f: String in ["FlipperLeft", "FlipperRight"]:
		var pivot: Node3D = _table.find_child(f, true, false) as Node3D
		flips[pivot] = pivot.transform
		pivot.transform = pivot.transform * Transform3D(Basis(Vector3.UP, deg_to_rad(SWING if f == "FlipperLeft" else -SWING)), Vector3.ZERO)
	for i: int in [1, 3]:
		(_table.find_child("Drop%d" % i, true, false) as Node3D).visible = false
	await _snap("states", Vector2i(1920, 1080), seat, fov, shots)
	for pivot: Node3D in flips:
		pivot.transform = flips[pivot]
	for i: int in [1, 3]:
		(_table.find_child("Drop%d" % i, true, false) as Node3D).visible = true
	# the field alone: the concept's views
	_ball.visible = false
	_alone(true)
	_table.visible = true
	var down: Transform3D = _down()
	var card: MeshInstance3D = _card(down, 1.6)
	await _snap("top", Vector2i(1152, 2080), down, 0.0, shots, 1.3)
	await _snap("like_top", Vector2i(1280, 2208), down, 0.0, shots, 1.38)
	card.free()
	var near: Transform3D = seat * Transform3D(Basis(Vector3.RIGHT, deg_to_rad(-7.0)), Vector3.ZERO)
	card = _card(near, 3.4)
	await _snap("like_seat", Vector2i(1536, 1536), near, 38.0, shots)
	card.free()
	_alone(false)
	_write("shots.json", {"shots": shots, "cost": cost, "seat": str(seat), "eye": str(eye), "eye_to_field": eye.distance_to(mid)})
	print("PINBALL field shots %d, the bystander's eye %.2f m from the field" % [shots.size(), eye.distance_to(mid)])
	quit(0)


func _video() -> void:
	await process_frame
	_pinball_scene()
	await process_frame
	_label.visible = false
	var v: Dictionary = _pb["video"]
	var fps: float = float(v["fps"])
	var count: int = int(float(v["seconds"]) * fps)
	var dir: String = _out.path_join("frames")
	DirAccess.make_dir_recursive_absolute(dir)
	_light_all(true)
	_ball.position = Vector3(0.02, float(_pb["ball_r"]), 0.27)
	var size: Vector2i = Vector2i(int(v["size"][0]), int(v["size"][1]))
	_stage_view(size)
	_alone(true)
	_ball.visible = true
	var mid: Transform3D = _mount.global_transform
	var card_at: Transform3D = Transform3D(Basis(), mid.origin)
	var card: MeshInstance3D = _card(card_at, 0.0)
	for f: int in count + 12:
		var t: float = clampf(float(f - 12) / count, 0.0, 1.0)
		var yaw: float = TAU * t
		var eye: Vector3 = mid * Vector3(sin(yaw) * 1.05, 1.0, cos(yaw) * 1.25)
		_eye.set_perspective(48.0, 0.02, _far)
		_eye.global_transform = Transform3D(Basis(), eye).looking_at(mid * Vector3(0, 0.0, 0.02), Vector3.UP)
		card.global_transform = _eye.global_transform * Transform3D(Basis(), Vector3(0, 0, -4.5))
		await process_frame
		await RenderingServer.frame_post_draw
		if f >= 12:
			var image: Image = _view.get_texture().get_image()
			image.convert(Image.FORMAT_RGB8)
			_save(image, dir.path_join("%05d.png" % (f - 12)))
	_write("video.json", {"frames": count, "fps": fps, "seconds": count / fps})
	print("PINBALL field turntable %d frames" % count)
	quit(0)
