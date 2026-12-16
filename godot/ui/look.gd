class_name Look
extends RefCounted
## The game's look, as the Pygame screen has it (ui/theme.py): its colours, the tones of the bridge log, and the
## fonts, read from the game's own assets folder so both screens use the very same files.

const BG := Color8(9, 16, 31)
const BG_PANEL := Color8(13, 22, 41)
const BG_PANEL_HI := Color8(19, 31, 56)
const BG_INPUT := Color8(7, 12, 24)
const GRID := Color8(22, 36, 62)
const GRID_MAJOR := Color8(30, 49, 82)
const BORDER := Color8(38, 58, 92)
const BORDER_HI := Color8(66, 98, 146)
const TEXT := Color8(206, 219, 236)
const TEXT_DIM := Color8(124, 142, 170)
const TEXT_FAINT := Color8(104, 122, 154)
const FRIEND := Color8(79, 209, 232)
const ALLY := Color8(128, 196, 255)
const HOSTILE := Color8(201, 86, 79)
const UNKNOWN := Color8(190, 170, 120)
const CAUTION := Color8(232, 170, 64)
const ALERT := Color8(236, 98, 82)
const GOOD := Color8(64, 196, 168)
const CREW := Color8(178, 160, 230)
const HAIL := Color8(238, 196, 120)
const PHASER := Color8(255, 170, 90)
const PHASER_FRIEND := Color8(130, 230, 255)
const TORPEDO := Color8(255, 120, 80)
const TORPEDO_FRIEND := Color8(120, 210, 255)
const PLASMA := Color8(140, 255, 120)
const HIVE := Color8(110, 236, 130)
const EXHAUST := Color8(236, 128, 212)
const PROBE := Color8(230, 200, 120)
const BLAST := Color8(255, 200, 140)
const SHIELD := Color8(96, 170, 255)
const REPAIR := Color8(120, 220, 255)   # systems the repair crews are working on
const FRIEND_DIM := Color8(44, 120, 140)
const DEAD := Color8(70, 74, 86)       # a destroyed system
const BAR_BG := Color8(24, 36, 60)

## The side panels' tones (console/hud_words.py), as ui/hud.TONES maps them.
const PANEL_TONES := {
	"good": GOOD, "caution": CAUTION, "alert": ALERT, "dim": TEXT_DIM, "text": TEXT, "repair": REPAIR,
	"repair-dim": Color8(84, 154, 178),
}

## The session's tones (session/news.py) in screen colours, as ui/battle/common.py maps them.
const TONES := {
	"text": TEXT, "dim": TEXT_DIM, "good": GOOD, "caution": CAUTION, "alert": ALERT, "crew": CREW,
	"friend": FRIEND, "hail": HAIL, "readback": Color8(148, 150, 197),
}

const _FONT_FILES := {
	"ui": "Inter-Regular.ttf", "ui-medium": "Inter-Medium.ttf", "ui-semibold": "Inter-SemiBold.ttf",
	"mono": "JetBrainsMono-Regular.ttf", "mono-medium": "JetBrainsMono-Medium.ttf",
	"display": "Exo2-Medium.ttf", "display-semibold": "Exo2-SemiBold.ttf",
}
static var _fonts: Dictionary = {}


## The colour of a log tone; unknown tones read as plain text.
static func tone(name: String) -> Color:
	return TONES.get(name, TEXT)


## The game's assets folder: src/begin/assets in the checkout, or the one the downloadable game names
## (BEGIN_ASSETS), which carries the same files inside itself.
static func assets_dir() -> String:
	var named := OS.get_environment("BEGIN_ASSETS")
	if named != "":
		return named
	return Launcher.project_root().path_join("src/begin/assets")


## One of the game's fonts by family ("ui", "mono", "display", with "-medium" or "-semibold"); a system font
## if the file is missing.
static func font(family: String) -> Font:
	if _fonts.has(family):
		return _fonts[family]
	var f: Font
	var path := assets_dir().path_join("fonts").path_join(_FONT_FILES.get(family, _FONT_FILES["ui"]))
	if FileAccess.file_exists(path):
		var ff := FontFile.new()
		if ff.load_dynamic_font(path) == OK:
			ff.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
			ff.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_AUTO
			f = ff
	if f == null:
		f = SystemFont.new()
	_fonts[family] = f
	return f


## `c` darkened to `f` of its brightness, as theme.dim does.
## The colour of a note under a contact's name (core/map_words.py tones, as ui/tactical.note_color).
static func note_tone(tone: String) -> Color:
	match tone:
		"solution": return EXHAUST.lerp(Color.WHITE, 0.45)
		"exhaust": return EXHAUST
		"hive": return HIVE
		"hive-dim": return dim(HIVE, 0.85)
		"faint": return TEXT_FAINT
		"nebula": return Color8(200, 186, 226)   # our ship in a nebula (tactical.NEBULA_NOTE)
		"lost": return Color8(186, 176, 200)     # how long since we lost her (tactical.LOST_NOTE)
		"crew": return CREW
		"alert": return dim(ALERT, 0.9)
		"caution": return dim(CAUTION, 0.9)
	return TEXT


## Teal to amber to red as a system degrades; grey when destroyed (theme.health_color).
static func health(h: float, destroyed := false) -> Color:
	if destroyed:
		return DEAD
	if h >= 0.999:
		return GOOD
	if h >= 0.5:
		return CAUTION.lerp(GOOD, clampf((h - 0.5) / 0.5, 0.0, 1.0))
	return ALERT.lerp(CAUTION, clampf(h / 0.5, 0.0, 1.0))


static func dim(c: Color, f: float) -> Color:
	return Color(c.r * f, c.g * f, c.b * f, c.a)


## A faint wash of `c` at Pygame's `alpha` (0..1). The map blends in linear light (HDR 2D), where a wash of 18/255
## over the dark map comes out several times brighter than Pygame's: this alpha gives the same look over the dark.
static func wash(c: Color, alpha: float) -> Color:
	return Color(c, pow(clampf(alpha, 0.0, 1.0), 2.2))
