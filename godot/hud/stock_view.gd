class_name StockView
extends PanelKit
## Taking stock, drawn over the map as the Pygame screen draws it (ui/stock_view.py). Space stops a running fight
## and the map itself tells the captain what is going on: a ring and a few words beside each enemy (red: the most
## dangerous now, amber: the next), the read at the top left with a bar of the damage dealt against the damage
## taken over the last half minute, and the officers' tactics in a row along the map's foot, the one under the
## pointer (or the first) previewed on the map. Keys 1 to 3 or a click choose one; Space or Esc go back.
## The read comes from the game (`crew.stock`, crew/stock.py).

const RING := {"high": 30.0, "mid": 24.0}   # pixels: the ring round a ship that matters
const READ_W := 470.0
const CHIP_H := 72.0              # the least a tactic card stands; it grows to hold its officer's whole reason
const CHIP_LINES := 6             # the most reason lines a card holds
const REASON_SIZE := 11
const FEW := 4                    # up to this many enemies, even the quiet ones get words
const VEIL := 70                  # how much the map dims while the captain takes stock

var stock: Dictionary = {}        # crew.stock's answer
var place: Callable               # (ship id) -> Variant: her drawn point on the map, in this layer's coordinates
var own_id := -1
var rate := "paused"
var busy: Array = []              # names and cards already on the map, in this layer's coordinates
var pick: Callable                # (tactic: int) -> void
var chosen := 0                   # the tactic picked by keyboard (previewed when the pointer is on none)


func _init() -> void:
	super._init()
	framed = false
	mouse_filter = Control.MOUSE_FILTER_PASS


static func tone_colour(t: String) -> Color:
	return {"good": Look.GOOD, "caution": Look.CAUTION, "alert": Look.ALERT}.get(t, Look.TEXT_DIM)


static func level_colour(l: String) -> Color:
	return {"high": Look.ALERT, "mid": Look.CAUTION}.get(l, Look.TEXT_DIM)


static func _chip_w(area: Vector2, n: int) -> float:
	return floorf((area.x - 28 - 8 * (n - 1)) / maxi(1, n))


func _reason(words: String, w: float) -> PackedStringArray:
	var lines := wrap_lines(words, REASON_SIZE, w - 48)
	if lines.size() > CHIP_LINES:
		var rest := " ".join(lines.slice(CHIP_LINES - 1))
		lines = lines.slice(0, CHIP_LINES - 1)
		lines.append(_cut(rest, w - 48, REASON_SIZE))
	return lines


func _title(plan: Dictionary, w: float) -> PackedStringArray:
	var title := str(plan.get("title", ""))
	var lines := wrap_lines(title, 14, w - 56 - width_of(str(plan.get("name", "")), 11))
	if lines.size() <= 2:
		return lines
	return PackedStringArray([lines[0], _cut(" ".join(lines.slice(1)), w - 56, 14)])


func _chip_h(plan: Dictionary, w: float) -> float:
	return 24.0 + 20.0 * _title(plan, w).size() + 16.0 * _reason(str(plan.get("reason", "")), w).size()


## Where the tactics sit: an even row along the map's foot, all as tall as the longest reason needs.
func chip_rects(area: Vector2, plans: Array) -> Array:
	var out: Array = []
	var n := plans.size()
	if n <= 0:
		return out
	var gap := 8.0
	var pad := 14.0
	var w := _chip_w(area, n)
	var h := CHIP_H
	for p: Variant in plans:
		h = maxf(h, _chip_h(p if p is Dictionary else {}, w))
	var y := area.y - h - 10
	for i in n:
		out.append(Rect2(pad + i * (w + gap), y, w, h))
	return out


## The top of the tactic row, so other words on the map can keep above it.
func chips_top() -> float:
	var rects := chip_rects(size, stock.get("tactics", []))
	return (rects[0] as Rect2).position.y if not rects.is_empty() else size.y - 54.0


func previewed() -> int:
	var rects := chip_rects(size, stock.get("tactics", []))
	for i in rects.size():
		if (rects[i] as Rect2).has_point(mouse):
			return i
	return chosen if 0 <= chosen and chosen < rects.size() else 0


func read_rect() -> Rect2:
	return Rect2(12, 36, minf(READ_W, size.x - 24), 66)


func body(_y: float) -> void:
	if stock.is_empty():
		return
	draw_rect(Rect2(Vector2.ZERO, size), Color8(4, 8, 16, VEIL))
	var tactics: Array = stock.get("tactics", [])
	var shown := previewed()
	var previews: Array = stock.get("previews", [])
	if shown < previews.size():
		_preview(previews[shown])
	var taken: Array = busy.duplicate()
	taken.append(read_rect())
	taken.append_array(chip_rects(size, tactics))
	var notes: Array = stock.get("notes", [])
	var quiet := notes.size() > FEW        # a crowded fight: only the ships that matter get words
	var order := notes.duplicate()
	order.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return ["high", "mid", "low"].find(str(a["level"])) < ["high", "mid", "low"].find(str(b["level"])))
	var area := Rect2(Vector2.ZERO, size)
	for note: Dictionary in order:
		var at: Variant = place.call(int(note["ship_id"])) if place.is_valid() else null
		if not at is Vector2 or not area.has_point(at):
			continue
		var level := str(note["level"])
		var col := level_colour(level)
		if RING.has(level):
			_ring(at, RING[level], col)
		if quiet and level == "low":
			continue
		var spot: Variant = _tag_spot(at, str(note["words"]), taken)
		if spot is Rect2:
			draw_rect(spot, Color(Look.BG, 200.0 / 255.0))
			text(str(note["words"]), (spot as Rect2).position + Vector2(6, 2), col, 12)
			taken.append((spot as Rect2).grow(2))
	_read()
	_chips(tactics, shown)


func _read() -> void:
	var r := read_rect()
	var tone := str(stock.get("tone", "dim"))
	_panel(r, tone_colour(tone))
	text("TAKING STOCK · " + rate, r.position + Vector2(14, 8), Look.TEXT_DIM, 11, "display")
	text("Space: back to the fight", Vector2(r.end.x - 12, r.position.y + 7), Look.TEXT_FAINT, 11, "ui", "topright")
	var share: Variant = stock.get("share")
	var head_w := r.size.x - 28 - (150.0 if share != null else 0.0)
	text(_cut(str(stock.get("headline", "")), head_w, 16), r.position + Vector2(14, 26),
		tone_colour(tone) if tone != "dim" else Look.TEXT, 16)
	text(_cut(str(stock.get("detail", "")), r.size.x - 28, 11), r.position + Vector2(14, 48), Look.TEXT_FAINT, 11)
	if share != null:
		var bw := 130.0
		var b := Vector2(r.end.x - 144, r.position.y + 32)
		var ours := floorf(bw * float(share))
		if ours > 0:
			_round(Rect2(b, Vector2(ours, 8)), Look.FRIEND, 2)
		if bw - ours > 0:
			_round(Rect2(b + Vector2(ours, 0), Vector2(bw - ours, 8)), Look.HOSTILE, 2)


func _chips(tactics: Array, shown: int) -> void:
	var rects := chip_rects(size, tactics)
	if rects.is_empty():
		var r := Rect2(14, size.y - 44, 420, 32)
		_panel(r, Look.BORDER)
		text("No officer on the bridge to offer a tactic.", r.position + Vector2(12, 8), Look.TEXT_DIM, 13)
		return
	for i in rects.size():
		var plan: Dictionary = tactics[i]
		var r: Rect2 = rects[i]
		var on := i == shown
		var ink := Look.TEXT if on else Look.TEXT_DIM
		_panel(r, Look.CAUTION if on else Look.BORDER, 242)
		if on:
			_round(r, Look.CAUTION, 4, false)
		text(str(i + 1), r.position + Vector2(12, 9), Look.CAUTION, 18)
		text(str(plan.get("name", "")), Vector2(r.end.x - 10, r.position.y + 12), Look.TEXT_FAINT, 11, "ui", "topright")
		var y := r.position.y + 9
		for ln in _title(plan, r.size.x):
			text(ln, Vector2(r.position.x + 36, y), ink, 14)
			y += 20
		y += 4
		for ln in _reason(str(plan.get("reason", "")), r.size.x):
			text(ln, Vector2(r.position.x + 36, y), ink, REASON_SIZE)
			y += 16
		var k := i
		add(r, func() -> void:
			if pick.is_valid():
				pick.call(k), "; ".join(PackedStringArray(plan.get("lines", []))))


## The tactic on the map: a dashed arrow from each ship of ours to the enemy she would go for.
func _preview(marks: Array) -> void:
	for m: Dictionary in marks:
		var src: int = int(m["source"]) if m.get("source") != null else own_id
		var a: Variant = place.call(src) if place.is_valid() and src >= 0 else null
		if not a is Vector2:
			continue
		var b: Variant = place.call(int(m["to"])) if m.get("to") != null else null
		var col := Look.HAIL if str(m.get("kind", "")) == "hail" else Look.CAUTION
		if str(m.get("kind", "")) == "away":
			var ang := -PI / 2.0
			if b is Vector2:
				ang = ((a as Vector2) - (b as Vector2)).angle()
			_arrow(a, (a as Vector2) + Vector2.from_angle(ang) * 150.0, col)
		elif b is Vector2:
			var d := (a as Vector2).distance_to(b)
			if d < 30:
				continue
			_arrow(a, (a as Vector2).lerp(b, (d - 22) / d), col)


func _arrow(a: Vector2, b: Vector2, col: Color) -> void:
	var n := maxi(2, int(a.distance_to(b) / 12.0))
	for i in range(0, n, 2):
		draw_line(a.lerp(b, float(i) / n), a.lerp(b, float(i + 1) / n), col, 3.0)
	var ang := (b - a).angle()
	for d: float in [2.6, -2.6]:
		draw_line(b, b + Vector2.from_angle(ang + d) * 14.0, col, 3.0)


func _ring(at: Vector2, rad: float, col: Color) -> void:
	draw_circle(at, rad, Color(col, 16.0 / 255.0))
	draw_arc(at, rad, 0, TAU, 48, Color(col, 150.0 / 255.0), 2.0, true)


## Where her words go: below and right of her, else the other corners, clear of names, cards and other words.
func _tag_spot(at: Vector2, words: String, taken: Array) -> Variant:
	var w := width_of(words, 12) + 12
	var h := 20.0
	var area := Rect2(Vector2.ZERO, size)
	for d: Vector2 in [Vector2(16, 12), Vector2(16, -34), Vector2(-16 - w, 12), Vector2(-16 - w, -34), Vector2(16, 34),
			Vector2(-16 - w, 34)]:
		var r := Rect2((at + d).floor(), Vector2(w, h))
		if area.encloses(r) and _hit(r, taken) < 0:
			return r
	return null


static func _hit(r: Rect2, taken: Array) -> int:
	for i in taken.size():
		if (taken[i] as Rect2).intersects(r):
			return i
	return -1


func _panel(r: Rect2, accent: Color, alpha := 238) -> void:
	draw_rect(r, Color(Look.BG_PANEL, alpha / 255.0))
	_round(r, Look.BORDER_HI, 4, false)
	draw_line(r.position + Vector2(1, 1), r.position + Vector2(70, 1), accent, 2.0)
