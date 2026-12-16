class_name Transits
extends RefCounted
## Ships and people arriving (ui/effects.py Streak and Shimmer): a ship dropping out of warp as a long streak
## of light that shrinks into her with a flash where she arrives, and a transporter at work at both ends, columns
## of glittering light with a line of glints crossing between. All of it is light, drawn on the added layer.

const STREAK_IN := 0.45            # share of the warp-in spent on the streak shrinking into the ship
const STREAK_LIFE := 1.0
const SHIMMER_FIGURES := 5         # columns: the people going across, as the eye reads them
const SHIMMER_GLITTER := 14        # glittering points in each column
const SHIMMER := {
	"federation": [Color8(120, 160, 255), Color8(225, 238, 255)],
	"klingon": [Color8(255, 110, 60), Color8(255, 214, 170)],
	"romulan": [Color8(90, 220, 150), Color8(210, 255, 225)],
}


## A warp streak at `age` seconds: from p0 (where it began) into p1 (where she is).
static func streak(ci: CanvasItem, p0: Vector2, p1: Vector2, col: Color, age: float) -> void:
	var t := age / STREAK_LIFE
	var k := 1.0 - pow(1.0 - minf(1.0, t / STREAK_IN), 3.0)
	var tail := p0.lerp(p1, k)
	var fade := 1.0 if t < STREAK_IN else maxf(0.0, 1.0 - (t - STREAK_IN) / (1.0 - STREAK_IN))
	if p1.distance_to(tail) > 2.0:
		for spec: Array in [[15.0, 40.0], [7.0, 90.0]]:
			ci.draw_line(tail, p1, Look.wash(col, float(spec[1]) * fade / 255.0), float(spec[0]))
		ci.draw_line(tail, p1, col.lerp(Color.WHITE, 0.7), 2.0)
	var flash := maxf(0.0, 1.0 - absf(t - STREAK_IN) / 0.25)
	if flash > 0.0:
		ci.draw_circle(p1, 4.0 + 12.0 * flash, Look.wash(Color.WHITE, 200.0 * flash / 255.0))
		ci.draw_arc(p1, 10.0 + 30.0 * flash, 0.0, TAU, 32, Look.wash(col, 90.0 * flash / 255.0), 2.0)


## How bright one end of a transport is now, 0..1 (Shimmer.envelope).
static func envelope(age: float, life: float, appearing: bool) -> float:
	if age < 0.0:
		return 0.0
	var t := age / life
	if appearing:
		var rise := minf(1.0, t / 0.4)
		return rise * rise * (3.0 - 2.0 * rise) * (1.0 if t < 0.7 else maxf(0.0, (1.0 - t) / 0.3))
	return minf(1.0, t / 0.12) * pow(maxf(0.0, 1.0 - t), 1.3)


## One end of a transport: soft columns and glitter that twinkles in and out. `px` is the ship's length on screen.
static func shimmer(ci: CanvasItem, at: Vector2, px: float, age: float, life: float, appearing: bool, glow: Color,
		glitter: Color, seed: int, clock: float, soft: Texture2D) -> void:
	var env := envelope(age, life, appearing)
	if env <= 0.02:
		return
	var tall := clampf(px * 0.6, 12.0, 46.0)
	var spread := clampf(px * 0.45, 9.0, 52.0)
	var t := maxf(0.0, age / life)
	var gather := 1.0 + (1.6 * pow(maxf(0.0, 1.0 - t / 0.45), 2.0) if appearing else 1.2 * t * t)
	var rnd := RandomNumberGenerator.new()
	rnd.seed = seed
	for f in SHIMMER_FIGURES:
		var cx := at.x + (f - (SHIMMER_FIGURES - 1) / 2.0) * spread / (SHIMMER_FIGURES - 1) * 2.0 + rnd.randf_range(-1.5, 1.5)
		var cy := at.y + rnd.randf_range(-spread * 0.35, spread * 0.35)
		var top := cy - tall / 2.0
		for j in 8:                                   # tapered: brightest at the middle, fading top and foot
			var v0 := j / 8.0
			var v1 := (j + 1) / 8.0
			var taper := pow(sin(PI * (v0 + v1) / 2.0), 1.5)
			for spec: Array in [[9.0, 0.09], [5.0, 0.2], [3.0, 0.4], [1.0, 0.8]]:
				var kk := float(spec[1]) * env * taper
				if kk > 0.015:
					ci.draw_line(Vector2(cx, top + tall * v0), Vector2(cx, top + tall * v1),
						Color(glow.r * kk, glow.g * kk, glow.b * kk), float(spec[0]))
		for g in SHIMMER_GLITTER:
			var phase := rnd.randf_range(0.0, TAU)
			var rate := rnd.randf_range(9.0, 16.0)
			var drift := rnd.randf()
			var tw := pow(maxf(0.0, sin(clock * rate + phase)), 3.0)
			if tw < 0.05:
				continue
			var k := env * tw
			var fy := fposmod(drift + clock * 0.35 * (1.0 if g % 2 else -1.0), 1.0)
			var fx := sin(phase + clock * 4.0 + fy * 5.0) * (2.0 + tall * 0.06) * gather
			var p := Vector2(cx + fx, top + fy * tall)
			ci.draw_circle(p, 2.0 if k > 0.6 and tall > 20.0 else 1.0, Color(glitter.r * k, glitter.g * k, glitter.b * k))
			if k > 0.35:
				var r := 3.0 + tall * 0.08
				ci.draw_texture_rect(soft, Rect2(p - Vector2(r, r), Vector2(r, r) * 2.0), false, Color(glitter, (k - 0.35) * 1.3))
