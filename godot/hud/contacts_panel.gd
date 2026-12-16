class_name ContactsPanel
extends PanelKit
## The Contacts tab (hud.ContactsPanel): our other ships and every contact, nearest first, with what each is and
## how we hold her (tracking, hazy, lost, exhaust, a seeker's solution) and her range. A click on a contact
## targets her; a click on an ally gives her orders (the Fleet tab), a right-click centres the map on her.


func _init() -> void:
	super._init()
	title = "Contacts"


func min_height() -> float:
	return 90.0


func tab_label() -> String:
	var n := 0
	for c: Dictionary in picture.get("contacts", {}).values():
		if bool(c.get("view", {}).get("visible", false)):
			n += 1
	return "Contacts · %d" % n


func body(y: float) -> void:
	var ship := own()
	if ship.is_empty():
		return
	var sx := float(ship["x"])
	var sy := float(ship["y"])
	var rows: Array = []        # [distance, name, colour, id, note, is contact]
	for id: String in picture.get("own", {}):
		var s: Dictionary = picture["own"][id]
		if int(s["id"]) == int(ship["id"]) or not bool(s.get("exists", true)):
			continue
		var status := "" if bool(s.get("alive", true)) else " (%s)" % str(s.get("label", "")).get_slice("— ", 1)
		rows.append([Vector2(float(s["x"]) - sx, float(s["y"]) - sy).length(), str(s["name"]) + status, Look.ALLY,
			int(s["id"]), "%s · ally" % cls_of(str(s["cls"])).get("abbrev", ""), false])
	for id: String in picture.get("contacts", {}):
		var c: Dictionary = picture["contacts"][id]
		var v: Dictionary = c["view"]
		var known := bool(v.get("identified", false))
		var col := Look.HOSTILE if known else Look.UNKNOWN
		var visible := bool(v.get("visible", false))
		if bool(v.get("exhaust", false)):
			col = Look.EXHAUST
		elif not visible:
			col = Look.dim(col, 0.55)
		var what := str(cls_of(str(v["cls"])).get("abbrev", "?")) if v.get("cls") != null else "?"
		var state := ("hazy" if float(v.get("haze", 0.0)) > 0.0 else "tracking") if visible else ("exhaust" if bool(v.get("exhaust", false)) else "lost")
		if float(v.get("solution", 0.0)) > 0.0:
			col = Look.EXHAUST.lerp(Color.WHITE, 0.45)
			state = "solution %ds" % roundi(float(v["solution"]))
		rows.append([distance(c, ship), str(v.get("label", "")) if known else "Contact #%s" % v["id"], col, int(v["id"]),
			"%s · %s" % [what, state], true])
	rows.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0] if a[0] != b[0] else str(a[1]) < str(b[1]))
	var rh := 20.0
	var me := int(ship["id"])
	for k in rows.size():
		var row: Array = rows[k]
		var ry := y + k * rh
		if ry + rh + (0 if k == rows.size() - 1 else 14) > size.y - 4:
			text("+%d more" % (rows.size() - k), Vector2(12, ry), Look.TEXT_FAINT, 11)
			break
		var r := Rect2(4, ry - 2, size.x - 8, rh)
		var sid: int = row[3]
		var selected: bool = (ship.get("target") != null and int(ship["target"]) == sid) or column.get("selected_ally") == sid
		if selected:
			_round(r, Look.BG_PANEL_HI, 3)
		elif r.has_point(mouse):
			_round(r, Color8(16, 27, 49), 3)
		text(str(row[1]), Vector2(12, ry), row[2], 12)
		text(str(row[4]), Vector2(size.x * 0.48, ry), Look.TEXT_DIM, 11)
		text("%7s" % thousands(float(row[0])), Vector2(size.x - 12, ry), Look.TEXT, 12, "mono", "topright")
		if bool(row[5]):
			add(r, func() -> void: issue({"type": "SelectTarget", "ship_id": me, "target": sid, "subsystem": ship.get("target_subsystem")}),
				"Select as target")
		else:
			add(r, func() -> void: column.call("select_ally", sid), "Give this ally orders",
				func() -> void: column.call("center_on", sid))
