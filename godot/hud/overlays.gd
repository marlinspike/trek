class_name Overlays
extends PanelKit
## The pages that open over the battle, laid out as the Pygame screen lays them out (ui/battle/render.py
## `_draw_overlay`): the brief at the start, the Controls page (F1), the battle menu (Esc), Starfleet's
## assessment when the battle ends and the battle assessment behind it, and the manual (H). The words of the
## end pages come from the game (`display.starfleet`, `display.debrief`, console/debrief_words.py); the
## controls from the catalogue (console/controls.py).
##
## Covers the whole window. With no page open it lets the mouse through to the map.

const BRIEF_W := 520.0
const BRIEF_H := 132.0
const END_PAUSE := 2.5            # seconds the last blast plays before Starfleet's assessment opens over it (battle_scene)

var mode := ""                    # "" | brief | help | menu | starfleet | debrief | manual | voices
var voices: Dictionary = {}       # speech.page's answer: the Bridge voices page
var map_rect := Rect2()           # the map, in this control's coordinates: the brief sits over its middle
var starfleet: Dictionary = {}    # display.starfleet's answer
var debrief: Dictionary = {}      # display.debrief's answer
var exit_label := "Leave battle"  # the end pages' way out (Pygame: "Return to menu")
var leave: Callable               # () -> void: leave the battle
var changed: Callable             # (mode: String) -> void: a page opened or closed
var manual: ManualView
var _wait := -1.0                 # seconds until Starfleet's assessment opens, once the battle has ended
var _toast: Array = []            # [words, colour, seconds left]: the computer's notice when the bridge is classic


func _init() -> void:
	super._init()
	framed = false
	mode = "brief"


func _ready() -> void:
	manual = ManualView.new()
	manual.visible = false
	manual.close = func() -> void: show_page("")
	add_child(manual)


func _process(delta: float) -> void:
	super._process(delta)
	if _wait >= 0.0:
		_wait -= delta
		if _wait < 0.0 or mode not in ["", "brief"]:
			_wait = -1.0
			if mode in ["", "brief"]:
				show_page("starfleet")
	if not _toast.is_empty():
		_toast[2] = float(_toast[2]) - delta
		if float(_toast[2]) <= 0.0:
			_toast = []
	mouse_filter = Control.MOUSE_FILTER_IGNORE if mode in ["", "brief"] else Control.MOUSE_FILTER_STOP
	manual.visible = mode == "manual"
	if manual.visible:
		manual.position = Vector2(24, 24)
		manual.size = size - Vector2(48, 48)


## Open a page ("" closes it). The end pages ask the game for their words each time they open.
func show_page(m: String) -> void:
	if m == mode:
		return
	mode = m
	if m in ["starfleet", "debrief"] and link != null:
		link.request("display.starfleet", {}, func(a: Variant, _e: Variant) -> void:
			if a is Dictionary:
				starfleet = a)
		link.request("display.debrief", {}, func(a: Variant, _e: Variant) -> void:
			if a is Dictionary:
				debrief = a)
	if m == "manual":
		manual.link = link
		manual.open(null)
	if m == "voices" and link != null:
		voices = {}
		_voices_call("speech.page", {})
	if changed.is_valid():
		changed.call(m)


## The game's Show: 'debrief' opens Starfleet's assessment, after a moment when the battle has just ended.
func show_news(overlay: String, ending: bool) -> void:
	if overlay != "debrief":
		show_page(overlay)
	elif ending:
		_wait = END_PAUSE
	else:
		show_page("starfleet")


## The computer's notice as a toast low on the map, for a classic bridge or one with subtitles off (render.py).
func toast(words: String, colour: Color, seconds: float) -> void:
	_toast = [words, colour, seconds]


func open_manual(query: Variant) -> void:
	show_page("manual")
	manual.open(query)


## A key while a page is open; true when the page took it (input.py `_key` and `_escape`).
func key(k: InputEventKey) -> bool:
	if mode == "":
		return false
	if mode == "manual":
		return manual.key(k)
	if k.keycode == KEY_ESCAPE:
		match mode:
			"brief":
				show_page("menu")
			"starfleet", "debrief":
				_leave()
			_:
				show_page("")
		return true
	if mode in ["starfleet", "debrief"]:
		if k.keycode in [KEY_ENTER, KEY_KP_ENTER]:
			_leave()
		return true
	if mode == "menu":
		return true
	if mode in ["brief", "help"] and k.keycode not in [KEY_F1, KEY_H]:
		show_page("")                    # any other key: away, and the key does its own work too
	return false


func _gui_input(ev: InputEvent) -> void:
	super._gui_input(ev)
	var b := ev as InputEventMouseButton
	if b != null and b.pressed and mode == "help":
		show_page("")
	accept_event()                       # nothing under a page answers the mouse


func _leave() -> void:
	if leave.is_valid():
		leave.call()


func body(_y: float) -> void:
	match mode:
		"brief":
			_brief()
		"help":
			_controls()
		"menu":
			_menu()
		"starfleet":
			_starfleet()
		"debrief":
			_debrief()
		"manual":
			draw_rect(Rect2(Vector2.ZERO, size), Color8(2, 5, 12, 200))
		"voices":
			_voices()
	if not _toast.is_empty():
		var words := str(_toast[0])
		var w := width_of(words, 13) + 24
		var r := Rect2(floorf(map_rect.get_center().x - w / 2.0), map_rect.end.y - 14 - 30, w, 30)
		_shadow(r)
		_round(r, Look.BG_PANEL_HI, 4)
		_round(r, _toast[1], 4, false)
		text(words, r.get_center(), _toast[1], 13, "ui", "center")


## A dark veil over everything and a framed page in the middle of the window (render._modal).
func _modal(w: float, h: float, title_words: String, edge: Color = Look.FRIEND) -> Rect2:
	draw_rect(Rect2(Vector2.ZERO, size), Color8(2, 5, 12, 170))
	var r := Rect2(((size - Vector2(w, h)) / 2.0).floor(), Vector2(w, h))
	frame(title_words, edge, r)
	return r


func _brief() -> void:
	var r := Rect2((map_rect.get_center() - Vector2(BRIEF_W, BRIEF_H) / 2.0).floor(), Vector2(BRIEF_W, BRIEF_H))
	_shadow(r)
	_round(r, Look.BG_PANEL, 6)
	_round(r, Look.BORDER_HI, 6, false)
	var cx := r.get_center().x
	text("Space to begin.  Left-click a contact to target it,", Vector2(cx, r.position.y + 22), Look.TEXT, 15, "ui", "center")
	text("right-click the map to steer, F / T / P to fire.", Vector2(cx, r.position.y + 46), Look.TEXT, 15, "ui", "center")
	text("Enter opens the console. H opens the manual, F1 the controls.", Vector2(cx, r.position.y + 78), Look.TEXT_DIM, 13,
		"ui", "center")
	text("(any key or click to dismiss)", Vector2(cx, r.position.y + 104), Look.TEXT_FAINT, 11, "ui", "center")


func _controls() -> void:
	var rows: Array = catalogue.get("controls", [])
	var r := _modal(640, 40 + 22 * rows.size() + 20, "Controls")
	var y := r.position.y + 34
	for row: Array in rows:
		text(str(row[0]), Vector2(r.position.x + 24, y), Look.FRIEND, 13, "mono")
		text(str(row[1]), Vector2(r.position.x + 250, y), Look.TEXT, 13)
		y += 22


func _menu() -> void:
	var r := _modal(360, 234, "Battle")
	var x := r.position.x + 30
	var w := r.size.x - 60
	button(Rect2(x, r.position.y + 44, w, 34), "Resume", func() -> void: show_page(""), "", false, Look.FRIEND, 14)
	button(Rect2(x, r.position.y + 88, w, 34), "Manual", func() -> void: open_manual(null), "", false, Look.FRIEND, 14)
	button(Rect2(x, r.position.y + 132, w, 34), "Bridge voices", func() -> void: show_page("voices"), "", false,
		Look.FRIEND, 14)
	button(Rect2(x, r.position.y + 176, w, 34), exit_label, _leave, "", false, Look.ALERT, 14)


static func _tone(name: String) -> Color:
	return {"good": Look.GOOD, "caution": Look.CAUTION, "alert": Look.ALERT}.get(name, Look.TEXT)


## Starfleet's assessment: the story of the battle (render._starfleet). The numbers are one click behind it.
func _starfleet() -> void:
	var a := starfleet
	var words: Dictionary = a.get("words", {})
	var w := minf(860.0, size.x - 80.0)
	var inner := w - 48.0
	var rows: Array = []
	for row: Dictionary in words.get("rows", []):
		rows.append([str(row["key"]), _clip_lines(wrap_lines(str(row["text"]), 13, inner - 110), 2, 13, inner - 110),
			_tone(str(row["tone"]))])
	var bridge: Array = []
	for b: Array in a.get("bridge", []):
		bridge.append([str(b[0]), _clip_lines(wrap_lines(str(b[1]), 13, inner - 130), 2, 13, inner - 130)])
	var follows: Array = []
	for f: Variant in a.get("follows", []):
		follows.append(_clip_lines(wrap_lines(str(f), 12, inner - 16), 2, 12, inner - 16))
	var commendation: Variant = a.get("commendation")
	var h := 110.0 + (64.0 if commendation != null else 0.0) + 70.0
	for row: Array in rows:
		h += 10 + 19 * (row[1] as PackedStringArray).size()
	if not bridge.is_empty():
		h += 30
		for b: Array in bridge:
			h += 8 + 19 * (b[1] as PackedStringArray).size()
	if not follows.is_empty():
		h += 30
		for ls: PackedStringArray in follows:
			h += 4 + 17 * ls.size()
	h = minf(h, size.y - 40)
	var accent := _tone(str(words.get("accent", "caution")))
	var r := _modal(w, h, "Starfleet's assessment", accent)
	var x := r.position.x
	text(_cut(str(a.get("headline", "")), inner, 22, "display-semibold"), Vector2(x + 24, r.position.y + 38), Look.TEXT, 22,
		"display-semibold")
	text(_cut(str(words.get("verdict", "")), inner, 13), Vector2(x + 24, r.position.y + 72), accent, 13)
	var y := r.position.y + 104
	for row: Array in rows:
		text(str(row[0]), Vector2(x + 24, y + 2), Look.TEXT_FAINT, 10, "display")
		for ln in (row[1] as PackedStringArray):
			text(ln, Vector2(x + 130, y), row[2], 13)
			y += 19
		y += 10
	if commendation is Dictionary:
		var c := Rect2(x + 16, y, r.size.x - 32, 54)
		_round(c, Look.BG_PANEL_HI.lerp(Look.CAUTION, 0.10), 5)
		_round(c, Look.dim(Look.CAUTION, 0.7), 5, false)
		text("COMMENDATION", c.position + Vector2(12, 8), Look.CAUTION, 10, "display")
		text(_cut(str(commendation.get("name", "")), c.size.x - 140, 15, "ui-medium"), c.position + Vector2(120, 6),
			Look.CAUTION, 15, "ui-medium")
		text(_cut(str(commendation.get("citation", "")), c.size.x - 140, 12), c.position + Vector2(120, 30), Look.TEXT, 12)
		y = c.end.y + 10
	if not bridge.is_empty():
		text("THE BRIDGE", Vector2(x + 24, y + 4), Look.TEXT_DIM, 11, "display")
		y += 26
		for b: Array in bridge:
			text(_cut(str(b[0]), 120, 13, "ui-medium"), Vector2(x + 24, y), Look.CREW, 13, "ui-medium")
			for ln in (b[1] as PackedStringArray):
				text(ln, Vector2(x + 150, y), Look.TEXT, 13)
				y += 19
			y += 8
	if not follows.is_empty():
		text("WHAT FOLLOWS", Vector2(x + 24, y + 4), Look.TEXT_DIM, 11, "display")
		y += 26
		for ls: PackedStringArray in follows:
			for ln in ls:
				text(ln, Vector2(x + 24, y), Look.TEXT_DIM, 12)
				y += 17
			y += 4
	var bottom := r.end.y - 46
	button(Rect2(r.end.x - 224, bottom, 200, 30), exit_label, _leave, "", false, Look.FRIEND, 13)
	button(Rect2(r.end.x - 392, bottom, 160, 30), "Details", func() -> void: show_page("debrief"), "", false, Look.FRIEND, 13)
	button(Rect2(r.end.x - 560, bottom, 160, 30), "Review the field", func() -> void: show_page(""), "", false, Look.FRIEND, 13)


## The battle assessment: how it went, our ship's record, the officer who stood out, every ship's tally (render._debrief).
func _debrief() -> void:
	var d := debrief
	var words: Dictionary = d.get("words", {})
	var sides: Array = words.get("sides", [])
	var ships: Array = words.get("ships", [])
	var r := _modal(800, 330 + 46 * sides.size() + 18 * ships.size(), "Battle assessment", Look.CAUTION)
	var x := r.position.x
	text(str(d.get("reason", "")), Vector2(x + 24, r.position.y + 36), Look.TEXT, 20, "display-semibold")
	text(str(d.get("verdict", "")), Vector2(x + 24, r.position.y + 68), Look.CAUTION, 14)
	text("Score %+.1f   ·   %.0f cycles" % [float(d.get("score", 0.0)), float(d.get("cycles", 0.0))],
		Vector2(r.end.x - 24, r.position.y + 44), Look.TEXT, 14, "mono", "topright")
	var y := r.position.y + 100
	var own: Array = words.get("own", [])
	if not own.is_empty():
		var card := Rect2(x + 16, y, r.size.x - 32, 72)
		_round(card, Look.BG_PANEL_HI, 4)
		text(str(words.get("own_title", "")), card.position + Vector2(12, 8), Look.FRIEND, 14, "ui-medium")
		var col_w := (card.size.x - 24) / own.size()
		for k in own.size():
			var st: Dictionary = own[k]
			var cx := card.position.x + 12 + k * col_w
			var colour := Look.health(float(st["health"])) if st.get("health") != null else _tone(str(st.get("tone", "text")))
			text(_cut(str(st["label"]), col_w - 6, 10), Vector2(cx, card.position.y + 32), Look.TEXT_FAINT, 10)
			text(_cut(str(st["value"]), col_w - 6, 13, "mono"), Vector2(cx, card.position.y + 46), colour, 13, "mono")
		y = card.end.y + 14
	if d.get("standout") != null:
		text("STANDOUT OFFICER", Vector2(x + 24, y - 2), Look.TEXT_DIM, 11, "display")
		text(str(d["standout"]), Vector2(x + 24, y + 15), Look.CREW, 13)
	elif bool(d.get("had_crew", false)):
		text("You fought the ship yourself: your officers gave no orders of their own.", Vector2(x + 24, y + 8),
			Look.TEXT_DIM, 12)
	var honours: Array = d.get("honours", [])
	if not honours.is_empty():
		text("  ·  ".join(PackedStringArray(honours)), Vector2(r.end.x - 24, y - 2), Look.GOOD, 12, "ui-medium", "topright")
	y += 44
	for t: Array in sides:
		text(str(t[0]), Vector2(x + 24, y), Look.FRIEND if bool(t[1]) else Look.HOSTILE, 14, "ui-medium")
		text(str(t[2]), Vector2(x + 24, y + 20), Look.TEXT_DIM, 12)
		y += 46
	y += 6
	for s: Dictionary in ships:
		text(str(s["name"]), Vector2(x + 24, y), Look.FRIEND if bool(s["ours"]) else Look.HOSTILE, 12)
		text(str(s["numbers"]), Vector2(x + 200, y), Look.TEXT_DIM, 11, "mono")
		y += 18
	var bottom := r.end.y - 46
	button(Rect2(r.end.x - 224, bottom, 200, 30), exit_label, _leave, "", false, Look.FRIEND, 13)
	button(Rect2(r.end.x - 392, bottom, 160, 30), "Starfleet's assessment", func() -> void: show_page("starfleet"), "",
		false, Look.FRIEND, 13)


# ------------------------------------------------------------------ the Bridge voices page

## Ask the game, and show the page it answers with (speech.page, speech.set, speech.recast, speech.uncast).
func _voices_call(method: String, params: Dictionary) -> void:
	link.request(method, params, func(a: Variant, _e: Variant) -> void:
		if a is Dictionary:
			voices = a)


## The Bridge voices page (ui/battle/speech.py `_speech_page`): voices on or off, what is spoken, captains, volume
## and pace, and each officer's and race's voice, recast with the arrows and heard with Hear.
func _voices() -> void:
	var s := voices
	var r := _modal(minf(820.0, size.x - 40.0), minf(520.0, size.y - 40.0), "Bridge voices")
	if s.is_empty():
		return
	var x := r.position.x + 24
	var y := r.position.y + 40
	var why: Variant = s.get("problem")
	text(_cut("Your officers speak their readbacks, reports and proposals aloud, each in a voice cast for them.",
		r.size.x - 48, 12), Vector2(x, y), Look.TEXT_DIM, 12)
	y += 20
	var engine := str(s.get("engine", ""))
	var state := "ready" if why == null else str(why)
	text(_cut(engine + ": " + state if engine != "" else state, r.size.x - 48, 12), Vector2(x, y),
		Look.GOOD if why == null else Look.CAUTION, 12)
	y += 28
	var on := bool(s.get("enabled", false))
	button(Rect2(x, y, 110, 26), "Voices on" if on else "Voices off",
		func() -> void: _voices_call("speech.set", {"enabled": not on}), "Turn the officers' voices on or off", on,
		Look.GOOD, 12)
	var bx := x + 124
	var tips := {"all": "Every line an officer says aloud", "orders": "Readbacks, proposals and warnings",
		"urgent": "Only warnings"}
	for m: Dictionary in s.get("modes", []):
		var label := str(m["title"])
		var bw := width_of(label, 11) + 20
		var mode_name := str(m["mode"])
		button(Rect2(bx, y, bw, 26), label, func() -> void: _voices_call("speech.set", {"speak": mode_name, "enabled": true}),
			str(tips.get(mode_name, "")), str(s.get("speak", "")) == mode_name, Look.FRIEND, 11)
		bx += bw + 4
	var captains := bool(s.get("captains", true))
	button(Rect2(bx + 10, y, 130, 26), "Captains speak" if captains else "Captains silent",
		func() -> void: _voices_call("speech.set", {"captains": not captains}), "Enemy captains speak their hails too",
		captains, Look.FRIEND, 11)
	y += 36
	var vol := float(s.get("volume", 0.8))
	var rate := float(s.get("rate", 1.0))
	for row: Array in [["Volume", "volume", vol, 0.1, 0.0, 1.0, "%d%%" % roundi(vol * 100.0)],
			["Pace", "rate", rate, 0.05, float(s.get("rate_min", 0.7)), float(s.get("rate_max", 1.4)), "%.2f×" % rate]]:
		var key: String = row[1]
		var value: float = row[2]
		var step: float = row[3]
		var lo: float = row[4]
		var hi: float = row[5]
		text(str(row[0]), Vector2(x, y + 4), Look.TEXT_DIM, 12)
		button(Rect2(x + 70, y, 26, 24), "−", func() -> void: _voices_call("speech.set", {key: snappedf(maxf(lo, value - step), 0.01)}),
			"Less " + str(row[0]).to_lower(), false, Look.FRIEND, 12)
		var shown := str(row[6])
		text(shown, Vector2(x + 136 - width_of(shown, 13, "mono") / 2.0, y + 4), Look.TEXT, 13, "mono")
		button(Rect2(x + 176, y, 26, 24), "+", func() -> void: _voices_call("speech.set", {key: snappedf(minf(hi, value + step), 0.01)}),
			"More " + str(row[0]).to_lower(), false, Look.FRIEND, 12)
		x += 260
	x = r.position.x + 24
	y += 40
	var col_w := floorf((r.size.x - 48 - 20) / 2.0)
	for i in 2:
		var cx := x + i * (col_w + 20)
		var cy := y
		text("YOUR OFFICERS" if i == 0 else "ENEMY CAPTAINS", Vector2(cx, cy), Look.TEXT_FAINT, 11, "ui-semibold")
		cy += 22
		for part: Dictionary in s.get("officers" if i == 0 else "races", []):
			if cy > r.end.y - 60:
				break
			cy = _cast_row(part, cx, cy, col_w)
	text("Esc closes · ◀ ▶ recast and play a line · kept in config/settings.json (\"speech\") · also in Settings on the main menu",
		Vector2(x, r.end.y - 28), Look.TEXT_FAINT, 11)


func _cast_row(part: Dictionary, x: float, y: float, width: float) -> float:
	var id := str(part["part"])
	text(_cut(str(part.get("name", id)), 120, 13, "ui-medium"), Vector2(x, y + 3), Look.TEXT, 13, "ui-medium")
	var voice := str(part.get("voice", "default"))
	var mine := bool(part.get("mine", false))
	var vx := x + 126
	var vw := maxf(80.0, width - 126 - 92)
	button(Rect2(vx, y, 22, 22), "◀", func() -> void: _voices_call("speech.recast", {"part": id, "step": -1}),
		"The voice before", false, Look.FRIEND, 10)
	var shown := _cut(voice, vw - 52, 12)
	text(shown, Vector2(vx + 26 + (vw - 52) / 2.0 - width_of(shown, 12) / 2.0, y + 4), Look.CREW if mine else Look.TEXT_DIM, 12)
	button(Rect2(vx + vw - 22, y, 22, 22), "▶", func() -> void: _voices_call("speech.recast", {"part": id, "step": 1}),
		"The voice after", false, Look.FRIEND, 10)
	button(Rect2(vx + vw + 6, y, 48, 22), "Hear", func() -> void: link.request("speech.hear", {"part": id}),
		"%s: %s" % [str(part.get("title", "")), str(part.get("manner", ""))], false, Look.FRIEND, 11)
	if mine:
		button(Rect2(vx + vw + 58, y, 26, 22), "↺", func() -> void: _voices_call("speech.uncast", {"part": id}),
			"Back to the voice cast for them", false, Look.FRIEND, 11)
	return y + 26

