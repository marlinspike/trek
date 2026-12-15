class_name Effects
extends Node2D
## What happens in the battle, drawn on the map: phaser beams, shield hits, blows to the hull, torpedo bursts,
## ships breaking up. It reads each tick's events from the news and draws them in light (added, never painted
## over), sized and dimmed by the Director's calm rules: one big moment at a time, quieter at the map's edges,
## nothing brighter than the glow cap, and everything fading fast once the battle pauses.
##
## Positions come from the map each frame (`where`, a ship's screen point) so a hit stays on the ship it struck.

const SHIELD_FACINGS := [0.0, 60.0, 300.0, 120.0, 240.0, 180.0]   # each shield sector's bearing off the bow
const BEAM_LIFE := 0.45
const SHIELD_LIFE := 0.7
const RIPPLE_LIFE := 1.2
const COLLAPSE_LIFE := 1.1
const HULL_LIFE := 0.45
const BLAST_LIFE := 0.9
const BREAKUP_LIFE := 2.4
const FIZZLE_LIFE := 0.35

var view: View
var director: Director
var where: Callable            # (ship id) -> Variant: her screen point now, or null
var length_px: Callable        # (ship id) -> float: how long she is drawn, pixels
var heading: Callable          # (ship id) -> float: her course, degrees
var is_ours: Callable          # (ship id) -> bool
var now := 0.0                 # the screen clock, seconds

var _live: Array[Dictionary] = []
var _shader_shield: Shader = preload("res://shaders/shield.gdshader")
var _soft: Texture2D = Art.soft(128, 0.25)
var _spark: Texture2D = Art.soft(32, 0.05)
var _blank: Texture2D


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


## Take one tick's events (a `Ticked` news item's list).
func take(events: Array) -> void:
	var shielded := {}      # ship id -> this tick's shield hit, to tell a torpedo bursting on a shield
	for e: Dictionary in events:
		if e.get("kind") == "ShieldHit":
			shielded[int(e["ship_id"])] = e
	for e: Dictionary in events:
		match str(e.get("kind", "")):
			"PhaserFired":
				_beam(e)
			"ShieldHit":
				if bool(e.get("collapsed", false)):
					_shield(e, "collapse")
				elif float(e.get("absorbed", 0.0)) > 0.0:
					_shield(e, "patch")
			"HullHit":
				if float(e.get("amount", 0.0)) > 0.0:
					_hull(e)
			"Detonation":
				_detonation(e, shielded)
			"OrdnanceDestroyed":
				_small_flash(Vector2(e["x"], e["y"]), Look.BLAST, 10.0, FIZZLE_LIFE)


func _process(delta: float) -> void:
	now += delta
	var hurry := 1.0 + 4.0 * (1.0 - director.calm)     # paused or typing: whatever is playing ends within half a second
	var full_big := 0
	for i in range(_live.size() - 1, -1, -1):
		var fx: Dictionary = _live[i]
		fx["age"] = float(fx["age"]) + delta * hurry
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
		match str(fx["kind"]):
			"beam":
				_draw_beam(fx, t)
			"flash":
				_draw_flash(fx, t)
			"breakup":
				_draw_breakup(fx, t)


# ------------------------------------------------------------------ making them

func _add(kind: String, life: float, scale: float, extra: Dictionary) -> Dictionary:
	var fx := {"kind": kind, "age": 0.0, "life": life, "scale": scale}
	fx.merge(extra)
	_live.append(fx)
	return fx


func _screen(world: Vector2) -> Vector2:
	return view.to_screen(world.x, world.y)


func _beam(e: Dictionary) -> void:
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
	var to := int(hits[0]) if hits.size() > 0 else -1
	var to_at: Variant = where.call(to) if to >= 0 else null
	var power := clampf(float(e.get("power", 1.0)), 0.2, 1.0) * (0.5 if bool(e.get("defensive", false)) else 1.0)
	var colour: Color = Look.PHASER_FRIEND if is_ours.call(sid) else Look.PHASER
	_add("beam", BEAM_LIFE, scale, {"from": sid, "from_off": origin - (from as Vector2), "to": to,
		"to_off": end - (to_at as Vector2) if to_at != null else Vector2.ZERO, "end": end, "colour": colour,
		"power": power})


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
		_small_flash(p, Look.BLAST, 12.0, FIZZLE_LIFE)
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


func _draw_beam(fx: Dictionary, t: float) -> void:
	var from: Variant = where.call(int(fx["from"]))
	if from == null:
		return
	var a: Vector2 = (from as Vector2) + (fx["from_off"] as Vector2)
	var z: Vector2 = fx["end"]
	if int(fx["to"]) >= 0:
		var to: Variant = where.call(int(fx["to"]))
		if to != null:
			z = (to as Vector2) + (fx["to_off"] as Vector2)
	var reach := clampf(t / 0.12, 0.0, 1.0)            # the beam crosses the gap in its first moment
	var fade := 1.0 - smoothstep(0.35, 1.0, t)
	var k: float = float(fx["scale"]) * float(fx["power"]) * fade
	var c: Color = fx["colour"]
	var tip := a.lerp(z, reach)
	draw_line(a, tip, director.capped(Color(c.r, c.g, c.b, 0.25 * k)), 3.5, true)
	draw_line(a, tip, director.capped(Color(c.r * 1.25, c.g * 1.25, c.b * 1.25, 0.85 * k)), 1.3, true)
	if reach >= 1.0:
		var glow := 9.0 * k + 3.0
		draw_texture_rect(_soft, Rect2(z - Vector2(glow, glow), Vector2(glow, glow) * 2.0), false,
			director.capped(Color(c.r * 1.4, c.g * 1.4, c.b * 1.4, 0.8 * k)))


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
