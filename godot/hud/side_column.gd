class_name SideColumn
extends Control
## The panels down the right of the battle screen, as the Pygame screen lays them out (render._column): Own
## ship, Target and Weapons at the heights their contents need, and the tabbed slot (Command, Contacts, Fleet,
## Orders) taking the rest. A window too short for all of them folds Target, then Weapons, into the tabs.
## It also shows the tip of whatever the mouse is over, and the damage and scan views and printouts.

signal typed(words: String)        # a panel wants the order line opened with these words
signal centre(ship: int)           # a panel asks the map to centre on a ship

const GAP := 8.0

var link: GameLink
var own_ship := OwnShipPanel.new()
var target := TargetPanel.new()
var weapons := WeaponsPanel.new()
var command := CommandPanel.new()
var contacts := ContactsPanel.new()
var fleet := FleetPanel.new()
var orders := OrdersPanel.new()
var tabs := TabsPanel.new()
var hud_detail := false           # 'hud detail': every number, without hovering
var selected_ally: Variant = null
var view := ""                    # the open view: "", "damage" or "scan"
var _panels: Array = []
var _alert_since := -1.0
var _clock := 0.0
const ALERT_FLOOR := 0.22         # the red alert's border tint and its pulse (ui/battle/common.py)
const ALERT_PULSE := 0.38
const ALERT_PERIOD := 1.8
const ALERT_SETTLE := 6.0         # seconds it pulses before it settles to a steady edge


## How red the panel borders are now: a slow pulse while our ship is in a fight, then a steady edge (_red_alert).
func _process(delta: float) -> void:
	_clock += delta
	var fighting := bool(own_ship.picture.get("session", {}).get("in_battle", false))
	if not fighting:
		_alert_since = -1.0
		PanelKit.alert = 0.0
		return
	if _alert_since < 0.0:
		_alert_since = _clock
	var t := _clock - _alert_since
	var settle := clampf((t - ALERT_SETTLE) / 2.0, 0.0, 1.0)
	var beat := 0.5 + 0.5 * sin(t * TAU / ALERT_PERIOD)
	PanelKit.alert = ALERT_FLOOR + ALERT_PULSE * ((1.0 - settle) * beat + settle * 0.35)


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	tabs.own_tabs = [contacts, fleet, command, orders]
	for p: PanelKit in tabs.own_tabs:
		p.framed = false
	for p: PanelKit in [own_ship, target, weapons, tabs, command, contacts, fleet, orders]:
		p.column = self
		p.link = link
	for p: PanelKit in [own_ship, target, weapons, tabs]:
		add_child(p)
	_panels = [own_ship, target, weapons, tabs]


## The picture and catalogue every panel draws from.
func show_picture(picture: Dictionary, catalogue: Dictionary) -> void:
	for p: PanelKit in [own_ship, target, weapons, tabs, command, contacts, fleet, orders]:
		p.picture = picture
		p.catalogue = catalogue


## Lay the column out in `r` (screen pixels).
func place(r: Rect2) -> void:
	position = r.position
	size = r.size
	var shown := _fold(r.size.y)
	var fixed := 0.0
	for p: PanelKit in shown:
		if p != tabs:
			fixed += p.min_height()
	var free := r.size.y - fixed - GAP * (shown.size() - 1)
	var y := 0.0
	for p: PanelKit in [own_ship, target, weapons, tabs]:
		p.visible = p in shown or p.get_parent() == tabs
		if not p in shown:
			continue
		if p.get_parent() != self:
			p.get_parent().remove_child(p)
			add_child(p)
		var h := maxf(p.min_height(), free) if p == tabs else p.min_height()
		p.position = Vector2(0, y)
		p.size = Vector2(r.size.x, h)
		y += h + GAP


## The panels in the column for `height`; Target, then Weapons, go to the tabs on a short window.
func _fold(height: float) -> Array:
	var shown: Array = [own_ship, target, weapons, tabs]
	var folded: Array = []
	for p: PanelKit in [target, weapons]:
		var need := 0.0
		var tabs_h := TabsPanel.MIN_HEIGHT
		for q: PanelKit in folded:
			tabs_h = maxf(tabs_h, q.min_height())
		for q: PanelKit in shown:
			need += tabs_h if q == tabs else q.min_height()
		need += GAP * (shown.size() - 1)
		if need <= height:
			break
		shown.erase(p)
		folded.insert(0, p)
	tabs.fold(folded)
	return shown


## The tip under the mouse in any panel, or "".
func tip_here() -> String:
	for p: PanelKit in [own_ship, target, weapons, tabs, tabs.current()]:
		if p != null and p.is_visible_in_tree() and p.mouse.x >= 0.0:
			var t := p.tip_here()
			if t != "":
				return t
	return ""


func toggle_view(name: String) -> void:
	view = "" if view == name else name


func show_tab(name: String) -> void:
	match name:
		"weapons": tabs.show_panel(weapons)
		"fleet": tabs.show_panel(fleet)


func select_ally(id: int) -> void:
	selected_ally = id
	tabs.show_panel(fleet)


func center_on(id: int) -> void:
	centre.emit(id)


func type_line(words: String) -> void:
	typed.emit(words)


## The steps of a named order, as a printout (orders_panel._shower).
func show_steps(name: String, steps: Array) -> void:
	var lines := ["ORDER %s" % name.to_upper()]
	for i in steps.size():
		lines.append("  %d. %s" % [i + 1, steps[i]])
	printout = lines
	printout_live = ""


var printout: Array = []          # the latest text display, in the map's lower-left corner
var printout_live := ""
