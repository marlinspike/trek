class_name PanelKit
extends Control
## A side panel drawn the way the Pygame screen draws its panels (ui/theme.py and ui/widgets.py): a dark frame
## with its title in small capitals, words placed by their top-left corner, key-and-value rows, bars, and
## buttons that answer a click and a right-click. Every place that does something or explains itself adds a
## hot spot with `add`; the column shows the hovered spot's tip, as the Pygame screen does.
##
## A panel reads the picture and the catalogue the column gives it, and sends orders with `issue`, exactly as
## the Pygame panels call hud.issue: the order's wire form goes to the game (`orders.submit`).

const TRACK := 0.06               # the display face's extra space between letters, a fraction of its size (theme._TRACK)
const EASE := 7.0                 # per second: how fast a shown number closes on the real one (ui/tween.py)
const FLASH := 0.7                # seconds a changed number stays lit

var title := ""
var accent: Color = Look.FRIEND
var framed := true                # false inside the tabbed slot: the slot draws the frame and the tabs
var picture: Dictionary = {}
var catalogue: Dictionary = {}
var link: GameLink
var column: Node                  # the side column: toggles views, opens tabs
var detail := false               # every number: 'hud detail', or the mouse over the panel
var mouse := Vector2(-1, -1)      # in the panel's own coordinates, or off it
var spots: Array = []             # [Rect2, Callable action, String tip, Callable right] drawn this frame
var _shown: Dictionary = {}       # key -> [shown, target, flash, up]
var _fonts: Dictionary = {}
static var mouse_at: Variant = null   # a script's 'mouse X Y': where the mouse rests, in screen pixels
static var alert := 0.0           # 0..1: how far panel borders are tinted red this frame (red alert, theme.set_alert)


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_STOP
	clip_contents = true


func _process(delta: float) -> void:
	var k := 1.0 - exp(-EASE * delta)
	for key: String in _shown:
		var s: Array = _shown[key]
		s[0] = float(s[0]) + (float(s[1]) - float(s[0])) * k
		if absf(float(s[1]) - float(s[0])) < 0.05:
			s[0] = s[1]
		s[2] = maxf(0.0, float(s[2]) - delta)
	var m := get_local_mouse_position() if mouse_at == null else (mouse_at as Vector2) - get_global_rect().position
	mouse = m if Rect2(Vector2.ZERO, size).has_point(m) and is_visible_in_tree() else Vector2(-1, -1)
	queue_redraw()


func _draw() -> void:
	spots.clear()
	body(frame(title, accent) if framed else 2.0)


## What the panel draws below its header, from `y` down; a panel overrides it.
func body(_y: float) -> void:
	pass


## The name on its tab (a count may follow, "Contacts 3").
func tab_label() -> String:
	return title


## The height the panel needs for its contents (Panel.min_height).
func min_height() -> float:
	return 120.0


## An order to the game, in its wire form ({"type": "SetShields", "ship_id": 1, ...}), from the captain.
func issue(order: Dictionary) -> void:
	if link != null:
		link.request("orders.submit", {"order": order})


func own() -> Dictionary:
	if picture.get("player") == null:
		return {}
	return picture.get("own", {}).get(str(int(picture["player"])), {})


## A face by family; the display faces are spaced out a little at each size, console-style, as on the Pygame screen.
func font(family: String, px := 0) -> Font:
	var key := "%s:%d" % [family, px if family.begins_with("display") else 0]
	if not _fonts.has(key):
		var f := Look.font(family)
		if family.begins_with("display") and px > 0:
			var v := FontVariation.new()
			v.base_font = f
			v.spacing_glyph = roundi(px * TRACK)
			f = v
		_fonts[key] = f
	return _fonts[key]


func width_of(s: String, size: int, family := "ui") -> float:
	var f := font(family, size)
	var w := f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	if family.begins_with("display") and s.length() > 0:
		w -= roundi(size * TRACK)          # no space after the last letter
	return w


## The first way of saying it that fits `room` pixels, else the shortest.
func fit(tries: Array, room: float, size: int, family := "ui") -> String:
	for t: Variant in tries:
		if width_of(str(t), size, family) <= room:
			return str(t)
	return str(tries[-1]) if not tries.is_empty() else ""


## Words placed by a corner ("topleft", "topright", "center"), as theme.text places them; returns their box.
func text(s: String, at: Vector2, colour: Color, size := 12, family := "ui", anchor := "topleft") -> Rect2:
	var f := font(family, size)
	var w := width_of(s, size, family)
	var h := f.get_height(size)
	var pos := at
	match anchor:
		"topright": pos.x -= w
		"center": pos -= Vector2(w, h) / 2.0
		"midleft": pos.y -= h / 2.0
	draw_string(f, Vector2(roundf(pos.x), roundf(pos.y + f.get_ascent(size))), s, HORIZONTAL_ALIGNMENT_LEFT, -1, size, colour)
	return Rect2(pos, Vector2(w, h))


## The panel's frame and title; returns the y where its contents start (theme.panel).
func frame(title: String, accent: Color = Look.FRIEND, rect := Rect2()) -> float:
	var r := rect if rect.size != Vector2.ZERO else Rect2(Vector2.ZERO, size)
	var box := StyleBoxFlat.new()
	box.bg_color = Look.BG_PANEL
	box.border_color = border()
	box.set_border_width_all(1)
	box.set_corner_radius_all(4)
	draw_style_box(box, r)
	if title == "":
		return r.position.y + 8
	draw_line(r.position + Vector2(10, 1), r.position + Vector2(34, 1), accent, 2.0)
	text(title.to_upper(), r.position + Vector2(10, 5), Look.TEXT_DIM, 11, "display")
	return r.position.y + 26


## The panels' border colour, tinted red as far as the red alert has it (theme.border).
static func border() -> Color:
	return Look.BORDER.lerp(Look.ALERT, alert) if alert > 0.0 else Look.BORDER


## A dim key and its value in the mono face, `w` pixels apart (hud._kv).
func kv(at: Vector2, k: String, v: String, colour: Color = Look.TEXT, w := 92.0) -> void:
	text(k, at, Look.TEXT_DIM, 12)
	text(v, at + Vector2(w, 0), colour, 12, "mono")


func bar(r: Rect2, frac: float, colour: Color, bg: Color = Look.BAR_BG) -> void:
	_round(r, bg, 2)
	var f := clampf(frac, 0.0, 1.0)
	if f > 0.0:
		_round(Rect2(r.position, Vector2(maxf(1.0, floorf(r.size.x * f)), r.size.y)), colour, 2)


## A button (widgets.UI.button): its label shrinks a little, then is cut short, to fit; `active` fills it in
## the accent colour; `right` answers a right-click.
## `icon` ("play" or "pause") is drawn as shapes before the label, so no font has to carry the symbol (widgets.button).
func button(r: Rect2, label: String, action: Callable, tip := "", active := false, accent: Color = Look.FRIEND,
		size := 12, right := Callable(), enabled := true, icon := "") -> void:
	if r.size.x <= 0.0 or r.size.y <= 0.0:
		return                             # no room left in its row (a narrow panel): nothing to draw, as in Pygame
	var hover := r.has_point(mouse) and enabled
	var bg := Look.BG_PANEL_HI if hover else Look.BG_INPUT
	if active:
		bg = Look.BG_INPUT.lerp(accent, 0.28)
	_round(r, bg, 3)
	var edge := accent if (active or hover) and enabled else Look.BORDER
	_round(r, edge, 3, false)
	var family := "display" if label.length() <= 20 and not label.contains("·") else "ui-medium"
	var room := r.size.x - 8
	var floor_size := maxi(9, size - 2)
	while size > floor_size and width_of(label, size, family) > room:
		size -= 1
	var shown := label
	while shown.length() > 1 and width_of(shown, size, family) > room:
		shown = shown.substr(0, shown.length() - 2) + "…"
	var col := Look.TEXT if enabled else Look.TEXT_FAINT
	if icon != "":
		while shown.length() > 1 and width_of(shown, size, family) > room - 14:
			shown = shown.substr(0, shown.length() - 2) + "…"
		var lw := width_of(shown, size, family)
		var left := roundf(r.get_center().x - (lw + 13.0) / 2.0)
		var cy := roundf(r.get_center().y)
		if icon == "pause":
			draw_rect(Rect2(left, cy - 5, 3, 10), col)
			draw_rect(Rect2(left + 5, cy - 5, 3, 10), col)
		else:
			draw_colored_polygon(PackedVector2Array([Vector2(left, cy - 5), Vector2(left, cy + 5), Vector2(left + 8, cy)]), col)
		text(shown, Vector2(left + 13, cy), col, size, family, "midleft")
	else:
		text(shown, r.get_center(), col, size, family, "center")
	if enabled:
		add(r, action, tip, right)
	elif tip != "":
		add(r, Callable(), tip)


## A hot spot: a click runs `action`, a right-click `right`, and hovering shows `tip`.
func add(r: Rect2, action: Callable, tip := "", right := Callable()) -> void:
	spots.append([r, action, tip, right])


## The tip under the mouse, if any (the last spot added wins, as in widgets.UI).
func tip_here() -> String:
	for i in range(spots.size() - 1, -1, -1):
		if (spots[i][0] as Rect2).has_point(mouse):
			return str(spots[i][2])
	return ""


func _gui_input(ev: InputEvent) -> void:
	var b := ev as InputEventMouseButton
	if b == null or not b.pressed:
		return
	for i in range(spots.size() - 1, -1, -1):
		var s: Array = spots[i]
		if not (s[0] as Rect2).has_point(b.position):
			continue
		var c: Callable = s[1] if b.button_index == MOUSE_BUTTON_LEFT else s[3] if b.button_index == MOUSE_BUTTON_RIGHT else Callable()
		if c.is_valid():
			c.call()
			accept_event()
		return


## The number to show for `key`: it eases toward `value`, and a change of at least `step` lights it (Tweens.get).
func eased(key: String, value: float, step := 0.5) -> float:
	if not _shown.has(key):
		_shown[key] = [value, value, 0.0, true]
		return value
	var s: Array = _shown[key]
	if absf(value - float(s[1])) >= step:
		s[2] = FLASH
		s[3] = value > float(s[0])
	s[1] = value
	return float(s[0])


## `base`, lit while the number under `key` has just changed: brighter for a rise, warmer for a fall.
func lit(key: String, base: Color) -> Color:
	var s: Variant = _shown.get(key)
	if s == null or float(s[2]) <= 0.0:
		return base
	var hot := Color8(210, 255, 230) if bool(s[3]) else Color8(255, 200, 150)
	return base.lerp(hot, 0.8 * float(s[2]) / FLASH)


func tone(name: String) -> Color:
	return Look.PANEL_TONES.get(name, Look.TEXT)


func _round(r: Rect2, colour: Color, radius: int, filled := true) -> void:
	var box := StyleBoxFlat.new()
	box.set_corner_radius_all(radius)
	if filled:
		box.bg_color = colour
	else:
		box.bg_color = Color(0, 0, 0, 0)
		box.border_color = colour
		box.set_border_width_all(1)
	draw_style_box(box, r)


## Compass bearing of the world vector (dx, dy) (core/angles.bearing).
static func bearing(dx: float, dy: float) -> float:
	if dx == 0.0 and dy == 0.0:
		return 0.0
	return fposmod(rad_to_deg(atan2(dx, dy)), 360.0)


static func in_arc(rel: float, centre: float, width: float) -> bool:
	if width >= 360.0:
		return true
	return absf(wrapf(rel - centre, -180.0, 180.0)) <= width / 2.0


## "12,345": a number with thousands commas, as Python's {:,.0f}.
static func thousands(x: float) -> String:
	var n := roundi(x)
	var s := str(absi(n))
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	return ("-" if n < 0 else "") + s + out


## Words wrapped to `width` pixels, drawn from `at` with `step` between lines; returns the y under them.
func para(s: String, at: Vector2, width: float, colour: Color, size := 12, step := 16.0, family := "ui") -> float:
	var y := at.y
	for line in wrap_lines(s, size, width, family):
		text(line, Vector2(at.x, y), colour, size, family)
		y += step
	return y


func wrap_lines(s: String, size: int, width: float, family := "ui") -> PackedStringArray:
	var lines := PackedStringArray()
	for part in s.split("\n"):
		var line := ""
		for word in part.split(" ", false):
			var tried := word if line == "" else line + " " + word
			if line != "" and width_of(tried, size, family) > width:
				lines.append(line)
				line = word
			else:
				line = tried
		lines.append(line)
	return lines


## A ship's name as the panels give it: her label when identified, else "#id".
func contact_name(c: Dictionary) -> String:
	var v: Dictionary = c.get("view", {})
	return str(v.get("label", "")) if bool(v.get("identified", false)) else "#%s" % v.get("id", "?")


## The contacts our sensors see now, nearest first (TargetPanel._sensed).
func sensed(ship: Dictionary) -> Array:
	var out: Array = []
	for id: String in picture.get("contacts", {}):
		var c: Dictionary = picture["contacts"][id]
		if bool(c.get("view", {}).get("visible", false)):
			out.append(c)
	var sx := float(ship.get("x", 0.0))
	var sy := float(ship.get("y", 0.0))
	out.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return Vector2(float(a["view"]["x"]) - sx, float(a["view"]["y"]) - sy).length() \
			< Vector2(float(b["view"]["x"]) - sx, float(b["view"]["y"]) - sy).length())
	return out


func distance(c: Dictionary, ship: Dictionary) -> float:
	return Vector2(float(c["view"]["x"]) - float(ship.get("x", 0.0)), float(c["view"]["y"]) - float(ship.get("y", 0.0))).length()


func cls_of(id: String) -> Dictionary:
	return catalogue.get("classes", {}).get(id, {})


## A tone of the target's words (console/target_words.py): "health:0.62" is a health colour.
func target_tone(t: String) -> Color:
	if t.begins_with("health:"):
		return Look.health(float(t.get_slice(":", 1)))
	return {"alert": Look.ALERT, "caution": Look.CAUTION, "good": Look.GOOD, "hive": Look.HIVE}.get(t, Look.TEXT_FAINT)


## `s`, cut short with an ellipsis to fit `room` pixels (theme.fit).
func _cut(s: String, room: float, size: int, family := "ui") -> String:
	if width_of(s, size, family) <= room:
		return s
	var t := s
	while t.length() > 1 and width_of(t + "…", size, family) > room:
		t = t.substr(0, t.length() - 1)
	return t.strip_edges() + "…"


## A soft shadow under a card, so it sits above the map (theme.shadow): only the rim past the card shows.
func _shadow(box: Rect2) -> void:
	for i in 4:
		var grow := 2.0 + 2.0 * i
		draw_rect(Rect2(box.position + Vector2(0, 4), box.size).grow(grow), Color(0, 0, 0, 0.10 - 0.02 * i))


## At most `most` of `lines`; if some are left out the last one kept ends with an ellipsis (theme.clip_lines).
func _clip_lines(lines: PackedStringArray, most: int, px: int, room: float) -> PackedStringArray:
	if most <= 0:
		return PackedStringArray()
	if lines.size() <= most:
		return lines
	var kept := lines.slice(0, most)
	kept[most - 1] = _cut(kept[most - 1] + " " + lines[most], room, px)
	if not kept[most - 1].ends_with("…"):
		kept[most - 1] = _cut(kept[most - 1].strip_edges() + "…", room, px)
	return kept
