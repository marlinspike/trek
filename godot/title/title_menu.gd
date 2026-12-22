class_name TitleMenu
extends PanelKit
## The title screen's words and buttons (scenes/title.gd), placed as on the Pygame main menu (ui/menu_scene.py):
## the subtitle under the title, then the buttons. Only what the Godot screen can do yet is offered: a quick battle,
## a patrol, and quitting; the rest of the Pygame menu comes with the Godot plan's menus (phase 4).

const SUBTITLE := "A TACTICAL STARSHIP SIMULATION  ·  A REMAKE OF BEGIN 2"

var items: Array = []             # [label, action, tip, key]
var caution := ""                 # "Press Esc again to quit", beside Quit
var reveal := 1.0


func _init() -> void:
	super()
	framed = false
	clip_contents = false


func body(_y: float) -> void:
	var a := clampf(reveal, 0.0, 1.0)
	modulate.a = a
	text(SUBTITLE, Vector2(84, 150), Look.TEXT_DIM, 14, "display")
	var y := 220.0
	var tip := ""
	for it: Array in items:
		var r := Rect2(84, y, 300, 42)
		button(r, str(it[0]).to_upper(), it[1], str(it[2]), false, Look.FRIEND, 16)
		if it[3] != "":
			text(str(it[3]), Vector2(r.end.x - 10, r.get_center().y - 6), Look.TEXT_FAINT, 11, "ui", "topright")
		if r.has_point(mouse):
			tip = str(it[2])
		if caution != "" and str(it[0]) == "Quit":
			text(caution, Vector2(r.end.x + 16, r.get_center().y - 8), Look.CAUTION, 13)
		y += 49.0
	if tip != "":
		text(tip, Vector2(84, y + 6), Look.TEXT_DIM, 13)
