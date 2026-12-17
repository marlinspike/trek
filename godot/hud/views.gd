class_name Views
extends PanelKit
## What sits over the map and the panels: the damage assessment (I) and the target's last scan as modal cards,
## the latest text display (a printout) in the map's lower-left corner, and the tip of whatever the mouse is
## over, as the Pygame screen draws them (render._damage_view, _scan_view, _draw_printout, UI.draw_tooltip).

const PRINTOUT_PX := 12           # render.py PRINTOUT_PX
const PRINTOUT_ROW := 15.0        # render.py PRINTOUT_ROW

var side: SideColumn
var cards: PanelKit               # the cards over the map: their buttons have tips too
var map_rect := Rect2()
var now := 0.0
## "corner": only the printout, drawn under the officers' cards as Pygame draws it; "over": the rest, over them.
var part := "over"
var stepped_aside := false         # taking stock or a check-in: the printout keeps out of their way


func _init() -> void:
	super._init()
	framed = false
	clip_contents = false


func _process(delta: float) -> void:
	now += delta
	mouse_filter = Control.MOUSE_FILTER_STOP if part == "over" and side != null and side.view != "" \
		else Control.MOUSE_FILTER_IGNORE
	super._process(delta)


func _draw() -> void:
	spots.clear()
	if side == null:
		return
	if part == "corner":
		_printout()
		return
	match side.view:
		"damage": _damage()
		"scan": _scan()
	var tip := tip_here()
	if tip == "":
		tip = side.tip_here()
	if tip == "" and cards != null:
		tip = cards.tip_here()
	_tooltip(tip)


func _gui_input(ev: InputEvent) -> void:
	var b := ev as InputEventMouseButton
	if b != null and b.pressed and side.view != "":
		for s: Array in spots:
			if (s[0] as Rect2).has_point(b.position):
				super._gui_input(ev)
				return
		side.view = ""                  # a click outside the card closes it
		accept_event()


func _modal(w: float, h: float, heading: String, acc: Color = Look.FRIEND) -> Rect2:
	draw_rect(Rect2(Vector2.ZERO, size), Color8(2, 5, 12, 170))
	var r := Rect2(((size - Vector2(w, h)) / 2.0).floor(), Vector2(w, h))
	frame(heading, acc, r)
	return r


func _damage() -> void:
	var p := own()
	if p.is_empty():
		side.view = ""
		return
	var r := _modal(860, 560, "Damage assessment — %s" % p.get("name", ""))
	HullDiagram.draw(self, p, Rect2(r.position + Vector2(20, 40), Vector2(380, 400)), now)
	legend(self, r.position.x + 20, r.position.y + 446)
	var x := r.position.x + 420
	var y := r.position.y + 40
	var hf := maxf(0.0, float(p.get("structure", 0.0))) / maxf(1.0, float(p.get("structure_max", 1.0)))
	var fixing_hull := bool(p.get("hull_under_repair", false))
	text("Hull %d%%%s" % [roundi(hf * 100), "  under repair" if fixing_hull else ""], Vector2(x, y), Look.REPAIR if fixing_hull else Look.TEXT_DIM, 12)
	var limit := float(catalogue.get("rules", {}).get("hull_field_limit", 1.0))
	if fixing_hull and p.get("docked_to") == null and hf < limit:
		text("(crews patch it to %d%%; a base does the rest)" % roundi(limit * 100), Vector2(x + 170, y), Look.TEXT_FAINT, 11)
	y += 24
	var groups := {}
	var order: Array = []
	var systems: Dictionary = p.get("systems", {})
	for sid: String in systems:
		var k := str(systems[sid].get("kind", ""))
		if not groups.has(k):
			groups[k] = []
			order.append(k)
		groups[k].append(systems[sid])
	var repairing: Array = p.get("under_repair", [])
	for k: String in order:
		var subs: Array = groups[k]
		var first := str(subs[0].get("label", k))
		text(first.get_slice(" ", 0) if subs.size() > 1 else first, Vector2(x, y), Look.TEXT_DIM, 12)
		var xx := x + 120
		for s: Dictionary in subs:
			var h := float(s["health"]) if s.get("health") != null else 1.0
			var col := Look.health(h, bool(s.get("destroyed", false)))
			var rr := Rect2(xx, y + 2, 34, 12)
			bar(rr, h, col)
			if str(s.get("sid", "")) in repairing:
				var prio := k == str(p.get("repair_priority", ""))
				_round(rr.grow(2), Look.REPAIR, 2, false)
				if prio:
					_round(rr.grow(1), Look.REPAIR, 2, false)
			if int(s.get("damage", 0)) > 0:
				text("%d" % int(s["damage"]), Vector2(rr.get_center().x - width_of("%d" % int(s["damage"]), 10, "mono") / 2.0, rr.end.y + 1), col, 10, "mono")
			xx += 40
			if xx > r.end.x - 40:
				xx = x + 120
				y += 26
		y += 28
	text("Outlined: under repair (bold: the priority).  Damaged weapons must be fully repaired before they charge again.  'repair <system>' sets priority.",
		Vector2(r.position.x + 20, r.end.y - 26), Look.TEXT_FAINT, 11)


## What the damage diagram's marks mean, kept within `width` pixels (hud.diagram_legend).
static func legend(kit: PanelKit, x: float, y: float, width := 380.0) -> void:
	var items := [["dot", Look.health(1.0), "intact system"], ["dot", Look.health(0.6), "damaged"],
		["dot", Look.health(0.2), "badly damaged"], ["dot", Look.health(0.0, true), "destroyed"],
		["ring", Look.REPAIR, "under repair (thick: the priority)"], ["arc", Look.SHIELD, "shields, with strength"]]
	y = kit.para("Each dot is a system where it sits in the hull. Big dots: reactors and warp drives; small ones: batteries, phasers, tubes, launchers, sensors and the rest. Hover for names.",
		Vector2(x, y), width, Look.TEXT_DIM, 11, 15.0) + 6
	var xx := x
	for it: Array in items:
		var label: String = it[2]
		if xx > x and xx + 15 + kit.width_of(label, 11) > x + width:
			xx = x
			y += 18
		match str(it[0]):
			"dot": kit.draw_circle(Vector2(xx + 5, y + 7), 4, it[1], true, -1.0, true)
			"ring": kit.draw_arc(Vector2(xx + 5, y + 7), 5, 0, TAU, 20, it[1], 2.0, true)
			_: kit.draw_arc(Vector2(xx + 5, y + 7), 7, -2.7, -0.4, 10, it[1], 3.0, true)
		kit.text(label, Vector2(xx + 15, y), Look.TEXT_DIM, 11)
		xx += 15 + kit.width_of(label, 11) + 16


func _scan() -> void:
	var p := own()
	var tid: Variant = p.get("target")
	var c: Dictionary = picture.get("contacts", {}).get(str(int(tid)), {}) if tid != null else {}
	var sc: Variant = c.get("view", {}).get("scan") if not c.is_empty() else null
	if not sc is Dictionary:
		side.view = ""
		return
	var r := _modal(720, 420, "Scan — %s" % c["view"].get("label", ""), Look.HOSTILE)
	var y := r.position.y + 40
	var x := r.position.x + 20
	var age := (int(picture.get("tick", 0)) - int(sc.get("tick", 0))) * float(catalogue.get("rules", {}).get("dt", 0.1))
	text("Confidence %d%% · %d cycles old" % [roundi(float(sc.get("confidence", 0.0)) * 100), roundi(age)], Vector2(x, y), Look.TEXT_DIM, 12)
	y += 24
	var shields: Array = sc.get("shields", [])
	for i in shields.size():
		var v := float(shields[i])
		text("Shield %d" % (i + 1), Vector2(x, y), Look.TEXT_DIM, 12)
		bar(Rect2(r.position.x + 110, y + 3, 200, 10), maxf(0.0, v) / 100.0, Look.SHIELD if v > 0 else Look.ALERT)
		text("down" if v < 0 else "%d%%" % roundi(v), Vector2(r.position.x + 320, y), Look.TEXT, 12, "mono")
		y += 20
	y += 8
	text("Crew ~%d · hull %d%% · charged banks %d · loaded tubes %d · probes %d" % [int(sc.get("crew", 0)),
		roundi(float(sc.get("structure_frac", 0.0)) * 100), int(sc.get("charged_banks", 0)), int(sc.get("loaded_tubes", 0)),
		int(sc.get("probes_loaded", 0))], Vector2(x, y), Look.TEXT, 13)
	y += 28
	var bad: Array = []
	var subs: Dictionary = sc.get("subsystems", {})
	for sid: String in subs:
		if int(subs[sid]) > 0:
			bad.append([int(subs[sid]), sid])
	bad.sort_custom(func(a: Array, b: Array) -> bool: return a[0] > b[0] or (a[0] == b[0] and str(a[1]) > str(b[1])))
	bad = bad.slice(0, 12)
	text("Damaged systems (estimated):" if not bad.is_empty() else "No damage resolved.", Vector2(x, y), Look.TEXT_DIM, 12)
	y += 20
	for i in bad.size():
		var d: int = bad[i][0]
		text("%s: %d%%" % [bad[i][1], d], Vector2(x + (i % 3) * 220, y + (i / 3) * 18), Look.health(1.0 - d / 100.0, d >= 100), 12, "mono")


## The printout's rows that fit the map (render.py _printout_lines; each is cut to the width as it is drawn).
func _printout_lines() -> Array:
	var lines: Array = side.printout
	return lines.slice(0, maxi(1, mini(30, int((map_rect.size.y - 54) / PRINTOUT_ROW))))


## Where the printout sits, the map's lower-left corner, in screen points; empty while there is none. Taking stock
## and an officer's check-in have the foot of the map to themselves: the printout steps aside until they close.
func printout_rect() -> Rect2:
	if side == null or side.printout.is_empty() or stepped_aside:
		return Rect2()
	var lines := _printout_lines()
	var widest := 0.0
	for t: Variant in lines:
		widest = maxf(widest, width_of(str(t), PRINTOUT_PX, "mono"))
	var w := minf(map_rect.size.x - 24, widest + 24)
	var h := PRINTOUT_ROW * lines.size() + 30
	return Rect2(floorf(map_rect.position.x + 12), floorf(map_rect.end.y - h - 12), floorf(w), floorf(h))


## The latest text display, in the map's lower-left corner.
func _printout() -> void:
	var r := printout_rect()
	if r.size.x <= 0.0:
		return
	var px := PRINTOUT_PX
	var lh := PRINTOUT_ROW
	var w := r.size.x
	var lines := _printout_lines()
	draw_rect(r, Color(Look.BG_PANEL, 246.0 / 255.0))   # nearly solid: the scale bar mustn't show through
	_round(r, Look.BORDER_HI, 4, false)
	var y := r.position.y + 8
	for t: Variant in lines:
		text(_cut(str(t), w - 24, px, "mono"), Vector2(r.position.x + 12, y), Look.TEXT, px, "mono")
		y += lh
	text("Esc closes" + (" · live" if side.printout_live != "" else ""), Vector2(r.end.x - 10, r.end.y - 17), Look.TEXT_FAINT, 10, "ui", "topright")


func _tooltip(tip: String) -> void:
	if tip == "":
		return
	var m: Vector2 = get_local_mouse_position() if PanelKit.mouse_at == null else PanelKit.mouse_at
	var lines := wrap_lines(tip, 12, minf(520.0, size.x - 24))
	var w := 0.0
	for l in lines:
		w = maxf(w, width_of(l, 12))
	w += 16
	var h := 6 + 18 * lines.size()
	var x := maxf(4.0, minf(m.x + 14, size.x - w - 4))
	var y := m.y + 18
	if y + h + 2 > size.y:
		y = maxf(4.0, m.y - h - 6)
	var r := Rect2(floorf(x), floorf(y), floorf(w), floorf(h))
	_round(r, Look.BG_PANEL_HI, 3)
	_round(r, Look.BORDER_HI, 3, false)
	for i in lines.size():
		text(lines[i], r.position + Vector2(8, 4 + 18 * i), Look.TEXT, 12)
