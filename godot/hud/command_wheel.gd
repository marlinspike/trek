class_name CommandWheel
extends PanelKit
## The command wheel [E], as the Pygame screen draws it (ui/wheel.py): right-click a ship (or press E for your target)
## and pick an order. Every slice is a console line from the catalogue's `wheels` (content/data/wheel.toml, or the
## captain's config/wheel.toml), run as if typed, so the log shows the line and the captain learns the console.
## Eight slices clockwise from the top; a slice with choices of its own opens a second ring when the mouse rests
## on it. Keys 1 to 8 pick a slice too; Esc, E, a right-click or a click outside close it.

const INNER := 36.0                # radii: the hub, the slices, the second ring
const OUTER := 118.0
const RING := 176.0
const OPEN_TIME := 0.14            # seconds the wheel takes to open

var ship_id := -1
var kind := ""                     # enemy, ally or own
var ship_name := ""
var slices: Array = []             # [{label, line, station, ring: [{label, line, station}]}]
var centre := Vector2.ZERO          # in this layer's coordinates
var age := 0.0
var hover: Variant = null           # the slice under the mouse
var sub: Variant = null             # the slice whose second ring is open
var sub_hover: Variant = null
var preview := ""                   # the line a click would run, shown under the wheel


func _init() -> void:
	super._init()
	framed = false
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _process(delta: float) -> void:
	if visible:
		age += delta
		queue_redraw()


func open(id: int, what: String, name: String, rows: Array, at: Vector2) -> void:
	ship_id = id
	kind = what
	ship_name = name
	slices = rows.slice(0, 8)
	centre = at
	age = 0.0
	hover = null
	sub = null
	sub_hover = null
	visible = true


func close() -> void:
	visible = false
	ship_id = -1


# ------------------------------------------------------------------ geometry (degrees clockwise from the top)

func _angles(i: int, n: int) -> Vector2:
	var w := 360.0 / n
	return Vector2(i * w - w / 2.0, i * w + w / 2.0)


func _ring_of(i: Variant) -> Array:
	return slices[int(i)].get("ring", []) if i != null else []


func _sub_angles(j: int) -> Vector2:
	var a := _angles(int(sub), slices.size())
	var ring := _ring_of(sub)
	var span := maxf(a.y - a.x, 26.0 * ring.size())
	var mid := (a.x + a.y) / 2.0
	var w := span / ring.size()
	var s := mid - span / 2.0 + j * w
	return Vector2(s, s + w)


static func _in(a: float, lo: float, hi: float) -> bool:
	return fposmod(a - lo, 360.0) < hi - lo


## ["slice", i], ["ring", j], ["hub", null] or ["out", null] for a point.
func locate(pos: Vector2) -> Array:
	var d := pos - centre
	var r := d.length()
	var ang := fposmod(rad_to_deg(atan2(d.x, -d.y)), 360.0)
	if r < INNER:
		return ["hub", null]
	if r <= OUTER:
		for i in slices.size():
			var a := _angles(i, slices.size())
			if _in(ang, a.x, a.y):
				return ["slice", i]
	if r <= RING + 10 and sub != null:
		for j in _ring_of(sub).size():
			var a := _sub_angles(j)
			if _in(ang, a.x, a.y):
				return ["ring", j]
	return ["out", null]


# ------------------------------------------------------------------ input

func move(pos: Vector2) -> void:
	var at := locate(pos)
	if at[0] == "slice":
		hover = at[1]
		sub_hover = null
		sub = at[1] if not _ring_of(at[1]).is_empty() else null
	elif at[0] == "ring":
		sub_hover = at[1]
	else:
		hover = null if at[0] == "hub" else hover
		sub_hover = null


## What a click now would run: the ring choice under the mouse, else the slice (unless it only opens a ring).
func chosen() -> Variant:
	if sub != null and sub_hover != null:
		return _ring_of(sub)[int(sub_hover)]
	if hover != null and _ring_of(hover).is_empty():
		return slices[int(hover)]
	return null


## A left click: the slice to run, "stay" (it opened a ring), or null (outside: close).
func click(pos: Vector2) -> Variant:
	move(pos)
	var pick: Variant = chosen()
	if pick != null:
		return pick
	return "stay" if locate(pos)[0] in ["slice", "hub", "ring"] else null


## Keys 1 to 8: that slice (or, with a ring open, that choice in it).
func key(n: int) -> Variant:
	if sub != null and hover == sub and 0 <= n and n < _ring_of(sub).size():
		return _ring_of(sub)[n]
	if 0 <= n and n < slices.size():
		if not _ring_of(n).is_empty():
			hover = n
			sub = n
			return "stay"
		return slices[n]
	return null


## A slice's line for this ship: {ship} her name, {me} ours, {target} our target (or her).
static func fill(line: String, ship: String, me: String, target: Variant) -> String:
	return line.replace("{ship}", ship).replace("{me}", me).replace("{target}", str(target) if target != null else ship)


# ------------------------------------------------------------------ drawing

func _draw() -> void:
	if not visible or slices.is_empty():
		return
	var k := minf(1.0, age / OPEN_TIME)
	var ease := 1.0 - pow(1.0 - k, 3.0)
	var n := slices.size()
	var r_out := INNER + (OUTER - INNER) * ease
	for i in n:
		var a := _angles(i, n)
		var col: Color = MapCards.STATION_COLOR.get(str(slices[i].get("station", "")), Look.FRIEND)
		var hot: bool = hover != null and int(hover) == i
		_sector(INNER, r_out, a.x + 1.2, a.y - 1.2, Color(Look.BG_PANEL.lerp(col, 0.32 if hot else 0.06), 236.0 / 255.0 * ease))
		_arc(r_out - 1, a.x + 1.2, a.y - 1.2, Color(Look.BORDER.lerp(col, 0.9 if hot else 0.35), ease), 2.0 if hot else 1.0)
	if sub != null:
		var col: Color = MapCards.STATION_COLOR.get(str(slices[int(sub)].get("station", "")), Look.FRIEND)
		for j in _ring_of(sub).size():
			var a := _sub_angles(j)
			var hot: bool = sub_hover != null and int(sub_hover) == j
			_sector(OUTER + 4, RING, a.x + 1.0, a.y - 1.0, Color(Look.BG_PANEL.lerp(col, 0.36 if hot else 0.1), 238.0 / 255.0))
			_arc(RING - 1, a.x + 1.0, a.y - 1.0, Look.BORDER.lerp(col, 0.9 if hot else 0.4), 2.0 if hot else 1.0)
	draw_circle(centre, INNER - 3, Color(Look.BG_PANEL_HI, 240.0 / 255.0 * ease))
	draw_arc(centre, INNER - 3, 0, TAU, 48, Color(Look.BORDER_HI, ease), 1.0, true)
	if k < 1.0:
		return
	for i in n:
		var a := _angles(i, n)
		var mid := deg_to_rad((a.x + a.y) / 2.0)
		var rr := (INNER + OUTER) / 2.0 + 4
		var p := centre + Vector2(sin(mid), -cos(mid)) * rr
		var s: Dictionary = slices[i]
		var col: Color = MapCards.STATION_COLOR.get(str(s.get("station", "")), Look.FRIEND)
		var hot: bool = hover != null and int(hover) == i
		if s.get("station") != null and str(s.get("station")) != "":
			MapCards.station_mark(self, str(s["station"]), p + Vector2(0, -11), 5.0, col if hot else Look.dim(col, 0.75))
		var label := str(s.get("label", "?")) + (" ›" if not _ring_of(i).is_empty() else "")
		var fam := "ui-semibold" if hot else "ui-medium"
		text(label, Vector2(p.x - width_of(label, 12, fam) / 2.0, p.y + 1), Look.TEXT if hot else Look.TEXT_DIM, 12, fam)
		var num := centre + Vector2(sin(mid), -cos(mid)) * (OUTER - 10)
		text(str(i + 1), num - Vector2(width_of(str(i + 1), 10, "mono") / 2.0, 7), Look.TEXT_FAINT, 10, "mono")
	if sub != null:
		var ring := _ring_of(sub)
		for j in ring.size():
			var a := _sub_angles(j)
			var mid := deg_to_rad((a.x + a.y) / 2.0)
			var p := centre + Vector2(sin(mid), -cos(mid)) * ((OUTER + RING) / 2.0 + 2)
			var hot: bool = sub_hover != null and int(sub_hover) == j
			var fam := "ui-semibold" if hot else "ui-medium"
			var label := str(ring[j].get("label", "?"))
			text(label, p - Vector2(width_of(label, 12, fam) / 2.0, 8), Look.TEXT if hot else Look.TEXT_DIM, 12, fam)
	var short := ship_name if ship_name.length() <= 11 else ship_name.substr(0, 10) + "…"
	text(short, centre - Vector2(width_of(short, 11, "ui-semibold") / 2.0, 8), Look.TEXT, 11, "ui-semibold")
	if preview != "":
		var msg := "› " + preview
		var w := width_of(msg, 12, "mono") + 20
		var size_r := OUTER + (RING - OUTER if sub != null else 0.0) + 20
		var box := Rect2(centre.x - w / 2.0, centre.y + size_r - 14, w, 24)
		_round(box, Look.BG_INPUT, 4)
		_round(box, Look.BORDER_HI, 4, false)
		text(msg, box.position + Vector2(10, 4), Look.FRIEND, 12, "mono")


func _sector(r0: float, r1: float, a0: float, a1: float, col: Color) -> void:
	var steps := maxi(3, int((a1 - a0) / 4.0))
	var pts := PackedVector2Array()
	for s in steps + 1:
		var a := deg_to_rad(a0 + (a1 - a0) * s / steps)
		pts.append(centre + Vector2(sin(a), -cos(a)) * r1)
	for s in range(steps, -1, -1):
		var a := deg_to_rad(a0 + (a1 - a0) * s / steps)
		pts.append(centre + Vector2(sin(a), -cos(a)) * r0)
	draw_colored_polygon(pts, col)


func _arc(r: float, a0: float, a1: float, col: Color, width: float) -> void:
	var steps := maxi(3, int((a1 - a0) / 4.0))
	var pts := PackedVector2Array()
	for s in steps + 1:
		var a := deg_to_rad(a0 + (a1 - a0) * s / steps)
		pts.append(centre + Vector2(sin(a), -cos(a)) * r)
	draw_polyline(pts, col, width, true)
