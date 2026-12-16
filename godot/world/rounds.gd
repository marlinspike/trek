class_name Rounds
extends RefCounted
## Torpedoes in flight, each race's rounds drawn their own way (ui/torpedo_art.py): photon, disruptor, plasma,
## pulse and borg. Lines and cores go on the map; the halos are added onto the glow layer. Both blend in linear
## light, so the faint lines are washes (Look.wash) and the halos light as Pygame's add_light does (Beams._lit).

const BASE_PX := 4.0               # a Mark 7's core, pixels, at ordinary zoom
const REF_YIELD := 15.0            # the warhead drawn at BASE_PX
const PULSE_HZ := 6.0


## Pixels across a round's core: by its warhead, never below a floor, a little bigger zoomed right in.
static func size(yield_: float, zoom: float) -> float:
	var heft := clampf(pow(maxf(yield_, 1.0) / REF_YIELD, 0.6), 0.8, 1.6)
	var near := clampf(sqrt(zoom / 0.12), 1.0, 2.2)
	return BASE_PX * heft * near


## One round's lines and core, drawn on `ci`. Gives back its halos as [centre, radius, colour, brightness].
static func draw(ci: CanvasItem, at: Vector2, course: float, col: Color, style: String, px: float, clock: float,
		seed: int, armed: bool) -> Array:
	var bright := 1.0 if armed else 0.6
	var hot := col.lerp(Color.WHITE, 0.6)
	var halos: Array = []
	var fly := Vector2(sin(deg_to_rad(course)), -cos(deg_to_rad(course)))
	match style:
		"plasma":
			var big := px * 1.5
			halos.append([at, big * 3.0, col, 0.45 * bright])
			for j in 3:
				var a := clock * 4.0 + seed + j * TAU / 3.0
				var wob := big * 0.45 * (0.8 + 0.2 * sin(clock * 7.0 + j))
				halos.append([at + Vector2(cos(a), sin(a)) * wob, big * 1.3, col, 0.5 * bright])
			halos.append([at, big * 1.1, hot, 0.9 * bright])
		"disruptor":
			var jag := 0.7 + 0.3 * absf(sin(clock * 37.0 + seed * 1.3))
			halos.append([at, px * 2.8, col, 0.6 * bright * jag])
			halos.append([at, px * 1.3, hot, 0.95 * bright])
			for spec: Array in [[fly, 4.2, 170.0], [Vector2(-fly.y, fly.x), 1.8, 110.0]]:
				var d: Vector2 = spec[0] * px * float(spec[1]) * jag
				ci.draw_line(at - d, at + d, Look.wash(hot, float(spec[2]) * bright / 255.0), 1.0, true)
			ci.draw_circle(at, maxf(1.0, px * 0.4), hot.lerp(Color.WHITE, 0.4 * bright))
		"pulse":
			var on := 0.6 + (0.4 if sin(clock * TAU * 12.0 + seed) > 0.0 else 0.0)
			var tail := px * 4.5
			ci.draw_line(at, at - fly * tail, Look.wash(col, 120.0 * bright * on / 255.0), maxf(2.0, floorf(px * 0.8)), true)
			ci.draw_line(at, at - fly * tail * 0.6, hot, 1.0, true)
			halos.append([at, px * 2.4, col, 0.6 * bright * on])
			halos.append([at, px * 1.2, hot, 0.9 * bright])
		"borg":
			halos.append([at, px * 2.6, col, 0.5 * bright])
			halos.append([at, px * 1.1, hot, 0.95 * bright])
			var j := 0
			for spec: Array in [[0.9, 2.3, 170.0], [-0.6, 1.6, 110.0]]:   # two cages turning against each other
				var a0: float = clock * float(spec[0]) + seed * 0.37 + j * PI / 4.0
				var r: float = px * float(spec[1])
				var pts := PackedVector2Array()
				for q in 5:
					pts.append(at + Vector2(cos(a0 + q * PI / 2.0), sin(a0 + q * PI / 2.0)) * r)
				ci.draw_polyline(pts, Look.wash(col, float(spec[2]) * bright / 255.0), 1.0, true)
				j += 1
			ci.draw_circle(at, maxf(1.0, px * 0.35), hot.lerp(Color.WHITE, 0.3 * bright))
		_:
			var beat := 0.75 + 0.25 * sin(clock * TAU * PULSE_HZ + seed)
			halos.append([at, px * 3.4, col, 0.55 * bright * beat])
			halos.append([at, px * 1.5, hot, 0.95 * bright])
			var spin := clock * 1.6 + seed * 0.7
			for j in 8:                                   # four long rays and four short between them
				var a := spin + j * PI / 4.0
				var reach := px * (3.6 if j % 2 == 0 else 2.0) * (0.85 + 0.15 * beat)
				var alpha := (150.0 if j % 2 == 0 else 90.0) * bright * beat / 255.0
				ci.draw_line(at, at + Vector2(cos(a), sin(a)) * reach, Look.wash(hot, alpha), 1.0, true)
			ci.draw_circle(at, maxf(1.0, px * 0.45), hot.lerp(Color.WHITE, 0.5 * bright))
	return halos
