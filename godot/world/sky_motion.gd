class_name SkyMotion
extends RefCounted
## Where the sky stands as seen from our own ship. The stars never slide as the map pans or follows a ship: they
## turn as we turn, drift back past us with the square of our warp (still at low warp), stretch into streaks from
## warp 5, and after a run of JUMP cycles at streaking speed we are somewhere else, so a new sky fades in under
## the streaks. Pygame's sky (ui/starfield.py SkyMotion) moves by the same numbers; shaders/nebula.gdshader draws it.

const DRIFT := 0.0006     # screen heights a cycle at warp 1 for the nearest stars (× warp²)
const STREAK := 0.035     # the nearest stars' tails at warp 9, screen heights
const EASE := 1.5         # how quickly the sky takes up a change of warp, per cycle
const TURN := 4.0         # how closely it follows our course through a turn, per cycle
const JUMP := 4.0         # cycles of streaking before we are somewhere else
const FADE := 2.0         # cycles the new sky takes to fade in

var warp := 0.0           # our warp as the sky shows it: eased, so a change of speed builds and fades
var turn := 0.0           # our course as the sky shows it, radians
var travel := 0.0         # screen heights the nearest stars have gone back past us
var now := 0.0            # which sky we are in; `next` fades in over it after a warp run
var next := 0.0
var fade := 0.0
var _run := 0.0
var _set := false


func streak() -> float:
	return STREAK * smoothstep(5.0, 9.0, warp)


## Our warp and course (degrees) and the game cycles since the last call (nil while paused).
func update(our_warp: float, course: float, cycles: float) -> void:
	var aim := deg_to_rad(course)
	if not _set:
		turn = aim
		_set = true
	if cycles <= 0.0:
		return
	warp = lerpf(warp, absf(our_warp), 1.0 - exp(-cycles * EASE))
	turn += wrapf(aim - turn, -PI, PI) * (1.0 - exp(-cycles * TURN))
	travel += DRIFT * warp * warp * cycles
	_run = _run + cycles if smoothstep(5.0, 9.0, warp) > 0.6 else 0.0
	if _run >= JUMP and fade <= 0.0:
		next = now + 1.0
		fade = 0.0001
		_run = -1e9                     # one new sky a run: the next comes after slowing and going again
	if fade > 0.0:
		fade += cycles / FADE
		if fade >= 1.0:
			now = next
			fade = 0.0


func apply(bm: ShaderMaterial) -> void:
	bm.set_shader_parameter("turn", turn)
	bm.set_shader_parameter("travel", travel)
	bm.set_shader_parameter("streak", streak())
	bm.set_shader_parameter("sky_a", now)
	bm.set_shader_parameter("sky_b", next)
	bm.set_shader_parameter("fade", fade)
