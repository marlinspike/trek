class_name KlingonFight
extends Node3D
## A Klingon battle cruiser meets her on the title screen (title/showpiece.gd), as on the Pygame menu
## (ui/showpiece.py Encounter): it decloaks off her beam, its cloak falling in a shimmering ripple from bow to stern.
## She raises her shields at once; it fires disruptors and two torpedoes, her shields soak up the disruptors and
## one torpedo and the other streaks past astern. She answers with phasers, which its shields stop, then a torpedo
## salvo that batters the shields down and breaks it apart.
##
## An ambush runs longer, as a film's would: after her phasers it comes about and fires every gun at once, her
## shields flaring under it; she holds a phaser on its shields until they fail and the beam reaches its hull,
## setting fires; then her torpedoes, the last into its hull, and fires break out inside before it goes up.
##
## A strike is the same fight without the cloak: she drops out of warp on top of a Klingon that is waiting for her,
## and once it is destroyed she goes to warp again (Showpiece.strike_over). Times are seconds from the start.

const DECLOAK := 1.6              # seconds for the cloak to fall
const RADII := Vector3(5.6, 2.4, 7.0)     # its shield bubble, units
# the fight, in seconds: [her shields up, its disruptors, its torpedoes, her phasers, her torpedoes], and in an
# ambush [its second volley, her held phaser]
const AMBUSH := [0.9, 2.0, 2.7, 4.6, 9.4, 6.0, 7.3]
const HELD := 1.7                 # seconds she holds the phaser that wears its shields down
const WEARS := 0.8                # seconds into it that its shields fail
const FIRES := [0.35, 0.7, 1.0]   # seconds after her last torpedo strikes: fires inside it, then it goes up
const STRIKE := [1.3, 1.9, 2.6, 3.7, 4.5]
const DISRUPTOR_TIME := 0.6
# hull units (x right, y forward, height): its disruptors at the wing tips and the nose, the launcher at the nose
const GUNS := [Vector3(-27.5, -4.0, 4.0), Vector3(27.5, -4.0, 4.0), Vector3(0.0, 36.0, 8.0)]
const LAUNCHER := Vector3(0.0, 37.6, 7.8)

var sp: Showpiece
var t := 0.0
var alive := true
var strike := false
var model: StarshipModel
var bubble: TitleFx.Shield

var _rng := RandomNumberGenerator.new()
var _times: Array
var _done_at := 1e9
var _boom_at := -1.0
var _fired := {}
var _beams: Array = []            # its disruptors: [Beam, start, gun]
var _torps: Array = []            # its torpedoes: [Torpedo, wide]
var _flares: Array = []           # [when, callable] blows that land a moment after a beam starts
var _at := Vector3.ZERO
var _down := -1.0                 # when its shields failed (an ambush), or never


func _init(showpiece: Showpiece, at: Vector3, seed: int, is_strike: bool) -> void:
	sp = showpiece
	_at = at
	strike = is_strike
	_rng.seed = seed
	_times = STRIKE if strike else AMBUSH


func _ready() -> void:
	global_position = _at
	model = StarshipModel.new(StarshipModel.KLINGON)
	model.cloak = 0.0 if strike else 1.0
	add_child(model)
	bubble = TitleFx.Shield.new(RADII, TitleFx.DISRUPTOR.lerp(TitleFx.SHIELD, 0.55))
	model.add_child(bubble)
	_face(1.0)
	if not strike:
		sp.play("cloak", global_position, 0.35)


func done() -> bool:
	return not alive and t > _done_at


## Turn to face her (as far as `k` of the way), showing her its back three-quarters as the camera sees it.
func _face(k: float) -> void:
	var her := sp.her_position()
	var d := her - global_position
	if d.length() < 0.1:
		return
	var to_cam := (sp.camera.global_position - global_position).normalized()
	var up := (to_cam * 0.55 + sp.camera.global_transform.basis.y).normalized()
	var want := Basis.looking_at(d.normalized(), up)
	model.basis = model.basis.slerp(want, k).orthonormalized()


func hull(h: Vector3) -> Vector3:
	return model.global_transform * Vector3(h.x * 0.15, (h.z - 5.0) * 0.15, -(h.y - 5.0) * 0.15)


func _once(key: String, at: float) -> bool:
	if _fired.has(key) or t < at:
		return false
	_fired[key] = true
	return true


func step(dt: float) -> void:
	t += dt
	if alive:
		_face(minf(1.0, dt * 1.5))
		if not strike:
			model.cloak = clampf(1.0 - t / DECLOAK, 0.0, 1.0)
	var her_shield := sp.shield
	her_shield.up = clampf((t - float(_times[0])) / 0.3, 0.0, 1.0) if alive or t < _done_at - 2.0 else maxf(0.0, her_shield.up - dt)
	if _once("shields", float(_times[0])):
		sp.play("shield", sp.her_position(), 0.25)
	bubble.fail = 1.0 if _down >= 0.0 and t - _down < 0.45 and alive else 0.0     # flickering as it gives way
	if alive:
		_its_fire()
		_her_fire()
	_run_beams()
	_run_torps(dt)
	var keep: Array = []
	for f: Array in _flares:
		if t >= float(f[0]):
			(f[1] as Callable).call()
		else:
			keep.append(f)
	_flares = keep
	if alive and _boom_at > 0.0 and t >= _boom_at:
		_break_up()


func _its_fire() -> void:
	if _once("disruptors", float(_times[1])):
		for n in 2:
			var b := TitleFx.Beam.new(TitleFx.DISRUPTOR, 0.5, 0.5)
			sp.add_child(b)
			var gun: Vector3 = GUNS[n] if _rng.randf() < 0.6 else GUNS[2]
			_beams.append([b, t + 0.35 * n, gun])
			_flares.append([t + 0.35 * n + 0.05, func() -> void:
				sp.shield.hit(sp.shield.surface_toward(hull(gun)), 0.0, 0.7)])
		sp.play("phaser", global_position, 0.35)
	if _once("torpedoes", float(_times[2])):
		var speed := maxf(30.0, (global_position - sp.camera.global_position).length() * 0.8)
		for n in 2:
			var wide := n == 1
			var tp := TitleFx.Torpedo.new(TitleFx.KLINGON_TORPEDO, maxf(0.9, speed * 0.022), speed)
			sp.add_child(tp)
			tp.global_position = hull(LAUNCHER)
			tp.visible = false
			if wide:                     # aimed just astern of her, so it streaks past behind her
				var her := sp.her_position()
				var past := her + sp.ship.global_transform.basis.z * 11.0      # basis z points aft
				var aside := (past - tp.global_position).normalized()
				var aim := past + aside * 400.0
				tp.seek = func(_p: Vector3) -> Vector3: return aim
			else:
				tp.seek = func(p: Vector3) -> Vector3: return sp.shield.surface_toward(p)
			_torps.append([tp, wide, t + 0.3 * n])
		sp.play("launch", global_position, 0.4)
	if _times.size() > 5 and _once("volley", float(_times[5])):     # it comes about and fires every gun
		for n in 3:
			var b := TitleFx.Beam.new(TitleFx.DISRUPTOR, 0.6, 0.55)
			sp.add_child(b)
			var gun: Vector3 = GUNS[n]
			_beams.append([b, t + 0.22 * n, gun])
			_flares.append([t + 0.22 * n + 0.05, func() -> void:
				sp.shield.hit(sp.shield.surface_toward(hull(gun)), 0.0, 0.8)
				sp.play("shield", sp.her_position(), 0.3)])
		sp.play("phaser", global_position, 0.45)


func _her_fire() -> void:
	if _once("phasers", float(_times[3])):
		var rel := sp.ship.global_transform.basis.inverse() * (global_position - sp.her_position())
		var ranked := Showpiece.EMITTERS.duplicate()
		ranked.sort_custom(func(a: Vector3, b: Vector3) -> bool:
			return a.x * rel.x - a.y * rel.z > b.x * rel.x - b.y * rel.z)
		for n in 2:
			var em: Vector3 = ranked[n]
			sp.phaser(em, func() -> Vector3: return bubble.surface_toward(sp.hull_point(em)), 0.14 * n, Showpiece.BEAM_TIME)
			_flares.append([t + 0.14 * n + 0.04, func() -> void:
				bubble.hit(bubble.surface_toward(sp.hull_point(em)), 0.0, Showpiece.BEAM_TIME + 0.3)
				sp.play("shield", global_position, 0.3)])
		sp.play("phaser", sp.her_position(), 0.4)
	if _times.size() > 6 and _once("held", float(_times[6])):       # held on its shields until they fail
		var em: Vector3 = _nearest_emitter()
		var spot := Vector3(_rng.randf_range(-12.0, 12.0), _rng.randf_range(-6.0, 10.0), 6.0)
		sp.phaser(em, func() -> Vector3:
			return hull(spot) if _down >= 0.0 else bubble.surface_toward(sp.hull_point(em)), 0.0, HELD)
		for k in 4:                                # the flare grows as the shield gives
			_flares.append([t + 0.05 + k * WEARS / 4.0, func() -> void:
				bubble.hit(bubble.surface_toward(sp.hull_point(em)), 0.0, 0.5)])
		_flares.append([t + WEARS, func() -> void:
			_down = t
			sp.play("collapse", global_position, 0.45)])
		for k in 2:                                # the beam reaches its hull: fires where it lands
			_flares.append([t + WEARS + 0.25 + k * 0.4, func() -> void:
				if alive:
					var spark := TitleFx.Blast.new(1.2, TitleFx.FIRE, false, _rng.randi())
					sp.add_child(spark)
					spark.global_position = hull(spot)
					sp.play("blast", hull(spot), 0.35)])
		sp.play("phaser", sp.her_position(), 0.45)
	if _once("salvo", float(_times[4])):
		for n in 3:
			var last := n == 2
			var target := func(p: Vector3) -> Vector3:
				return hull(Vector3(0.0, 6.0, 6.0)) if last or _down >= 0.0 else bubble.surface_toward(p)
			var hit := func(at: Vector3) -> void:
				if not alive:
					return
				if last:
					var spark := TitleFx.Blast.new(1.6, TitleFx.FIRE, false, _rng.randi())
					sp.add_child(spark)
					spark.global_position = at
					bubble.hit(at, 0.0, 0.5)
					sp.play("blast", at, 0.5)
					if _down < 0.0:
						_boom_at = t + 0.35
						return
					for k in FIRES.size() - 1:     # fires break out inside it, then it goes up
						var inside := Vector3(_rng.randf_range(-20.0, 20.0), _rng.randf_range(-8.0, 30.0), 5.0)
						_flares.append([t + float(FIRES[k]), func() -> void:
							if alive:
								var b := TitleFx.Blast.new(1.8, TitleFx.FIRE, false, _rng.randi())
								sp.add_child(b)
								b.global_position = hull(inside)
								sp.play("blast", hull(inside), 0.4)])
					_boom_at = t + float(FIRES[-1])
				elif _down >= 0.0:                 # its shields are gone: each one strikes home
					var b := TitleFx.Blast.new(1.4, TitleFx.FIRE, false, _rng.randi())
					sp.add_child(b)
					b.global_position = at
					sp.play("blast", at, 0.4)
				else:
					bubble.hit(at, 1.0, 0.9)
					sp.play("shield", at, 0.4)
			sp.torpedo(Showpiece.LAUNCH[n % 2], 0.22 * n, Vector3.FORWARD, target, TitleFx.TORPEDO, hit)
		sp.play("launch", sp.her_position(), 0.45)


## Her phaser emitter that bears best on it.
func _nearest_emitter() -> Vector3:
	var rel := sp.ship.global_transform.basis.inverse() * (global_position - sp.her_position())
	var best: Vector3 = Showpiece.EMITTERS[0]
	for e: Vector3 in Showpiece.EMITTERS:
		if e.x * rel.x - e.y * rel.z > best.x * rel.x - best.y * rel.z:
			best = e
	return best


func _run_beams() -> void:
	var keep: Array = []
	for b: Array in _beams:
		var beam: TitleFx.Beam = b[0]
		var age := t - float(b[1])
		if age >= DISRUPTOR_TIME or not alive:
			beam.queue_free()
			continue
		keep.append(b)
		if age < 0.0:
			beam.visible = false
			continue
		var from := hull(b[2])
		var k := 1.0 - age / DISRUPTOR_TIME
		var dist := (from - sp.camera.global_position).length()
		(beam.material_override as ShaderMaterial).set_shader_parameter("width", maxf(0.25, dist * 0.0075))
		beam.aim(from, sp.shield.surface_toward(from), 1.6 * k * clampf(age / 0.05, 0.0, 1.0))
	_beams = keep


func _run_torps(dt: float) -> void:
	var keep: Array = []
	for r: Array in _torps:
		var tp: TitleFx.Torpedo = r[0]
		if t < float(r[2]):
			keep.append(r)
			continue
		if not tp.visible:
			tp.visible = true
			tp.global_position = hull(LAUNCHER)
		var arrived := tp.fly(dt, 0.0)
		if arrived and not bool(r[1]) and sp.ship.visible:
			sp.shield.hit(tp.global_position, 1.0, 0.9)
			sp.play("shield", tp.global_position, 0.4)
		if arrived or tp.t > Showpiece.TORP_LIFE:
			tp.queue_free()
			continue
		keep.append(r)
	_torps = keep


func _break_up() -> void:
	alive = false
	_done_at = t + 5.0
	var at := model.global_transform
	model.visible = false
	var make := func() -> Node3D:
		var m := StarshipModel.new(StarshipModel.KLINGON)
		m.set_meta("cut", m.cut)
		return m
	var pieces := TitleFx.Breakup.new(make, at, Vector3.ZERO, 11.0, _rng.randi())
	sp.add_child(pieces)
	var blast := TitleFx.Blast.new(5.0, TitleFx.FIRE, true, _rng.randi())
	sp.add_child(blast)
	blast.global_position = at.origin
	sp.play("breakup", at.origin, 0.7)
	if strike:
		sp.strike_over()
