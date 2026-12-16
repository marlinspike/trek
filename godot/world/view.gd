class_name View
extends RefCounted
## Where the map is looking: the world point at its centre and its zoom, in pixels per world unit.
##
## The game's world is a compass world, +y north and up the screen, courses clockwise from north. The map
## follows our ship. At the start it opens at the Pygame map's scale and steps back only as far as the nearest
## enemy needs (battle_scene._frame_all); in a knife fight it eases in to frame the close enemies and back out
## when the fight opens (ui/closeup.py), with the same ranges, so both screens show the same fight. It never
## shakes, and it only moves when the fight needs clearly more or less room, so the picture stays calm.

const START_ZOOM := 0.05
const MIN_ZOOM := 0.0005
const MAX_ZOOM := 1.2
const FRAME_MARGIN := 3000.0       # world units round the nearest enemy at the start
const FRAME_FARTHEST := 32000.0    # the start never zooms out further than this from centre to edge
const CLOSE_RANGE := 3000.0
const OPEN_RANGE := 4200.0
const CLOSE_MARGIN := 450.0
const MAX_CLOSE_ZOOM := 0.25
const EASE := 1.6
const ZOOM_GAIN := 1.15
const LINGER := 3.0
# [E] once close in, the view is held (closeup.HOLD_IN): it widens at once when an enemy would leave the frame, but
# closes in further only when the fight wants clearly more zoom for a while, so a crowded fight doesn't breathe
const HOLD_IN := 1.35
const HOLD_OUT := 0.92
const HOLD_SETTLE := 2.5
const LIFT_EASE := 3.0            # how quickly the map makes room above the cards (per second; battle_scene.LIFT_EASE)
const EDGE := 60.0                 # pixels kept clear round the map's edge when framing

var rect := Rect2(0, 0, 1600, 900) # the map's part of the screen
var centre := Vector2.ZERO         # world point at the middle of the map
var zoom := START_ZOOM
var captain_zoom := START_ZOOM     # the zoom the captain chose (or the start framed): the close-up returns to it
var close := false
var released := false              # the captain took the zoom during a close fight: leave it alone until it opens
var following := true              # C keeps our ship centred; the arrow keys pan and let her go (camera.follow)
var shake := Vector2.ZERO          # pixels the map is thrown by a heavy blow on our ship, this frame (effects.jolt)
var lift := 0.0                   # pixels our ship sits above the middle in a close-up, clear of a card low on the map
var _quiet := 0.0
var _held := -1.0                  # the zoom the close-up holds (-1: none)
var _closer_for := 0.0            # seconds the fight has wanted a clearly closer view
var _framed := false


## Screen point of world point (x, y).
func to_screen(x: float, y: float) -> Vector2:
	return rect.get_center() + shake + Vector2(x - centre.x, centre.y - y) * zoom


## World point of a screen point.
func to_world(p: Vector2) -> Vector2:
	var d := (p - shake - rect.get_center()) / zoom
	return Vector2(centre.x + d.x, centre.y - d.y)


## World units from the middle of the map to its nearer edge (Begin's display "range").
func display_range() -> float:
	return minf(rect.size.x, rect.size.y) / 2.0 / zoom


## The captain turned the wheel: zoom by `factor` about the screen point `at`.
func zoom_by(factor: float, at: Vector2) -> void:
	var before := to_world(at)
	zoom = clampf(zoom * factor, MIN_ZOOM, MAX_ZOOM)
	captain_zoom = zoom
	if close:
		released = true
	var after := to_world(at)
	centre += before - after


## The arrow keys: move the map by pixels, and stop following our ship (camera.pan_pixels).
func pan(dx: float, dy: float) -> void:
	following = false
	centre += Vector2(-dx, -dy) / zoom * Vector2(1, -1)


## Every frame: follow `me` (world point, or null), frame the enemies at `foes` at the start and close in on those
## in sight, `seen` (world points).
## `cover`: pixels at the foot of the map under an officer's card, which a knife fight is framed above.
func follow(me: Variant, foes: Array, seen: Array, dt: float, cover := 0.0) -> void:
	if me == null:
		return
	var here: Vector2 = me
	if following:
		centre = here - Vector2(0, lift / zoom)
	if foes.is_empty():
		lift -= lift * minf(1.0, dt * LIFT_EASE)
		return
	var half := rect.size / 2.0 - Vector2(EDGE, EDGE)
	if not _framed:
		_framed = true
		var near: Vector2 = foes[0]
		for f: Vector2 in foes:
			if f.distance_to(here) < near.distance_to(here):
				near = f
		var need := minf(half.x / (absf(near.x - here.x) + FRAME_MARGIN), half.y / (absf(near.y - here.y) + FRAME_MARGIN))
		var floor_zoom := minf(rect.size.x, rect.size.y) / 2.0 / FRAME_FARTHEST
		zoom = maxf(MIN_ZOOM, maxf(floor_zoom, minf(zoom, need)))
		captain_zoom = zoom
	var nearest := INF
	var reach := Vector2.ZERO
	for f: Vector2 in seen:
		var d := f.distance_to(here)
		nearest = minf(nearest, d)
		if d <= CLOSE_RANGE:
			reach = reach.max((f - here).abs())
	_quiet = _quiet + dt if nearest > OPEN_RANGE else 0.0
	if nearest <= CLOSE_RANGE:
		close = true
	elif close and _quiet >= LINGER:
		close = false
		released = false
	var want := captain_zoom
	var room := half - Vector2(0, cover / 2.0 if close else 0.0)
	if close and not released:
		var need := _held if _held > 0.0 else captain_zoom
		if reach != Vector2.ZERO:
			need = captain_zoom
			var fit := minf(room.x / (reach.x + CLOSE_MARGIN), room.y / (reach.y + CLOSE_MARGIN))
			if fit > captain_zoom * ZOOM_GAIN:
				need = minf(fit, MAX_CLOSE_ZOOM)
		want = _hold(need, dt)
	else:
		_held = -1.0
		_closer_for = 0.0
	if absf(log(want / zoom)) > 0.002:
		zoom = exp(lerpf(log(zoom), log(want), 1.0 - exp(-EASE * dt)))
	var lift_want := cover / 2.0 if close and following else 0.0   # a knife fight sits above the card (camera.lift)
	lift += (lift_want - lift) * minf(1.0, dt * LIFT_EASE)


## The zoom to hold, given what the fight needs this frame (closeup._hold).
func _hold(need: float, dt: float) -> float:
	if _held <= 0.0 or need < _held * HOLD_OUT:
		_held = need
		_closer_for = 0.0
	elif need > _held * HOLD_IN:
		_closer_for += dt
		if _closer_for >= HOLD_SETTLE:
			_held = need
			_closer_for = 0.0
	else:
		_closer_for = 0.0
	return _held
