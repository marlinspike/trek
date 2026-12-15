class_name Picking
## Which ship the mouse is on: the nearest within a radius (tactical.pick on the Pygame screen).


## `at` maps ship id -> where she is drawn on screen; the nearest to `mouse` closer than `radius`, or null.
static func nearest(at: Dictionary, mouse: Vector2, radius: float) -> Variant:
	var best: Variant = null
	var bd := radius
	for id: int in at:
		var d := (at[id] as Vector2).distance_to(mouse)
		if d < bd:
			best = id
			bd = d
	return best
