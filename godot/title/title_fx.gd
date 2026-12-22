class_name TitleFx
extends RefCounted
## The title screen's light and fire (scenes/title.gd): glows, beams, torpedo trails, shield bubbles, blasts and
## ships breaking up, all in 3D and all bright enough to bloom. Each piece is a node that runs itself; a blast and
## the pieces of a ship free themselves when they are done.

const PHASER := Color(1.0, 0.63, 0.29)        # the game's colours (factions.toml, ui/showpiece.py)
const TORPEDO := Color(1.0, 0.37, 0.23)
const DISRUPTOR := Color(0.38, 0.91, 0.35)
const KLINGON_TORPEDO := Color(0.72, 0.95, 0.24)
const HIVE := Color(0.36, 1.0, 0.48)
const SHIELD := Color(0.45, 0.72, 1.0)
const FIRE := Color(1.0, 0.55, 0.22)

static var _radial: GradientTexture2D


## A point of light's texture: a hot core with a soft fall-off.
static func radial() -> GradientTexture2D:
	if _radial != null:
		return _radial
	var g := Gradient.new()
	g.set_color(0, Color.WHITE)
	g.set_color(1, Color(1, 1, 1, 0))
	g.add_point(0.08, Color(1, 1, 1, 0.75))
	g.add_point(0.3, Color(1, 1, 1, 0.14))
	g.add_point(0.6, Color(1, 1, 1, 0.03))
	_radial = GradientTexture2D.new()
	_radial.gradient = g
	_radial.fill = GradientTexture2D.FILL_RADIAL
	_radial.fill_from = Vector2(0.5, 0.5)
	_radial.fill_to = Vector2(1.0, 0.5)
	_radial.width = 128
	_radial.height = 128
	return _radial


## A glow facing the camera, `size` units across; light it with `shine`.
static func glow(color: Color, size: float) -> MeshInstance3D:
	var q := QuadMesh.new()
	q.size = Vector2(size, size)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.albedo_texture = radial()
	m.albedo_color = color
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.no_depth_test = false
	m.disable_receive_shadows = true
	var mi := MeshInstance3D.new()
	mi.mesh = q
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


## Set a glow's colour and brightness (above 1 blooms).
static func shine(g: MeshInstance3D, color: Color, level: float) -> void:
	var m := g.material_override as StandardMaterial3D
	m.albedo_color = Color(color.r * level, color.g * level, color.b * level, clampf(level, 0.0, 1.0))


## A beam of light between two points, turned to the camera: a phaser, a disruptor, the Borg's cutting beam.
class Beam extends MeshInstance3D:
	var _m: ShaderMaterial

	func _init(color: Color, width: float, core := 0.6) -> void:
		var q := QuadMesh.new()
		q.size = Vector2.ONE
		mesh = q
		_m = ShaderMaterial.new()
		_m.shader = preload("res://shaders/beam.gdshader")
		_m.set_shader_parameter("color", color)
		_m.set_shader_parameter("width", width)
		_m.set_shader_parameter("core", core)
		material_override = _m
		cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		extra_cull_margin = 16384.0
		visible = false

	func aim(from: Vector3, to: Vector3, level: float) -> void:
		visible = level > 0.003
		_m.set_shader_parameter("from", from)
		_m.set_shader_parameter("to", to)
		_m.set_shader_parameter("level", level)


## A glowing trail behind a torpedo: a ribbon through where it has been, turned to the camera, fading behind it.
class Trail extends MeshInstance3D:
	var length := 0.9                 # seconds of trail
	var width := 0.6
	var color := TORPEDO
	var _points: Array = []           # [position, time]
	var _im := ImmediateMesh.new()

	func _init(c: Color, w: float) -> void:
		color = c
		width = w
		mesh = _im
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.vertex_color_use_as_albedo = true
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
		material_override = m
		cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		extra_cull_margin = 16384.0

	func add(p: Vector3, now: float) -> void:
		_points.append([p, now])
		while not _points.is_empty() and now - float(_points[0][1]) > length:
			_points.pop_front()
		_draw(now)

	func fade(now: float) -> void:
		while not _points.is_empty() and now - float(_points[0][1]) > length:
			_points.pop_front()
		_draw(now)

	func _draw(now: float) -> void:
		_im.clear_surfaces()
		var cam := get_viewport().get_camera_3d() if is_inside_tree() else null
		if _points.size() < 2 or cam == null:
			return
		var eye := cam.global_position
		_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for i in _points.size():
			var p: Vector3 = _points[i][0]
			var q: Vector3 = _points[mini(i + 1, _points.size() - 1)][0] if i < _points.size() - 1 else p
			var o: Vector3 = _points[maxi(i - 1, 0)][0]
			var axis := (q - o).normalized()
			var side := axis.cross(eye - p).normalized()
			var k := clampf(1.0 - (now - float(_points[i][1])) / length, 0.0, 1.0)
			var w := width * (0.25 + 0.75 * k)
			var c := Color(color.r * 2.2 * k * k, color.g * 2.2 * k * k, color.b * 2.2 * k * k, k * k)
			_im.surface_set_color(c)
			_im.surface_add_vertex(to_local(p + side * w * 0.5))
			_im.surface_set_color(c)
			_im.surface_add_vertex(to_local(p - side * w * 0.5))
		_im.surface_end()


## A shield bubble round a ship: an ellipsoid with `radii`, lit where it is struck.
class Shield extends MeshInstance3D:
	var up := 0.0:                    # 0..1: raised (a faint shimmer)
		set(v):
			up = v
			_m.set_shader_parameter("up", v)
	var fail := 0.0:                  # 0..1: flickering as it gives way
		set(v):
			fail = v
			_m.set_shader_parameter("fail", v)
	var _m: ShaderMaterial
	var _hits: Array = []             # [local direction, life, spread, decay]

	func _init(radii: Vector3, tint := SHIELD) -> void:
		var s := SphereMesh.new()
		s.radius = 1.0
		s.height = 2.0
		s.radial_segments = 48
		s.rings = 24
		mesh = s
		scale = radii
		_m = ShaderMaterial.new()
		_m.shader = preload("res://shaders/shield_bubble.gdshader")
		_m.set_shader_parameter("tint", tint)
		_m.set_shader_parameter("power", 0.9)
		material_override = _m
		cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	## A blow where `at` (world) meets the bubble: a beam's patch (spread 0) or a torpedo's ring (1).
	func hit(at: Vector3, spread := 0.0, life := 0.9) -> void:
		var d := to_local(at)
		if d.length() < 0.001:
			d = Vector3.UP
		_hits.append([d.normalized(), 1.0, spread, 1.0 / maxf(0.1, life)])
		if _hits.size() > 6:
			_hits.pop_front()

	## Where a line from `from` toward the bubble's centre meets it (world).
	func surface_toward(from: Vector3) -> Vector3:
		var d := to_local(from).normalized()
		return to_global(d)

	func _process(delta: float) -> void:
		var packed: Array = []
		var spreads: Array = []
		var keep: Array = []
		for h: Array in _hits:
			h[1] = float(h[1]) - delta * float(h[3])
			if float(h[1]) > 0.0:
				keep.append(h)
		_hits = keep
		for i in 6:
			if i < _hits.size():
				var d: Vector3 = _hits[i][0]
				packed.append(Vector4(d.x, d.y, d.z, float(_hits[i][1])))
				spreads.append(float(_hits[i][2]))
			else:
				packed.append(Vector4(0, 1, 0, 0))
				spreads.append(0.0)
		_m.set_shader_parameter("hits", packed)
		_m.set_shader_parameter("spread", spreads)
		visible = not _hits.is_empty() or up > 0.0 or fail > 0.0


## A blast: a flash that lights everything near it, a shockwave racing out, burning wreckage and sparks. `size` is
## the ship's (units); `tint` the flash's own colour (the Borg's is green).
class Blast extends Node3D:
	var size := 6.0
	var tint := FIRE
	var big := true                   # a ship going up (shockwave, wreckage), or a torpedo's hit on a hull
	var life := 3.5
	var _t := 0.0
	var _flash: MeshInstance3D
	var _core: MeshInstance3D
	var _light: OmniLight3D
	var _wave: MeshInstance3D
	var _wave_m: ShaderMaterial
	var _sparks: GPUParticles3D
	var _wreck: GPUParticles3D

	func _init(s: float, c := FIRE, whole := true, seed := 1) -> void:
		size = s
		tint = c
		big = whole
		life = 4.6 if whole else 1.4
		var rng := RandomNumberGenerator.new()
		rng.seed = seed
		_flash = TitleFx.glow(c, s * (5.0 if whole else 1.6))
		add_child(_flash)
		_core = TitleFx.glow(Color.WHITE, s * (2.2 if whole else 0.7))
		add_child(_core)
		_light = OmniLight3D.new()
		_light.light_color = c.lerp(Color.WHITE, 0.3)
		_light.omni_range = s * (9.0 if whole else 3.0)
		_light.omni_attenuation = 1.4
		add_child(_light)
		_sparks = TitleFx.sparks(c, s, whole)
		add_child(_sparks)
		if whole:
			var q := QuadMesh.new()
			q.size = Vector2(s * 9.0, s * 9.0)
			_wave = MeshInstance3D.new()
			_wave.mesh = q
			_wave_m = ShaderMaterial.new()
			_wave_m.shader = preload("res://shaders/shockwave.gdshader")
			_wave_m.set_shader_parameter("tint", c.lerp(Color.WHITE, 0.25))
			_wave.material_override = _wave_m
			_wave.rotation = Vector3(rng.randf_range(-1.1, -0.4), rng.randf_range(-0.6, 0.6), rng.randf_range(-0.4, 0.4))
			_wave.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(_wave)
			_wreck = TitleFx.wreckage(s)
			add_child(_wreck)

	func _ready() -> void:
		_sparks.emitting = true
		if _wreck != null:
			_wreck.emitting = true
		_step(0.0)

	func _process(delta: float) -> void:
		_t += delta
		_step(_t)
		if _t >= life:
			queue_free()

	func _step(t: float) -> void:
		var f := clampf(t / (0.9 if big else 0.35), 0.0, 1.0)
		var flash := (1.0 - f) * (1.0 - f)
		var swell := 0.6 + 0.6 * sqrt(f)
		_flash.scale = Vector3.ONE * swell
		TitleFx.shine(_flash, tint, 2.6 * flash)
		TitleFx.shine(_core, Color.WHITE, 5.0 * flash * flash)
		_light.light_energy = (14.0 if big else 4.0) * flash
		if _wave != null:
			var u := clampf((t - 0.05) / 1.9, 0.0, 1.0)
			_wave_m.set_shader_parameter("t", u)
			_wave.visible = u < 1.0


## Sparks and embers flying out of a blast.
static func sparks(c: Color, s: float, whole: bool) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = 220 if whole else 50
	p.lifetime = 2.4 if whole else 0.9
	p.one_shot = true
	p.explosiveness = 0.92
	p.emitting = false
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0, 0, 0)
	pm.spread = 180.0
	pm.initial_velocity_min = s * (0.8 if whole else 0.6)
	pm.initial_velocity_max = s * (3.2 if whole else 2.0)
	pm.gravity = Vector3.ZERO
	pm.damping_min = s * 0.2
	pm.damping_max = s * 0.6
	pm.scale_min = 0.5
	pm.scale_max = 1.4
	var ramp := Gradient.new()
	ramp.set_color(0, Color(4.0, 3.2, 2.2, 1.0))
	ramp.add_point(0.25, Color(c.r * 3.0, c.g * 3.0, c.b * 3.0, 1.0))
	ramp.set_color(ramp.get_point_count() - 1, Color(c.r * 0.5, c.g * 0.3, c.b * 0.2, 0.0))
	var rt := GradientTexture1D.new()
	rt.gradient = ramp
	pm.color_ramp = rt
	p.process_material = pm
	var q := QuadMesh.new()
	q.size = Vector2(0.35, 0.35) * maxf(1.0, s / 6.0)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = radial()
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	q.material = m
	p.draw_pass_1 = q
	p.visibility_aabb = AABB(Vector3.ONE * -s * 12.0, Vector3.ONE * s * 24.0)
	return p


## Tumbling wreckage: dark plates glowing hot at first, cooling as they fly apart.
static func wreckage(s: float) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.amount = 60
	p.lifetime = 4.4
	p.one_shot = true
	p.explosiveness = 0.95
	p.emitting = false
	var pm := ParticleProcessMaterial.new()
	pm.spread = 180.0
	pm.initial_velocity_min = s * 0.3
	pm.initial_velocity_max = s * 1.4
	pm.gravity = Vector3.ZERO
	pm.angular_velocity_min = -220.0
	pm.angular_velocity_max = 220.0
	pm.particle_flag_rotate_y = true
	pm.scale_min = 0.4
	pm.scale_max = 1.6
	var ramp := Gradient.new()
	ramp.set_color(0, Color(1.0, 0.55, 0.2, 1.0))
	ramp.add_point(0.3, Color(0.6, 0.25, 0.1, 0.5))
	ramp.set_color(ramp.get_point_count() - 1, Color(0.1, 0.1, 0.1, 0.0))
	var rt := GradientTexture1D.new()
	rt.gradient = ramp
	pm.color_ramp = rt
	p.process_material = pm
	var b := BoxMesh.new()
	b.size = Vector3(0.5, 0.12, 0.35) * maxf(1.0, s / 7.0)
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/wreckage.gdshader")
	b.material = m
	p.draw_pass_1 = b
	p.visibility_aabb = AABB(Vector3.ONE * -s * 12.0, Vector3.ONE * s * 24.0)
	return p


## A ship breaking up: copies of her model, each keeping one piece of her (two planes through her cut her in
## three), drifting apart and tumbling, glowing where she is torn, then going dark. `make` builds one copy.
class Breakup extends Node3D:
	var life := 5.0
	var _t := 0.0
	var _pieces: Array = []           # [node, velocity, spin axis, spin rate, set burn: Callable]

	## `size`: the model's own size, in its own units (where the planes cut it); `spread`: the size the pieces part
	## by, in world units (the same, unless the model is scaled up, as the cube is).
	func _init(make: Callable, at: Transform3D, drift: Vector3, size: float, seed := 1, spread := -1.0) -> void:
		if spread < 0.0:
			spread = size
		var rng := RandomNumberGenerator.new()
		rng.seed = seed
		var na := Vector3(rng.randf_range(-0.3, 0.3), rng.randf_range(-0.2, 0.2), 1.0).normalized()
		var plane_a := Vector4(na.x, na.y, na.z, rng.randf_range(-0.1, 0.12) * size)
		var nb := Vector3(1.0, rng.randf_range(-0.3, 0.3), rng.randf_range(-0.3, 0.3)).normalized()
		var plane_b := Vector4(nb.x, nb.y, nb.z, rng.randf_range(-0.08, 0.08) * size)
		for side: Array in [[1.0, 0.0], [-1.0, 1.0], [-1.0, -1.0]]:
			var piece: Node3D = make.call()
			piece.transform = at
			add_child(piece)
			var setter: Callable = piece.get_meta("cut")
			var out := at.basis * (Vector3(nb.x, nb.y, nb.z) * float(side[1]) + na * float(side[0]))
			var v := drift + out.normalized() * spread * rng.randf_range(0.12, 0.28)
			var axis := Vector3(rng.randf_range(-1, 1), rng.randf_range(-1, 1), rng.randf_range(-1, 1)).normalized()
			_pieces.append([piece, v, axis, rng.randf_range(0.25, 0.7) * (1.0 if rng.randf() < 0.5 else -1.0), setter, plane_a, float(side[0]), plane_b, float(side[1])])

	func _ready() -> void:
		_process(0.0)          # the pieces are cut before they are first drawn

	func _process(delta: float) -> void:
		_t += delta
		var burn := clampf(1.0 - _t / (life * 0.8), 0.0, 1.0)
		for p: Array in _pieces:
			var n: Node3D = p[0]
			n.position += (p[1] as Vector3) * delta
			n.rotate(p[2] as Vector3, float(p[3]) * delta)
			(p[4] as Callable).call(p[5], p[6], p[7], p[8], burn * (0.7 + 0.3 * sin(_t * 17.0 + float(p[3]) * 9.0)))
		if _t >= life:
			queue_free()
		elif _t > life - 1.2:
			for p: Array in _pieces:
				(p[0] as Node3D).scale = Vector3.ONE * clampf((life - _t) / 1.2, 0.001, 1.0)


## A torpedo in flight: a pulsing star with its trail, flying from `from` toward `aim` (a Callable giving the
## world point it seeks each frame, from where it is) at `speed` units a second, until `arrived` says it is there.
class Torpedo extends Node3D:
	var speed := 40.0
	var color := TORPEDO
	var done := false
	var t := 0.0
	var seek: Callable                # (where it is) -> Vector3: where it is going now
	var _star: MeshInstance3D
	var _hot: MeshInstance3D
	var _trail: Trail
	var _cage: MeshInstance3D

	func _init(c: Color, size: float, s: float, caged := false) -> void:
		color = c
		speed = s
		_star = TitleFx.glow(c, size * 3.0)
		add_child(_star)
		_hot = TitleFx.glow(c.lerp(Color.WHITE, 0.8), size)
		add_child(_hot)
		_trail = Trail.new(c, size * 0.5)
		_trail.length = clampf(14.0 / maxf(1.0, s), 0.18, 0.6)     # a short wake: a fast torpedo's is no beam
		_trail.top_level = true
		add_child(_trail)
		if caged:
			_cage = MeshInstance3D.new()
			var b := BoxMesh.new()
			b.size = Vector3.ONE * size * 0.9
			_cage.mesh = b
			var m := ShaderMaterial.new()
			m.shader = preload("res://shaders/edges.gdshader")
			m.set_shader_parameter("tint", c)
			m.set_shader_parameter("level", 1.6)
			_cage.material_override = m
			add_child(_cage)

	## Fly one frame; true once it is within `reach` of where it seeks.
	func fly(delta: float, reach: float) -> bool:
		t += delta
		var to: Vector3 = seek.call(global_position)
		var d := to - global_position
		var step := speed * delta
		var arrived := d.length() <= maxf(reach, step)
		if arrived:
			global_position = to
		else:
			global_position += d.normalized() * step
		var pulse := 0.8 + 0.2 * sin(t * 30.0)
		TitleFx.shine(_star, color, 2.2 * pulse)
		TitleFx.shine(_hot, Color.WHITE, 3.0)
		_trail.add(global_position, t)
		if _cage != null:
			_cage.rotate(Vector3(0.3, 1.0, 0.2).normalized(), delta * 2.5)
		return arrived
