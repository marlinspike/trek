extends GdUnitTestSuite
## The launcher starts the game the screen was opened by (src/begin/remote/screen_app.py), with the home folders
## the game had before the screen moved its own.

const NAMES := ["BEGIN_SERVER", "BEGIN_REAL_HOME", "BEGIN_REAL_APPDATA", "BEGIN_REAL_UNSET"]
var _saved: Dictionary = {}


func before_test() -> void:
	for n: String in NAMES:
		_saved[n] = OS.get_environment(n)
		OS.unset_environment(n)


func after_test() -> void:
	for n: String in NAMES:
		if _saved[n] == "":
			OS.unset_environment(n)
		else:
			OS.set_environment(n, _saved[n])


func test_from_the_checkout_the_game_is_python_m_begin() -> void:
	assert_array(Launcher.game_command("/py")).contains_exactly(["/py", "-m", "begin"])
	assert_str(Launcher.game_command()[1]).is_equal("-m")


func test_opened_by_the_downloadable_game_the_screen_starts_that_program() -> void:
	OS.set_environment("BEGIN_SERVER", "/apps/Begin Godot/begin")
	assert_array(Launcher.game_command()).contains_exactly(["/apps/Begin Godot/begin"])
	# a Python named on the screen's command line still wins
	assert_array(Launcher.game_command("/py")).contains_exactly(["/py", "-m", "begin"])


func test_the_game_gets_the_real_home_folders_back() -> void:
	OS.set_environment("BEGIN_REAL_HOME", "/Users/someone")
	OS.set_environment("BEGIN_REAL_APPDATA", "C:/roaming")
	OS.set_environment("BEGIN_REAL_UNSET", "XDG_DATA_HOME,XDG_CACHE_HOME,PATH")
	var env := Launcher.game_env({"BEGIN_TOKEN": "t"})
	assert_str(env["HOME"]).is_equal("/Users/someone")
	assert_str(env["APPDATA"]).is_equal("C:/roaming")
	assert_str(env["BEGIN_TOKEN"]).is_equal("t")
	assert_bool(env.has("LOCALAPPDATA")).is_false()
	# only the home folders are ever unset, whatever the list says
	assert_array(Launcher.unset_names()).contains_exactly(["XDG_DATA_HOME", "XDG_CACHE_HOME"])
