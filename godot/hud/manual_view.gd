class_name ManualView
extends PanelKit
## The Captain's Manual over the battle (ui/manual.py): a search box and the pages by category on the left, the
## page on the right. The game sends each page as blocks of styled words (`help.page`, help/markdown.py) with its
## live blocks filled in from the battle; this lays them out exactly as ui/markdown.py `layout` does, so the two
## screens set the same page the same way. Links go to their page, a › example goes to the order line.
##
## Typing searches, Enter opens the best match, Backspace goes back, the wheel and the arrow keys scroll, Esc closes.

const SIDEBAR_W := 270.0
const HEADER_H := 54.0
const CONTENT_MAX := 900.0
const BODY := 14
const LINE := 22.0
const REFRESH := 0.5              # seconds between re-reads of a page with live blocks (manual._get_layout)
const QUOTE_TONES := {"tip": Look.CAUTION, "coach": Look.GOOD, "note": Look.ALLY, "warning": Look.ALERT,
	"example": Look.FRIEND, "begin": Look.UNKNOWN}

var close: Callable                # () -> void
var try_order: Callable            # (words: String) -> void: put an example in the order line
var contents: Array = []           # help.contents: [{category, topics: [{id, title, summary}]}]
var page: Dictionary = {}          # help.page's answer
var hits: Array = []               # help.search's answer while searching
var search := ""
var history: Array = []
var pane: Page
var side_scroll := 0.0
var _age := 0.0
var _side := Rect2()
var _clock := 0.0


func _ready() -> void:
	pane = Page.new()
	pane.go = go
	pane.try_order = func(words: String) -> void:
		if try_order.is_valid():
			try_order.call(words)
	add_child(pane)


func _process(delta: float) -> void:
	super._process(delta)
	_clock += delta
	if visible and _live() and link != null:
		_age += delta
		if _age >= REFRESH:
			_age = 0.0
			_fetch({"id": str(page.get("id", "index"))}, false)


func _live() -> bool:
	return bool(page.get("live", false))


## Show the page `help <query>` would (null: the contents page).
func open(query: Variant) -> void:
	search = ""
	hits = []
	if link == null:
		return
	if contents.is_empty():
		link.request("help.contents", {}, func(c: Variant, _e: Variant) -> void:
			if c is Array:
				contents = c)
	_fetch({"query": str(query)} if query != null and str(query) != "" else {"id": "index"}, false)


func go(id: String) -> void:
	if id == str(page.get("id", "")):
		return
	_fetch({"id": id}, true)


func back() -> void:
	if not history.is_empty():
		_fetch({"id": str(history.pop_back())}, false)


func _fetch(params: Dictionary, remember: bool) -> void:
	var was := str(page.get("id", ""))
	link.request("help.page", params, func(pg: Variant, _e: Variant) -> void:
		if not pg is Dictionary:
			return
		var same := str(pg.get("id", "")) == was
		if remember and was != "" and not same:
			history.append(was)
			if history.size() > 40:
				history.pop_front()
		if not same:
			pane.scroll = 0.0
		page = pg
		pane.page = pg)


func key(k: InputEventKey) -> bool:
	match k.keycode:
		KEY_ESCAPE:
			if search != "":
				_search("")
			elif close.is_valid():
				close.call()
		KEY_BACKSPACE:
			if search != "":
				_search(search.substr(0, search.length() - 1))
			else:
				back()
		KEY_ENTER, KEY_KP_ENTER:
			if search != "" and not hits.is_empty():
				go(str(hits[0]["id"]))
				_search("")
		KEY_DOWN:
			pane.scroll += 96
		KEY_UP:
			pane.scroll -= 96
		KEY_PAGEDOWN:
			pane.scroll += pane.view_h * 0.85
		KEY_PAGEUP:
			pane.scroll -= pane.view_h * 0.85
		KEY_HOME:
			pane.scroll = 0
		KEY_END:
			pane.scroll = 1e9
		KEY_F1:
			if close.is_valid():
				close.call()
		KEY_SPACE:
			if search == "":
				pane.scroll += pane.view_h * 0.85
			else:
				_search(search + " ")
		_:
			if k.unicode >= 32 and not k.ctrl_pressed and not k.meta_pressed:
				_search(search + char(k.unicode))
	return true


func _search(words: String) -> void:
	search = words
	if words.strip_edges() == "":
		hits = []
		return
	link.request("help.search", {"words": words}, func(h: Variant, _e: Variant) -> void:
		if h is Array and search == words:
			hits = h)


func _gui_input(ev: InputEvent) -> void:
	var b := ev as InputEventMouseButton
	if b != null and b.pressed and b.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		var dy := 1.0 if b.button_index == MOUSE_BUTTON_WHEEL_UP else -1.0
		if _side.has_point(b.position):
			side_scroll = maxf(0.0, side_scroll - dy * 40)
		else:
			pane.scroll -= dy * 48
		accept_event()
		return
	super._gui_input(ev)
	accept_event()


func _draw() -> void:
	spots.clear()
	var rect := Rect2(Vector2.ZERO, size)
	_round(rect, Look.BG, 8)
	_round(rect, Look.BORDER_HI, 8, false)
	_header(rect)
	var body_r := Rect2(0, HEADER_H, size.x, size.y - HEADER_H - 28)
	_side = Rect2(body_r.position, Vector2(SIDEBAR_W, body_r.size.y))
	_sidebar(_side)
	pane.position = Vector2(_side.end.x + 1, body_r.position.y)
	pane.size = Vector2(body_r.end.x - _side.end.x - 1, body_r.size.y)
	text("Type to search · Enter opens · Backspace goes back · click a › example to put it in the console · Esc closes",
		Vector2(16, size.y - 21), Look.TEXT_FAINT, 11)
	var path := str(page.get("path", ""))
	if path != "":
		text("Page source: " + path, Vector2(size.x - 16, size.y - 21), Look.TEXT_FAINT, 10, "mono", "topright")


func _header(rect: Rect2) -> void:
	var h := Rect2(rect.position, Vector2(rect.size.x, HEADER_H))
	var box := StyleBoxFlat.new()
	box.bg_color = Look.BG_PANEL
	box.corner_radius_top_left = 8
	box.corner_radius_top_right = 8
	draw_style_box(box, h)
	draw_line(Vector2(h.position.x, h.end.y), Vector2(h.end.x, h.end.y), Look.BORDER)
	draw_line(h.position + Vector2(18, 1), h.position + Vector2(60, 1), Look.FRIEND, 2.0)
	text("CAPTAIN'S MANUAL", h.position + Vector2(18, 15), Look.TEXT, 16, "display-semibold")
	if not page.is_empty():
		text("%s  ›  %s" % [page.get("category", ""), page.get("title", "")], h.position + Vector2(SIDEBAR_W + 32, 19),
			Look.TEXT_DIM, 13)
	var bx := h.end.x - 16
	for b: Array in [["×  Close", func() -> void: close.call(), "Esc", true],
			["‹  Back", back, "Backspace", not history.is_empty()],
			["Coach", func() -> void: go("coach"), "Advice for the situation you're in", true],
			["Contents", func() -> void: go("index"), "All topics", true]]:
		var w := width_of(str(b[0]), 12, "ui-medium") + 26
		bx -= w
		button(Rect2(bx, h.position.y + 13, w, 28), str(b[0]), b[1], str(b[2]), false,
			Look.GOOD if b[0] == "Coach" else Look.FRIEND, 12, Callable(), bool(b[3]))
		bx -= 8


func _sidebar(r: Rect2) -> void:
	var box := StyleBoxFlat.new()
	box.bg_color = Look.BG_PANEL
	box.corner_radius_bottom_left = 8
	draw_style_box(box, r)
	draw_line(Vector2(r.end.x, r.position.y), r.end, Look.BORDER)
	var sb := Rect2(r.position + Vector2(14, 14), Vector2(r.size.x - 28, 32))
	_round(sb, Look.BG_INPUT, 4)
	_round(sb, Look.FRIEND if search != "" else Look.BORDER, 4, false)
	if search != "":
		text(search + ("|" if int(_clock * 2.0) % 2 == 0 else ""), sb.position + Vector2(30, 8), Look.TEXT, 13)
	else:
		text("Search the manual…", sb.position + Vector2(30, 8), Look.TEXT_FAINT, 13)
	draw_arc(sb.position + Vector2(15, 15), 5, 0, TAU, 16, Look.TEXT_DIM, 1.0, true)
	draw_line(sb.position + Vector2(19, 19), sb.position + Vector2(22, 22), Look.TEXT_DIM, 2.0)
	var lst := Rect2(r.position.x, sb.end.y + 10, r.size.x, r.end.y - sb.end.y - 14)
	var y := lst.position.y - side_scroll
	if search != "":
		text("%d RESULT%s" % [hits.size(), "" if hits.size() == 1 else "S"], Vector2(r.position.x + 18, y + 4),
			Look.TEXT_FAINT, 10, "ui-semibold")
		y += 24
		for t: Dictionary in hits:
			y = _side_item(lst, t, y, true)
	else:
		for cat: Dictionary in contents:
			if y + 28 > lst.position.y and y < lst.end.y:
				text(str(cat["category"]).to_upper(), Vector2(r.position.x + 18, y + 6), Look.TEXT_FAINT, 11, "display")
			y += 28
			for t: Dictionary in cat["topics"]:
				y = _side_item(lst, t, y, false)
			y += 6
	var total := y + side_scroll - lst.position.y
	side_scroll = clampf(side_scroll, 0.0, maxf(0.0, total - lst.size.y))


func _side_item(clip: Rect2, t: Dictionary, y: float, show_summary: bool) -> float:
	var summary := str(t.get("summary", ""))
	var h := 40.0 if show_summary and summary != "" else 26.0
	var row := Rect2(clip.position.x + 8, y, clip.size.x - 16, h)
	if row.end.y > clip.position.y and row.position.y < clip.end.y and row.position.y >= clip.position.y - h:
		var current := str(t["id"]) == str(page.get("id", ""))
		var hover := row.has_point(mouse) and clip.has_point(mouse)
		if (current or hover) and row.position.y >= clip.position.y and row.end.y <= clip.end.y:
			_round(row, Look.BG_PANEL.lerp(Look.FRIEND, 0.18 if current else 0.08), 4)
		if current:
			draw_rect(Rect2(row.position.x, row.position.y + 5, 3, row.size.y - 10), Look.FRIEND)
		if row.position.y >= clip.position.y - 4 and row.end.y <= clip.end.y + 4:
			text(str(t["title"]), row.position + Vector2(14, 5), Look.TEXT if current else Look.TEXT_DIM, 13,
				"ui-medium" if current else "ui")
			if show_summary and summary != "":
				text(_cut(summary, row.size.x - 24, 11), row.position + Vector2(14, 22), Look.TEXT_FAINT, 11)
		var vis := row.intersection(clip)
		if vis.size.y > 0:
			var id := str(t["id"])
			add(vis, func() -> void:
				go(id)
				search = ""
				hits = [])
	return y + h + 2

## The page itself, in its own clipped pane so lines half out of it are cut cleanly at its edges.
class Page extends PanelKit:
	const PAD := 36.0
	var page: Dictionary = {}
	var scroll := 0.0
	var view_h := 0.0
	var go: Callable                   # (id: String) -> void
	var try_order: Callable            # (words: String) -> void
	var _ops: Array = []               # [kind, Rect2, text, colour, size, family, radius, filled]
	var _hots: Array = []              # [Rect2, kind (link | try), value]
	var _height := 0.0
	var _laid_for := ""

	func _init() -> void:
		super._init()
		framed = false

	func _gui_input(ev: InputEvent) -> void:
		var b := ev as InputEventMouseButton
		if b != null and b.pressed and b.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			scroll -= (1.0 if b.button_index == MOUSE_BUTTON_WHEEL_UP else -1.0) * 48
			accept_event()
			return
		super._gui_input(ev)

	func body(_y: float) -> void:
		var r := Rect2(Vector2.ZERO, size)
		var pad := 36.0
		var width := minf(CONTENT_MAX, r.size.x - pad * 2 - 14)
		var key := "%s:%d:%d" % [page.get("id", ""), int(width), page.get("blocks", []).hash()]
		if key != _laid_for:
			_layout(page.get("blocks", []), width)
			_laid_for = key
		var summary := str(page.get("summary", ""))
		var title_h := 74.0 if summary != "" else 52.0
		view_h = r.size.y
		var total := title_h + _height + 40
		scroll = clampf(scroll, 0.0, maxf(0.0, total - r.size.y))
		var y0 := r.position.y + 24 - floorf(scroll)
		var clip_top := r.position.y
		var clip_bottom := r.end.y
		text(str(page.get("title", "")), Vector2(r.position.x + pad, y0 - 4), Look.TEXT, 28, "display-semibold")
		if summary != "":
			text(summary, Vector2(r.position.x + pad, y0 + 40), Look.TEXT_DIM, 14)
		var origin := Vector2(r.position.x + pad, y0 + title_h)
		for op: Array in _ops:
			var orr := Rect2((op[1] as Rect2).position + origin, (op[1] as Rect2).size)
			if orr.end.y < clip_top or orr.position.y > clip_bottom:
				continue
			match str(op[0]):
				"rect":
					if int(op[6]) > 0 or not bool(op[7]):
						_round(orr, op[3], int(op[6]), bool(op[7]))
					else:
						draw_rect(orr, op[3])
				"line":
					draw_rect(orr, op[3])
				"text":
					text(str(op[2]), orr.position, op[3], int(op[4]), str(op[5]))
		for hot: Array in _hots:
			var hr := Rect2((hot[0] as Rect2).position + origin, (hot[0] as Rect2).size).intersection(r)
			if hr.size.y <= 0:
				continue
			var value := str(hot[2])
			if str(hot[1]) == "link":
				add(hr, func() -> void: go.call(value))
			else:
				if hr.has_point(mouse):
					_round(hr, Look.FRIEND, 3, false)
					text("put in console ›", Vector2(hr.end.x - 10, hr.position.y + 4), Look.FRIEND, 11, "ui", "topright")
				add(hr, func() -> void:
					if try_order.is_valid():
						try_order.call(value), "Put this command in the console")
		if total > r.size.y:
			var track := Rect2(r.end.x - 8, r.position.y + 6, 4, r.size.y - 12)
			_round(track, Look.BG_PANEL_HI, 2)
			var th := maxf(30.0, track.size.y * r.size.y / total)
			var ty := track.position.y + (track.size.y - th) * (scroll / maxf(1.0, total - r.size.y))
			_round(Rect2(track.position.x, ty, 4, th), Look.BORDER_HI, 2)

	
	# ------------------------------------------------------------------ layout (ui/markdown.py)

	func _style(span: Dictionary, base_size: int, base_weight: String, base_colour: Color) -> Array:
		if bool(span.get("code", false)):
			return [base_size - 1, "mono", Look.PHASER_FRIEND]
		if span.get("link") != null:
			return [base_size, "ui-medium", Look.FRIEND]
		var weight := "semibold" if bool(span.get("bold", false)) else base_weight
		var colour := Look.TEXT if bool(span.get("bold", false)) and base_colour == Look.TEXT_DIM else base_colour
		if span.get("color") != null:
			var c: Array = span["color"]
			colour = Color8(int(c[0]), int(c[1]), int(c[2]))
		return [base_size, "ui" if weight == "regular" else "ui-" + weight, colour]

	
	## Word-wrap spans from (x0, y) within width; returns the y below the last line (markdown._flow).
	func _flow(spans: Array, x0: float, y: float, width: float, ops: Array, hots: Array, size_px := BODY,
			weight := "regular", colour: Color = Look.TEXT, line_h := LINE) -> float:
		var x := x0
		var right := x0 + width
		for span: Dictionary in spans:
			var st := _style(span, size_px, weight, colour)
			var sz: int = st[0]
			var fam: String = st[1]
			var col: Color = st[2]
			var code := bool(span.get("code", false))
			var link_to: Variant = span.get("link")
			var words := _split_spaces(str(span.get("text", "")))
			if code and width_of(str(span["text"]), sz, fam) + 8 <= width:
				words = [str(span["text"])]   # keep a short command on one chip
			for w: String in words:
				if w == "":
					continue
				if w.strip_edges() == "":
					if x > x0:
						var sw := width_of(" ", sz, fam)
						if link_to != null:
							ops.append(["line", Rect2(x, y + floorf((line_h - sz - 6) / 2.0) + sz + 4, sw, 1), "", Look.FRIEND_DIM, 0, "", 0, true])
						x += sw
					continue
				var ww := width_of(w, sz, fam)
				var pad := 4.0 if code else 0.0
				if x + ww + 2 * pad > right and x > x0:
					x = x0
					y += line_h
				x += pad
				var r := Rect2(x, y + floorf((line_h - sz - 6) / 2.0), ww, sz + 6)
				if code:
					ops.append(["rect", r.grow_individual(3, 0, 3, 0), "", Look.BG_INPUT, 0, "", 3, true])
				ops.append(["text", r, w, col, sz, fam, 0, true])
				if link_to != null:
					ops.append(["line", Rect2(r.position.x, r.end.y - 2, ww, 1), "", Look.FRIEND_DIM, 0, "", 0, true])
					hots.append([r, "link", str(link_to)])
				x += ww + pad
		return y + line_h

	
	## Split on whitespace, keeping the whitespace as its own pieces (re.split(r"(\s+)")).
	static func _split_spaces(s: String) -> Array:
		var out: Array = []
		var cur := ""
		var space := false
		for ch in s:
			var is_space := ch == " " or ch == "\t" or ch == "\n"
			if cur != "" and is_space != space:
				out.append(cur)
				cur = ""
			cur += ch
			space = is_space
		if cur != "":
			out.append(cur)
		return out

	
	func _layout(blocks: Array, width: float) -> void:
		var ops: Array = []
		var hots: Array = []
		var y := 0.0
		for b: Dictionary in blocks:
			var kind := str(b.get("kind", "p"))
			var spans: Array = b.get("spans", [])
			match kind:
				"h1", "h2", "h3":
					var sz: int = {"h1": 26, "h2": 19, "h3": 15}[kind]
					var col: Color = {"h1": Look.TEXT, "h2": Look.FRIEND, "h3": Look.CAUTION}[kind]
					y += {"h1": 4.0, "h2": 18.0, "h3": 10.0}[kind]
					y = _flow(spans, 0, y, width, ops, hots, sz, "semibold", col, sz + 12)
					if kind == "h2":
						ops.append(["line", Rect2(0, y - 4, width, 1), "", Look.BORDER, 0, "", 0, true])
						y += 6
				"p":
					y = _flow(spans, 0, y, width, ops, hots) + 8
				"li":
					var ind := 18.0 + int(b.get("level", 0)) * 20
					ops.append(["rect", Rect2(ind - 11, y + floorf(LINE / 2) - 2, 5, 5), "", Look.FRIEND_DIM, 0, "", 2, true])
					y = _flow(spans, ind, y, width - ind, ops, hots) + 2
				"ol":
					ops.append(["text", Rect2(0, y + 2, 20, LINE), "%d." % int(b.get("number", 0)), Look.FRIEND, BODY, "mono", 0, true])
					y = _flow(spans, 26, y, width - 26, ops, hots) + 2
				"rule":
					y += 8
					ops.append(["line", Rect2(0, y, width, 1), "", Look.BORDER, 0, "", 0, true])
					y += 12
				"quote":
					var col: Color = QUOTE_TONES.get(str(b.get("tone", "")), Look.ALLY)
					var sub_ops: Array = []
					var sub_hots: Array = []
					var h := _flow(spans, 18, y + 10, width - 30, sub_ops, sub_hots, BODY, "regular", Look.TEXT) - y + 6
					ops.append(["rect", Rect2(0, y, width, h), "", Look.BG_PANEL.lerp(col, 0.08), 0, "", 4, true])
					ops.append(["rect", Rect2(0, y, 3, h), "", col, 0, "", 0, true])
					ops.append_array(sub_ops)
					hots.append_array(sub_hots)
					y += h + 10
				"code":
					y = _code(b, y, width, ops, hots)
				"table":
					y = _table(b.get("rows", []), y, width, ops, hots)
		_ops = ops
		_hots = hots
		_height = y

	
	func _code(b: Dictionary, y: float, width: float, ops: Array, hots: Array) -> float:
		var runnable := str(b.get("lang", "")) == "console"
		var lh := 22.0 if runnable else 19.0
		var lines: Array = b.get("lines", [])
		var h := lh * lines.size() + 16
		ops.append(["rect", Rect2(0, y, width, h), "", Look.BG_INPUT, 0, "", 4, true])
		ops.append(["rect", Rect2(0, y, width, h), "", Look.BORDER, 0, "", 4, false])
		var yy := y + 8
		for line: String in lines:
			var s := line.strip_edges()
			if runnable and s != "" and not s.begins_with("#"):
				ops.append(["text", Rect2(12, yy + 3, 14, lh), "›", Look.FRIEND, 13, "mono", 0, true])
				ops.append(["text", Rect2(30, yy + 3, width_of(line, 13, "mono"), 16), line, Look.TEXT, 13, "mono", 0, true])
				hots.append([Rect2(4, yy, width - 8, lh), "try", s])
			else:
				ops.append(["text", Rect2(14, yy + 2, 0, lh), line, Look.TEXT_FAINT if s.begins_with("#") else Look.TEXT, 13,
					"mono", 0, true])
			yy += lh
		return y + h + 12

	
	func _table(rows: Array, y: float, width: float, ops: Array, hots: Array) -> float:
		if rows.is_empty():
			return y
		var ncol := 0
		for row: Array in rows:
			ncol = maxi(ncol, row.size())
		var nat: Array = []
		var least: Array = []
		nat.resize(ncol)
		nat.fill(0.0)
		least.resize(ncol)
		least.fill(48.0)
		for ri in rows.size():
			var fam_w := "ui-semibold" if ri == 0 else "ui"
			var row: Array = rows[ri]
			for ci in row.size():
				var w := 20.0
				for sp: Dictionary in row[ci]:
					var fam := "mono" if bool(sp.get("code", false)) else fam_w
					var extra := 8.0 if fam == "mono" else 0.0
					w += width_of(str(sp.get("text", "")), 13, fam) + extra
					for word in str(sp.get("text", "")).split(" ", false):
						least[ci] = maxf(least[ci], width_of(word, 13, fam) + extra + 18)
				nat[ci] = maxf(nat[ci], minf(w, 360.0))
		var total := 0.0
		for n: float in nat:
			total += n
		total = maxf(total, 1.0)
		var widths: Array = []
		for ci in ncol:
			widths.append(maxf(least[ci], floorf(nat[ci] * minf(1.0, width / total))))
		var over := -width
		var slack := 0.0
		for ci in ncol:
			over += widths[ci]
			slack += widths[ci] - least[ci]
		if over > 0 and slack > 0:             # take the excess from columns that can wrap
			for ci in ncol:
				widths[ci] = widths[ci] - ceilf(over * (widths[ci] - least[ci]) / slack)
		var sum_w := 0.0
		for w: float in widths:
			sum_w += w
		for ri in rows.size():
			var row: Array = rows[ri]
			var row_ops: Array = []
			var row_hots: Array = []
			var x := 0.0
			var bottom := y
			for ci in ncol:
				var cell: Array = row[ci] if ci < row.size() else []
				var yb := _flow(cell, x + 8, y + 4, widths[ci] - 16, row_ops, row_hots, 13,
					"semibold" if ri == 0 else "regular", Look.TEXT_DIM if ri == 0 else Look.TEXT, 19)
				bottom = maxf(bottom, yb + 4)
				x += widths[ci]
			var bg := Look.BG_PANEL_HI if ri == 0 else (Look.BG_PANEL if ri % 2 else Look.BG_PANEL.lerp(Look.BG_INPUT, 0.5))
			ops.append(["rect", Rect2(0, y, minf(width, sum_w), bottom - y), "", bg, 0, "", 0, true])
			ops.append_array(row_ops)
			hots.append_array(row_hots)
			y = bottom
		return y + 14
	