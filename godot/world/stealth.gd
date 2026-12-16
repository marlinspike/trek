class_name Stealth
extends RefCounted
## What cloaks and plasma look like on the map (ui/stealth.py): our ship under her cloak, the flash when a ship
## fires through one, the warp plasma a damaged drive leaves, a contact placed only by that plasma, a
## plasma-seeker hunting along a trail, and the firing solution it gives us. Drawing only, onto a canvas.

const CLOAK := Color8(128, 232, 204)
const CLOAK_ALPHA := 110.0         # how much of her art's light shows through the cloak, 0..255
const CLOAK_STRIP := 3             # pixels per band of the shimmer
const CLOAK_SWAY := 1.6            # pixels the bands sway by
const FLICKER := 0.55              # seconds she shows after firing through the cloak
const SCENT_POINTS := 7
const SNAP := 0.28                 # seconds a firing solution's brackets take to snap onto her
const SOLUTION_FLASH := 0.6


static func _a(c: Color, alpha: float) -> Color:
	return Look.wash(c, clampf(alpha, 0.0, 255.0) / 255.0)      # in linear light, as faint as Pygame's


## Our ship under her cloak: her art, faint and sea-green, swaying in thin bands like air over hot metal.
## `flicker` (0..1) is the moment after she fired through it, when she shows almost whole.
static func cloaked_art(ci: CanvasItem, tex: Texture2D, at: Vector2, angle: float, scale: float, clock: float,
		flicker: float) -> void:
	var alpha := CLOAK_ALPHA + (230.0 - CLOAK_ALPHA) * flicker + 14.0 * sin(clock * 1.7)
	var tint := _a(CLOAK.lerp(Color.WHITE, 0.3), alpha)
	var size := tex.get_size()
	var sway := CLOAK_SWAY * (1.0 - flicker)
	ci.draw_set_transform(at, angle, Vector2(scale, scale))
	var row := 0
	while row < int(size.y):
		var off := sway * sin(clock * 3.1 + row * 0.21) + 0.6 * sway * sin(clock * 5.3 - row * 0.07)
		var h := minf(CLOAK_STRIP, size.y - row)
		ci.draw_texture_rect_region(tex, Rect2(-size.x / 2.0 + off / scale, -size.y / 2.0 + row, size.x, h),
			Rect2(0, row, size.x, h), tint)
		row += CLOAK_STRIP
	ci.draw_set_transform_matrix(Transform2D.IDENTITY)


## The cloak's field round her: a slow, broken ring of light that turns, and breathes.
static func cloak_field(ci: CanvasItem, at: Vector2, rad: float, clock: float, flicker: float) -> void:
	var breath := 0.5 + 0.5 * sin(clock * 1.2)
	var ring := 0
	for spec: Array in [[7, 0.25, 2.0, 58.0], [11, -0.4, 1.0, 40.0]]:
		var n: int = spec[0]
		var r := rad + 4.0 + ring * 5.0 + 2.0 * breath
		var a := (float(spec[3]) + 30.0 * breath) * (1.0 + 1.5 * flicker)
		for i in n:
			var start := clock * float(spec[1]) + i * TAU / n
			# pygame's arcs run counter-clockwise on screen: mirror the angles so the field turns the same way
			ci.draw_arc(at, r, -(start + TAU / n * 0.45), -start, 8, _a(CLOAK, a), float(spec[2]), true)
		ring += 1


## Warp plasma vented from a damaged drive: a soft rose ribbon, brightest where it is fresh, breaking up into
## drifting wisps as it ages. Our own is fainter. `pts` are screen points with their freshness (x, y, fresh).
static func plasma_trail(ci: CanvasItem, pts: Array, clock: float, seed: int, own: bool) -> void:
	if pts.size() < 2:
		return
	var col := Look.EXHAUST
	var gain := 0.55 if own else 1.0
	for i in pts.size() - 1:
		var k := float(pts[i + 1].z)
		if k <= 0.02:
			continue
		var a := Vector2(pts[i].x, pts[i].y)
		var b := Vector2(pts[i + 1].x, pts[i + 1].y)
		ci.draw_line(a, b, _a(col, 26.0 * k * gain), 7.0)
		ci.draw_line(a, b, _a(col.lerp(Color.WHITE, 0.4), 120.0 * k * k * gain), 1.0, true)
	for i in pts.size():
		var p: Vector3 = pts[i]
		var k := p.z
		if k <= 0.05:
			continue
		var h := (seed * 7919 + i * 104729) & 0xFFFF
		var drift := (1.0 - k) * 9.0
		var d := Vector2(sin(clock * 0.7 + h) * drift + ((h & 0xFF) / 255.0 - 0.5) * 4.0,
			cos(clock * 0.6 + h * 0.37) * drift + ((h >> 8) / 255.0 - 0.5) * 4.0)
		ci.draw_circle(Vector2(p.x, p.y) + d, 1.5 + 3.5 * (1.0 - k), _a(col, 70.0 * k * gain))


## A plasma-seeker on the hunt: the stretch of trail just ahead of it lights up in a running pulse.
## `trail` is screen points, oldest first.
static func scent(ci: CanvasItem, trail: PackedVector2Array, at: Vector2, clock: float) -> void:
	if trail.is_empty():
		return
	var near := 0
	for i in trail.size():
		if trail[i].distance_squared_to(at) < trail[near].distance_squared_to(at):
			near = i
	var hot := Look.EXHAUST.lerp(Color.WHITE, 0.55)
	var prev := at
	for j in mini(SCENT_POINTS, trail.size() - near):
		var p := trail[near + j]
		var run := 0.5 + 0.5 * sin(clock * 9.0 - j * 0.9)
		var fade := 1.0 - float(j) / SCENT_POINTS
		ci.draw_line(prev, p, _a(hot, 150.0 * fade * run), 1.5, true)
		ci.draw_circle(p, 2.0, _a(hot, 200.0 * fade * run))
		prev = p


## A contact we have only by her plasma: a wavering rose ring where she must be, a small flame at its heart.
static func exhaust_fix(ci: CanvasItem, at: Vector2, rad: float, clock: float, cid: int) -> void:
	var col := Look.EXHAUST
	var pts := PackedVector2Array()
	for i in 49:
		var a := TAU * i / 48.0
		var wob := 1.0 + 0.05 * sin(a * 5.0 + clock * 2.2 + cid) + 0.03 * sin(a * 9.0 - clock * 3.1)
		pts.append(at + Vector2(cos(a), sin(a)) * rad * wob)
	var breath := 0.5 + 0.5 * sin(clock * 2.0 + cid)
	ci.draw_polyline(pts, _a(col, 70.0 + 60.0 * breath), 1.0, true)
	ci.draw_circle(at, rad, _a(col, 5.0 + 5.0 * breath))
	ci.draw_circle(at, rad * 0.35, _a(col, 10.0 + 8.0 * breath))
	var flame := PackedVector2Array([at + Vector2(0, -7 - 2 * breath), at + Vector2(4, 1), at + Vector2(1.5, 4),
		at + Vector2(-1.5, 4), at + Vector2(-4, 1)])
	ci.draw_colored_polygon(flame, Look.BG.lerp(col, 0.75 + 0.25 * breath))
	ci.draw_circle(at + Vector2(0, 1), 1.0, col.lerp(Color.WHITE, 0.6))


## Our seeker hit her: a firing solution for `left` of `total` seconds. A ring bursts out at the hit, four hot
## brackets snap onto her, and a thin ring drains clockwise as the window closes.
static func firing_solution(ci: CanvasItem, at: Vector2, rad: float, left: float, total: float, age: float, clock: float) -> void:
	var hot := Look.EXHAUST.lerp(Color.WHITE, 0.45)
	if age >= 0.0 and age < SOLUTION_FLASH:
		var k := age / SOLUTION_FLASH
		ci.draw_arc(at, rad * (1.0 + 1.6 * k), 0.0, TAU, 48, _a(hot, 190.0 * pow(1.0 - k, 2.0)), 2.0, true)
		ci.draw_circle(at, rad * (0.9 + 0.6 * k), _a(Look.EXHAUST, 60.0 * (1.0 - k)))
	var t := clampf(age / SNAP, 0.0, 1.0) if age >= 0.0 else 1.0
	var ease := 1.0 - pow(1.0 - t, 3.0)
	var b := rad + 12.0 + rad * 1.2 * (1.0 - ease)
	var frac := clampf(left / maxf(0.1, total), 0.0, 1.0)
	var urgent := frac < 0.34
	var beat := 0.5 + 0.5 * sin(clock * (14.0 if urgent else 6.0))
	var col := Look.EXHAUST.lerp(hot, beat) if urgent else hot.lerp(Color.WHITE, 0.25 * beat)
	var arm := maxf(6.0, b * 0.42)
	for d: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
		var c := at + d * b
		ci.draw_line(c, c - Vector2(d.x * arm, 0), col, 2.0)
		ci.draw_line(c, c - Vector2(0, d.y * arm), col, 2.0)
	var r := b * 1.25
	ci.draw_arc(at, r, 0.0, TAU, 48, _a(Look.EXHAUST, 40.0), 1.0, true)
	if frac > 0.0:
		ci.draw_arc(at, r, -PI / 2.0 - TAU * frac, -PI / 2.0, 48, _a(hot, 150.0 + 90.0 * beat), 2.0, true)


## Where a ship fired from her cloak: a brief bright shiver of the field, gone in half a second.
static func fire_flash(ci: CanvasItem, at: Vector2, rad: float, age: float) -> void:
	var t := age / FLICKER
	if t < 0.0 or t >= 1.0:
		return
	var r := rad * (0.8 + 0.7 * t)
	var a := 200.0 * pow(1.0 - t, 2.0)
	ci.draw_arc(at, r, 0.0, TAU, 48, _a(CLOAK.lerp(Color.WHITE, 0.5), a), 2.0, true)
	ci.draw_circle(at, r * 0.8, _a(CLOAK, a / 4.0))
