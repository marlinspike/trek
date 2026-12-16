class_name CommandPanel
extends PanelKit
## The Command tab (hud.CrewPanel): who has the bridge, crew morale with Address crew, and a row per station:
## who holds it (you or the officer, with what they are doing when there is room), how far they trust you, and
## Hand over or Take it; then Officers take all and I have every station.


func _init() -> void:
	super._init()
	title = "Command"


func min_height() -> float:
	return 172.0


func _session() -> Dictionary:
	return picture.get("session", {})


func _holder() -> Dictionary:
	var boss: Variant = _session().get("in_command")
	if boss == null:
		return {}
	for o: Dictionary in _session().get("officers", {}).values():
		if str(o.get("id", "")) == str(boss):
			return o
	return {}


func tab_label() -> String:
	var holder := _holder()
	if not holder.is_empty():
		return "Command · %s" % str(holder.get("name", "")).get_slice(" ", 0)
	var n: int = own().get("delegated", []).size()
	return "Command · %d on duty" % n if n > 0 else "Command"


func _say(words: String) -> void:
	link.request("orders.say", {"text": words})


func body(y: float) -> void:
	var ship := own()
	var officers: Dictionary = _session().get("officers", {})
	if ship.is_empty() or officers.is_empty():
		text("No officers aboard.", Vector2(12, y), Look.TEXT_FAINT, 12)
		return
	var rh := 22.0
	var holder := _holder()
	text("Bridge", Vector2(12, y + 3), Look.TEXT_DIM, 12)
	text(str(holder.get("title", "")) if not holder.is_empty() else "You", Vector2(100, y + 3),
		Look.CREW if not holder.is_empty() else Look.TEXT, 12, "ui-medium")
	if not holder.is_empty():
		button(Rect2(size.x - 106, y, 94, rh - 3), "Take bridge", func() -> void: _say("I have the bridge"),
			"Take the bridge back from %s" % holder.get("name", ""), true, Look.CREW, 11)
	y += rh
	text("Morale", Vector2(12, y + 3), Look.TEXT_DIM, 12)
	_morale(ship, Vector2(100, y + 4), Rect2(100, y, size.x - 214, rh - 2))
	var rules: Dictionary = catalogue.get("rules", {})
	var since := (int(picture.get("tick", 0)) - int(ship.get("last_address", 0))) / float(rules.get("ticks_per_cycle", 10))
	var ready := since >= float(rules.get("morale_address_cycles", 0.0))
	button(Rect2(size.x - 106, y, 94, rh - 3), "Address crew", func() -> void: column.call("type_line", "address crew "),
		"Speak to the crew: type what you say after 'address crew'" if ready else "The crew heard you %d cycles ago" % roundi(since),
		false, Look.CREW, 11, Callable(), ready)
	y += rh
	var footer := 26.0
	var room := size.y - 4 - y
	var tall := room >= officers.size() * 32 + footer
	var srh := 32.0 if tall else rh
	var doing := {}
	if tall:
		for a: Dictionary in _session().get("activity", []):
			doing[str(a.get("officer_id", ""))] = str(a.get("doing", ""))
	var shown := 0
	var k := 0
	for station: String in officers:
		var ry := y + k * srh
		k += 1
		if ry + srh > size.y - 2:
			break
		shown += 1
		_station_row(ry, srh, ship, station, officers[station], holder, doing)
	var fy := y + shown * srh + 2
	if shown == officers.size() and fy + footer - 6 <= size.y - 2:
		_all_buttons(fy, ship, officers)


func _station_row(ry: float, srh: float, ship: Dictionary, station: String, o: Dictionary, holder: Dictionary, doing: Dictionary) -> void:
	var on: bool = station in ship.get("delegated", [])
	text(station.capitalize(), Vector2(12, ry + 3), Look.TEXT_DIM, 12)
	var name_r := Rect2(100, ry, size.x - 214, srh - 2)
	var hover := name_r.has_point(mouse)
	var shown: Dictionary = holder if not holder.is_empty() and on else o
	var trust := str(o.get("trust", ""))
	var room := size.x - 114 - width_of(trust, 10) - 8 - name_r.position.x
	if on:
		var label := str(shown.get("title", "")) if width_of(str(shown.get("title", "")), 12) <= room else str(shown.get("name", ""))
		text(_cut(label, room, 12, "ui-medium"), Vector2(name_r.position.x, ry + 3), Look.CREW, 12, "ui-medium")
		var what := str(doing.get(str(shown.get("id", "")), ""))
		if what != "":
			text(_cut(what, size.x - 114 - name_r.position.x, 10), Vector2(name_r.position.x, ry + 17), Look.TEXT_DIM, 10)
	else:
		text("You", Vector2(name_r.position.x, ry + 3), Look.CREW if hover else Look.TEXT, 12)
		if srh > 22:
			text(_cut("%s standing by" % o.get("name", ""), room, 10), Vector2(name_r.position.x, ry + 17), Look.TEXT_FAINT, 10)
	text(trust, Vector2(size.x - 114, ry + 4), Look.TEXT_FAINT, 10, "ui", "topright")
	var aliases: Array = o.get("aliases", [])
	var call := str(aliases[0]) if not aliases.is_empty() else str(o.get("id", ""))
	add(name_r, func() -> void: column.call("type_line", "%s, " % call), "Talk to %s (type after the comma)" % o.get("name", ""))
	var me := int(ship["id"])
	button(Rect2(size.x - 106, ry, 94, 19), "Take it" if on else "Hand over",
		func() -> void: issue({"type": "DelegateStation", "ship_id": me, "station": station, "on": not on}),
		"Take the %s station back from %s" % [station, shown.get("name", "")] if on
			else "Hand the %s station to %s: they run it as they see fit" % [station, o.get("name", "")],
		on, Look.CREW, 11)


func _all_buttons(fy: float, ship: Dictionary, officers: Dictionary) -> void:
	var held := 0
	for st: String in officers:
		if st in ship.get("delegated", []):
			held += 1
	var half := floorf((size.x - 30) / 2.0)
	button(Rect2(12, fy, half, 20), "Officers take all", func() -> void: _say("delegate all"),
		"Hand every station to its officer: you give the orders that matter, they run the ship", false, Look.CREW, 11,
		Callable(), held < officers.size())
	button(Rect2(18 + half, fy, half, 20), "I have every station", func() -> void: _say("assume all"),
		"Take every station back: you run the whole ship yourself", false, Look.CREW, 11, Callable(), held > 0)


func _morale(ship: Dictionary, at: Vector2, hover: Rect2) -> void:
	var id := str(ship.get("id", ""))
	var m := float(ship.get("morale", 0.0))
	var shown := eased("morale" + id, m, 2.0)
	var tag := "%s %d" % [ship.get("morale_words", ""), roundi(shown)]
	if width_of(tag, 11) > hover.end.x - at.x:
		tag = "%d" % roundi(shown)
	text(tag, at, lit("morale" + id, Look.health(m / 100.0)), 11)
	add(hover, Callable(), str(ship.get("panel", {}).get("morale", {}).get("tip", "")))
