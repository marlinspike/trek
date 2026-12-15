class_name Sounds
extends Node
## The battle's sound: the game's own synthesised effects (written as files by `python -m begin.tools.sounds`)
## played by the same rules as the Pygame screen (ui/audio.py). A sound follows what the captain can see: panned
## to where it happened, quieter toward the map's edges and muffled when far, never the same sound twice inside
## its gap, a blow from a phaser heard when the beam lands. A quiet engine hum loops under the battle and ducks
## under the big blasts. Without the files, or without an audio device, it does nothing.

const CHANNELS := 16

var volume := 0.6
var muted := false
var hum_share := 0.35
var focus := 0.0                  # 0..1 while the captain types: the battle steps back, and so does its sound
var problems: PackedStringArray = []

var _rules: Dictionary = {}
var _streams: Dictionary = {}     # name or name~ (far copy) -> AudioStreamWAV
var _players: Array[AudioStreamPlayer2D] = []
var _hum: AudioStreamPlayer
var _last: Dictionary = {}        # name -> screen seconds it last played
var _later: Array = []            # [when, name, pan, level]
var _duck := -99.0
var _drive := 0.0
var _rect := Rect2(0, 0, 1600, 900)


## Where the sounds are: godot/sounds in the checkout, or the folder the downloadable game names (BEGIN_SOUNDS).
static func default_folder() -> String:
	var named := OS.get_environment("BEGIN_SOUNDS")
	return named if named != "" else ProjectSettings.globalize_path("res://sounds")


## Load the sounds from `folder` (godot/sounds by default). False if they aren't there.
func load_from(folder: String = "") -> bool:
	if folder == "":
		folder = default_folder()
	var rules_path := folder.path_join("sounds.json")
	if not FileAccess.file_exists(rules_path):
		problems.append("no sounds in %s: run python -m begin.tools.sounds" % folder)
		return false
	_rules = JSON.parse_string(FileAccess.get_file_as_string(rules_path))
	for name: String in _rules.get("sounds", []):
		_load(name, folder.path_join(name + ".wav"))
		if name in _rules.get("far", []):
			_load(name + "~", folder.path_join(name + "-far.wav"))
	var hum: AudioStreamWAV = _streams.get("hum")
	if hum != null:
		hum.loop_mode = AudioStreamWAV.LOOP_FORWARD
		hum.loop_begin = 0
		hum.loop_end = int(hum.get_length() * hum.mix_rate)
		_hum = AudioStreamPlayer.new()
		_hum.stream = hum
		_hum.volume_db = -80.0
		add_child(_hum)
	for i in CHANNELS:
		var p := AudioStreamPlayer2D.new()
		p.attenuation = 0.0
		p.max_distance = 1e6
		p.panning_strength = 1.0
		add_child(p)
		_players.append(p)
	return true


## Pick a version of a sound that has several (`phaser` "b"): its files replace the plain ones.
func choose(name: String, version: String, folder: String = "") -> void:
	if folder == "":
		folder = default_folder()
	if version in _rules.get("variants", {}).get(name, []):
		_load(name, folder.path_join("%s-%s.wav" % [name, version]))
		if name in _rules.get("far", []):
			_load(name + "~", folder.path_join("%s-%s-far.wav" % [name, version]))


func _load(key: String, path: String) -> void:
	if FileAccess.file_exists(path):
		var s := AudioStreamWAV.load_from_file(path)
		if s != null:
			_streams[key] = s


## The map's rectangle on screen, for panning.
func set_map(rect: Rect2) -> void:
	_rect = rect


## Play `name` now (or after `delay` seconds); pan -1 (left) to 1 (right), level 0 to 1 before the volume.
## Quitting: stop every sound and let go of its stream, so the audio side has nothing left to free when the
## engine shuts down (a playback still held then is reported as leaked). The screen waits a few frames after this.
func silence() -> void:
	_later.clear()
	for p in _players:
		p.stop()
		p.stream = null
	if _hum != null:
		_hum.stop()
		_hum.stream = null


## Silence everything and drop the loaded sounds too (on quitting).
func release() -> void:
	silence()
	_streams.clear()


func _exit_tree() -> void:
	silence()


func play(name: String, now: float, pan: float = 0.0, level: float = 1.0, delay: float = 0.0) -> void:
	if delay > 0.005:
		_later.append([now + delay, name, pan, level])
		return
	if muted or volume <= 0.0 or level <= 0.02 or not _streams.has(name):
		return
	if now - float(_last.get(name, -99.0)) < float(_rules.get("min_gap", {}).get(name, 0.05)):
		return
	var stream: AudioStreamWAV = _streams[name]
	if level < float(_rules.get("far_level", 0.45)) and _streams.has(name + "~"):
		stream = _streams[name + "~"]
		level = minf(1.0, level * 1.3)
	var player := _free_player()
	if player == null:
		return
	_last[name] = now
	if name in _rules.get("loud", []) and level > 0.5:
		_duck = now
	player.stream = stream
	player.position = _rect.get_center() + Vector2(pan * _rect.size.x / 2.0, 0.0)
	player.volume_db = linear_to_db(maxf(0.0001, volume * level * (1.0 - 0.45 * focus)))
	player.play()


func _free_player() -> AudioStreamPlayer2D:
	for p in _players:
		if not p.playing:
			return p
	return null


## Every frame: play what was waiting for its moment and keep the hum going at the engines' pitch of work.
func tick(now: float, drive: float, running: bool) -> void:
	if not _later.is_empty():
		var keep: Array = []
		for x: Array in _later:
			if float(x[0]) <= now:
				play(x[1], now, x[2], x[3])
			else:
				keep.append(x)
		_later = keep
	_drive = clampf(drive, 0.0, 1.0)
	if _hum == null:
		return
	var want := 0.0
	if running and not muted and hum_share > 0.0:
		var dip := clampf((now - _duck) / 1.2, 0.0, 1.0)
		want = volume * hum_share * (0.55 + 0.45 * _drive) * (0.35 + 0.65 * dip) * (1.0 - 0.4 * focus)
	if want <= 0.002:
		if _hum.playing:
			_hum.stop()
		return
	if not _hum.playing:
		_hum.play()
	_hum.volume_db = linear_to_db(want)


## Hear one tick's events the way the Pygame screen does (Audio.events): `heard` gives (pan, level) for a screen
## point or null; `where` a ship's screen point; `visible` the ship ids the captain can see.
func events(items: Array, now: float, heard: Callable, where: Callable, visible: Dictionary) -> void:
	if muted:
		return
	for e: Dictionary in items:
		var name := ""
		var spot: Variant = null
		var weight := 1.0
		var extra := ""
		var kind := str(e.get("kind", ""))
		var sid := int(e.get("ship_id", -1)) if e.get("ship_id") != null else -1
		if kind == "PhaserFired" and visible.has(sid):
			name = "phaser"
			spot = heard_world.call(e["origin"])
			weight = 0.3 if bool(e.get("defensive", false)) else 0.55 + 0.45 * clampf(float(e.get("power", 1.0)), 0.0, 1.0)
		elif kind == "HiveEvent" and str(e.get("kind_", e.get("event", ""))) in _rules.get("hive_heard", []):
			name = "hive"
			spot = where.call(sid)
		elif kind == "TorpedoLaunched" and visible.has(sid):
			name = "launch"
			spot = where.call(sid)
			extra = "thunk"
		elif kind == "Detonation":
			var source := str(e.get("source", ""))
			name = "fizzle" if str(e.get("cause", "")) == "intercepted" else ("breakup" if source in ["ship", "destruct"] else "blast")
			spot = heard_world.call([e["x"], e["y"]])
		elif kind == "ShieldHit" and visible.has(sid):
			var collapsed := bool(e.get("collapsed", false))
			name = "collapse" if collapsed else "shield"
			spot = where.call(sid)
			weight = 1.0 if collapsed else 0.6 + 0.4 * clampf(float(e.get("strength", 0.0)) / 100.0, 0.0, 1.0)
		elif kind == "HullHit" and visible.has(sid) and float(e.get("amount", 0.0)) > 0.0:
			name = "hull"
			spot = where.call(sid)
			weight = 0.45 + 0.55 * minf(1.0, float(e.get("amount", 0.0)) / 30.0)
		if name == "" or spot == null:
			continue
		var h: Variant = heard.call(spot)
		if h == null:
			continue
		var pl: Vector2 = h
		play(name, now, pl.x, pl.y * weight)
		if extra != "":
			play(extra, now, pl.x, pl.y * 0.8)


## Set by the battle screen: turns a world point [x, y] into a screen point.
var heard_world: Callable = func(p: Array) -> Variant: return null
