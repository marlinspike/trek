class_name Effects
extends Node2D
## What happens in the battle, drawn on the map: phaser beams, shield hits, blows to the hull, torpedo bursts,
## ships breaking up. It reads each tick's events from the news and draws them in light (added, never painted
## over), sized and dimmed by the Director's calm rules: one big moment at a time, quieter at the map's edges,
## nothing brighter than the glow cap, and everything fading fast once the battle pauses.
##
## Positions come from the map each frame (`where`, a ship's screen point) so a hit stays on the ship it struck.

const SHIELD_FACINGS := [0.0, 60.0, 300.0, 120.0, 240.0, 180.0]   # each shield sector's bearing off the bow
const SHIELD_LIFE := 0.7
const RIPPLE_LIFE := 1.2
const COLLAPSE_LIFE := 1.1
const HULL_LIFE := 0.45
const BLAST_LIFE := 0.9
const BREAKUP_LIFE := 2.4
const FIZZLE := Color8(150, 150, 150)   # a round shot down before it could go off properly
const JOLT_FROM := 8.0          # hull damage in one blow that jolts the map, our ship only (tactical.JOLT_FROM)
const JOLT_MAX := 6.0           # pixels
const JOLT_DECAY := 9.0

var view: View
var director: Director
var where: Callable            # (ship id) -> Variant: her screen point now, or null
var length_px: Callable        # (ship id) -> float: how long she is drawn, pixels
var heading: Callable          # (ship id) -> float: her course, degrees
var pose: Callable             # (ship id) -> Variant: Vector3 (x, y, course) where she is drawn now, or null
var mount: Callable            # (ship id, bank) -> Variant: Vector2 (along, to starboard) of the bank on her hull
var is_ours: Callable          # (ship id) -> bool
var weapon: Callable           # (ship id) -> [Color, style]: her race's phasers, as we can see her (map.weapon)
var now := 0.0                 # the screen clock, seconds

var _live: Array[Dictionary] = []
var _shader_shield: Shader = preload("res://shaders/shield.gdshader")
var _soft: Texture2D = Art.soft(128, 0.25)
var _spark: Texture2D = Art.soft(32, 0.05)
var _blank: Texture2D
var _rng := RandomNumberGenerator.new()
var _landing := {}             # [shooter, ship hit] -> seconds until this tick's shot lands, for the vents
var player := -1               # our ship: a heavy blow on her jolts the map
var jolt_on := true            # Settings: the map jolts when our ship takes a heavy blow (tactical.jolt)
var shake := 0.0               # pixels the map is jolting by right now
var _jolts: Array = []         # [seconds until the blow lands, pixels]


func _ready() -> void:
	var m := CanvasItemMaterial.new()
	m.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	material = m
	var img := Image.create(8, 8, false, Image.FORMAT_RGBA8)
	img.fill(Color.WHITE)
	_blank = ImageTexture.create_from_image(img)
	_warm_up()


## Draw the shield shader once, a pixel wide and all but invisible, so the GPU builds it now and not at the first
## shield hit (a first-use build can hold a frame for most of a second on some drivers).
func _warm_up() -> void:
	var sprite := Sprite2D.new()
	sprite.texture = _blank
	sprite.scale = Vector2(0.125, 0.125)
	sprite.position = Vector2(1, 1)
	sprite.modulate = Color(1, 1, 1, 0.004)
	var mat := ShaderMaterial.new()
	mat.shader = _shader_shield
	sprite.material = mat
	add_child(sprite)
	get_tree().create_timer(0.5).timeout.connect(sprite.queue_free)


## How many effects are playing (the pressure test and the settle check read it).
func count() -> int:
	return _live.size()


## Blows land as their shots get there; the map's jolt dies away (tactical.update).
func settle_jolt(delta: float) -> void:
	shake *= exp(-JOLT_DECAY * delta)
	for j: Array in _jolts:
		j[0] = float(j[0]) - delta
		if float(j[0]) <= 0.0:
			shake = maxf(shake, float(j[1]))
	_jolts = _jolts.filter(func(j: Array) -> bool: return float(j[0]) > 0.0)


## How far the map is thrown this frame, in pixels (tactical.draw: the picture jumps, then settles).
func jolt() -> Vector2:
	if not jolt_on or shake <= 0.3:
		return Vector2.ZERO
	return Vector2(_rng.randf_range(-1.0, 1.0), _rng.randf_range(-1.0, 1.0)) * shake


## Take one tick's events (a `Ticked` news item's list).
func take(events: Array) -> void:
	var shielded := {}      # ship id -> this tick's shield hit, to tell a torpedo bursting on a shield
	var through := {}       # [shooter, ship hit] -> did this tick's blow get through her shield to the hull?
	_landing = {}
	for e: Dictionary in events:
		var attacker: Variant = e.get("attacker")
		if e.get("kind") == "ShieldHit":
			shielded[int(e["ship_id"])] = e
			if attacker != null:
				var key := [int(attacker), int(e["ship_id"])]
				through[key] = bool(through.get(key, false)) or float(e.get("penetrated", 0.0)) > 0.5 \
					or bool(e.get("collapsed", false))
		elif e.get("kind") == "HullHit" and attacker != null and float(e.get("amount", 0.0)) > 0.0:
			through[[int(attacker), int(e["ship_id"])]] = true
	for e: Dictionary in events:            # shots first: the blows they land are reported before the shot itself
		if e.get("kind") == "PhaserFired":
			_beam(e, through)
	for e: Dictionary in events:            # a heavy blow on our ship jolts the map as it lands (tactical.ingest)
		if int(e.get("ship_id", -2)) != player:
			continue
		var by: Variant = e.get("attacker")
		var wait := float(_landing.get([int(by), player], 0.0)) if by != null else 0.0
		if e.get("kind") == "ShieldHit" and bool(e.get("collapsed", false)):
			_jolts.append([wait, 2.5])
		elif e.get("kind") == "HullHit" and float(e.get("amount", 0.0)) >= JOLT_FROM:
			_jolts.append([wait, minf(JOLT_MAX, 2.0 + float(e["amount"]) / 8.0)])
	for e: Dictionary in events:
		match str(e.get("kind", "")):
			"ShieldHit":
				if bool(e.get("collapsed", false)):
					_shield(e, "collapse")
				elif float(e.get("absorbed", 0.0)) > 0.0:
					_shield(e, "patch")
			"HullHit":
				if float(e.get("amount", 0.0)) > 0.0:
					_hull(e)
					_vent(e)
			"Detonation":
				_detonation(e, shielded)
			"OrdnanceDestroyed":
				_fizzle(Vector2(e["x"], e["y"]), 90.0)
			"TorpedoLaunched":
				_launch(e)


func _process(delta: float) -> void:
	now += delta
	settle_jolt(delta)
	var hurry := 1.0 + 4.0 * (1.0 - director.calm)     # paused or typing: whatever is playing ends within half a second
	var full_big := 0
	for i in range(_live.size() - 1, -1, -1):
		var fx: Dictionary = _live[i]
		fx["age"] = float(fx["age"]) + delta * hurry
		if fx["kind"] == "spark" or fx["kind"] == "vent":
			if float(fx["age"]) > 0.0:
				fx["off"] = (fx["off"] as Vector2) + (fx["v"] as Vector2) * delta * hurry
				if fx["kind"] == "spark":
					fx["v"] = (fx["v"] as Vector2) * pow(0.96, delta * 60.0)
		if fx["kind"] == "beam" and pose.is_valid():
			Beams.follow(fx["shot"], pose)
		if fx["kind"] == "beam" and not bool(fx["shot"]["landed"]) and float(fx["age"]) >= float(Beams.timeline(fx["shot"])[1]):
			fx["shot"]["landed"] = true
			_splash(fx)
		if fx["age"] >= fx["life"]:
			if fx.has("node"):
				(fx["node"] as Node).queue_free()
			_live.remove_at(i)
		elif bool(fx.get("big", false)) and float(fx["scale"]) >= 0.99:
			full_big += 1
	director.count_big(full_big)
	_place_shields()
	queue_redraw()


func _draw() -> void:
	for fx: Dictionary in _live:
		var t: float = float(fx["age"]) / float(fx["life"])
		if t < 0.0:
			continue                      # waiting for the blow that sets it off to land
		match str(fx["kind"]):
			"beam":
				Beams.draw(self, fx["shot"], float(fx["age"]), view, where, length_px, _soft, now, float(fx["scale"]))
			"spark":
				_draw_spark(fx, t)
			"ring":
				_draw_ring(fx, t)
			"pop":
				_draw_pop(fx, t)
			"vent":
				_draw_vent(fx, t)
			"flash":
				_draw_flash(fx, t)
			"breakup":
				_draw_breakup(fx, t)


## The light of shots landing, banks firing and ships going up, right now (effects.lights on the Pygame screen):
## [screen point, reach px, colour, strength 0..1]. The map lights the hulls round each (map._light_on).
func lights() -> Array:
	var out := []
	for fx: Dictionary in _live:
		var t: float = float(fx["age"]) / float(fx["life"])
		if t < 0.0:
			continue
		match str(fx["kind"]):
			"beam":
				out.append_array(Beams.lights(fx["shot"], float(fx["age"]), view, where, length_px))
			"flash":
				var at: Variant = _point(fx)
				if at != null:
					out.append([at, float(fx["px"]) * 5.0, fx["colour"], 0.7 * (1.0 - t)])
			"breakup":
				out.append([_screen(fx["at"]), 20.0 + float(fx["px"]) * 3.0, Color(1.0, 0.75, 0.5), 0.8 * pow(1.0 - t, 1.5)])
	return out.filter(func(lt: Array) -> bool: return float(lt[3]) > 0.02)


# ------------------------------------------------------------------ making them

func _add(kind: String, life: float, scale: float, extra: Dictionary) -> Dictionary:
	var fx := {"kind": kind, "age": 0.0, "life": life, "scale": scale}
	fx.merge(extra)
	_live.append(fx)
	return fx


func _screen(world: Vector2) -> Vector2:
	return view.to_screen(world.x, world.y)


func _beam(e: Dictionary, through: Dictionary) -> void:
	var sid := int(e["ship_id"])
	var from: Variant = where.call(sid)
	if from == null:
		return
	var origin := _screen(Vector2(e["origin"][0], e["origin"][1]))
	var end := _screen(Vector2(e["end"][0], e["end"][1]))
	var scale := director.moment(origin.lerp(end, 0.5), view.rect, false, now)
	if scale <= 0.0:
		return
	var hits: Array = e.get("hits", [])
	var to := int(hits[0]) if hits.size() > 0 and where.call(int(hits[0])) != null else -1
	var look: Array = weapon.call(sid) if weapon.is_valid() else [Look.PHASER, "beam"]
	var strip := float(length_px.call(sid)) / maxf(view.zoom, 1e-6) * 0.3
	var shot := Beams.make(e, look[0], str(look[1]), strip, to, not bool(through.get([sid, to], false)),
		_rng.randi_range(0, 65535))
	_ride(shot, e, sid, to)
	_add("beam", float(Beams.timeline(shot)[3]), scale, {"shot": shot})
	for hit: Variant in hits:
		var key := [sid, int(hit)]
		_landing[key] = maxf(float(_landing.get(key, 0.0)), float(Beams.timeline(shot)[1]))


## Anchor the shot's ends on the ships (effects._shot): the firing end on the bank's place on her hull (the
## shot's origin was taken before she moved this tick), the other where it lands on her target, or on the
## shooter herself for a shot into empty space, so it turns with her.
func _ride(shot: Dictionary, e: Dictionary, sid: int, to: int) -> void:
	if not pose.is_valid():
		return
	var p: Variant = pose.call(sid)
	if p is Vector3:
		var m: Variant = mount.call(sid, int(e.get("bank", -1))) if mount.is_valid() else null
		shot["shooter"] = Beams.anchor(sid, (m as Vector2).x, (m as Vector2).y, (p as Vector3).z) if m is Vector2 \
			else Beams.anchor_of(sid, p, float(e["origin"][0]), float(e["origin"][1]))
	var q: Variant = pose.call(to) if to >= 0 else null
	if q is Vector3:
		shot["struck"] = Beams.anchor_of(to, q, float(e["end"][0]), float(e["end"][1]))
	elif to < 0 and p is Vector3:
		shot["struck"] = Beams.anchor_of(sid, p, float(e["end"][0]), float(e["end"][1]))


## A beam landing: sparks thrown off the shield where it stopped, or off the hull it reached (effects._splash).
func _splash(fx: Dictionary) -> void:
	var b: Dictionary = fx["shot"]
	var to := int(b["to"])
	if to < 0 or bool(b["defensive"]):
		return
	var at: Variant = where.call(to)
	if at == null:
		return
	var px := maxf(float(length_px.call(to)), Beams.MIN_HULL_PX)
	var from := view.to_screen(float(b["x0"]), float(b["y0"]))
	var out := (from - (at as Vector2)).normalized()
	var off := out * px * (0.62 if bool(b["on_shield"]) else 0.19)
	var c: Color = (b["colour"] as Color).lerp(Color.WHITE, 0.5) if bool(b["on_shield"]) else Color8(255, 214, 140)
	for i in int(4 + 6 * minf(1.0, Beams.weight(b))):
		var v := out.rotated(_rng.randf_range(-1.2, 1.2)) * px * _rng.randf_range(0.3, 1.0)
		_add("spark", _rng.randf_range(0.2, 0.5), float(fx["scale"]), {"ship": to, "off": off, "v": v, "colour": c})


## A round shot down: a small dull ring, a grey star of debris and a few grey sparks, no fireball (effects._fizzle).
func _fizzle(p: Vector2, radius: float) -> void:
	var s := _screen(p)
	var scale := director.moment(s, view.rect, false, now)
	if scale <= 0.0:
		return
	_add("ring", 0.4, scale, {"at": p, "radius": radius, "colour": FIZZLE})
	_add("pop", 0.7, scale, {"at": p, "spin": _rng.randf_range(0.0, PI / 4.0)})
	for i in 6:
		var v := Vector2.from_angle(_rng.randf() * TAU) * _rng.randf_range(60.0, 220.0) * view.zoom
		_add("spark", _rng.randf_range(0.3, 0.7), scale, {"at": p, "off": Vector2.ZERO, "v": v, "colour": FIZZLE})


## A tube's flash as a round leaves: the round's own light (effects.ingest, TorpedoLaunched).
func _launch(e: Dictionary) -> void:
	var sid := int(e["ship_id"])
	var at: Variant = where.call(sid)
	if at == null:
		return
	var scale := director.moment(at, view.rect, false, now)
	if scale <= 0.0:
		return
	var look: Array = weapon.call(sid) if weapon.is_valid() else [Look.PHASER, "beam", Look.TORPEDO]
	_add("flash", 0.3, scale, {"ship": sid, "off": Vector2.ZERO, "px": 14.0, "colour": (look[2] as Color).lerp(Color.WHITE, 0.4)})


## A system hit inside her: a small blast where that system sits in her hull (`off`, pixels from her centre; null:
## somewhere on it), a moment after the blow; a system wrecked outright throws sparks as well (effects._secondary).
func secondary(sid: int, off: Variant, destroyed: bool) -> void:
	var at: Variant = where.call(sid)
	if at == null:
		return
	var scale := director.moment(at, view.rect, false, now)
	if scale <= 0.0:
		return
	var px := maxf(float(length_px.call(sid)), Beams.MIN_HULL_PX)
	var spot: Vector2 = off if off != null else Vector2.from_angle(_rng.randf() * TAU) * px * _rng.randf_range(0.05, 0.3)
	var delay := _rng.randf_range(0.2, 0.45)
	var fx := _add("flash", 0.4 if destroyed else 0.3, scale, {"ship": sid, "off": spot, "px": 16.0 if destroyed else 10.0,
		"colour": Color8(255, 200, 120)})
	fx["age"] = -delay
	if destroyed and off != null:
		for i in 7:
			var v := Vector2.from_angle(_rng.randf() * TAU) * px * _rng.randf_range(0.2, 0.6)
			var spark := _add("spark", _rng.randf_range(0.35, 0.8), scale, {"ship": sid, "off": spot, "v": v,
				"colour": Color8(255, 196, 120)})
			spark["age"] = -delay


## A breach: gas and fire vent from the side the blow came from, more the harder it hit (effects._vent).
func _vent(e: Dictionary) -> void:
	var sid := int(e["ship_id"])
	var at: Variant = where.call(sid)
	if at == null:
		return
	var scale := director.moment(at, view.rect, false, now)
	if scale <= 0.0:
		return
	var px := maxf(float(length_px.call(sid)), Beams.MIN_HULL_PX)
	var attacker: Variant = e.get("attacker")
	var dir := Vector2.from_angle(_rng.randf() * TAU)
	var delay := 0.0
	if attacker != null:
		var them: Variant = where.call(int(attacker))
		if them != null and (them as Vector2) != (at as Vector2):
			dir = ((them as Vector2) - (at as Vector2)).normalized()
		delay = float(_landing.get([int(attacker), sid], 0.0))
	for i in int(3 + minf(7.0, float(e.get("amount", 0.0)) / 6.0)):
		var v := dir.rotated(_rng.randf_range(-0.6, 0.6)) * px * _rng.randf_range(0.25, 0.7)
		var fx := _add("vent", _rng.randf_range(0.9, 1.8), scale, {"ship": sid, "off": dir * px * 0.2, "v": v,
			"size": _rng.randf_range(2.0, 4.0)})
		fx["age"] = -(delay + _rng.randf_range(0.0, 0.25))      # it waits for the blow to land


func _shield(e: Dictionary, how: String) -> void:
	var sid := int(e["ship_id"])
	var at: Variant = where.call(sid)
	if at == null:
		return
	var big := how == "collapse"
	var scale := director.moment(at, view.rect, big, now, COLLAPSE_LIFE)
	if scale <= 0.0:
		return
	var life := COLLAPSE_LIFE if big else (RIPPLE_LIFE if how == "ripple" else SHIELD_LIFE)
	var sprite := Sprite2D.new()
	sprite.texture = _blank
	var mat := ShaderMaterial.new()
	mat.shader = _shader_shield
	var facing: float = SHIELD_FACINGS[int(e.get("sector", 0)) % 6]
	mat.set_shader_parameter("hit_angle", deg_to_rad(float(heading.call(sid)) + facing))
	mat.set_shader_parameter("strength", clampf(float(e.get("strength", 100.0)) / 100.0, 0.0, 1.0))
	mat.set_shader_parameter("collapsed", 1.0 if big else 0.0)
	mat.set_shader_parameter("spread", 1.0 if how == "ripple" else 0.0)
	mat.set_shader_parameter("tint", Look.SHIELD)
	var power := director.capped(Color(1.3, 1.3, 1.3, 1.0) * scale).r
	mat.set_shader_parameter("power", power)
	sprite.material = mat
	add_child(sprite)
	_add("shield", life, scale, {"ship": sid, "node": sprite, "mat": mat, "big": big, "sector": facing})


func _hull(e: Dictionary) -> void:
	var sid := int(e["ship_id"])
	var at: Variant = where.call(sid)
	if at == null:
		return
	var scale := director.moment(at, view.rect, false, now)
	if scale <= 0.0:
		return
	var px: float = length_px.call(sid)
	var off := Vector2.ZERO
	var attacker: Variant = e.get("attacker")
	if attacker != null:
		var from: Variant = where.call(int(attacker))
		if from != null:
			off = ((from as Vector2) - (at as Vector2)).normalized() * px * 0.3
	var amount := clampf(float(e.get("amount", 5.0)) / 30.0, 0.2, 1.0)
	_add("flash", HULL_LIFE, scale, {"ship": sid, "off": off, "px": 10.0 + 22.0 * amount,
		"colour": Color(1.5, 0.95, 0.55)})


func _detonation(e: Dictionary, shielded: Dictionary) -> void:
	var p := Vector2(e["x"], e["y"])
	var s := _screen(p)
	var source := str(e.get("source", "torpedo"))
	if str(e.get("cause", "")) == "intercepted":
		var dull := director.moment(s, view.rect, false, now)
		if dull > 0.0:                      # set off by a beam: a faint grey ring, no flash
			_add("ring", 0.5, dull, {"at": p, "radius": float(e.get("radius", 150.0)), "colour": Look.dim(FIZZLE, 0.6)})
		return
	if source == "ship" or source == "destruct":
		var scale := director.moment(s, view.rect, true, now, BREAKUP_LIFE)
		if scale > 0.0:
			var px := clampf(float(e.get("radius", 500.0)) * view.zoom * 0.6, 30.0, 220.0)
			_add("breakup", BREAKUP_LIFE, scale, {"at": p, "px": px, "big": true, "seed": int(e.get("tick", 0))})
		return
	# A torpedo bursting on a ship's shield is a flash and a ripple round the bubble, not a fireball.
	for sid: int in shielded:
		var ship_at: Variant = where.call(sid)
		if ship_at != null and (ship_at as Vector2).distance_to(s) < maxf(float(length_px.call(sid)) * 1.4, 40.0):
			var hit: Dictionary = shielded[sid]
			if not bool(hit.get("collapsed", false)):
				_shield(hit, "ripple")
			_small_flash(p, Color(1.2, 1.3, 1.5), 16.0, 0.25)
			return
	var heavy := float(e.get("yield_", 10.0)) >= Director.BIG_YIELD
	var scale := director.moment(s, view.rect, heavy, now, BLAST_LIFE)
	if scale <= 0.0:
		return
	var px := clampf(float(e.get("radius", 300.0)) * view.zoom * 0.5, 12.0, 90.0)
	_add("flash", BLAST_LIFE, scale, {"at": p, "px": px, "colour": Color(1.5, 1.1, 0.75), "ring": true,
		"big": heavy})


func _small_flash(p: Vector2, c: Color, px: float, life: float) -> void:
	var s := _screen(p)
	var scale := director.moment(s, view.rect, false, now)
	if scale > 0.0:
		_add("flash", life, scale, {"at": p, "px": px, "colour": Color(c.r, c.g, c.b) * 1.2})


# ------------------------------------------------------------------ drawing them

func _point(fx: Dictionary) -> Variant:
	if fx.has("ship"):
		var at: Variant = where.call(int(fx["ship"]))
		return null if at == null else (at as Vector2) + (fx.get("off", Vector2.ZERO) as Vector2)
	return _screen(fx["at"])


func _place_shields() -> void:
	for fx: Dictionary in _live:
		if fx["kind"] != "shield":
			continue
		var sprite: Sprite2D = fx["node"]
		var at: Variant = where.call(int(fx["ship"]))
		sprite.visible = at != null
		if at == null:
			continue
		var t: float = float(fx["age"]) / float(fx["life"])
		var px: float = float(length_px.call(int(fx["ship"]))) * 1.25
		sprite.position = at
		sprite.scale = Vector2.ONE * px / 8.0
		var mat: ShaderMaterial = fx["mat"]
		mat.set_shader_parameter("life", 1.0 - t)
		mat.set_shader_parameter("hit_angle", deg_to_rad(float(heading.call(int(fx["ship"]))) + float(fx["sector"])))


## A dull ring spreading from a round shot down, fading as it goes (effects.draw: rings).
func _draw_ring(fx: Dictionary, t: float) -> void:
	var p := _screen(fx["at"])
	var rad := maxf(3.0, float(fx["radius"]) * view.zoom * (0.35 + 0.65 * sqrt(t)))
	var c: Color = fx["colour"]
	draw_arc(p, rad, 0.0, TAU, 48, Color(c.r, c.g, c.b, (1.0 - t) * float(fx["scale"])), maxf(1.0, 3.0 * (1.0 - t)), true)


## A round shot down: a small grey star of debris, the same size on screen at any zoom (effects.Pop).
func _draw_pop(fx: Dictionary, t: float) -> void:
	var p := _screen(fx["at"])
	var c := Color(FIZZLE.r, FIZZLE.g, FIZZLE.b, (1.0 - t) * float(fx["scale"]))
	var r0 := 3.0 + 4.0 * t
	var r1 := 7.0 + 5.0 * t
	for k in 4:
		var a := float(fx["spin"]) + k * PI / 2.0
		draw_line(p + Vector2.from_angle(a) * r0, p + Vector2.from_angle(a) * r1, c, 2.0, true)


func _draw_spark(fx: Dictionary, t: float) -> void:
	if t < 0.0:
		return
	var at: Variant = _point(fx)
	if at == null:
		return
	var c: Color = fx["colour"]
	draw_circle(at, 2.0 if t < 0.5 else 1.0, Color(c.r, c.g, c.b, (1.0 - t) * float(fx["scale"])), true, -1.0, true)


## Fire, cooling to grey gas, spreading as it drifts out (effects.draw: vents).
func _draw_vent(fx: Dictionary, t: float) -> void:
	if t < 0.0:
		return
	var at: Variant = _point(fx)
	if at == null:
		return
	var c := Color8(255, 190, 120).lerp(Color8(150, 160, 175), minf(1.0, t * 2.5))
	var r := maxf(1.0, float(fx["size"]) * (1.0 + 2.5 * t))
	draw_circle(at, r, Color(c.r, c.g, c.b, 0.43 * pow(1.0 - t, 1.5) * float(fx["scale"])), true, -1.0, true)


func _draw_flash(fx: Dictionary, t: float) -> void:
	var at: Variant = _point(fx)
	if at == null:
		return
	var p: Vector2 = at
	var k: float = float(fx["scale"]) * pow(1.0 - t, 1.6)
	var r: float = float(fx["px"]) * (0.6 + 0.6 * t) * maxf(0.5, float(fx["scale"]))
	var c: Color = fx["colour"]
	draw_texture_rect(_soft, Rect2(p - Vector2(r, r), Vector2(r, r) * 2.0), false,
		director.capped(Color(c.r, c.g, c.b, k)))
	if bool(fx.get("ring", false)):
		var rr := r * (1.0 + 2.2 * t)
		draw_arc(p, rr, 0.0, TAU, 48, director.capped(Color(c.r, c.g * 0.85, c.b * 0.7, 0.45 * k)), 1.5, true)


func _draw_breakup(fx: Dictionary, t: float) -> void:
	var p := _screen(fx["at"])
	var px: float = float(fx["px"]) * maxf(0.4, float(fx["scale"]))
	var k: float = float(fx["scale"])
	var hot := pow(1.0 - clampf(t / 0.45, 0.0, 1.0), 1.4)
	var r := px * (0.5 + 0.7 * minf(1.0, t / 0.3))
	draw_texture_rect(_soft, Rect2(p - Vector2(r, r), Vector2(r, r) * 2.0), false,
		director.capped(Color(1.6, 1.2, 0.8, hot * k)))
	var rr := px * (0.4 + 2.4 * t)
	draw_arc(p, rr, 0.0, TAU, 64, director.capped(Color(1.0, 0.7, 0.45, 0.4 * (1.0 - t) * k)), 2.0, true)
	var rng := RandomNumberGenerator.new()
	rng.seed = int(fx["seed"]) * 7919 + 17
	for i in 28:                                          # embers drifting out and cooling
		var dir := Vector2.from_angle(rng.randf() * TAU)
		var speed := rng.randf_range(0.3, 1.0)
		var e := p + dir * px * (0.2 + 2.0 * speed * (1.0 - pow(1.0 - t, 2.0)))
		var cool := 1.0 - t
		var size := rng.randf_range(1.5, 3.5)
		draw_texture_rect(_spark, Rect2(e - Vector2(size, size), Vector2(size, size) * 2.0), false,
			director.capped(Color(1.4 * cool + 0.3, 0.8 * cool, 0.4 * cool, cool * k)))
