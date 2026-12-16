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
const SHOW_CYCLES := 45.0         # a quiet channel stays on the card this long
const COMMS_FRESH := 8.0          # cycles after the last word on a channel that the comms card has the map (stage.py)
const FACTION_ACCENT := {"klingon": Color8(214, 74, 60), "romulan": Color8(70, 196, 150), "orion": Color8(200, 110, 230),
	"federation": Color8(90, 170, 255)}
const DEMANDS := [
	["Demand surrender", "Lower your shields and prepare to be boarded. Your crew will be treated as prisoners of war."],
	["Order them off", "Leave this sector now and we will hold our fire."]]
const BRIGHT := 1.5               # subtitles: seconds a new line is bright before it settles
const FADE_IN := 0.15
const FADE_OUT := 0.4
const MAX_WAITING := 3            # routine lines beyond this many waiting are dropped (the log has them)


func _process(delta: float) -> void:
	_clock += delta
	_subs_update(delta)
	super(delta)


func _draw() -> void:
	spots.clear()
	boxes.clear()
	proposal_box = Rect2()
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
	var panel: Variant = _activity(s, at)
	if panel is Rect2:
		boxes.append(panel)
	var card: Variant = _proposal(s)
	if card is Rect2:
		boxes.append(card)
		proposal_box = card
	# one card on the map at a time (battle/stage.py): the proposal, the comms card while someone is talking,
	# an urgent line, an officer's line; the comms card otherwise folds to a one-line chip
	var waiting := s.get("proposal") is Dictionary and not typing
	var urgent := _subs_now is Dictionary and bool(_subs_now["urgent"])
	var talk := _talking(s)
	shown = "proposal" if waiting else ("comms" if talk else ("urgent" if urgent else ("subtitle" if _subs_now != null else "")))
	for b: Rect2 in boxes:
		if b.end.x > size.x - 14.0 - CARD_W and b.end.y > corner_y and 6.0 < b.position.y and b.position.y < corner_y + 200.0:
			corner_y = b.end.y + 4.0       # the corner cards start below a banner they would cover
	var comms: Variant = _comms_card(s, Vector2(size.x - 14.0, corner_y + 4.0)) if shown == "comms" \
		else _comms_chip(s, Vector2(size.x - 14.0, corner_y + 4.0))
	if comms is Rect2:
		boxes.append(comms)
	if shown == "urgent" or shown == "subtitle":
		var sub: Variant = _subtitle()
		if sub is Rect2:
			boxes.append(sub)


func _over() -> bool:
	return bool(picture.get("outcome", {}).get("over", false))


# ------------------------------------------------------------------ the officers at work

func _officer_name(id: String) -> String:
	var o: Variant = picture.get("session", {}).get("officers", {}).get(id)
	return str(o.get("name", id)) if o is Dictionary else id


## What each officer is doing: their name and job, the step they're on, and how the job stands.
func _activity(s: Dictionary, at: Vector2) -> Variant:
	var acts: Array = s.get("activity", [])
	if acts.is_empty():
		return null
	var tick := int(picture.get("tick", 0))
	var rows: Array = []                     # [text, colour, size, family, gauge or null]
	for a: Dictionary in acts:
		var role := str(a.get("role", ""))
		rows.append(["%s  ·  %s" % [_officer_name(str(a.get("officer_id", ""))).to_upper(), ROLE_WORDS.get(role, role)],
			Look.TEXT if speaking() == str(a.get("officer_id", "")) else Look.CREW, 12, "ui-semibold", null])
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
		text(_cut(str(r[0]), at.x + PANEL_W - 10 - x, int(r[2]), str(r[3])), Vector2(x, y), r[1], int(r[2]), str(r[3]))
		y += int(r[2]) + 6
	return box


# ------------------------------------------------------------------ banners

## Who has the conn, when it isn't the captain (click: take the bridge back); else evasive manoeuvres.
func _conn_banner(s: Dictionary, at_y: float) -> Variant:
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
	var w := minf(size.x - 16.0, maxf(420.0, minf(floorf(size.x * 0.86), text_w + 76.0)))
	var h := 74.0 if not choices.is_empty() else 56.0
	var box := Rect2(roundf(size.x / 2.0 - w / 2.0), size.y - 18.0 - h, w, h)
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


## A soft shadow under a card, so it sits above the map (theme.shadow): only the rim past the card shows.
func _shadow(box: Rect2) -> void:
	for i in 4:
		var grow := 2.0 + 2.0 * i
		draw_rect(Rect2(box.position + Vector2(0, 4), box.size).grow(grow), Color(0, 0, 0, 0.10 - 0.02 * i))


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
	var max_w := minf(760.0, floorf(size.x * 0.72))
	var lines := _two_lines(str(sub["text"]), px, max_w - name_w - mark_w - 32.0)
	var w := 0.0
	for line in lines:
		w = maxf(w, width_of(line, px))
	w += name_w + mark_w + 32.0
	var h := 18.0 + 21.0 * lines.size()
	var box := Rect2(roundf(size.x / 2.0 - w / 2.0), size.y - 18.0 - h, w, h)
	if keep_clear.is_valid():
		for pt: Vector2 in keep_clear.call():
			if box.grow(12).has_point(pt):
				box.position.y = 84.0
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


func _talking(s: Dictionary) -> bool:
	var f: Variant = _channel(s)
	if f == null:
		return false
	var ch: Dictionary = f["channel"]
	var quiet := (float(picture.get("tick", 0)) - float(ch.get("tick", 0))) / 10.0
	return str(ch.get("status", "")) == "hailing" or quiet < COMMS_FRESH or bool(s.get("comms", {}).get("pinned", false))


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
