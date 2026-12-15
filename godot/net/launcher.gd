class_name Launcher
extends RefCounted
## Finding and starting the game's Python side, and making sure it ends.
##
## During development the game runs from the checkout's own virtual environment (.venv beside godot/). The
## screen itself runs with HOME pointed inside the project folder (see run.sh), because Godot keeps its logs and
## caches under HOME; the game is given the real one back, as BEGIN_REAL_HOME, so nothing about Python changes.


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


## Start `python args` with `env` added to its environment; returns its process id, or -1.
static func spawn(python_path: String, args: PackedStringArray, env: Dictionary) -> int:
	var full := env.duplicate()
	var real_home := OS.get_environment("BEGIN_REAL_HOME")
	if real_home != "":
		full["HOME"] = real_home
	if OS.get_name() == "Windows":
		for key: String in full:
			OS.set_environment(key, str(full[key]))
		return OS.create_process(python_path, args)
	# On macOS and Linux, `env` sets the child's environment without touching the screen's own (HOME above all).
	var cmd := PackedStringArray()
	for key: String in full:
		cmd.append("%s=%s" % [key, full[key]])
	cmd.append(python_path)
	cmd.append_array(args)
	return OS.create_process("/usr/bin/env", cmd)


## Wait up to `seconds` for the process to end by itself, then stop it.
static func reap(pid: int, seconds: float) -> void:
	var until := Time.get_ticks_msec() + int(seconds * 1000.0)
	while OS.is_process_running(pid) and Time.get_ticks_msec() < until:
		OS.delay_msec(50)
	if OS.is_process_running(pid):
		OS.kill(pid)
