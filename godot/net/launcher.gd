class_name Launcher
extends RefCounted
## Finding and starting the game's Python side, and making sure it ends.
##
## During development the game runs from the checkout's own virtual environment (.venv beside godot/). In the
## downloadable build the game program itself opens this screen (`begin --screen`) and names itself in
## BEGIN_SERVER, so the screen starts that same program as its game server.
##
## The screen runs with its home folder pointed inside the game's own folder (run.sh, or the game's
## begin/remote/screen_app.py), because Godot keeps its logs and caches under HOME (APPDATA on Windows, the XDG
## folders on Linux). The game is given the real ones back, from BEGIN_REAL_<NAME>, and those that weren't set at
## all are unset again (BEGIN_REAL_UNSET), so nothing about Python changes.

## The variables that say where a program keeps its files, handed back to the game as they were.
const KEPT := ["HOME", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"]


## The checkout this Godot project sits in.
static func project_root() -> String:
	return ProjectSettings.globalize_path("res://").path_join("..").simplify_path()


## The Python to run the game with: BEGIN_PYTHON if set, else the checkout's .venv, else python3 on the PATH.
static func python() -> String:
	var chosen := OS.get_environment("BEGIN_PYTHON")
	if chosen != "":
		return chosen
	var venv := project_root().path_join(".venv")
	var candidate := venv.path_join("Scripts/python.exe") if OS.get_name() == "Windows" else venv.path_join("bin/python")
	if FileAccess.file_exists(candidate):
		return candidate
	return "python" if OS.get_name() == "Windows" else "python3"


## How to start the game: `python -m begin` with the Python given (or found), or, when the screen was opened by
## the downloadable game, that game program (BEGIN_SERVER). The program first, then its arguments.
static func game_command(python_path: String = "") -> PackedStringArray:
	var server := OS.get_environment("BEGIN_SERVER")
	if python_path == "" and server != "":
		return PackedStringArray([server])
	return PackedStringArray([python_path if python_path != "" else python(), "-m", "begin"])


## The game's environment: `env`, with the home folders as they were before the screen moved its own.
static func game_env(env: Dictionary) -> Dictionary:
	var full := env.duplicate()
	for name: String in KEPT:
		var real := OS.get_environment("BEGIN_REAL_" + name)
		if real != "":
			full[name] = real
	return full


## The variables the game must not have at all (they were unset before the screen set its own).
static func unset_names() -> PackedStringArray:
	var names := PackedStringArray()
	for name in OS.get_environment("BEGIN_REAL_UNSET").split(",", false):
		if name in KEPT:
			names.append(name)
	return names


## Start `program args` with `env` added to its environment; returns its process id, or -1.
static func spawn(program: String, args: PackedStringArray, env: Dictionary) -> int:
	var full := game_env(env)
	if OS.get_name() == "Windows":
		for key: String in full:
			OS.set_environment(key, str(full[key]))
		for name in unset_names():
			OS.unset_environment(name)
		return OS.create_process(program, args)
	# On macOS and Linux, `env` sets the child's environment without touching the screen's own (HOME above all).
	var cmd := PackedStringArray()
	for name in unset_names():
		cmd.append_array(["-u", name])
	for key: String in full:
		cmd.append("%s=%s" % [key, full[key]])
	cmd.append(program)
	cmd.append_array(args)
	return OS.create_process("/usr/bin/env", cmd)


## Wait up to `seconds` for the process to end by itself, then stop it.
static func reap(pid: int, seconds: float) -> void:
	var until := Time.get_ticks_msec() + int(seconds * 1000.0)
	while OS.is_process_running(pid) and Time.get_ticks_msec() < until:
		OS.delay_msec(50)
	if OS.is_process_running(pid):
		OS.kill(pid)
