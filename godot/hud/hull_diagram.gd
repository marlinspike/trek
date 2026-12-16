class_name HullDiagram
extends RefCounted
## The damage-assessment diagram (hud.hull_diagram): her hull seen from above, each system a dot where it sits,
## coloured by its health, rings round the ones under repair (a bright double one for the repair priority), and
## her shields as arcs round her with their strength. Drawn into a PanelKit, which also takes its hover tips.

const FACINGS := [0.0, 60.0, 300.0, 120.0, 240.0, 180.0]   # shields 1-6, degrees off the bow (sim/ship.py)
const ARC := 27.0
## The hand-built art under the diagram is dimmed to about half (hud.PORTRAIT_LIGHT 128, 134, 146), squared to
## linear light because the HDR 2D screen multiplies colours in linear light.
const PORTRAIT_LIGHT := Color(0.221, 0.243, 0.296)


## `ship` is her ShipFeed; `repairing` the system ids under repair. `numbers` writes each shield's strength.
static func draw(kit: PanelKit, ship: Dictionary, box: Rect2, now: float, numbers := true, shields := true,
		on_click := Callable(), highlight: Array = []) -> void:
	var k := minf(box.size.x, box.size.y) / 125.0
	var c := box.get_center()
	var cls: Dictionary = kit.catalogue.get("classes", {}).get(str(ship.get("cls", "")), {})
	var art := _hull(kit, cls, c, k)
	var pulse := 0.55 + 0.45 * sin(now * 1000.0 / 220.0)
	var systems: Dictionary = ship.get("systems", {})
	var repairing: Array = ship.get("under_repair", [])
	var priority := str(ship.get("repair_priority", ""))
	var click := on_click if on_click.is_valid() else func() -> void: pass
	for sid: String in systems:
		var x: Dictionary = systems[sid]
		var kind := str(x.get("kind", ""))
		if kind == "shield":
			continue
		var pos: Array = x.get("pos", [0, 0])
		var p := (c + Vector2(float(pos[0]), -float(pos[1])) * k).floor()
		var r := 4.0 if kind == "reactor" or kind == "drive" else 3.0
		var quiet := art and bool(x.get("intact", false))   # on her picture a sound system is a small quiet dot
		if quiet:
			r -= 1.0
		if kind in highlight:
			kit.draw_arc(p, r + 3.0, 0, TAU, 20, Look.CAUTION, 1.0, true)
		var fixing := sid in repairing
		if fixing:
			var prio := kind == priority
			kit.draw_arc(p, r + (4.0 if prio else 3.0), 0, TAU, 20, Look.dim(Look.REPAIR, pulse), 2.0 if prio else 1.0, true)
		var destroyed := bool(x.get("destroyed", false))
		var state := "destroyed" if destroyed else "intact" if bool(x.get("intact", false)) else "%d%%" % (100 - int(x.get("damage", 0)))
		kit.add(Rect2(p - Vector2(r + 3, r + 3), Vector2(2 * r + 6, 2 * r + 6)), click,
			"%s: %s%s" % [x.get("label", sid), state, " · under repair" if fixing else ""])
		var dot := Look.health(_health(x), destroyed)
		kit.draw_circle(p, r, Look.dim(dot, 0.75) if quiet else dot, true, -1.0, true)
	if not shields:
		return
	var rad := 58.0 * k
	var ids: Array = ship.get("shields", [])
	for i in ids.size():
		var sh: Dictionary = systems.get(str(ids[i]), {})
		var facing: float = FACINGS[i % 6]
		var destroyed := bool(sh.get("destroyed", false))
		var eff := float(sh.get("effective", 0.0) if sh.get("effective") != null else 0.0)
		var up := bool(sh.get("up", false))
		var col: Color
		if destroyed:
			col = Look.DEAD
		elif not up or eff <= 0.5:
			col = Look.dim(Look.ALERT, 0.6)
		else:
			col = Look.ALERT.lerp(Look.SHIELD, eff / 100.0)
		var a0 := deg_to_rad(facing - 90.0 - ARC)
		var a1 := deg_to_rad(facing - 90.0 + ARC)
		kit.draw_arc(c, rad, a0, a1, 16, col, 4.0 if bool(sh.get("reinforced", false)) else 3.0, true)
		var flash := float(sh.get("flash", 0.0) if sh.get("flash") != null else 0.0)
		if flash > 0.0:              # just hit: the facing flares, red if it has gone down
			var hot := Look.ALERT if destroyed or not up else Color.WHITE
			var f := minf(1.0, flash / 0.5)
			kit.draw_arc(c, rad, a0, a1, 16, col.lerp(hot, f), 4.0, true)
			kit.draw_arc(c, rad + 4.0, a0, a1, 16, Look.BG_PANEL.lerp(hot, 0.7 * f), 2.0, true)
		var mid := deg_to_rad(facing)
		var lp := c + Vector2(sin(mid), -cos(mid)) * (rad + 11.0)
		var shown := kit.eased("shield%s.%d" % [ship.get("id", 0), i], eff, 3.0)
		if numbers or destroyed:
			kit.text("%d" % roundi(shown) if not destroyed else "×", lp, kit.lit("shield%s.%d" % [ship.get("id", 0), i], col), 10, "mono", "center")
		var words := "destroyed" if destroyed else "down" if not up else "%d%%" % roundi(eff)
		kit.add(Rect2(lp - Vector2(12, 8), Vector2(24, 16)), click, "Shield %d: %s" % [i + 1, words])


static func _health(x: Dictionary) -> float:
	var h: Variant = x.get("health")
	return float(h) if h != null else 1.0 - float(x.get("damage", 0)) / 100.0


## Her hull in her side's dim colour, faintly filled (draw_hull with FRIEND_DIM, fill 0.18), or her hand-built
## picture, dimmed. True when it drew the picture.
static func _hull(kit: PanelKit, cls: Dictionary, c: Vector2, k: float) -> bool:
	var hull: Variant = cls.get("hull")
	if not hull is Dictionary:
		return false
	var art_id := str((hull as Dictionary).get("class_id", ""))
	if art_id in Art.SHOWPIECES:       # the title screen's Enterprise, dimmed so the systems on her read clearly
		var tex := Art.sprite(art_id, 0.0)
		if tex != null:
			var size := tex.get_size() * (k / Art.SHOWPIECE_PX)
			var centre := c + Vector2(0.0, -Art.SHOWPIECE_CENTRE_Y * k)
			kit.draw_texture_rect(tex, Rect2(centre - size / 2.0, size), false, PORTRAIT_LIGHT)
			return true
	var colour := Look.FRIEND_DIM
	var eng := colour.lerp(Color.WHITE, 0.25)
	for sh: Dictionary in (hull as Dictionary).get("shapes", []):
		var pts := points(sh, c, k)
		if pts.size() < 3:
			continue
		var closed := pts.duplicate()
		closed.append(pts[0])
		var role := str(sh.get("role", "hull"))
		if role == "hull":
			if Geometry2D.triangulate_polygon(pts).size() > 0:
				kit.draw_colored_polygon(pts, Look.dim(colour, 0.18))
			kit.draw_polyline(closed, colour, 1.0, true)
		elif role == "nacelle":
			if Geometry2D.triangulate_polygon(pts).size() > 0:
				kit.draw_colored_polygon(pts, Look.dim(eng, 0.45))
			kit.draw_polyline(closed, eng, 1.0, true)
		else:
			kit.draw_polyline(closed, Look.dim(colour, 0.75), 1.0, true)
	return false


## A hull shape's points on screen, bow up, `k` pixels per hull unit about `c` (hulls.transform at course 0).
static func points(sh: Dictionary, c: Vector2, k: float) -> PackedVector2Array:
	var pts := PackedVector2Array()
	if str(sh.get("kind", "")) == "poly":
		for q: Array in sh.get("points", []):
			pts.append(c + Vector2(float(q[0]), -float(q[1])) * k)
	else:
		var ctr: Array = sh.get("center", [0, 0])
		var rr: Array = sh.get("radii", [1, 1])
		for i in 18:
			var a := TAU * i / 18.0
			pts.append(c + Vector2(float(ctr[0]) + cos(a) * float(rr[0]), -(float(ctr[1]) + sin(a) * float(rr[1]))) * k)
	return pts
