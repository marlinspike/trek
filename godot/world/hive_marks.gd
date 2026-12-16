class_name HiveMarks
extends RefCounted
## The Borg on the map (ui/hive_marks.py): how far a hive ship has adapted to our weapons, a ship gone dark
## with her relay cut, and a core going critical. Drawing only, onto the map's canvas.

const ADAPT_SHOWN := 0.05          # adaptation below this isn't worth a mark
const CRITICAL_FILL_PX := 420.0    # a blast reach wider than this on screen is drawn as a ring only
const CRITICAL_LABEL_PX := 40.0    # the countdown sits this far below the ship


## Two thin green arcs round her, sweeping clockwise from the bow as the hive learns: the outer one our phasers,
## the inner our torpedoes. A full ring is a weapon she shrugs off.
static func adaptation_rings(ci: CanvasItem, at: Vector2, rad: float, phaser: float, torpedo: float, clock: float) -> void:
	var k := 0
	for pair: Array in [[phaser, 2.0], [torpedo, 1.0]]:
		var frac := float(pair[0])
		if frac >= ADAPT_SHOWN:
			var r := rad + 8.0 - k * 5.0
			var glow := 0.75 + 0.25 * sin(clock * (1.0 + 2.0 * frac))
			var hot := Look.HIVE.lerp(Color.WHITE, 0.35 * maxf(0.0, frac - 0.6) / 0.4)
			ci.draw_arc(at, r, 0.0, TAU, 48, Look.wash(Look.HIVE, 26.0 / 255.0), 1.0, true)
			var top := -PI / 2.0
			ci.draw_arc(at, r, top, top + TAU * minf(1.0, frac), 48, Look.wash(hot, 170.0 * glow / 255.0), float(pair[1]), true)
		k += 1


## A ship gone dark: a slow dim breath of green over her, a little faster as she nears waking.
static func dormant_veil(ci: CanvasItem, at: Vector2, rad: float, left: float, clock: float) -> void:
	var beat := 0.5 + 0.5 * sin(clock * (1.0 + 4.0 / maxf(1.0, left)))
	ci.draw_circle(at, rad * 0.9, Look.wash(Look.BG, 110.0 / 255.0))
	ci.draw_arc(at, rad + 4.0, 0.0, TAU, 48, Look.wash(Look.HIVE, (18.0 + 22.0 * beat) / 255.0), 1.0, true)


## A ship about to go up: the reach of the blast, pulsing faster as the moment comes, and the time left.
static func critical_ring(ci: CanvasItem, at: Vector2, reach: float, left: float, clock: float, label: String) -> void:
	var beat := 0.5 + 0.5 * sin(clock * (2.0 + 10.0 / maxf(0.5, left)))
	if reach > 6.0 and reach < 6000.0:
		if reach < CRITICAL_FILL_PX:
			ci.draw_circle(at, reach, Look.wash(Look.ALERT, (12.0 + 20.0 * beat) / 255.0))
		ci.draw_arc(at, reach, 0.0, TAU, maxi(32, int(reach / 4.0)), Look.wash(Look.ALERT, (120.0 + 100.0 * beat) / 255.0), 2.0, true)
	var font := Look.font("ui-semibold")
	var words := "%s  %.1f" % [label, left]
	var w := font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x
	ci.draw_string(font, at + Vector2(-w / 2.0, CRITICAL_LABEL_PX + font.get_ascent(12)), words,
		HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Look.ALERT.lerp(Color.WHITE, 0.3 * beat))
