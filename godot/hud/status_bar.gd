class_name StatusBar
extends Control
## The words across the top of the map: the battle's clock (in cycles) and speed at the left, the battle's name
## and the map's range at the right, and in the middle a quiet banner while the battle is paused.

var picture: Dictionary = {}
var view: View
var typing := false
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
	var tag := "PAUSED" if paused else ("%s×" % _speed_words(speed) if absf(speed - 1.0) > 0.01 else "")
	if typing and not paused:
		tag = "FOCUS %s×" % _speed_words(speed)
	if tag != "":
		draw_string(_bold, left + Vector2(120, 0), tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Look.CAUTION)
	var title := str(s.get("title", ""))
	var right := Vector2(view.rect.end.x - 14, view.rect.position.y + 22)
	_right(title, right, 13, Look.TEXT_DIM)
	_right("range %s" % _thousands(int(view.display_range())), right + Vector2(0, 18), 11, Look.TEXT_FAINT)
	if paused:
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
