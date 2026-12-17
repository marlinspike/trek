class_name BattleMap
extends Node2D
## The tactical map: a faint grid, the ships, the contacts our sensors hold, torpedoes and probes with short
## trails, the target's brackets and each ship's name. Drawn fresh every frame from the latest picture, with
## positions blended by Motion so nothing hops between ticks. Effects and engine glow are drawn by their own
## layers (Effects, and `glow` here), which add light rather than paint.

const TRAIL_TICKS := 14            # a torpedo's trail: 1.4 cycles of where it has been (tactical.TORP_TRAIL)
const NAME_SIZE := 12
const NOTE_SIZE := 10          # the line under a contact's name
const GRID_TARGET_PX := 110.0      # grid lines about this far apart on screen
const SPRITE_MIN_K := 0.9          # pixels per hull unit from which a ship wears her baked art (tactical.py)
const LABEL_GROUP_PX := 40.0       # ships closer than this on screen share one name ("Gargoyle (DR)  +8")
const WAKE_POINT := 0.25           # cycles between the points of an engine wake
const WAKE_BANDS := 4
const SHIELD_ARC := 26.0           # degrees each side of a shield's facing that its arc spans
const SHIELD_FACINGS := [0.0, 60.0, 300.0, 120.0, 240.0, 180.0]
const WRECK_MIN_K := 0.6           # pixels per hull unit from which her wrecked systems are marked on her art
const WRECK_DAMAGE := 50.0         # a system at least this hurt (as we know it) is marked
const PROBE_SIGHT := 4000.0        # a sensor probe sees into nebula gas this far (sim/terrain.py)
const PHASER_RING_ALPHA := 0.47    # our phaser reach, dashed (tactical.PHASER_RING_ALPHA 120/255)
const RING_ALPHA := 0.27           # faint rings are translucent cyan, never darkened (tactical.RING_ALPHA 70/255)
const PROBE_LISTEN := 120.0        # seconds a stopped sensor probe listens (sim/terrain.py)
const WRECK_CHAR := Color8(34, 26, 24)
const WRECK_EMBER := Color8(255, 136, 60)
const UNKNOWN_WEAPON := Color8(215, 215, 215)   # a ship we can't identify (effects.UNKNOWN_WEAPON)
const BLAST_MIN_PX := 12.0          # the fireball of the smallest ship on screen, pixels (tactical.BLAST_MIN_PX)
const HULL_LIGHT_MAX := 0.8        # the most a hull is lit by weapon light (tactical.HULL_LIGHT_MAX)
const LOCK_TIME := 0.35            # seconds the target brackets take to close in
const AIM_UNDER_COUNTDOWN := 18.0   # the aim under a ship counting down sits this far below her countdown
const LEADER_MIN := 10.0           # pixels: a ship's velocity leader, at rest
const LEADER_PER_WARP := 4.0       # ... and per warp factor
const INBOUND_RANGE := 9000.0      # an enemy round this close and heading for one of ours is marked as a threat
const INBOUND_CONE := 14.0         # degrees either side of dead on

var view: View
var motion: Motion
var director: Director
var picture: Dictionary = {}
var catalogue: Dictionary = {}
var now := 0.0
var show_arcs := false
var selected_ally := -1
var preview: Array = []            # the orders the line being typed would give (orders.preview), drawn as a ghost            # the ally whose standing order is drawn brighter (the fleet panel's pick)             # Q: each bank's firing arc, filled green when charged (tactical.show_arcs)
var effects: Effects                # system hits flare where the system sits (Effects.secondary)
var label_rects: Array = []        # where the names went this frame (taking stock keeps its words off them)
var keep_out: Array = []            # Rect2s of the cards over the map: names keep off them (battle/render.py)
var _aim_marks: Array = []          # this frame's aim word under the target (tactical._aim_marks)
var _counting := {}                 # ships counting down to blowing up, this frame
var scale_floor := -1.0             # the printout's top while it is open: the scale bar stands above it
var lights: Callable = func() -> Array: return []   # weapon light now (Effects.lights)
var _lights: Array = []
var _blasts: Array = []             # ships destroyed: {b (ShipBlast), world, length, fresh} (tactical.Wreck)
var _last_all := {}                 # the ships as last drawn: a ship destroyed has already left the picture
var _lit: Array = []                # [texture, transform, colour]: hulls catching weapon light, added on the glow layer
var glow: Node2D                   # engine glow, drawn added

var _trails: Dictionary = {}       # ordnance id -> PackedVector2Array of world points, newest last
var _trail_tick := -1
var _wakes: Dictionary = {}        # ship id -> Array of Vector3(x, y, cycle)
var _shapes: Dictionary = {}       # class id -> Array of [role, PackedVector2Array in hull units]
var _font: Font
var _soft: Texture2D = Art.soft(64, 0.2)
var _labels := Labels.new()
var _name_at: Dictionary = {}       # each name's drawn offset from its ship (tactical._name_at)
const NAME_GLIDE := 0.25            # [E] share of the way to its new place a name moves each frame
const NAME_SNAP := 400.0            # pixels: further than this (the view jumped) a name just goes there
var _solutions: Dictionary = {}     # contact id -> [when our seeker hit her, the window's length]
var _flicker: Dictionary = {}       # our ship id -> when she last fired through her cloak
var _cloak_flashes: Array = []      # [world point, when]: an enemy fired through his cloak
var _hail: Array = [-1, 0.0]        # [the ship on the channel, when it opened]
var _lock: Array = [-1, 0.0]        # [target id, when she was picked]
var _split: Dictionary = {}         # ships some of our banks or tubes are also locked on (split fire)
var _streaks: Array = []            # ships dropping out of warp: {from (world), ship, born, colour}
var _shimmers: Array = []           # transporters at work: {ship, born, life, appearing, looks, seed}
var _glints: Array = []             # the line of glints crossing between the two ends
var _halos: Array = []              # this frame's torpedo light, added on by the glow layer


func _ready() -> void:
	_font = Look.font("ui-medium")
	glow = Node2D.new()
	var m := CanvasItemMaterial.new()
	m.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	glow.material = m
	glow.draw.connect(_draw_glow)
	add_child(glow)


## Forget the last battle's trails and wakes.
func reset() -> void:
	_trails.clear()
	_wakes.clear()
	_trail_tick = -1


## Take a new picture (once per tick).
func show_picture(p: Dictionary) -> void:
	picture = p
	var tick := int(p.get("tick", -1))
	if tick == _trail_tick:
		return
	_trail_tick = tick
	var ord: Dictionary = p.get("ordnance", {})
	for id: String in _trails.keys():
		if not ord.has(id):
			_trails.erase(id)
	for id: String in ord:
		var o: Dictionary = ord[id]
		var t: PackedVector2Array = _trails.get(id, PackedVector2Array())
		t.append(Vector2(o["x"], o["y"]))
		if t.size() > TRAIL_TICKS:
			t = t.slice(t.size() - TRAIL_TICKS)
		_trails[id] = t


func _process(delta: float) -> void:
	for i in range(_blasts.size() - 1, -1, -1):
		ShipBlast.update(_blasts[i]["b"], delta)
		if float(_blasts[i]["b"]["t"]) >= ShipBlast.LIFE:
			_blasts.remove_at(i)
	queue_redraw()
	glow.queue_redraw()


## Engine wakes: where each ship has just been, longer the faster she goes (tactical._trails).
func _wake(id: int, s: Dictionary, cycle: float) -> PackedVector2Array:
	var pts: Array = _wakes.get(id, [])
	if not pts.is_empty() and cycle < (pts[-1] as Vector3).z:
		pts.clear()
	var w: Vector2 = s["world"]
	if pts.is_empty() or cycle - (pts[-1] as Vector3).z >= WAKE_POINT:
		pts.append(Vector3(w.x, w.y, cycle))
	var span := 1.0 + 0.8 * absf(float(s["warp"]))
	while not pts.is_empty() and cycle - (pts[0] as Vector3).z > span:
		pts.pop_front()
	_wakes[id] = pts
	var out := PackedVector2Array()
	for q: Vector3 in pts:
		out.append(view.to_screen(q.x, q.y))
	out.append(s["at"])
	return out


# ------------------------------------------------------------------ what the map holds, for the other layers

## Every ship to draw: id -> {at (screen), course, cls, name, colour, own, length, seen}.
func ships() -> Dictionary:
	var out := {}
	if picture.is_empty():
		return out
	var side := int(picture.get("side", 0))
	var player := int(picture.get("player", -1)) if picture.get("player") != null else -1
	var own: Dictionary = picture.get("own", {})
	for id: String in own:
		var s: Dictionary = own[id]
		if not bool(s.get("alive", true)) or not bool(s.get("exists", true)):
			continue
		var at: Variant = motion.at("own:" + id, now)
		if at == null:
			continue
		var w: Vector3 = at
		out[int(id)] = {"world": Vector2(w.x, w.y), "at": view.to_screen(w.x, w.y), "course": w.z,
			"cls": s.get("cls", ""), "name": s.get("label", s.get("name", "")), "own": true, "seen": true,
			"lines": s.get("lines", []), "aboard_hive": bool(s.get("aboard_hive", false)),
			"colour": Look.FRIEND if int(id) == player else Look.ALLY, "length": _length(str(s.get("cls", ""))),
			"warp": float(s.get("warp", 0.0)), "cloaked": bool(s.get("cloaked", false)), "faction": s.get("faction", "")}
	var contacts: Dictionary = picture.get("contacts", {})
	for id: String in contacts:
		var v: Dictionary = contacts[id].get("view", {})
		var at: Variant = motion.at("contact:" + id, now)
		if at == null or out.has(int(id)):
			continue
		var w: Vector3 = at
		var known := bool(v.get("identified", false))
		var friendly: bool = v.get("side") != null and int(v["side"]) == side
		var colour: Color = (Look.ALLY if friendly else Look.HOSTILE) if known else Look.UNKNOWN
		var cls: String = str(v.get("cls", "")) if v.get("cls") != null else ""
		var label: String = str(v.get("label", "")) if known else "#" + id
		if bool(v.get("visible", false)) and float(v.get("haze", 0.0)) > 0.0 or bool(v.get("exhaust", false)):
			label = "~" + label                  # where she is, roughly (tactical._contact_label)
		out[int(id)] = {"world": Vector2(w.x, w.y), "at": view.to_screen(w.x, w.y), "course": w.z, "cls": cls,
			"name": label, "own": false, "seen": bool(v.get("visible", true)), "colour": colour,
			"length": _length(cls), "warp": float(v.get("warp", 0.0)), "cloaked": bool(v.get("cloaked_hint", false)),
			"faction": cls.split(".")[0] if cls != "" else "", "note": contacts[id].get("note"),
			"exhaust": bool(v.get("exhaust", false)), "haze": float(v.get("haze", 0.0)),
			"uncertainty": float(v.get("uncertainty", 0.0)), "solution": float(v.get("solution", 0.0)),
			"hive": known and bool(contacts[id].get("is_hive", false)), "dormant": float(contacts[id].get("dormant", 0.0)),
			"adaptation": contacts[id].get("adaptation", {})}
	return out


## The class whose art she wears: a class built on another's hull wears that hull's (tactical._placed).
func _art_id(cls: String) -> String:
	var hull: Variant = catalogue.get("classes", {}).get(cls, {}).get("hull")
	return str(hull.get("class_id", cls)) if hull is Dictionary else cls


func _length(cls: String) -> float:
	var classes: Dictionary = catalogue.get("classes", {})
	if cls != "" and classes.has(cls):
		var hull: Variant = classes[cls].get("hull")
		if hull is Dictionary:
			return float(hull.get("length", 200.0))
	return 200.0


# ------------------------------------------------------------------ drawing

func _draw() -> void:
	if picture.is_empty():
		return
	_lights = lights.call()
	for w: Dictionary in _blasts:
		_lights.append(ShipBlast.light(w["b"], _blast_at(w), _blast_scale(w)))
	_lit.clear()
	_draw_grid()
	var all := ships()
	_last_all = all
	var cycle := float(picture.get("tick", 0)) / 10.0
	for id: int in _wakes.keys():
		if not all.has(id):
			_wakes.erase(id)
	for id: int in all:
		var s: Dictionary = all[id]
		if bool(s["seen"]) and not bool(s["cloaked"]):
			_draw_wake(_wake(id, s, cycle), s)
	var target := _target()
	var player := int(picture["player"]) if picture.get("player") != null else -1
	_split.clear()
	for t: String in picture.get("own", {}).get(str(player), {}).get("split_locks", {}):
		if int(t) != target:
			_split[int(t)] = true
	_draw_plasma()
	_draw_links(all, player)
	_draw_ordnance()
	if target >= 0 and all.has(target) and all.has(player):
		_dashes(all[player]["at"], all[target]["at"], 6.0, 6.0, Look.dim(Look.HOSTILE, 0.75))   # tactical: 6 on, 6 off
	var tag: Variant = _draw_ranges(all.get(player)) if all.has(player) else null
	var grouped := _group(all, {target: true, player: true})
	_aim_marks.clear()
	for id: int in all:
		_draw_ship(id, all[id], id == target, id == player)
	for w: Dictionary in _blasts:            # ships blown apart: the burning pieces of her hull (tactical._fire)
		ShipBlast.draw_pieces(self, w["b"], _blast_at(w), _blast_scale(w))
	_draw_countdowns()
	var moods := Moods.marks(picture, view, motion, now, target)
	var waves := _draw_moods(moods, all, player)
	_draw_mission(all)
	# names (and the WEAPONS OUT under one) keep off the cards, the mood marks and the aim word under the target
	var named := _draw_names(all, grouped, target, player, Moods.rects(moods) + waves + keep_out + _aim_marks)
	label_rects = named
	_draw_orders(all, player)
	if tag != null:
		_draw_range_tag(tag, named)
	_draw_scale()


## Tractor beams, and each ally's standing order as a faint dashed line to whoever it concerns (tactical._links).
func _draw_links(all: Dictionary, player: int) -> void:
	var own: Dictionary = picture.get("own", {})
	for sid: String in own:
		var s: Dictionary = own[sid]
		var id := int(sid)
		if not all.has(id):
			continue
		var a: Vector2 = all[id]["at"]
		if s.get("tractor_target") != null and all.has(int(s["tractor_target"])):
			_tractor(a, all[int(s["tractor_target"])]["at"], Look.SHIELD)
		if id == player or not s.get("ally_order") is Dictionary:
			continue
		var st: Dictionary = s["ally_order"]
		var bright := 0.95 if id == selected_ally else 0.5
		var move: Variant = st.get("move_target")
		if move != null and not str(st.get("movement", "")) in ["", "<null>", "course", "run", "withdraw", "stop"] \
				and st.get("movement") != null and all.has(int(move)):
			_dashes(a, all[int(move)]["at"], 3.0, 7.0, Look.dim(Look.ALLY, bright))
		if st.get("target") != null and all.has(int(st["target"])):
			_dashes(a, all[int(st["target"])]["at"], 3.0, 7.0, Look.dim(Look.HOSTILE, bright * 0.8))


## A tractor beam: a soft band with a bright core, widening toward the held ship.
func _tractor(a: Vector2, b: Vector2, col: Color) -> void:
	var l := a.distance_to(b)
	if l < 1.0:
		return
	var n := (b - a).orthogonal() / l
	for spec: Array in [[7.0, 40.0], [4.0, 70.0]]:
		var w := float(spec[0])
		draw_colored_polygon(PackedVector2Array([a + n * w * 0.4, b + n * w, b - n * w, a - n * w * 0.4]),
			Look.wash(col, float(spec[1]) / 255.0))
	draw_line(a, b, Look.wash(col, 200.0 / 255.0), 1.0)


## A line of `on`-pixel dashes with `off`-pixel gaps (tactical._dashed).
func _dashes(a: Vector2, b: Vector2, on: float, off: float, col: Color) -> void:
	var l := a.distance_to(b)
	if l < 1.0:
		return
	var u := (b - a) / l
	var d := 0.0
	while d < l:
		var e := minf(l, d + on)
		draw_line(a + u * d, a + u * e, col, 1.0)
		d = e + off


## Warp plasma: the trails our sensors can follow, ours the enemy can, the seekers hunting along them, and the
## shiver where an enemy fired from his cloak (tactical._plasma).
func _draw_plasma() -> void:
	var tick := float(picture.get("tick", 0))
	var life := float(catalogue.get("plasma_life", 30.0)) * float(catalogue.get("rules", {}).get("ticks_per_cycle", 10))
	var seen: Dictionary = {}
	for pair: Array in [[picture.get("plasma", {}), false], [picture.get("venting", {}), true]]:
		var trails: Dictionary = pair[0]
		for sid: String in trails:
			var points: Dictionary = trails[sid]
			var keys: Array = points.keys()
			keys.sort_custom(func(a: String, b: String) -> bool: return float(a) < float(b))
			var pts: Array = []
			var screen := PackedVector2Array()
			for key: String in keys:
				var q: Array = points[key]
				var at := view.to_screen(float(q[0]), float(q[1]))
				pts.append(Vector3(at.x, at.y, maxf(0.0, 1.0 - (tick - float(q[2])) / life)))
				screen.append(at)
			if not bool(pair[1]):
				seen[sid] = screen
			Stealth.plasma_trail(self, pts, now, int(sid), bool(pair[1]))
	var ord: Dictionary = picture.get("ordnance", {})
	for id: String in ord:
		var o: Dictionary = ord[id]
		if o.get("follow") == null:
			continue
		var at: Variant = motion.at("ordnance:" + id, now)
		if at != null:
			Stealth.scent(self, seen.get(str(int(o["follow"])), PackedVector2Array()), view.to_screen((at as Vector3).x, (at as Vector3).y), now)
	_cloak_flashes = _cloak_flashes.filter(func(f: Array) -> bool: return now - float(f[1]) < Stealth.FLICKER)
	for f: Array in _cloak_flashes:
		var w: Vector2 = f[0]
		Stealth.fire_flash(self, view.to_screen(w.x, w.y), maxf(14.0, 60.0 * Art.hull_k(300.0, view.zoom)), now - float(f[1]))


## Warp streaks and transporter shimmer, on the added layer; each rides along with her ship.
func _draw_transits() -> void:
	var all := ships()
	_streaks = _streaks.filter(func(st: Dictionary) -> bool: return now - float(st["born"]) < Transits.STREAK_LIFE)
	for st: Dictionary in _streaks:
		if all.has(int(st["ship"])):
			var w: Vector2 = st["from"]
			Transits.streak(glow, view.to_screen(w.x, w.y), all[int(st["ship"])]["at"], st["colour"], now - float(st["born"]))
	_shimmers = _shimmers.filter(func(sh: Dictionary) -> bool: return now - float(sh["born"]) < float(sh["life"]))
	for sh: Dictionary in _shimmers:
		if all.has(int(sh["ship"])):
			var s: Dictionary = all[int(sh["ship"])]
			Transits.shimmer(glow, s["at"], float(s["length"]) * view.zoom, now - float(sh["born"]), float(sh["life"]),
				bool(sh["appearing"]), sh["looks"][0], sh["looks"][1], int(sh["seed"]), now, _soft)
	_glints = _glints.filter(func(g: Dictionary) -> bool: return now - float(g["born"]) < 1.2)
	for g: Dictionary in _glints:                 # ten glints crossing, each a moment after the last
		var a: Vector2 = g["from"]
		var b: Vector2 = g["to"]
		for k in 10:
			var t := (k + 0.5) / 10.0
			var age := now - float(g["born"]) - 0.15 - 0.4 * t
			if age < 0.0 or age > 0.5:
				continue
			var w := a.lerp(b, t)
			glow.draw_circle(view.to_screen(w.x, w.y), 1.5, Color(g["colour"] as Color, 1.0 - age / 0.5))


## This tick's events the map itself marks: a ship firing through her cloak (tactical, CloakFlash).
## A ship destroyed: where we last saw her blows apart, her art torn into burning pieces (tactical._wreck).
func _wreck(id: int) -> Variant:
	var seen: Variant = _last_all.get(id)
	if seen == null:
		return null
	var s: Dictionary = seen
	var length := float(s["length"])
	var k0 := Art.hull_k(length, view.zoom)
	var cls := str(s["cls"])
	var tex: Texture2D = Art.sprite(_art_id(cls), float(s["course"])) if cls != "" and k0 >= SPRITE_MIN_K else null
	var tex_scale := Art.sprite_scale(_art_id(cls), length, k0) if tex != null else 1.0
	var w := {"b": ShipBlast.start(maxf(BLAST_MIN_PX, 30.0 * k0), randi(), tex, tex_scale, float(s["course"])),
		"world": s["world"], "length": length}
	_blasts.append(w)
	return w


func _blast_at(w: Dictionary) -> Vector2:
	return view.to_screen((w["world"] as Vector2).x, (w["world"] as Vector2).y)


func _blast_scale(w: Dictionary) -> float:
	return maxf(BLAST_MIN_PX, 30.0 * Art.hull_k(float(w["length"]), view.zoom)) / float(w["b"]["R"])


## Where one of a ship's systems sits, pixels from her centre on screen, as her art is drawn (tactical._spot);
## null when we don't know her class.
func _system_spot(s: Dictionary, sid: String) -> Variant:
	var cls := str(s["cls"])
	if cls == "":
		return null
	for lay: Dictionary in catalogue.get("layouts", {}).get(cls, []):
		if str(lay.get("sid", "")) == sid:
			var pos: Array = lay["pos"]
			var a := deg_to_rad(float(s["course"]))
			var w := Vector2(float(pos[0]) * cos(a) + float(pos[1]) * sin(a), -float(pos[0]) * sin(a) + float(pos[1]) * cos(a))
			return Vector2(w.x, -w.y) * Art.hull_k(float(s["length"]), view.zoom)
	return null


func take(events: Array) -> void:
	var own: Dictionary = picture.get("own", {})
	var all := ships()
	var fresh := []
	for e: Dictionary in events:
		var kind := str(e.get("kind", ""))
		if kind == "ShipStatusChanged" and str(e.get("status", "")) == "destroyed":
			var w: Variant = _wreck(int(e["ship_id"]))
			if w != null:
				fresh.append(w)
		elif kind == "Detonation" and str(e.get("source", "")) in ["ship", "destruct"] and not fresh.is_empty():
			var at := Vector2(float(e["x"]), float(e["y"]))     # where she really was: sensors may only have had it roughly
			var best: Dictionary = fresh[0]
			for w: Dictionary in fresh:
				if (w["world"] as Vector2).distance_to(at) < (best["world"] as Vector2).distance_to(at):
					best = w
			best["world"] = at
			fresh.erase(best)
	for e: Dictionary in events:
		var kind := str(e.get("kind", ""))
		if kind == "SubsystemDamaged" and float(e.get("damage", 0)) > 0.0 and all.has(int(e["ship_id"])) \
				and bool(all[int(e["ship_id"])]["seen"]) and effects != null:
			effects.secondary(int(e["ship_id"]), _system_spot(all[int(e["ship_id"])], str(e["sid"])), bool(e.get("destroyed", false)))
		if kind == "ShipArrived" and all.has(int(e["ship_id"])):
			var s: Dictionary = all[int(e["ship_id"])]
			var o: Array = e.get("origin", [0.0, 0.0])
			_streaks.append({"from": Vector2(float(o[0]), float(o[1])), "ship": int(e["ship_id"]), "born": now,
				"colour": (Look.FRIEND if bool(s["own"]) else Look.HOSTILE).lerp(Color.WHITE, 0.3)})
		elif kind == "Beamed" and all.has(int(e["ship_id"])) and all.has(int(e["target"])):
			var race := str(all[int(e["ship_id"])].get("faction", "federation"))
			var looks: Array = Transits.SHIMMER.get(race, Transits.SHIMMER["federation"])
			var seed := randi()
			_shimmers.append({"ship": int(e["ship_id"]), "born": now, "life": 1.3, "appearing": false, "looks": looks, "seed": seed})
			_shimmers.append({"ship": int(e["target"]), "born": now + 0.45, "life": 2.2, "appearing": true, "looks": looks, "seed": seed + 1})
			var a: Vector2 = all[int(e["ship_id"])]["world"]
			var b: Vector2 = all[int(e["target"])]["world"]
			_glints.append({"from": a, "to": b, "born": now, "colour": looks[1]})
	for e: Dictionary in events:
		if str(e.get("kind", "")) == "CloakFlash":
			if own.has(str(int(e["ship_id"]))):
				_flicker[int(e["ship_id"])] = now
			else:
				_cloak_flashes.append([Vector2(float(e["x"]), float(e["y"])), now])


## The officers' intent, the captain's standing orders and the ghost of the line being typed (render.py order).
func _draw_orders(all: Dictionary, player: int) -> void:
	if not all.has(player):
		return
	var me: Vector2 = all[player]["at"]
	var ship: Dictionary = picture.get("own", {}).get(str(player), {})
	var session: Dictionary = picture.get("session", {})
	var where := func(sid: Variant) -> Variant:   # a ship's screen point, if we can see her (order_marks._pos)
		if sid == null or not all.has(int(sid)):
			return null
		var s: Dictionary = all[int(sid)]
		return s["at"] if bool(s["own"]) or bool(s["seen"]) else null
	var names := {}
	var officers: Dictionary = session.get("officers", {})
	for station: String in officers:          # by station; the officers' activity names them by their own id
		var o: Dictionary = officers[station]
		names[str(o.get("id", station))] = str(o.get("name", station))
	var incoming: Array = []
	var ord: Dictionary = picture.get("ordnance", {})
	for oid: Variant in ship.get("incoming", []):
		if ord.has(str(int(oid))):
			incoming.append(ord[str(int(oid))])
	var rules: Dictionary = catalogue.get("rules", {})
	OrderMarks.draw_intent(self, session.get("activity", []), ship, me, view, picture,
		float(rules.get("units_per_warp", 100.0)), float(rules.get("ticks_per_cycle", 10)), names, where, incoming)
	if bool(session.get("prefs", {}).get("map_orders", true)):
		OrderMarks.draw_orders(self, ship, me, view.zoom, where)
	OrderMarks.draw_preview(self, preview, me, now, where)


## The enemy captains' moods, and the rings of a channel being opened (comms_view.draw_map).
func _draw_moods(moods: Array, all: Dictionary, player: int) -> Array:
	var comms: Variant = picture.get("session", {}).get("comms")
	var focus := int(comms["focus"]) if comms is Dictionary and comms.get("focus") != null else -1
	if focus != int(_hail[0]):
		_hail = [focus, now]                 # a channel's rings start when it first appears in the picture
	var hailing := false
	var ours := true                     # who made the call: the wave runs from the one who spoke
	if comms is Dictionary:
		for ch: Dictionary in comms.get("channels", []):
			if int(ch.get("channel", {}).get("ship_id", -2)) == focus:
				hailing = str(ch["channel"].get("status", "")) == "hailing"
				var said: Array = ch["channel"].get("lines", [])
				ours = hailing or (not said.is_empty() and str(said[-1][0]) == "us")
	var them: Variant = all[focus]["at"] if all.has(focus) and bool(all[focus]["seen"]) else null
	var me: Variant = all[player]["at"] if all.has(player) else null
	return Moods.draw(self, moods, now, me if focus >= 0 else null, them, float(_hail[1]), hailing, ours)


## A ship about to go up: how far the blast will reach (tactical._countdowns).
func _draw_countdowns() -> void:
	var contacts: Dictionary = picture.get("contacts", {})
	_counting.clear()
	for c: Dictionary in picture.get("countdowns", []):
		_counting[int(c["ship"])] = true
		if c.get("x") == null or c.get("y") == null:
			continue
		var reach := float(c.get("radius", 0.0))
		var at := view.to_screen(float(c["x"]), float(c["y"]))
		if not view.rect.grow((reach + 100.0) * view.zoom + 60.0).has_point(at):
			continue
		var hive := bool(contacts.get(str(int(c["ship"])), {}).get("is_hive", false))
		HiveMarks.critical_ring(self, at, reach * view.zoom, float(c.get("left", 0.0)), now,
			"CORE CRITICAL" if hive else "SELF-DESTRUCT")


## Our weapons' range as a dashed ring, our sensors' reach as a faint one, and with Q each bank's arc
## (tactical._ranges). Gives back where 'phaser' goes by the ring, or null when the ring isn't drawn.
func _draw_ranges(me: Variant) -> Variant:
	var own: Dictionary = picture.get("own", {}).get(str(int(picture["player"])), {})
	var cls: Dictionary = catalogue.get("classes", {}).get(str(own.get("cls", "")), {})
	if me == null or own.is_empty() or cls.is_empty():
		return null
	var c: Vector2 = me["at"]
	var rr := float(cls.get("banks_range", 0.0)) * view.zoom
	var tag: Variant = null
	if rr > 12.0 and rr < 4000.0:
		_dashed_circle(c, rr, Look.wash(Look.FRIEND, PHASER_RING_ALPHA))   # translucent: shows over the gas
		tag = c + Vector2(rr * 0.707 + 4.0, -rr * 0.707 - 6.0)
	var sr := float(own.get("sensor_range", 0.0)) * view.zoom
	if sr > 12.0 and sr < 6000.0:
		draw_arc(c, sr, 0.0, TAU, maxi(32, int(sr / 4.0)), Look.wash(Look.FRIEND, RING_ALPHA), 1.0, true)
	if show_arcs and rr > 12.0:
		var full := float(cls.get("banks_charge", 0.0)) - 1e-6
		var systems: Dictionary = own.get("systems", {})
		for sid: String in systems:
			var b: Dictionary = systems[sid]
			if b.get("kind") != "phaser" or b.get("arc") == null:
				continue
			var arc: Array = b["arc"]
			var w := float(arc[1])
			if w >= 359.0:
				continue
			var mid := float(arc[0]) + float(me["course"])
			var pts := PackedVector2Array([c])
			for k in 13:
				var a := deg_to_rad(mid - w / 2.0 + w * k / 12.0)
				pts.append(c + Vector2(sin(a), -cos(a)) * rr)
			var col: Color = Look.GOOD if float(b.get("charge", 0.0)) >= full else Look.CAUTION
			draw_colored_polygon(pts, Look.wash(col, 18.0 / 255.0))
			pts.append(c)
			draw_polyline(pts, Look.wash(col, 60.0 / 255.0), 1.0, true)
	return tag


## 'phaser' by the range ring, unless a ship's name is already there (tactical._range_label).
func _draw_range_tag(at: Vector2, named: Array) -> void:
	var font := Look.font("ui")
	var box := Rect2(at, Vector2(font.get_string_size("phaser", HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x, 14))
	for r: Rect2 in named:
		if r.intersects(box):
			return
	draw_string(font, at + Vector2(0, font.get_ascent(10)), "phaser", HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Look.dim(Look.FRIEND, 0.85))


## A ring of short dashes, every other segment drawn (tactical._dashed_circle).
func _dashed_circle(c: Vector2, r: float, col: Color) -> void:
	var n := clampi(int(r / 6.0), 16, 120)
	for i in range(0, n, 2):
		draw_arc(c, r, TAU * i / n, TAU * (i + 1) / n, 4, col, 1.0, true)


## Every name, placed so none covers another name or another ship (world/labels.gd, as ui/labels.py).
func _draw_names(all: Dictionary, grouped: Dictionary, target: int, player: int, keep_out: Array = []) -> Array:
	var names: Dictionary = grouped["names"]
	var reach: Dictionary = grouped["reach"]
	var me: Variant = all[player]["at"] if all.has(player) else null
	var asks: Array = []
	var hulls: Array = []
	for id: int in all:
		var s: Dictionary = all[id]
		var p: Vector2 = s["at"]
		var half := maxf(Art.hull_k(float(s["length"]), view.zoom) * 45.0, 14.0)
		hulls.append([id, p.x, p.y, half])
		var name: String = names.get(id, "")
		if name == "" or bool(s.get("aboard_hive", false)):   # a shuttle latched to the hive ship: no name
			continue
		var w := _font.get_string_size(name, HORIZONTAL_ALIGNMENT_LEFT, -1, NAME_SIZE).x
		var note: Variant = s.get("note")
		var tall := 26.0 if note is Dictionary else 14.0
		if note is Dictionary:
			w = maxf(w, minf(240.0, _note_font(note).get_string_size(str(note["words"]), HORIZONTAL_ALIGNMENT_LEFT,
				-1, NOTE_SIZE).x))
		var ours := id == player
		if bool(s["own"]):                  # the lines under one of ours: room is kept for each (tactical._own_ship_label)
			var rows := 0
			for line: Dictionary in s.get("lines", []):
				rows += 0 if bool(line.get("inline", false)) else 1
				if str(line["tone"]) == "faint":
					w = maxf(w, minf(200.0, _note_font(line).get_string_size(str(line["words"]), HORIZONTAL_ALIGNMENT_LEFT, -1, NOTE_SIZE).x))
			tall = 14.0 + 12.0 * rows
			if ours:
				w = maxf(w, 90.0)
		var rank := 0.0 if ours else (1.0 if id == target else 2.0 + (p.distance_to(me) / 1e5 if me != null else 0.0))
		asks.append(Labels.ask(id, p, half + 4.0, w, tall, rank, ours or id == target, reach.get(id)))
	var spots := _labels.place(asks, view.rect, hulls, keep_out)   # the cards and the captains' mood marks
	var ascent := _font.get_ascent(NAME_SIZE)
	var glide := {}
	for id: int in spots:
		var s: Dictionary = all[id]
		var r: Rect2 = spots[id]
		# [E] a name that changes sides glides there round its ship over a few frames instead of jumping
		var ship: Vector2 = s["at"]
		var want := r.position - ship
		var was: Variant = _name_at.get(id)
		var off := want
		if was is Vector2 and (want - (was as Vector2)).length() <= NAME_SNAP:
			off = (was as Vector2).lerp(want, NAME_GLIDE)
			var moving := Rect2(ship + off, r.size)
			for other: int in spots:
				if other != id and moving.intersects(spots[other]):
					off = want                      # gliding would cross another name: go straight there
					break
		glide[id] = off
		r = Rect2((ship + off).round(), r.size)
		var alpha := 1.0 if bool(s["seen"]) else 0.45
		if bool(s["cloaked"]):
			alpha *= 0.35
		var at := r.position + Vector2(0, ascent)
		var name: String = names[id]
		draw_string_outline(_font, at, name, HORIZONTAL_ALIGNMENT_LEFT, -1, NAME_SIZE, 4, Color(Look.BG, 0.85 * alpha))
		draw_string(_font, at, name, HORIZONTAL_ALIGNMENT_LEFT, -1, NAME_SIZE, Color(s["colour"] as Color, alpha))
		if bool(s["own"]):
			_draw_own_lines(s, at, id == selected_ally)
		var note: Variant = s.get("note")
		if note is Dictionary:      # the line under her name: a firing solution, lost, what is out (core/map_words.py)
			var room := view.rect.end.x - 4.0 - r.position.x
			draw_string(_note_font(note), at + Vector2(0, 14), str(note["words"]), HORIZONTAL_ALIGNMENT_LEFT, room,
				NOTE_SIZE, Color(Look.note_tone(str(note["tone"])), alpha if bool(s["seen"]) else 1.0))
	_name_at = glide
	return spots.values()


## The lines under one of our ships' names, as the game words them (ShipFeed.lines, core/map_words.own_lines).
func _draw_own_lines(s: Dictionary, at: Vector2, selected: bool) -> void:
	var y := at.y
	var x := at.x
	for line: Dictionary in s.get("lines", []):
		if bool(line.get("inline", false)):
			x += 8.0
		else:
			y += 12.0 + (2.0 if y == at.y else 0.0)
			x = at.x
		var tone := str(line["tone"])
		var c: Color = Look.TEXT_DIM if tone == "faint" and selected else _own_tone(tone)
		var font := _note_font(line)
		var words := str(line["words"])
		draw_string(font, Vector2(x, y), words, HORIZONTAL_ALIGNMENT_LEFT, view.rect.end.x - 4.0 - x, NOTE_SIZE, c)
		x += font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, NOTE_SIZE).x


## The map's colour for a tone of the lines under our ships' names (tactical._own_tone).
static func _own_tone(tone: String) -> Color:
	match tone:
		"dim": return Color8(164, 177, 199)      # MAP_DIM: quiet, still clear on the gas
		"cloak": return Stealth.CLOAK
		"exhaust": return Look.EXHAUST
		"faint": return Look.TEXT_FAINT
		"alert": return Look.ALERT
		"hive": return Look.HIVE
	return Look.TEXT


func _note_font(note: Dictionary) -> Font:
	match str(note.get("weight", "regular")):
		"semibold": return Look.font("ui-semibold")
		"medium": return Look.font("ui-medium")
		"mono": return Look.font("mono")
	return Look.font("ui")


## Ships close together on screen share one name, "Gargoyle (DR)  +8"; the target and our own ship always keep
## theirs (tactical._group_labels). Returns {names: id -> the name to write, reach: id -> its group's right edge}.
func _group(all: Dictionary, keep: Dictionary) -> Dictionary:
	var order: Array = all.keys()
	order.sort_custom(func(a: int, b: int) -> bool:
		var ka := 0 if keep.has(a) else 1
		var kb := 0 if keep.has(b) else 1
		return ka < kb if ka != kb else a < b)
	var placed: Array = []          # [named id, screen point]
	var more := {}
	var reach := {}                 # a group's named ship -> screen x of its right-most ship (its name goes past it)
	for id: int in order:
		var p: Vector2 = all[id]["at"]
		var near := -1
		if not keep.has(id) and bool(all[id]["seen"]):     # only ships in sight share a name (tactical._group_labels)
			for q: Array in placed:
				if not keep.has(q[0]) and bool(all[q[0]]["seen"]) and (q[1] as Vector2).distance_to(p) < LABEL_GROUP_PX:
					near = q[0]
					break
		if near >= 0:
			more[near] = int(more.get(near, 0)) + 1
			reach[near] = maxf(float(reach.get(near, p.x)), p.x)
			placed.append([near, p])
		else:
			placed.append([id, p])
			more[id] = int(more.get(id, 0))
	var out := {}
	for id: int in more:
		var n := int(more[id])
		out[id] = str(all[id]["name"]) + ("  +%d" % n if n > 0 else "")
	return {"names": out, "reach": reach}


func _draw_wake(path: PackedVector2Array, s: Dictionary) -> void:
	var warp := absf(float(s["warp"]))
	if warp < 0.2 or path.size() < 2:
		return
	var n := path.size() - 1
	var strength := minf(1.0, 0.35 + warp / 10.0)
	var c: Color = (s["colour"] as Color).lerp(Color8(235, 240, 255), 0.35)
	for band in WAKE_BANDS:
		var lo := n * band / WAKE_BANDS
		var hi := n * (band + 1) / WAKE_BANDS
		var alpha := 95.0 / 255.0 * strength * pow(float(band + 1) / WAKE_BANDS, 1.5)
		if hi > lo and alpha > 0.012:
			draw_polyline(path.slice(lo, hi + 1), Look.wash(c, alpha), 2.0 if band == WAKE_BANDS - 1 else 1.0, true)


## A scale bar at the foot of the map: the first round distance at least 70 pixels long (tactical._scale_bar).
func _draw_scale() -> void:
	var units := 50000
	for u: int in [500, 1000, 2000, 5000, 10000, 20000, 50000]:
		if u * view.zoom >= 70.0:
			units = u
			break
	var px := units * view.zoom
	var at := Vector2(view.rect.position.x + 16, view.rect.end.y - 18 if scale_floor < 0.0 else scale_floor - 12.0)
	draw_line(at, at + Vector2(px, 0), Look.TEXT_DIM, 1.0)
	draw_line(at + Vector2(0, -4), at + Vector2(0, 2), Look.TEXT_DIM, 1.0)
	draw_line(at + Vector2(px, -4), at + Vector2(px, 2), Look.TEXT_DIM, 1.0)
	draw_string(Look.font("mono"), at + Vector2(px + 6, 4), StatusBar._thousands(units), HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Look.TEXT_DIM)


func _target() -> int:
	var player: Variant = picture.get("player")
	if player == null:
		return -1
	var me: Dictionary = picture.get("own", {}).get(str(int(player)), {})
	var t: Variant = me.get("target")
	return int(t) if t != null else -1


func _draw_grid() -> void:
	var r := view.rect
	var raw := GRID_TARGET_PX / view.zoom
	var step := pow(10.0, floorf(log(raw) / log(10.0)))
	for m: float in [1.0, 2.0, 5.0, 10.0]:
		if step * m >= raw:
			step *= m
			break
	var tl := view.to_world(r.position)
	var br := view.to_world(r.end)
	var x := floorf(tl.x / step) * step
	while x <= br.x:
		var sx := view.to_screen(x, 0).x
		var major := is_zero_approx(fmod(absf(x), step * 5.0))
		draw_line(Vector2(sx, r.position.y), Vector2(sx, r.end.y), Look.GRID_MAJOR if major else Look.GRID, 1.0)
		x += step
	var y := floorf(br.y / step) * step
	while y <= tl.y:
		var sy := view.to_screen(0, y).y
		var major := is_zero_approx(fmod(absf(y), step * 5.0))
		draw_line(Vector2(r.position.x, sy), Vector2(r.end.x, sy), Look.GRID_MAJOR if major else Look.GRID, 1.0)
		y += step


func _draw_ship(id: int, s: Dictionary, targeted: bool, ours: bool) -> void:
	var p: Vector2 = s["at"]
	if not view.rect.grow(80).has_point(p):
		return
	var colour: Color = s["colour"]
	var k := Art.hull_k(float(s["length"]), view.zoom)
	var px := k * 100.0
	var course := float(s["course"])
	var own := bool(s["own"])
	var seen := bool(s["seen"])
	var cls := str(s["cls"])
	var warp := absf(float(s["warp"]))
	if warp > 0.05 and (own or seen):       # a short line ahead of her bow, longer the faster she goes
		var dir := Vector2(sin(deg_to_rad(course)), -cos(deg_to_rad(course)))
		var b := 56.0 * k
		draw_line(p + dir * b, p + dir * (b + LEADER_MIN + LEADER_PER_WARP * minf(warp, 9.0)), Look.dim(colour, 0.5 if own else 0.45), 1.0)
	if own:
		_draw_own(id, s, p, k, course, ours)
		return
	var alpha := 1.0 if seen else 0.45
	var rad := 10.0                          # the radius her marks keep clear of (tactical._contact_art)
	var tex: Texture2D = null
	if cls == "":
		_draw_unknown(p, Color(colour, alpha))
	else:
		tex = Art.sprite(_art_id(cls), course) if seen and k >= SPRITE_MIN_K else null
		if tex != null:
			_draw_sprite(tex, cls, s, p, course, k, Color(1, 1, 1, alpha))
		elif not bool(s["exhaust"]):          # placed only by her plasma: no outline, only the fix
			_draw_hull(cls, p, course, k, colour, (0.22 if seen else 0.08), alpha)
		if seen and (tex != null or not bool(s["exhaust"])) and k >= WRECK_MIN_K:
			_draw_wrecks(id, p, course, k)
		rad = 62.0 * k + 4.0 if tex != null else 40.0 * k
	if bool(s.get("hive", false)) and seen:
		if float(s["dormant"]) > 0.0:
			HiveMarks.dormant_veil(self, p, rad, float(s["dormant"]), now)
		else:
			var adapt: Dictionary = s["adaptation"]
			HiveMarks.adaptation_rings(self, p, rad, float(adapt.get("phaser", 0.0)), float(adapt.get("torpedo", 0.0)), now)
	var solution := float(s["solution"])
	if solution > 0.0:
		var lock: Array = _solutions.get(id, [-10.0, solution])
		if solution > float(lock[1]) + 0.5 or not _solutions.has(id):
			lock = [now, solution]           # a fresh hit from our seeker: the window opens
			_solutions[id] = lock
		Stealth.firing_solution(self, p, rad, solution, maxf(float(lock[1]), solution), now - float(lock[0]), now)
	else:
		_solutions.erase(id)
	if bool(s["exhaust"]):
		Stealth.exhaust_fix(self, p, maxf(rad + 10.0, minf(180.0, float(s["uncertainty"]) * view.zoom)), now, id)
	elif not seen:
		_dashed_ring(p, rad + 6.0, 8, Look.dim(colour, 0.8))
	elif float(s["haze"]) > 0.0:             # beyond rated sensor range: how far off her reported place may be
		_dashed_ring(p, maxf(rad + 6.0, float(s["uncertainty"]) * view.zoom), 12, Look.dim(colour, 0.6))
	if targeted:
		_draw_target_brackets(id, p, rad)
	elif seen and _split.has(id):
		_draw_split_brackets(p, rad)


## The target's brackets: they close in and turn when she is picked, then breathe once locked, with the system
## we aim at under them (tactical._target_brackets).
func _draw_target_brackets(id: int, p: Vector2, rad: float) -> void:
	if int(_lock[0]) != id:
		_lock = [id, now]
	var t := minf(1.0, (now - float(_lock[1])) / LOCK_TIME)
	var ease := 1.0 - pow(1.0 - t, 3.0)
	var b := rad + 10.0 + 46.0 * (1.0 - ease)
	var col := Look.BG.lerp(Look.CAUTION, 0.35 + 0.65 * ease)
	if t >= 1.0:
		col = Look.CAUTION.lerp(Color8(255, 240, 200), 0.25 * (0.5 + 0.5 * sin(now * 3.0)))
	var spin := deg_to_rad(90.0 * (1.0 - ease))
	for d: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(-1, 1), Vector2(1, 1)]:
		var c := p + (d * b).rotated(spin)
		draw_line(c, c + Vector2(-d.x * 8.0, 0).rotated(spin), col, 2.0)
		draw_line(c, c + Vector2(0, -d.y * 8.0).rotated(spin), col, 2.0)
	if t < 1.0:
		draw_arc(p, b, 0.0, TAU, 48, Look.wash(Look.CAUTION, 60.0 * (1.0 - t) / 255.0), 1.0, true)
	var me: Dictionary = picture.get("own", {}).get(str(int(picture["player"])), {}) if picture.get("player") != null else {}
	var sub: Variant = me.get("target_subsystem")
	if sub != null and str(sub) != "":
		var words := "⊕ %s" % sub
		var w := _font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x
		var below := b + 6.0               # under a countdown, if she has one: never over "CORE CRITICAL"
		if _counting.has(id):
			below = maxf(below, HiveMarks.CRITICAL_LABEL_PX + AIM_UNDER_COUNTDOWN)
		draw_string(_font, p + Vector2(-w / 2.0, below + _font.get_ascent(11)), words, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, col)
		_aim_marks.append(Rect2(p + Vector2(-w / 2.0, below), Vector2(w, _font.get_height(11))).grow_individual(2, 1, 2, 1))


## Some of our banks or tubes are locked on her too (split fire): small, still brackets in the colour of her
## letter in the Weapons panel.
func _draw_split_brackets(p: Vector2, rad: float) -> void:
	var b := rad + 10.0
	var col := Look.BG.lerp(Look.CREW, 0.7)
	for d: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(-1, 1), Vector2(1, 1)]:
		var c := p + d * b
		draw_line(c, c - Vector2(d.x * 6.0, 0), col, 1.0)
		draw_line(c, c - Vector2(0, d.y * 6.0), col, 1.0)


## Every system we know is badly hurt stays marked on her hull: a charred spot with a dull ember in it, where it
## sits, until her crews have it half mended (tactical._wrecks).
func _draw_wrecks(id: int, p: Vector2, course: float, k: float) -> void:
	var seen_: Variant = picture.get("contacts", {}).get(str(id), {}).get("seen")
	if not seen_ is Dictionary:
		return
	var r := 3.0 if k >= 1.4 else 2.0
	var systems: Dictionary = (seen_ as Dictionary).get("systems", {})
	for sid: String in systems:
		var dmg: Variant = systems[sid].get("damage")
		if dmg == null or float(dmg) < WRECK_DAMAGE:
			continue
		var pos: Array = systems[sid]["pos"]
		var a := deg_to_rad(course)
		var w := Vector2(float(pos[0]) * cos(a) + float(pos[1]) * sin(a), -float(pos[0]) * sin(a) + float(pos[1]) * cos(a))
		var at := p + Vector2(w.x, -w.y) * k
		var hash := 0
		for ch in sid.to_utf8_buffer():
			hash += ch
		var glow := 0.55 + 0.45 * sin(now * 2.3 + hash % 17)
		draw_circle(at, r + 1.0, WRECK_CHAR)
		draw_circle(at, maxf(1.0, r - 1.0), WRECK_CHAR.lerp(WRECK_EMBER, 0.45 + 0.4 * glow))


## One of ours: her heading change to come, her hull (or her shimmer under a cloak) and her shields.
func _draw_own(id: int, s: Dictionary, p: Vector2, k: float, course: float, ours: bool) -> void:
	var colour: Color = s["colour"]
	var me: Dictionary = picture.get("own", {}).get(str(id), {})
	var cls := str(s["cls"])
	var want := float(me.get("desired_course", course))
	if ours and absf(wrapf(want - course, -180.0, 180.0)) > 1.0:
		var a := deg_to_rad(want)
		draw_line(p, p + Vector2(sin(a), -cos(a)) * 50.0 * k, Look.dim(Look.CAUTION, 0.7), 1.0)
	var tex: Texture2D = Art.sprite(_art_id(cls), course) if cls != "" and k >= SPRITE_MIN_K else null
	if bool(s["cloaked"]):
		var since := now - float(_flicker.get(id, -1e9))
		var flicker := pow(maxf(0.0, 1.0 - since / Stealth.FLICKER), 2.0)
		Stealth.cloak_field(self, p, 62.0 * k, now, flicker)
		if tex != null:
			var off := Vector2(0, -Art.sprite_offset(_art_id(cls)) * k).rotated(deg_to_rad(course))
			Stealth.cloaked_art(self, tex, p + off, deg_to_rad(course), Art.sprite_scale(_art_id(cls), float(s["length"]), k), now, flicker)
		else:
			_draw_hull(cls, p, course, k, colour.lerp(Stealth.CLOAK, 0.6), 0.08 + 0.3 * flicker, 1.0)
	elif tex != null:
		_draw_sprite(tex, cls, s, p, course, k, Color.WHITE)
		var light: Variant = _light_on(p, 100.0 * k)
		if light != null:
			var scale := Art.sprite_scale(_art_id(cls), float(s["length"]), k)
			var off := Vector2(0, -Art.sprite_offset(_art_id(cls)) * k).rotated(deg_to_rad(course))
			_lit.append([tex, Transform2D(deg_to_rad(course), Vector2(scale, scale), 0.0, p + off), light])
	elif cls != "":
		_draw_hull(cls, p, course, k, colour, 0.22, 1.0)
	_draw_shields(id, p, course, 62.0 * k)


## The weapon light falling on a ship `size` pixels across at `p`: its colour, at its strength, or null
## (tactical._light_on: lights nearer count more, up to HULL_LIGHT_MAX).
func _light_on(p: Vector2, size: float) -> Variant:
	var r := 0.0
	var g := 0.0
	var b := 0.0
	var tot := 0.0
	for lt: Array in _lights:
		var d := maxf(0.0, (lt[0] as Vector2).distance_to(p) - size * 0.5)
		if d >= float(lt[1]):
			continue
		var f := float(lt[3]) * pow(1.0 - d / float(lt[1]), 2.0)
		var c: Color = lt[2]
		r += c.r * f
		g += c.g * f
		b += c.b * f
		tot += f
	if tot < 0.04:
		return null
	var amount := minf(HULL_LIGHT_MAX, tot) * 0.75
	return Color(r / tot * amount, g / tot * amount, b / tot * amount)


func _draw_sprite(tex: Texture2D, cls: String, s: Dictionary, p: Vector2, course: float, k: float, tint: Color) -> void:
	var scale := Art.sprite_scale(_art_id(cls), float(s["length"]), k)
	var off := Vector2(0, -Art.sprite_offset(_art_id(cls)) * k).rotated(deg_to_rad(course))
	draw_set_transform(p + off, deg_to_rad(course), Vector2(scale, scale))
	draw_texture(tex, -tex.get_size() / 2.0, tint)
	draw_set_transform_matrix(Transform2D.IDENTITY)


## A contact we can't yet name the class of: a diamond with a question mark (tactical._contact_art).
func _draw_unknown(p: Vector2, c: Color) -> void:
	var r := 10.0
	draw_polyline(PackedVector2Array([p + Vector2(0, -r), p + Vector2(r, 0), p + Vector2(0, r), p + Vector2(-r, 0), p + Vector2(0, -r)]), c, 1.0)
	var w := _font.get_string_size("?", HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
	draw_string(_font, p + Vector2(-w / 2.0, _font.get_ascent(12) / 2.0 - 1.0), "?", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, c)


## A ring of `n` dashes, every other one drawn (tactical._dashed_circle with seg).
func _dashed_ring(c: Vector2, r: float, n: int, col: Color) -> void:
	for i in range(0, n, 2):
		draw_arc(c, r, TAU * i / n, TAU * (i + 1) / n, 6, col, 1.0, true)


## Our ships' shields: an arc for each one that is up, bluer the stronger it is (tactical._shield_ring).
func _draw_shields(id: int, p: Vector2, course: float, r: float) -> void:
	var own: Dictionary = picture.get("own", {}).get(str(id), {})
	var systems: Dictionary = own.get("systems", {})
	var i := 0
	for sid: String in systems:
		var sys: Dictionary = systems[sid]
		if str(sys.get("kind", "")) != "shield":
			continue
		var facing: float = SHIELD_FACINGS[i % 6]
		i += 1
		if not bool(sys.get("up", false)) or bool(sys.get("destroyed", false)):
			continue
		var st := clampf(float(sys.get("effective", 100.0) if sys.get("effective") != null else 100.0) / 100.0, 0.0, 1.0)
		var c := Look.dim(Look.ALERT.lerp(Look.SHIELD, st), 0.55)
		var mid := deg_to_rad(course + facing - 90.0)
		draw_arc(p, r, mid - deg_to_rad(SHIELD_ARC), mid + deg_to_rad(SHIELD_ARC), 12, c, 2.0, true)


## A ship too small on screen for her art: her hull's silhouette from the game's hull shapes, filled and edged
## in her side's colour, nacelles a little lighter (hulls.hull_icon).
func _draw_hull(cls: String, p: Vector2, course: float, k: float, colour: Color, fill_alpha: float, alpha: float) -> void:
	var shapes := _hull_shapes(cls)
	if shapes.is_empty():
		_draw_marker(p, colour, alpha, course, true)
		return
	var fill := Look.dim(colour, minf(0.75, fill_alpha * 1.8))
	var eng := colour.lerp(Color.WHITE, 0.25)
	var rot := deg_to_rad(course)
	var placed: Array = []
	for sh: Array in shapes:
		var pts := PackedVector2Array()
		for q: Vector2 in (sh[1] as PackedVector2Array):
			pts.append(p + Vector2(q.x, -q.y).rotated(rot) * k)
		placed.append([sh[0], pts])
	for sh: Array in placed:                      # the edge: every shape in the line colour, a pixel larger
		draw_colored_polygon(_grown(sh[1], 1.0), Color(eng if sh[0] == "nacelle" else colour, alpha))
	for sh: Array in placed:                      # the body over it, so shapes that overlap show one outline
		draw_colored_polygon(sh[1], Color(Look.dim(eng, 0.45) if sh[0] == "nacelle" else fill, alpha))


func _grown(pts: PackedVector2Array, by: float) -> PackedVector2Array:
	var c := Vector2.ZERO
	for q in pts:
		c += q
	c /= maxf(1.0, pts.size())
	var out := PackedVector2Array()
	for q in pts:
		out.append(q + (q - c).normalized() * by)
	return out


func _hull_shapes(cls: String) -> Array:
	if _shapes.has(cls):
		return _shapes[cls]
	var out: Array = []
	var c: Dictionary = catalogue.get("classes", {}).get(cls, {})
	var hull: Variant = c.get("hull")
	if hull is Dictionary:
		for sh: Dictionary in (hull as Dictionary).get("shapes", []):
			var role := str(sh.get("role", "hull"))
			if role != "hull" and role != "nacelle":
				continue
			var pts := PackedVector2Array()
			if str(sh.get("kind", "")) == "poly":
				for q: Array in sh.get("points", []):
					pts.append(Vector2(q[0], q[1]))
			else:
				var ctr: Array = sh.get("center", [0, 0])
				var rad: Array = sh.get("radii", [1, 1])
				for i in 18:
					var a := TAU * i / 18.0
					pts.append(Vector2(float(ctr[0]) + cos(a) * float(rad[0]), float(ctr[1]) + sin(a) * float(rad[1])))
			if pts.size() >= 3 and Geometry2D.triangulate_polygon(pts).size() > 0:
				out.append([role, pts])
	_shapes[cls] = out
	return out


func _draw_marker(p: Vector2, colour: Color, alpha: float, course: float, seen: bool) -> void:
	var r := 7.0
	var pts := PackedVector2Array([p + Vector2(0, -r), p + Vector2(r, 0), p + Vector2(0, r), p + Vector2(-r, 0), p + Vector2(0, -r)])
	draw_polyline(pts, Color(colour, alpha), 1.5, true)
	if seen:
		var dir := Vector2.UP.rotated(deg_to_rad(course))
		draw_line(p + dir * r, p + dir * (r + 8.0), Color(colour, alpha * 0.8), 1.2, true)


func _draw_ordnance() -> void:
	var ord: Dictionary = picture.get("ordnance", {})
	var factions: Dictionary = catalogue.get("factions", {})
	var tags: Array = []                 # salvo counts already written this frame: never one over another
	_halos.clear()
	for id: String in ord:
		var o: Dictionary = ord[id]
		var at: Variant = motion.at("ordnance:" + id, now)
		if at == null:
			continue
		var w: Vector3 = at
		var p := view.to_screen(w.x, w.y)
		var probe := str(o.get("kind", "torpedo")) == "probe"
		var f: Dictionary = factions.get(str(o.get("faction", "")), {})
		if not probe and not bool(o.get("friendly", false)) and _inbound(Vector2(w.x, w.y), w.z):
			_draw_threat(p, float(o.get("prox", 0.0)))
		if not view.rect.grow(40).has_point(p):
			continue
		if probe:
			var pc: Color = _colour(f.get("torpedo_color"), Look.PROBE)
			if o.get("stop") != null or float(o.get("listening", 0.0)) > 0.0:
				if bool(o.get("friendly", false)):
					pc = Look.FRIEND             # ours in our own colour: never read as a threat
				_draw_sensor_probe(p, o, pc)
			else:
				draw_arc(p, 4.0, 0.0, TAU, 16, pc, 1.0, true)
				draw_circle(p, 1.0, pc)
			if str(o.get("code", "")) != "":
				draw_string(Look.font("mono"), p + Vector2(7, -6 + 10), str(o["code"]), HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Look.dim(pc, 0.9))
			continue
		var seeker := o.get("follow") != null
		var c: Color = Look.EXHAUST if seeker else _colour(f.get("torpedo_color"), Look.TORPEDO)
		_draw_trail(id, p, c, seeker)
		var px := Rounds.size(float(o.get("yield_", 15.0)), view.zoom)
		var col: Color = _colour(f.get("torpedo_color"), Look.TORPEDO)
		_halos.append_array(Rounds.draw(self, p, w.z, col, str(f.get("torpedo_style", "photon")), px, now, int(id),
			bool(o.get("armed", true))))
		var count := int(o.get("count", 1))
		if count > 1:                    # a salvo flying together, which anyone can count
			var tag := "×%d" % count
			var mono := Look.font("mono")
			var box := Rect2(p + Vector2(px * 2.0 + 4.0, -6.0), Vector2(mono.get_string_size(tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x, 14))
			var free := view.rect.encloses(box)
			for t: Rect2 in tags:
				free = free and not t.intersects(box)
			if free:
				draw_string(mono, box.position + Vector2(0, mono.get_ascent(10)), tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Look.dim(col, 0.9))
				tags.append(box)


## [E] A sensor probe sent to stop and listen (sim/terrain.py): a small diamond; stopped and listening, a faint ring
## shows how far it hears into the gas, fading as its listening time runs out (tactical._sensor_probe).
func _draw_sensor_probe(p: Vector2, o: Dictionary, pc: Color) -> void:
	var r := 4.5
	draw_polyline(PackedVector2Array([p + Vector2(0, -r), p + Vector2(r, 0), p + Vector2(0, r), p + Vector2(-r, 0),
		p + Vector2(0, -r)]), pc, 1.0, true)
	var listening := float(o.get("listening", 0.0))
	if listening <= 0.0:
		return
	draw_circle(p, 1.0, pc)
	var ring := PROBE_SIGHT * view.zoom
	if bool(o.get("friendly", false)) and ring >= 14.0 and ring <= maxf(view.rect.size.x, view.rect.size.y):
		var left := clampf(listening / PROBE_LISTEN, 0.0, 1.0)
		draw_arc(p, ring, 0.0, TAU, maxi(32, int(ring / 4.0)), Look.wash(pc, RING_ALPHA + 0.27 * left), 1.0, true)


## A faction's colour from the catalogue ([r, g, b] 0..255), or `fallback`.
## A ship's weapons as our side can see her: her race's phaser colour and style ("beam", "pulse" or "cutter") and
## her torpedoes' colour, for our own
## or a contact we have identified; light grey beams for one we can't (effects._shot with tactical.faction_seen).
func weapon(id: int) -> Array:
	var race := ""
	var own: Dictionary = picture.get("own", {}).get(str(id), {})
	if not own.is_empty():
		race = str(own.get("faction", ""))
	else:
		var v: Dictionary = picture.get("contacts", {}).get(str(id), {}).get("view", {})
		if bool(v.get("identified", false)) and v.get("cls") != null:
			var cls := str(v["cls"])
			race = str(catalogue.get("classes", {}).get(cls, {}).get("faction", cls.split(".")[0]))
	var f: Dictionary = catalogue.get("factions", {}).get(race, {})
	return [_colour(f.get("phaser_color"), UNKNOWN_WEAPON), str(f.get("phaser_style", "beam")),
		_colour(f.get("torpedo_color"), Look.TORPEDO)]


static func _colour(rgb: Variant, fallback: Color) -> Color:
	if rgb is Array and (rgb as Array).size() >= 3:
		return Color8(int(rgb[0]), int(rgb[1]), int(rgb[2]))
	return fallback


## The exhaust a torpedo leaves: a faint thread, fainter the older it is, and sparks that drift apart and fade
## (tactical._torp_trail). A plasma-seeker's takes the colour of the plasma it follows.
func _draw_trail(id: String, p: Vector2, c: Color, seeker: bool) -> void:
	var trail: PackedVector2Array = _trails.get(id, PackedVector2Array())
	if trail.size() < 2:
		return
	var path := PackedVector2Array()
	for q: Vector2 in trail:
		path.append(view.to_screen(q.x, q.y))
	path.append(p)
	var n := path.size() - 1
	for i in n:
		var k := float(i + 1) / n
		draw_line(path[i], path[i + 1], Look.wash(c, (110.0 if seeker else 70.0) * k * k / 255.0), 1.2 if seeker else 0.75, true)
	var warm := c.lerp(Color.WHITE, 0.35)
	var oid := int(id)
	for i in trail.size():
		var k := float(i + 1) / trail.size()
		if k <= 0.05:
			continue
		var age := (1.0 - k) * TRAIL_TICKS / 10.0
		var jit := age * 9.0 + 1.0
		var h := (oid * 92821 + i * 68917) & 0xFFFF
		var d := Vector2(((h & 0xFF) / 255.0 - 0.5) * jit, ((h >> 8) / 255.0 - 0.5) * jit)
		draw_circle(path[i] + d, 1.0 if k < 0.6 else 2.0, Look.wash(warm, 190.0 * k * k / 255.0))


## Whether an enemy round is heading for one of our ships close enough to matter (tactical._inbound).
func _inbound(at: Vector2, course: float) -> bool:
	var own: Dictionary = picture.get("own", {})
	for id: String in own:
		var s: Dictionary = own[id]
		if not bool(s.get("exists", true)) or not bool(s.get("alive", true)):
			continue
		var d := Vector2(float(s["x"]), float(s["y"])) - at
		if d.length() > INBOUND_RANGE:
			continue
		if d.length() < 1.0 or absf(wrapf(rad_to_deg(atan2(d.x, d.y)) - course, -180.0, 180.0)) < INBOUND_CONE:
			return true
	return false


## An enemy round inbound: its fuse radius ringed faintly, or a chevron at the map's edge pointing the way it
## comes from when it is off screen (tactical._threat).
func _draw_threat(p: Vector2, prox: float) -> void:
	var beat := 0.6 + 0.4 * sin(now * 8.0)
	var r := view.rect
	if r.has_point(p):
		var rad := prox * view.zoom
		if rad > 10.0 and rad < 1500.0:
			for i in range(0, 24, 2):
				draw_arc(p, rad, TAU * i / 24.0, TAU * (i + 1) / 24.0, 4, Look.wash(Look.HOSTILE, 70.0 * beat / 255.0), 1.0, true)
		return
	var c := r.get_center()
	var d := p - c
	var span := maxf(absf(d.x) / maxf(r.size.x / 2.0 - 14.0, 1.0), absf(d.y) / maxf(r.size.y / 2.0 - 14.0, 1.0))
	if span <= 0.0:
		return
	var e := c + d / span
	var ang := atan2(d.y, d.x)
	var pts := PackedVector2Array([e + Vector2(cos(ang), sin(ang)) * 6.0, e + Vector2(cos(ang + 2.5), sin(ang + 2.5)) * 8.0,
		e - Vector2(cos(ang), sin(ang)) * 2.0, e + Vector2(cos(ang - 2.5), sin(ang - 2.5)) * 8.0])
	draw_colored_polygon(pts, Look.BG.lerp(Look.HOSTILE, 0.5 + 0.5 * beat))


## Engine glow: a steady soft light at each ship's stern in her side's colour, a touch brighter at higher warp.
## It never flickers or flames.
func _draw_glow() -> void:
	if picture.is_empty():
		return
	_draw_transits()
	for w: Dictionary in _blasts:            # and their light, added on
		if view.rect.grow(400).has_point(_blast_at(w)):
			ShipBlast.draw(glow, w["b"], _blast_at(w), _blast_scale(w), _soft)
	for lit: Array in _lit:              # hulls catching weapon light: the art again, tinted by it, added on
		glow.draw_set_transform_matrix(lit[1])
		var tex: Texture2D = lit[0]
		glow.draw_texture(tex, -tex.get_size() / 2.0, lit[2])
	glow.draw_set_transform_matrix(Transform2D.IDENTITY)
	for h: Array in _halos:              # torpedo light (blast.add_light)
		var hr := float(h[1])
		var hc: Color = h[2]
		glow.draw_texture_rect(_soft, Rect2(h[0] - Vector2(hr, hr), Vector2(hr, hr) * 2.0), false,
			director.capped(Beams._lit(hc, float(h[3]))))
	var all := ships()
	for id: int in all:
		var s: Dictionary = all[id]
		if not bool(s["seen"]) or bool(s["cloaked"]) or s["cls"] == "":
			continue
		var p: Vector2 = s["at"]
		if not view.rect.grow(60).has_point(p):
			continue
		var px := Art.drawn_length(float(s["length"]), view.zoom)
		var stern := p - Vector2.UP.rotated(deg_to_rad(float(s["course"]))) * px * 0.42
		var c: Color = s["colour"]
		var k := 0.35 + 0.25 * clampf(absf(float(s["warp"])) / 9.0, 0.0, 1.0)
		var r := px * 0.22 + 3.0
		glow.draw_texture_rect(_soft, Rect2(stern - Vector2(r, r), Vector2(r, r) * 2.0), false,
			director.capped(Color(c.r * 1.2, c.g * 1.2, c.b * 1.2, k)))


## A ring and a word on the mission's ward and runner, so the captain can find the ship it is about, and the
## escort's safe point (counsel_view.draw_marks).
func _draw_mission(all: Dictionary) -> void:
	var m: Variant = picture.get("session", {}).get("mission")
	if not m is Dictionary or str(m.get("state", "")) != "open":
		return
	var marks: Array = []
	var ward: Variant = m.get("ward_id")
	if ward != null and all.has(int(ward)):
		marks.append([int(ward), "WARD" if str(m.get("kind", "")) == "escort" else "STRICKEN", Look.FRIEND])
	var runner: Variant = m.get("runner_id")
	if runner != null and all.has(int(runner)):
		marks.append([int(runner), "RUNNER", Look.CAUTION])
	var clip := view.rect
	var bold := Look.font("ui-semibold")
	for mk: Array in marks:
		var at: Vector2 = all[mk[0]]["at"]
		if not clip.has_point(at):
			continue
		var col: Color = mk[2]
		var r := 17.0 + 2.0 * sin(now * TAU / 2.0)
		draw_arc(at, r, 0.0, TAU, 40, Look.dim(col, 0.8), 1.0, true)
		var word := str(mk[1])
		var half := bold.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x / 2.0 + 4.0
		var lx := clampf(at.x, clip.position.x + half, clip.end.x - half)     # the word stays readable at the edge
		var ty := maxf(clip.position.y + 2.0, at.y - r - 14.0)
		draw_string(bold, Vector2(lx - half + 4.0, ty + bold.get_ascent(10)), word, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, col)
	if str(m.get("kind", "")) == "escort" and ward != null:
		var to: Array = m.get("to", [0.0, 0.0])
		var t := view.to_screen(float(to[0]), float(to[1]))
		if clip.has_point(t):
			draw_arc(t, 9.0, 0.0, TAU, 24, Look.dim(Look.GOOD, 0.7), 1.0, true)
			var hw := bold.get_string_size("SAFETY", HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x / 2.0
			draw_string(bold, Vector2(t.x - hw, t.y + 12 + bold.get_ascent(10)), "SAFETY", HORIZONTAL_ALIGNMENT_LEFT, -1, 10,
				Look.dim(Look.GOOD, 0.9))
