class_name TitleScreen
extends Control
## The title screen: the Pygame main menu's splash (ui/menu_scene.py) in the Godot screen. The gold "BEGIN : TREK"
## lettering and its subtitle over a 3D showpiece (title/showpiece.gd): the Enterprise flying past, firing,
## dropping out of warp and going to warp, and meeting a Borg cube, a Klingon battle cruiser and a strike on a
## waiting Klingon in turn. Enter starts a quick battle, P a patrol; K and B summon a Klingon or the Borg; Esc
## twice quits.
##
## A screen started with a battle on its command line (--quick, --preset, --patrol, --script: films, soaks and
## parity runs) goes straight to the battle. --showpiece-seed=N picks the passes; --summon=borg|klingon|strike
## brings an enemy at once.

const TITLE_SIZE := 84            # the Pygame menu's title lettering, pixels; the art is baked at twice that
const MENU_SOUND := 0.4           # × the player's volume: the flybys are heard, quietly
const QUIT_CONFIRM := 2.5         # seconds: a second Esc within this quits
const OPENING := 1.8              # seconds the screen takes to come up from black
const SHEEN_EVERY := 11.0         # seconds between sweeps of light across the lettering ...
const SHEEN_TIME := 1.6           # ... each this long
const QUIT_SETTLE := 0.25

var showpiece: Showpiece
var sounds := Sounds.new()
var menu: TitleMenu
var art: TextureRect
var args := {}
var now := 0.0

var _black: ColorRect
var _quit_armed := -99.0
var _leaving := false


func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	args = Launch.args()
	for k: String in Launch.STRAIGHT_IN:
		if args.has(k):
			_begin.call_deferred({})
			return
	get_tree().auto_accept_quit = false
	showpiece = Showpiece.new()
	if args.has("showpiece-seed"):
		showpiece.seed_with(int(args["showpiece-seed"]))
	add_child(showpiece)
	showpiece.sound.connect(_on_sound)
	_hear()
	add_child(sounds)
	art = TextureRect.new()
	var img := Image.load_from_file(Look.assets_dir().path_join("title.png"))
	if img != null and not img.is_empty():
		art.texture = ImageTexture.create_from_image(img)
	art.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	art.stretch_mode = TextureRect.STRETCH_SCALE
	art.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/title_art.gdshader")
	art.material = m
	add_child(art)
	menu = TitleMenu.new()
	menu.set_anchors_preset(Control.PRESET_FULL_RECT)
	menu.items = [
		["Quick battle", func() -> void: _begin({"quick": str(randi_range(1, 99999))}), "A seeded random engagement", "Enter"],
		["Patrol", func() -> void: _begin({"patrol": str(randi_range(1, 99999))}),
			"A random mission: an ambush, a wolf pack, a second wave, an escort or a flagship", "P"],
		["Quit", _quit, "Leave the game (or Esc twice)", "Esc"],
	]
	add_child(menu)
	_black = ColorRect.new()
	_black.color = Color.BLACK
	_black.set_anchors_preset(Control.PRESET_FULL_RECT)
	_black.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_black)
	_layout()
	get_viewport().size_changed.connect(_layout)
	if args.has("summon"):
		showpiece.summon(str(args["summon"]))


func _layout() -> void:
	var view := get_viewport_rect().size         # anchored to the whole window, it is this size already
	if art.texture != null:
		var pad := TITLE_SIZE / 3.0
		art.position = Vector2(80.0 - pad, 40.0 - pad)
		art.size = art.texture.get_size() / 2.0
		# her passes keep clear of the lettering and of the menu, with its tip line (an ambush or a fight may not)
		showpiece.keep_out = [Rect2(art.position + Vector2(pad, pad), art.size - Vector2(pad, pad) * 2.0),
			Rect2(84, 140, 420, 220 + 49.0 * menu.items.size() - 140 + 30)]
	sounds.set_map(Rect2(Vector2.ZERO, view))


## The sound settings the battle screen last heard (volume, muted, the chosen sounds), at the menu's level.
func _hear() -> void:
	sounds.load_from()
	var st := Launch.sound_settings()
	sounds.volume = clampf(float(st.get("volume", sounds.volume)), 0.0, 1.0)
	sounds.muted = bool(st.get("muted", false))
	var picked: Variant = st.get("sounds", {})
	if picked is Dictionary:
		for n: String in picked:
			sounds.choose(n, str(picked[n]))


func _on_sound(name: String, at: Vector3, level: float) -> void:
	if _leaving:
		return
	var x := showpiece.on_screen(at).x
	var pan := clampf(x / maxf(1.0, size.x) * 2.0 - 1.0, -1.0, 1.0)
	sounds.play(name, now, pan, level * MENU_SOUND)


func _process(delta: float) -> void:
	if showpiece == null:
		return
	now += delta
	sounds.tick(now, 0.0, false)
	var up := clampf(now / OPENING, 0.0, 1.0)
	_black.color.a = (1.0 - up) * (1.0 - up)
	var m := art.material as ShaderMaterial
	m.set_shader_parameter("reveal", clampf((now - 0.4) / 1.2, 0.0, 1.0))
	var cycle := fmod(now - 1.2, SHEEN_EVERY)
	m.set_shader_parameter("sheen", -1.0 if now < 1.2 or cycle > SHEEN_TIME else lerpf(-0.15, 1.15, cycle / SHEEN_TIME))
	menu.reveal = clampf((now - 0.9) / 0.9, 0.0, 1.0)
	menu.caution = "Press Esc again to quit" if now - _quit_armed < QUIT_CONFIRM else ""


func _unhandled_key_input(event: InputEvent) -> void:
	var k := event as InputEventKey
	if k == null or not k.pressed or k.echo or showpiece == null:
		return
	match k.keycode:
		KEY_ENTER, KEY_KP_ENTER:
			_begin({"quick": str(randi_range(1, 99999))})
		KEY_P:
			_begin({"patrol": str(randi_range(1, 99999))})
		KEY_K:
			showpiece.summon("klingon")      # a Klingon on demand, for anyone who wants to see one
		KEY_B:
			showpiece.summon("borg")         # and a Borg cube
		KEY_ESCAPE:
			if now - _quit_armed < QUIT_CONFIRM:
				_quit()
			else:
				_quit_armed = now
		_:
			return
	get_viewport().set_input_as_handled()


## Into the battle screen, which starts the game with `battle` (or with its own command line).
func _begin(battle: Dictionary) -> void:
	if _leaving:
		return
	_leaving = true
	Launch.battle = battle
	sounds.silence()
	get_tree().change_scene_to_file("res://scenes/battle.tscn")


func _quit() -> void:
	if _leaving:
		return
	_leaving = true
	sounds.release()
	await get_tree().create_timer(QUIT_SETTLE, true, false, true).timeout
	get_tree().quit()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		_quit()
