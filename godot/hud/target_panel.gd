class_name TargetPanel
extends PanelKit
## The Target panel (hud.TargetPanel): with no target, everything on sensors as buttons to pick one; with one,
## her name, range and bearing, what we know of her shields and what of ours bears on her, her schematic with a
## row per system group (click to aim there; target_view.py), and Scan, Tractor, Board and Hail.
## The rows' words come from the game (SeenFeed.rows, console/target_words.py).

const ROW := 15.0
const GROUP_KINDS := {   # sim/ship.TARGETABLE_GROUPS: the kinds each aim covers, to ring them on the schematic
	"propulsion": ["drive", "impulse"], "weapons": ["phaser", "tube", "launcher"], "shields": ["shield"],
	"power": ["reactor", "battery"], "sensors": ["sensors", "computer"], "cloak": ["cloak"], "tractor": ["tractor"],
	"crew": [], "relay": [],
}

var now := 0.0


func _init() -> void:
	super._init()
	title = "Target"
	accent = Look.HOSTILE


func min_height() -> float:
	return 236.0


func _process(delta: float) -> void:
	now += delta
	super._process(delta)


func body(y: float) -> void:
	var ship := own()
	var tid: Variant = ship.get("target")
	var c: Dictionary = picture.get("contacts", {}).get(str(int(tid)), {}) if tid != null else {}
	if ship.is_empty() or c.is_empty():
		_contact_list(ship, y)
		return
	var v: Dictionary = c["view"]
	var known := bool(v.get("identified", false))
	text(str(v.get("label", "")) if known else "Unidentified contact #%s" % v.get("id"), Vector2(12, y - 6),
		Look.HOSTILE if known else Look.UNKNOWN, 17, "display-semibold")
	var d := distance(c, ship)
	var brg := bearing(float(v["x"]) - float(ship["x"]), float(v["y"]) - float(ship["y"]))
	var rel := fposmod(brg - float(ship.get("course", 0.0)), 360.0)
	var line := "%s units · bearing %03d · mark %03d" % [thousands(d), roundi(brg), roundi(rel)]
	var cls := cls_of(str(v.get("cls", ""))) if v.get("cls") != null else {}
	if not cls.is_empty():
		line = "%s · %s" % [cls.get("name", ""), line]
	text(line, Vector2(12, y + 20), Look.TEXT_DIM, 12)
	var half := floorf(size.x / 2.0) - 24
	var sol := float(v.get("solution", 0.0))
	if sol > 0.0:
		text(_cut("Firing solution from our seeker: %ds left" % roundi(sol), half, 12),
			Vector2(12, y + 36), Look.EXHAUST.lerp(Color.WHITE, 0.45), 12)
	elif bool(v.get("exhaust", false)):
		text(_cut("Cloaked: placed by her plasma trail, give or take %s" % thousands(float(v.get("uncertainty", 0.0))), half, 12),
			Vector2(12, y + 36), Look.EXHAUST, 12)
	elif not bool(v.get("visible", false)):
		var lost := "Lost %ds ago: position a guess" % roundi(float(v.get("age", 0.0)))
		if width_of(lost, 12, "ui") > half:
			lost = "Lost %ds ago" % roundi(float(v.get("age", 0.0)))
		text(_cut(lost, half, 12), Vector2(12, y + 36), Look.CAUTION, 12)
	var aboard := int(c.get("our_boarders", 0)) if bool(v.get("visible", false)) else 0
	if aboard > 0:
		_boarding(Rect2(12, y + 36, half, 18), aboard, v)
	elif not cls.is_empty() and sol <= 0.0 and not bool(v.get("exhaust", false)) and bool(v.get("visible", false)):
		var aspect := fposmod(bearing(float(ship["x"]) - float(v["x"]), float(ship["y"]) - float(v["y"])) - float(v.get("course", 0.0)), 360.0)
		var k := 0
		var best := 999.0
		for i in 6:
			var off := absf(fposmod(aspect - HullDiagram.FACINGS[i] + 180.0, 360.0) - 180.0)
			if off < best:
				best = off
				k = i
		var opening := str(c.get("opening", ""))
		if opening != "":
			var how := "%d hits" % int(picture.get("harmonics", 0)) if opening == "stolen" else "harmonics"
			text("Shields open · %s" % how, Vector2(12, y + 36), Look.GOOD, 12)
		else:
			text("Her shield %d faces us" % (k + 1), Vector2(12, y + 36), Look.TEXT_DIM, 12)
	var bears := 0
	var ready := 0
	var banks: Array = ship.get("banks", [])
	for sid: Variant in banks:
		var b: Dictionary = ship.get("systems", {}).get(str(sid), {})
		if _bears(ship, b, brg):
			bears += 1
			if bool(b.get("ready", false)):
				ready += 1
	var in_range := d <= float(cls_of(str(ship.get("cls", ""))).get("banks_range", 0.0))
	var arc := "Banks %d/%d bear · %d charged · %s" % [bears, banks.size(), ready, "in range" if in_range else "too far"]
	if width_of(arc, 12, "ui") > floorf(size.x / 2.0) + 20:     # a narrow panel: the short form, never cut (hud.py)
		arc = "%d/%d bear · %d ready · %s" % [bears, banks.size(), ready, "in range" if in_range else "far"]
	text(_cut(arc, floorf(size.x / 2.0) + 20, 12), Vector2(size.x - 12, y + 36), Look.GOOD if in_range else Look.TEXT_DIM, 12, "ui", "topright")
	var bottom := size.y - 30
	_systems(Rect2(10, y + 56, size.x - 20, bottom - 6 - (y + 56)), ship, c)
	_actions(bottom, ship, c, d)
	_switch_row(ship, int(v.get("id", -1)), y - 4)


func _bears(ship: Dictionary, b: Dictionary, world_bearing: float) -> bool:
	var a: Variant = b.get("arc")
	if a == null:
		return false
	return in_arc(fposmod(world_bearing - float(ship.get("course", 0.0)), 360.0), float(a[0]), float(a[1]))


func _select(ship: Dictionary, target: int) -> void:
	issue({"type": "SelectTarget", "ship_id": int(ship["id"]), "target": target, "subsystem": ship.get("target_subsystem")})


## No target yet: everything on sensors, each row selects it.
func _contact_list(ship: Dictionary, y: float) -> void:
	var cs := sensed(ship) if not ship.is_empty() else []
	if ship.is_empty() or cs.is_empty():
		text("No target, and nothing on sensors.", Vector2(12, y), Look.TEXT_DIM, 13)
		return
	text("No target. Choose one (or click it on the map, or press Tab):", Vector2(12, y), Look.TEXT_DIM, 12)
	var yy := y + 20
	for i in cs.size():
		var c: Dictionary = cs[i]
		var v: Dictionary = c["view"]
		var last := i == cs.size() - 1
		if yy + 24 + (0 if last else 16) > size.y - 6:
			text("… and %d more (Tab cycles through all)" % (cs.size() - i), Vector2(12, yy), Look.TEXT_FAINT, 11)
			break
		var known := bool(v.get("identified", false))
		var name := str(v.get("label", "")) if known else "Unidentified #%s" % v.get("id")
		var brg := bearing(float(v["x"]) - float(ship["x"]), float(v["y"]) - float(ship["y"]))
		var what := str(cls_of(str(v["cls"])).get("name", "unknown class")) if v.get("cls") != null else "unknown class"
		var words := "%s  ·  %s  ·  %s  ·  bearing %03d" % [name, what, thousands(distance(c, ship)), roundi(brg)] \
			+ ("  ·  hazy" if float(v.get("haze", 0.0)) > 0.0 else "")
		var id := int(v["id"])
		button(Rect2(12, yy, size.x - 24, 22), words, func() -> void: _select(ship, id), "Target %s" % name, false,
			Look.HOSTILE if known else Look.UNKNOWN, 12)
		yy += 26


## With a target: the other contacts on sensors as small buttons, top right beside her name.
func _switch_row(ship: Dictionary, current: int, yy: float) -> void:
	var x := size.x - 12
	for c: Dictionary in sensed(ship):
		var v: Dictionary = c["view"]
		if int(v["id"]) == current:
			continue
		var name := contact_name(c)
		var w := width_of(name, 11) + 14
		if x - w < size.x / 2.0:
			break
		x -= w
		var id := int(v["id"])
		button(Rect2(x, yy, w, 20), name, func() -> void: _select(ship, id),
			"Switch target to %s (%s units)" % [name, thousands(distance(c, ship))], false,
			Look.HOSTILE if bool(v.get("identified", false)) else Look.UNKNOWN, 11)
		x -= 4


func _boarding(r: Rect2, aboard: int, v: Dictionary) -> void:
	var scan: Variant = v.get("scan")
	var theirs: Variant = (scan as Dictionary).get("crew") if scan is Dictionary else null
	var words := "Boarding: our %d vs her ~%d" % [aboard, int(theirs)] if theirs != null else "Boarding: our %d aboard" % aboard
	text(_cut(words, r.size.x, 12, "ui-semibold"), r.position, Look.CREW, 12, "ui-semibold")
	if theirs != null:
		var b := Rect2(r.position.x, r.position.y + 15, r.size.x, 2)
		draw_rect(b, Look.dim(Look.CREW, 0.3))
		draw_rect(Rect2(b.position, Vector2(floorf(b.size.x * aboard / maxf(1.0, aboard + int(theirs))), 2)), Look.CREW)


## Her schematic on the left, a row per system group on the right (target_view.draw_systems).
func _systems(area: Rect2, ship: Dictionary, c: Dictionary) -> void:
	var seen: Variant = c.get("seen")
	var v: Dictionary = c["view"]
	if not seen is Dictionary or v.get("cls") == null:
		para("Not identified yet: close in or scan her to see her systems.", area.position + Vector2(4, 4), area.size.x - 8, Look.TEXT_FAINT, 12)
		return
	var side := minf(area.size.y, minf(maxf(96.0, floorf(area.size.x * 0.42)), 180.0))
	var box := Rect2(area.position, Vector2(side, side))
	var aim: Variant = ship.get("target_subsystem")
	_schematic(box, ship, c, seen, aim)
	var rx := box.end.x + 10
	_rows(Rect2(rx, area.position.y, area.end.x - rx, area.size.y), ship, c, seen, aim)


func _aim(ship: Dictionary, tid: int, group: Variant) -> void:
	if group != null and ship.get("target_subsystem") == group:
		group = null
	issue({"type": "SelectTarget", "ship_id": int(ship["id"]), "target": tid, "subsystem": group})


func _schematic(box: Rect2, ship: Dictionary, c: Dictionary, seen: Dictionary, aim: Variant) -> void:
	var v: Dictionary = c["view"]
	var k := minf(box.size.x, box.size.y) / 125.0
	var ctr := box.get_center()
	_hull(cls_of(str(v["cls"])), ctr, k)
	var aimed: Array = GROUP_KINDS.get(str(aim), []) if aim != null else []
	var pulse := 0.6 + 0.4 * sin(now * 1000.0 / 260.0)
	var tid := int(v["id"])
	var systems: Dictionary = seen.get("systems", {})
	for sid: String in systems:
		var s: Dictionary = systems[sid]
		var kind := str(s.get("kind", ""))
		if kind == "shield":
			continue
		var pos: Array = s.get("pos", [0, 0])
		var p := (ctr + Vector2(float(pos[0]), -float(pos[1])) * k).floor()
		var r := 4.0 if kind == "reactor" or kind == "drive" else 3.0
		if s.get("damage") == null:
			draw_arc(p, r, 0, TAU, 16, Look.TEXT_FAINT, 1.0, true)
		elif bool(s.get("out", false)):
			draw_line(p - Vector2(r, r), p + Vector2(r, r), Look.DEAD, 2.0)
			draw_line(p + Vector2(-r, r), p + Vector2(r, -r), Look.DEAD, 2.0)
		else:
			draw_circle(p, r, Look.health(1.0 - float(s["damage"]) / 100.0), true, -1.0, true)
		if kind in aimed:
			draw_arc(p, r + 4.0, 0, TAU, 20, Look.dim(Look.CAUTION, pulse), 1.0, true)
		var g: Variant = s.get("aim")
		if g != null:
			add(Rect2(p - Vector2(6, 6), Vector2(12, 12)), func() -> void: _aim(ship, tid, g), str(s.get("tip", "")))
	_arcs(ctr, 58.0 * k, v)


## Her shield facings as we last saw them: bright where strong, red where down, grey where unknown.
func _arcs(ctr: Vector2, rad: float, v: Dictionary) -> void:
	var scan: Variant = v.get("scan")
	var assessed: Variant = v.get("assessed")
	var scanned: Array = (scan as Dictionary).get("shields", []) if scan is Dictionary else []
	var hit: Array = (assessed as Dictionary).get("shields", []) if assessed is Dictionary else []
	var n := scanned.size() if scan is Dictionary else hit.size()
	var fresh := assessed is Dictionary and (not scan is Dictionary or int(assessed.get("tick", 0)) >= int(scan.get("tick", 0)))
	for i in n:
		var val: Variant = scanned[i] if i < scanned.size() else null
		if fresh and i < hit.size() and hit[i] != null:
			val = hit[i]
		var facing: float = HullDiagram.FACINGS[i % 6]
		var col: Color
		if val == null:
			col = Look.dim(Look.TEXT_FAINT, 0.6)
		elif float(val) <= 0.5:
			col = Look.dim(Look.ALERT, 0.8)
		else:
			col = Look.ALERT.lerp(Look.SHIELD, maxf(0.0, float(val)) / 100.0)
		draw_arc(ctr, rad, deg_to_rad(facing - 90.0 - 27.0), deg_to_rad(facing - 90.0 + 27.0), 16, col, 2.0, true)


func _rows(r: Rect2, ship: Dictionary, c: Dictionary, seen: Dictionary, aim: Variant) -> void:
	var all: Array = seen.get("rows", [])
	var shown := all.slice(0, maxi(1, int(r.size.y / ROW)))
	if shown.is_empty():
		return
	var label_w := 0.0
	for w: Dictionary in shown:
		label_w = maxf(label_w, width_of(str(w["name"]), 11, "display"))
	label_w += 10
	var y := r.position.y
	var tid := int(c["view"]["id"])
	for w: Dictionary in shown:
		var key: Variant = w.get("key")
		var row := Rect2(r.position.x, y, r.size.x, ROW - 1)
		var on: bool = aim == key
		var hover := row.has_point(mouse)
		var acc := Look.HIVE if key == "relay" else Look.CAUTION
		if on or hover:
			_round(row, Look.BG_INPUT.lerp(acc, 0.22 if on else 0.08), 2)
		if on:
			_round(row, acc, 2, false)
		text(str(w["name"]), Vector2(row.position.x + 5, row.position.y + 1), Look.TEXT if on else Look.TEXT_DIM, 11, "display")
		var state := str(w.get("state", ""))
		text(state, Vector2(row.position.x + 5 + label_w, row.position.y + 1), target_tone(str(w.get("tone", ""))), 11)
		var detail := str(w.get("detail", ""))
		var room := row.end.x - 5 - (row.position.x + 5 + label_w + width_of(state, 11) + 8)
		if detail != "" and room > 30:
			text(_cut(detail, room, 10), Vector2(row.end.x - 5, row.position.y + 2),
				Look.CAUTION if detail.begins_with("back in") else Look.TEXT_FAINT, 10, "ui", "topright")
		add(row, func() -> void: _aim(ship, tid, key),
			str(w.get("tip", "")) + (". Click again to fire at her hull" if on and key != null else "") + " (R cycles)")
		y += ROW


## Scan, tractor, boarding and hailing, in a row, with how close we are to each range.
func _actions(yy: float, ship: Dictionary, c: Dictionary, d: float) -> void:
	var rules: Dictionary = catalogue.get("rules", {})
	var v: Dictionary = c["view"]
	var tid := int(v["id"])
	var me := int(ship["id"])
	var cls := cls_of(str(ship.get("cls", "")))
	var x := 12.0
	var pend := false
	for cc: Dictionary in picture.get("contacts", {}).values():
		pend = pend or cc.get("pending_scan") != null
	var scan: Variant = v.get("scan")
	var age: Variant = (int(picture.get("tick", 0)) - int(scan["tick"])) * float(rules.get("dt", 0.1)) if scan is Dictionary else null
	button(Rect2(x, yy, 66, 22), "Scanning" if pend else "Scan (X)", func() -> void: issue({"type": "Scan", "ship_id": me, "target": tid}),
		"A detailed sensor scan: her systems, crew and weapons" + (" (last one %ds old; right-click opens it)" % roundi(float(age)) if age != null else ""),
		false, Look.FRIEND, 12, (func() -> void: column.call("toggle_view", "scan")) if age != null else Callable(), not pend)
	x += 70
	var reach := float(cls.get("tractor_range", 0.0))
	if reach <= 0.0:
		reach = float(rules.get("tractor_range", 0.0))
	var has_tractor := bool(cls.get("has_tractor", false)) and ship.get("tractor") != null
	var holding := ship.get("tractor_target") != null and int(ship["tractor_target"]) == tid
	var tractor_ok := has_tractor and bool(ship.get("systems", {}).get(str(ship.get("tractor")), {}).get("intact", false))
	button(Rect2(x, yy, 70, 22), "Release" if holding else "Tractor",
		func() -> void: issue({"type": "Tractor", "ship_id": me, "target": null if holding else tid}),
		"Tractor beam: holds and drags the target (range %s). Console: 'tractor'" % thousands(reach) if has_tractor else "This ship has no tractor beam.",
		holding, Look.SHIELD, 12, Callable(), tractor_ok or holding)
	x += 74
	var n := int(ship.get("boarding_party", 0))
	var transporters := false
	for sid: Variant in ship.get("transporters", []):
		transporters = transporters or not bool(ship.get("systems", {}).get(str(sid), {}).get("destroyed", true))
	var beam := float(rules.get("beam_range", 0.0))
	button(Rect2(x, yy, 80, 22), "Board ×%d" % n, func() -> void: issue({"type": "Transport", "ship_id": me, "target": tid, "count": n}),
		"Beam %d crew across as a boarding party (range %s). Her shield facing us must be down, and ours facing her. Console: 'board <ship> <crew>'" % [n, thousands(beam)],
		false, Look.CREW, 12, Callable(), transporters)
	x += 84
	button(Rect2(x, yy, 56, 22), "Hail", func() -> void: link.request("channels.open", {"ship": tid}),
		"Open a channel to her captain: they answer, and the console is ready for what you want to say (demand surrender, order them off, threaten...). Console: 'hail <ship> <words>'",
		false, Look.HAIL)
	x += 64
	var note := "board inside %s" % thousands(beam)
	var col := Look.TEXT_FAINT
	if d <= reach:
		note = "in tractor and transporter range"
		col = Look.GOOD
	elif d <= beam:
		note = "in transporter range"
		col = Look.GOOD
	var aboard := int(c.get("our_boarders", 0))
	if aboard > 0:
		note = "our boarders aboard: %d" % aboard
		col = Look.CREW
	if size.x - 10 - x > 40:
		para(note, Vector2(x, yy - 1), size.x - 10 - x, col, 10, 12.0)


func _hull(cls: Dictionary, c: Vector2, k: float) -> void:
	var hull: Variant = cls.get("hull")
	if not hull is Dictionary:
		return
	var colour := Color8(120, 56, 56)
	var eng := colour.lerp(Color.WHITE, 0.25)
	for sh: Dictionary in (hull as Dictionary).get("shapes", []):
		var pts := HullDiagram.points(sh, c, k)
		if pts.size() < 3:
			continue
		var closed := pts.duplicate()
		closed.append(pts[0])
		var role := str(sh.get("role", "hull"))
		var fill := Look.dim(colour, 0.18) if role == "hull" else Look.dim(eng, 0.45)
		if role != "hull" and role != "nacelle":
			draw_polyline(closed, Look.dim(colour, 0.75), 1.0, true)
			continue
		if Geometry2D.triangulate_polygon(pts).size() > 0:
			draw_colored_polygon(pts, fill)
		draw_polyline(closed, colour if role == "hull" else eng, 1.0, true)
