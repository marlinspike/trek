class_name Moods
extends RefCounted
## The enemy captains' moods on the map (ui/comms_view.py): a flame when enraged, a falling chevron when shaken,
## twin chevrons trailing the flame when one comes headlong, a wave when wavering, a white flag once surrendered, an arrow while they leave. Each mark has its own shape as
## well as its own colour. In a crowded fight the usual moods shrink to a small dot.

const COLOURS := {
	"enraged": Color8(238, 92, 70), "headlong": Color8(255, 112, 64), "shaken": Color8(236, 176, 70), "broken": Color8(236, 150, 90),
	"wavering": Color8(120, 176, 255), "calm": Color8(150, 170, 196), "surrendered": Color8(236, 240, 246),
	"withdrawing": Color8(140, 200, 180), "unknown": Color8(120, 136, 160),
}
const QUIET := ["enraged", "wavering", "calm"]   # a fight's usual moods: in a crowd, only a small dot
const CROWD_MARKS := 3
const MARK_HALO := 15.0
const WAVE_SECONDS := 2.4          # how long a call's wave shows after a channel opens
const WAVE_TRAVEL := 1.5           # seconds the wave takes from the caller to the listener
const WAVE_ARCS := 3               # arcs in the wave: ")))", the old radio sign for a call
const WAVE_SPREAD := 0.7           # half the angle of each arc (radians)
const WAVE_GAP := 8.0              # pixels between the arcs
const WAVE_CLEAR := 26.0           # the wave starts and ends this far from each ship, clear of her art
const WAIT_PULSE := 2.0            # seconds between the rings round a ship we are hailing and waiting on


static func colour(mood: String) -> Color:
	return COLOURS.get(mood, COLOURS["unknown"])


## A small mark for a captain's mood, centred on `at`: its shape alone tells the moods apart.
static func mark(ci: CanvasItem, mood: String, at: Vector2, s: float, t: float) -> void:
	var col := colour(mood)
	var x := at.x
	var y := at.y
	match mood:
		"headlong":
			for k: float in [0.0, 0.55]:
				var ox := x - s * (1.2 + k)
				ci.draw_polyline(PackedVector2Array([Vector2(ox - s * 0.35, y - s * 0.5), Vector2(ox, y),
					Vector2(ox - s * 0.35, y + s * 0.5)]), col, 2.0, true)
			mark(ci, "enraged", Vector2(x + s * 0.2, y), s * 0.85, t * 1.6)
		"enraged":
			var flick := 1.0 + 0.12 * sin(t * 9.0)
			ci.draw_colored_polygon(PackedVector2Array([Vector2(x, y - s * 1.3 * flick), Vector2(x + s * 0.8, y + s * 0.2),
				Vector2(x + s * 0.45, y + s), Vector2(x - s * 0.45, y + s), Vector2(x - s * 0.8, y + s * 0.2)]), col)
			ci.draw_colored_polygon(PackedVector2Array([Vector2(x, y - s * 0.3), Vector2(x + s * 0.35, y + s * 0.6),
				Vector2(x - s * 0.35, y + s * 0.6)]), Color8(255, 214, 140))
		"shaken", "broken":
			for k: float in ([0.0, 0.7] if mood == "broken" else [0.0]):
				var oy := y + k * s
				ci.draw_polyline(PackedVector2Array([Vector2(x - s, oy - s * 0.5), Vector2(x, oy + s * 0.4),
					Vector2(x + s, oy - s * 0.5)]), col, 3.0, true)
		"wavering":
			var pts := PackedVector2Array()
			for i in 9:
				pts.append(Vector2(x - s + i * s / 4.0, y + sin(i * 1.3 + t * 3.0) * s * 0.45))
			ci.draw_polyline(pts, col, 2.0, true)
		"surrendered":
			ci.draw_line(Vector2(x - s * 0.7, y - s * 1.2), Vector2(x - s * 0.7, y + s * 1.1), Color8(200, 206, 216), 2.0)
			var wave := sin(t * 4.0) * s * 0.15
			ci.draw_colored_polygon(PackedVector2Array([Vector2(x - s * 0.6, y - s * 1.2), Vector2(x + s, y - s * 0.95 + wave),
				Vector2(x + s * 0.9, y - s * 0.2 + wave), Vector2(x - s * 0.6, y - s * 0.35)]), col)
		"withdrawing":
			ci.draw_line(Vector2(x - s, y), Vector2(x + s * 0.6, y), col, 2.0)
			ci.draw_colored_polygon(PackedVector2Array([Vector2(x + s, y), Vector2(x + s * 0.3, y - s * 0.6),
				Vector2(x + s * 0.3, y + s * 0.6)]), col)
		_:
			ci.draw_arc(at, s * 0.7, 0.0, TAU, 24, col, 2.0, true)


## Every mark this frame: [screen point, mood, full], placed up and left of the ship (comms_view.mood_marks).
static func marks(picture: Dictionary, view: View, motion: Motion, now: float, target: int) -> Array:
	var found: Array = []
	var side := int(picture.get("side", 0))
	var heard := {}
	var comms: Variant = picture.get("session", {}).get("comms")
	var focus := -1
	if comms is Dictionary:
		focus = int(comms["focus"]) if comms.get("focus") != null else -1
		for ch: Dictionary in comms.get("channels", []):
			var c: Dictionary = ch.get("channel", {})
			heard[int(c.get("ship_id", -1))] = str(c.get("mood", ""))
	var contacts: Dictionary = picture.get("contacts", {})
	for id: String in contacts:
		var c: Dictionary = contacts[id]
		var v: Dictionary = c.get("view", {})
		if not bool(v.get("visible", false)) or v.get("side") != null and int(v["side"]) == side:
			continue
		var mood := str(c.get("demeanour", "")) if c.get("demeanour") != null else ""
		if mood == "":
			mood = str(heard.get(int(id), ""))
		if mood in ["", "captured", "destroyed", "gone", "adrift", "unknown"]:
			continue
		var at: Variant = motion.at("contact:" + id, now)
		if at == null:
			continue
		var p := view.to_screen((at as Vector3).x, (at as Vector3).y)
		if not view.rect.has_point(p):
			continue
		var r := 18.0 + maxf(0.0, 40.0 * view.zoom * 2.0)
		found.append([p - Vector2(r + 12.0, r + 6.0), mood, int(id)])
	var crowd := found.size() > CROWD_MARKS
	var out: Array = []
	for f: Array in found:
		out.append([f[0], f[1], not crowd or not (f[1] in QUIET) or int(f[2]) in [target, focus]])
	return out


## The room each mark takes, so ships' names keep off them.
static func rects(marks_: Array) -> Array:
	var out: Array = []
	for m: Array in marks_:
		var p: Vector2 = m[0]
		out.append(Rect2(p - Vector2(MARK_HALO, MARK_HALO), Vector2(2, 2) * MARK_HALO) if bool(m[2]) else Rect2(p + Vector2(4, 4), Vector2(8, 8)))
	return out


## The marks, and a call going out: one brief wave of arcs from whoever spoke to whoever listens, and while we
## wait on an answer a slow ring round her ship (comms_view.draw_map, hail_marks). `ours`: we made the call.
static func draw(ci: CanvasItem, marks_: Array, now: float, me: Variant, them: Variant, opened: float, hailing: bool, ours: bool = true) -> void:
	for m: Array in marks_:
		var p: Vector2 = m[0]
		var mood: String = m[1]
		if not bool(m[2]):
			ci.draw_circle(p + Vector2(8, 8), 3.0, Look.dim(colour(mood), 0.8))
			continue
		ci.draw_circle(p, 13.0, Look.wash(Look.BG, 170.0 / 255.0))
		ci.draw_arc(p, 13.0, 0.0, TAU, 32, Look.wash(colour(mood), 110.0 / 255.0), 1.0, true)
		mark(ci, mood, p, 6.0, now)
	if me == null or them == null or not (hailing or now - opened < WAVE_SECONDS):
		return
	var a: Vector2 = me if ours or hailing else them
	var b: Vector2 = them if ours or hailing else me
	var col := Look.HAIL
	var age := now - opened
	var ang := (b - a).angle()
	for arc: Array in wave_arcs(a, b, age):
		var r: float = arc[1]
		var fade: float = arc[2]
		var centre: Vector2 = arc[0] - Vector2.from_angle(ang) * r      # the arc's crown sits on the wave's point
		ci.draw_arc(centre, r, ang - WAVE_SPREAD, ang + WAVE_SPREAD, 9, Look.wash(col, 0.3 + 0.7 * fade), 2.0, true)
	var landed := age - WAVE_TRAVEL
	if landed >= 0.0 and landed < 0.8:
		var f := landed / 0.8
		ci.draw_arc(b, WAVE_CLEAR * (0.7 + 0.5 * f), 0.0, TAU, 40, Look.wash(col, 1.0 - f), 1.0, true)
	if hailing:
		var f := fmod(now, WAIT_PULSE) / WAIT_PULSE
		ci.draw_arc(them, WAVE_CLEAR * (0.8 + 0.6 * f), 0.0, TAU, 40, Look.wash(col, 0.65 * (1.0 - f)), 1.0, true)


## The wave of a call from `a` to `b`, `age` seconds after it went out: [centre, radius, fade 0-1] for each arc
## in flight; none within WAVE_CLEAR of either ship (comms_view.wave_arcs).
static func wave_arcs(a: Vector2, b: Vector2, age: float) -> Array:
	var d := a.distance_to(b)
	var run := d - 2.0 * WAVE_CLEAR
	var out: Array = []
	if run <= WAVE_GAP * WAVE_ARCS or age > WAVE_TRAVEL + 0.4:
		return out
	var lead := WAVE_CLEAR + run * minf(1.0, age / WAVE_TRAVEL)
	for k in WAVE_ARCS:
		var at := lead - k * WAVE_GAP
		var f := (at - WAVE_CLEAR) / run
		if f < 0.0:
			continue
		var fade := sqrt(sin(PI * minf(1.0, f))) * (1.0 - 0.25 * k)
		if age > WAVE_TRAVEL:
			fade *= maxf(0.0, 1.0 - (age - WAVE_TRAVEL) / 0.4)
		out.append([a.lerp(b, at / d), 9.0 + 4.0 * (WAVE_ARCS - 1 - k), fade])   # the front arc widest
	return out
