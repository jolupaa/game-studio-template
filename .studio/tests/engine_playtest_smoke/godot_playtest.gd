extends SceneTree

# Walk right under a held key, then press jump once. Keys travel through Godot's input pipeline.

const SPEED := 3.0
const GRAVITY := 10.0
const JUMP := 5.0
const SETTLE := 30
const WALK := 120
const AIR := 90
const RUNS := [["wall", 1], ["open", 1], ["wall", 2], ["open", 2]]

var run := 0
var tick := 0
var level: Node3D
var body: CharacterBody3D
var row := {}


func _initialize() -> void:
	Engine.physics_ticks_per_second = 60
	for entry in [["right", KEY_D], ["jump", KEY_SPACE]]:
		InputMap.add_action(entry[0])
		var key := InputEventKey.new()
		key.physical_keycode = entry[1]
		InputMap.action_add_event(entry[0], key)
	physics_frame.connect(_step)
	_build()


func _box(size: Vector3) -> CollisionShape3D:
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	shape.shape = box
	return shape


func _static(size: Vector3, at: Vector3) -> void:
	var node := StaticBody3D.new()
	node.add_child(_box(size))
	node.position = at
	level.add_child(node)


func _build() -> void:
	level = Node3D.new()
	root.add_child(level)
	_static(Vector3(40, 1, 4), Vector3(0, -0.5, 0))
	if RUNS[run][0] == "wall":
		_static(Vector3(1, 4, 4), Vector3(3.5, 2, 0))
	body = CharacterBody3D.new()
	body.add_child(_box(Vector3.ONE))
	body.position = Vector3(0, 0.5, 0)
	level.add_child(body)
	tick = 0
	row = {"scenario": RUNS[run][0], "repeat": RUNS[run][1]}


func _key(code: Key, pressed: bool) -> void:
	var event := InputEventKey.new()
	event.physical_keycode = code
	event.pressed = pressed
	Input.parse_input_event(event)
	Input.flush_buffered_events()


func _step() -> void:
	if body == null:
		return
	if tick == SETTLE:
		row["rest_y"] = snappedf(body.position.y, 0.0001)
		_key(KEY_D, true)
	elif tick == SETTLE + WALK:
		_key(KEY_D, false)
		row["walk_x"] = snappedf(body.position.x, 0.0001)
		row["peak_y"] = body.position.y
		_key(KEY_SPACE, true)

	var delta := 1.0 / 60.0
	body.velocity.x = SPEED if Input.is_action_pressed("right") else 0.0
	body.velocity.y -= GRAVITY * delta
	if tick == SETTLE + WALK and Input.is_action_pressed("jump") and body.is_on_floor():
		body.velocity.y = JUMP
	body.move_and_slide()
	if tick >= SETTLE + WALK:
		row["peak_y"] = snappedf(maxf(row["peak_y"], body.position.y), 0.0001)
	tick += 1

	if tick == SETTLE + WALK + AIR:
		_key(KEY_SPACE, false)
		row["final_y"] = snappedf(body.position.y, 0.0001)
		row["ticks"] = tick
		print("PLAYTEST ", JSON.stringify(row))
		level.free()
		body = null
		run += 1
		if run == RUNS.size():
			quit(0)
		else:
			_build()
