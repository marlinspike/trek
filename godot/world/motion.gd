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


## Take in a picture; `now` is the screen's clock in seconds.
func record(picture: Dictionary, now: float) -> void:
	var tick: int = int(picture.get("tick", -1))
	var session: Dictionary = picture.get("session", {})
	_moving = not bool(session.get("paused", false))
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


## Where `key` should be drawn at `now`: Vector3(x, y, course in degrees), or null if it isn't in the picture.
func at(key: String, now: float) -> Variant:
	var latest: Variant = _latest.get(key)
	if latest == null:
		return null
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
