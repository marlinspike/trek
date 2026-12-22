class_name Launch
extends RefCounted
## What the title screen (scenes/title.gd) asks the battle screen to start: the battle screen reads these as if
## they were on its command line ({"quick": seed} or {"patrol": seed}), then clears them.

static var battle: Dictionary = {}


## The keys on a command line that mean a battle is to start at once, without the title screen: a film, a soak, a
## parity run or a scripted test.
const STRAIGHT_IN := ["quick", "preset", "patrol", "script", "lockstep", "again", "minutes"]


## The screen's own arguments (after "--"): --key=value, or --key for "1".
static func args() -> Dictionary:
	var out := {}
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		out[kv[0]] = kv[1] if kv.size() > 1 else "1"
	return out


## The sound settings the battle screen last heard from the game, kept for the title screen, which plays before
## the game is running (in the screen's own folder: user://, inside the game's config folder).
const SOUND_FILE := "user://sound.json"


static func remember_sound(settings: Dictionary) -> void:
	var f := FileAccess.open(SOUND_FILE, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(settings))


static func sound_settings() -> Dictionary:
	if not FileAccess.file_exists(SOUND_FILE):
		return {}
	var v: Variant = JSON.parse_string(FileAccess.get_file_as_string(SOUND_FILE))
	return v if v is Dictionary else {}
