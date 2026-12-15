class_name Beams
## Phaser and disruptor fire, as the Pygame screen draws it (ui/beams.py) [E].
##
## A shot is a short event in four parts: the bank's emitter strip charges and its light runs in to the firing
## point; the beam's tip races out to the target and holds (a soft glow, a coloured body and a white-hot core
## with motes running along it); it lands on the shield bubble, or on the hull if it got through; and its tail
## pulls in. How heavy it looks comes from the bank's charge and how tightly it was focused. Point-defence
## shots skip the charge and stay thin and quick. Races that fire "pulse" weapons send bolts one after another;
## a Borg "cutter" lingers and drags its end across the hull.
##
## A shot is a Dictionary in world units, so it reads the same at any zoom; it is drawn on the effects layer,
## which is added onto the map.

const CHARGE := 0.12          # seconds the bank's strip glows before the beam leaves
const REACH := 0.07           # seconds the tip takes to reach the end of the shot
const HOLD := 0.30            # seconds a full-power beam stays on (less for a weaker shot)
const FADE := 0.13            # seconds the tail takes to pull in
const PD_HOLD := 0.12         # a point-defence shot: no charge, a short flick
const CUTTER_HOLD := 3.2      # a Borg cutting beam stays on this many times longer
const CUTTER_SWEEP_PX := 14.0 # how far, on screen, its end drags to either side
const CUTTER_HZ := 0.45       # how fast it drags back and forth
const BOLT_LEAD := 0.05       # seconds of charge before a disruptor's first bolt
const BOLT_GAP := 0.06        # seconds between bolts
const BOLT_FLIGHT := 0.16     # seconds a bolt takes to reach the end of the shot
const BOLT_GLOW := 0.10       # seconds a bolt's splash lasts where it lands
const MIN_HULL_PX := 30.0     # ships never shrink below this on screen (hulls.MIN_HULL_PX)


## A shot from a `PhaserFired` event: `to` is the ship it hit (-1: none) and `on_shield` whether it stopped there.
static func make(e: Dictionary, colour: Color, style: String, strip: float, to: int, on_shield: bool,
		seed: int) -> Dictionary:
	var defensive := bool(e.get("defensive", false))
	var power := float(e.get("power", 1.0))
	var b := {"x0": float(e["origin"][0]), "y0": float(e["origin"][1]), "x1": float(e["end"][0]),
		"y1": float(e["end"][1]), "spread": float(e.get("spread", 45.0)), "facing": float(e.get("facing", 0.0)),
		"colour": colour, "style": style, "power": power, "defensive": defensive, "strip": strip, "to": to,
		"on_shield": on_shield, "seed": seed, "bolts": 0, "landed": false}
	if style == "pulse":
		b["bolts"] = 1 if defensive else 2 + int(power > 0.66)
	return b


## A point held in a ship's frame (beams.Anchor): which ship, how far along her course and to her starboard, and
## the course she had when it was taken, so a cone can turn with her.
static func anchor(id: int, along: float, right: float, course: float) -> Dictionary:
	return {"id": id, "along": along, "right": right, "course": course}


## The world point (x, y) as seen from a ship at `pose` (x, y, course) (Anchor.of).
static func anchor_of(id: int, pose: Vector3, x: float, y: float) -> Dictionary:
	var a := deg_to_rad(pose.z)
	var dx := x - pose.x
	var dy := y - pose.y
	return anchor(id, dx * sin(a) + dy * cos(a), dx * cos(a) - dy * sin(a), pose.z)


## Where an anchored point is with her ship at `pose` (Anchor.at).
static func anchor_at(an: Dictionary, pose: Vector3) -> Vector2:
	var a := deg_to_rad(pose.z)
	var along := float(an["along"])
	var right := float(an["right"])
	return Vector2(pose.x + along * sin(a) + right * cos(a), pose.y + along * cos(a) - right * sin(a))


## [E] The shot rides on the ships that fired and took it (Beam.follow): each end is put back where its ship is
## drawn now, so a beam leaves the bank as she moves and turns, and stays on her target as the target does.
## `pose_of`: (ship id) -> Vector3 (x, y, course) or null.
static func follow(b: Dictionary, pose_of: Callable) -> void:
	var shooter: Variant = b.get("shooter")
	if shooter is Dictionary:
		var p: Variant = pose_of.call(int(shooter["id"]))
		if p is Vector3:
			var at := anchor_at(shooter, p)
			b["x0"] = at.x
			b["y0"] = at.y
			b["facing"] = fposmod(float(b["facing"]) + (p as Vector3).z - float(shooter["course"]), 360.0)
			shooter["course"] = (p as Vector3).z
	var struck: Variant = b.get("struck")
	if struck is Dictionary:
		var q: Variant = pose_of.call(int(struck["id"]))
		if q is Vector3:
			var at := anchor_at(struck, q)
			b["x1"] = at.x
			b["y1"] = at.y


## (charge ends, tip arrives, tail starts in, gone), seconds from the shot (Beam.timeline).
static func timeline(b: Dictionary) -> Array:
	var defensive: bool = b["defensive"]
	if b["style"] == "pulse":
		var lead := 0.0 if defensive else BOLT_LEAD
		var last := lead + BOLT_GAP * (int(b["bolts"]) - 1) + BOLT_FLIGHT
		return [lead, lead + BOLT_FLIGHT, last, last + BOLT_GLOW]
	var charge := 0.0 if defensive else CHARGE
	var hold := PD_HOLD if defensive else HOLD * (0.55 + 0.45 * float(b["power"]))
	if b["style"] == "cutter" and not defensive:
		hold *= CUTTER_HOLD
	return [charge, charge + REACH, charge + REACH + hold, charge + REACH + hold + FADE]


## How heavy the shot is, 0.15..1.5: its charge, and how tightly it was focused.
static func weight(b: Dictionary) -> float:
	if b["defensive"]:
		return 0.25
	var focus := clampf(pow(45.0 / maxf(float(b["spread"]), 1.0), 0.35), 0.7, 1.5)
	return maxf(0.15, float(b["power"])) * focus


## The shot on screen: from the bank to where it really stops (her shield bubble, or her hull).
static func ends(b: Dictionary, view: View, where: Callable, length_px: Callable) -> Array:
	var p0 := view.to_screen(float(b["x0"]), float(b["y0"]))
	var p1 := view.to_screen(float(b["x1"]), float(b["y1"]))
	var to := int(b["to"])
	if to < 0:
		return [p0, p1]
	var c: Variant = where.call(to)
	if c == null:
		return [p0, p1]
	var rad := 62.0 * maxf(float(length_px.call(to)), MIN_HULL_PX) / 100.0
	if not b["on_shield"]:
		rad *= 0.3                      # through the shield: it reaches her hull
	var cut: Variant = _entry(p0, p1, c, rad)
	return [p0, cut if cut != null else p1]


## The light the shot throws right now, for hulls round it: [point, reach px, colour, strength] (effects.lights).
static func lights(b: Dictionary, age: float, view: View, where: Callable, length_px: Callable) -> Array:
	var tl := timeline(b)
	if age < float(tl[0]):
		return []
	var e := ends(b, view, where, length_px)
	var w := weight(b)
	var fade := 1.0 if age < float(tl[2]) else maxf(0.0, 1.0 - (age - float(tl[2])) / maxf(float(tl[3]) - float(tl[2]), 1e-6))
	var c: Color = (b["colour"] as Color).lerp(Color.WHITE, 0.3)
	var out := [[e[0], 40.0 + 30.0 * w, c, 0.45 * w * fade]]          # the bank that fired
	if age >= float(tl[1]):
		out.append([e[1], 60.0 + 50.0 * w, c, minf(1.0, 0.9 * w) * fade])   # where it lands
	return out


## Draw the shot at `age` seconds onto `ci` (an added layer); `k` dims it (the calm director's share).
static func draw(ci: CanvasItem, b: Dictionary, age: float, view: View, where: Callable, length_px: Callable,
		soft: Texture2D, now: float, k: float) -> void:
	var e := ends(b, view, where, length_px)
	if b["style"] == "pulse":
		_bolts(ci, b, age, e[0], e[1], soft, k)
	else:
		_beam(ci, b, age, e[0], e[1], view, soft, now, k)


static func _beam(ci: CanvasItem, b: Dictionary, t: float, p0: Vector2, p1: Vector2, view: View, soft: Texture2D,
		clock: float, kk: float) -> void:
	var tl := timeline(b)
	var col: Color = b["colour"]
	var w := weight(b)
	if t < float(tl[0]):
		_charge(ci, b, view, p0, t / float(tl[0]), soft, kk)
		return
	var head := _ease_out(minf(1.0, (t - float(tl[0])) / maxf(float(tl[1]) - float(tl[0]), 1e-6)))
	var back := _ease_in(maxf(0.0, (t - float(tl[2])) / maxf(float(tl[3]) - float(tl[2]), 1e-6)))
	if b["style"] == "cutter":
		p1 = _cut(p0, p1, view, t - float(tl[1]), int(b["seed"]))
	var a := p0.lerp(p1, back)
	var z := p0.lerp(p1, head)
	var k := (1.0 - back * back) * kk
	var body := maxf(1.0, roundf(1.2 + 2.4 * w))
	var flicker := 0.85 + 0.15 * sin(clock * 61.0 + float(b["seed"]))
	if float(b["spread"]) > 12.0 and not b["defensive"]:
		_cone(ci, b, view, k)
	for pair: Array in [[body * 9.0, 0.05], [body * 6.0, 0.07], [body * 4.0, 0.12], [body * 2.0 + 1.0, 0.22]]:
		ci.draw_line(a, z, _lit(col, float(pair[1]) * k * flicker), float(pair[0]), true)    # soft light round it
	ci.draw_line(a, z, _lit(col, 0.4 + 0.6 * k), body, true)
	var core := col.lerp(Color.WHITE, 0.55 + 0.25 * flicker)
	ci.draw_line(a, z, _lit(core, k), maxf(1.0, floorf(body / 2.0)), true)
	_motes(ci, b, a, z, k, clock)
	var hot := col.lerp(Color.WHITE, 0.6)
	if head < 1.0:
		_light(ci, soft, z, 4.0 + 4.0 * w, hot, 0.9 * kk)                       # the tip racing out
	else:
		_light(ci, soft, p1, (6.0 + 9.0 * w) * (0.8 + 0.2 * flicker), col.lerp(Color.WHITE, 0.45), 0.85 * k)
	_light(ci, soft, a, 3.0 + 3.0 * w, col.lerp(Color.WHITE, 0.5), 0.6 * k)       # the bank still lit


## The emitter strip lights up and its light runs in to the firing point.
static func _charge(ci: CanvasItem, b: Dictionary, view: View, p0: Vector2, u: float, soft: Texture2D, kk: float) -> void:
	var col: Color = b["colour"]
	var strip := float(b["strip"])
	var half := clampf(strip * view.zoom * 0.5, 5.0, 28.0) if strip > 0.0 else 6.0
	var d := Vector2(float(b["x1"]) - float(b["x0"]), float(b["y1"]) - float(b["y0"]))
	var L := maxf(d.length(), 1e-6)
	var n := Vector2(d.y / L, d.x / L)          # across the line of fire, on screen (y flips)
	var e1 := p0 - n * half
	var e2 := p0 + n * half
	ci.draw_line(e1, e2, _lit(col, (0.25 + 0.5 * u) * kk), 2.0, true)
	var run := 1.0 - _ease_in(u)
	for e: Vector2 in [e1, e2]:
		_light(ci, soft, p0.lerp(e, run), 3.0 + 2.0 * u, col.lerp(Color.WHITE, 0.4), 0.8 * kk)
	_light(ci, soft, p0, 2.0 + 5.0 * u * weight(b), col.lerp(Color.WHITE, 0.6), u * kk)


## Where a cutting beam bites now: once it lands, its end drags slowly across the target, side to side.
static func _cut(p0: Vector2, p1: Vector2, view: View, since: float, seed: int) -> Vector2:
	if since <= 0.0:
		return p1
	var d := p1 - p0
	var L := maxf(d.length(), 1.0)
	var reach := CUTTER_SWEEP_PX * clampf(view.zoom / 0.12, 0.6, 1.6)
	var off := reach * sin(since * CUTTER_HZ * TAU + float(seed))
	return p1 + Vector2(-d.y / L, d.x / L) * off


## A few bright motes running along the beam, so it reads as energy rather than a drawn line.
static func _motes(ci: CanvasItem, b: Dictionary, a: Vector2, z: Vector2, k: float, clock: float) -> void:
	var L := a.distance_to(z)
	if L < 12.0 or k < 0.1:
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = int(b["seed"]) * 7919 + int(clock * 30.0)
	for i in mini(10, int(L / 40.0) + 2):
		ci.draw_circle(a.lerp(z, rng.randf()), 1.0, Color(1, 1, 1, 0.6 * k * rng.randf_range(0.3, 1.0)), false, 1.0, true)


## A wide shot also catches anything else in its cone: a faint fan shows how wide it went.
static func _cone(ci: CanvasItem, b: Dictionary, view: View, k: float) -> void:
	var x0 := float(b["x0"])
	var y0 := float(b["y0"])
	var d := Vector2(float(b["x1"]) - x0, float(b["y1"]) - y0).length()
	var spread := float(b["spread"])
	var pts := PackedVector2Array([view.to_screen(x0, y0)])
	for j in 7:
		var ang := deg_to_rad(float(b["facing"]) - spread / 2.0 + spread * j / 6.0)
		pts.append(view.to_screen(x0 + sin(ang) * d, y0 + cos(ang) * d))
	var c: Color = b["colour"]
	ci.draw_colored_polygon(pts, _lit(c, 0.035 * k))


## Disruptor bolts: bright heads with short streaks flying to the target one after another.
static func _bolts(ci: CanvasItem, b: Dictionary, age: float, p0: Vector2, p1: Vector2, soft: Texture2D, kk: float) -> void:
	var lead := float(timeline(b)[0])
	var d := p1 - p0
	var L := d.length()
	if L < 1.0:
		return
	var u := d / L
	var w := weight(b)
	var col: Color = b["colour"]
	var hot := col.lerp(Color.WHITE, 0.55)
	if age < lead:                                  # the emitter gathering itself
		_light(ci, soft, p0, 3.0 + 4.0 * w * age / lead, hot, age / lead * kk)
	var streak := minf(L, 10.0 + 12.0 * w)
	for i in int(b["bolts"]):
		var t := (age - lead - BOLT_GAP * i) / BOLT_FLIGHT
		if t < 0.0:
			continue
		if t <= 1.0:
			var h := p0 + u * L * t
			var tl := h - u * minf(streak, L * t)
			ci.draw_line(tl, h, _lit(col, 0.35 * kk), maxf(3.0, roundf(3.0 + 3.0 * w)), true)
			ci.draw_line(tl, h, _lit(col, kk), maxf(2.0, roundf(1.0 + 2.0 * w)), true)
			ci.draw_line(tl, h, _lit(hot, kk), 1.0, true)
			_light(ci, soft, h, 4.0 + 4.0 * w, hot, 0.9 * kk)
		else:
			var g := (t - 1.0) * BOLT_FLIGHT / BOLT_GLOW
			if g < 1.0:
				_light(ci, soft, p1, (6.0 + 8.0 * w) * (1.0 + 0.5 * g), hot, 0.9 * (1.0 - g) * kk)


## A halo of `radius` pixels at `p`, at brightness k (blast.add_light).
static func _light(ci: CanvasItem, soft: Texture2D, p: Vector2, radius: float, c: Color, k: float) -> void:
	if radius < 1.0 or k <= 0.0:
		return
	ci.draw_texture_rect(soft, Rect2(p - Vector2(radius, radius), Vector2(radius, radius) * 2.0), false, _lit(c, k))


## A colour to add at strength `k`. The Pygame overlay adds in screen (sRGB) terms; this layer adds in linear
## light (HDR 2D), where a faint addition shows several times brighter, so add what reads as `k` on screen.
static func _lit(c: Color, k: float) -> Color:
	var a := clampf(k, 0.0, 1.0)
	return Color(Color(c.r * a, c.g * a, c.b * a).srgb_to_linear(), 1.0)


static func _ease_out(t: float) -> float:
	return 1.0 - pow(1.0 - t, 3.0)


static func _ease_in(t: float) -> float:
	return t * t


## Where the line from a to b first enters the circle at c, or null if it doesn't (or starts inside).
static func _entry(a: Vector2, b: Vector2, c: Vector2, r: float) -> Variant:
	var d := b - a
	var f := a - c
	var qa := d.dot(d)
	if qa < 1e-9:
		return null
	var qb := 2.0 * f.dot(d)
	var qc := f.dot(f) - r * r
	var disc := qb * qb - 4.0 * qa * qc
	if disc < 0.0 or qc <= 0.0:
		return null
	var t := (-qb - sqrt(disc)) / (2.0 * qa)
	if t < 0.0 or t > 1.0:
		return null
	return a + d * t
