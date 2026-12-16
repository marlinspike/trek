class_name TabsPanel
extends PanelKit
## Several panels sharing one slot with a strip of tabs for a header (hud.TabbedPanel): Command, Contacts,
## Fleet and Orders, plus Target and Weapons when a short window folds them in from the column.

const MIN_HEIGHT := 196.0         # the tallest tab's contents (the fleet orders) fit (TABS_MIN_HEIGHT)

var own_tabs: Array = []          # PanelKit, always here
var folded: Array = []            # moved in from the column on a short window
var active := 0


func tabs() -> Array:
	return own_tabs + folded


func min_height() -> float:
	var h := MIN_HEIGHT
	for p: PanelKit in folded:
		h = maxf(h, p.min_height())
	return h


## Show `panels` as tabs too; the open tab stays open.
func fold(panels: Array) -> void:
	if panels == folded:
		return
	var all := tabs()
	var current: Variant = all[active] if active < all.size() else null
	for p: PanelKit in folded:
		if not p in panels:
			p.framed = true
	folded = panels.duplicate()
	for p: PanelKit in folded:
		p.framed = false
	var now_all := tabs()
	active = now_all.find(current) if current != null and current in now_all else 0


## Open the tab showing `p`.
func show_panel(p: PanelKit) -> void:
	var i := tabs().find(p)
	if i >= 0:
		active = i


func current() -> PanelKit:
	var all := tabs()
	return all[clampi(active, 0, all.size() - 1)] if not all.is_empty() else null


func _process(delta: float) -> void:
	super._process(delta)
	var all := tabs()
	active = clampi(active, 0, maxi(0, all.size() - 1))
	for i in all.size():
		var p: PanelKit = all[i]
		var on := i == active
		if p.get_parent() != self:
			if p.get_parent() != null:
				p.get_parent().remove_child(p)
			add_child(p)
		p.visible = on
		if on:
			p.position = Vector2(0, 26)
			p.size = Vector2(size.x, size.y - 26)


func _draw() -> void:
	spots.clear()
	body(0.0)


func body(_y: float) -> void:
	var all := tabs()
	if all.is_empty():
		return
	frame("")
	var room := size.x - 12 - 2 * (all.size() - 1)
	var px := 11
	var labels: Array = []
	for p: PanelKit in all:
		labels.append(p.tab_label().to_upper())
	if _strip(labels, px) > room:
		labels.clear()
		for p: PanelKit in all:
			labels.append(p.title.to_upper())
	while px > 9 and _strip(labels, px) > room:
		px -= 1
	var pad := 20.0 if _strip(labels, px) <= room else 10.0
	var x := 6.0
	for i in all.size():
		var p: PanelKit = all[i]
		var w := width_of(labels[i], px, "display") + pad
		var r := Rect2(x, 2, w, 22)
		if i == active:
			draw_line(Vector2(r.position.x + 4, 1), Vector2(r.position.x + 28, 1), p.accent if p in folded else Look.FRIEND, 2.0)
		elif r.has_point(mouse):
			_round(r, Look.BG_PANEL_HI, 3)
		text(labels[i], Vector2(r.position.x + floorf(pad / 5.0), 7), Look.TEXT if i == active else Look.TEXT_FAINT, px, "display")
		var k := i
		add(r, func() -> void: active = k, p.title)
		x += w + 2


func _strip(labels: Array, px: int) -> float:
	var total := 0.0
	for l: Variant in labels:
		total += width_of(str(l), px, "display") + 20
	return total
