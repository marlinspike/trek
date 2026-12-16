class_name OrderLine
extends VBoxContainer
## The order line: type an order as you would say it on the bridge. As you type, the line above says what it
## would do ("Firing all phasers at the target."), from the game's own parser, without doing it; Enter gives the
## order and the officers read it back in the log. Tab finishes a word (and shows the choices), Up and Down walk
## back through the orders already given, Escape leaves the line.

signal said(text: String)
signal typing(on: bool)

var link: GameLink
var field := LineEdit.new()
var _preview := Label.new()
var _choices := Label.new()
var _history: PackedStringArray = []
var _back := -1
var _asked := ""                 # the text whose preview is on its way
var _shown := ""
var pointing := func() -> Variant: return null   # the ship under the mouse (battle.pointed_ship), or null
var _pointed: Variant = null       # the ship the preview on show was asked with
var previewed: Array = []          # the orders the line would give, for the map's ghost (order_marks.draw_preview)


func _ready() -> void:
	add_theme_constant_override("separation", 4)
	_choices.add_theme_font_override("font", Look.font("mono"))
	_choices.add_theme_font_size_override("font_size", 12)
	_choices.add_theme_color_override("font_color", Look.TEXT_DIM)
	_preview.add_theme_font_override("font", Look.font("ui"))
	_preview.add_theme_font_size_override("font_size", 12)
	_preview.add_theme_color_override("font_color", Look.TEXT_DIM)
	_preview.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_preview.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_preview.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_preview.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_choices.mouse_filter = Control.MOUSE_FILTER_IGNORE
	field.placeholder_text = "Command console: press Enter and type an order (e.g. 'al tor al mk7 250', 'fp all s 10', 'help')"
	field.caret_blink = true
	field.context_menu_enabled = false
	field.text_submitted.connect(_submit)
	field.text_changed.connect(_changed)
	field.focus_entered.connect(func() -> void: typing.emit(true))
	field.focus_exited.connect(func() -> void: typing.emit(false))
	field.gui_input.connect(_keys)
	add_child(field)
	# as on the Pygame console: what Enter would do sits at the line's right end, and Tab's choices just above it
	field.add_child(_preview)
	_preview.set_anchors_preset(Control.PRESET_RIGHT_WIDE)
	_preview.offset_left = -480
	_preview.offset_right = -10
	field.add_child(_choices)
	_choices.position = Vector2(2, -20)
	_preview.text = " "
	_choices.text = " "


func _submit(text: String) -> void:
	var t := text.strip_edges()
	field.clear()
	_preview.text = " "
	_choices.text = " "
	_shown = ""
	previewed = []
	if t == "":
		field.release_focus()
		return
	if _history.is_empty() or _history[_history.size() - 1] != t:
		_history.append(t)
	_back = -1
	said.emit(t)


func _changed(text: String) -> void:
	_choices.text = " "
	var t := text.strip_edges()
	if t == "":
		_preview.text = " "
		previewed = []
		return
	_asked = t
	var params := {"text": t}
	_pointed = pointing.call()
	if _pointed != null:
		params["pointing"] = _pointed
	var asked_at: Variant = _pointed
	link.request("orders.preview", params, func(result: Variant, _error: Variant) -> void:
		if _asked != t or asked_at != _pointed or not result is Dictionary:
			return
		var r: Dictionary = result
		previewed = r.get("orders", []) if r.get("error") == null else []
		var words := str(r.get("readback", ""))
		var problem: Variant = r.get("error")
		if problem == null and words != "":
			_preview.add_theme_color_override("font_color", Look.TEXT_DIM)
			_preview.text = "→ " + words
		else:
			_preview.text = " "
		_shown = t)


## The mouse moved onto another ship (or off one): ask again, so "fire at him" previews the ship now under it.
func point_at(sid: Variant) -> void:
	if sid != _pointed and field.text.strip_edges() != "":
		_changed(field.text)


func _keys(ev: InputEvent) -> void:
	if not ev is InputEventKey or not ev.pressed:
		return
	var k: InputEventKey = ev
	match k.keycode:
		KEY_TAB:
			field.accept_event()
			link.request("orders.complete", {"line": field.text}, func(result: Variant, _error: Variant) -> void:
				if result is Dictionary:
					field.text = str(result.get("line", field.text))
					field.caret_column = field.text.length()
					var opts: Array = result.get("options", [])
					_choices.text = ("Tab:  " + "   ".join(opts)) if opts.size() > 1 else " "
					_changed(field.text))
		KEY_UP:
			field.accept_event()
			if not _history.is_empty():
				_back = _history.size() - 1 if _back < 0 else maxi(0, _back - 1)
				field.text = _history[_back]
				field.caret_column = field.text.length()
				_changed(field.text)
		KEY_DOWN:
			field.accept_event()
			if _back >= 0:
				_back += 1
				field.text = _history[_back] if _back < _history.size() else ""
				if _back >= _history.size():
					_back = -1
				field.caret_column = field.text.length()
				_changed(field.text)
		KEY_ESCAPE:
			field.accept_event()
			field.release_focus()
