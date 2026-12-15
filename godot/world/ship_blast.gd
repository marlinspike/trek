class_name ShipBlast
## A ship destroyed, in stages, as the Pygame screen draws it (ui/blast.py Blast) [E]: a blinding flash, a fireball
## that swells and reddens, a flattened shockwave racing outward, her hull torn into burning pieces that tumble
## away, secondary bursts, a long spray of embers, and a dull red cloud that lingers.
##
## Sizes are pixels at the zoom she died at; `s` scales them to the zoom now, so the blast stays where she died
## and grows or shrinks with the view (tactical.Wreck).

const LIFE := 4.0
const SHOCK_RUN := 7.5                 # how far the shockwave runs, in ship sizes
const PIECES_LIFE := 2.6
const FIRE_HOT := Color8(255, 246, 220)
const FIRE_MID := Color8(255, 170, 70)
const FIRE_DEEP := Color8(200, 60, 24)
const SHOCK := Color8(190, 225, 255)
const CLOUD := Color8(120, 40, 30)


## A blast `radius` pixels across; with her art (`tex` drawn at `tex_scale`, turned `course` degrees) her hull is
## torn into up to 16 jagged pieces.
static func start(radius: float, seed: int, tex: Texture2D = null, tex_scale := 1.0, course := 0.0) -> Dictionary:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed
	var R := radius
	var b := {"t": 0.0, "R": R, "tilt": rng.randf_range(-0.5, 0.5), "chunks": [], "embers": [], "puffs": [],
		"secondaries": [], "tex": tex}
	if tex != null:
		var img := tex.get_image()
		var size := tex.get_size()
		var n := 4
		var rot := deg_to_rad(course)
		for i in n:
			for j in n:
				var r := Rect2i(i * int(size.x) / n, j * int(size.y) / n, int(size.x) / n + 1, int(size.y) / n + 1)
				r = r.intersection(Rect2i(Vector2i.ZERO, Vector2i(size)))
				if img != null and img.get_region(r).get_used_rect().size.x < 3:
					continue
				var jag := PackedVector2Array()       # torn, not cut: a jagged outline, not the square it came from
				var uv := PackedVector2Array()
				for q in 7:
					var a := q / 7.0 * TAU + rng.randf_range(-0.3, 0.3)
					var pt := Vector2(cos(a) * r.size.x * rng.randf_range(0.35, 0.75), sin(a) * r.size.y * rng.randf_range(0.35, 0.75))
					jag.append(pt * tex_scale)
					uv.append((Vector2(r.get_center()) + pt) / size)
				var o := (Vector2(r.get_center()) - size / 2.0).rotated(rot) * tex_scale
				var d := maxf(o.length(), 1.0)
				var sp := rng.randf_range(0.35, 1.1) * R
				(b["chunks"] as Array).append({"jag": jag, "uv": uv, "x": o.x, "y": o.y,
					"vx": o.x / d * sp + rng.randf_range(-0.2, 0.2) * R, "vy": o.y / d * sp + rng.randf_range(-0.2, 0.2) * R,
					"angle": rot, "spin": deg_to_rad(rng.randf_range(-200.0, 200.0)), "w": r.size.x * tex_scale})
	for i in 90:
		var a := rng.randf() * TAU
		var sp := rng.randf_range(0.3, 3.2) * R
		(b["embers"] as Array).append([0.0, 0.0, cos(a) * sp, sin(a) * sp, rng.randf_range(1.2, 3.4), rng.randf()])
	for i in 7:
		var a := rng.randf() * TAU
		var d := rng.randf_range(0.0, 0.55) * R
		(b["puffs"] as Array).append([cos(a) * d, sin(a) * d, rng.randf_range(0.0, 0.25), rng.randf_range(0.7, 1.3)])
	for i in 5:
		var a := rng.randf() * TAU
		var d := rng.randf_range(0.4, 1.4) * R
		(b["secondaries"] as Array).append([cos(a) * d, sin(a) * d, rng.randf_range(0.25, 1.1)])
	return b


static func update(b: Dictionary, dt: float) -> void:
	b["t"] = float(b["t"]) + dt
	var drag := exp(-0.9 * dt)
	for c: Dictionary in b["chunks"]:
		c["x"] = float(c["x"]) + float(c["vx"]) * dt
		c["y"] = float(c["y"]) + float(c["vy"]) * dt
		c["vx"] = float(c["vx"]) * drag
		c["vy"] = float(c["vy"]) * drag
		c["angle"] = float(c["angle"]) + float(c["spin"]) * dt
	var edrag := exp(-1.4 * dt)
	for e: Array in b["embers"]:
		e[0] += e[2] * dt
		e[1] += e[3] * dt
		e[2] *= edrag
		e[3] *= edrag


## The tumbling pieces of hull, drawn as they are (before the light is added on).
static func draw_pieces(ci: CanvasItem, b: Dictionary, p: Vector2, s: float) -> void:
	var u := float(b["t"]) / PIECES_LIFE
	var tex: Texture2D = b["tex"]
	if u >= 1.0 or tex == null:
		return
	var tint := Color(1, 1, 1, pow(1.0 - u, 1.2))
	for c: Dictionary in b["chunks"]:
		ci.draw_set_transform(p + Vector2(float(c["x"]), float(c["y"])) * s, float(c["angle"]), Vector2(s, s))
		ci.draw_polygon(c["jag"], PackedColorArray([tint]), c["uv"], tex)
	ci.draw_set_transform_matrix(Transform2D.IDENTITY)


## The light of it, onto an added layer.
static func draw(ci: CanvasItem, b: Dictionary, p: Vector2, s: float, soft: Texture2D) -> void:
	var t := float(b["t"])
	var R := float(b["R"]) * s
	if t < 0.35:                                       # 1. the flash: a white core and a bloom that washes the screen
		var k := 1.0 - t / 0.35
		_light(ci, soft, p, R * 4.5, Color8(255, 240, 225), 0.55 * k)
		_light(ci, soft, p, R * 1.4, Color.WHITE, k)
	for puff: Array in b["puffs"]:                     # 2. the fireball: billows that swell and cool to deep red
		var u := (t - float(puff[2])) / 1.6
		if u >= 0.0 and u < 1.0:
			var col := FIRE_HOT.lerp(FIRE_MID, minf(1.0, u * 2.2)).lerp(FIRE_DEEP, clampf(u * 1.6 - 0.4, 0.0, 1.0))
			var off := Vector2(float(puff[0]), float(puff[1])) * s * (1.0 + u)
			_light(ci, soft, p + off, R * float(puff[3]) * (0.7 + 1.7 * sqrt(u)), col, pow(1.0 - u, 1.3))
	for pair: Array in [[0.0, 1.0], [0.18, 0.45]]:      # 3. the shockwave, and a fainter one behind it
		var u := (t - 0.05 - float(pair[0])) / 1.5
		if u >= 0.0 and u < 1.0:
			var rr := R * (0.6 + SHOCK_RUN * pow(u, 0.7))
			_ring(ci, p, rr, rr * 0.32, SHOCK, float(pair[1]) * pow(1.0 - u, 1.4), 2.0, float(b["tilt"]))
	for sec: Array in b["secondaries"]:                # 4. secondary bursts as the pieces go up
		var u := (t - float(sec[2])) / 0.5
		if u >= 0.0 and u < 1.0:
			_light(ci, soft, p + Vector2(float(sec[0]), float(sec[1])) * s, R * 0.55 * (0.5 + u), FIRE_HOT.lerp(FIRE_MID, u), pow(1.0 - u, 1.5))
	var pu := t / PIECES_LIFE
	if pu < 1.0:                                       # 5. the burning pieces glow hot
		for c: Dictionary in b["chunks"]:
			_light(ci, soft, p + Vector2(float(c["x"]), float(c["y"])) * s, maxf(4.0, float(c["w"]) * 0.6 * s),
				FIRE_MID.lerp(FIRE_DEEP, pu), 0.6 * (1.0 - pu))
	for e: Array in b["embers"]:                       # 6. embers flung far and fading
		var k := 1.0 - t / float(e[4])
		if k > 0.0:
			_light(ci, soft, p + Vector2(float(e[0]), float(e[1])) * s, 2.0 + 3.0 * k, FIRE_HOT.lerp(FIRE_DEEP, 1.0 - k),
				k * (0.7 + 0.3 * sin(t * 25.0 + float(e[5]) * 9.0)))
	if t > 0.3:                                        # and the dull red cloud left behind
		var u := (t - 0.3) / (LIFE - 0.3)
		_light(ci, soft, p, R * (1.6 + 1.2 * u), CLOUD, 0.45 * (1.0 - u))


## The light the blast throws on hulls round it now (effects.lights: its glow).
static func light(b: Dictionary, p: Vector2, s: float) -> Array:
	var u := float(b["t"]) / LIFE
	return [p, 20.0 + float(b["R"]) * s * 3.0, Color8(255, 200, 150), 0.8 * pow(maxf(0.0, 1.0 - u * 2.0), 1.5)]


## A glowing ellipse (a shockwave seen a little edge-on): a soft band with a bright core (blast.ring).
static func _ring(ci: CanvasItem, p: Vector2, rx: float, ry: float, c: Color, k: float, width: float, tilt: float) -> void:
	if k <= 0.01 or rx < 2.0:
		return
	var pts := PackedVector2Array()
	for j in 73:
		var a := j / 72.0 * TAU
		pts.append(p + Vector2(cos(a) * rx, sin(a) * ry).rotated(tilt))
	for pair: Array in [[width * 6.0, 0.18], [width * 3.0, 0.35], [width, 1.0]]:
		ci.draw_polyline(pts, Color(c.r, c.g, c.b, clampf(k * float(pair[1]), 0.0, 1.0)), float(pair[0]), true)


static func _light(ci: CanvasItem, soft: Texture2D, p: Vector2, radius: float, c: Color, k: float) -> void:
	if radius < 1.0 or k <= 0.0:
		return
	ci.draw_texture_rect(soft, Rect2(p - Vector2(radius, radius), Vector2(radius, radius) * 2.0), false,
		Color(c.r, c.g, c.b, clampf(k, 0.0, 1.0)))
