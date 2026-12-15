extends Control
## Step 2's screen: proves the link works, by listing what the picture holds. The battle screen replaces it in
## step 3.

var link: GameLink
var motion := Motion.new()
var label := Label.new()


func _ready() -> void:
	label.position = Vector2(24, 24)
	add_child(label)
	link = GameLink.new()
	add_child(link)
	link.picture_changed.connect(func(p: Dictionary) -> void: motion.record(p, Time.get_ticks_msec() / 1000.0))
	link.hello.connect(func(_h: Dictionary) -> void: link.request("clock.set", {"paused": false}))
	link.closed.connect(func(why: String) -> void:
		label.text = "The game has ended: " + why
		print("link closed: " + why))
	link.hello.connect(func(_h: Dictionary) -> void: print("link connected"), CONNECT_ONE_SHOT)
	link.start(Launcher.python(), PackedStringArray(["--preset", "fleet-action"]))


func _process(_delta: float) -> void:
	if link.picture.is_empty():
		if link.state != "closed":
			label.text = "Waiting for the game..."
		return
	var now := Time.get_ticks_msec() / 1000.0
	var lines := PackedStringArray(["tick %d" % int(link.picture["tick"])])
	var own: Dictionary = link.picture.get("own", {})
	for id: String in own:
		var at: Variant = motion.at("own:" + id, now)
		if at != null:
			lines.append("%s  %.0f, %.0f  course %03d" % [own[id]["name"], at.x, at.y, int(at.z)])
	label.text = "\n".join(lines)
