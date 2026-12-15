extends SceneTree
## Plays one battle through the game in lockstep and writes every picture this screen rebuilt, one JSON line per
## step, so src/begin/tools/godot_check.py can hold it against what Python rebuilds from the same battle.
##
##   godot --headless --path godot -s res://tools/feed_dump.gd -- --quick=7 --seconds=30 --out=/tmp/x.jsonl
##
## Each line: {"tick": t, "decode_us": the longest this screen took to rebuild a picture during the step,
## "step_us": the whole round trip of the step, "picture": {...}}.

const STEP := 0.1                 # seconds of battle per step: one tick at normal speed

var link: GameLink
var args: Dictionary = {}
var out: FileAccess
var left := 0
var stage := "starting"
var decode_us := 0


func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	out = FileAccess.open(args.get("out", "user://feed.jsonl"), FileAccess.WRITE)
	left = int(round(float(args.get("seconds", "30")) / STEP))
	link = GameLink.new()
	root.add_child(link)
	link.hello.connect(_on_hello)
	link.picture_changed.connect(func(_p: Dictionary) -> void: decode_us = maxi(decode_us, link.decode_usec))
	link.closed.connect(func(why: String) -> void:
		if stage != "done":
			printerr("feed_dump: the link closed: " + why)
			quit(2))
	var battle := PackedStringArray(["--quick", args.get("quick", "1")])
	if args.has("preset"):
		battle = PackedStringArray(["--preset", args["preset"]])
	if not link.start(args.get("python", Launcher.python()), battle, true):
		quit(2)


func _on_hello(_params: Dictionary) -> void:
	stage = "opening"
	link.request("clock.set", {"paused": false})
	link.request("orders.say", {"text": "number one, you have the conn"}, func(_r: Variant, _e: Dictionary) -> void:
		stage = "stepping"
		_next())


func _next() -> void:
	if left <= 0:
		stage = "done"
		out.close()
		link.stop()
		quit(0)
		return
	left -= 1
	var before := Time.get_ticks_usec()
	decode_us = 0
	link.step(STEP, func(_r: Variant, e: Dictionary) -> void:
		if not e.is_empty():
			printerr("feed_dump: clock.step failed: %s" % e)
			quit(2)
			return
		out.store_line(JSON.stringify({"tick": link.picture.get("tick"), "decode_us": decode_us,
			"step_us": Time.get_ticks_usec() - before,
			"picture": link.picture}, "", false, true))
		_next())
