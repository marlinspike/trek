class_name WarpScene
extends Control
## A few seconds of film as we go to warp or drop out of it: from outside the ship, with a camera that moves as a
## film's does and is placed by what is happening (a calm departure sweeps along her side; leaving a fight it
## trails low behind her, shaking, with weapons flashing past and a hurt ship burning; arriving it waits ahead of
## her as she bursts out of warp and passes; the Borg are met from below in a colder light), and from the bridge,
## the stars ahead stretching into streaks. Any key or click skips it. `finished` when it is over.
##
## A shot is {"view": "outside" | "inside", "kind": "engage" | "arrive", "mood": "calm" | "battle" | "fleeing" |
## "ominous", "damage": 0..1}; `play` takes a list of them.

signal finished

const ENGAGE := 4.5          # seconds: the outside shot of going to warp; she jumps at JUMP_AT
const JUMP_AT := 3.6
const ARRIVE := 4.6          # the outside shot of dropping out of warp; she bursts out at BURST_AT
const BURST_AT := 0.5
const INSIDE_ENGAGE := 3.0   # the bridge's view of going to warp; the flash at INSIDE_FLASH
const INSIDE_FLASH := 2.0
const INSIDE_ARRIVE := 2.2
const STARS := 1800

var sounds: Sounds           # the battle's sounds, if any: warp_engage and warp_arrive play from here
var clock := func() -> float: return Time.get_ticks_msec() / 1000.0

var _shots: Array = []
var _shot: Dictionary = {}
var _t := 0.0
var _rng := RandomNumberGenerator.new()
var _view: SubViewport
var _box: SubViewportContainer
var _ship: StarshipModel
var _camera: Camera3D
var _flash: Sprite3D
var _streak: MeshInstance3D
var _key: DirectionalLight3D
var _rim: DirectionalLight3D
var _fire_light: OmniLight3D
var _vents: GPUParticles3D
var _inside: ColorRect
var _frame: Control
var _white: ColorRect
var _cam_from := Vector3.ZERO
var _cam_to := Vector3.ZERO
var _travel := 0.0
var _sounded := false
var _speed := 0.0            # the bridge view's: how far into warp, and the flash
var _flash_level := 0.0


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP
	_build_outside()
	_build_inside()
	_white = ColorRect.new()
	_white.set_anchors_preset(Control.PRESET_FULL_RECT)
	_white.color = Color(1, 1, 1, 0)
	_white.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_white)
	visible = false
	set_process(false)
	_warm()


## Draw the outside view once, hidden, as the scene is made: the graphics card builds the ship's and the
## lights' shaders then, during loading, not with a half-second stall the first time the outside shot opens.
func _warm() -> void:
	_camera.position = Vector3(9.0, 2.0, 12.0)
	_camera.look_at(Vector3.ZERO)
	_flash.visible = true
	_view.render_target_update_mode = SubViewport.UPDATE_ONCE


## Play these shots one after another; `finished` after the last (or when the captain skips).
func play(shots: Array, seed: int = 1701) -> void:
	if not is_node_ready():
		await ready
	_rng.seed = seed
	size = get_viewport_rect().size      # under a CanvasLayer the anchors alone leave it unsized
	_shots = shots.duplicate()
	_view.render_target_update_mode = SubViewport.UPDATE_WHEN_VISIBLE
	visible = true
	set_process(true)
	_next()


func playing() -> bool:
	return visible


func skip() -> void:
	if not visible:
		return
	_shots.clear()
	_end()


func _gui_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and (event as InputEventMouseButton).pressed:
		accept_event()
		skip()


func _unhandled_key_input(event: InputEvent) -> void:
	if visible and event.is_pressed():
		get_viewport().set_input_as_handled()
		skip()


func _next() -> void:
	if _shots.is_empty():
		_end()
		return
	_shot = _shots.pop_front()
	_t = 0.0
	_sounded = false
	var outside := str(_shot.get("view", "outside")) == "outside"
	_box.visible = outside
	_inside.visible = not outside
	_frame.visible = not outside
	if outside:
		_stage_outside()
	else:
		_travel = _rng.randf() * 10.0


func _end() -> void:
	visible = false
	set_process(false)
	_white.color.a = 0.0
	finished.emit()


func _process(delta: float) -> void:
	_t += delta
	size = get_viewport_rect().size
	var outside := str(_shot.get("view", "outside")) == "outside"
	var length := _length()
	if outside:
		_run_outside(delta)
	else:
		_run_inside(delta)
	if _t >= length:
		_next()


func _length() -> float:
	var arrive := str(_shot.get("kind", "engage")) == "arrive"
	if str(_shot.get("view", "outside")) == "outside":
		return ARRIVE if arrive else ENGAGE
	return INSIDE_ARRIVE if arrive else INSIDE_ENGAGE


func _sound(name: String) -> void:
	if sounds != null and not _sounded:
		_sounded = true
		sounds.play(name, clock.call(), 0.0, 1.0)


# --- outside -------------------------------------------------------------------------------------------------

func _build_outside() -> void:
	_box = SubViewportContainer.new()
	_box.set_anchors_preset(Control.PRESET_FULL_RECT)
	_box.stretch = true
	_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_box)
	_view = SubViewport.new()
	_view.own_world_3d = true
	_view.msaa_3d = Viewport.MSAA_4X
	_box.add_child(_view)
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.004, 0.007, 0.016)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.25, 0.3, 0.42)
	env.ambient_light_energy = 0.35
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.glow_enabled = true
	env.glow_intensity = 0.45
	env.glow_bloom = 0.08
	env.glow_hdr_threshold = 1.25
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	var we := WorldEnvironment.new()
	we.environment = env
	_view.add_child(we)
	_key = DirectionalLight3D.new()
	_key.light_energy = 1.1
	_key.light_color = Color(1.0, 0.96, 0.9)
	_key.rotation = Vector3(deg_to_rad(-35), deg_to_rad(-40), 0)
	_view.add_child(_key)
	_rim = DirectionalLight3D.new()
	_rim.light_energy = 0.7
	_rim.light_color = Color(0.55, 0.7, 1.0)
	_rim.rotation = Vector3(deg_to_rad(20), deg_to_rad(150), 0)
	_view.add_child(_rim)
	_view.add_child(_stars())
	_ship = StarshipModel.new()
	_view.add_child(_ship)
	_fire_light = OmniLight3D.new()      # weapons fire somewhere off the frame, lighting her for an instant
	_fire_light.omni_range = 40.0
	_fire_light.light_energy = 0.0
	_view.add_child(_fire_light)
	_vents = _venting()
	_ship.add_child(_vents)
	_flash = Sprite3D.new()
	_flash.texture = _radial(Color(0.85, 0.92, 1.0))
	_flash.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_flash.shaded = false
	_flash.modulate = Color(1, 1, 1, 0)
	var fm := StandardMaterial3D.new()     # light added to what is behind it, bright enough to bloom
	fm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	fm.albedo_texture = _flash.texture
	fm.albedo_color = Color(3.0, 3.3, 3.8)
	fm.vertex_color_use_as_albedo = true
	fm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	fm.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_flash.material_override = fm
	_flash.pixel_size = 0.05
	_view.add_child(_flash)
	_streak = MeshInstance3D.new()       # the light she leaves on the way into warp
	var line := BoxMesh.new()
	line.size = Vector3(0.18, 0.18, 1.0)
	_streak.mesh = line
	var lm := StandardMaterial3D.new()
	lm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	lm.albedo_color = Color(0.6, 0.8, 1.0)
	lm.emission_enabled = true
	lm.emission = Color(0.55, 0.75, 1.0)
	lm.emission_energy_multiplier = 6.0
	lm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_streak.material_override = lm
	_view.add_child(_streak)
	_camera = Camera3D.new()
	_camera.fov = 50.0
	_camera.far = 4000.0
	_view.add_child(_camera)


func _stars() -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	var quad := QuadMesh.new()
	quad.size = Vector2(1.4, 1.4)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = _radial(Color.WHITE)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	quad.material = m
	mm.mesh = quad
	mm.instance_count = STARS
	var rng := RandomNumberGenerator.new()
	rng.seed = 47
	for i in STARS:
		var d := Vector3(rng.randfn(), rng.randfn(), rng.randfn()).normalized() * 900.0
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * rng.randf_range(0.6, 2.4)), d))
		var tint := Color(0.8, 0.88, 1.0).lerp(Color(1.0, 0.9, 0.78), rng.randf())
		mm.set_instance_color(i, tint * rng.randf_range(0.4, 1.6))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	return mi


func _radial(c: Color) -> GradientTexture2D:
	var g := Gradient.new()                  # a hot core with a soft fall-off: a point of light, not a disc
	g.set_color(0, c)
	g.set_color(1, Color(c, 0.0))
	g.add_point(0.08, Color(c, 0.7))
	g.add_point(0.3, Color(c, 0.12))
	g.add_point(0.6, Color(c, 0.025))
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill = GradientTexture2D.FILL_RADIAL
	t.fill_from = Vector2(0.5, 0.5)
	t.fill_to = Vector2(1.0, 0.5)
	t.width = 128
	t.height = 128
	return t


func _venting() -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = 160
	p.lifetime = 1.6
	p.position = Vector3(0.6, -0.4, 2.2)
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0.6, 0.3, 1.0)
	pm.spread = 25.0
	pm.initial_velocity_min = 1.5
	pm.initial_velocity_max = 3.5
	pm.gravity = Vector3.ZERO
	pm.scale_min = 0.2
	pm.scale_max = 0.6
	var fade := Gradient.new()
	fade.set_color(0, Color(1.0, 0.75, 0.45, 0.9))
	fade.set_color(1, Color(0.6, 0.6, 0.7, 0.0))
	var ft := GradientTexture1D.new()
	ft.gradient = fade
	pm.color_ramp = ft
	p.process_material = pm
	var q := QuadMesh.new()
	q.size = Vector2(0.5, 0.5)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = _radial(Color.WHITE)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	q.material = m
	p.draw_pass_1 = q
	p.emitting = false
	return p


## Where she starts and where the camera goes, for this shot's kind and mood.
func _stage_outside() -> void:
	var mood := str(_shot.get("mood", "calm"))
	var damage := clampf(float(_shot.get("damage", 0.0)), 0.0, 1.0)
	var arrive := str(_shot.get("kind", "engage")) == "arrive"
	_ship.damage = damage
	_ship.scale = Vector3.ONE
	_ship.rotation = Vector3.ZERO
	_ship.visible = true
	_ship.drive = 0.25
	(_streak.material_override as StandardMaterial3D).albedo_color.a = 1.0
	_vents.emitting = damage > 0.3
	_flash.modulate.a = 0.0
	_streak.visible = false
	_key.light_energy = 1.1
	_key.light_color = Color(1.0, 0.96, 0.9)
	_rim.light_color = Color(0.55, 0.7, 1.0)
	var side := -1.0 if _rng.randf() < 0.5 else 1.0      # which side of her the camera is on: not always the same
	if mood == "ominous":
		_key.light_energy = 0.75
		_key.light_color = Color(0.8, 0.86, 0.95)
		_rim.light_color = Color(0.6, 0.75, 0.7)
	if arrive:
		_ship.position = Vector3(0, 0, 320)            # far behind the point she drops out at, still at warp
		_cam_from = Vector3(9.0 * side, -3.5 if mood == "ominous" else 1.8, -18)
		_cam_to = _cam_from + Vector3(2.0 * side, 0.8, -4)
		_ship.rotation.z = 0.12 * side
	elif mood == "calm":
		_ship.position = Vector3.ZERO
		_cam_from = Vector3(15.0 * side, 1.4, -9.0)      # alongside her bow, sweeping back along her flank
		_cam_to = Vector3(12.5 * side, 2.6, 7.0)
	else:
		_ship.position = Vector3.ZERO
		_cam_from = Vector3(6.0 * side, -2.6, 17.0)      # low behind her quarter, as a fight is left
		_cam_to = Vector3(4.0 * side, -1.6, 12.5)
		_ship.rotation.z = 0.18 * side
	_camera.position = _cam_from
	_camera.look_at(_ship.position + Vector3(0, 0.3, -1.0))


func _run_outside(delta: float) -> void:
	var mood := str(_shot.get("mood", "calm"))
	var arrive := str(_shot.get("kind", "engage")) == "arrive"
	var length := _length()
	var u := clampf(_t / length, 0.0, 1.0)
	var ease := u * u * (3.0 - 2.0 * u)
	var shake := 0.0 if mood == "calm" else (0.06 if mood == "ominous" else 0.11)
	var hand := Vector3(sin(_t * 1.7) * 0.25 + sin(_t * 5.3) * shake, sin(_t * 1.3) * 0.18 + cos(_t * 6.1) * shake, 0.0)
	if arrive:
		_arrive(delta)
	else:
		_engage(delta)
	_camera.position = _cam_from.lerp(_cam_to, ease) + hand
	var focus := _ship.position + Vector3(0, 0.3, 0)
	if not arrive and _t > JUMP_AT:
		focus = _camera.position + (_camera.global_transform.basis * Vector3(0, 0, -50.0))   # hold where she was
	if focus.distance_to(_camera.position) > 0.5:
		var look := _camera.global_transform.looking_at(focus, Vector3.UP)
		_camera.global_transform.basis = _camera.global_transform.basis.slerp(look.basis.orthonormalized(), minf(1.0, delta * (4.0 if arrive else 2.5)))
	_camera.fov = 50.0 - 4.0 * ease                  # a slow push in
	if mood == "battle" or mood == "fleeing":
		_weapons_light()
	_white.color.a = move_toward(_white.color.a, 0.0, delta * 2.5)


## Going to warp: the engines build, she stretches forward and is gone in a flash, leaving a fading line.
func _engage(delta: float) -> void:
	var fleeing := str(_shot.get("mood", "calm")) != "calm"
	_ship.position.z -= delta * (4.0 if fleeing else 1.6)
	if _t < JUMP_AT:
		_ship.drive = lerpf(0.25, 1.6, smoothstep(0.6, JUMP_AT, _t))
		if _t > JUMP_AT - 1.4:
			_sound("warp_engage")
		return
	var j := _t - JUMP_AT
	if j < 0.28:
		var k := j / 0.28
		_ship.scale = Vector3(1.0, 1.0, 1.0 + 9.0 * k * k)
		_ship.position.z -= delta * (60.0 + 2400.0 * k * k)
		_streak.visible = true
		_streak.scale = Vector3(1, 1, 20.0 + 300.0 * k)
		_streak.position = _ship.position + Vector3(0, 0.35, 10.0 + 150.0 * k)
	else:
		_ship.visible = false
		if _flash.modulate.a == 0.0 and j < 0.35:
			_flash.position = _ship.position
			_white.color.a = 0.22
		var f := (j - 0.28) / 0.7
		_flash.position = _ship.position
		_flash.modulate.a = clampf(1.0 - f, 0.0, 1.0)
		_flash.pixel_size = 0.04 + f * 0.25
		var sm := _streak.material_override as StandardMaterial3D
		sm.albedo_color.a = clampf(1.0 - f * 2.2, 0.0, 1.0)
	_ship.visible = j < 0.28 or _t < JUMP_AT


## Dropping out of warp: a flash far off, she shrinks out of a streak and comes on, slowing, past the camera.
func _arrive(delta: float) -> void:
	_ship.visible = true
	if _t < BURST_AT:
		_ship.position = Vector3(0, 0, 320)
		_ship.visible = false
		_flash.modulate.a = 0.0
		_sound("warp_arrive")
		return
	var b := _t - BURST_AT
	if b < 0.32:
		var k := 1.0 - b / 0.32
		_ship.scale = Vector3(1.0, 1.0, 1.0 + 8.0 * k * k)
		_ship.position = Vector3(0, 0, lerpf(26.0, 320.0, k * k))
		_ship.drive = 1.4
		if b < 0.05:
			_flash.position = Vector3(0, 0, 40.0)
			_white.color.a = 0.18
	else:
		_ship.scale = Vector3.ONE
		_ship.drive = move_toward(_ship.drive, 0.3, delta * 0.8)
		var speed := lerpf(26.0, 5.0, clampf((b - 0.32) / 1.4, 0.0, 1.0))
		_ship.position.z -= delta * speed
	var f := clampf(b / 0.8, 0.0, 1.0)
	_flash.modulate.a = (1.0 - f) * (1.0 - f)
	_flash.pixel_size = 0.05 + f * 0.18


func _weapons_light() -> void:
	if _rng.randf() < 0.035:
		_fire_light.position = _ship.position + Vector3(_rng.randf_range(-25, 25), _rng.randf_range(-6, 10), _rng.randf_range(-20, 25))
		_fire_light.light_color = [Color(1.0, 0.45, 0.2), Color(1.0, 0.25, 0.15), Color(0.5, 1.0, 0.4)][_rng.randi() % 3]
		_fire_light.light_energy = _rng.randf_range(6.0, 14.0)
	_fire_light.light_energy = move_toward(_fire_light.light_energy, 0.0, 0.9)


# --- inside --------------------------------------------------------------------------------------------------

func _build_inside() -> void:
	_inside = ColorRect.new()
	_inside.set_anchors_preset(Control.PRESET_FULL_RECT)
	_inside.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/warp_view.gdshader")
	_inside.material = m
	add_child(_inside)
	_frame = Control.new()             # the viewscreen's edge and the dark of the bridge round it
	_frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	_frame.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_frame.draw.connect(_draw_frame)
	add_child(_frame)
	_inside.visible = false
	_frame.visible = false


func _draw_frame() -> void:
	var s := _frame.size
	var screen := Rect2(s * Vector2(0.07, 0.08), s * Vector2(0.86, 0.7))
	var dark := Color(0.02, 0.025, 0.035)
	_frame.draw_rect(Rect2(0, 0, s.x, screen.position.y), dark)
	_frame.draw_rect(Rect2(0, screen.end.y, s.x, s.y - screen.end.y), dark)
	_frame.draw_rect(Rect2(0, 0, screen.position.x, s.y), dark)
	_frame.draw_rect(Rect2(screen.end.x, 0, s.x - screen.end.x, s.y), dark)
	var edge := Color(0.28, 0.3, 0.34)
	_frame.draw_rect(screen.grow(3), edge, false, 3.0)
	_frame.draw_rect(screen.grow(9), Color(0.12, 0.13, 0.16), false, 6.0)
	# the tops of the consoles in front of the screen, catching its light
	var glow := Color(0.35, 0.5, 0.8, 0.25 + 0.5 * _light())
	for x0: float in [0.2, 0.62]:
		var top := s.y * 0.86
		var pts := PackedVector2Array([Vector2(s.x * x0, s.y), Vector2(s.x * (x0 + 0.02), top),
			Vector2(s.x * (x0 + 0.16), top), Vector2(s.x * (x0 + 0.18), s.y)])
		_frame.draw_colored_polygon(pts, Color(0.05, 0.055, 0.07))
		_frame.draw_line(pts[1], pts[2], glow, 2.0)


func _light() -> float:
	return clampf(_speed * 0.5 + _flash_level, 0.0, 1.0)


func _run_inside(delta: float) -> void:
	var arrive := str(_shot.get("kind", "engage")) == "arrive"
	var speed := 0.0
	var flash := 0.0
	if arrive:
		speed = 1.0 - smoothstep(0.15, 1.6, _t)
		flash = maxf(0.0, 1.0 - _t / 0.45)
		_sound("warp_arrive")
	else:
		speed = smoothstep(0.7, INSIDE_FLASH, _t)
		var f := _t - INSIDE_FLASH
		flash = 0.0 if f < 0.0 else maxf(0.0, 1.0 - f / 0.6) * 1.2
		if _t > 0.4:
			_sound("warp_engage")
	_travel += delta * (0.05 + 1.6 * speed * speed)
	var m := _inside.material as ShaderMaterial
	m.set_shader_parameter("res", size)
	m.set_shader_parameter("travel", _travel)
	m.set_shader_parameter("speed", speed)
	m.set_shader_parameter("flash", flash)
	_speed = speed
	_flash_level = flash
	_frame.queue_redraw()
