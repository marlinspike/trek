class_name Director
extends RefCounted
## The calm rules: what the map may show at once, and how loudly.
##
## The captain is meant to think, not flinch. So only one big moment (a ship breaking up, a shield giving way,
## a heavy blast) fills the screen at a time: while one plays, another is drawn small and quiet. Every effect is
## sized and voiced by where it happens, full in view and fading off the map's edges, as the Pygame screen hears
## things (battle_scene._heard_at). Nothing ever shakes the camera. And when the battle pauses or the captain
## starts typing, the screen settles to stillness within half a second.
##
## It also keeps the counters the pressure test reads: how many big moments overlapped (must be none), the
## brightest glow drawn, and how long the screen took to settle.

const BIG_HOLD := 1.6        # seconds a big moment has the screen to itself, or longer if it plays longer
const HELD_BACK := 0.35      # a second big moment meanwhile is drawn at this share
const UNDER_BIG := 0.6       # small effects while a big one plays
const SETTLE := 0.4          # seconds for the screen to come to rest when paused or while typing
const GLOW_CAP := 1.6        # no effect is drawn brighter than this (HDR: 1 is white)
const BIG_YIELD := 25.0      # a blast this heavy counts as a big moment

var big_until := -1.0        # screen seconds: when the big moment playing ends
var calm := 1.0              # 1: the battle runs; falls to 0 when paused or typing (ambient motion scales by it)
var resting := false         # paused or typing
var counters := {"big": 0, "held_back": 0, "overlaps": 0, "brightest": 0.0, "settle_max": 0.0}
var _rest_since := -1.0
var _settled := true


## (pan, level) for something at screen point `p` on a map drawn in `rect`: full in view, fading off its
## edges, null when far away. Pan is -0.8 (left) to 0.8 (right).
static func heard(p: Vector2, rect: Rect2) -> Variant:
	var c := rect.get_center()
	var dx := (p.x - c.x) / maxf(1.0, rect.size.x / 2.0)
	var dy := (p.y - c.y) / maxf(1.0, rect.size.y / 2.0)
	var out := maxf(absf(dx), absf(dy))
	if out > 2.0:
		return null
	var level := 0.8 if out <= 1.0 else 0.8 * (2.0 - out)
	return Vector2(clampf(dx * 0.7, -0.8, 0.8), level)


## How large and bright to draw a moment of this weight (0..1) at screen point `p`: 0 means don't draw it.
## `big` moments take turns, each keeping the screen for as long as it plays (`life`, at least BIG_HOLD);
## `now` is the screen clock in seconds.
func moment(p: Vector2, rect: Rect2, big: bool, now: float, life := 0.0) -> float:
	var h: Variant = heard(p, rect)
	if h == null:
		return 0.0
	var level: float = (h as Vector2).y / 0.8
	if big:
		if now < big_until:
			counters["held_back"] += 1
			return level * HELD_BACK
		counters["big"] += 1
		big_until = now + maxf(BIG_HOLD, life)
		return level
	return level * (UNDER_BIG if now < big_until else 1.0)


## Every frame the effects say how many big moments are on screen at full size; more than one is an overlap.
func count_big(full: int) -> void:
	if full > 1:
		counters["overlaps"] += 1


## A colour's brightness held under the glow cap, and remembered for the counters.
func capped(c: Color) -> Color:
	var top := maxf(c.r, maxf(c.g, c.b))
	if top > GLOW_CAP:
		c = Color(c.r * GLOW_CAP / top, c.g * GLOW_CAP / top, c.b * GLOW_CAP / top, c.a)
		top = GLOW_CAP
	counters["brightest"] = maxf(counters["brightest"], top * c.a)
	return c


## Every frame: ease toward stillness while `rest` (paused, or the captain typing); `busy` says whether anything
## on the map still moved this frame, so the time to settle can be measured.
func settle(rest: bool, busy: bool, now: float, dt: float) -> void:
	if rest and not resting:
		_rest_since = now
		_settled = false
	resting = rest
	calm = maxf(0.0, calm - dt / SETTLE) if rest else minf(1.0, calm + dt / SETTLE)
	if rest and not _settled and not busy:
		_settled = true
		counters["settle_max"] = maxf(counters["settle_max"], now - _rest_since)
