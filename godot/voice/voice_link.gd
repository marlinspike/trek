class_name VoiceLink
extends Node
## Spoken orders and the officers' voices (docs/protocol/README.md, Voice; ui/battle/voice.py on the Pygame screen).
##
## Hold the push-to-talk key (Right Alt, which is Option on a Mac; `voice key` changes it), say the order and let
## go. The recording goes to the game, whose speech engine hears it; the words come back and run exactly as if
## typed, and the log shows them. If the game can't make sense of them they wait in the order line to be fixed: a
## misheard order is never guessed at. The officers' voices are the game's too: it speaks with the computer's own
## voices, or sends Piper's lines here to play. M hushes them with everything else.

## Every recording heard, with what became of it: for the pressure test's report.
var heard: Array = []
var link: GameLink
var order_line: OrderLine
var log_panel: BridgeLog
var pill: MicPill
var mic: Mic
var state := "idle"               # idle | listening | hearing | testing
var info: Dictionary = {}         # the game's `voice.ready`: enabled, engine, key, listen, problem
var muted := false
var open_page: Callable           # (page: String) -> void: `speak` alone opens the Bridge voices page
var played := 0                   # officers' lines played (Piper's), for the report

const KEYS := {"right alt": [KEY_ALT, KEY_LOCATION_RIGHT], "right ctrl": [KEY_CTRL, KEY_LOCATION_RIGHT],
	"right shift": [KEY_SHIFT, KEY_LOCATION_RIGHT], "caps lock": [KEY_CAPSLOCK, KEY_LOCATION_UNSPECIFIED],
	"f13": [KEY_F13, KEY_LOCATION_UNSPECIFIED], "backslash": [KEY_BACKSLASH, KEY_LOCATION_UNSPECIFIED]}

var _player: AudioStreamPlayer
var _test_until := -1.0
var _sent_at := 0.0
var _label := ""                  # what the recording on its way is called in the report (the test's file name)


func _ready() -> void:
	mic = Mic.new()
	add_child(mic)
	_player = AudioStreamPlayer.new()
	add_child(_player)
	link.notice.connect(_on_notice)
	link.hello.connect(func(_p: Dictionary) -> void: refresh())


func refresh() -> void:
	link.request("voice.ready", {}, func(r: Variant, _e: Variant) -> void:
		if r is Dictionary:
			info = r
			pill.key = str(info.get("key", "right alt")))


## Whether a key event is the push-to-talk key.
func is_key(k: InputEventKey) -> bool:
	var want: Array = KEYS.get(str(info.get("key", "right alt")), KEYS["right alt"])
	if k.keycode != want[0] and k.physical_keycode != want[0]:
		return false
	return want[1] == KEY_LOCATION_UNSPECIFIED or k.location == want[1]


## The push-to-talk key went down or up. True when it was the key (and the screen should do nothing else with it).
func key(k: InputEventKey) -> bool:
	if not is_key(k) or not bool(info.get("enabled", false)):
		return false
	if k.pressed and not k.echo and state == "idle":
		if mic.start():
			state = "listening"
		else:
			_say(mic.error, "caution")
	elif not k.pressed and state == "listening":
		var wav := mic.stop()
		if wav.is_empty():
			state = "idle"
			if mic.error != "":
				_say(mic.error, "caution")
		else:
			send(wav, "order")
	return true


## Send a recording to be heard (the mic's, or the pressure test's from a file).
func send(wav: PackedByteArray, kind: String, label: String = "") -> void:
	state = "hearing"
	_sent_at = Time.get_ticks_msec() / 1000.0
	_label = label
	link.request("voice.hear", {"audio": Marshalls.raw_to_base64(wav), "kind": kind}, func(_r: Variant, e: Variant) -> void:
		if e is Dictionary and not (e as Dictionary).is_empty():
			state = "idle"
			_say("Voice: " + str((e as Dictionary).get("message", "the game couldn't take the recording")), "caution"))


## A WAV file sent as if the mic had heard it: anything but 16 kHz mono goes through the mic's own conversion.
func send_file(path: String) -> void:
	var data := FileAccess.get_file_as_bytes(path)
	var d := Wav.decode(data)
	if d.is_empty():
		_say("Voice: %s is not a WAV" % path, "caution")
		return
	var frames: PackedVector2Array = d["frames"]
	send(Wav.encode(Wav.to_mono(frames, float(d["rate"]))), "order", path.get_file())


## Stop the officer's voice and let go of it (on quitting).
func silence() -> void:
	if _player != null:
		_player.stop()
		_player.stream = null


func set_muted(m: bool) -> void:
	muted = m
	if m:
		_player.stop()
	link.request("speech.mute", {"muted": m})


func _process(_delta: float) -> void:
	if state == "testing" and Time.get_ticks_msec() / 1000.0 >= _test_until:
		var wav := mic.stop()
		if wav.is_empty():
			state = "idle"
			_say("Nothing heard: speak while the test runs.", "dim")
		else:
			send(wav, "test")
	pill.state = state
	pill.level = mic.level


func _on_notice(method: String, p: Dictionary) -> void:
	match method:
		"voice.heard":
			_heard(str(p.get("kind", "")), str(p.get("text", "")), float(p.get("seconds", 0.0)))
		"voice.say":
			if muted:
				return
			var stream := AudioStreamWAV.load_from_buffer(Marshalls.base64_to_raw(str(p.get("audio", ""))))
			if stream != null:
				_player.stream = stream
				_player.volume_db = linear_to_db(maxf(0.001, float(p.get("volume", 0.8))))
				_player.play()
				played += 1
		"voice.hush":
			_player.stop()
		"voice.note":
			_say(str(p.get("text", "")), str(p.get("tone", "dim")))
		"voice.page":
			if open_page.is_valid():
				open_page.call("voices")
		"voice.ready":
			info = p
			pill.key = str(info.get("key", "right alt"))
		"voice.listen":
			if state == "idle" and mic.start():
				state = "testing"
				_test_until = Time.get_ticks_msec() / 1000.0 + float(p.get("seconds", 3.0))
			elif state == "idle":
				_say(mic.error, "caution")


func _heard(kind: String, text: String, seconds: float) -> void:
	state = "idle"
	var entry := {"file": _label, "kind": kind, "text": text, "engine_s": seconds,
		"round_trip_s": snappedf(Time.get_ticks_msec() / 1000.0 - _sent_at, 0.01)}
	_label = ""
	if kind == "error":
		_say("Voice: " + text, "caution")
	elif kind == "test":
		_say('Heard "%s" in %.1f s.' % [text, seconds] if text != "" else "Nothing was heard. Speak up, or try another engine.", "dim")
	elif text == "":
		_say("Didn't hear an order.", "dim")
	else:
		_spoken(text, entry)
		return
	heard.append(entry)


## Words heard from the captain: run them as typed, unless nothing could make sense of them.
func _spoken(text: String, entry: Dictionary) -> void:
	link.request("orders.understood", {"line": text}, func(err: Variant, _e: Variant) -> void:
		entry["understood"] = err == null
		entry["problem"] = err
		heard.append(entry)
		if err != null:
			order_line.field.grab_focus()           # never guessed at: it waits to be fixed
			order_line.field.text = text
			order_line.field.caret_column = text.length()
			order_line._changed(text)
			_say('Heard "%s": %s Fix it and press Enter.' % [text, str(err)], "caution")
			return
		log_panel.add_line({"text": '  heard: "%s"' % text, "tone": "dim", "channel": "bridge"})
		var said := {"text": text}
		var sid: Variant = order_line.pointing.call()
		if sid != null:
			said["pointing"] = sid           # "fire at him" while the mouse rests on a ship (voice.py does the same)
		link.request("orders.say", said))


func _say(text: String, tone: String) -> void:
	if text != "":
		log_panel.add_line({"text": text, "tone": tone, "channel": "bridge"})
