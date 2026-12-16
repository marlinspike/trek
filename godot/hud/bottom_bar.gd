class_name BottomBar
extends PanelKit
## The panel under the map (render._bottom): Run or Pause and the battle's speeds across its top, the bridge
## log in two columns (BRIDGE and COMPUTER) and the order line under them. The log and the order line are their
## own controls laid over it; this draws the frame, the time controls and the columns' headings.

const SPEEDS := [0.25, 0.5, 1.0, 2.0, 4.0]

var two_columns := true


func _init() -> void:
	super._init()
	framed = false


func _draw() -> void:
	spots.clear()
	frame("")
	var s: Dictionary = picture.get("session", {})
	var paused := bool(s.get("paused", true))
	var speed := float(s.get("speed", 1.0))
	var x := 10.0
	var y := 8.0
	button(Rect2(x, y, 70, 24), "Run" if paused else "Pause",
		func() -> void: link.request("clock.set", {"paused": not paused}), "Space", not paused, Look.GOOD, 12,
		Callable(), true, "play" if paused else "pause")
	x += 78
	for sp: float in SPEEDS:
		var v := sp
		button(Rect2(x, y, 46, 24), "%s×" % str(sp).trim_suffix(".0"), func() -> void: link.request("clock.set", {"speed": v}),
			"Simulation speed ([ and ])", absf(speed - sp) < 0.001)
		x += 50
	var area := Rect2(10, 40, size.x - 20, size.y - 76)
	var split := area.position.x + floorf(area.size.x * 0.56)
	var hint_room := (split - 70 if two_columns else size.x - 12) - (x + 8)
	for h: String in ["Orders also work while paused.", "Orders work paused."]:
		if width_of(h, 11) <= hint_room:
			text(h, Vector2(x + 8, y + 5), Look.TEXT_FAINT, 11)
			break
	if two_columns:
		var left_end := split - 10
		draw_line(Vector2(left_end + 10, area.position.y + 2), Vector2(left_end + 10, area.end.y - 4), Look.BORDER)
		text("BRIDGE", Vector2(left_end + 4, 14), Look.TEXT_FAINT, 10, "ui-semibold", "topright")
		text("COMPUTER", Vector2(left_end + 20, 14), Look.TEXT_FAINT, 10, "ui-semibold")
