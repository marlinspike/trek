class_name ProposalCard
extends PanelContainer
## An officer's proposal: who suggests what, with Y to make it so and N to belay (Ctrl+Y and Ctrl+N while the
## captain is typing), or 1 to 4 for an officer's choices, and a thin bar for how long the offer stands. It
## shows whatever the picture's session says is waiting, so it goes away when the game says the moment passed.

var _who := Label.new()
var _what := Label.new()
var _keys := Label.new()
var _bar := ColorRect.new()
var _life := 8.0
var _born := 0.0
var _text := ""


func _ready() -> void:
	add_theme_stylebox_override("panel", PanelStyle.box(0.94, Look.CREW.darkened(0.35)))
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	add_child(v)
	_who = PanelStyle.label("", 12, Look.CREW, "ui-semibold")
	_what = PanelStyle.label("", 15, Look.TEXT)
	_what.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_what.custom_minimum_size = Vector2(440, 0)
	_keys = PanelStyle.label("", 12, Look.TEXT_DIM, "mono")
	_bar.color = Color(Look.CREW, 0.6)
	_bar.custom_minimum_size = Vector2(0, 2)
	for c: Control in [_who, _what, _keys, _bar]:
		v.add_child(c)
	visible = false


## Show the picture's waiting proposal (`session.proposal`), or hide when there is none.
func show_proposal(waiting: Variant, now: float, typing: bool) -> void:
	if not waiting is Dictionary:
		visible = false
		_text = ""
		return
	var p: Dictionary = waiting.get("proposal", {})
	var text := str(p.get("text", ""))
	if text != _text:
		_text = text
		_born = now - float(p.get("age", 0.0))
		_life = maxf(0.5, float(waiting.get("life", 8.0)))
	visible = true
	var station := str(p.get("station", ""))
	_who.text = ("%s · %s" % [str(p.get("name", "")), station]).to_upper() if station != "" else str(p.get("name", "")).to_upper()
	_what.text = text
	var choices: Array = p.get("choices", [])
	if choices.is_empty():
		_keys.text = ("Ctrl+Y make it so   Ctrl+N belay" if typing else "Y make it so   N belay") + "     → " + str(p.get("line", ""))
	else:
		var parts := PackedStringArray()
		for i in mini(4, choices.size()):
			parts.append("%d %s" % [i + 1, str(choices[i].get("label", ""))])
		parts.append("N belay")
		_keys.text = "   ".join(parts)
	var left := clampf(1.0 - (now - _born) / _life, 0.0, 1.0)
	_bar.custom_minimum_size.x = 0
	_bar.size_flags_horizontal = Control.SIZE_FILL
	_bar.scale.x = left
