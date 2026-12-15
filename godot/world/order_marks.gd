class_name OrderMarks
extends RefCounted
## The captain's orders and the officers' intent drawn on the map (ui/order_marks.py, ui/officer_view.py), and a
## ghost of the order being typed. Shape says what kind of order, colour whose station: helm blue, engineering
## green, the officers lilac, amber for dodging and for HOLD FIRE.

const LABEL_ZOOM := 0.02           # order labels only when zoomed in at least this far
const AIM_FADE := 4.0              # seconds a salvo's ring stays on the map
const HELM_SECONDS := 5.0          # how far ahead the helm officer's course is drawn


static func dashed(ci: CanvasItem, col: Color, a: Vector2, b: Vector2, on: float, off: float, width := 2.0) -> void:
	var l := a.distance_to(b)
	if l < 1.0:
		return
	var u := (b - a) / l
	var t := 0.0
	while t < l:
		ci.draw_line(a + u * t, a + u * minf(l, t + on), col, width)
		t += on + off


static func arrow_head(ci: CanvasItem, col: Color, a: Vector2, b: Vector2) -> void:
	var ang := (b - a).angle()
	for d: float in [2.6, -2.6]:
		ci.draw_line(b, b + Vector2(cos(ang + d), sin(ang + d)) * 9.0, col, 2.0)


static func brackets(ci: CanvasItem, col: Color, c: Vector2, r: float) -> void:
	var k := r * 0.45
	for d: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(-1, 1), Vector2(1, 1)]:
		var p := c + d * r
		ci.draw_line(p, p - Vector2(d.x * k, 0), col, 2.0)
		ci.draw_line(p, p - Vector2(0, d.y * k), col, 2.0)


static func chevrons(ci: CanvasItem, col: Color, a: Vector2, b: Vector2, n: int) -> void:
	var d := b - a
	if d.length() < 60.0:
		return
	var ang := d.angle()
	for k in range(1, n + 1):
		var p := a + d * (float(k) / (n + 1))
		for s: float in [2.5, -2.5]:
			ci.draw_line(p, p + Vector2(cos(ang + s), sin(ang + s)) * 8.0, col, 2.0)


static func _text(ci: CanvasItem, words: String, at: Vector2, col: Color, size: int, family := "ui-medium", centred := false) -> void:
	var font := Look.font(family)
	var x := at.x - (font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x / 2.0 if centred else 0.0)
	ci.draw_string(font, Vector2(x, at.y + font.get_ascent(size)), words, HORIZONTAL_ALIGNMENT_LEFT, -1, size, col)


## The captain's standing orders (helm and tractor) for the stations the captain runs. `where` gives a ship's
## screen point (or null when we can't see her).
static func draw_orders(ci: CanvasItem, ship: Dictionary, me: Vector2, zoom: float, where: Callable) -> void:
	if ship.is_empty() or not bool(ship.get("alive", true)):
		return
	var labels := zoom >= LABEL_ZOOM
	var helm := Look.ALLY
	var mode := str(ship.get("helm_mode", "course"))
	if not ("helm" in ship.get("delegated", [])) and str(ship.get("conn", "")) == "":
		var them: Variant = where.call(ship.get("helm_target"))
		if mode in ["pursue", "elude"] and them != null:
			var col := Look.dim(helm, 0.75)
			dashed(ci, col, me, them, 6.0, 6.0)
			var word := ""
			if ship.get("helm_keep") != null:
				word = "holding at %s" % StatusBar._thousands(int(round(float(ship["helm_keep"]))))
			elif mode == "pursue":
				chevrons(ci, helm, me, them, 2)
				word = "pursuing"
			else:
				chevrons(ci, helm, them, me, 2)
				word = "eluding"
			if labels:
				_text(ci, word, (me + (them as Vector2)) / 2.0 + Vector2(10, -16), col, 11)
		elif mode == "course" and float(ship.get("desired_warp", 0.0)) > 0.0:
			var off := absf(fposmod(float(ship["desired_course"]) - float(ship["course"]) + 180.0, 360.0) - 180.0)
			if off > 4.0:
				var r := deg_to_rad(float(ship["desired_course"]))
				var reach := clampf(40.0 + off * 1.2, 60.0, 260.0)
				var p1 := me + Vector2(sin(r), -cos(r)) * reach
				dashed(ci, Look.dim(helm, 0.7), me, p1, 5.0, 6.0)
				arrow_head(ci, Look.dim(helm, 0.9), me, p1)
				if labels:
					_text(ci, "%03d" % (int(round(float(ship["desired_course"]))) % 360), p1 + Vector2(6, -7), Look.dim(helm, 0.9), 11, "mono")
	var held: Variant = where.call(ship.get("tractor_target"))
	if held != null:
		var n := (held as Vector2 - me).normalized().orthogonal() * 3.0
		for s: float in [1.0, -1.0]:
			ci.draw_line(me + n * s, held + n * s, Look.dim(Look.GOOD, 0.8), 1.0)
	if bool(ship.get("hold_fire", false)):
		_text(ci, "HOLD FIRE", me + Vector2(0, 26), Look.CAUTION, 10, "ui-semibold", true)


## A ghost of what the typed line would do: a breathing outline, never solid, never over our ship.
static func draw_preview(ci: CanvasItem, orders: Array, me: Vector2, now: float, where: Callable) -> void:
	if orders.is_empty():
		return
	var beat := 0.55 + 0.45 * sin(now * TAU / 1.4)
	var col := Look.BG.lerp(Look.FRIEND, 0.45 + 0.4 * beat)
	var targets: Array = []
	for c: Dictionary in orders:
		var kind := str(c.get("type", ""))
		if kind == "SetHelm" and c.get("course") != null:
			var r := deg_to_rad(float(c["course"]))
			var dir := Vector2(sin(r), -cos(r))
			dashed(ci, col, me + dir * 22.0, me + dir * 150.0, 4.0, 5.0)
			arrow_head(ci, col, me, me + dir * 150.0)
		elif kind == "Pursue":
			var them: Variant = where.call(c.get("target"))
			if them != null:
				dashed(ci, col, me, them, 4.0, 7.0)
				if bool(c.get("elude", false)):
					chevrons(ci, col, them, me, 2)
				else:
					chevrons(ci, col, me, them, 2)
		var tgt: Variant = c.get("target")
		if kind in ["FirePhasers", "FireTorpedoes", "LaunchProbe", "LockWeapons", "SelectTarget", "Scan", "Tractor", "Transport"] \
				and (tgt is int or tgt is float) and not (int(tgt) in targets):
			targets.append(int(tgt))
		if kind == "SetObjective":
			for t: Variant in c.get("targets", []):
				if not (int(t) in targets):
					targets.append(int(t))
	for t: Variant in targets:
		var p: Variant = where.call(t)
		if p != null:
			brackets(ci, col, p, 24.0 + 3.0 * beat)


## What the officers are doing on the map: the helm's chosen course (amber while dodging, with the torpedoes it
## dodges marked), the weapons officer's target bracketed and named, and the ring of her last salvo.
static func draw_intent(ci: CanvasItem, acts: Array, ship: Dictionary, me: Vector2, view: View, picture: Dictionary,
		units_per_warp: float, ticks_per_cycle: float, names: Dictionary, where: Callable, incoming: Array) -> void:
	if ship.is_empty():
		return
	var crew := Look.CREW
	for a: Dictionary in acts:
		var who := str(names.get(str(a.get("officer_id", "")), a.get("officer_id", "")))
		var plan: Variant = a.get("plan")
		if plan is Dictionary:
			var evade := str(a.get("kind", "")) == "evade"
			var col := Look.CAUTION if evade else crew
			var r := deg_to_rad(float(plan["course"]))
			var reach := maxf(600.0, maxf(1.0, float(plan["warp"])) * units_per_warp * HELM_SECONDS)
			var p1 := view.to_screen(float(ship["x"]) + sin(r) * reach, float(ship["y"]) + cos(r) * reach)
			dashed(ci, Look.dim(col, 0.9), me, p1, 8.0, 5.0)
			arrow_head(ci, col, me, p1)
			_text(ci, who, p1 + Vector2(6, -8), col, 11)
			if evade:
				for t: Dictionary in incoming:
					var tr := deg_to_rad(float(t["course"]))
					var q0 := view.to_screen(float(t["x"]), float(t["y"]))
					var q1 := view.to_screen(float(t["x"]) + sin(tr) * float(t["speed"]) * 2.0, float(t["y"]) + cos(tr) * float(t["speed"]) * 2.0)
					dashed(ci, Look.dim(Look.HOSTILE, 0.8), q0, q1, 4.0, 4.0)
					ci.draw_arc(q0, 5.0, 0.0, TAU, 16, Look.HOSTILE, 1.0)
			continue
		if a.get("target") != null:
			var c: Dictionary = picture.get("contacts", {}).get(str(int(a["target"])), {})
			var v: Dictionary = c.get("view", {})
			if bool(v.get("visible", false)) and float(v.get("solution", 0.0)) <= 0.0:   # lit by our seeker: its own brackets show
				var sp: Variant = where.call(a["target"])
				if sp != null:
					brackets(ci, crew, sp, 20.0)
					var role := str(a.get("role", ""))
					var what := role.split(" on ")[0].to_lower() if " on " in role else role.to_lower()
					_text(ci, "%s: %s" % [who, what], (sp as Vector2) + Vector2(0, 24), crew, 11, "ui-medium", true)
		var aim: Variant = a.get("aim")
		if aim is Array:
			var age := (float(picture.get("tick", 0)) - float(aim[3])) / ticks_per_cycle
			if age >= 0.0 and age < AIM_FADE:
				var k := 1.0 - age / AIM_FADE
				var s := view.to_screen(float(aim[0]), float(aim[1]))
				var rr := maxf(6.0, float(aim[2]) * view.zoom)
				var n := clampi(int(rr / 5.0), 16, 96)
				for i in range(0, n, 2):
					ci.draw_arc(s, rr, TAU * i / n, TAU * (i + 1) / n, 4, Look.dim(crew, 0.4 + 0.6 * k), 1.0)
				ci.draw_line(s - Vector2(5, 0), s + Vector2(5, 0), Look.dim(crew, k), 1.0)
				ci.draw_line(s - Vector2(0, 5), s + Vector2(0, 5), Look.dim(crew, k), 1.0)
