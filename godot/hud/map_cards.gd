class_name MapCards
extends PanelKit
## The cards and banners over the map, as the Pygame screen draws them: an officer's proposal low on the map
## (or a chip above the order line while the captain types; bridge._draw_proposal), what each officer is doing
## at the top left (officer_view.draw_panel), the conn and evasive banners across the top (render._draw_conn_banner,
## _draw_evasive_banner), and reinforcements' countdowns at the top right (render._map_overlay_text).
##
## It covers the map but takes only clicks on its own cards: the rest go on to the map.

const PANEL_W := 470.0           # officer_view.PANEL_W
const GAUGE_W := 84.0            # officer_view.GAUGE_W: the bar of a long job's progress
const ROLE_WORDS := {"conn": "has the conn", "helm": "at the helm", "evasive": "evasive manoeuvres"}
const STATION_COLOR := {"helm": Look.ALLY, "tactical": Look.PHASER, "engineering": Look.GOOD, "science": Look.CREW}

var typing := false               # the captain is typing: the proposal folds to a chip above the order line
var console := Rect2()            # the order line, in this layer's coordinates
var answer: Callable              # (yes: bool, choice: int) -> void
var say: Callable                 # (words: String) -> void: a console line, as clicking a banner says it
var top := 36.0                   # where the officers' panel may start (below the status line)
var boxes: Array[Rect2] = []      # the cards drawn this frame, in this layer's coordinates (names keep off them)
var proposal_box := Rect2()       # the proposal's card this frame (empty when none, or folded to the chip)
var type_line: Callable          # (words: String) -> void: put words in the order line for the captain to finish
var keep_clear: Callable         # () -> Array of Vector2: our ship and her target, which a subtitle keeps off
var shown := ""                   # the one transient card on the map this frame (stage.py): proposal, urgent, subtitle
var counsel_open := false        # O: each officer's way forward from here, over the left of the map
var plans: Array = []             # the counsel last sent (crew.counsel)
var follow: Callable              # (plan: int, lines: Variant) -> void: run a plan, or some of its steps
var close_counsel: Callable       # () -> void
var counsel_box := Rect2()
var stock_open := false           # taking stock: its read sits where the officers' panel would; comms fold to a chip
var stock_floor := -1.0           # [E] taking stock: the top of the tactic row; spoken lines keep above it
var check: Dictionary = {}        # [E] the officer's check-in on the chosen tactic (crew.tactic_check), while it shows
var check_left := 0.0             # seconds before it closes on its own and the tactic carries on
var check_rate := ""              # the battle's slow rate while it shows
var answer_check: Callable        # (how: String) -> void: "next", "keep" or "stock"
var check_box := Rect2()
var strip_box := Rect2()
var printout_box := Rect2()      # the printout in the map's corner (Views.printout_rect, this layer's coordinates)
var _ran := {}                    # steps run from the panel: line -> when, for a moment's tick
var mission_marks := []           # [screen point, word, colour] of the mission's ships, for the map to ring
var _news: Variant = null         # the mission's (or lesson's) news as last seen (stage.news_key)
var _news_left := 0.0             # seconds of the mission card's turn still to come
var _mission_box := Rect2()       # where the mission strip was drawn: the pointer resting on it shows the card
var _subs_now: Variant = null     # the subtitle showing: {speaker, text, colour, station, officer, urgent, shown, life}
var _subs_waiting: Array = []
var _born := 0.0
var _text := ""
var _clock := 0.0


func _init() -> void:
	super()
	framed = false
	clip_contents = false
	mouse_filter = Control.MOUSE_FILTER_PASS


const CARD_W := 360.0            # comms_view.CARD_W
const OPENINGS := ["shaken", "wavering", "broken", "surrendered"]   # comms_view.OPENINGS: moods worth the card
const TAKE_BACK := "click to take it back"   # officer_view.TAKE_BACK: the conn's card hands the bridge back
const LOW_CARD_ROOM := 520.0      # render.py: a card at the map's foot goes beside the printout given this, else above
const SHOW_CYCLES := 45.0         # a quiet channel stays on the card this long
const COMMS_FRESH := 8.0          # cycles after the last word on a channel that the comms card has the map (stage.py)
const FACTION_ACCENT := {"klingon": Color8(214, 74, 60), "romulan": Color8(70, 196, 150), "orion": Color8(200, 110, 230),
	"federation": Color8(90, 170, 255)}
const DEMANDS := [
	["Demand surrender", "Lower your shields and prepare to be boarded. Your crew will be treated as prisoners of war."],
	["Order them off", "Leave this sector now and we will hold our fire."]]
const COUNSEL_W := 470.0          # counsel_view.PANEL_W
const STRIP_W := 470.0            # stock_view.STRIP_W: the chosen tactic's strip
const CHECK_W := 620.0            # stock_view.CHECK_W: an officer's check-in
const STATION_ACCENT := {"tactical": Color8(222, 128, 104), "helm": Color8(112, 168, 250),
	"engineering": Color8(230, 186, 96), "science": Color8(110, 214, 184)}
const MISSION_W := 360.0          # counsel_view.MISSION_W
const MISSION_NEWS := 8.0         # seconds the mission card shows in full when it has news
const KIND_WORD := {"rescue": "RESCUE", "escort": "ESCORT", "intercept": "INTERCEPT"}   # console/mission_words
const BRIGHT := 1.5               # subtitles: seconds a new line is bright before it settles
const FADE_IN := 0.15
const FADE_OUT := 0.4
const MAX_WAITING := 3            # routine lines beyond this many waiting are dropped (the log has them)


func _process(delta: float) -> void:
	_clock += delta
	_subs_update(delta)
	if shown == "mission" and not _hovering():
		_news_left = maxf(0.0, _news_left - delta)     # its turn runs only while it is the one shown
	super(delta)


func _draw() -> void:
	spots.clear()
	boxes.clear()
	proposal_box = Rect2()
	strip_box = Rect2()
	if picture.is_empty():
		return
	var s: Dictionary = picture.get("session", {})
	var banner_top := 10.0 + (36.0 if bool(s.get("paused", false)) and not _over() else 0.0)
	var banner: Variant = _conn_banner(s, banner_top)
	if banner is Rect2:
		boxes.append(banner)
	var corner_y := _inbound(s)
	var at := Vector2(14, top)
	for b: Rect2 in boxes:
		if b.position.x < at.x + PANEL_W and b.end.x > at.x and b.end.y > at.y:
			at.y = b.end.y + 4             # below a banner it would cover
	counsel_box = Rect2()
	if counsel_open and not _over():
		var area := counsel_rect()
		if s.get("proposal") is Dictionary and not typing and size.x - area.end.x <= 300.0:
			area.size.y -= 74.0 + 14.0          # no room beside it: the proposal sits below the counsel
		counsel_box = _counsel(area, str(s.get("counsel_goal", "")) if s.get("counsel_goal") != null else "",
			bool(s.get("paused", false)))
		boxes.append(counsel_box)
	else:
		var tv: Variant = s.get("tactic") if not stock_open else null
		if tv is Dictionary:               # [E] the chosen tactic, above the officers' card
			strip_box = _strip(tv, at, PANEL_W)
			boxes.append(strip_box)
			at.y = strip_box.end.y + 6.0
		var panel: Variant = _activity(s, at) if not stock_open else null
		if panel is Rect2:
			boxes.append(panel)
	var card: Variant = _proposal(s)
	if card is Rect2:
		boxes.append(card)
		proposal_box = card
	# one card on the map at a time (battle/stage.py): the proposal, the comms card while someone is talking,
	# an urgent line, an officer's line; the comms card otherwise folds to a one-line chip
	var waiting := s.get("proposal") is Dictionary and not typing and not stock_open
	var urgent := _subs_now is Dictionary and bool(_subs_now["urgent"])
	var talk := _talking(s)
	var news: Variant = _news_key(s)
	if news == null:
		_news = null
		_news_left = 0.0
	elif news != _news:
		_news = news
		_news_left = MISSION_NEWS
	var mission := news != null and (_news_left > 0.0 or _hovering())
	shown = "counsel" if counsel_box.size.x > 0.0 else "proposal" if waiting else ("comms" if talk else ("urgent" if urgent else ("mission" if mission else
		("subtitle" if _subs_now != null else ""))))
	for b: Rect2 in boxes:
		if b.end.x > size.x - 14.0 - CARD_W and b.end.y > corner_y and 6.0 < b.position.y and b.position.y < corner_y + 200.0:
			corner_y = b.end.y + 4.0       # the corner cards start below a banner they would cover
	var lesson: Variant = s.get("lesson") if s.get("mission") == null else null
	var first: Variant = null
	_mission_box = Rect2()
	if lesson is Dictionary:
		first = _lesson_card(lesson, Vector2(size.x - 14.0, corner_y + 4.0)) if shown == "mission" \
			else _lesson_strip(lesson, Vector2(size.x - 14.0, corner_y + 4.0))
	elif s.get("mission") is Dictionary and s.get("mission_words") is Dictionary:
		first = _mission_card(s["mission"], s["mission_words"], Vector2(size.x - 14.0, corner_y + 4.0)) \
			if shown == "mission" else _mission_strip(s["mission"], s["mission_words"], Vector2(size.x - 14.0, corner_y + 4.0))
	if first is Rect2:
		_mission_box = first
		boxes.append(first)
		corner_y = (first as Rect2).end.y
	var comms: Variant = _comms_card(s, Vector2(size.x - 14.0, corner_y + 4.0)) if shown == "comms" and not stock_open \
		else _comms_chip(s, Vector2(size.x - 14.0, corner_y + 4.0))
	if comms is Rect2:
		boxes.append(comms)
	if shown == "urgent" or shown == "subtitle":
		var sub: Variant = _subtitle()
		if sub is Rect2:
			boxes.append(sub)
	check_box = Rect2()
	if not check.is_empty():
		check_box = _check_card(check, check_left, check_rate)
		boxes.append(check_box)


func _over() -> bool:
	return bool(picture.get("outcome", {}).get("over", false))


# ------------------------------------------------------------------ the officers at work

func _officer_name(id: String) -> String:
	for o: Dictionary in picture.get("session", {}).get("officers", {}).values():   # by station: find the officer
		if str(o.get("id", "")) == id:
			return str(o.get("name", id))
	return id


## What each officer is doing: their name and job, the step they're on, and how the job stands.
func _activity(s: Dictionary, at: Vector2) -> Variant:
	var acts: Array = s.get("activity", [])
	if acts.is_empty():
		return null
	var tick := int(picture.get("tick", 0))
	var rows: Array = []                     # [text, colour, size, family, gauge or null]
	var conn_row := -1
	for a: Dictionary in acts:
		var role := str(a.get("role", ""))
		var head := "%s  ·  %s" % [_officer_name(str(a.get("officer_id", ""))).to_upper(), ROLE_WORDS.get(role, role)]
		if role == "conn":                   # who has the bridge says so on its own card, not in a banner over the map
			head = "%s HAS THE CONN" % _officer_name(str(a.get("officer_id", ""))).to_upper()
			conn_row = rows.size()
		rows.append([head, Look.TEXT if speaking() == str(a.get("officer_id", "")) else Look.CREW, 12, "ui-semibold", null])
		var fresh := tick - int(a.get("since", 0)) < 2 * 10
		var col := Look.CAUTION if str(a.get("kind", "")) == "evade" else (Look.TEXT if fresh else Look.TEXT_DIM)
		rows.append([str(a.get("doing", "")), col, 13, "ui", null])
		var gauge: Variant = a.get("gauge")
		if str(a.get("progress", "")) != "" or gauge != null:
			rows.append([str(a.get("progress", "")), Look.TEXT_DIM, 12, "ui", gauge])
	var h := 12.0 + 6.0 * (acts.size() - 1)
	for r: Array in rows:
		h += int(r[2]) + 6
	var box := Rect2(at, Vector2(PANEL_W, h))
	_card(box, Look.BG_PANEL_HI, Look.dim(Look.CREW, 0.6), 4)
	var talking := false                     # the officer speaking has their block lit: no portrait needed
	for a: Dictionary in acts:
		talking = talking or str(a.get("officer_id", "")) == speaking()
	if talking:
		draw_rect(box.grow(-1), Look.CREW, false, 2.0)
	var y := at.y + 7
	for i in rows.size():
		var r: Array = rows[i]
		if i > 0 and str(r[3]) == "ui-semibold":
			y += 6
		var x := at.x + 10
		if r[4] != null:                     # a long job's progress: a bar, then what it means
			bar(Rect2(x, y + 4, GAUGE_W, 6), float(r[4]), Look.CREW, Look.dim(Look.CREW, 0.22))
			x += GAUGE_W + 8
		var right := at.x + PANEL_W - 10
		if i == conn_row:
			text(TAKE_BACK, Vector2(right, y + 1), Look.TEXT_FAINT, 11, "ui", "topright")
			right -= width_of(TAKE_BACK, 11) + 12
		text(_cut(str(r[0]), right - x, int(r[2]), str(r[3])), Vector2(x, y), r[1], int(r[2]), str(r[3]))
		y += int(r[2]) + 6
	if conn_row >= 0 and _conn_on_card(picture.get("session", {})):
		add(box, func() -> void: _say("I have the bridge"), "Take the bridge back")
	return box


# ------------------------------------------------------------------ banners

## The officer with the conn shows on the officers' card at the top left, which says so and takes the click that
## hands the bridge back: no banner across the map as well. The card is off while the counsel is open or the
## captain takes stock, and then the banner carries it (render._conn_on_card).
func _conn_on_card(s: Dictionary) -> bool:
	if s.get("in_command") == null or stock_open or (counsel_open and not _over()):
		return false
	for a: Dictionary in s.get("activity", []):
		if str(a.get("role", "")) == "conn":
			return true
	return false


## Who has the conn, when it isn't the captain (click: take the bridge back); else evasive manoeuvres.
func _conn_banner(s: Dictionary, at_y: float) -> Variant:
	if _conn_on_card(s) or stock_open:
		return null                       # the officers' card says who has the conn; taking stock, it can wait
	var boss: Variant = s.get("in_command")
	if boss != null:
		var msg := "%s HAS THE CONN  ·  say \"I have the bridge\" to take it back" % _officer_name(str(boss)).to_upper()
		var box := _banner(msg, at_y, Look.CREW)
		add(box, func() -> void: _say("I have the bridge"), "Take the bridge back")
		return box
	var me: Dictionary = own()
	if not bool(me.get("evasive", false)):
		return null
	var dodging := false
	for a: Dictionary in s.get("activity", []):
		dodging = dodging or (str(a.get("role", "")) == "evasive" and str(a.get("kind", "")) == "evade")
	var msg := "EVASIVE MANOEUVRES  ·  " + ("dodging torpedoes" if dodging else "watching for torpedoes") + \
		"  ·  any helm order ends them"
	var box := _banner(msg, at_y, Look.CAUTION if dodging else Look.FRIEND)
	add(box, func() -> void: _say("evasive off"), "End evasive manoeuvres (or give any helm order)")
	return box


func _banner(msg: String, at_y: float, col: Color) -> Rect2:
	var w := width_of(msg, 13, "ui-semibold") + 32.0
	var box := Rect2(roundf(size.x / 2.0 - w / 2.0), at_y, w, 28)
	_card(box, Look.BG_PANEL_HI, col, 4, 2.0)
	text(msg, box.get_center(), col, 13, "ui-semibold", "center")
	return box


## Reinforcements on the way, at the top right: a countdown that pulses as they get close. Returns where the
## corner cards may start.
func _inbound(s: Dictionary) -> float:
	var y := 48.0
	for row: Array in s.get("inbound", []):
		var eta := float(row[1])
		var pulse := 0.5 + 0.5 * sin(_clock * TAU / 0.9) if eta < 15.0 else 1.0
		var col := Look.TEXT_DIM.lerp(Look.GOOD, 0.4 + 0.6 * pulse)
		boxes.append(text("%s  ·  ETA %4.0f cycles" % [str(row[0]), eta], Vector2(size.x - 14, y), col, 13, "mono",
			"topright"))
		y += 20.0
	return y


# ------------------------------------------------------------------ an officer's proposal

## The waiting proposal, low on the map, or a chip above the order line while the captain types.
func _proposal(s: Dictionary) -> Variant:
	var waiting: Variant = s.get("proposal")
	if not waiting is Dictionary:
		_text = ""
		return null
	if stock_open:
		return null                       # [E] taking stock: the tactic cards hold the foot; it shows again after
	var p: Dictionary = waiting.get("proposal", {})
	var words := str(p.get("text", ""))
	if words != _text:
		_text = words
		_born = _clock - float(p.get("age", 0.0))
	var life := maxf(0.5, float(waiting.get("life", 8.0)))
	var left := clampf(1.0 - (_clock - _born) / life, 0.0, 1.0)
	var station := str(p.get("station", ""))
	var col: Color = STATION_COLOR.get(station, Look.CREW)
	var edge := Look.CAUTION if bool(p.get("urgent", false)) else col
	var name := str(p.get("name", ""))
	if typing:
		var msg := "%s: %s" % [name, words]
		var keys := "Ctrl+Y make it so"
		var w := minf(console.size.x - 20.0, width_of(msg, 12) + width_of(keys, 11) + 60.0)
		var chip := Rect2(console.end.x - w - 4, console.position.y - 52, w, 24)
		_round(chip, Look.BG_PANEL_HI, 4)
		_round(chip, edge, 4, false)
		station_mark(self, station, Vector2(chip.position.x + 12, chip.get_center().y), 5.0, col)
		text(msg, chip.position + Vector2(24, 4), Look.TEXT, 12)
		text(keys, Vector2(chip.end.x - 10, chip.position.y + 5), Look.CAUTION, 11, "ui-semibold", "topright")
		return null
	var choices: Array = p.get("choices", [])
	var text_w := width_of(words, 15) + width_of(name.to_upper(), 11, "ui-semibold")
	if not choices.is_empty():
		var sum := 60.0
		for c: Dictionary in choices:
			sum += width_of(str(c.get("label", "")), 13) + 52.0
		text_w = maxf(text_w, sum)
	var r := Rect2(Vector2.ZERO, size)
	if counsel_box.size.x > 0.0 and size.x - counsel_box.end.x > 300.0:     # the open part of the map, beside it
		r = Rect2(counsel_box.end.x + 8.0, 0.0, size.x - counsel_box.end.x - 8.0, size.y)
	r = low_area(r)                                                         # never over the printout
	var w := minf(r.size.x - 16.0, maxf(420.0, minf(floorf(r.size.x * 0.86), text_w + 76.0)))
	var h := 74.0 if not choices.is_empty() else 56.0
	var box := Rect2(roundf(r.get_center().x - w / 2.0), r.end.y - 18.0 - h, w, h)
	_shadow(box)
	_round(box, Color(Look.BG_PANEL_HI, 232.0 / 255.0), 6)
	_round(box, edge, 6, false)
	station_mark(self, station, box.position + Vector2(18, 18), 6.0, col)
	text(name.to_upper(), box.position + Vector2(32, 11), col, 11, "ui-semibold")
	var tx := box.position.x + 32.0 + width_of(name.to_upper(), 11, "ui-semibold") + 12.0
	text(_cut(words, box.end.x - tx - 10.0, 15), Vector2(tx, box.position.y + 8), Look.TEXT, 15)
	if choices.is_empty():
		_yes_no(box, p)
	else:
		_choices(box, choices)
	draw_rect(Rect2(box.position.x + 6, box.end.y - 3, floorf((box.size.x - 12) * left), 2), Look.dim(col, 0.8))
	return box


func _yes_no(box: Rect2, p: Dictionary) -> void:
	var x := box.position.x + 32.0
	for pair: Array in [["Y", "make it so"], ["N", "belay"]]:
		var k := str(pair[0])
		var label := str(pair[1])
		var kr := Rect2(x, box.position.y + 31, 20, 18)
		_key_cap(kr, k)
		text(label, kr.position + Vector2(26, 2), Look.TEXT_DIM, 12)
		var yes := k == "Y"
		add(Rect2(kr.position, Vector2(28 + width_of(label, 12), 18)), func() -> void: _answer(yes, 0), "%s (%s)" % [label, k])
		x = kr.end.x + 16.0 + width_of(label, 12)
	text("→ " + str(p.get("line", "")), Vector2(box.end.x - 14, box.position.y + 33), Look.TEXT_FAINT, 11, "mono", "topright")


## A beaten ship's fate, one key each: the choices spread across the box, N belays all of them.
func _choices(box: Rect2, choices: Array) -> void:
	var x := box.position.x + 32.0
	var right := box.end.x - 12.0 - width_of("belay", 12) - 34.0
	for i in choices.size():
		var c: Dictionary = choices[i]
		var kr := Rect2(x, box.position.y + 36, 20, 20)
		_key_cap(kr, str(i + 1))
		var full := str(c.get("label", ""))
		var room := maxf(40.0, right - kr.end.x - 10.0) if i == choices.size() - 1 else width_of(full, 13) + 2.0
		var label := _cut(full, room, 13)
		text(label, kr.position + Vector2(27, 2), Look.TEXT, 13)
		var hit := Rect2(kr.position, Vector2(30 + width_of(label, 13), 20))
		var n := i
		add(hit, func() -> void: _answer(true, n), "%s (%d): %s" % [full, i + 1, str(c.get("line", ""))])
		x = hit.end.x + 18.0
	var nr := Rect2(box.end.x - 12.0 - width_of("belay", 12) - 28.0, box.position.y + 37, 20, 18)
	_key_cap(nr, "N")
	text("belay", nr.position + Vector2(26, 2), Look.TEXT_DIM, 12)
	add(Rect2(nr.position, Vector2(28 + width_of("belay", 12), 18)), func() -> void: _answer(false, -1), "belay (N)")


func _key_cap(r: Rect2, k: String) -> void:
	_round(r, Look.BG_INPUT, 3)
	_round(r, Look.BORDER_HI, 3, false)
	text(k, r.get_center(), Look.TEXT, 11, "mono", "center")


func _answer(yes: bool, choice: int) -> void:
	if answer.is_valid():
		answer.call(yes, choice)


func _say(words: String) -> void:
	if say.is_valid():
		say.call(words)


func _card(box: Rect2, fill: Color, edge: Color, radius: int, width := 1.0) -> void:
	_shadow(box)
	_round(box, fill, radius)
	if width > 1.0:
		draw_rect(box.grow(-width / 2.0), edge, false, width)
	else:
		_round(box, edge, radius, false)


## Helm a chevron, tactical a diamond, engineering a hexagon, science a ring (subtitles.station_mark).
static func station_mark(ci: CanvasItem, station: String, c: Vector2, r: float, col: Color) -> void:
	match station:
		"helm":
			ci.draw_polyline(PackedVector2Array([c + Vector2(-r, r * 0.6), c + Vector2(0, -r * 0.7), c + Vector2(r, r * 0.6)]),
				col, 2.0, true)
		"tactical":
			ci.draw_polyline(PackedVector2Array([c + Vector2(0, -r), c + Vector2(r, 0), c + Vector2(0, r), c + Vector2(-r, 0),
				c + Vector2(0, -r)]), col, 2.0, true)
		"engineering":
			var pts := PackedVector2Array()
			for k in 7:
				var a := deg_to_rad(60.0 * k + 30.0)
				pts.append(c + Vector2(cos(a), sin(a)) * r)
			ci.draw_polyline(pts, col, 2.0, true)
		_:
			ci.draw_arc(c, r, 0.0, TAU, 24, col, 2.0, true)


# ------------------------------------------------------------------ subtitles

## A line said aloud (a Voice news item, or the computer's Notice), as far as the Bridge setting wants it.
func hear(speaker: String, words: String, colour: Color, station: Variant, officer: Variant, urgent: bool) -> void:
	var prefs: Dictionary = picture.get("session", {}).get("prefs", {})
	var mode := str(prefs.get("subtitles", "all"))
	if mode == "off" or (mode == "urgent" and not urgent):
		return
	if _subs_now is Dictionary and _subs_now["text"] == words and _subs_now["speaker"] == speaker:
		return
	var sub := {"speaker": speaker, "text": words, "colour": colour, "station": station, "officer": officer,
		"urgent": urgent, "shown": 0.0, "life": read_time(words)}
	if urgent:
		_subs_waiting.insert(0, sub)
		if _subs_now is Dictionary and not bool(_subs_now["urgent"]):
			_subs_now["life"] = minf(float(_subs_now["life"]), float(_subs_now["shown"]) + 0.25)
	else:
		_subs_waiting.append(sub)
	while _subs_waiting.size() > MAX_WAITING:
		var routine := _subs_waiting.filter(func(w: Dictionary) -> bool: return not bool(w["urgent"]))
		if routine.is_empty():
			break
		_subs_waiting.erase(routine[0])


## Seconds to show a line: long enough to read at a glance, never lingering (subtitles.read_time).
static func read_time(words: String) -> float:
	return maxf(2.2, minf(6.0, 1.4 + 0.045 * words.length()))


## The officer whose line is showing, if any.
func speaking() -> String:
	return str(_subs_now["officer"]) if _subs_now is Dictionary and _subs_now["officer"] != null else ""


func _subs_update(dt: float) -> void:
	if _subs_now is Dictionary:
		_subs_now["shown"] = float(_subs_now["shown"]) + dt
		if float(_subs_now["shown"]) >= float(_subs_now["life"]):
			_subs_now = null
	if _subs_now == null and not _subs_waiting.is_empty():
		_subs_now = _subs_waiting.pop_front()


## The line showing, low on the map (or at the top when our ship or her target sits where it would go).
func _subtitle() -> Variant:
	var sub: Dictionary = _subs_now
	var t := float(sub["shown"])
	var life := float(sub["life"])
	var alpha := minf(minf(1.0, t / FADE_IN), clampf((life - t) / FADE_OUT, 0.0, 1.0))
	if alpha <= 0.01:
		return null
	var bright := maxf(0.0, 1.0 - t / BRIGHT)
	var px := 15
	var name := str(sub["speaker"]).to_upper()
	var name_w := width_of(name, 11, "ui-semibold") + 14.0 if name != "" else 0.0
	var station: Variant = sub["station"]
	var mark_w := 20.0 if station != null and str(station) != "" else 0.0
	var area := subtitle_area()
	var max_w := minf(760.0, floorf(area.size.x * 0.72))
	var lines := _two_lines(str(sub["text"]), px, max_w - name_w - mark_w - 32.0)
	var w := 0.0
	for line in lines:
		w = maxf(w, width_of(line, px))
	w += name_w + mark_w + 32.0
	var h := 18.0 + 21.0 * lines.size()
	var box := Rect2(roundf(area.get_center().x - w / 2.0), area.end.y - 18.0 - h, w, h)
	if keep_clear.is_valid():
		for pt: Vector2 in keep_clear.call():
			if box.grow(12).has_point(pt):
				box.position.y = area.position.y + 84.0
				break
	if alpha > 0.6:
		_shadow(box)
	_round(box, Color(Look.BG_PANEL, 214.0 / 255.0 * alpha), 6)
	var c: Color = sub["colour"]
	var edge := Look.dim(c, 0.45).lerp(c, bright)
	_round(box, Look.BG.lerp(edge, alpha), 6, false)
	var x := box.position.x + 14.0
	var cy := box.position.y + 19.0
	if mark_w > 0.0:
		station_mark(self, str(station), Vector2(x + 6, cy), 6.0, Look.BG.lerp(STATION_COLOR.get(str(station), c), alpha))
		x += mark_w
	if name != "":
		text(name, Vector2(x, cy - 7), Look.BG.lerp(c, alpha), 11, "ui-semibold")
		x += name_w
	var body := Look.TEXT_DIM.lerp(Look.TEXT, 0.55 + 0.45 * bright) if name != "" else Look.dim(c, 0.8).lerp(c, bright)
	for i in lines.size():
		text(lines[i], Vector2(x, box.position.y + 9 + i * 21), Look.BG.lerp(body, alpha), px)
	return box


## Where spoken lines go: the open part of the map, beside the counsel, clear of the tactic's strip (beside it, or
## below it when there is no room), and above the tactics while taking stock or an officer's check-in (render.py).
func subtitle_area() -> Rect2:
	var area := low_area(Rect2(Vector2.ZERO, size))      # off the printout, as the proposal is
	if printout_box.size.x > 0.0:            # and above it: never one text over another (render.py)
		area = area.intersection(Rect2(area.position.x, area.position.y, area.size.x,
			maxf(0.0, printout_box.position.y - 8.0 - area.position.y)))
	if proposal_box.size.y > 0.0:
		var lift := proposal_box.size.y + 14.0
		area = Rect2(area.position, Vector2(area.size.x, area.size.y - lift))
	if counsel_box.size.x > 0.0:
		area = area.intersection(Rect2(counsel_box.end.x + 8, area.position.y, area.end.x - counsel_box.end.x - 8,
			area.size.y))
	if strip_box.size.x > 0.0:
		var beside := Rect2(strip_box.end.x + 8, area.position.y, area.end.x - strip_box.end.x - 8, area.size.y)
		area = area.intersection(beside if beside.size.x >= 520.0 else
			Rect2(area.position.x, strip_box.end.y + 6, area.size.x, area.end.y - strip_box.end.y - 6))
	var floor_y := stock_floor if stock_open and stock_floor >= 0.0 else \
		(check_rect(check).position.y if not check.is_empty() else -1.0)
	if floor_y >= 0.0:
		area = area.intersection(Rect2(area.position.x, area.position.y, area.size.x,
			maxf(0.0, floor_y - 8.0 - area.position.y)))
	return area


## `r`, a part of the map whose foot holds a card (a proposal, a spoken line), kept off the printout: beside it when
## there is room for a card there, otherwise above it. Cards never cover the printout (render.py low_area).
func low_area(r: Rect2) -> Rect2:
	if printout_box.size.x <= 0.0 or not printout_box.intersects(r):
		return r
	var beside := Rect2(printout_box.end.x + 8.0, r.position.y, r.end.x - printout_box.end.x - 8.0, r.size.y)
	if beside.size.x >= LOW_CARD_ROOM:
		return beside
	return Rect2(r.position, Vector2(r.size.x, maxf(0.0, printout_box.position.y - 8.0 - r.position.y)))


static func _tone_colour(t: String) -> Color:
	return {"good": Look.GOOD, "caution": Look.CAUTION, "alert": Look.ALERT}.get(t, Look.TEXT_DIM)


func _strip_panel(r: Rect2, accent: Color, alpha := 238) -> void:
	draw_rect(r, Color(Look.BG_PANEL, alpha / 255.0))
	_round(r, Look.BORDER_HI, 4, false)
	draw_line(r.position + Vector2(1, 1), r.position + Vector2(70, 1), accent, 2.0)


func _thin_bar(at: Vector2, w: float, frac: float, col: Color) -> void:
	_round(Rect2(at, Vector2(w, 6)), Look.GRID_MAJOR, 2)
	var fw := floorf(w * clampf(frac, 0.0, 1.0))
	if fw > 0.0:
		_round(Rect2(at, Vector2(fw, 6)), col, 2)


## [E] The chosen tactic, at the top left of the map: its title, how it is going, and the time to its check-in
## (stock_view.draw_strip).
func _strip(t: Dictionary, at: Vector2, width: float) -> Rect2:
	var r := Rect2(at, Vector2(minf(STRIP_W, width), 62))
	_strip_panel(r, Look.CAUTION)
	text("TACTIC", r.position + Vector2(14, 8), Look.TEXT_DIM, 11, "display")
	text(str(t.get("officer", "")), r.position + Vector2(72, 7), Look.TEXT_FAINT, 11)
	var right := 150.0
	var fraction: Variant = t.get("fraction")
	text(_cut(str(t.get("title", "")), r.size.x - 28 - right, 15), r.position + Vector2(14, 24), Look.TEXT, 15)
	text(_cut(str(t.get("words", "")), r.size.x - 28 - right, 11), r.position + Vector2(14, 44),
		Look.GOOD if fraction != null and float(fraction) > 0.0 else Look.TEXT_DIM, 11)
	var bx := r.end.x - right
	var bw := right - 14
	var left := float(t.get("left", 0.0))
	var span := maxf(0.001, float(t.get("span", 1.0)))
	text("check-in %d s" % roundi(left), Vector2(bx, r.position.y + 8), Look.TEXT_DIM, 11)
	_thin_bar(Vector2(bx, r.position.y + 26), bw, 1.0 - left / span, Look.TEXT_DIM)
	if fraction != null:
		text("progress", Vector2(bx, r.position.y + 36), Look.TEXT_FAINT, 10)
		_thin_bar(Vector2(bx, r.position.y + 50), bw, float(fraction), Look.GOOD)
	return r


func _check_lines(c: Dictionary, w: float) -> PackedStringArray:
	var out := PackedStringArray()
	for line: Variant in c.get("lines", []):
		out.append_array(wrap_lines(str(line), 13, w - 32))
	return out


## [E] Where the officer's report stands: low in the middle of the map (stock_view.check_rect).
func check_rect(c: Dictionary) -> Rect2:
	var w := minf(CHECK_W, size.x - 40)
	var h := 76.0 + 20.0 * _check_lines(c, w).size() + (24.0 if c.get("next") is Dictionary else 0.0) + 52.0
	return Rect2(roundf(size.x / 2.0 - w / 2.0), size.y - 24.0 - h, w, h)


## [E] The officer's report on the tactic, while time runs slow: is it working, the numbers, and what they would
## do next; 1 takes the suggestion, 2 keeps at it, Space takes stock (stock_view.draw_check).
func _check_card(c: Dictionary, left: float, rate: String) -> Rect2:
	var r := check_rect(c)
	var w := r.size.x
	var col := _tone_colour(str(c.get("tone", "")))
	if str(c.get("tone", "")) == "dim" or not str(c.get("tone", "")) in ["good", "caution", "alert"]:
		col = Look.TEXT
	_shadow(r)
	_strip_panel(r, col, 246)
	var head := "%s · %s" % [str(c.get("officer", "")).to_upper(), _cut(str(c.get("title", "")).to_upper(), w - 220, 11)]
	text(head, r.position + Vector2(16, 10), Look.TEXT_DIM, 11, "display")
	text(rate, Vector2(r.end.x - 14, r.position.y + 9), Look.CAUTION, 11, "ui", "topright")
	text(str(c.get("headline", "")), r.position + Vector2(16, 30), col, 18)
	var y := r.position.y + 60
	for ln in _check_lines(c, w):
		text(ln, Vector2(r.position.x + 16, y), Look.TEXT, 13)
		y += 20
	var nxt: Variant = c.get("next")
	if nxt is Dictionary:
		text("%s suggests next:" % str(nxt.get("name", "")), Vector2(r.position.x + 16, y + 4), Look.TEXT_DIM, 12)
		y += 24
	var x := r.position.x + 16
	var buttons: Array = []
	if nxt is Dictionary:
		buttons.append(["1  " + str(nxt.get("title", "")), "next", Look.GOOD])
	buttons.append(["2  Keep at it", "keep", Look.TEXT])
	buttons.append(["Space  Take stock", "stock", Look.TEXT])
	for b: Array in buttons:
		var words: String = b[0]
		var bw := minf(width_of(words, 13) + 26, r.end.x - 16 - x)
		if bw < 60:
			break
		var br := Rect2(x, y + 6, bw, 28)
		var bcol: Color = b[2]
		_round(br, Look.BG_PANEL_HI, 3)
		_round(br, bcol if bcol != Look.TEXT else Look.BORDER_HI, 3, false)
		text(_cut(words, bw - 20, 13), br.position + Vector2(12, 6), bcol, 13)
		var how: String = b[1]
		add(br, func() -> void:
			if answer_check.is_valid():
				answer_check.call(how))
		x = br.end.x + 10
	text("carries on as it is in %d s" % roundi(left), Vector2(r.position.x + 16, r.end.y - 16), Look.TEXT_FAINT, 10)
	return r


## At most two lines; the second ends with an ellipsis if the words run on (subtitles.wrap).
func _two_lines(words: String, px: int, room: float) -> PackedStringArray:
	var lines := PackedStringArray()
	var cur := ""
	for wd in words.split(" ", false):
		var nxt := (cur + " " + wd).strip_edges()
		if width_of(nxt, px) <= room or cur == "":
			cur = nxt
		else:
			lines.append(cur)
			cur = wd
	if cur != "":
		lines.append(cur)
	if lines.size() > 2:
		var last := " ".join(lines.slice(1))
		while last != "" and width_of(last + "…", px) > room:
			last = last.substr(0, last.length() - 1)
		lines = PackedStringArray([lines[0], last.strip_edges() + "…"])
	return lines if not lines.is_empty() else PackedStringArray([""])


# ------------------------------------------------------------------ comms

## The channel on the card: the one in focus, while it is hailing, fresh, or the captain brought it up.
func _channel(s: Dictionary) -> Variant:
	var comms: Dictionary = s.get("comms", {})
	var focus: Variant = comms.get("focus")
	if focus == null:
		return null
	for f: Dictionary in comms.get("channels", []):
		var ch: Dictionary = f.get("channel", {})
		if int(ch.get("ship_id", -1)) == int(focus):
			var quiet := (float(picture.get("tick", 0)) - float(ch.get("tick", 0))) / 10.0
			if str(ch.get("status", "")) == "hailing" or quiet < SHOW_CYCLES or bool(comms.get("pinned", false)):
				return f
	return null


## The channel card opens in full when the captain brought it up, while our hail waits for an answer, and for a
## while after a fresh line that is the captain's business: the captain was talking to her, or she is shaken
## enough to be talked round. An unprompted taunt stays on the chip and in the log (comms_view.talking).
func _talking(s: Dictionary) -> bool:
	var f: Variant = _channel(s)
	if f == null:
		return false
	var ch: Dictionary = f["channel"]
	if bool(s.get("comms", {}).get("pinned", false)) or str(ch.get("status", "")) == "hailing":
		return true
	var quiet := (float(picture.get("tick", 0)) - float(ch.get("tick", 0))) / 10.0
	if quiet >= COMMS_FRESH:
		return false
	if _mood(ch) in OPENINGS:
		return true
	var lines: Array = ch.get("lines", [])
	for pair: Array in lines.slice(maxi(0, lines.size() - 3)):
		if str(pair[0]) == "us":
			return true
	return false


func _contact(id: int) -> Dictionary:
	return picture.get("contacts", {}).get(str(id), {})


func _mood(ch: Dictionary) -> String:
	return "surrendered" if str(_contact(int(ch["ship_id"])).get("fate", "alive")) == "surrendered" else str(ch.get("mood", "unknown"))


static func _who(ch: Dictionary) -> String:
	var captain := str(ch.get("captain", ""))
	return "%s %s" % [ch.get("title", ""), captain] if captain != "" and captain != "unknown" else str(ch.get("title", ""))


## The comms card folded to one line while another card has the map; click it to bring the card back.
func _comms_chip(s: Dictionary, top_right: Vector2) -> Variant:
	var f: Variant = _channel(s)
	if f == null:
		return null
	var ch: Dictionary = f["channel"]
	var mood := _mood(ch)
	var label := str(f.get("mood_words", mood)).to_upper() if mood == str(ch.get("mood", "")) else "SURRENDERED"
	var box := Rect2(top_right.x - CARD_W, top_right.y, CARD_W, 26)
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	_round(box, Look.dim(FACTION_ACCENT.get(str(ch.get("faction", "")), Look.HAIL), 0.6), 6, false)
	draw_circle(Vector2(box.position.x + 14, box.get_center().y), 3.0,
		Look.HAIL if str(ch.get("status", "")) != "closed" else Look.TEXT_FAINT, true, -1.0, true)
	var lw := width_of(label, 10, "ui-semibold")
	var room := box.size.x - 40.0 - lw - 28.0
	text(_cut("%s  ·  %s" % [_who(ch), ch.get("ship", "")], room, 12), box.position + Vector2(24, 5), Look.TEXT_DIM, 12)
	Moods.mark(self, mood, Vector2(box.end.x - lw - 22.0, box.get_center().y), 4.0, _clock)
	text(label, Vector2(box.end.x - 12, box.position.y + 7), Moods.colour(mood), 10, "ui-semibold", "topright")
	var sid := int(ch["ship_id"])
	add(box, func() -> void: link.request("channels.show", {"ship": sid}), "Bring up the comms card")
	return box


## The comms card: who is on the channel, their mood, our officers' read of them, the last words, and buttons for
## the common demands (comms_view.draw_card).
func _comms_card(s: Dictionary, top_right: Vector2) -> Variant:
	var f: Variant = _channel(s)
	if f == null:
		return null
	var ch: Dictionary = f["channel"]
	var sid := int(ch["ship_id"])
	var c := _contact(sid)
	var fate := str(c.get("fate", "alive"))
	var ship_name := str(c.get("name", ch.get("ship", "")))
	if ship_name.begins_with("#") or ship_name == "":
		ship_name = str(ch.get("ship", ""))
	var alive := fate == "alive"
	var me := own()
	var mood := _mood(ch)
	var acc: Color = FACTION_ACCENT.get(str(ch.get("faction", "")), Look.HAIL)
	var pad := 12.0
	var inner := CARD_W - 2.0 * pad
	var talk: Array = []
	var lines: Array = ch.get("lines", [])
	for pair: Array in lines.slice(maxi(0, lines.size() - 3)):
		var who := str(pair[0])
		var words := str(pair[1])
		if who == "us":
			for ln in wrap_lines("You: " + words, 12, inner):
				talk.append([ln, Look.FRIEND])
		elif who == "them":
			for ln in wrap_lines("%s: %s" % [ch.get("captain", ""), words], 12, inner):
				talk.append([ln, Look.HAIL])
		else:
			for ln in wrap_lines(words, 12, inner):
				talk.append([ln, Look.TEXT_DIM])
	talk = talk.slice(maxi(0, talk.size() - 7))
	var buttons := (fate == "alive" or fate == "surrendered") and not me.is_empty() and bool(me.get("alive", true))
	var reading: Variant = c.get("reading")
	var h := 26.0 + 54.0 + 8.0 + (3.0 * 16.0 + 6.0 if alive and reading is Dictionary else 0.0) + talk.size() * 16.0 \
		+ 8.0 + (30.0 if buttons else 0.0) + 6.0
	var box := Rect2(top_right.x - CARD_W, top_right.y, CARD_W, h)
	var pulse := 0.5 + 0.5 * sin(_clock * TAU / 1.6)
	var status := str(ch.get("status", ""))
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	var edge := Look.dim(acc, 0.7).lerp(Look.HAIL, 0.5 * pulse) if status == "hailing" else Look.dim(acc, 0.7)
	_round(box, edge, 6, false)
	draw_line(box.position + Vector2(10, 1), box.position + Vector2(46, 1), acc, 2.0)
	var state: String = {"hailing": "HAILING…", "open": "CHANNEL OPEN", "closed": "CHANNEL CLOSED"}.get(status, status.to_upper())
	var dot := Look.HAIL if status != "closed" else Look.TEXT_FAINT
	if status == "hailing":
		dot = Look.BG.lerp(Look.HAIL, 0.4 + 0.6 * pulse)
	draw_circle(box.position + Vector2(pad + 4, 13), 4.0, dot, true, -1.0, true)
	text(state, box.position + Vector2(pad + 14, 6), Look.TEXT_DIM, 11, "display")
	var close := Rect2(box.end.x - 24, box.position.y + 4, 18, 18)
	text("×", close.get_center(), Look.TEXT_DIM, 15, "ui", "center")
	add(close, func() -> void: link.request("channels.dismiss", {}), "Close the comms card (it comes back when someone hails)")
	var cx := box.end.x - 30.0
	var others: Array = []
	for o: Dictionary in s.get("comms", {}).get("channels", []):
		if int(o["channel"]["ship_id"]) != sid and others.size() < 3:
			others.append(o)
	others.reverse()
	for o: Dictionary in others:            # other channels: click a chip to bring it up
		var och: Dictionary = o["channel"]
		var w := width_of(str(och.get("ship", "")), 10) + 22.0
		var chip := Rect2(cx - w, box.position.y + 5, w, 16)
		cx -= w + 4.0
		if chip.position.x < box.position.x + 120.0:
			break
		var omood := str(och.get("mood", "unknown"))
		_round(chip, Look.BG_INPUT, 8)
		_round(chip, Look.dim(Moods.colour(omood), 0.8), 8, false)
		draw_circle(Vector2(chip.position.x + 8, chip.get_center().y), 3.0, Moods.colour(omood), true, -1.0, true)
		text(str(och.get("ship", "")), chip.position + Vector2(14, 2), Look.TEXT_DIM, 10)
		var oid := int(och["ship_id"])
		add(chip, func() -> void: link.request("channels.show", {"ship": oid}),
			"%s (%s): %s" % [_who(och), och.get("ship", ""), o.get("mood_words", omood)])
	var y := box.position.y + 26.0
	emblem(self, str(ch.get("faction", "")), Vector2(box.position.x + pad + 22, y + 24), 22.0)
	var nx := box.position.x + pad + 54.0
	text(_who(ch), Vector2(nx, y + 2), Look.TEXT, 17, "display")
	text("%s  ·  %s" % [ch.get("ship", ""), ch.get("cls_name", "")], Vector2(nx, y + 25), Look.TEXT_DIM, 12)
	var label := str(f.get("mood_words", mood)).to_upper() if mood == str(ch.get("mood", "")) else "SURRENDERED"
	var mcol := Moods.colour(mood)
	var cw := width_of(label, 10, "ui-semibold") + 30.0
	var mchip := Rect2(box.end.x - pad - cw, y + 2, cw, 20)
	_round(mchip, Look.BG.lerp(mcol, 0.2), 10)
	_round(mchip, mcol, 10, false)
	Moods.mark(self, mood, Vector2(mchip.position.x + 11, mchip.get_center().y), 5.0, _clock)
	text(label, mchip.position + Vector2(21, 4), mcol, 10, "ui-semibold")
	y += 54.0 + 8.0
	if alive and reading is Dictionary:
		for row: Array in [
				["Resolve", "resolve", Color8(150, 170, 220), "How hard they are to talk round. Every loss they watch wears it down."],
				["Fear", "fear", Moods.colour("shaken"), "Their losses, damage, crew morale and the odds. Fear makes them yield."],
				["Anger", "anger", Moods.colour("enraged"), "Anger makes them fight on and refuse terms. It cools with time."]]:
			text(str(row[0]), Vector2(box.position.x + pad, y), Look.TEXT_DIM, 11)
			bar(Rect2(box.position.x + pad + 62, y + 4, inner - 62, 7), float(reading.get(str(row[1]), 0.0)), row[2])
			add(Rect2(box.position.x + pad, y, inner, 15), func() -> void: pass, "%s: %s (our officers' read)" % [row[0], row[3]])
			y += 16.0
		y += 6.0
	for t: Array in talk:
		text(str(t[0]), Vector2(box.position.x + pad, y), t[1], 12)
		y += 16.0
	y += 8.0
	if buttons:
		var say_w := 62.0
		var bw := floorf((inner - say_w - 12.0) / 2.0)
		if fate == "surrendered":
			button(Rect2(box.position.x + pad, y, inner, 24), "Board and take the " + ship_name,
				func() -> void: _say("capture " + ship_name),
				"Your officer closes, lowers our facing shield and beams a party across. Her crew don't resist: they become prisoners of war.",
				false, Look.CREW)
		else:
			for i in DEMANDS.size():
				var words := str(DEMANDS[i][1])
				button(Rect2(box.position.x + pad + i * (bw + 6.0), y, bw, 24), str(DEMANDS[i][0]),
					func() -> void: _say("hail #%d %s" % [sid, words]), "Say: \"%s\"" % words, false, Look.HAIL, 11)
			button(Rect2(box.end.x - pad - say_w, y, say_w, 24), "Say…",
				func() -> void: if type_line.is_valid(): type_line.call("hail %s " % ship_name),
				"Type your own words to this captain", false, Look.HAIL, 11)
	return box


## A plain geometric badge for the race (not any studio's insignia) (comms_view.emblem).
static func emblem(ci: CanvasItem, faction: String, c: Vector2, r: float) -> void:
	var acc: Color = FACTION_ACCENT.get(faction, Color8(160, 170, 190))
	ci.draw_circle(c, r, Look.BG.lerp(acc, 0.22), true, -1.0, true)
	ci.draw_arc(c, r - 1.0, 0.0, TAU, 48, acc, 2.0, true)
	var k := r * 0.62
	var pts := PackedVector2Array()
	match faction:
		"klingon":                        # three blades
			for i in 3:
				var a := deg_to_rad(90.0 + i * 120.0)
				ci.draw_colored_polygon(PackedVector2Array([c + Vector2(cos(a), -sin(a)) * k,
					c + Vector2(cos(a + 2.6), -sin(a + 2.6)) * k * 0.35, c,
					c + Vector2(cos(a - 2.6), -sin(a - 2.6)) * k * 0.35]), acc)
			return
		"romulan":                        # spread wings
			pts = PackedVector2Array([c + Vector2(0, -k * 0.2), c + Vector2(-k, -k * 0.6), c + Vector2(-k * 0.6, k * 0.2),
				c + Vector2(0, k * 0.6), c + Vector2(k * 0.6, k * 0.2), c + Vector2(k, -k * 0.6)])
		"orion":                          # a four-point star
			pts = PackedVector2Array([c + Vector2(0, -k), c + Vector2(k * 0.25, -k * 0.25), c + Vector2(k, 0),
				c + Vector2(k * 0.25, k * 0.25), c + Vector2(0, k), c + Vector2(-k * 0.25, k * 0.25), c + Vector2(-k, 0),
				c + Vector2(-k * 0.25, -k * 0.25)])
		_:                                # an arrowhead
			pts = PackedVector2Array([c + Vector2(0, -k), c + Vector2(k * 0.7, k * 0.8), c + Vector2(0, k * 0.35),
				c + Vector2(-k * 0.7, k * 0.8)])
	ci.draw_colored_polygon(pts, acc)


# ------------------------------------------------------------------ the mission and the lesson

## What makes the mission card news: its state, kind, what it asks (numbers aside, so a closing range isn't news)
## and its tone (time running short is); for a lesson, a new step (stage.news_key).
func _news_key(s: Dictionary) -> Variant:
	var m: Variant = s.get("mission")
	var w: Variant = s.get("mission_words")
	if m is Dictionary and w is Dictionary:
		var digits := RegEx.create_from_string("[\\d,.]+")
		return [m.get("state"), m.get("kind"), digits.sub(str(w.get("hint", "")), "#", true), w.get("tone")]
	var lesson: Variant = s.get("lesson")
	if lesson is Dictionary:
		return ["lesson", int(lesson.get("step", 0))]
	return null


func _hovering() -> bool:
	return _mission_box.size.x > 0.0 and _mission_box.has_point(mouse)


func _mission_tone(w: Dictionary) -> Color:
	return {"good": Look.GOOD, "caution": Look.CAUTION, "alert": Look.ALERT}.get(str(w.get("tone", "dim")), Look.TEXT_DIM)


func _progress(r: Rect2, frac: float, col: Color) -> void:
	_round(r, Look.BG_INPUT, 3)
	if frac > 0.0:
		_round(Rect2(r.position, Vector2(maxf(4.0, floorf(r.size.x * minf(1.0, frac))), r.size.y)), col, 3)


## The mission card: the goal, how it stands, and what is in the way (counsel_view.draw_mission).
func _mission_card(m: Dictionary, w: Dictionary, top_right: Vector2) -> Rect2:
	var pad := 12.0
	var inner := MISSION_W - 2.0 * pad
	var col := _mission_tone(w)
	var state := str(m.get("state", "open"))
	var frac: Variant = w.get("frac")
	var hint := str(w.get("hint", ""))
	var hint_lines := wrap_lines(hint, 12, inner).slice(0, 2) if hint != "" else PackedStringArray()
	var h := 24.0 + 22.0 + 18.0 + (12.0 if frac != null else 0.0) + 17.0 * hint_lines.size() + 8.0
	var box := Rect2(top_right.x - MISSION_W, top_right.y, MISSION_W, h)
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	var edge := col if state != "open" else Look.dim(Look.FRIEND, 0.7)
	if state == "open" and col == Look.ALERT:
		edge = Look.dim(Look.ALERT, 0.6).lerp(Look.ALERT, 0.5 + 0.5 * sin(_clock * TAU / 1.2))
	_round(box, edge, 6, false)
	draw_line(box.position + Vector2(10, 1), box.position + Vector2(46, 1), Look.FRIEND, 2.0)
	var tag: String = {"open": "MISSION", "done": "MISSION · DONE", "failed": "MISSION · FAILED"}.get(state, "MISSION")
	var kind := str(m.get("kind", ""))
	text("%s  ·  %s" % [tag, KIND_WORD.get(kind, kind.to_upper())], box.position + Vector2(pad, 6), Look.TEXT_DIM, 11, "display")
	var y := box.position.y + 24.0
	text(_cut(str(m.get("title", "")), inner, 15, "ui-medium"), Vector2(box.position.x + pad, y), Look.TEXT, 15, "ui-medium")
	y += 22.0
	text(_cut(str(w.get("stand", "")), inner, 12), Vector2(box.position.x + pad, y), Look.TEXT if state == "open" else col, 12)
	y += 18.0
	if frac != null:
		_progress(Rect2(box.position.x + pad, y, inner, 6), float(frac), Look.GOOD if state != "failed" else Look.ALERT)
		y += 12.0
	for ln in hint_lines:
		text(ln, Vector2(box.position.x + pad, y), col, 12)
		y += 17.0
	return box


## The mission card folded to one line while another card has the map; rest the pointer on it to see it all.
func _mission_strip(m: Dictionary, w: Dictionary, top_right: Vector2) -> Rect2:
	var col := _mission_tone(w)
	var state := str(m.get("state", "open"))
	var box := Rect2(top_right.x - MISSION_W, top_right.y, MISSION_W, 26)
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	_round(box, col if state != "open" else Look.dim(Look.FRIEND, 0.6), 6, false)
	var tag: String = {"open": "MISSION", "done": "DONE", "failed": "FAILED"}.get(state, "MISSION")
	text(tag, box.position + Vector2(12, 7), Look.TEXT_DIM if state == "open" else col, 10, "display")
	var x := box.position.x + 18.0 + width_of(tag, 10, "display")
	var room := box.end.x - 12.0 - x
	var title := str(m.get("title", ""))
	var words := "%s  ·  %s" % [title, w.get("stand", "")] if state == "open" else title
	if width_of(words, 12) > room:
		words = title                       # how it stands only when it fits whole: the card has it all
	text(_cut(words, room, 12), Vector2(x, box.position.y + 5), Look.TEXT, 12)
	var frac: Variant = w.get("frac")
	if frac != null:
		_progress(Rect2(box.position.x + 8, box.end.y - 4, box.size.x - 16, 2), float(frac),
			Look.GOOD if state != "failed" else Look.ALERT)
	return box


## A Shakedown Cruise stop's lesson: the step you are on and how to do it (lesson_view.draw_lesson).
func _lesson_card(v: Dictionary, top_right: Vector2) -> Rect2:
	var pad := 12.0
	var inner := MISSION_W - 2.0 * pad
	var steps: Array = v.get("steps", [])
	var step := int(v.get("step", 0))
	var learned := step >= steps.size()
	var say := "Lesson learned" if learned else str(steps[step].get("say", ""))
	var todo := "Fight on as you like." if learned else ("To do it: %s." % steps[step]["do"] if str(steps[step].get("do", "")) != "" else "")
	var say_lines := wrap_lines(say, 12, inner).slice(0, 3)
	var do_lines := wrap_lines(todo, 12, inner).slice(0, 2) if todo != "" else PackedStringArray()
	var h := 24.0 + 22.0 + 12.0 + 17.0 * (say_lines.size() + do_lines.size()) + (4.0 if not do_lines.is_empty() else 0.0) + 8.0
	var box := Rect2(top_right.x - MISSION_W, top_right.y, MISSION_W, h)
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	_round(box, Look.dim(Look.CREW, 0.7), 6, false)
	draw_line(box.position + Vector2(10, 1), box.position + Vector2(46, 1), Look.CREW, 2.0)
	var tag := "LESSON  ·  LEARNED" if learned else "LESSON  ·  STEP %d OF %d" % [step + 1, steps.size()]
	text(tag, box.position + Vector2(pad, 6), Look.TEXT_DIM, 11, "display")
	var y := box.position.y + 24.0
	text(_cut(str(v.get("title", "")), inner, 15, "ui-medium"), Vector2(box.position.x + pad, y), Look.TEXT, 15, "ui-medium")
	y += 22.0
	for i in steps.size():                  # one dot a step: filled when done, ringed for the one now
		var c := Vector2(box.position.x + pad + 4 + i * 14, y + 5)
		if i < step:
			draw_circle(c, 4.0, Look.GOOD, true, -1.0, true)
		elif i == step:
			draw_arc(c, 4.0, 0.0, TAU, 16, Look.CREW, 1.0, true)
		else:
			draw_arc(c, 3.0, 0.0, TAU, 16, Look.dim(Look.TEXT_DIM, 0.6), 1.0, true)
	y += 12.0
	for ln in say_lines:
		text(ln, Vector2(box.position.x + pad, y), Look.TEXT, 12)
		y += 17.0
	if not do_lines.is_empty():
		y += 4.0
		for ln in do_lines:
			text(ln, Vector2(box.position.x + pad, y), Look.CREW, 12)
			y += 17.0
	return box


func _lesson_strip(v: Dictionary, top_right: Vector2) -> Rect2:
	var box := Rect2(top_right.x - MISSION_W, top_right.y, MISSION_W, 26)
	_shadow(box)
	_round(box, Look.BG_PANEL_HI, 6)
	_round(box, Look.dim(Look.CREW, 0.6), 6, false)
	text("LESSON", box.position + Vector2(12, 7), Look.TEXT_DIM, 10, "display")
	var x := box.position.x + 18.0 + width_of("LESSON", 10, "display")
	var steps: Array = v.get("steps", [])
	var step := int(v.get("step", 0))
	var words := "learned"
	if step < steps.size():
		words = str(steps[step].get("do", "")) if str(steps[step].get("do", "")) != "" else str(steps[step].get("say", ""))
	text(_cut(words.substr(0, 1).to_upper() + words.substr(1), box.end.x - 12.0 - x - 40.0, 12),
		Vector2(x, box.position.y + 5), Look.TEXT, 12)
	text("%d/%d" % [mini(step, steps.size()), steps.size()], Vector2(box.end.x - 12, box.position.y + 5), Look.TEXT_DIM,
		12, "mono", "topright")
	return box


# ------------------------------------------------------------------ the counsel

## Where the counsel sits: over the left of the map, below the status line (counsel_view.counsel_rect).
func counsel_rect() -> Rect2:
	var w := minf(COUNSEL_W, maxf(320.0, floorf(size.x * 0.42)))
	return Rect2(12, 36, w, size.y - 48)


## The panel inside `area`, as tall as it needs: each officer's plan with its reasons and steps (draw_counsel).
func _counsel(area: Rect2, goal: String, paused: bool) -> Rect2:
	var inner := area.size.x - 28.0
	var head_h := 58.0 if goal != "" else 34.0
	var foot_h := 26.0
	var most := 4
	var blocks: Array = []
	var heights: Array = []
	var h := 0.0
	while true:              # as many lines of each reason as the map has room for
		blocks = _blocks(inner, most)
		heights = []
		for b: Array in blocks:
			heights.append(22.0 + 20.0 + (b[1] as PackedStringArray).size() * 17.0 + 6.0 + (b[2] as Array).size() * 26.0 + 10.0)
		h = head_h + _sum(heights) + maxi(0, blocks.size() - 1) * 8.0 + foot_h
		if h <= area.size.y:
			break
		if most <= 0:         # still too tall: each plan shrinks to its title and All in, its steps in a tooltip
			heights = []
			for b: Array in blocks:
				b[2] = []
				heights.append(22.0 + 20.0 + (b[1] as PackedStringArray).size() * 17.0 + 10.0)
			h = head_h + _sum(heights) + maxi(0, blocks.size() - 1) * 8.0 + foot_h
			break
		most -= 1
	if blocks.is_empty():
		h = head_h + 44.0 + foot_h
	var box := Rect2(area.position, Vector2(area.size.x, minf(area.size.y, h)))
	var pad := 14.0
	_shadow(box)
	_round(box, Color(Look.BG_PANEL, 236.0 / 255.0), 6)
	_round(box, Look.BORDER_HI, 6, false)
	text("COUNSEL", box.position + Vector2(pad, 10), Look.CREW, 12, "display")
	var sub := "each officer's way forward from here" + ("" if paused else "  ·  live")
	text(_cut(sub, inner - 110.0, 11), box.position + Vector2(pad + 80, 12), Look.TEXT_FAINT, 11)
	var x_rect := Rect2(box.end.x - 26, box.position.y + 6, 20, 20)
	text("×", x_rect.get_center(), Look.TEXT_DIM, 15, "ui", "center")
	add(x_rect, func() -> void: if close_counsel.is_valid(): close_counsel.call(), "Close the counsel (O)")
	var y := box.position.y + head_h
	if blocks.is_empty():
		text("Nothing to advise: no ship under command, or the fight is over.", Vector2(box.position.x + pad, y + 10),
			Look.TEXT_DIM, 12)
	var any_rows := false
	for i in blocks.size():
		var p: Dictionary = blocks[i][0]
		var reason: PackedStringArray = blocks[i][1]
		var rows: Array = blocks[i][2]
		any_rows = any_rows or not rows.is_empty()
		var bh: float = heights[i]
		if y + bh > box.end.y - foot_h + 4.0:
			text("%d more: make the window taller to see them" % (blocks.size() - i), Vector2(box.position.x + pad, y + 4),
				Look.TEXT_FAINT, 11)
			break
		var acc: Color = STATION_ACCENT.get(str(p.get("station", "")), Look.CREW)
		var card := Rect2(box.position.x + 8, y, box.size.x - 16, bh)
		_round(card, Look.BG_PANEL_HI, 5)
		_round(card, Look.dim(acc, 0.45), 5, false)
		draw_line(Vector2(card.position.x + 1, card.position.y + 6), Vector2(card.position.x + 1, card.end.y - 7), acc, 3.0)
		var tag := "%d  %s  ·  %s" % [i + 1, str(p.get("name", "")).to_upper(), str(p.get("perspective", "")).to_upper()]
		text(_cut(tag, inner - 96.0, 10, "ui-semibold"), card.position + Vector2(12, 7), acc, 10, "ui-semibold")
		var n := i
		button(Rect2(card.end.x - 82, card.position.y + 5, 74, 20), "All in  %d" % (i + 1), func() -> void: _follow(n, null),
			"Run all of %s's plan" % p.get("name", ""), false, acc, 11)
		text(_cut(str(p.get("title", "")), inner - 20.0, 15, "ui-medium"), card.position + Vector2(12, 24), Look.TEXT, 15, "ui-medium")
		var steps: Array = p.get("steps", [])
		if rows.is_empty() and not steps.is_empty():
			var all_steps := PackedStringArray()
			for st: Dictionary in steps:
				all_steps.append(str(st.get("line", "")))
			add(Rect2(card.position.x + 8, card.position.y + 22, card.size.x - 100, 22), func() -> void: pass,
				str(p.get("reason", "")) + "  Steps: " + "; ".join(all_steps))
		elif reason.is_empty() or reason[-1].ends_with("…"):
			add(Rect2(card.position.x + 8, card.position.y + 22, card.size.x - 100, 22), func() -> void: pass,
				str(p.get("reason", "")))
		var ry := card.position.y + 46.0
		for ln in reason:
			text(ln, Vector2(card.position.x + 12, ry), Look.TEXT_DIM, 12)
			ry += 17.0
		ry += 6.0
		var k := 0
		for row: Array in rows:
			var x := card.position.x + 12.0
			for cell: Array in row:
				var st: Dictionary = steps[k]
				k += 1
				var chip := Rect2(x, ry, float(cell[1]), 21)
				var line := str(st.get("line", ""))
				var done := _clock - float(_ran.get(line, -99.0)) < 2.5
				var hover := chip.has_point(mouse)
				_round(chip, Look.BG_INPUT.lerp(acc, 0.3 if done else (0.16 if hover else 0.0)), 4)
				_round(chip, acc if hover or done else Look.BORDER, 4, false)
				text(str(cell[0]), chip.position + Vector2(9, 4), Look.TEXT if not done else acc, 11, "mono")
				add(chip, func() -> void: _follow(n, line), "%s: run just this step" % st.get("label", ""))
				x += float(cell[1]) + 6.0
			ry += 26.0
		y += bh + 8.0
	var hint := "click a step to run it" if any_rows or blocks.is_empty() else "hover a plan for its steps"
	text(_cut("O closes  ·  1–4 all in  ·  %s  ·  'counsel <goal>' aims it" % hint, inner, 11),
		Vector2(box.position.x + pad, box.end.y - 20), Look.TEXT_FAINT, 11)
	if goal != "":
		var g := Rect2(box.position.x + 14, box.position.y + 32, box.size.x - 28, 20)
		_round(g, Look.BG_INPUT.lerp(Look.CREW, 0.18), 10)
		text(_cut("GOAL  ·  " + goal, g.size.x - 40.0, 11, "ui-semibold"), g.position + Vector2(10, 3), Look.CREW, 11, "ui-semibold")
		var x := Rect2(g.end.x - 22, g.position.y, 20, 20)
		text("×", x.get_center(), Look.TEXT_DIM, 13, "ui", "center")
		add(x, func() -> void: if link != null: link.request("crew.counsel_order", {"words": null}),
			"Clear the goal: counsel for the whole fight")
	return box


## Each plan with its reason cut to `most` lines and its steps laid out in rows of chips: [plan, lines, rows].
func _blocks(inner: float, most: int) -> Array:
	var out: Array = []
	for p: Dictionary in plans:
		var reason := _clip_lines(wrap_lines(str(p.get("reason", "")), 12, inner - 8.0), most, 12, inner - 8.0)
		var rows: Array = [[]]
		var x := 0.0
		for st: Dictionary in p.get("steps", []):
			var label := _cut(str(st.get("line", "")), inner - 30.0, 11, "mono")
			var w := width_of(label, 11, "mono") + 18.0
			if not (rows[-1] as Array).is_empty() and x + w > inner - 8.0:
				rows.append([])
				x = 0.0
			(rows[-1] as Array).append([label, w])
			x += w + 6.0
		if (rows[-1] as Array).is_empty():
			rows.pop_back()
		out.append([p, reason, rows])
	return out


static func _sum(xs: Array) -> float:
	var t := 0.0
	for x: Variant in xs:
		t += float(x)
	return t


## Keys 1 to 4 while the counsel is open, or a click: all of an officer's plan, or one step of it.
func _follow(i: int, line: Variant) -> void:
	if i < 0 or i >= plans.size() or not follow.is_valid():
		return
	var lines: Array = [line] if line != null else plans[i].get("lines", [])
	for ln: Variant in lines:
		_ran[str(ln)] = _clock
	follow.call(i, [line] if line != null else null)


func follow_plan(i: int) -> bool:
	if not counsel_open or i < 0 or i >= plans.size():
		return false
	_follow(i, null)
	return true
