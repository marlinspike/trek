class_name OwnShipPanel
extends PanelKit
## The Own ship panel (hud.OwnShipPanel): her name and class, the damage diagram (a click opens the damage
## view), then warp, course, crew and morale, hull, power, battery, drive heat, torpedoes, repairs, and the
## shields and point-defence buttons. The words come from the game (ShipFeed.panel, console/hud_words.py).

var now := 0.0


func min_height() -> float:
	return 262.0


func _process(delta: float) -> void:
	now += delta
	super._process(delta)


func _init() -> void:
	super._init()
	title = "Own ship"


func body(y: float) -> void:
	var ship := own()
	if ship.is_empty():
		text("No ship under command.", Vector2(12, y), Look.TEXT_DIM, 13)
		return
	var alive := bool(ship.get("alive", true))
	var cls: Dictionary = catalogue.get("classes", {}).get(str(ship.get("cls", "")), {})
	var faction: Dictionary = catalogue.get("factions", {}).get(str(ship.get("faction", "")), {})
	text(str(ship.get("name", "")), Vector2(12, y - 6), Look.FRIEND, 17, "display-semibold")
	var sub := "%s · %s" % [cls.get("name", ship.get("cls", "")), faction.get("name", ship.get("faction", ""))]
	if not alive:
		sub += " · " + str(ship.get("label", "")).get_slice("— ", 1).to_upper()
	text(sub, Vector2(12, y + 20), Look.ALERT if not alive else Look.TEXT_DIM, 12)
	var words: Dictionary = ship.get("panel", {})
	var tips: Dictionary = catalogue.get("tips", {})
	var box := Rect2(8, y + 40, 168, size.y - y - 48)
	var damage := func() -> void: column.call("toggle_view", "damage")
	add(box, damage, str(tips.get("damage", "")))
	detail = bool(column.get("hud_detail")) or mouse.x >= 0.0
	HullDiagram.draw(self, ship, box, now, detail, true, damage)
	var x := 186.0
	var yy := y + 42
	var id := str(ship.get("id", ""))
	var warp_now := float(ship.get("warp", 0.0))
	var warp_want := float(ship.get("desired_warp", 0.0))
	var warp := "%4.1f" % warp_now
	if detail or absf(warp_want - warp_now) > 0.05:
		warp += " → %.1f" % warp_want
	kv(Vector2(x, yy), "Warp", warp + ("  (max %.1f)" % float(ship.get("max_warp", 0.0)) if detail else ""))
	yy += 18
	var c_now := float(ship.get("course", 0.0))
	var c_want := float(ship.get("desired_course", 0.0))
	var course := ("%5.1f" % c_now) if detail else ("%5.0f" % c_now)
	if detail or absf(wrapf(c_want - c_now, -180.0, 180.0)) > 1.0:
		course += " → %.0f" % c_want
	kv(Vector2(x, yy), "Course", course)
	if bool(ship.get("evasive", false)):
		text("evasive", Vector2(x + 92 + 110, yy + 1), Look.CAUTION, 11)
	yy += 18
	var crew_max := int(cls.get("crew", 1))
	var crew := float(ship.get("crew", 0))
	var crew_n := eased("crew" + id, crew, 1.0)
	var crew_txt := ("%d / %d" % [roundi(crew_n), crew_max]) if detail else ("%d" % roundi(crew_n))
	kv(Vector2(x, yy), "Crew", crew_txt, lit("crew" + id, Look.health(crew / maxf(1.0, crew_max))))
	var tag_x := x + 92 + maxf(92.0, width_of(crew_txt, 12, "mono") + 16) if detail else x + 92 + 56
	_morale(ship, words, Vector2(tag_x, yy + 1), Rect2(x, yy, size.x - x - 8, 16))
	yy += 18
	var hf := maxf(0.0, float(ship.get("structure", 0.0))) / maxf(1.0, float(ship.get("structure_max", 1.0)))
	var hull := eased("hull" + id, hf * 100.0, 0.5)
	kv(Vector2(x, yy), "Hull", ("%5.1f%%" % hull) if detail else ("%5.0f%%" % hull), lit("hull" + id, Look.health(hf)))
	if bool(ship.get("hull_under_repair", false)):
		text("under repair", Vector2(x + 92 + 58, yy + 1), Look.REPAIR, 11)
	yy += 22
	var p: Dictionary = ship.get("power", {})
	var gen := float(p.get("generation", 0.0))
	var use := float(ship.get("power_consumption", 0.0))
	text("Power", Vector2(x, yy), Look.TEXT_DIM, 12)
	if detail:
		text("+%d  −%d/cyc" % [roundi(gen), roundi(use)], Vector2(x + 92, yy), Look.TEXT, 12, "mono")
	else:
		text(str(words.get("power", "")), Vector2(x + 92, yy), Look.TEXT if gen - use >= 0 else Look.CAUTION, 12)
	yy += 17
	var cap := maxf(1.0, float(p.get("capacity", 0.0)))
	var stored := float(p.get("stored", 0.0)) / cap
	text("Battery", Vector2(x, yy), Look.TEXT_DIM, 12)
	bar(Rect2(x + 92, yy + 4, size.x - x - 104, 8), stored, Look.GOOD if stored > 0.35 else Look.CAUTION)
	yy += 17
	_drives(ship, words, x, yy, size.x - x - 104)
	yy += 19
	var room := size.x - x - 92 - 8
	var torps: Dictionary = words.get("torpedoes_more" if detail else "torpedoes", {})
	kv(Vector2(x, yy), "Torpedoes", fit(torps.get("tries", [""]), room, 12, "mono"), tone(str(torps.get("tone", "dim"))))
	if str(torps.get("tip", "")) != "":
		add(Rect2(x, yy, room + 92, 16), func() -> void: column.call("show_tab", "weapons"), str(torps["tip"]))
	yy += 18
	var rep: Dictionary = words.get("repairs", {})
	kv(Vector2(x, yy), "Repairs", fit(rep.get("tries", [""]), room, 12, "mono"), tone(str(rep.get("tone", "dim"))))
	add(Rect2(x, yy, size.x - x - 8, 16), damage, str(rep.get("tip", "")))
	yy += 22
	var bw := floorf((size.x - x - 12) / 2.0) - 3
	var anyup := false
	for sid: Variant in ship.get("shields", []):
		anyup = anyup or bool(ship.get("systems", {}).get(str(sid), {}).get("up", false))
	var sid_n := int(ship.get("id", 0))
	button(Rect2(x, yy, bw, 22), "Lower shields" if anyup else "Raise shields",
		func() -> void: issue({"type": "SetShields", "ship_id": sid_n, "up": not anyup}), str(tips.get("shields", "")))
	pd_button(self, ship, Rect2(x + bw + 6, yy, bw, 22))


## One button for point defence: its posture in words, a click cycles it, a right-click turns it off or back on.
static func pd_button(kit: PanelKit, ship: Dictionary, r: Rect2, short := false) -> void:
	var words: Dictionary = ship.get("panel", {})
	var labels: Array = words.get("pd", ["PD"])
	var label := str(labels[1] if labels.size() > 1 else labels[0])
	if not short:
		for t: Variant in labels:
			if kit.width_of(str(t), 12, "display") <= r.size.x - 8:
				label = str(t)
				break
	var id := int(ship.get("id", 0))
	var click := str(words.get("pd_click", "balanced"))
	var right := str(words.get("pd_right", "off"))
	kit.button(r, label, func() -> void: kit.issue({"type": "SetPointDefense", "ship_id": id, "doctrine": click}),
		str(kit.catalogue.get("tips", {}).get("pd", "")), str(ship.get("pd_doctrine", "off")) != "off", Look.GOOD, 12,
		func() -> void: kit.issue({"type": "SetPointDefense", "ship_id": id, "doctrine": right}))


func _morale(ship: Dictionary, words: Dictionary, at: Vector2, hover: Rect2) -> void:
	var id := str(ship.get("id", ""))
	var m := float(ship.get("morale", 0.0))
	var shown := eased("morale" + id, m, 2.0)
	var col := lit("morale" + id, Look.health(m / 100.0))
	var tag := "%s %d" % [ship.get("morale_words", ""), roundi(shown)]
	if width_of(tag, 11) > hover.end.x - at.x:
		tag = "%d" % roundi(shown)          # a narrow panel: the number, the word in the tip
	text(tag, at, col, 11)
	add(hover, Callable(), str(words.get("morale", {}).get("tip", "")))


## Each drive's heat as a bar; while a team nurses the drives (the engine boost) the label turns the repair
## crews' colour and a hairline under the bars runs down with the time the team has left.
func _drives(ship: Dictionary, words: Dictionary, x: float, y: float, width: float) -> void:
	var rules: Dictionary = catalogue.get("rules", {})
	var left := float(ship.get("engine_boost", 0.0))
	var boosting := left > 0.0
	text("Drives", Vector2(x, y), Look.REPAIR if boosting else Look.TEXT_DIM, 12)
	var drives: Array = ship.get("drives", [])
	var n := maxi(1, drives.size())
	var w := floorf((width - 4 * (n - 1)) / n)
	var lo := float(rules.get("temp_floor", 12.0))
	var hi := float(rules.get("temp_limit", 40.0))
	for i in drives.size():
		var d: Dictionary = ship.get("systems", {}).get(str(drives[i]), {})
		var frac := (float(d.get("temp", lo) if d.get("temp") != null else lo) - lo) / (hi - lo)
		var col := Look.GOOD if frac < 0.5 else Look.CAUTION if frac < 0.8 else Look.ALERT
		if bool(d.get("destroyed", false)):
			col = Look.DEAD
		bar(Rect2(x + 92 + i * (w + 4), y + 4, w, 8), frac, col)
	if boosting:
		bar(Rect2(x + 92, y + 14, width, 2), left / maxf(1e-6, float(rules.get("boost_cycles", 30.0))), Look.REPAIR,
			Look.dim(Look.REPAIR, 0.18))
	add(Rect2(x, y, width + 92, 17), Callable(), str(words.get("drives_tip", "")))
