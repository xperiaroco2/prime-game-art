extends SceneTree
## The pinball table's package in the game's own code (art #412): PinballTableView of prime-game, untouched, reads the
## game's table scene and wears the packaged GLB. Runs headless inside a scratch copy of the game's scripts, set up by
## tools/blender/pinball_field_run.py check; never part of this project's own runs.
## Checks: the art is taken (no body keeps its greybox), every body and insert has its mesh at the scene's place, height, turn and size,
## the flippers turn about the scene's pivots, a fallen drop's mesh hides, nothing but Playfield and Glass is drawn without
## a body, nothing stands off the 720 x 1300 field. Prints PACKAGE <json>; exits 1 on a problem.

const HX: float = 0.360 + 0.0005
const HZ: float = 0.650 + 0.0005


func _initialize() -> void:
	await process_frame
	var problems: Array[String] = []
	var state: GLTFState = GLTFState.new()
	var doc: GLTFDocument = GLTFDocument.new()
	if doc.append_from_file(OS.get_cmdline_user_args()[0], state) != OK:
		_done({}, ["the GLB does not load"])
		return
	var made: Node = doc.generate_scene(state)
	_own(made, made)
	var packed: PackedScene = PackedScene.new()
	packed.pack(made)
	var names: Dictionary = {}
	for n: Node in made.find_children("*", "MeshInstance3D", true, false):
		names[n.name] = true
	var view: Node3D = (load("res://client/world/pinball_table_view.gd") as GDScript).new() as Node3D
	view.set("art", packed)
	root.add_child(view)
	if not view.call("build"):
		problems.append("the view does not build")
	var left: Dictionary = view.get("_greybox")
	for body: Variant in left:
		problems.append("the greybox stands for %s" % body)
	var bodies: int = 0
	var scene: Node = (load("res://levels/pinball/pinball_table.tscn") as PackedScene).instantiate()
	root.add_child(scene)
	var wanted: Dictionary = {}
	for shape: Node in scene.find_children("*", "CollisionShape3D", true, false):
		wanted[shape.get_parent().name] = true
	for mark: Node in scene.find_children("Insert*", "Marker3D", true, false):
		wanted[mark.name] = true
	for w: Variant in wanted:
		bodies += 1
		if not names.has(w):
			problems.append("no mesh for %s" % w)
	var farthest: float = 0.0
	for w: Variant in wanted:
		var mine: Node3D = made.find_child(String(w), true, false) as Node3D
		var theirs: Node3D = scene.find_child(String(w), true, false) as Node3D
		if mine == null or theirs == null:
			continue
		var a: Transform3D = _in_root(mine)
		var b: Transform3D = _in_root(theirs)
		var off: float = a.origin.distance_to(b.origin)
		farthest = maxf(farthest, off)
		if off > 0.0002:
			problems.append("%s stands %.1f mm from its body" % [w, off * 1000.0])
		if maxf(a.basis.x.distance_to(b.basis.x), maxf(a.basis.y.distance_to(b.basis.y), a.basis.z.distance_to(b.basis.z))) > 0.001:
			problems.append("%s is turned, tilted or scaled off its body" % w)
	for n: Variant in names:
		if not wanted.has(n) and not String(n) in ["Playfield", "Glass"]:
			problems.append("%s is no body of the scene" % n)
	var box: AABB = AABB()
	var first: bool = true
	for m: Node in view.find_children("*", "MeshInstance3D", true, false):
		if not names.has(m.name):
			continue
		var mesh: MeshInstance3D = m as MeshInstance3D
		var b: AABB = _bounds(mesh)
		box = b if first else box.merge(b)
		first = false
		if b.position.x < -HX or b.end.x > HX or b.position.z < -HZ or b.end.z > HZ:
			problems.append("%s stands off the field: %s" % [m.name, b])
	var pivots: Dictionary = {}
	for f: String in ["FlipperLeft", "FlipperRight"]:
		var mesh: MeshInstance3D = _mesh(view, f)
		var body: Node3D = scene.find_child(f, true, false) as Node3D
		if mesh == null or body == null:
			problems.append("no %s" % f)
			continue
		var off: float = mesh.global_position.distance_to(Vector3(body.global_position.x, mesh.global_position.y, body.global_position.z))
		var before: Vector3 = mesh.global_transform * (mesh.get_aabb().get_center())
		view.set("left" if f == "FlipperLeft" else "right", true)
		view.call("step", 1.0)
		var after: Vector3 = mesh.global_transform * (mesh.get_aabb().get_center())
		var moved: float = mesh.global_position.distance_to(body.global_position)
		pivots[f] = {"pivot_off_mm": off * 1000.0, "tip_up_mm": (before.z - after.z) * 1000.0, "origin_moved_mm": moved * 1000.0}
		if off > 0.0005 or moved > 0.0005:
			problems.append("%s does not turn about its pivot" % f)
		if before.z - after.z < 0.02:
			problems.append("%s does not swing up the table" % f)
	var drops: int = 0
	for i: int in [1, 2, 3]:
		var d: MeshInstance3D = _mesh(view, "Drop%d" % i)
		var body: Node = scene.find_child("Drop%d" % i, true, false)
		var id: StringName = StringName(str(body.get_meta(&"target_id")))
		var down: Array[StringName] = [id]
		view.call("show_drops", down)
		var hidden: bool = d != null and not d.visible
		view.call("show_drops", [] as Array[StringName])
		if hidden and d.visible:
			drops += 1
		else:
			problems.append("Drop%d's mesh does not hide when its target falls" % i)
	var inserts: Dictionary = view.get("_inserts")
	for i: Variant in inserts:
		if not names.has((inserts[i] as Node).name) or (inserts[i] as MeshInstance3D).mesh is CylinderMesh:
			problems.append("%s glows on the greybox disc" % i)
	_done({"farthest_mm": farthest * 1000.0, "meshes": names.size(), "bodies_and_inserts": bodies, "inserts": inserts.size(), "drops": drops, "flippers": pivots,
		"bounds_mm": [box.position * 1000.0, box.end * 1000.0]}, problems)


## A node's place in its own scene's frame, in or out of the tree.
func _in_root(node: Node3D) -> Transform3D:
	var at: Transform3D = node.transform
	var up: Node3D = node.get_parent() as Node3D
	while up != null and up != root:
		at = up.transform * at
		up = up.get_parent() as Node3D
	return at


## The art's mesh of that name (a flipper's pivot node may bear it too).
func _mesh(view: Node, called: String) -> MeshInstance3D:
	for m: Node in view.find_children("*", "MeshInstance3D", true, false):
		if String(m.name).begins_with(called) and (m as MeshInstance3D).mesh is ArrayMesh:
			return m as MeshInstance3D
	return null


## The drawn vertices' own bounds: a turned mesh's box would be too big.
func _bounds(mesh: MeshInstance3D) -> AABB:
	var out: AABB = AABB()
	var first: bool = true
	for s: int in mesh.mesh.get_surface_count():
		for v: Vector3 in mesh.mesh.surface_get_arrays(s)[Mesh.ARRAY_VERTEX]:
			var p: Vector3 = mesh.global_transform * v
			out = AABB(p, Vector3.ZERO) if first else out.expand(p)
			first = false
	return out


func _own(n: Node, top: Node) -> void:
	for c: Node in n.get_children():
		c.owner = top
		_own(c, top)


func _done(found: Dictionary, problems: Array[String]) -> void:
	found["problems"] = problems
	print("PACKAGE " + JSON.stringify(found))
	quit(1 if not problems.is_empty() else 0)
