class_name MicPill
extends Control
## The mic pill by the order line (ui/battle/voice.py `_draw_mic`): a red dot that swells with the captain's voice
## while the key is held, "Hearing…" while the engine works, nothing otherwise.

var state := "idle"               # idle | listening | hearing | testing
var level := 0.0
var key := "right alt"
var _beat := 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	custom_minimum_size = Vector2(230, 26)


func _process(delta: float) -> void:
	_beat += delta
	visible = state != "idle"
	if visible:
		queue_redraw()


func _draw() -> void:
	var r := Rect2(Vector2.ZERO, size)
	var listening := state == "listening" or state == "testing"
	var edge := Look.ALERT if listening else Look.FRIEND
	var box := StyleBoxFlat.new()
	box.bg_color = Look.BG_PANEL_HI
	box.border_color = edge
	box.set_border_width_all(1)
	box.set_corner_radius_all(int(size.y / 2.0))
	draw_style_box(box, r)
	var c := Vector2(16, size.y / 2.0)
	var font := Look.font("ui")
	var text := ""
	if listening:
		draw_circle(c, 5.0, Look.ALERT)
		draw_arc(c, 7.0 + 6.0 * level, 0.0, TAU, 32, Look.ALERT * Color(1, 1, 1, 0.6), 1.0, true)
		text = "Listening · let go of " + key.capitalize() if state == "listening" else "Listening for the test…"
	else:
		var beat := 0.5 + 0.5 * sin(_beat * 6.0)
		draw_circle(c, 5.0, Look.BG.lerp(Look.FRIEND, beat))
		text = "Hearing…"
	draw_string(font, Vector2(30, size.y / 2.0 + 5.0), text, HORIZONTAL_ALIGNMENT_LEFT, size.x - 36, 12,
		Look.TEXT if listening else Look.TEXT_DIM)
