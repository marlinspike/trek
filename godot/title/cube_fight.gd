class_name CubeFight
extends Node3D
## A Borg cube meets her on the title screen (title/showpiece.gd), as on the Pygame menu (ui/cube_battle.py),
## a few salvos each way:
##
## 1. A green transwarp conduit opens and the cube slides out of it, growing as it comes, then the conduit closes.
##    She raises her shields.
## 2. The cube drags a pale green cutting beam across her shields.
## 3. She answers with phasers and a torpedo salvo. Its shields flare green and hold.
## 4. It fires a caged Borg torpedo and cuts at her again; her shields hold.
## 5. She fires phasers again, and the cube adapts: a cube of light ripples out from it and her beams die on its
##    shields at once.
## 6. She fires a heavier spread. Two rounds flare on its shields, which flicker and fail; the last two reach the
##    hull. Fires break out inside, its green lights stutter and go dark, and it blows apart with a green flash.
##
## Times are seconds from the conduit opening.

const SIDE_LENGTHS := 1.35        # the cube's side, in lengths of her
const BUBBLE := 1.5               # its shield's radius, in half-sides
const CUTTER := Color(0.61, 1.0, 0.54)
const OPEN := 0.6
const ARRIVE := Vector2(0.35, 2.2)
const CLOSE := Vector2(1.9, 2.8)
const SHIELDS_UP := 1.2
const CUT_1 := 2.9
const CUT_HOLD := 1.9
const PHASERS_1 := 4.9
const TORPS_1 := 5.7
const BORG_TORP := 7.3
const CUT_2 := 7.7
const PHASERS_2 := 9.5
const FINAL := 10.6
const CHAIN := [0.35, 0.6, 0.85, 1.05, 1.3, 1.5]
const BOOM := 1.85
const SHIELD_FAIL := 0.45
const ADAPT_RIPPLE := 1.1

var sp: Showpiece
var t := 0.0
var alive := true
var side := 20.0
var cube: MeshInstance3D
var bubble: TitleFx.Shield

var _rng := RandomNumberGenerator.new()
var _site := Vector3.ZERO
var _from := Vector3.ZERO
var _material: ShaderMaterial
var _conduit: MeshInstance3D
var _conduit_m: ShaderMaterial
var _glow: OmniLight3D
var _ripple: MeshInstance3D
var _ripple_m: ShaderMaterial
var _fired := {}
var _cuts: Array = []             # [Beam, start, sweep sign, face offset]
var _flares: Array = []
var _fires: Array = []            # [OmniLight3D, glow, local point, since]
var _cage: TitleFx.Torpedo
var _adapted := -1.0
var _shields_fail := -1.0
var _hull_hit := -1.0
var _done_at := 1e9
var _cut_flare := 0.0


func _init(showpiece: Showpiece, at: Vector3, seed: int) -> void:
	sp = showpiece
	_site = at
	_rng.seed = seed
	side = SIDE_LENGTHS * Showpiece.LENGTH


func _ready() -> void:
	global_position = _site
	var to_cam := (sp.camera.global_position - _site).normalized()
	_from = _site - to_cam * side * 2.5
	cube = MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3.ONE
	cube.mesh = box
	_material = _cube_material()
	cube.material_override = _material
	cube.rotation = Vector3(deg_to_rad(_rng.randf_range(16, 28)), deg_to_rad(_rng.randf_range(28, 50)), deg_to_rad(_rng.randf_range(-8, 8)))
	cube.visible = false
	add_child(cube)
	bubble = TitleFx.Shield.new(Vector3.ONE * side * 0.5 * BUBBLE, TitleFx.HIVE)
	add_child(bubble)
	_conduit = MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2.ONE * side * BUBBLE * 1.35
	_conduit.mesh = q
	_conduit_m = ShaderMaterial.new()
	_conduit_m.shader = preload("res://shaders/conduit.gdshader")
	_conduit.material_override = _conduit_m
	_conduit.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_conduit)
	_conduit.look_at(sp.camera.global_position, sp.camera.global_transform.basis.y)
	_conduit.rotate_object_local(Vector3.UP, PI)
	_glow = OmniLight3D.new()                 # the hive's own green light, and the conduit's
	_glow.light_color = TitleFx.HIVE
	_glow.omni_range = side * 4.0
	_glow.light_energy = 0.0
	add_child(_glow)
	_ripple = MeshInstance3D.new()
	var shell := BoxMesh.new()
	shell.size = Vector3.ONE
	_ripple.mesh = shell
	_ripple_m = ShaderMaterial.new()
	_ripple_m.shader = preload("res://shaders/edges.gdshader")
	_ripple.material_override = _ripple_m
	_ripple.visible = false
	add_child(_ripple)
	sp.play("hive", _site, 0.5)


static func _cube_material() -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/borg_cube.gdshader")
	return m


func done() -> bool:
	return not alive and t > _done_at


func _once(key: String, at: float) -> bool:
	if _fired.has(key) or t < at:
		return false
	_fired[key] = true
	return true


## The point on its hull facing `toward`, slid `slide` of a half-side along that face.
func _facing(toward: Vector3, slide := 0.0) -> Vector3:
	var l := cube.to_local(toward)
	var a := l.abs()
	var p := l / maxf(a.x, maxf(a.y, a.z)) * 0.5
	var along := Vector3(0, 0.5, 0) if a.y < maxf(a.x, a.z) else Vector3(0.5, 0, 0)
	return cube.to_global(p + along * slide)


func step(dt: float) -> void:
	t += dt
	_arrive()
	sp.shield.up = clampf((t - SHIELDS_UP) / 0.3, 0.0, 1.0) if alive else maxf(0.0, sp.shield.up - dt)
	if _once("shields", SHIELDS_UP):
		sp.play("shield", sp.her_position(), 0.25)
	if alive and sp.ship.visible:
		_script()
	_run_cuts(dt)
	if _cage != null and is_instance_valid(_cage):
		if _cage.fly(dt, 0.0):
			sp.shield.hit(_cage.global_position, 1.0, 1.1)
			sp.play("shield", _cage.global_position, 0.5)
			_cage.queue_free()
			_cage = null
	var keep: Array = []
	for f: Array in _flares:
		if t >= float(f[0]):
			(f[1] as Callable).call()
		else:
			keep.append(f)
	_flares = keep
	_adaptation()
	_burning(dt)
	bubble.fail = 1.0 if _shields_fail >= 0.0 and t - _shields_fail < SHIELD_FAIL and alive else 0.0


## The conduit opens, the cube comes out of it growing as it comes, and the conduit closes behind it.
func _arrive() -> void:
	var opening := minf(1.0, t / OPEN)
	var closing := clampf((t - CLOSE.x) / (CLOSE.y - CLOSE.x), 0.0, 1.0)
	var u := (1.0 - (1.0 - opening) ** 2) * (1.0 - closing ** 1.5)
	_conduit.visible = u > 0.001
	_conduit_m.set_shader_parameter("open", u)
	_conduit_m.set_shader_parameter("flash", clampf(1.0 - t / (OPEN + 0.3), 0.0, 1.0))
	var a := clampf((t - ARRIVE.x) / (ARRIVE.y - ARRIVE.x), 0.0, 1.0)
	var e := 1.0 - (1.0 - a) ** 3
	if alive:
		cube.visible = a > 0.0
		cube.global_position = _from.lerp(_site, e)
		cube.scale = Vector3.ONE * side * (0.25 + 0.75 * e)
	var dying := 0.0 if _hull_hit < 0.0 else clampf((t - _hull_hit) / BOOM, 0.0, 1.0)
	_glow.light_energy = (u * 6.0 + (0.6 + 0.15 * sin(t * 1.3)) * a * (1.0 - dying)) * (1.0 if alive else 0.0)


func _script() -> void:
	var her := sp.her_position()
	for k: Array in [["cut1", CUT_1, -1.0, -0.4], ["cut2", CUT_2, 1.0, 0.45]]:
		if _once(str(k[0]), float(k[1])):
			var b := TitleFx.Beam.new(CUTTER, 0.6, 0.9)
			sp.add_child(b)
			_cuts.append([b, t, float(k[2]), float(k[3])])
			sp.play("cutter", _site, 0.45)
	if _once("cage", BORG_TORP):
		var speed := maxf(22.0, (her - sp.camera.global_position).length() * 0.45)
		_cage = TitleFx.Torpedo.new(TitleFx.HIVE, maxf(1.4, speed * 0.05), speed, true)
		sp.add_child(_cage)
		_cage.global_position = _facing(her, 0.2)
		_cage.seek = func(p: Vector3) -> Vector3: return sp.shield.surface_toward(p)
		sp.play("launch", _site, 0.4)
	for k: Array in [["ph1", PHASERS_1, false], ["ph2", PHASERS_2, true]]:
		if _once(str(k[0]), float(k[1])):
			var adapted := bool(k[2])
			var rel := sp.ship.global_transform.basis.inverse() * (_site - her)
			var ranked := Showpiece.EMITTERS.duplicate()
			ranked.sort_custom(func(a: Vector3, b: Vector3) -> bool:
				return a.x * rel.x - a.y * rel.z > b.x * rel.x - b.y * rel.z)
			var life := Showpiece.BEAM_TIME * (0.55 if adapted else 1.0)
			for n in (3 if adapted else 2):
				var em: Vector3 = ranked[n]
				sp.phaser(em, func() -> Vector3: return bubble.surface_toward(sp.hull_point(em)), 0.14 * n, life)
				_flares.append([t + 0.14 * n + 0.04, func() -> void:
					bubble.hit(bubble.surface_toward(sp.hull_point(em)), 0.0, life + 0.3)])
			sp.play("phaser", her, 0.4)
			if adapted:
				_adapted = t + 0.25
	if _once("t1", TORPS_1):
		for n in 3:
			sp.torpedo(Showpiece.LAUNCH[n % 2], 0.22 * n, Vector3.FORWARD,
				func(p: Vector3) -> Vector3: return bubble.surface_toward(p), TitleFx.TORPEDO,
				func(at: Vector3) -> void:
					bubble.hit(at, 1.0, 0.9)
					sp.play("shield", at, 0.4))
		sp.play("launch", her, 0.45)
	if _once("t2", FINAL):
		for n in 4:
			var on_hull := n >= 2
			var slide := -0.3 if n == 2 else 0.25
			var target := func(p: Vector3) -> Vector3:
				return _facing(sp.her_position(), slide) if on_hull and _shields_fail >= 0.0 else bubble.surface_toward(p)
			var hit := func(at: Vector3) -> void:
				if not alive:
					return
				if on_hull:
					var spark := TitleFx.Blast.new(2.2, TitleFx.FIRE, false, _rng.randi())
					sp.add_child(spark)
					spark.global_position = at
					sp.play("blast", at, 0.5)
					if _hull_hit < 0.0:
						_hull_hit = t
						for c: float in CHAIN:
							_flares.append([t + c, _fire_inside])
						_flares.append([t + BOOM, _break_up])
				else:
					bubble.hit(at, 1.0, 0.9)
					sp.play("shield", at, 0.4)
					if n == 1:
						_shields_fail = t
						sp.play("collapse", at, 0.45)
			sp.torpedo(Showpiece.LAUNCH[n % 2], 0.2 * n, Vector3.FORWARD, target, TitleFx.TORPEDO, hit)
		sp.play("launch", her, 0.5)


## While a cutting beam is held on her shields, it drags across them, lighting them where it touches.
func _run_cuts(dt: float) -> void:
	var keep: Array = []
	_cut_flare -= dt
	for c: Array in _cuts:
		var beam: TitleFx.Beam = c[0]
		var age := t - float(c[1])
		if age >= CUT_HOLD + 0.25 or not alive or not sp.ship.visible:
			beam.queue_free()
			continue
		keep.append(c)
		var her := sp.her_position()
		var from := _facing(her, float(c[3]))
		var sweep := (age / CUT_HOLD - 0.5) * 1.1 * float(c[2])
		var d := (from - her).normalized().rotated(sp.ship.global_transform.basis.y, sweep)
		var to := sp.shield.surface_toward(her + d * 100.0)
		var k := clampf(age / 0.15, 0.0, 1.0) * clampf((CUT_HOLD + 0.25 - age) / 0.25, 0.0, 1.0)
		var dist := (from - sp.camera.global_position).length()
		(beam.material_override as ShaderMaterial).set_shader_parameter("width", maxf(0.3, dist * 0.009))
		beam.aim(from, to, 1.7 * k)
		if _cut_flare <= 0.0 and age < CUT_HOLD:
			sp.shield.hit(to, 0.0, 0.45)
			_cut_flare = 0.08
	_cuts = keep


## It adapts: a cube of light ripples out from it, the shape of the hive.
func _adaptation() -> void:
	var u := (t - _adapted) / ADAPT_RIPPLE if _adapted >= 0.0 else -1.0
	_ripple.visible = u >= 0.0 and u < 1.0 and alive
	if _ripple.visible:
		_ripple.global_transform = Transform3D(cube.global_transform.basis.orthonormalized().scaled(Vector3.ONE * side * (1.05 + 1.1 * pow(u, 0.6))), cube.global_position)
		_ripple_m.set_shader_parameter("level", pow(1.0 - u, 1.4) * 1.4)
		if u < 0.05 and not _fired.has("adapt_sound"):
			_fired["adapt_sound"] = true
			sp.play("fizzle", _site, 0.4)


## Fires break out inside it, one after another; its lights stutter and fail.
func _fire_inside() -> void:
	if not alive:
		return
	var local := Vector3(_rng.randf_range(-0.42, 0.42), _rng.randf_range(-0.42, 0.42), _rng.randf_range(-0.42, 0.42))
	var axis := _rng.randi() % 3
	local[axis] = 0.5 * (1.0 if cube.to_local(sp.camera.global_position)[axis] > 0.0 else -1.0)
	var light := OmniLight3D.new()
	light.light_color = TitleFx.FIRE
	light.omni_range = side * 0.35
	cube.add_child(light)
	light.position = local
	var g := TitleFx.glow(TitleFx.FIRE, 1.0)
	cube.add_child(g)
	g.position = local
	_fires.append([light, g, t])
	var spark := TitleFx.Blast.new(side * 0.12, TitleFx.FIRE, false, _rng.randi())
	sp.add_child(spark)
	spark.global_position = cube.to_global(local)
	sp.play("blast", spark.global_position, 0.25)


func _burning(_dt: float) -> void:
	if _hull_hit < 0.0 or not alive:
		return
	var u := clampf((t - _hull_hit) / BOOM, 0.0, 1.0)
	_material.set_shader_parameter("stutter", 0.25 + 0.75 * u)
	_material.set_shader_parameter("dark", u * u)
	for f: Array in _fires:
		var age := t - float(f[2])
		var flick := 0.75 + 0.25 * sin(t * 23.0 + age * 7.0) * sin(t * 9.0)
		(f[0] as OmniLight3D).light_energy = 6.0 * flick * minf(1.0, 0.4 + age)
		var g: MeshInstance3D = f[1]
		g.scale = Vector3.ONE * (0.12 + 0.1 * minf(1.0, age)) / cube.scale.x * side
		TitleFx.shine(g, TitleFx.FIRE, 2.2 * flick)


func _break_up() -> void:
	if not alive:
		return
	alive = false
	_done_at = t + 5.2
	var at := cube.global_transform
	cube.visible = false
	bubble.visible = false
	var make := func() -> Node3D:
		var m := MeshInstance3D.new()
		var box := BoxMesh.new()
		box.size = Vector3.ONE
		m.mesh = box
		var mat := _cube_material()
		mat.set_shader_parameter("dark", 0.85)
		m.material_override = mat
		m.set_meta("cut", func(a: Vector4, ka: float, b: Vector4, kb: float, burn: float) -> void:
			mat.set_shader_parameter("cut_a", a)
			mat.set_shader_parameter("keep_a", ka)
			mat.set_shader_parameter("cut_b", b)
			mat.set_shader_parameter("keep_b", kb)
			mat.set_shader_parameter("burn", burn))
		return m
	var pieces := TitleFx.Breakup.new(make, at, Vector3.ZERO, 1.0, _rng.randi(), side)   # cut in the unit box's space
	sp.add_child(pieces)
	var blast := TitleFx.Blast.new(side * 0.42, TitleFx.HIVE.lerp(Color.WHITE, 0.2), true, _rng.randi())
	sp.add_child(blast)
	blast.global_position = at.origin
	var fire := TitleFx.Blast.new(side * 0.3, TitleFx.FIRE, true, _rng.randi())
	sp.add_child(fire)
	fire.global_position = at.origin
	sp.play("breakup", at.origin, 0.75)
