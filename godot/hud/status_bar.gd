class_name StatusBar
extends Control
## The words across the top of the map: the battle's clock (in cycles) and speed at the left, the battle's name
## and the map's range at the right, and in the middle a quiet banner while the battle is paused.

var stock_open := false          # taking stock says itself; no paused banner over it
var picture: Dictionary = {}
var view: View
var typing := false
var captain_speed := -1.0         # the captain's own speed while focus has eased the battle (battle._focus)
var styles: Dictionary = {}       # career style names by key (the catalogue's styles)
const CONDITION_TONE := {"red": "alert", "yellow": "caution", "green": "good"}    # session/news.py ALERT_TONE
var _font: Font
var _mono: Font
var _bold: Font


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_font = Look.font("ui")
	_mono = Look.font("mono")
	_bold = Look.font("display-semibold")


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	if picture.is_empty():
		return
	var s: Dictionary = picture.get("session", {})
	var tick := int(picture.get("tick", 0))
	var per := 10.0
	var cycle := tick / per
	var paused := bool(s.get("paused", false))
	var speed := float(s.get("speed", 1.0))
	var left := Vector2(view.rect.position.x + 14, view.rect.position.y + 26)
	draw_string(_font, left, "Cycle", HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Look.TEXT)
	draw_string(_mono, left + Vector2(70, 0), "%.1f" % cycle, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Look.TEXT)
	# render._map_overlay_text: the captain's speed (or PAUSED), then the tags that apply, left to right
	var mine := captain_speed if typing and captain_speed > 0.0 else speed
	var state := "PAUSED" if paused else "%s×" % _speed_words(mine)
	var x := left.x + 120
	draw_string(_bold, Vector2(x, left.y), state, HORIZONTAL_ALIGNMENT_LEFT, -1, 14,
		Look.CAUTION if paused else Look.GOOD)
	x += _bold.get_string_size(state, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x + 16
	var tags: Array = []
	if typing:
		tags.append(["FOCUS ❚❚" if paused or speed <= 0.01 else "FOCUS %s×" % _speed_words(speed), Look.CAUTION])
	var condition := str(s.get("condition", "")) if s.get("condition") != null else ""
	if condition != "":
		tags.append(["CONDITION " + condition.to_upper(), Look.tone(CONDITION_TONE.get(condition, "text"))])
	var rec: Variant = s.get("recording")
	if rec is Dictionary:
		var lit := int(Time.get_ticks_msec() / 600.0) % 2 == 0
		tags.append(["● REC " + str(rec.get("name", "")), Look.ALERT if lit else Look.dim(Look.ALERT, 0.6)])
	var style := str(s.get("style", "")) if s.get("style") != null else ""
	if style != "":
		var broken := s.get("style_broken") != null
		tags.append([str(styles.get(style, style)).to_upper() + (" · broken" if broken else ""),
			Look.TEXT_FAINT if broken else Look.CREW])
	if PanelKit.alert > 0.0:
		tags.append(["RED ALERT", Look.TEXT_DIM.lerp(Look.ALERT, 0.8)])
	for t: Array in tags:
		var words := str(t[0])
		draw_string(_bold, Vector2(x, left.y - 1), words, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, t[1])
		x += _bold.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, 11).x + 16
	var title := str(s.get("title", ""))
	var right := Vector2(view.rect.end.x - 14, view.rect.position.y + 22)
	_right(title, right, 13, Look.TEXT_DIM)
	_right("range %s  ·  F1 controls" % _thousands(int(view.display_range())), right + Vector2(0, 18), 11,
		Look.TEXT_FAINT)
	if paused and not stock_open:
		var words := "PAUSED  ·  press Space to run"
		var w := _bold.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x
		var box := Rect2(view.rect.get_center().x - w / 2.0 - 16, view.rect.position.y + 10, w + 32, 30)
		draw_rect(box, Color(Look.BG_PANEL, 0.92))
		draw_rect(box, Look.CAUTION, false, 1.0)
		draw_string(_bold, box.position + Vector2(16, 21), words, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Look.CAUTION)


func _right(text: String, at: Vector2, size: int, colour: Color) -> void:
	var w := _font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	draw_string(_font, at - Vector2(w, 0), text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, colour)


static func _speed_words(x: float) -> String:
	return str(x).trim_suffix(".0")


static func _thousands(n: int) -> String:
	var s := str(absi(n))
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	return ("-" if n < 0 else "") + s + out
