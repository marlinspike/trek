class_name Labels
extends RefCounted
## Where ships' names go on the map, so a crowded fight stays readable: the Pygame screen's rules
## (ui/labels.py), ported as they are.
##
## Every name asks for a spot beside its ship; once every hull is drawn, the asks are placed in order of how much
## they matter: our own ship and the target first, then the rest, nearest to us first. Each name tries the places
## round its ship (right, left, the four corners, then a row further out) and takes the first that covers no
## other name and no other ship. Every name whose place from last frame is still clear holds it before any name
## looks for a new one, and a name that must move would rather stay on the same side of its ship, so names don't
## hop about as ships move. A name with nowhere clear to go is left out, except the ones that matter most,
## which are pushed down a row at a time until they fit.

const GAP := 2.0            # pixels kept between two names
const EDGE := 4.0           # pixels kept from the map's edge
const NAME_ROW := 8.0       # a name sits this far above its ship's centre line
const HULL_COST := 1.0      # a name over another ship's hull
const OWN_COST := 3.0       # a name over its own ship (only when pushed in by the map's edge)
const SLOT_COST := 0.02     # a little for each place further down the list, so the first clear one wins
const KEEP_BONUS := 1.5     # the place a name had last frame, while it is still clear: worth a hull passing under it
const EDGE_SLACK := 40.0    # [E] pixels a named ship may stray past the map's edge before her name goes
const SETTLE_FRAMES := 20   # [E] a name that has just moved stays put this many frames while its place is clear
const SIDE_COST := 0.6      # [E] a name that must move would rather stay on the same side of its ship than swap sides

var last: Dictionary = {}   # key -> the slot its name had last frame
var moved: Dictionary = {}  # key -> the frame its name last changed its place
var frame := 0


## An ask: {key, x, y, clear, w, h, rank (float), must (bool), reach (float or null)}.
## `clear`: how far from her centre the name must start to clear her art; `reach`: the screen x of the right-most
## ship of the group she names.
static func ask(key: int, at: Vector2, clear: float, w: float, h: float, rank: float, must: bool,
		reach: Variant = null) -> Dictionary:
	return {"key": key, "x": at.x, "y": at.y, "clear": clear, "w": w, "h": h, "rank": rank, "must": must,
		"reach": reach}


## The places a name may go, in the order it tries them, each [slot number, x, y] (the slot number stays the
## same for a place, so a name can keep it).
static func slots(a: Dictionary) -> Array:
	var c: float = a["clear"]
	var w: float = a["w"]
	var h: float = a["h"]
	var x: float = a["x"]
	var y: float = a["y"]
	var rx := maxf(x, float(a["reach"]) if a["reach"] != null else x) + c    # right of her (and of her group)
	var lx := x - c - w
	var top := y - NAME_ROW
	var d := c * 0.7
	var step := h + GAP
	return [[0, rx, top], [1, lx, top],
		[2, x + d, y - d - h], [3, x + d, y + d], [4, x - d - w, y - d - h], [5, x - d - w, y + d],
		[6, rx, top + step], [7, rx, top - step], [8, lx, top + step], [9, lx, top - step],
		[10, rx, top + 2 * step], [11, lx, top + 2 * step]]


## Whether a place is on the right of her (so a name there reads left to right away from her).
static func right_side(slot: int) -> bool:
	return slot in [0, 2, 3, 6, 7, 10]


## A spot (Rect2) for each name that has one, by key; `hulls` holds [key, x, y, radius] of every ship drawn.
## `keep_out`: the cards and marks over the map (Rect2s), which names keep off as they keep off each other.
func place(asks: Array, area: Rect2, hulls: Array, keep_out: Array = []) -> Dictionary:
	var placed := {}
	var slot_of := {}
	var taken: Array[Rect2] = []
	var cards: Array[Rect2] = []
	cards.assign(keep_out)
	var order := asks.duplicate()
	frame += 1
	# [E] a name already on the map keeps its claim before a name that wasn't: in a crowded fight names came and
	# went about twice a second as ships wheeled past each other
	order.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		if bool(a["must"]) != bool(b["must"]):
			return bool(a["must"])
		if last.has(a["key"]) != last.has(b["key"]):
			return last.has(a["key"])
		if float(a["rank"]) != float(b["rank"]):
			return float(a["rank"]) < float(b["rank"])
		return int(a["key"]) < int(b["key"]))
	var shown: Array = []
	for a: Dictionary in order:
		var slack := EDGE_SLACK if last.has(a["key"]) else 0.0   # [E] a name on the map goes only once she is clearly gone
		var at := Vector2(a["x"], a["y"])
		if not area.grow(slack).has_point(at):
			continue                           # off the map: no half a name cut by its edge
		var under := false
		for k: Rect2 in keep_out:
			var inner := k.grow(-slack)        # a card smaller than the slack shrinks to nothing, as Pygame's inflate
			if inner.size.x > 0.0 and inner.size.y > 0.0 and inner.has_point(at):
				under = true                   # the ship is under a card: so is her name
		if not under:
			shown.append(a)
	# [E] every name whose place is still clear holds it before any name looks for a new one: else a name that had
	# to move took the place of one that didn't, and that one moved too (a chain of hops) (ui/labels.py, #96)
	for a: Dictionary in shown:
		var kept: Variant = _kept(a, area, hulls, taken, cards)
		if kept != null:
			placed[a["key"]] = kept[0]
			slot_of[a["key"]] = kept[1]
			taken.append((kept[0] as Rect2).grow(GAP / 2.0))
	for a: Dictionary in shown:
		if placed.has(a["key"]):
			continue
		var spot: Variant = _best(a, area, hulls, taken, cards)
		if spot == null and bool(a["must"]):
			spot = _pushed(a, area, taken + cards)
		if spot == null:
			continue
		placed[a["key"]] = spot[0]
		slot_of[a["key"]] = spot[1]
		taken.append((spot[0] as Rect2).grow(GAP / 2.0))
	for k: Variant in slot_of:
		if int(last.get(k, -1)) != int(slot_of[k]):
			moved[k] = frame
	last = slot_of
	return placed


## The place her name had last frame, if it is still clear of names, of the cards over the map and of her own ship,
## with at most one other hull under it (one passing ship is not worth a hop) (labels._kept).
func _kept(a: Dictionary, area: Rect2, hulls: Array, taken: Array[Rect2], cards: Array[Rect2]) -> Variant:
	var kept: int = last.get(a["key"], -1)
	if kept < 0:
		return null
	for s: Array in slots(a):
		if int(s[0]) != kept:
			continue
		var r := _fit(Rect2(floorf(s[1]), floorf(s[2]), a["w"], a["h"]), area)
		if _hit(r, taken) >= 0 or _hit(r, cards) >= 0:
			return null
		var under := 0
		for hull: Array in hulls:
			if _hull_hit(r, hull[1], hull[2], hull[3]):
				if int(hull[0]) == int(a["key"]):
					return null
				under += 1
		return [r, kept] if under <= 1 else null
	return null


func _best(a: Dictionary, area: Rect2, hulls: Array, taken: Array[Rect2], cards: Array[Rect2]) -> Variant:
	var best: Variant = null
	var best_cost := INF
	var kept: int = last.get(a["key"], -1)
	var settling := kept >= 0 and frame - int(moved.get(a["key"], -SETTLE_FRAMES)) < SETTLE_FRAMES
	var i := 0
	for s: Array in slots(a):
		var r := _fit(Rect2(floorf(s[1]), floorf(s[2]), a["w"], a["h"]), area)
		var clear := _hit(r, taken) < 0 and _hit(r, cards) < 0   # never over a name, a card or the map's writing
		if clear and settling and int(s[0]) == kept:
			return [r, kept]                  # it has only just moved: hold it while it is clear
		if clear:
			var cost := i * SLOT_COST - (KEEP_BONUS if int(s[0]) == kept else 0.0)
			if kept >= 0 and right_side(int(s[0])) != right_side(kept):
				cost += SIDE_COST
			for hull: Array in hulls:
				if _hull_hit(r, hull[1], hull[2], hull[3]):
					cost += OWN_COST if int(hull[0]) == int(a["key"]) else HULL_COST
			if cost < best_cost:
				best_cost = cost
				best = [r, int(s[0])]
		i += 1
	return best


## A name that must show: on her right, pushed down past the names in the way (or up, at the map's foot). null
## when there is no clear line for it at all.
static func _pushed(a: Dictionary, area: Rect2, taken: Array[Rect2]) -> Variant:
	var s: Array = slots(a)[0]
	var r := _fit(Rect2(floorf(s[1]), floorf(s[2]), a["w"], a["h"]), area)
	for _i in 16:
		var hit := _hit(r, taken)
		if hit < 0:
			break
		r.position.y = taken[hit].end.y + 1.0
	if r.end.y > area.end.y - GAP:
		r.position.y = area.end.y - GAP - r.size.y
		for _i in 16:
			var hit := _hit(r, taken)
			if hit < 0:
				break
			r.position.y = taken[hit].position.y - 1.0 - r.size.y
	if _hit(r, taken) >= 0 or not area.encloses(r):
		return null
	return [r, int(s[0])]


static func _hit(r: Rect2, taken: Array[Rect2]) -> int:
	for i in taken.size():
		if taken[i].intersects(r):
			return i
	return -1


static func _hull_hit(r: Rect2, x: float, y: float, rad: float) -> bool:
	var nx := clampf(x, r.position.x, r.end.x)
	var ny := clampf(y, r.position.y, r.end.y)
	return (nx - x) * (nx - x) + (ny - y) * (ny - y) < rad * rad


static func _fit(r: Rect2, area: Rect2) -> Rect2:
	r.position.x = maxf(area.position.x + EDGE, minf(r.position.x, area.end.x - EDGE - r.size.x))
	r.position.y = maxf(area.position.y + GAP, minf(r.position.y, area.end.y - GAP - r.size.y))
	return r
