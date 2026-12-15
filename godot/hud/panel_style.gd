class_name PanelStyle
extends RefCounted
## The panels' look: the Pygame screen's dark blue panels with a thin border, a little see-through so the map
## shows beneath, and the same fonts.


static func box(alpha: float = 0.86, border: Color = Look.BORDER) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color(Look.BG_PANEL, alpha)
	s.border_color = border
	s.set_border_width_all(1)
	s.set_corner_radius_all(4)
	s.content_margin_left = 12
	s.content_margin_right = 12
	s.content_margin_top = 8
	s.content_margin_bottom = 8
	return s


static func theme() -> Theme:
	var t := Theme.new()
	t.default_font = Look.font("ui")
	t.default_font_size = 14
	t.set_stylebox("panel", "PanelContainer", box())
	var field := box(0.95, Look.BORDER)
	field.bg_color = Look.BG_INPUT
	t.set_stylebox("normal", "LineEdit", field)
	var hot := field.duplicate()
	hot.border_color = Look.BORDER_HI
	t.set_stylebox("focus", "LineEdit", hot)
	t.set_font("font", "LineEdit", Look.font("mono"))
	t.set_font_size("font_size", "LineEdit", 14)
	t.set_color("font_color", "LineEdit", Look.TEXT)
	t.set_color("font_placeholder_color", "LineEdit", Look.TEXT_FAINT)
	t.set_color("caret_color", "LineEdit", Look.FRIEND)
	t.set_color("font_color", "Label", Look.TEXT)
	t.set_color("default_color", "RichTextLabel", Look.TEXT)
	t.set_font("mono_font", "RichTextLabel", Look.font("mono"))
	t.set_font("bold_font", "RichTextLabel", Look.font("ui-semibold"))
	return t


static func label(text: String, size: int, colour: Color, family: String = "ui") -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", Look.font(family))
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", colour)
	return l
