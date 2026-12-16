class_name OrdersPanel
extends PanelKit
## The Orders tab (orders_panel.py): the captain's named orders and key macros, a card each: its name, what it
## does, and the key that runs it. A click runs it; a right-click shows every step. While a recording is on the
## tab shows it with Save and Discard; otherwise Record starts one.

const CARD_H := 34.0

var keys: Dictionary = {}         # the captain's key macros (settings), key -> line


func _init() -> void:
	super._init()
	title = "Orders"


func tab_label() -> String:
	var s: Dictionary = picture.get("session", {})
	var n: int = s.get("named_orders", {}).size()
	return "Orders · rec" if s.get("recording") != null else ("Orders · %d" % n if n > 0 else "Orders")


func _say(line: String) -> void:
	link.request("orders.say", {"text": line})


func body(y: float) -> void:
	var s: Dictionary = picture.get("session", {})
	var x0 := 10.0
	var w := size.x - 20
	var rec: Variant = s.get("recording")
	if rec is Dictionary:
		var n: int = rec.get("steps", []).size()
		text("● Recording %s · %d order%s" % [rec.get("name", ""), n, "" if n == 1 else "s"], Vector2(x0 + 2, y + 3), Look.ALERT, 12, "ui-medium")
		button(Rect2(size.x - 160, y, 70, 20), "Save", func() -> void: _say("record stop"), "Save it as a named order", false, Look.GOOD, 11)
		button(Rect2(size.x - 84, y, 72, 20), "Discard", func() -> void: _say("record off"), "Throw the recording away", false, Look.FRIEND, 11)
	else:
		text("Click to run · right-click for the steps", Vector2(x0 + 2, y + 3), Look.TEXT_FAINT, 11)
		button(Rect2(size.x - 84, y, 72, 20), "● Record", func() -> void: column.call("type_line", "record "),
			"Record the orders you give next as a named order", false, Look.ALERT, 11)
	y += 26
	var named: Dictionary = s.get("named_orders", {})
	var keyed := {}
	for k: String in keys:
		keyed[str(keys[k]).strip_edges().to_lower().trim_prefix("execute order ").strip_edges()] = k
	var cards: Array = []     # [name, what, key, line, steps]
	for o: Dictionary in named.values():
		var steps: Array = []
		for st: Dictionary in o.get("steps", []):
			steps.append(str(st.get("text", "")))
		var note := str(o.get("note", ""))
		cards.append([o["name"], note if note != "" else " · ".join(PackedStringArray(steps)), keyed.get(str(o["name"])), o["name"], steps])
	var sorted_keys := keys.keys()
	sorted_keys.sort()
	for k: String in sorted_keys:
		var v := str(keys[k])
		if named.has(v.strip_edges().to_lower().trim_prefix("execute order ").strip_edges()):
			continue
		cards.append([k, v, null, v, [v]])
	if cards.is_empty():
		para("No orders yet. Give a few orders after 'record <name>' and they're kept here.", Vector2(x0 + 2, y + 4),
			size.x - 14 - x0, Look.TEXT_DIM, 12, 18.0)
		return
	var running: Variant = s.get("running_order")
	for c: Array in cards:
		if y + CARD_H > size.y - 4:
			text("… more: type 'orders'", Vector2(x0 + 2, y + 2), Look.TEXT_FAINT, 11)
			break
		var r := Rect2(x0, y, w, CARD_H - 4)
		var hover := r.has_point(mouse)
		var live := running != null and str(running) == str(c[0])
		_round(r, Look.BG_PANEL_HI if hover or live else Look.BG_INPUT, 4)
		_round(r, Look.FRIEND if live else (Look.BORDER_HI if hover else Look.BORDER), 4, false)
		text(str(c[0]), r.position + Vector2(10, 7), Look.FRIEND, 13, "mono-medium")
		var nx := r.position.x + 10 + maxf(90.0, width_of(str(c[0]), 13, "mono-medium") + 14)
		var tail := 0.0
		if c[2] != null:
			var kw := width_of(str(c[2]), 11, "mono") + 12
			var kr := Rect2(r.end.x - kw - 8, r.position.y + 6, kw, 18)
			_round(kr, Look.BG_INPUT, 3)
			_round(kr, Look.BORDER_HI, 3, false)
			text(str(c[2]), kr.get_center(), Look.TEXT_DIM, 11, "mono", "center")
			tail = kw + 14
		text(_cut(str(c[1]), r.end.x - nx - tail - 8, 12), Vector2(nx, r.position.y + 8), Look.TEXT_DIM, 12)
		var line := str(c[3])
		var name := str(c[0])
		var steps: Array = c[4]
		add(r, func() -> void: _say(line), "Run %s" % name, func() -> void: column.call("show_steps", name, steps))
		y += CARD_H
