class_name Showpiece
extends Node3D
## The title screen's showpiece (scenes/title.gd), in 3D: the Pygame main menu's (ui/showpiece.py), filmed as the
## films would. Our heavy cruiser passes from varied directions, distances and angles, with quiet gaps between;
## often she fires phasers or a torpedo salvo at something out of frame. Now and then she drops out of warp into
## the frame, or goes to warp on her way out of it. And every few passes she meets an enemy, taking turns: a Borg
## cube comes out of a transwarp conduit beside her (CubeFight), a Klingon battle cruiser decloaks off her beam
## (KlingonFight), or she drops out of warp on top of a Klingon, destroys it and is gone again (a strike). Every
## enemy is destroyed after a few salvos each way.
##
## The camera stands still, drifting a little, while the stars stream slowly past; the menu is on the left of the
## screen, so the fights keep to the right of it. Sizes follow the Pygame menu's: at `scale` 1 she is as long on
## screen as her sprite there at scale 1, whatever the window's height.

signal sound(name: String, at: Vector3, level: float)

const FOV := 40.0
const NEAR_LENGTH := 714.0        # her length on a 900-pixel-tall screen at scale 1 (SPRITE_PX × her 102 hull units)
const LENGTH := 15.9              # her length, units (tools/bake_ship_mesh.py: 0.15 units a hull unit)
const SCALE_NEAR := 0.86          # the largest she is drawn on a pass (as the Pygame menu's)
const SCALE_FAR := 0.22           # the smallest
const ENCOUNTER_EVERY := 3        # passes at most between enemies; the first pass meets one
const CROSSING := 12.0            # seconds at most an ordinary pass takes from edge to edge, however far she is
const FOES := ["borg", "klingon", "strike"]   # met in turn: the cube first
const KINDS := ["glide", "warp_in", "glide", "warp_out"]   # the passes between enemies, in turn
const MENU_EDGE := 470.0          # pixels (at 1600 wide): the menu's buttons are left of this
const BEAM_TIME := 0.75           # seconds a phaser shot lasts
const TORP_LIFE := 4.5
const HER_RADII := Vector3(5.0, 2.6, 9.6)     # her shield bubble, units
# hull-unit emitters (x right, y forward, height): phaser banks round the saucer, the torpedo launcher at the bow
const EMITTERS := [Vector3(-10, 34, 10.8), Vector3(10, 34, 10.8), Vector3(-22, 24, 10.6), Vector3(22, 24, 10.6),
	Vector3(-14, 8, 10.8), Vector3(14, 8, 10.8)]
const LAUNCH := [Vector3(-2, 46, 9.8), Vector3(2, 46, 9.8)]
const STARS := 1400

var camera: Camera3D
var ship: StarshipModel
var shield: TitleFx.Shield
var fight: Node3D                 # the enemy she is meeting, if any (KlingonFight, CubeFight)
var clock := 0.0
var current: Pass
var key: DirectionalLight3D

var _rng := RandomNumberGenerator.new()
var _wait := 1.2                  # a moment of empty stars before the first pass
var _since := ENCOUNTER_EVERY     # passes since the last enemy: the first pass meets one
var _next_foe := 0
var _next_kind := 0
var _next_fire := "torpedo"       # firing passes take turns to lead with torpedoes and phasers
var _hurry := false
var _shots: Array = []            # phasers: [Beam, start time, emitter, local bearing, scale]
var _torps: Array = []            # [Torpedo, direction]
var _sky: ShaderMaterial
var _flash: MeshInstance3D        # going to warp, or dropping out of it: the flash ...
var _streak: TitleFx.Beam         # ... and the light she leaves
var _flash_t := 99.0
var _flash_at := Vector3.ZERO
var _streak_from := Vector3.ZERO
var _streak_to := Vector3.ZERO
var _streak_t := 99.0


## One pass: a straight line through the frame, at one distance and angle.
class Pass:
	var kind := "glide"           # "glide", "warp_in" (she drops out of warp into the frame), "warp_out", "strike"
	var foe := ""                 # "borg", "klingon" or "strike": the enemy this pass meets
	var met := false
	var start := Vector3.ZERO
	var dir := Vector3.FORWARD
	var length := 1.0             # units from start to end
	var speed := 5.0              # units a second, gliding
	var basis := Basis.IDENTITY
	var scale := 0.5
	var fires: Array = []         # [distance along, "phaser" | "torpedo", bearing off her heading (radians)]
	var t := 0.0
	var s := 0.0                  # how far along she is
	var arrive_s := 0.0           # warp_in, strike: where she drops out of warp
	var leave_s := 1e9            # warp_out: where she goes to warp ...
	var leave_t := -1.0           # ... when she began (strike: set when the enemy is gone)
	var gone := false             # she has gone to warp
	var site := Vector3.ZERO      # where the cube comes out, or the Klingon waits (a strike)
	var view_in := 0.0            # the stretch of the line where she is wholly in view: from here ...
	var view_out := 1.0           # ... to here (units along it)
	var sounded := false          # the sound of her dropping out of warp has played
	var engaged := false          # ... and of her going to warp


func _ready() -> void:
	_rng.seed = 1701
	_build()
	_rehearse()


## Everything a fight draws, drawn once while the title fades in from black and then let go: each shader, light
## and particle system is built for the GPU the first time it is drawn, and building it in the middle of a fight
## is a hitch you can see (48 fps for a moment on an M5 Pro, against 120).
var _rehearsal: Node3D
var _rehearsal_frames := 0


func _rehearse() -> void:
	_rehearsal = Node3D.new()
	add_child(_rehearsal)
	_rehearsal.global_transform = camera.global_transform.translated_local(Vector3(0, 0, -depth_for(0.3)))
	_rehearsal.scale = Vector3.ONE * 0.03       # a speck in the middle, under the black: drawn, but not seen
	var parts: Array[Node3D] = []
	parts.append(StarshipModel.new(StarshipModel.KLINGON))
	var cloaked := StarshipModel.new(StarshipModel.KLINGON)
	parts.append(cloaked)
	var torn := StarshipModel.new()
	parts.append(torn)
	var cube := MeshInstance3D.new()
	cube.mesh = BoxMesh.new()
	cube.material_override = CubeFight._cube_material()
	parts.append(cube)
	for shader: Shader in [preload("res://shaders/conduit.gdshader"), preload("res://shaders/edges.gdshader")]:
		var m := MeshInstance3D.new()
		m.mesh = QuadMesh.new()
		var sm := ShaderMaterial.new()
		sm.shader = shader
		m.material_override = sm
		parts.append(m)
	var shield := TitleFx.Shield.new(Vector3(5, 3, 9))
	parts.append(shield)
	parts.append(TitleFx.Torpedo.new(TitleFx.TORPEDO, 1.0, 40.0))
	parts.append(TitleFx.Torpedo.new(TitleFx.HIVE, 1.0, 40.0, true))
	parts.append(TitleFx.Blast.new(4.0, TitleFx.FIRE, true, 1))
	parts.append(TitleFx.Blast.new(2.0, TitleFx.HIVE, false, 2))
	var beam := TitleFx.Beam.new(TitleFx.PHASER, 0.6)
	parts.append(beam)
	for i in parts.size():                     # side by side across the middle of the frame, behind the black
		_rehearsal.add_child(parts[i])
		parts[i].position = Vector3((i - parts.size() / 2.0) * 6.0, 0.0, 0.0)
	cloaked.cloak = 0.5
	torn.cut(Vector4(0, 0, 1, 0), 1.0, Vector4(1, 0, 0, 0), 1.0, 1.0)
	shield.hit(_rehearsal.global_position, 1.0, 1.0)
	beam.aim(_rehearsal.global_position + Vector3(-20, 0, 0), _rehearsal.global_position + Vector3(20, 0, 0), 1.0)


func seed_with(n: int) -> void:
	_rng.seed = n


func _build() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	_sky = ShaderMaterial.new()
	_sky.shader = preload("res://shaders/title_sky.gdshader")
	sky.sky_material = _sky
	sky.radiance_size = Sky.RADIANCE_SIZE_32      # nothing reflects it: the light is the scene's own
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.25, 0.3, 0.45)
	env.ambient_light_energy = 0.3
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.glow_enabled = true
	env.glow_intensity = 0.55
	env.glow_strength = 1.0
	env.glow_bloom = 0.04
	env.glow_hdr_threshold = 1.1
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	for i in 7:
		env.set_glow_level(i, i >= 1 and i <= 5)
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	key = DirectionalLight3D.new()           # from upper left and in front, as the sprites are lit
	key.light_energy = 0.95
	key.light_color = Color(1.0, 0.96, 0.9)
	key.rotation = Vector3(deg_to_rad(-38), deg_to_rad(-35), 0)
	add_child(key)
	var rim := DirectionalLight3D.new()      # a cool rim from behind, right
	rim.light_energy = 0.75
	rim.light_color = Color(0.55, 0.7, 1.0)
	rim.rotation = Vector3(deg_to_rad(15), deg_to_rad(150), 0)
	add_child(rim)
	add_child(_dust())
	camera = Camera3D.new()
	camera.fov = FOV
	camera.near = 0.5
	camera.far = 6000.0
	add_child(camera)
	ship = StarshipModel.new()
	ship.visible = false
	add_child(ship)
	shield = TitleFx.Shield.new(HER_RADII)
	ship.add_child(shield)
	_flash = TitleFx.glow(Color(0.85, 0.92, 1.0), 30.0)
	_flash.visible = false
	add_child(_flash)
	_streak = TitleFx.Beam.new(Color(0.55, 0.75, 1.0), 0.9, 0.8)
	add_child(_streak)


## Stars near enough to stream past as the view drifts on through them.
func _dust() -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/title_dust.gdshader")
	m.set_shader_parameter("tex", TitleFx.radial())
	quad.material = m
	mm.mesh = quad
	mm.instance_count = STARS
	var rng := RandomNumberGenerator.new()
	rng.seed = 47
	for i in STARS:
		var p := Vector3(rng.randf_range(-260, 260), rng.randf_range(-150, 150), rng.randf_range(-420, 0))
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, p))
		var tint := Color(0.8, 0.88, 1.0).lerp(Color(1.0, 0.9, 0.78), rng.randf())
		mm.set_instance_color(i, Color(tint, rng.randf_range(0.25, 1.0)))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.extra_cull_margin = 16384.0
	return mi


# --- the screen and the world ---------------------------------------------------------------------------------

func _screen() -> Vector2:
	return get_viewport().get_visible_rect().size


## Pixels at this window's height per pixel of the Pygame menu's 900.
func _px() -> float:
	return _screen().y / 900.0


## How far from the camera she is drawn at `scale`.
func depth_for(scale: float) -> float:
	var f := (_screen().y * 0.5) / tan(deg_to_rad(FOV) * 0.5)
	return LENGTH * f / (NEAR_LENGTH * scale * _px())


## The world point at screen pixel `p`, `depth` units in front of the camera.
func at_screen(p: Vector2, depth: float) -> Vector3:
	return camera.project_position(p, depth)


## Where a world point is on screen, and whether it is in front of the camera.
func on_screen(p: Vector3) -> Vector2:
	if camera.is_position_behind(p):
		return Vector2(-1e5, -1e5)
	return camera.unproject_position(p)


## Is a ball of `radius` at `p` wholly off screen?
func off_screen(p: Vector3, radius: float) -> bool:
	if camera.is_position_behind(p):
		return true
	var s := on_screen(p)
	var d := maxf(0.5, (p - camera.global_position).length())
	var r := radius * ((_screen().y * 0.5) / tan(deg_to_rad(FOV) * 0.5)) / d
	return s.x < -r or s.y < -r or s.x > _screen().x + r or s.y > _screen().y + r


## Is a ball of `radius` at `p` wholly on screen, a little in from the edges?
func wholly_on_screen(p: Vector3, radius: float) -> bool:
	if camera.is_position_behind(p):
		return false
	var s := on_screen(p)
	var d := maxf(0.5, (p - camera.global_position).length())
	var r := radius * ((_screen().y * 0.5) / tan(deg_to_rad(FOV) * 0.5)) / d + 30.0 * _px()
	return s.x > r and s.y > r and s.x < _screen().x - r and s.y < _screen().y - r


## A point on her, from hull units (x right, y forward, height).
func hull_point(h: Vector3) -> Vector3:
	return ship.global_transform * Vector3(h.x * 0.15, (h.z - 7.0) * 0.15, -(h.y + 0.75) * 0.15)


func her_position() -> Vector3:
	return ship.global_position


func play(name: String, at: Vector3, level: float) -> void:
	sound.emit(name, at, level)


## An enemy on demand ("klingon", "borg" or "strike"): her next pass meets one, with only a moment's wait for it.
## A kind of pass ("warp_in", "warp_out") makes her next pass that kind instead.
func summon(foe: String) -> void:
	if foe in KINDS:                          # a pass of this kind next (for films and tests)
		_next_kind = KINDS.find(foe)
		_since = 0
		_wait = minf(_wait, 0.5)
		return
	if current != null and current.foe != "" and not current.met:
		return
	if fight != null:
		return
	_next_foe = maxi(0, FOES.find(foe))
	_since = ENCOUNTER_EVERY
	_wait = minf(_wait, 0.5)
	_hurry = true


# --- planning -------------------------------------------------------------------------------------------------

## Screen rectangles her passes keep clear of where they can (the title's lettering and the menu), set by the
## title screen from its layout; a near pass too big to miss them takes the line that covers them least.
var keep_out: Array[Rect2] = []


## The share of her time in view that she spends over a keep-out rectangle, on the line planned in `p`.
func covers(p: Pass) -> float:
	if keep_out.is_empty():
		return 0.0
	var cb := camera.global_transform.basis
	var seen := 0
	var over := 0
	var along := 0.0
	var step := maxf(1.0, p.length / 60.0)
	while along <= p.length:
		var c := p.start + p.dir * along
		along += step
		if off_screen(c, LENGTH * 0.62):
			continue
		seen += 1
		var s := on_screen(c)
		var r := (on_screen(c + cb.x * LENGTH * 0.5) - s).length()
		for k: Rect2 in keep_out:
			if k.grow(r).has_point(s):
				over += 1
				break
	return float(over) / maxf(1.0, float(seen))


func _plan() -> Pass:
	var p := Pass.new()
	var due := _since >= ENCOUNTER_EVERY - 1
	_since += 1
	var w := _screen().x
	var h := _screen().y
	if due:
		p.foe = FOES[_next_foe]
		_next_foe = (_next_foe + 1) % FOES.size()
		_since = 0
		if p.foe == "borg":
			return _plan_cube(p)
		if p.foe == "strike":
			return _plan_strike(p)
		p.scale = _rng.randf_range(0.27, 0.38)
		p.kind = "glide"
		_line(p, Vector2(_rng.randf_range(0.5, 0.7) * w, _rng.randf_range(0.4, 0.6) * h), _rng.randf_range(0, TAU), 0.0)
		return p
	p.kind = KINDS[_next_kind]
	_next_kind = (_next_kind + 1) % KINDS.size()
	# mostly near enough to see her lines and her guns; now and then far off, small against the nebula
	var far := _rng.randf() < 0.2
	p.scale = exp(_rng.randf_range(log(SCALE_FAR), log(0.34)) if far else _rng.randf_range(log(0.34), log(SCALE_NEAR)))
	var best := 2.0
	var line := []
	for i in 12:                               # a line clear of the title and the menu, if one of a dozen is
		var mid := Vector2(_rng.randf_range(0.42, 0.86) * w, _rng.randf_range(0.25, 0.75) * h)
		var travel := _rng.randf_range(0, TAU)
		var toward := _rng.randf_range(-0.45, 0.45)
		_line(p, mid, travel, toward)
		var c := covers(p)
		if c < best:
			best = c
			line = [mid, travel, toward]
		if c == 0.0:
			break
	_line(p, line[0], line[1], line[2])
	p.speed = maxf(p.speed, p.length / CROSSING)
	var seen := p.view_out - p.view_in
	if p.kind == "warp_in":
		p.arrive_s = p.view_in + seen * _rng.randf_range(0.05, 0.2)
	elif p.kind == "warp_out":
		p.leave_s = p.view_in + seen * _rng.randf_range(0.55, 0.75)
	if _rng.randf() < 0.85:
		for n in range([1, 1, 2][_rng.randi() % 3]):
			var kind: String = _next_fire if n == 0 else ["phaser", "torpedo"][_rng.randi() % 2]
			var off := (1.0 if _rng.randf() < 0.5 else -1.0) * deg_to_rad(_rng.randf_range(35, 110)) if kind == "phaser" \
				else deg_to_rad(_rng.randf_range(-12, 12))
			var lo := maxf(0.35, p.arrive_s / p.length + 0.12)
			var hi := minf(0.62, p.leave_s / p.length - 0.15)
			if hi > lo:
				p.fires.append([p.length * _rng.randf_range(lo, hi), kind, off])
		p.fires.sort_custom(func(a: Array, b: Array) -> bool: return float(a[0]) < float(b[0]))
		if not p.fires.is_empty():
			_next_fire = "phaser" if _next_fire == "torpedo" else "torpedo"
	return p


## Her line through the frame: through the screen point `mid` at her scale's depth, along the screen bearing
## `travel` (0 up, clockwise), leaning `toward` the camera (or away) a little; from wholly off screen to wholly off.
func _line(p: Pass, mid: Vector2, travel: float, toward: float) -> void:
	var depth := depth_for(p.scale)
	var m := at_screen(mid, depth)
	var cb := camera.global_transform.basis
	var dir := (cb.x * sin(travel) + cb.y * cos(travel) + cb.z * toward).normalized()
	p.dir = dir
	var back := 0.0
	while back < 2000.0 and not off_screen(m - dir * back, LENGTH * 0.62):
		back += 1.0
	var ahead := 0.0
	while ahead < 2000.0 and not off_screen(m + dir * ahead, LENGTH * 0.62):
		ahead += 1.0
	p.start = m - dir * back
	p.length = back + ahead
	p.view_in = p.length
	p.view_out = 0.0
	var along := 0.0
	while along <= p.length:
		if wholly_on_screen(p.start + dir * along, LENGTH * 0.62):
			p.view_in = minf(p.view_in, along)
			p.view_out = maxf(p.view_out, along)
		along += 1.0
	if p.view_out <= p.view_in:                # never wholly in view (a near pass): her middle, then
		p.view_in = p.length * 0.3
		p.view_out = p.length * 0.7
	# a stately glide, as on the Pygame menu (100 to 130 pixels a second at 900 tall, slower when far)
	var px_per_unit := NEAR_LENGTH * p.scale * _px() / LENGTH
	p.speed = _rng.randf_range(100.0, 130.0) * sqrt(p.scale) * _px() / px_per_unit
	# seen from above, three-quarters, as the films show her (now and then from below)
	var to_cam := (camera.global_position - m).normalized()
	var lift := deg_to_rad(_rng.randf_range(18, 48)) * (1.0 if _rng.randf() < 0.85 else -0.7)
	var up := (to_cam * sin(lift) + cb.y * cos(lift)).normalized()
	if absf(up.dot(dir)) > 0.95:
		up = cb.y
	p.basis = Basis.looking_at(dir, up)


## A pass that sails by a patch of stars right of the menu, where a cube will come out to meet her: in from the
## right on a slant, just clear of its shields, slowly, so the whole fight happens beside her while she is in view.
func _plan_cube(p: Pass) -> Pass:
	var w := _screen().x
	var h := _screen().y
	p.kind = "glide"
	p.scale = _rng.randf_range(0.24, 0.30) * minf(1.0, w / 1500.0 / _px())
	var depth := depth_for(p.scale)
	var side := CubeFight.SIDE_LENGTHS * LENGTH
	var cx := clampf(_rng.randf_range(0.64, 0.72) * w, MENU_EDGE * _px() + 160.0 * _px(), w - 140.0 * _px())
	var site := at_screen(Vector2(cx, _rng.randf_range(0.47, 0.6) * h), depth + side * 0.3)
	p.site = site
	var gap := side * 0.5 * CubeFight.BUBBLE + HER_RADII.z * 0.7 + 3.0
	var cb := camera.global_transform.basis
	var best := -1e9
	var best_mid := Vector2.ZERO
	var best_travel := 0.0
	for i in 16:
		var travel := deg_to_rad(_rng.randf_range(215, 325))
		var t := Vector2(sin(travel), -cos(travel))
		for k: float in [1.0, -1.0]:
			var m3 := site + (cb.x * (-t.y) + cb.y * (-t.x)) * gap * k + cb.z * gap * 0.35
			var m := on_screen(m3)
			var her := HER_RADII.z * 0.6 * NEAR_LENGTH / LENGTH * p.scale * _px()
			var clear := minf(minf(m.x - MENU_EDGE * _px() - her, w - 20 - her - m.x), minf(m.y - 0.2 * h - her, h - 20 - her - m.y))
			if clear > best:
				best = clear
				best_mid = m
				best_travel = travel
	_line(p, best_mid, best_travel, 0.0)
	# start her on the line where it passes the cube, then back her out of the frame: the line is through `mid`
	p.speed *= 0.6
	return p


## A strike: she drops out of warp near a Klingon that waits, uncloaked, right of the menu; destroys it, and goes
## to warp again. The Klingon's place is chosen first, on screen; her line passes it, a little nearer the camera.
func _plan_strike(p: Pass) -> Pass:
	var w := _screen().x
	var h := _screen().y
	p.kind = "strike"
	p.scale = _rng.randf_range(0.34, 0.44)
	var depth := depth_for(p.scale)
	var k := Vector2(_rng.randf_range(0.66, 0.78) * w, _rng.randf_range(0.3, 0.42) * h)
	p.site = at_screen(k, depth + 8.0)
	var mid := Vector2(clampf(k.x - _rng.randf_range(0.12, 0.2) * w, (MENU_EDGE + 140.0) * _px(), w), k.y + 0.24 * h)
	var travel := deg_to_rad(_rng.randf_range(65, 100))           # across the frame, left to right, under it
	if _rng.randf() < 0.4:
		mid = Vector2(k.x + 0.1 * w, k.y + 0.3 * h)
		travel = deg_to_rad(_rng.randf_range(290, 320))          # or up from the lower right, toward it
	_line(p, mid, travel, _rng.randf_range(-0.25, 0.05))
	p.arrive_s = p.view_in + (p.view_out - p.view_in) * 0.1
	return p


# --- running --------------------------------------------------------------------------------------------------

func _process(delta: float) -> void:
	if _rehearsal != null:
		_rehearsal_frames += 1
		if _rehearsal_frames > 4:             # drawn: the GPU has them all now
			_rehearsal.queue_free()
			_rehearsal = null
	clock += delta
	_sky.set_shader_parameter("turn", clock * 0.004)
	camera.rotation = Vector3(0.006 * sin(clock * 0.11), 0.01 * sin(clock * 0.13), 0.0)
	if fight != null:
		fight.call("step", delta)
		if bool(fight.call("done")):
			fight.queue_free()
			fight = null
	_run_shots(delta)
	_run_warp_light(delta)
	if current == null:
		ship.visible = false
		_wait -= delta
		if _wait <= 0.0:
			current = _plan()
			_place(current)
		return
	var p := current
	var before := p.s
	p.t += delta
	_move(p, delta)
	for f: Array in p.fires:
		if before < float(f[0]) and float(f[0]) <= p.s and ship.visible:
			_fire(p, str(f[1]), float(f[2]))
	if p.foe != "" and not p.met and fight == null:
		_meet(p)
	if p.gone or (p.s >= p.length and p.kind != "strike") or p.t > 90.0:
		current = null
		ship.visible = false
		_wait = 0.5 if _hurry else _rng.randf_range(1.2, 3.5)
		_hurry = false


func _place(p: Pass) -> void:
	p.s = p.arrive_s if p.kind == "warp_in" or p.kind == "strike" else 0.0
	ship.drive = 0.25
	ship.scale = Vector3.ONE
	ship.visible = p.kind == "glide" or p.kind == "warp_out"
	shield.up = 0.0
	shield.fail = 0.0
	ship.global_transform = Transform3D(p.basis, p.start + p.dir * p.s)


## Where she is this frame: gliding; or bursting out of warp and slowing; or building to warp and gone.
func _move(p: Pass, delta: float) -> void:
	var arriving := p.kind == "warp_in" or p.kind == "strike"
	var burst := 0.5                          # seconds into the pass that she drops out of warp
	var pos := p.start + p.dir * p.s
	ship.scale = Vector3.ONE
	if arriving and p.t < burst + 0.32:
		if p.t < burst:
			ship.visible = false
			if not p.sounded:
				p.sounded = true
				play("warp_arrive", pos, 0.45)
			return
		var k := 1.0 - (p.t - burst) / 0.32
		if _flash_t > 1.0:
			_warp_flash(pos, 0.9)
		ship.visible = true
		ship.drive = 1.4
		ship.scale = Vector3(1.0, 1.0, 1.0 + 9.0 * k * k)
		ship.global_transform = Transform3D(p.basis.scaled_local(ship.scale), pos - p.dir * 220.0 * k * k)
		return
	if arriving:
		var since := p.t - burst - 0.32
		var slow := lerpf(5.0, 1.0, clampf(since / 1.4, 0.0, 1.0))
		ship.drive = move_toward(ship.drive, 0.25, delta * 0.8)
		if p.leave_t < 0.0 or p.t < p.leave_t:
			p.s += p.speed * slow * delta * (0.5 if fight != null else 1.0)
	elif p.leave_t < 0.0:
		p.s += p.speed * delta * (0.5 if fight != null and p.foe != "" else 1.0)    # she lingers while she fights
	if p.kind == "warp_out" and p.leave_t < 0.0 and p.s >= p.leave_s:
		p.leave_t = p.t
	if p.leave_t >= 0.0 and p.t >= p.leave_t:
		_leave(p, delta)
		return
	ship.visible = true
	ship.global_transform = Transform3D(p.basis, p.start + p.dir * p.s)


## Going to warp: the engines build, she leaps forward drawn out into a line of light, and is gone in a flash.
func _leave(p: Pass, delta: float) -> void:
	var j := p.t - p.leave_t
	const CHARGE := 1.5
	if j < CHARGE:
		ship.drive = lerpf(0.25, 1.7, smoothstep(0.0, CHARGE, j))
		p.s += p.speed * delta * (1.0 - 0.6 * j / CHARGE)
		if not p.engaged:
			p.engaged = true
			play("warp_engage", ship.global_position, 0.5)
		ship.visible = true
		ship.global_transform = Transform3D(p.basis, p.start + p.dir * p.s)
		return
	var k := (j - CHARGE) / 0.28
	var from := p.start + p.dir * p.s
	if k < 1.0:
		ship.visible = true
		var reach := 6.0 + 260.0 * k * k
		ship.global_transform = Transform3D(p.basis.scaled_local(Vector3(1.0, 1.0, 1.0 + 10.0 * k * k)), from + p.dir * reach * 0.5)
		_streak_from = from - p.dir * 4.0
		_streak_to = from + p.dir * reach
		_streak_t = 0.0
		return
	if ship.visible:
		ship.visible = false
		_warp_flash(from + p.dir * 266.0 * 0.5, 1.0)
	if j > CHARGE + 1.6:
		p.gone = true


func _warp_flash(at: Vector3, level: float) -> void:
	_flash_at = at
	_flash_t = 0.0
	_flash.set_meta("level", level)


func _run_warp_light(delta: float) -> void:
	_flash_t += delta
	var f := clampf(_flash_t / 0.8, 0.0, 1.0)
	_flash.visible = f < 1.0
	if _flash.visible:
		_flash.global_position = _flash_at
		var size := (0.4 + 1.6 * sqrt(f)) * maxf(1.0, (_flash_at - camera.global_position).length() / 60.0)
		_flash.scale = Vector3.ONE * size
		TitleFx.shine(_flash, Color(0.8, 0.9, 1.0), 4.0 * float(_flash.get_meta("level", 1.0)) * (1.0 - f) * (1.0 - f))
	_streak_t += delta
	var s := clampf(_streak_t / 0.9, 0.0, 1.0)
	_streak.aim(_streak_from, _streak_to, 2.2 * (1.0 - s) * (1.0 - s) if _streak_t < 0.9 else 0.0)


## Once she is well on screen, a Klingon decloaks off her beam, ahead of her; a cube comes out as soon as she is
## in view; on a strike the Klingon is already there.
func _meet(p: Pass) -> void:
	var u := p.s / p.length
	var x := on_screen(ship.global_position)
	var w := _screen().x
	var h := _screen().y
	var in_view := x.x > 30 and x.x < w - 30 and x.y > 30 and x.y < h - 30
	if p.foe == "borg":
		if u > 0.5:
			p.met = true
		elif in_view:
			p.met = true
			fight = CubeFight.new(self, p.site, _rng.randi())
			add_child(fight)
		return
	if p.foe == "strike":
		p.met = true
		fight = KlingonFight.new(self, p.site, _rng.randi(), true)
		add_child(fight)
		return
	if u > 0.6:
		p.met = true
		return
	if not (u >= 0.2 and x.x > 80 and x.x < w - 80 and x.y > 80 and x.y < h - 80):
		return
	var to_cam := (camera.global_position - ship.global_position).normalized()
	var fwd := p.dir
	var aside := fwd.cross(to_cam).normalized()
	var best := 1e9
	var spot := Vector3.ZERO
	var want := Vector2(0.7 * w, 0.5 * h)
	var edge := 150.0 * _px()
	for reach: float in [36.0, 29.0, 23.0]:
		for sgn: float in [-1.0, 1.0]:
			var k := ship.global_position + fwd * reach * 0.55 + aside * reach * sgn
			var s := on_screen(k)
			if s.x > (MENU_EDGE + 60.0) * _px() and s.x < w - edge and s.y > edge and s.y < h - edge:
				var score := s.distance_to(want) + _rng.randf() * 60.0
				if score < best:
					best = score
					spot = k
	if best < 1e9:
		p.met = true
		fight = KlingonFight.new(self, spot, _rng.randi(), false)
		add_child(fight)


## A strike's Klingon is gone: she goes to warp a moment later.
func strike_over() -> void:
	if current != null and current.kind == "strike" and current.leave_t < 0.0:
		current.leave_t = current.t + 2.2            # a beat to look at the wreck, then the engines build


# --- her weapons ----------------------------------------------------------------------------------------------

func _fire(p: Pass, kind: String, off: float) -> void:
	if kind == "phaser":
		var rel := Vector2(sin(off), cos(off))
		var ranked := EMITTERS.duplicate()
		ranked.sort_custom(func(a: Vector3, b: Vector3) -> bool: return a.x * rel.x + a.y * rel.y > b.x * rel.x + b.y * rel.y)
		for k in [2, 3][_rng.randi() % 2]:
			var bearing := off + deg_to_rad(_rng.randf_range(-2, 2))
			phaser(ranked[k], Callable(), 0.12 * k, BEAM_TIME, bearing)
		play("phaser", ship.global_position, 0.35)
	else:
		var n: int = [2, 3, 4][_rng.randi() % 3]
		for k in n:
			var bearing := off + deg_to_rad((k - (n - 1) / 2.0) * 3.0)
			var dir := ship.global_transform.basis * Vector3(sin(bearing), 0.0, -cos(bearing))
			torpedo(LAUNCH[k % 2], 0.16 * k, dir.normalized(), Callable(), TitleFx.TORPEDO)
		play("launch", ship.global_position, 0.4)


## One phaser shot from her `emitter` (hull units), `delay` seconds from now: at `target` (a Callable giving the
## world point it strikes each frame), or else out along `bearing` off her heading into the distance.
func phaser(emitter: Vector3, target: Callable, delay: float, life: float, bearing := 0.0) -> TitleFx.Beam:
	var b := TitleFx.Beam.new(TitleFx.PHASER, 0.5, 0.7)
	add_child(b)
	_shots.append([b, clock + delay, emitter, bearing, target, life])
	return b


## A torpedo from her launcher, `delay` seconds from now: seeking `target` if given (a Callable from the torpedo's
## position to where it goes), else straight out along `dir`; `on_hit` is told where it arrived.
func torpedo(launcher: Vector3, delay: float, dir: Vector3, target: Callable, color: Color,
		on_hit := Callable()) -> TitleFx.Torpedo:
	var speed := maxf(32.0, (ship.global_position - camera.global_position).length() * 0.9)
	var t := TitleFx.Torpedo.new(color, maxf(0.9, (ship.global_position - camera.global_position).length() * 0.022), speed)
	t.visible = false
	add_child(t)
	_torps.append([t, clock + delay, launcher, dir, target, on_hit])
	return t


func _run_shots(delta: float) -> void:
	var keep: Array = []
	for s: Array in _shots:
		var beam: TitleFx.Beam = s[0]
		var age := clock - float(s[1])
		var life := float(s[5])
		if age >= life or (current == null and age > 0.0):
			beam.queue_free()
			continue
		keep.append(s)
		if age < 0.0:
			beam.visible = false
			continue
		var from := hull_point(s[2])
		var target: Callable = s[4]
		var to: Vector3
		if target.is_valid():
			to = target.call()
		else:
			var b := float(s[3])
			to = from + ship.global_transform.basis * Vector3(sin(b), -0.04, -cos(b)) * 600.0
		var k := 1.0 - age / life
		k = k * k * (3.0 - 2.0 * k) * clampf(age / 0.05, 0.0, 1.0)
		var dist := (from - camera.global_position).length()
		(beam.material_override as ShaderMaterial).set_shader_parameter("width", maxf(0.25, dist * 0.0075))
		beam.aim(from, to, 1.6 * k)
	_shots = keep
	var left: Array = []
	for r: Array in _torps:
		var t: TitleFx.Torpedo = r[0]
		if t.done or not is_instance_valid(t):
			continue
		if clock < float(r[1]):
			left.append(r)
			continue
		if not t.visible:
			if current == null or not ship.visible:
				t.queue_free()
				continue
			t.visible = true
			t.global_position = hull_point(r[2])
			var target: Callable = r[4]
			if not target.is_valid():
				var dir: Vector3 = r[3]
				var aim := t.global_position + dir * 4000.0
				t.seek = func(_at: Vector3) -> Vector3: return aim
			else:
				t.seek = target
		var arrived := t.fly(delta, 0.0)
		if arrived and (r[5] as Callable).is_valid():
			(r[5] as Callable).call(t.global_position)
		if t.t > TORP_LIFE or arrived:
			t.done = true
			t.queue_free()
			continue
		left.append(r)
	_torps = left
