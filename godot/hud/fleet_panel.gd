class_name FleetPanel
extends PanelKit
## The Fleet tab (hud.FleetPanel): orders for one ally at a time, the `tell` vocabulary as buttons (escort,
## defend, attack, hold fire, run, withdraw, stop, cancel, dock, disengage, release, report), her group, and our
## own ship with her: dock, beam crew across, take command.

## (label, order, needs our target, tip): one-click standing orders, the same as `tell <ally> ...` (FLEET_ORDERS)
const ORDERS := [
	["Escort me", "escort", false, "Stay with the flagship at 3,000 and fight what comes near."],
	["Defend me", "defend", false, "Stay close and shoot whatever threatens the flagship."],
	["Attack target", "attack", true, "Close and attack the flagship's current target."],
	["Run", "run", false, "Run away from the enemy."],
	["Withdraw", "withdraw", false, "Pull back out of torpedo range and wait."],
	["Stop", "stop", false, "All stop."],
	["Cancel", "cancel", false, "Cancel movement orders: the ally's own captain takes over."],
]


func _init() -> void:
	super._init()
	title = "Fleet"


func tab_label() -> String:
	var n: int = picture.get("session", {}).get("allies", []).size()
	return "Fleet · %d" % n if n > 0 else "Fleet"


func _order(ally: int, order: String, target: Variant = null, value: Variant = null) -> void:
	link.request("orders.order_ally", {"ally": ally, "order": order, "target": target, "value": value})


func _name(id: Variant) -> String:
	if id == null:
		return "?"
	var s: Dictionary = picture.get("own", {}).get(str(int(id)), {})
	if not s.is_empty():
		return str(s.get("name", "?"))
	var c: Dictionary = picture.get("contacts", {}).get(str(int(id)), {})
	return str(c.get("name", "?")) if not c.is_empty() else "?"


func body(y: float) -> void:
	var ship := own()
	var allies: Array = picture.get("session", {}).get("allies", [])
	if ship.is_empty() or allies.is_empty():
		text("No allies under your command.", Vector2(12, y), Look.TEXT_FAINT, 12)
		return
	var ids: Array = []
	for a: Variant in allies:
		ids.append(int(a))
	var sel: Variant = column.get("selected_ally")
	if sel == null or not int(sel) in ids:
		column.set("selected_ally", ids[0])
	var k := ids.find(int(column.get("selected_ally")))
	var a: Dictionary = picture.get("own", {}).get(str(ids[k]), {})
	if a.is_empty():
		return
	var aid := int(a["id"])
	var me := int(ship["id"])
	var x0 := 12.0
	button(Rect2(x0, y, 22, 22), "‹", func() -> void: column.call("select_ally", ids[(k - 1 + ids.size()) % ids.size()]),
		"Previous ally", false, Look.FRIEND, 14, Callable(), ids.size() > 1)
	var d := Vector2(float(a["x"]) - float(ship["x"]), float(a["y"]) - float(ship["y"])).length()
	var name_r := Rect2(x0 + 28, y, size.x - 80, 22)
	text(str(a["name"]), Vector2(name_r.position.x, y + 2), Look.ALLY, 14, "ui-semibold")
	var nx := name_r.position.x + width_of(str(a["name"]), 14, "ui-semibold") + 8
	var hf := maxf(0.0, float(a.get("structure", 0.0))) / maxf(1.0, float(a.get("structure_max", 1.0)))
	var acls := cls_of(str(a["cls"]))
	text("%s · %s · hull %d%%" % [acls.get("abbrev", ""), thousands(d), roundi(hf * 100)], Vector2(nx, y + 5), Look.TEXT_DIM, 11)
	add(name_r, func() -> void: column.call("center_on", aid), "Centre the map on this ally")
	button(Rect2(size.x - 34, y, 22, 22), "›", func() -> void: column.call("select_ally", ids[(k + 1) % ids.size()]),
		"Next ally", false, Look.FRIEND, 14, Callable(), ids.size() > 1)
	var st: Variant = a.get("ally_order")
	var mission := str(a.get("ally_summary", ""))
	text("Mission", Vector2(x0, y + 28), Look.TEXT_DIM, 11)
	text(mission if mission != "" else "own initiative", Vector2(x0 + 56, y + 28), Look.TEXT if mission != "" else Look.TEXT_FAINT, 11)
	var yy := y + 48
	var bw := floorf((size.x - 24 - 4 * 3) / 4.0)
	var tgt: Variant = ship.get("target")
	var cells: Array = []     # [label, Callable, tip, active, enabled]
	for o: Array in ORDERS:
		var order: String = o[1]
		var t: Variant = tgt if o[2] else (me if order == "escort" or order == "defend" else null)
		var active: bool = st is Dictionary and ((st.get("movement") == order and (st.get("move_target") == null or int(st["move_target"]) == me))
			or (order == "attack" and st.get("target") != null and tgt != null and int(st["target"]) == int(tgt)))
		cells.append([o[0], func() -> void: _order(aid, order, t), "%s Console: 'tell %s %s'" % [o[3], a["name"], order], active,
			not o[2] or tgt != null])
	var holding: bool = st is Dictionary and bool(st.get("hold_fire", false))
	cells.insert(3, ["Open fire" if holding else "Hold fire", func() -> void: _order(aid, "open" if holding else "hold"),
		"Weapons free" if holding else "Hold fire until told otherwise", holding, true])
	if a.get("docked_to") != null:
		cells.append(["Undock", func() -> void: _order(aid, "undock"), "Leave %s" % _name(a["docked_to"]), true, true])
	else:
		var base: Variant = picture.get("session", {}).get("bases", {}).get(str(aid))
		cells.append(["Dock at base", func() -> void: _order(aid, "dock", base),
			"Go and dock with %s to repair and resupply" % _name(base) if base != null else "No friendly base with docking bays.",
			st is Dictionary and st.get("movement") == "dock", base != null])
	cells.append(["Disengage", func() -> void: _order(aid, "disengage"), "Forget the ordered target; pick our own", false,
		st is Dictionary and st.get("target") != null])
	var towing: bool = a.get("tractor_target") != null
	cells.append(["Release tow", func() -> void: _order(aid, "release"), "Drop the tractor beam", towing, towing])
	cells.append(["Report", func() -> void: link.request("channels.ally_report", {"ship": aid}),
		"Status report from %s. Console: 'tell %s report'" % [a["name"], a["name"]], false, true])
	for i in cells.size():
		var c: Array = cells[i]
		button(Rect2(x0 + (i % 4) * (bw + 4), yy + (i / 4) * 26, bw, 22), c[0], c[1], c[2], c[3], Look.ALLY, 11, Callable(), c[4])
	yy += 26 * ((cells.size() + 3) / 4) + 4
	text("Group", Vector2(x0, yy + 4), Look.TEXT_DIM, 11)
	var group: Variant = st.get("group") if st is Dictionary else null
	for g in [1, 2, 3]:
		var mine: bool = group != null and int(group) == g
		button(Rect2(x0 + 48 + (g - 1) * 30, yy, 26, 22), str(g),
			func() -> void: _order(aid, "leave" if mine else "join", null, null if mine else float(g)),
			"%s group %d; then 'tell %d ...' orders the whole group" % ["Leave" if mine else "Join", g, g], mine, Look.ALLY, 11)
	var x := x0 + 48 + 3 * 30 + 12
	var rules: Dictionary = catalogue.get("rules", {})
	var bays := float(acls.get("mass_capacity", 0.0)) > 0.0
	var docked: bool = ship.get("docked_to") != null and int(ship["docked_to"]) == aid
	button(Rect2(x, yy, 74, 22), "Undock" if docked else "Dock",
		func() -> void: issue({"type": "Dock", "ship_id": me, "host": null if docked else aid}),
		"Dock with %s to repair and resupply (range %s)" % [a["name"], thousands(float(rules.get("dock_range", 0.0)))] if bays
			else "The %s has no docking bays." % acls.get("name", ""), docked, Look.GOOD, 11, Callable(), bays or docked)
	button(Rect2(x + 78, yy, 74, 22), "Beam 20", func() -> void: issue({"type": "Transport", "ship_id": me, "target": aid, "count": 20}),
		"Beam 20 crew to %s (range %s, facing shields down). Console: 'beam %s <crew>'" % [a["name"], thousands(float(rules.get("beam_range", 0.0))), a["name"]],
		false, Look.CREW, 11)
	button(Rect2(x + 156, yy, size.x - 12 - (x + 156), 22), "Take command", func() -> void: link.request("orders.take_command", {"ship": aid}),
		"Beam aboard %s and command her. Console: 'beam %s'" % [a["name"], a["name"]], false, Look.FRIEND, 11)
