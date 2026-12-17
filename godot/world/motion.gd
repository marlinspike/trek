class_name Motion
extends RefCounted
## Smooth movement between the game's pictures.
##
## The game sends a picture each tick (a tenth of a second of battle at normal speed), and a screen draws 60 or
## more frames a second. Drawing each picture as it comes makes ships hop; guessing ahead makes them overshoot
## when they turn. So the screen draws one tick in the past: every frame it blends between the last two pictures,
## by how far it is through the time a tick takes to arrive. Ships move exactly along the path the game gave,
## a tick late, which nobody can see.

## Where everything was in the picture before the latest, and in the latest: key -> Vector3(x, y, course).
var _before: Dictionary = {}
var _latest: Dictionary = {}
var _tick := -1
var _arrived := 0.0               # seconds (screen clock) when the latest tick arrived
var _interval := 0.1              # seconds between ticks, as measured; starts at a tick at normal speed
var _moving := false
var _visible: Dictionary = {}      # contact key -> in sight in the latest picture
var _found: Dictionary = {}        # contact key -> [Vector2 offset from her fix to where she was drawn, when, tick]
const FOUND_EASE := 0.5           # seconds a ship found again glides from her guess to her fix (tactical.FOUND_EASE)


## Take in a picture; `now` is the screen's clock in seconds.
func record(picture: Dictionary, now: float) -> void:
	var tick: int = int(picture.get("tick", -1))
	var session: Dictionary = picture.get("session", {})
	_moving = not bool(session.get("paused", false))
	_spot_found(picture, now)
	if tick == _tick:
		_latest = positions(picture)          # same tick, new facts (a ship appeared): don't restart the blend
		return
	if _tick >= 0 and tick > _tick:
		var seen := (now - _arrived) / float(tick - _tick)
		_interval = clampf(lerpf(_interval, seen, 0.2), 1.0 / 240.0, 1.0)
	_before = _latest
	_latest = positions(picture)
	_tick = tick
	_arrived = now


## A ship found again after she was lost is eased from where we drew her guess to her new fix, not slid across
## the map in one tick (tactical._spot_found).
func _spot_found(picture: Dictionary, now: float) -> void:
	var contacts: Dictionary = picture.get("contacts", {})
	var fresh: Dictionary = {}
	for id: String in contacts:
		var v: Dictionary = contacts[id].get("view", {})
		var key := "contact:" + id
		fresh[key] = bool(v.get("visible", false))
		if fresh[key] and _visible.has(key) and not bool(_visible[key]):
			var was: Variant = at(key, now)
			if was != null:
				var w: Vector3 = was
				_found[key] = [Vector2(w.x - float(v["x"]), w.y - float(v["y"])), now, int(picture.get("tick", -1))]
	_visible = fresh


## Where `key` should be drawn at `now`: Vector3(x, y, course in degrees), or null if it isn't in the picture.
func at(key: String, now: float) -> Variant:
	var latest: Variant = _latest.get(key)
	if latest == null:
		return null
	if _found.has(key):
		var k: float = (now - float(_found[key][1])) / FOUND_EASE
		if k >= 1.0:
			_found.erase(key)
		else:
			# on the tick she was found the blend would still slide from her old guess, so her fix stands in;
			# after that the glide rides her smooth path and ends on it
			var base: Vector3 = latest if _tick == int(_found[key][2]) else _blend(key, latest, now)
			var off: Vector2 = _found[key][0]
			var left := 1.0 - k * k * (3.0 - 2.0 * k)
			return Vector3(base.x + off.x * left, base.y + off.y * left, base.z)
	return _blend(key, latest, now)


func _blend(key: String, latest: Vector3, now: float) -> Vector3:
	var before: Variant = _before.get(key)
	if before == null or not _moving:
		return latest
	var a: Vector3 = before
	var b: Vector3 = latest
	var t := clampf((now - _arrived) / _interval, 0.0, 1.0)
	var course := a.z + wrapf(b.z - a.z, -180.0, 180.0) * t
	return Vector3(lerpf(a.x, b.x, t), lerpf(a.y, b.y, t), wrapf(course, 0.0, 360.0))


## Every moving thing in a picture, by key: our ships ("own:<id>"), contacts ("contact:<id>") and ordnance
## ("ordnance:<id>").
static func positions(picture: Dictionary) -> Dictionary:
	var out: Dictionary = {}
	var own: Dictionary = picture.get("own", {})
	for id: String in own:
		var s: Dictionary = own[id]
		out["own:" + id] = Vector3(s["x"], s["y"], s["course"])
	var contacts: Dictionary = picture.get("contacts", {})
	for id: String in contacts:
		var v: Dictionary = contacts[id].get("view", {})
		out["contact:" + id] = Vector3(v["x"], v["y"], v["course"])
	var ordnance: Dictionary = picture.get("ordnance", {})
	for id: String in ordnance:
		var o: Dictionary = ordnance[id]
		out["ordnance:" + id] = Vector3(o["x"], o["y"], o["course"])
	return out
