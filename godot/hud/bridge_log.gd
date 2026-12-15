class_name BridgeLog
extends PanelContainer
## The bridge log: what the officers and the computer say, newest at the bottom, each line in its tone's colour,
## as the Pygame screen's log at the foot of the map (bridge on the left, the computer's readouts on the right).

const KEEP := 200

var _bridge := RichTextLabel.new()
var _computer := RichTextLabel.new()
var lines := 0


func _ready() -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 18)
	add_child(row)
	for box: RichTextLabel in [_bridge, _computer]:
		box.bbcode_enabled = true
		box.scroll_following = true
		box.selection_enabled = false
		box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.size_flags_vertical = Control.SIZE_EXPAND_FILL
		box.add_theme_font_size_override("normal_font_size", 14)
		box.add_theme_font_size_override("mono_font_size", 13)
		box.add_theme_constant_override("line_separation", 2)
		row.add_child(box)
		box.get_v_scroll_bar().self_modulate = Color(1, 1, 1, 0)     # the wheel still scrolls; no bar in the way
	_bridge.size_flags_stretch_ratio = 1.27


## Add a `Line` news item.
func add_line(item: Dictionary) -> void:
	var box := _bridge if str(item.get("channel", "computer")) == "bridge" else _computer
	var colour := Look.tone(str(item.get("tone", "text")))
	var text := str(item.get("text", "")).replace("[", "[lb]")
	if bool(item.get("mono", false)):
		text = "[code]" + text + "[/code]"
	box.append_text("[color=#%s]%s[/color]\n" % [colour.to_html(false), text])
	lines += 1
	if box.get_paragraph_count() > KEEP:
		box.remove_paragraph(0)
