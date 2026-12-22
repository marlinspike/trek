extends Node2D
## The battle screen: the calm quick battle.
##
## It starts the game (a quick battle, or a preset with --preset=), takes its pictures and news, and shows them:
## the map with ships, contacts and ordnance, what happens in light, the bridge log, the order line, the
## officers' proposals, and the game's own sounds. Every order goes to the game, which answers in the news.
##
## Keys, as on the Pygame screen: Space pauses or runs, [ and ] slow down or speed up, Enter or / opens the order
## line, Y and N answer a proposal (1 to 4 pick an officer's choice), the wheel zooms, M mutes. Hold Right Alt
## (Option) and speak an order (voice/voice_link.gd).
##
## For filming and the pressure test, `--lockstep` steps the battle one frame's worth per drawn frame, and
## `--skip=seconds` plays that much before the first frame, `--script="5:red alert;12:fire phasers"` gives orders at
## those battle seconds (also `run`, `pause`, `type <words>` into the order line, `enter`, `yes`, `no`, and
## `hear <file.wav>` to send a recording as if the mic had heard it); `--report=path` writes the
## calm counters and frame times there when the screen closes, and `--quit-after=seconds` (battle time) ends it.
## For the soak, `--auto` hands each battle to the officers, `--again` starts the next when one is decided, and
## `--minutes=N` (real time) ends the run. `--novsync` lets frames run as fast as they can, to measure them.

const PICK_RADIUS := 22.0             # px: how near the mouse must be to point at a ship (tactical.pick)
const SPEEDS := [0.25, 0.5, 1.0, 2.0, 4.0]
const FOCUS_SPEED := 0.25         # the battle's speed while the captain types (ui/battle/bridge.py)
const FOCUS_LAPSE := 8.0          # seconds without a keystroke before focus lets the battle run again (bridge.py)
const BOTTOM := 168.0             # the bridge log and order line under the map (battle_scene.layout)

var link := GameLink.new()
var motion := Motion.new()
var view := View.new()
var director := Director.new()
var map: BattleMap
var effects: Effects
var sounds := Sounds.new()
var warp_scene := WarpScene.new()          # a few seconds of film as we drop out of warp and as we leave
var _warp_scenes := true                   # Settings: warp_scenes
var _warp_resume := false                  # the battle was running when the arrival began: run it again after
var _departed := false                     # this battle's departure has been filmed
var backdrop: ColorRect
var log_panel: BridgeLog
var order_line: OrderLine
var _pointing_script: Variant = null   # a script's "point 3": the mouse rests on ship 3 from then on
var proposal: MapCards          # the officers' cards and the banners over the map (bridge._draw_proposal and co.)
var status: StatusBar
var voice: VoiceLink
var mic_pill: MicPill
var ui: Control
var side: SideColumn
var bottom_bar: BottomBar
var views: Views
var _picked: Dictionary = {}      # the sound versions the captain picked (Settings.sounds)
var corner: Views                 # the printout in the map's corner, under the officers' cards
var stock_view: StockView         # taking stock (Space on a running fight): the fight read on the map
var _stock_cam: Array = []        # [centre, zoom, following] to go back to after taking stock
var _stock_age := 0.0
var _stock_shown := 0.0           # seconds the read has been up (a parity still waits a second for it)
var _check_shown := 0.0           # seconds an officer's check-in has been up (likewise)
var _check_wait := 0.0            # seconds a due check-in has been waited for
const STOCK_EVERY := 0.25         # seconds between re-reads while taking stock (Pygame: once a tick)
const STOCK_REACH := 20000.0      # world units from us: an enemy further out is left off the frame (battle_scene)
const STOCK_MAX_ZOOM := 0.12      # taking stock never frames closer than this, so a duel still shows the room round it
const STOCK_EASE := 5.0           # how quickly the map eases out to the whole fight (per second)
var _check_age := 0.0
var _check_until := 0.0           # screen seconds when the check-in closes on its own and the tactic carries on
var _check_slow := -1.0           # the captain's speed the check-in slowed (-1: it slowed nothing)
const CHECK_EVERY := 0.5          # seconds between asking whether the chosen tactic's officer has a report
const CHECK_SPEED := 0.25         # [E] time runs this slow while an officer reports on the chosen tactic
const CHECK_LINGER := 8.0         # [E] seconds the report stays before the tactic simply carries on
var wheel: CommandWheel           # [E] right-click a ship (or E for the target): her orders on a wheel
var keys: Dictionary = {}         # the captain's key macros (settings 'keys'): "F5" or "^a" -> a console line
var _drag: Variant = null         # where a left or middle press on the map began (a drag pans the map)
var _dragged := false
var _ahead: Dictionary = {}       # our ship's fields as the keys' orders left them, ahead of the picture
var _ahead_tick := 0
const DRAG_START := 4.0           # pixels the mouse moves before a press becomes a drag (input.py)
var overlays: Overlays            # the pages over the battle: brief, controls, menu, the end pages, the manual

var args := {}
var now := 0.0                    # screen clock, seconds
var typing := false
var _focused := false             # the battle eased for the captain's typing (not after FOCUS_LAPSE idle)
var _type_idle := 0.0
var _shooting := false
var _script: Array = []           # [battle seconds, order]
var _frame_ms: PackedFloat32Array = []
var _quitting := false
var _slow: Array = []              # every frame over SLOW_MS: [screen seconds, battle tick, ms], to find stalls
const SLOW_MS := 100.0
var _last_frame_usec := 0
var _drift := 0.0
var sky := SkyMotion.new()                # the stars as seen from our ship
var _ended := ""
var _visible: Dictionary = {}
var _skipped := false
var _skipping := false
var _captain_speed := 1.0
var _over_at := -1.0              # screen seconds when the battle's outcome was decided
var _battles := 0
var _memory: Array = []           # [screen minutes, memory MB, objects, resources, nodes, orphan nodes] each minute
var _next_sample := 0.0
var _captain_paused := false
var _battle_args := PackedStringArray()
var _restarts := 0                # times the game was started again after it stopped part way through a battle
const QUIT_SETTLE := 0.25        # seconds the audio is given to let go of its sounds before quitting
const PAGES := {"help_brief": "brief", "help": "help", "menu": "menu", "debrief": "starfleet",
	"debrief_details": "debrief", "speech": "voices"}       # Pygame's overlay names, for the parity scripts
const COUNSEL_EVERY := 0.5       # seconds between re-reads of the officers' plans while the counsel is open
var _counsel_age := 0.0
const MAX_RESTARTS := 3
const PAN_STEP := 80.0            # pixels an arrow key moves the map (battle/input._pan)


func _ready() -> void:
	get_tree().auto_accept_quit = false      # closing the window goes through _quit, so sounds end cleanly
	args = Launch.args()
	for k: String in Launch.battle:          # what the title screen asked for
		args[k] = str(Launch.battle[k])
	Launch.battle = {}
	if args.has("novsync"):                  # --novsync: measure the frames' real cost, not the display's pace
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
		Engine.max_fps = 0
	_open_in_points()
	_build_world()
	_build_ui()
	_layout()
	get_viewport().size_changed.connect(_layout)
	order_line.minimum_size_changed.connect(_layout)
	sounds.load_from()
	add_child(sounds)
	sounds.heard_world = func(p: Array) -> Variant: return view.to_screen(float(p[0]), float(p[1]))
	for part in str(args.get("script", "")).split(";", false):
		var at := part.split(":", true, 1)
		if at.size() == 2:
			_script.append([float(at[0]), at[1].strip_edges()])
	add_child(link)
	link.hello.connect(_on_hello)
	link.battle_started.connect(_on_battle)
	link.picture_changed.connect(_on_picture)
	link.news.connect(_on_news)
	link.closed.connect(_on_closed)
	var battle := PackedStringArray()
	if args.has("preset"):
		battle = PackedStringArray(["--preset", args["preset"]])
	elif args.has("patrol"):
		battle = PackedStringArray(["--patrol", args["patrol"]])
	else:
		battle = PackedStringArray(["--quick", str(args.get("quick", "1"))])
	if args.has("difficulty"):
		battle.append_array(["--difficulty", args["difficulty"]])
	_battle_args = battle
	link.start(str(args.get("python", "")), battle, args.has("lockstep"))
	if args.has("lockstep"):
		link.wait_for_picture()             # filming: the first frame shows the battle, not a wait


func _build_world() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_CANVAS
	# every layer, the panels' too, is drawn before the HDR picture is turned into the screen's colours: a layer
	# above this one would be drawn after it, in linear colours on an sRGB picture, and come out far too dark
	env.background_canvas_max_layer = 10
	env.glow_enabled = true
	env.glow_hdr_threshold = 1.0
	env.glow_intensity = 0.3          # well below the spike's 0.55: light, not mayhem
	env.glow_strength = 0.9
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	for i in 7:
		env.set_glow_level(i, i >= 1 and i <= 4)
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var back := CanvasLayer.new()
	back.layer = -10
	add_child(back)
	backdrop = ColorRect.new()
	backdrop.set_anchors_preset(Control.PRESET_FULL_RECT)
	backdrop.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sm := ShaderMaterial.new()
	sm.shader = preload("res://shaders/nebula.gdshader")
	backdrop.material = sm
	back.add_child(backdrop)
	map = BattleMap.new()
	map.view = view
	map.motion = motion
	map.director = director
	add_child(map)
	effects = Effects.new()
	effects.view = view
	effects.director = director
	effects.where = _ship_at
	effects.length_px = _ship_px
	effects.heading = _ship_course
	effects.pose = _ship
	effects.mount = _mount
	map.lights = effects.lights
	map.effects = effects
	effects.weapon = map.weapon
	effects.is_ours = func(id: int) -> bool: return link.picture.get("own", {}).has(str(id))
	add_child(effects)


## The sky as seen from our own ship (SkyMotion): it turns as we turn and moves with our speed, never the camera.
func _sky(bm: ShaderMaterial, p: Dictionary, paused: bool, delta: float) -> void:
	var own: Dictionary = p.get("own", {}).get(str(int(p.get("player", -1))), {})
	if own.is_empty():
		return
	var cycles := 0.0 if paused else delta * float(p.get("session", {}).get("speed", 1.0))
	sky.update(float(own.get("warp", 0.0)), float(own.get("course", 0.0)), cycles)
	sky.apply(bm)


func _build_ui() -> void:
	var film := CanvasLayer.new()              # the warp scenes, over everything
	film.layer = 20
	add_child(film)
	warp_scene.sounds = sounds
	warp_scene.clock = func() -> float: return now
	film.add_child(warp_scene)
	var layer := CanvasLayer.new()
	layer.layer = 2
	add_child(layer)
	ui = Control.new()
	ui.theme = PanelStyle.theme()
	ui.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(ui)
	status = StatusBar.new()
	status.view = view
	status.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui.add_child(status)
	bottom_bar = BottomBar.new()
	bottom_bar.link = link
	ui.add_child(bottom_bar)
	log_panel = BridgeLog.new()
	log_panel.add_theme_stylebox_override("panel", StyleBoxEmpty.new())    # it sits inside the bottom panel
	ui.add_child(log_panel)
	order_line = OrderLine.new()
	order_line.link = link
	order_line.pointing = pointed_ship
	order_line.said.connect(_say)
	order_line.typing.connect(_on_typing)
	order_line.field.text_changed.connect(func(_t: String) -> void: _keystroke())
	ui.add_child(order_line)
	corner = Views.new()
	corner.part = "corner"
	corner.link = link
	corner.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui.add_child(corner)
	proposal = MapCards.new()
	proposal.link = link
	proposal.answer = _answer
	proposal.say = func(words: String) -> void: link.request("orders.say", {"text": words})
	proposal.keep_clear = _keep_clear
	proposal.type_line = _type_line
	proposal.follow = func(i: int, lines: Variant) -> void:
		link.request("crew.follow", {"plan": i, "lines": lines})
		if lines == null:
			proposal.counsel_open = false      # all in: the orders are given, the battle runs on at your speed
	proposal.close_counsel = func() -> void: _toggle_counsel(false)
	proposal.answer_check = _answer_check
	ui.add_child(proposal)
	stock_view = StockView.new()
	stock_view.visible = false
	stock_view.link = link
	stock_view.pick = _choose_tactic
	stock_view.place = func(id: int) -> Variant:
		var at: Variant = _ship(id)
		return view.to_screen((at as Vector3).x, (at as Vector3).y) - view.rect.position if at != null else null
	ui.add_child(stock_view)
	wheel = CommandWheel.new()
	wheel.visible = false
	ui.add_child(wheel)
	mic_pill = MicPill.new()
	ui.add_child(mic_pill)
	side = SideColumn.new()
	side.link = link
	side.typed.connect(_type_line)
	side.centre.connect(func(id: int) -> void:
		var at: Variant = _ship(id)
		if at != null:
			view.following = false
			view.centre = Vector2(float(at["x"]), float(at["y"])))
	ui.add_child(side)
	views = Views.new()
	views.side = side
	corner.side = side
	views.cards = proposal
	views.link = link
	views.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui.add_child(views)
	overlays = Overlays.new()
	overlays.link = link
	overlays.set_anchors_preset(Control.PRESET_FULL_RECT)
	overlays.leave = _leave
	overlays.changed = _overlay_changed
	ui.add_child(overlays)
	overlays.manual.try_order = func(words: String) -> void:
		overlays.show_page("")
		_type_line(words)
	voice = VoiceLink.new()
	voice.link = link
	voice.order_line = order_line
	voice.log_panel = log_panel
	voice.pill = mic_pill
	voice.open_page = func(page: String) -> void: overlays.show_page(page)
	add_child(voice)


## The window's size (project setting or --resolution) is in points, as Pygame's --size is: on a Retina screen
## 1600x900 opens 3200x1800 pixels, not a quarter of the room the layout was made for. Kept on the screen, centred.
func _open_in_points() -> void:
	var win := get_window()
	var scale := DisplayServer.screen_get_scale(win.current_screen)
	if scale <= 1.0 or win.mode != Window.MODE_WINDOWED:
		return
	var room := DisplayServer.screen_get_usable_rect(win.current_screen)
	var want := (Vector2(win.size) * scale).round()
	var fit := minf(1.0, minf(room.size.x / want.x, room.size.y / want.y))
	win.size = Vector2i((want * fit).round())
	win.position = room.position + (room.size - win.size) / 2


## One unit of the layout is one point of the window, as on the Pygame screen: a bigger window shows more map
## with text the same size, a smaller one less, and a Retina screen draws each point with its 2x2 pixels.
func _points() -> void:
	var win := get_window()
	var points := Vector2i((Vector2(win.size) / maxf(1.0, DisplayServer.screen_get_scale())).round())
	if win.content_scale_size != points:
		win.content_scale_size = points


## The Pygame screen's layout (battle_scene.layout): the panels down the right, a column 29% of the window wide
## (never under 420), the map beside it, and the bridge log and order line under the map.
func _layout() -> void:
	_points()
	var size := get_viewport().get_visible_rect().size
	var col := maxf(420.0, floorf(size.x * 0.29))
	view.rect = Rect2(8, 8, size.x - col - 24, size.y - BOTTOM - 16)
	side.place(Rect2(size.x - col - 8, 8, col, size.y - 16))
	views.map_rect = view.rect
	corner.map_rect = view.rect
	overlays.map_rect = view.rect
	sounds.set_map(view.rect)
	# the order line sits on the bottom edge at its own height (it grows a row for Tab's choices), the log above it
	var line_h := order_line.get_combined_minimum_size().y
	var bottom := Rect2(8, size.y - BOTTOM, size.x - col - 24, BOTTOM - 8)
	bottom_bar.position = bottom.position
	bottom_bar.size = bottom.size
	order_line.position = Vector2(bottom.position.x + 8, bottom.end.y - 6 - line_h)
	order_line.size = Vector2(bottom.size.x - 16, line_h)
	var log_top := bottom.position.y + 40
	var log_h := log_panel.whole_lines(order_line.position.y - 4 - log_top)
	log_panel.position = Vector2(bottom.position.x + 10, log_top)
	log_panel.size = Vector2(bottom.size.x - 20, log_h)
	proposal.position = view.rect.position
	proposal.size = view.rect.size
	stock_view.position = view.rect.position
	wheel.position = view.rect.position
	wheel.size = view.rect.size
	stock_view.size = view.rect.size
	proposal.console = Rect2(order_line.position - view.rect.position, order_line.size)
	mic_pill.size = mic_pill.custom_minimum_size
	mic_pill.position = Vector2(view.rect.end.x - 6 - mic_pill.size.x, log_panel.position.y - 4 - mic_pill.size.y)
	(backdrop.material as ShaderMaterial).set_shader_parameter("res", size)


# ------------------------------------------------------------------ the game's side

func _on_hello(_params: Dictionary) -> void:
	print("link connected")


func _on_battle(params: Dictionary) -> void:
	map.catalogue = params.get("catalogue", {})
	link.request("settings.get", {}, func(answer: Variant, _err: Variant) -> void:
		if answer is Dictionary:
			keys = answer.get("keys", {})
			side.orders.keys = keys
			_hear_settings(answer)
			if not bool(params.get("resumed", false)):
				_arrive())
	motion = Motion.new()                  # a new battle: nothing to blend from
	map.motion = motion
	map.reset()
	_over_at = -1.0
	_departed = false
	overlays.catalogue = map.catalogue
	if bool(params.get("resumed", false)):   # the same battle, picked up again: nothing to set up
		return
	_battles += 1
	overlays.show_page("" if args.has("auto") or args.has("lockstep") or args.has("script") or _battles > 1 else "brief")
	if args.has("auto"):                   # --auto: the officers fight it, from the first moment
		link.request("orders.say", {"text": "number one, you have the conn"})
		link.request("clock.set", {"paused": false, "speed": float(args.get("speed", "1"))})


func _on_picture(p: Dictionary) -> void:
	motion.record(p, now)
	map.show_picture(p)
	status.picture = p
	side.show_picture(p, map.catalogue)
	bottom_bar.picture = p
	proposal.picture = p
	proposal.catalogue = map.catalogue
	views.picture = p
	corner.picture = p
	views.catalogue = map.catalogue
	status.styles = map.catalogue.get("styles", {})
	_refresh_printout(p)
	_visible.clear()
	for id: String in p.get("own", {}):
		_visible[int(id)] = true
	var contacts: Dictionary = p.get("contacts", {})
	for id: String in contacts:
		if bool(contacts[id].get("view", {}).get("visible", false)):
			_visible[int(id)] = true


func _on_news(items: Array) -> void:
	var newest := -1                       # a screen that fell behind gets many ticks at once: only the last
	for item: Dictionary in items:         # half second of them is drawn and heard, the rest only logged
		for e: Dictionary in item.get("events", []):
			newest = maxi(newest, int(e.get("tick", -1)))
	for item: Dictionary in items:
		match str(item.get("kind", "")):
			"Line":
				log_panel.add_line(item)
			"Voice":
				proposal.hear(str(item.get("speaker", "")), str(item.get("text", "")),
					Look.tone(str(item.get("tone", "crew"))), item.get("station"), item.get("officer"),
					bool(item.get("urgent", false)))
			"Notice":                          # the computer's voice: a subtitle, unless the bridge is classic
				var tone := str(item.get("tone", "caution"))
				_notice(str(item.get("text", "")), Look.tone(tone), float(item.get("seconds", 3.0)), tone in ["caution", "alert"])
			"Cue":
				sounds.play(str(item.get("name", "")), now, 0.0, float(item.get("level", 1.0)))
			"Printout":
				_printout(item.get("lines", []), item.get("live"))
			"Request":
				_request(str(item.get("name", "")), item.get("value"))
			"Show":                            # a page over the battle: 'debrief' when it ends
				var page := str(item.get("overlay", ""))
				var ending := bool(item.get("ending", false))
				# the battle's end, or the captain's 'quit' (a debrief without the ending flag): she goes to warp first
				if (ending or page == "debrief") and _depart(func() -> void: overlays.show_news(page, ending)):
					continue                       # the page opens when she has gone to warp
				overlays.show_news(page, ending)
			"Ticked":
				var events: Array = item.get("events", [])
				if _skipping or events.is_empty() or int(events[0].get("tick", newest)) < newest - 5:
					continue                       # played past (before filming, or while the screen stalled)
				effects.player = int(link.picture.get("player")) if link.picture.get("player") != null else -1
				effects.take(events)
				map.take(events)
				side.weapons.take(events)
				sounds.events(events, now, func(pt: Vector2) -> Variant: return Director.heard(pt, view.rect), _ship_at, _visible)


## A text display from the game (status, damage, chart...), kept in the map's corner; a live one is re-read
## from each picture (display.watch). Empty lines close the live display they name.
func _printout(lines: Array, live: Variant, closing := false) -> void:
	if closing or lines.is_empty():
		if closing or (live != null and str(live) == side.printout_live):
			side.printout = []
			side.printout_live = ""
			link.request("display.watch", {"displays": []})
		return
	side.printout = lines
	side.printout_live = str(live) if live != null else ""
	link.request("display.watch", {"displays": [side.printout_live] if side.printout_live != "" else []})


func _refresh_printout(p: Dictionary) -> void:
	var s: Dictionary = p.get("session", {})
	if side.printout.is_empty():
		var chart: Variant = s.get("live_chart")
		if chart is Array and not chart.is_empty():
			side.printout = chart
			side.printout_live = "chart"
		return
	if side.printout_live == "chart":
		var chart: Variant = s.get("live_chart")
		if chart is Array:
			side.printout = chart
		return
	var shown: Variant = s.get("displays", {}).get(side.printout_live) if side.printout_live != "" else null
	if shown is Array and not shown.is_empty():
		side.printout = shown


## Settings the screen keeps (Settings: volume, muted, hum, sounds, jolt), as the Pygame screen starts a battle with
## them (app.start_battle).
func _hear_settings(st: Dictionary) -> void:
	Launch.remember_sound({"volume": st.get("volume", sounds.volume), "muted": st.get("muted", sounds.muted),
		"sounds": st.get("sounds", {})})
	sounds.volume = clampf(float(st.get("volume", sounds.volume)), 0.0, 1.0)
	sounds.muted = bool(st.get("muted", sounds.muted))
	sounds.hum_share = clampf(float(st.get("hum", sounds.hum_share)), 0.0, 1.0)
	var picked: Variant = st.get("sounds", {})
	if picked is Dictionary:
		for n: String in picked:
			sounds.choose(n, str(picked[n]))
			_picked[n] = str(picked[n])
	effects.jolt_on = bool(st.get("jolt", true))
	_warp_scenes = bool(st.get("warp_scenes", true))


## Keep a setting the captain changed in battle for next time (Pygame saves them as it leaves the battle).
func _keep(values: Dictionary) -> void:
	link.request("settings.set", {"values": values})


## `sound`, `sound off`, `sound 40`, `sound hum 20`, `sound phaser b` (battle_scene._sound).
func _sound(val: Variant) -> void:
	if val is Array and (val as Array).size() == 2 and str(val[0]) == "hum":
		sounds.hum_share = 0.35 if val[1] == null else clampf(float(val[1]), 0.0, 1.0)
		_keep({"hum": sounds.hum_share})
		log_panel.add_line({"text": "Ship's hum: %d%% of the volume. 'sound hum off' silences it." % roundi(sounds.hum_share * 100.0)
			if sounds.hum_share > 0.0 else "Ship's hum off. 'sound hum on' brings it back.", "tone": "dim"})
		return
	if val is Array and (val as Array).size() == 2:
		var which := str(val[0])
		var n := "launch" if which == "torpedo" else which
		if val[1] != null:
			sounds.choose(n, str(val[1]))
			_picked[n] = str(val[1])
			_keep({"sounds": _picked})
		sounds.muted = false
		sounds.play(n, now)                   # a sample, so the captain hears what they picked
		log_panel.add_line({"text": "%s sound: version %s of a, b, c, d. 'sound %s b' tries another; it's kept for next time." %
			[which.capitalize(), str(_picked.get(n, "d")), which], "tone": "dim"})
		return
	if val is String and str(val) == "on":
		sounds.muted = false
	elif val is String and str(val) == "off":
		sounds.muted = true
	elif val != null:
		sounds.volume = clampf(float(val) / 100.0, 0.0, 1.0)
		sounds.muted = false
	if val != null:
		voice.set_muted(sounds.muted)
		_keep({"volume": sounds.volume, "muted": sounds.muted})
	log_panel.add_line({"text": "Sound: %s. M mutes; 'sound <0-100>' sets the volume." %
		("muted" if sounds.muted else "volume %d" % roundi(sounds.volume * 100.0)), "tone": "dim"})


## The computer's notice (the screen's toast): a subtitle in its voice, or a chip low on the map when the bridge is
## classic or its subtitles are off (battle_scene.update and render: the toast).
func _notice(words: String, colour: Color, seconds: float, urgent := false) -> void:
	var sess: Dictionary = link.picture.get("session", {})
	if bool(sess.get("classic", false)) or str(sess.get("prefs", {}).get("subtitles", "all")) == "off":
		overlays.toast(words, colour, seconds)
	else:
		proposal.hear("", words, colour, null, null, urgent)


## A console order that belongs to the screen, not the game (session/news.Request).
func _request(name: String, value: Variant) -> void:
	if name == "key":
		_key_binding(value)
		return
	if name == "range":
		_display_range(value)
		return
	if name == "counsel":
		_toggle_counsel(null if value == null else str(value) == "on")
		return
	if name == "manual":
		overlays.open_manual(value)
		return
	if name == "sound":
		_sound(value)
		return
	if name == "bridge":
		var ask := {} if not (value is Array and (value as Array).size() == 2) else {"key": str(value[0]), "value": str(value[1])}
		link.request("display.bridge", ask, func(answer: Variant, _err: Variant) -> void:
			if answer is Dictionary:
				var prefs: Dictionary = answer.get("prefs", {})
				if not bool(prefs.get("wheel", true)):
					wheel.close()
				_keep({"bridge": prefs})
				log_panel.add_line({"text": str(answer.get("words", "")), "tone": "dim"}))
		return
	if name == "hud" and value is String and str(value).begins_with("jolt"):
		effects.jolt_on = str(value).ends_with("on")
		_keep({"jolt": effects.jolt_on})
		log_panel.add_line({"text": "The map jolts when your ship takes a heavy blow." if effects.jolt_on else
			"The map stays still when your ship is hit. 'hud jolt on' brings the jolt back.", "tone": "dim"})
		return
	if name == "hud" and not (value is String and str(value).begins_with("jolt")):
		if value != null:
			side.hud_detail = str(value) == "detail"
		log_panel.add_line({"text": "Panels show every number." if side.hud_detail else
			"Panels show what matters; hover one for its numbers. 'hud detail' shows them all.", "tone": "dim"})


## Open the order line with `words` in it, the caret at the end (an officer's name, 'address crew ').
func _type_line(words: String) -> void:
	order_line.field.text = words
	order_line.field.caret_column = words.length()
	order_line.field.grab_focus()


func _on_closed(why: String) -> void:
	# the game stopped without a goodbye in the middle of a battle: start it again, and it picks the battle up
	# from its journal (`--resume`), a second at most behind
	var in_battle := not link.picture.is_empty() or _restarts > 0
	if link.crashed(why) and in_battle and not _quitting and _restarts < MAX_RESTARTS:
		_restarts += 1
		log_panel.add_line({"text": "The game stopped unexpectedly. Picking the battle up where it left off…",
			"tone": "caution", "channel": "bridge"})
		print("link lost (%s): restarting the game (%d)" % [why, _restarts])
		var again := PackedStringArray(["--resume"])
		if link.restart(str(args.get("python", "")), again, args.has("lockstep")):
			if args.has("lockstep"):
				link.wait_for_picture()
			return
	_ended = why
	print("link closed: " + why)
	_write_report()
	if args.has("lockstep") or args.has("quit-after"):
		_quit()


func _say(text: String) -> void:
	link.request("orders.say", _with_pointing({"text": text}))


## "fire at him": the ship under the mouse, if the mouse is on the map and on a ship other than ours, within
## PICK_RADIUS (bridge.pointed_ship and tactical.pick). The game reads the pointing words as her name.
func pointed_ship() -> Variant:
	if _pointing_script != null:
		return _pointing_script
	var mouse := get_local_mouse_position()
	if not view.rect.has_point(mouse):
		return null
	var player: Variant = link.picture.get("player")
	var at := {}
	for key: String in ["own", "contacts"]:
		var ships: Dictionary = link.picture.get(key, {})
		for id: String in ships:
			if player == null or int(id) != int(player):
				var spot: Variant = _ship_at(int(id))
				if spot != null:
					at[int(id)] = spot
	return Picking.nearest(at, mouse, PICK_RADIUS)


func _with_pointing(params: Dictionary) -> Dictionary:
	var sid: Variant = pointed_ship()
	if sid != null:
		params["pointing"] = sid
	return params


## Tactical focus, as on the Pygame screen: while the captain types, the battle eases to a quarter speed (or
## pauses, or carries on, as Settings' "While you type" says), and goes back to their speed after.
func _on_typing(on: bool) -> void:
	if on == typing:
		return
	typing = on
	status.typing = on
	link.request("display.set", {"captain_typing": on})
	_type_idle = 0.0
	_focus(on)


## A key in the order line: focus comes back if it had lapsed.
func _keystroke() -> void:
	_type_idle = 0.0
	if typing and not _focused:
		_focus(true)


## Ease the battle for the captain (or let it run again). Words left waiting in the order line (a misheard order)
## hold it back only for FOCUS_LAPSE seconds without a keystroke, as on the Pygame screen.
func _focus(on: bool) -> void:
	if on == _focused:
		return
	_focused = on
	var session: Dictionary = link.picture.get("session", {})
	var focus := str(session.get("prefs", {}).get("focus", "slow"))
	if on:
		_captain_speed = float(session.get("speed", 1.0))
		status.captain_speed = _captain_speed
		_captain_paused = bool(session.get("paused", false))
		if focus == "slow" and _captain_speed > FOCUS_SPEED:
			link.request("clock.set", {"speed": FOCUS_SPEED})
		elif focus == "pause" and not _captain_paused:
			link.request("clock.set", {"paused": true})
	else:
		if focus == "slow" and _captain_speed > FOCUS_SPEED:
			link.request("clock.set", {"speed": _captain_speed})
		elif focus == "pause" and not _captain_paused:
			link.request("clock.set", {"paused": false})


# ------------------------------------------------------------------ ships, for the effects and sounds

func _ship(id: int) -> Variant:
	var own: Dictionary = link.picture.get("own", {})
	if own.has(str(id)):
		return motion.at("own:" + str(id), now)
	return motion.at("contact:" + str(id), now)


## Screen points no card may cover, in the cards' own coordinates: our ship and her target (render._keep_clear).
func _keep_clear() -> Array:
	var out: Array = []
	var player: Variant = link.picture.get("player")
	if player == null:
		return out
	var me: Dictionary = link.picture.get("own", {}).get(str(int(player)), {})
	for id: Variant in [player, me.get("target")]:
		if id != null:
			var at: Variant = _ship_at(int(id))
			if at is Vector2:
				out.append((at as Vector2) - view.rect.position)
	return out


func _ship_at(id: int) -> Variant:
	var at: Variant = _ship(id)
	return null if at == null else view.to_screen((at as Vector3).x, (at as Vector3).y)


func _ship_course(id: int) -> float:
	var at: Variant = _ship(id)
	return 0.0 if at == null else (at as Vector3).z


## [E] Where a phaser bank sits on a ship, along her course and to her starboard, world units (tactical._mount).
func _mount(id: int, bank: int) -> Variant:
	var cls := _class_of(id)
	var hull: Variant = map.catalogue.get("classes", {}).get(cls, {}).get("hull")
	if not hull is Dictionary:
		return null
	var banks: Array = (hull as Dictionary).get("banks", [])
	if bank < 0 or bank >= banks.size():
		return null
	var pos: Array = banks[bank]["pos"]
	var scale := float((hull as Dictionary).get("length", 100.0)) / 100.0
	return Vector2(float(pos[1]) * scale, float(pos[0]) * scale)


func _class_of(id: int) -> String:
	var own: Dictionary = link.picture.get("own", {})
	if own.has(str(id)):
		return str(own[str(id)].get("cls", ""))
	var v: Variant = link.picture.get("contacts", {}).get(str(id), {}).get("view", {}).get("cls")
	return str(v) if v != null else ""


func _ship_px(id: int) -> float:
	var cls := _class_of(id)
	return Art.drawn_length(map._length(cls), view.zoom)


# ------------------------------------------------------------------ every frame

func _process(delta: float) -> void:
	if _quitting:
		return
	var usec := Time.get_ticks_usec()
	if _last_frame_usec > 0:
		var ms := (usec - _last_frame_usec) / 1000.0
		_frame_ms.append(ms)
		if ms > SLOW_MS and _slow.size() < 200:
			_slow.append([snappedf(now, 0.01), link.picture.get("tick", 0), snappedf(ms, 0.1)])
	_last_frame_usec = usec
	now += delta
	if stock_view != null and stock_view.visible:
		_stock_age += delta
		if _stock_age >= STOCK_EVERY:
			_ask_stock()
		var busy: Array = []
		for r: Rect2 in map.label_rects:
			busy.append(Rect2(r.position - view.rect.position, r.size))
		busy.append_array(proposal.boxes)
		stock_view.busy = busy
		stock_view.own_id = int(link.picture.get("player")) if link.picture.get("player") != null else -1
		stock_view.rate = "paused" if bool(link.picture.get("session", {}).get("paused", false)) else \
			"%s×" % str(link.picture.get("session", {}).get("speed", 1.0))
	if wheel != null and wheel.visible:
		_tend_wheel()
	if proposal != null and stock_view != null:
		proposal.stock_floor = stock_view.chips_top() if stock_view.visible and not stock_view.stock.is_empty() else -1.0
		corner.stepped_aside = stock_view.visible or not proposal.check.is_empty()
		var pr := corner.printout_rect()
		proposal.printout_box = Rect2(pr.position - view.rect.position, pr.size) if pr.size.x > 0.0 else Rect2()
		_watch_tactic(delta)
	if proposal != null and proposal.counsel_open:
		_counsel_age += delta
		if _counsel_age >= COUNSEL_EVERY:
			_ask_counsel(false)
	if args.has("lockstep") and link.state == "connected" and not link.picture.is_empty():
		_run_script()
		if not _skipped:                   # --skip=seconds: play the battle up to there before the first frame
			_skipped = true
			_skipping = true
			var until := float(args.get("skip", "0"))
			var stuck := 0             # a paused battle (or one that has ended) doesn't move: don't wait on it forever
			while float(link.picture.get("tick", 0)) / 10.0 + 0.05 < until and link.state == "connected" and stuck < 20 \
					and not _check_due():
				var before := float(link.picture.get("tick", 0))
				# never past the script's next line: it lands on its own cycle, as Pygame's console puts it
				var stop := until
				if not _script.is_empty():
					stop = minf(stop, float(_script[0][0]))
				link.step_now(clampf(stop - before / 10.0, 0.1, 0.5))
				_run_script()
				stuck = stuck + 1 if float(link.picture.get("tick", 0)) == before else 0
				motion.record(link.picture, now)
				# framed from the start, as Pygame's is, before any key the script presses, and easing in and out
				# over the cycles skipped as it would have watching them (a cycle is a second at 1x)
				_follow_ship((float(link.picture.get("tick", 0)) - before) / 10.0)
			_skipping = false
		var session: Dictionary = link.picture.get("session", {})
		if not bool(session.get("paused", true)) and not _filmed():
			link.step_now(delta)       # the game applies the captain's speed itself, as it does in real time
	map.now = now
	view.shake = effects.jolt()               # the map alone is thrown; the panels stay put
	map.preview = order_line.previewed if order_line.field.has_focus() else []
	map.keep_out = []                         # the cards over the map, as last drawn: names keep off them
	for box: Rect2 in proposal.boxes:
		map.keep_out.append(Rect2(box.position + proposal.position, box.size))
	if mic_pill.is_visible_in_tree():
		map.keep_out.append(mic_pill.get_global_rect())
	var printout := corner.printout_rect()     # names keep off the printout, and the scale bar stands above it
	if printout.size.x > 0.0:
		map.keep_out.append(printout)
	map.scale_floor = printout.position.y if printout.size.x > 0.0 else -1.0
	if order_line.field.has_focus():
		order_line.point_at(pointed_ship())   # the preview follows the mouse from ship to ship
	effects.now = now
	var p := link.picture
	if p.is_empty():
		return
	var session: Dictionary = p.get("session", {})
	var paused := bool(session.get("paused", false))
	_follow_ship(delta)
	if _focused and typing:
		_type_idle += delta
		if _type_idle >= FOCUS_LAPSE:
			_focus(false)
	var rest := paused or _focused
	director.settle(rest, effects.count() > 0 or director.calm > 0.0, now, delta)
	_drift += delta * director.calm
	var bm := backdrop.material as ShaderMaterial
	bm.set_shader_parameter("cam", view.centre)
	bm.set_shader_parameter("drift", _drift)
	_sky(bm, p, paused, delta)
	proposal.typing = _focused and typing
	sounds.focus = 1.0 if _focused else 0.0
	var warp := 0.0
	var player: Variant = p.get("player")
	if player != null:
		warp = absf(float(p.get("own", {}).get(str(int(player)), {}).get("warp", 0.0)))
	sounds.tick(now, warp / 9.0, not paused)
	if now >= _next_sample:
		_next_sample = now + 60.0
		_memory.append([snappedf(now / 60.0, 0.01), snappedf(OS.get_static_memory_usage() / 1048576.0, 0.01),
			Performance.get_monitor(Performance.OBJECT_COUNT), Performance.get_monitor(Performance.OBJECT_RESOURCE_COUNT),
			Performance.get_monitor(Performance.OBJECT_NODE_COUNT),
			Performance.get_monitor(Performance.OBJECT_ORPHAN_NODE_COUNT)])
	if bool(p.get("outcome", {}).get("over", false)) and args.has("again"):
		if _over_at < 0.0:
			_over_at = now
		elif now - _over_at > 4.0 and _over_at > -2.0:
			_over_at = -9.0                 # once: leave, then start the next battle (the soak plays them back to back)
			link.request("battle.leave", {}, func(_r: Variant, _e: Variant) -> void:
				var next := _next_battle()
				link.request("battle.start", next))
	if args.has("minutes") and now >= float(args["minutes"]) * 60.0:
		_write_report()
		_quit()
		return
	# a script that takes stock stops the battle short of its moment: film it once the read has been up a second
	var stocked := stock_view.visible and not stock_view.stock.is_empty() and _stock_shown >= 1.0
	if stock_view.visible and not stock_view.stock.is_empty():
		_stock_shown += delta
	# and one whose tactic's officer reports, once the report has been up a second
	_check_shown = _check_shown + delta if not proposal.check.is_empty() else 0.0
	stocked = stocked or _check_shown >= 1.0
	# a check-in that is due is waited for (a few seconds at most), so the still has the report, not its countdown
	_check_wait = _check_wait + delta if _check_due() and proposal.check.is_empty() else 0.0
	var due := _check_wait > 0.0 and _check_wait < 3.0
	if args.has("quit-after") and not _shooting and (stocked or (not due and float(p.get("tick", 0)) / 10.0 >= float(args["quit-after"]))):
		_write_report()
		if args.has("shot"):
			_take_shot(str(args["shot"]))
			return
		_quit()


## A still being filmed has reached its cycle: the battle holds there, as Pygame's does, unless a check-in that is
## due still has to come up.
func _filmed() -> bool:
	if _shooting:
		return true
	if not args.has("quit-after") or _check_due():
		return false
	return float(link.picture.get("tick", 0)) / 10.0 >= float(args["quit-after"])


## The parity board's still (--shot=PATH, at --quit-after): the screen as drawn two frames on, so the motion,
## which draws a tick behind, has caught up; then quit.
func _take_shot(path: String) -> void:
	if _shooting:
		return
	_shooting = true
	for i in 2:
		await RenderingServer.frame_post_draw
	shot_image(get_viewport()).save_png(path)
	print("shot: " + path)
	_quit()


## The screen as it is shown. With HDR 2D the viewport holds linear colours and the screen gets them turned into
## sRGB; its image holds the linear ones, far too dark in a picture file, so they are turned here the same way.
static func shot_image(vp: Viewport) -> Image:
	var img := vp.get_texture().get_image()
	if vp.use_hdr_2d:
		img.convert(Image.FORMAT_RGBAF)
		var data := img.get_data().to_float32_array()
		for i in range(0, data.size(), 4):
			for c in 3:
				var v := clampf(data[i + c], 0.0, 1.0)
				data[i + c] = v * 12.92 if v <= 0.0031308 else 1.055 * pow(v, 1.0 / 2.4) - 0.055
		img = Image.create_from_data(img.get_width(), img.get_height(), false, Image.FORMAT_RGBAF, data.to_byte_array())
		img.convert(Image.FORMAT_RGBA8)
	return img


## Where the enemies are: every contact not known to be ours for the opening frame, and only those in sight for
## the close-up (battle_scene._frame_all and _close_in).
func _foes(in_sight := false) -> Array:
	var out := []
	var side := int(link.picture.get("side", 0))
	var contacts: Dictionary = link.picture.get("contacts", {})
	for id: String in contacts:
		var v: Dictionary = contacts[id].get("view", {})
		if v.get("side") != null and int(v["side"]) == side or in_sight and not bool(v.get("visible", false)):
			continue
		var at: Variant = motion.at("contact:" + id, now)
		if at != null:
			out.append(Vector2((at as Vector3).x, (at as Vector3).y))
	return out


## The map follows our ship and frames the enemies (world/view.gd).
func _follow_ship(delta: float) -> void:
	var me: Variant = null
	var player: Variant = link.picture.get("player")
	if player != null:
		var at: Variant = motion.at("own:" + str(int(player)), now)
		if at != null:
			me = Vector2((at as Vector3).x, (at as Vector3).y)
	var cover := 0.0                       # the officer's card at the foot of the map (battle_scene._bottom_cover)
	if proposal != null and proposal.proposal_box.size.y > 0.0:
		cover = minf(proposal.proposal_box.size.y + 18.0, view.rect.size.y * 0.45)
	if stock_view.visible:
		_frame_fight(delta)
		return
	view.follow(me, _foes(), _foes(true), delta, cover)


func _run_script() -> void:
	var t := float(link.picture.get("tick", 0)) / 10.0
	while not _script.is_empty() and float(_script[0][0]) <= t:
		if stock_view.visible and stock_view.stock.is_empty():
			return                                 # the next line waits for the read it may answer (key 1)
		var line: String = _script.pop_front()[1]
		if line == "run":
			link.request("clock.set", {"paused": false})
		elif line == "pause":
			link.request("clock.set", {"paused": true})
		elif line.begins_with("type "):            # the captain typing, as keys would: the preview shows
			order_line.field.grab_focus()
			order_line.field.text = line.substr(5)
			order_line.field.caret_column = order_line.field.text.length()
			order_line._changed(order_line.field.text)
		elif line == "enter":
			order_line._submit(order_line.field.text)
			order_line.field.release_focus()
		elif line == "yes" or line == "no":
			_answer(line == "yes", 0)
		elif line == "crash":                       # the pressure test: the game is killed mid-battle
			OS.kill(link.pid)
			link.pid = -1                       # killed and reaped here: nothing left for the link to wait on
		elif line.begins_with("key ") and not line.substr(4).strip_edges().contains(" "):   # 'key q' presses Q
			var press := InputEventKey.new()
			var key := line.substr(4).strip_edges()      # as Pygame names it: 'q', '=', 'left'
			# 'f5' is F5 ('capitalize' would make it "F 5", no key at all); 'escape' is Escape
			var named := key.to_upper() if key.length() <= 3 and key.begins_with("f") else key.capitalize()
			press.keycode = key.to_upper().unicode_at(0) as Key if key.length() == 1 else OS.find_keycode_from_string(named)
			press.pressed = true
			_unhandled_input(press)
		elif line.begins_with("tab "):             # 'tab fleet' opens that tab in the side panel
			for p: PanelKit in side.tabs.tabs():
				if p.title.to_lower() == line.substr(4).strip_edges().to_lower():
					side.tabs.show_panel(p)
		elif line.begins_with("view "):            # 'view damage', 'view scan'; the pages as Pygame names them
			var page := line.substr(5).strip_edges()
			if page.begins_with("manual"):
				overlays.open_manual(page.get_slice(":", 1) if page.contains(":") else null)
			elif page in PAGES:
				overlays.show_page(PAGES[page])
			else:
				side.view = page
		elif line.begins_with("mouse "):           # 'mouse 1300 210': the mouse rests there (a panel's tip shows)
			var xy := line.substr(6).split(" ", false)
			PanelKit.mouse_at = Vector2(float(xy[0]), float(xy[1]))
		elif line.begins_with("point "):           # 'point 3': the mouse rests on ship 3, for "fire at him"
			_pointing_script = int(line.substr(6))
		elif line.begins_with("hear "):            # a recording, as if the mic had heard it
			voice.send_file(line.substr(5).strip_edges())
		else:
			_say(line)


# ------------------------------------------------------------------ keys and the mouse

## The warp scenes play in a real battle on this screen, not in tests, films of the battle or soaks
## (`--warp-scene` plays them anyway).
func _films_warp() -> bool:
	if args.has("warp-scene"):
		return true
	return _warp_scenes and not (args.has("lockstep") or args.has("script") or args.has("auto") or args.has("again"))


## Dropping out of warp into the battle: the bridge's view, then hers from outside. The battle waits for it.
func _arrive() -> void:
	if not _films_warp() or warp_scene.playing():
		return
	var p := link.picture
	var mood := "battle"
	for id: String in p.get("contacts", {}):
		if str(p["contacts"][id].get("view", {}).get("cls", "")).begins_with("borg"):
			mood = "ominous"
	_warp_resume = not bool(p.get("session", {}).get("paused", true))
	if _warp_resume:
		link.request("clock.set", {"paused": true})
	warp_scene.play([{"view": "inside", "kind": "arrive"}, {"view": "outside", "kind": "arrive", "mood": mood}], _battles * 7 + 1)
	_after_warp(func() -> void:
		if _warp_resume:
			link.request("clock.set", {"paused": false}))


## Leaving the battle (it is over and our ship is still with us): she goes to warp, seen from outside with the
## camera placed by how it went, then from the bridge; `then` opens the debrief. False if there is no departure.
func _depart(then: Callable) -> bool:
	if _departed or not _films_warp():
		return false
	if warp_scene.playing():            # the battle ended while she was still arriving: leave once that is done
		warp_scene.finished.connect(func() -> void:
			if not _depart(then):
				then.call(), CONNECT_ONE_SHOT | CONNECT_DEFERRED)
		return true
	var p := link.picture
	var me: Dictionary = p.get("own", {}).get(str(int(p.get("player", -1))), {})
	if me.is_empty() or not bool(me.get("alive", me.get("exists", true))):
		return false
	_departed = true
	var damage := 1.0 - clampf(float(me.get("structure", 1.0)) / maxf(1.0, float(me.get("structure_max", 1.0))), 0.0, 1.0)
	var outcome: Dictionary = p.get("outcome", {})
	var won := outcome.get("winner") != null and int(outcome["winner"]) == int(p.get("side", 0))
	var mood := ("calm" if damage < 0.5 else "battle") if won else "fleeing"
	warp_scene.play([{"view": "outside", "kind": "engage", "mood": mood, "damage": damage},
		{"view": "inside", "kind": "engage"}], _battles * 11 + 3)
	_after_warp(then)
	return true


func _after_warp(then: Callable) -> void:
	warp_scene.finished.connect(then, CONNECT_ONE_SHOT)


## Push to talk works wherever the keyboard is, the order line included.
func _input(ev: InputEvent) -> void:
	if ev is InputEventKey and voice.key(ev as InputEventKey):
		get_viewport().set_input_as_handled()


func _unhandled_input(ev: InputEvent) -> void:
	if wheel.visible and _wheel_event(ev):
		get_viewport().set_input_as_handled()
		return
	if ev is InputEventMouse:
		_mouse(ev as InputEventMouse)
		return
	if not ev is InputEventKey or not ev.pressed or ev.echo:
		return
	var k: InputEventKey = ev
	var session: Dictionary = link.picture.get("session", {})
	if overlays.key(k):
		get_viewport().set_input_as_handled()
		return
	var macro := ShipKeys.macro_name(k)        # F-keys and Ctrl-letters run the captain's 'key' macros
	if macro != "" and keys.has(macro) and str(keys[macro]) != "":
		link.request("orders.say", {"text": str(keys[macro])})
		get_viewport().set_input_as_handled()
		return
	if k.ctrl_pressed and k.keycode in [KEY_Y, KEY_N]:
		_answer(k.keycode == KEY_Y, 0)
		return
	match k.keycode:
		KEY_SPACE:                             # [E] Space on a running fight stops it to take stock
			if not proposal.check.is_empty():
				_answer_check("stock")
			elif stock_view.visible:
				_take_stock(false)
			elif bool(session.get("paused", false)) or link.picture.get("player") == null \
					or bool(link.picture.get("outcome", {}).get("over", false)):
				link.request("clock.set", {"paused": not bool(session.get("paused", false))})
			else:
				_take_stock(true)
		KEY_BRACKETLEFT, KEY_BRACKETRIGHT, KEY_COMMA, KEY_PERIOD:
			var i := SPEEDS.find(float(session.get("speed", 1.0)))
			var up := k.keycode in [KEY_BRACKETRIGHT, KEY_PERIOD]
			i = clampi((i if i >= 0 else 2) + (1 if up else -1), 0, SPEEDS.size() - 1)
			link.request("clock.set", {"speed": SPEEDS[i]})
		KEY_ENTER, KEY_KP_ENTER, KEY_SLASH, KEY_QUOTELEFT:
			order_line.field.grab_focus()
			get_viewport().set_input_as_handled()
		KEY_Y:
			_answer(true, 0)
		KEY_N:
			_answer(false, 0)
		KEY_1, KEY_2, KEY_3, KEY_4:
			if not proposal.check.is_empty() and k.keycode in [KEY_1, KEY_2]:
				_answer_check("next" if k.keycode == KEY_1 else "keep")
			elif stock_view.visible:
				_choose_tactic(k.keycode - KEY_1)
			elif not proposal.follow_plan(k.keycode - KEY_1):   # the counsel's plans come before a proposal's choices
				_answer(true, k.keycode - KEY_1)
		KEY_O:
			_toggle_counsel(null)
		KEY_F1:
			overlays.show_page("" if overlays.mode == "help" else "help")
		KEY_H:
			overlays.open_manual(null)
		KEY_Q:
			map.show_arcs = not map.show_arcs       # each bank's firing arc (tactical.show_arcs)
		KEY_C:
			view.following = true                   # back on our ship
		KEY_EQUAL, KEY_PLUS, KEY_KP_ADD:
			view.zoom_by(1.25, view.rect.get_center())
		KEY_MINUS, KEY_KP_SUBTRACT:
			view.zoom_by(0.8, view.rect.get_center())
		KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN:
			var step := PAN_STEP
			view.pan({KEY_LEFT: step, KEY_RIGHT: -step}.get(k.keycode, 0.0), {KEY_UP: step, KEY_DOWN: -step}.get(k.keycode, 0.0))
		KEY_I:
			side.toggle_view("damage")
		KEY_ESCAPE:
			if not proposal.check.is_empty():
				_answer_check("keep")
			elif stock_view.visible:
				_take_stock(false)
			elif proposal.counsel_open:
				_toggle_counsel(false)
			elif side.view != "":
				side.view = ""
			elif not side.printout.is_empty():
				_printout([], null, true)
				link.request("display.set", {"chart_auto": false})   # the chart stays shut till asked for
			else:
				overlays.show_page("menu")
		KEY_M:
			sounds.muted = not sounds.muted
			voice.set_muted(sounds.muted)           # M hushes the bridge with everything else
			_keep({"muted": sounds.muted})
		_:
			_ship_key(k)


## The keys that act on the ship under command (input.py SHIP_KEYS): W and S warp, A and D turn (Shift: finely),
## F phasers, T torpedoes, P a probe, X scan, Tab and Shift-Tab the next target, R the next system to aim at,
## G shields, V point defence, E the command wheel on her target (or on our own ship).
func _ship_key(k: InputEventKey) -> void:
	var own := _own()
	if own.is_empty():
		return
	var order: Variant = null
	match k.keycode:
		KEY_W, KEY_S:
			link.request("orders.style_check", {"why": "a warp key"})
			order = ShipKeys.warp(own, 1 if k.keycode == KEY_W else -1)
		KEY_A, KEY_D:
			link.request("orders.style_check", {"why": "a helm key"})
			order = ShipKeys.turn(own, -1 if k.keycode == KEY_A else 1, k.shift_pressed)
		KEY_F:
			link.request("orders.fire_phasers", {"banks": null})
		KEY_T:
			link.request("orders.fire_torpedoes", {"tubes": null})
		KEY_P:
			link.request("orders.launch_probe", {})
		KEY_X:
			if own.get("target") != null:
				order = {"type": "Scan", "ship_id": int(own["id"]), "target": int(own["target"])}
		KEY_TAB:
			order = ShipKeys.cycle_target(own, link.picture.get("contacts", {}), -1 if k.shift_pressed else 1)
			if order == null:
				_notice("No contacts on sensors.", Look.CAUTION, 2.0, true)
		KEY_R:
			order = ShipKeys.next_aim(own, map.catalogue.get("aim_groups", []))
		KEY_G:
			order = ShipKeys.shields(own)
		KEY_V:
			var nxt := str(own.get("panel", {}).get("pd_click", "balanced"))
			order = {"type": "SetPointDefense", "ship_id": int(own["id"]), "doctrine": nxt}
			_notice("Point defense: " + nxt, Look.GOOD, 2.0)
		KEY_E:
			_open_wheel(int(own["target"]) if own.get("target") != null else int(own["id"]), null)
	if order is Dictionary:
		_give(order)
	get_viewport().set_input_as_handled()


## The ship under command, as the picture has her ({} with none), with the orders the keys gave since that
## picture already applied: W pressed twice before the next picture is two warp factors, as on the Pygame screen,
## where an order changes the ship at once.
func _own() -> Dictionary:
	var player: Variant = link.picture.get("player")
	if player == null:
		return {}
	var own: Dictionary = link.picture.get("own", {}).get(str(int(player)), {})
	var tick := int(link.picture.get("tick", 0))
	if _ahead.is_empty() or tick > _ahead_tick + 1 or own.is_empty():
		_ahead = {}
		return own
	var out := own.duplicate()
	out.merge(_ahead, true)
	return out


## An order from a key or a click: sent, and kept ahead of the picture until the game has shown it.
func _give(order: Dictionary) -> void:
	link.request("orders.submit", {"order": order})
	if _ahead.is_empty():
		_ahead_tick = int(link.picture.get("tick", 0))
	match str(order.get("type", "")):
		"SetHelm":
			if order.has("warp"):
				_ahead["desired_warp"] = order["warp"]
			if order.has("course"):
				_ahead["desired_course"] = order["course"]
		"SelectTarget":
			_ahead["target"] = order["target"]
			_ahead["target_subsystem"] = order.get("subsystem")


## The ship at a screen point: any ship on the map, ours included (tactical.pick).
func _pick(at: Vector2) -> Variant:
	var spots := {}
	for key: String in ["own", "contacts"]:
		for id: String in link.picture.get(key, {}):
			var spot: Variant = _ship_at(int(id))
			if spot != null:
				spots[int(id)] = spot
	return Picking.nearest(spots, at, PICK_RADIUS)


# ------------------------------------------------------------------ the mouse on the map

func _mouse(ev: InputEventMouse) -> void:
	var at := ev.position
	if ev is InputEventMouseMotion:
		if _drag != null:
			var d: Vector2 = at - (_drag as Vector2)
			if _dragged or absf(d.x) + absf(d.y) > DRAG_START:
				_dragged = true
				view.pan(d.x, d.y)
				_drag = at
		return
	var mb := ev as InputEventMouseButton
	if mb == null:
		return
	if not mb.pressed:
		if mb.button_index == MOUSE_BUTTON_LEFT and _drag != null and not _dragged:
			_left_click(at)
		if mb.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_MIDDLE]:
			_drag = null
		return
	if not view.rect.has_point(at):
		return
	if order_line.field.has_focus():
		order_line.field.release_focus()        # a click on the map leaves the order line
	match mb.button_index:
		MOUSE_BUTTON_WHEEL_UP:
			view.zoom_by(1.15, at)
		MOUSE_BUTTON_WHEEL_DOWN:
			view.zoom_by(1.0 / 1.15, at)
		MOUSE_BUTTON_LEFT:
			_drag = at
			_dragged = false
		MOUSE_BUTTON_MIDDLE:
			_drag = at
			_dragged = true
		MOUSE_BUTTON_RIGHT:
			_right_click(at, mb.shift_pressed)


## A click on a ship: an enemy becomes the target (aimed as before), one of ours shows in the Fleet tab.
func _left_click(at: Vector2) -> void:
	var own := _own()
	var sid: Variant = _pick(at)
	if own.is_empty() or sid == null:
		return
	if link.picture.get("contacts", {}).has(str(int(sid))):
		_give({"type": "SelectTarget", "ship_id": int(own["id"]), "target": int(sid),
			"subsystem": own.get("target_subsystem")})
	elif int(sid) != int(own["id"]) and link.picture.get("own", {}).has(str(int(sid))):
		side.select_ally(int(sid))


## A right-click: Shift on a ship closes on her, a ship opens her wheel, empty space steers for that point.
func _right_click(at: Vector2, shift: bool) -> void:
	var own := _own()
	if own.is_empty():
		return
	var sid: Variant = _pick(at)
	if sid != null and int(sid) != int(own["id"]) and shift:
		link.request("orders.submit", {"order": ShipKeys.pursue(own, int(sid))})
		return
	if sid != null and _open_wheel(int(sid), at):
		return
	link.request("orders.style_check", {"why": "a steering click"})
	_give(ShipKeys.steer(own, map.catalogue.get("classes", {}).get(_class_of(int(own["id"])), {}), view.to_world(at)))


# ------------------------------------------------------------------ the command wheel

## Open the wheel on a ship (an enemy, an ally or our own) at a screen point, or where she is. False if she has
## none (the Bridge setting has the wheel off, or she isn't on our sensors).
func _open_wheel(sid: int, at: Variant) -> bool:
	var own := _own()
	if own.is_empty() or not bool(link.picture.get("session", {}).get("prefs", {}).get("wheel", true)):
		return false
	var what := "own" if sid == int(own["id"]) else ("ally" if link.picture.get("own", {}).has(str(sid)) else "enemy")
	if what == "enemy" and not link.picture.get("contacts", {}).has(str(sid)):
		return false
	var rows: Array = map.catalogue.get("wheels", {}).get(what, [])
	if rows.is_empty():
		return false
	var pos: Variant = at if at != null else _ship_at(sid)
	if pos == null:
		pos = view.rect.get_center()
	var r := view.rect
	var reach := CommandWheel.RING + 24
	var c := Vector2(clampf((pos as Vector2).x, r.position.x + reach, r.end.x - reach),
		clampf((pos as Vector2).y, r.position.y + reach, r.end.y - reach - 30))
	wheel.open(sid, what, _ship_name(sid), rows, c - r.position)
	wheel.move(get_local_mouse_position() - r.position)
	sounds.play("lock", now, 0.0, 0.35)
	return true


func _ship_name(sid: int) -> String:
	var s: Dictionary = link.picture.get("own", {}).get(str(sid), {})
	if s.is_empty():
		s = link.picture.get("contacts", {}).get(str(sid), {})
	return str(s.get("name", s.get("view", {}).get("name", "?")))


## While the wheel is open it takes the mouse, the keys 1 to 8, Enter, E and Esc; any other key closes it and
## does its usual job. True if it used the event.
func _wheel_event(ev: InputEvent) -> bool:
	var at := get_local_mouse_position() - view.rect.position
	var pick: Variant = "stay"
	if ev is InputEventMouseMotion:
		wheel.move(at)
		return true
	if ev is InputEventMouseButton:
		var mb: InputEventMouseButton = ev
		if not mb.pressed:
			return true
		if mb.button_index == MOUSE_BUTTON_LEFT:
			pick = wheel.click(at)
		elif mb.button_index == MOUSE_BUTTON_RIGHT:
			pick = null
		else:
			return true
	elif ev is InputEventKey:
		var k: InputEventKey = ev
		if not k.pressed or k.echo:
			return true
		if k.keycode >= KEY_1 and k.keycode <= KEY_8:
			pick = wheel.key(k.keycode - KEY_1)
		elif k.keycode in [KEY_ENTER, KEY_KP_ENTER] and wheel.chosen() != null:
			pick = wheel.chosen()
		elif k.keycode == KEY_E:
			pick = null
		else:
			wheel.close()
			return k.keycode == KEY_ESCAPE
	else:
		return false
	if pick is String and pick == "stay":
		return true
	var line := _wheel_line(pick) if pick is Dictionary else ""
	wheel.close()
	if line.begins_with("type:"):
		_type_line(line.substr(5))
	elif line != "":
		_say(line)
	return true


func _wheel_line(s: Dictionary) -> String:
	var own := _own()
	var target: Variant = _ship_name(int(own["target"])) if not own.is_empty() and own.get("target") != null else null
	return CommandWheel.fill(str(s.get("line", "")), wheel.ship_name, str(own.get("name", "me")), target)


## Each frame while the wheel is open: the line a click would run, under it; and it shuts when her ship has gone.
func _tend_wheel() -> void:
	var sid := wheel.ship_id
	if not link.picture.get("own", {}).has(str(sid)) and not link.picture.get("contacts", {}).has(str(sid)):
		wheel.close()
		return
	var pick: Variant = wheel.chosen()
	var line := _wheel_line(pick) if pick is Dictionary else ""
	wheel.preview = line.substr(5) + "…" if line.begins_with("type:") else line


# ------------------------------------------------------------------ the screen's own console orders

## `key` (list the macros), `key F5 fire all phasers 10` (set one), `key F5` (clear it): kept in the settings.
func _key_binding(value: Variant) -> void:
	if value == null:
		if keys.is_empty():
			log_panel.add_line({"text": "No keys defined. e.g. 'key F5 fire all phasers 10'.", "tone": "dim"})
		var names := keys.keys()
		names.sort()
		for n: String in names:
			log_panel.add_line({"text": "%-4s %s" % [n, str(keys[n])], "tone": "text", "mono": true})
		return
	var name := str(value[0])
	var line := str(value[1]) if value.size() > 1 and value[1] != null else ""
	if line != "":
		keys[name] = line
		log_panel.add_line({"text": "%s = %s" % [name, line], "tone": "dim"})
	else:
		keys.erase(name)
		log_panel.add_line({"text": name + " cleared.", "tone": "dim"})
	side.orders.keys = keys
	link.request("settings.set", {"values": {"keys": keys}})


## `range` (say it), `range 20000` (set it), `range in` / `range out` (halve or double it): world units from the
## map's middle to its nearer edge; the map follows our ship again.
func _display_range(value: Variant) -> void:
	var now_r := view.display_range()
	if value == null:
		log_panel.add_line({"text": "Display range %s units." % PanelKit.thousands(now_r), "tone": "dim"})
		return
	var r := now_r / 2.0 if str(value) == "in" else (now_r * 2.0 if str(value) == "out" else float(value))
	r = clampf(r, 200.0, 500000.0)
	view.zoom = clampf(minf(view.rect.size.x, view.rect.size.y) / 2.0 / r, View.MIN_ZOOM, View.MAX_ZOOM)
	view.captain_zoom = view.zoom
	view.following = true
	log_panel.add_line({"text": "Display range set to %s units." % PanelKit.thousands(r), "tone": "dim"})


## Space on a running fight: stop it and read it on the map, or go back to it with the view the captain had.
func _take_stock(on: bool) -> void:
	if on == stock_view.visible:
		return
	if on:
		link.request("clock.set", {"paused": true})
		_stock_cam = [view.centre, view.zoom, view.following]
		proposal.counsel_open = false
		if overlays.mode == "brief":
			overlays.show_page("")
		stock_view.stock = {}
		stock_view.chosen = 0
		_ask_stock()
	else:
		link.request("clock.set", {"paused": false})
		if not _stock_cam.is_empty():
			view.centre = _stock_cam[0]
			view.zoom = _stock_cam[1]
			view.following = _stock_cam[2]
			_stock_cam = []
	stock_view.visible = on
	proposal.stock_open = on
	status.stock_open = on


func _ask_stock() -> void:
	_stock_age = 0.0
	link.request("crew.stock", {}, func(st: Variant, _e: Variant) -> void:
		if not stock_view.visible:
			return
		if st is Dictionary:
			stock_view.stock = st
		else:
			_take_stock(false))                # nothing to read: back to the fight


## [E] When the chosen tactic's time is up, time slows and its officer reports; the report closes on its own after
## a few seconds and the tactic carries on (battle_scene._watch_tactic).
func _watch_tactic(delta: float) -> void:
	var session: Dictionary = link.picture.get("session", {})
	if not proposal.check.is_empty():
		proposal.check_left = maxf(0.0, _check_until - now)
		var rate := float(session.get("speed", 1.0))
		if _check_slow > 0.0 and is_equal_approx(rate, _check_slow):
			rate = CHECK_SPEED                # the slow rate shows from the start, as the clock catches up
		proposal.check_rate = "%s×" % String.num(rate, 2)
		if bool(link.picture.get("outcome", {}).get("over", false)) or \
				(now >= _check_until and not bool(session.get("paused", false))):
			_answer_check("keep")
		return
	if stock_view.visible or bool(session.get("paused", false)) or not session.get("tactic") is Dictionary:
		_check_age = 0.0
		return
	_check_age += delta
	if _check_age < CHECK_EVERY and not _check_due():   # its time is up: ask at once, not on the next round
		return
	_check_age = 0.0
	link.request("crew.tactic_check", {}, func(c: Variant, _e: Variant) -> void:
		if not c is Dictionary or not proposal.check.is_empty():
			return
		proposal.check = c
		_check_until = now + CHECK_LINGER
		proposal.check_left = CHECK_LINGER
		var speed := float(link.picture.get("session", {}).get("speed", 1.0))
		_check_slow = -1.0
		if speed > CHECK_SPEED:            # the captain's own speed is put back when the report closes
			_check_slow = speed
			link.request("clock.set", {"speed": CHECK_SPEED}))


## The chosen tactic's time is up: skipping ahead stops there, so its officer's report is seen.
func _check_due() -> bool:
	var t: Variant = link.picture.get("session", {}).get("tactic")
	return t is Dictionary and float(t.get("left", 1.0)) <= 0.0


## The captain's answer to a check-in: "next" (the officer's suggestion), "keep", or "stock" (keep, and take stock).
func _answer_check(how: String) -> void:
	if proposal.check.is_empty():
		return
	proposal.check = {}
	link.request("crew.answer_check", {"how": how})
	if _check_slow > 0.0 and is_equal_approx(float(link.picture.get("session", {}).get("speed", 1.0)), CHECK_SPEED):
		link.request("clock.set", {"speed": _check_slow})   # unless the captain chose a speed meanwhile
	_check_slow = -1.0
	if how == "stock":
		_take_stock(true)


## Keys 1 to 3, or a click, while taking stock: run that officer's tactic, and back to the fight.
func _choose_tactic(i: int) -> void:
	if not stock_view.visible or i < 0 or i >= stock_view.stock.get("tactics", []).size():
		return
	link.request("crew.tactic", {"tactic": i})
	_take_stock(false)


## Taking stock: ease the map out to show the whole fight, every ship of ours and every enemy in it within reach,
## clear of the read at the top and the tactics along the foot (battle_scene._frame_fight).
func _frame_fight(delta: float) -> void:
	var pts: Array = []
	for id: String in link.picture.get("own", {}):
		var at: Variant = motion.at("own:" + id, now)
		if at != null:
			pts.append(Vector2((at as Vector3).x, (at as Vector3).y))
	var me: Variant = pts[0] if not pts.is_empty() else null
	var player: Variant = link.picture.get("player")
	if player != null:
		var at: Variant = motion.at("own:" + str(int(player)), now)
		if at != null:
			me = Vector2((at as Vector3).x, (at as Vector3).y)
	for p: Vector2 in _foes(true):
		if me == null or p.distance_to(me) < STOCK_REACH:
			pts.append(p)
	if pts.is_empty():
		return
	var r := view.rect
	var top := 116.0
	var foot := StockView.CHIP_H + 30.0
	var lo: Vector2 = pts[0]
	var hi: Vector2 = pts[0]
	for p: Vector2 in pts:
		lo = lo.min(p)
		hi = hi.max(p)
	var zoom := minf((r.size.x - 160) / maxf(hi.x - lo.x, 1.0), (r.size.y - top - foot - 80) / maxf(hi.y - lo.y, 1.0))
	zoom = maxf(View.MIN_ZOOM, minf(zoom, minf(float(_stock_cam[1]) if not _stock_cam.is_empty() else zoom, STOCK_MAX_ZOOM)))
	# the fight's middle in the middle of the clear part (the map's y runs up, the screen's down)
	var c := Vector2((lo.x + hi.x) / 2.0, (lo.y + hi.y) / 2.0 - ((foot - top) / 2.0) / zoom)
	var k := minf(1.0, delta * STOCK_EASE)
	view.following = false
	view.lift = 0.0
	view.centre += (c - view.centre) * k
	view.zoom *= pow(zoom / view.zoom, k)


## O, or 'counsel': each officer's way forward over the left of the map. Opening asks for fresh plans;
## while open they are re-read every COUNSEL_EVERY seconds (the officers' own cache decides when they rethink).
func _toggle_counsel(on: Variant) -> void:
	proposal.counsel_open = (not proposal.counsel_open) if on == null else bool(on)
	if proposal.counsel_open:
		_ask_counsel(true)


func _ask_counsel(force: bool) -> void:
	_counsel_age = 0.0
	link.request("crew.counsel", {"force": force}, func(plans: Variant, _err: Variant) -> void:
		if plans is Array:
			proposal.plans = plans)


## The battle after this one, on a soak run (--again): the same preset, or the next seed.
func _next_battle() -> Dictionary:
	if args.has("preset"):
		return {"preset": args["preset"]}
	if args.has("patrol"):
		return {"patrol": int(args["patrol"]) + _battles}
	return {"quick": int(args.get("quick", "1")) + _battles}


## Leave the battle. Until the Godot screen has its own menus (the plan's phase 4) that also closes the game;
## a soak run (--again) starts the next battle instead.
func _leave() -> void:
	if _depart(_leave):          # she goes to warp first, then the battle is left (_depart plays once)
		return
	link.request("battle.leave", {}, func(_r: Variant, _e: Variant) -> void:
		if args.has("again"):
			var next := _next_battle()
			link.request("battle.start", next)
		else:
			_quit())


## A page opened or closed: the bridge holds its proposals while the captain reads one (session.busy_elsewhere).
func _overlay_changed(m: String) -> void:
	if m != "":
		order_line.field.release_focus()
	link.request("display.set", {"busy_elsewhere": m != ""})


func _answer(yes: bool, choice: int) -> void:
	if link.picture.get("session", {}).get("proposal") == null or stock_view.visible:
		return                       # taking stock: the proposal waits hidden behind it, its keys off (input.py)
	if yes:
		link.request("orders.accept_proposal", {"choice": choice})
	else:
		link.request("orders.belay_proposal", {})


# ------------------------------------------------------------------ the pressure test's numbers

## Quit cleanly: silence the sounds, give the audio side a few frames to let their playbacks go, then quit.
## Closing the window comes here too.
func _quit() -> void:
	if _quitting:
		return
	_quitting = true
	sounds.release()
	if voice != null:
		voice.silence()
	# the audio thread lets go of a stopped sound only at its next mix: give it a quarter second, in real time
	await get_tree().create_timer(QUIT_SETTLE, true, false, true).timeout
	get_tree().quit()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		_quit()


func _write_report() -> void:
	if not args.has("report") or _frame_ms.is_empty():
		return
	var sorted := _frame_ms.duplicate()
	sorted.sort()
	var under := 0
	for ms in sorted:
		if ms < 16.7:
			under += 1
	var out := {
		"frames": sorted.size(), "frame_ms_median": sorted[sorted.size() / 2],
		"frame_ms_p95": sorted[int(sorted.size() * 0.95)], "frame_ms_max": sorted[sorted.size() - 1],
		"slow_frames": _slow,
		"share_under_16_7ms": float(under) / sorted.size(), "counters": director.counters,
		"tick": link.picture.get("tick", 0), "log_lines": log_panel.lines, "ended": _ended,
		"battles": _battles, "memory_mb": _memory, "screen_seconds": now, "voice": voice.heard, "voice_lines": voice.played, "restarts": _restarts,
		"renderer": RenderingServer.get_current_rendering_driver_name(),
		"adapter": RenderingServer.get_video_adapter_name(),
	}
	var f := FileAccess.open(str(args["report"]), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(out, "  "))
