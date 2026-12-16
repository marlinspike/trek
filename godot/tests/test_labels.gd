extends GdUnitTestSuite
## Ships' names on the map: never over each other, no hopping about, ours always shown (as tests/test_calm_screens.py
## checks the Pygame placer).

const AREA := Rect2(0, 0, 400, 300)
const HULLS := [[1, 200.0, 150.0, 16.0], [2, 205.0, 152.0, 16.0], [3, 203.0, 149.0, 16.0]]


func _asks() -> Array:
	return [Labels.ask(1, Vector2(200, 150), 20, 60, 14, 0.0, true), Labels.ask(2, Vector2(205, 152), 20, 60, 14, 2.5, false),
		Labels.ask(3, Vector2(203, 149), 20, 60, 14, 2.9, false)]


func test_names_never_cover_each_other_and_keep_their_side() -> void:
	var p := Labels.new()
	var first := p.place(_asks(), AREA, HULLS)
	assert_int(first.size()).is_equal(3)
	var rects: Array = first.values()
	for i in rects.size():
		for j in range(i + 1, rects.size()):
			assert_bool((rects[i] as Rect2).intersects(rects[j])).is_false()
	var slots := p.last.duplicate()
	p.place(_asks(), AREA, HULLS)
	assert_dict(p.last).is_equal(slots)          # no hopping about


func test_a_pile_gives_way_but_ours_always_shows_and_off_map_names_dont() -> void:
	var pile: Array = []
	for i in 40:
		pile.append(Labels.ask(i, Vector2(200, 150), 10, 120, 14, 2.0 + i, i == 0))
	var out := Labels.new().place(pile, AREA, [])
	assert_bool(out.has(0)).is_true()
	assert_int(out.size()).is_less(40)
	assert_int(Labels.new().place([Labels.ask(9, Vector2(900, 150), 10, 60, 14, 2.0, false)], AREA, []).size()).is_equal(0)


func test_a_name_already_shown_keeps_its_claim_and_lingers_past_the_edge() -> void:
	var p := Labels.new()
	p.place([Labels.ask(5, Vector2(390, 150), 10, 40, 14, 3.0, false)], AREA, [])
	# a nearer ship's name now wants the same spot: the one already shown keeps it
	var both := p.place([Labels.ask(6, Vector2(392, 150), 10, 40, 14, 2.0, false),
		Labels.ask(5, Vector2(390, 150), 10, 40, 14, 3.0, false)], AREA, [])
	assert_bool(both.has(5)).is_true()
	# her ship drifts just past the map's edge: her name stays until she is clearly gone
	var past := p.place([Labels.ask(5, Vector2(400 + Labels.EDGE_SLACK - 5, 150), 10, 40, 14, 3.0, false)], AREA, [])
	assert_bool(past.has(5)).is_true()
	var fresh := Labels.new().place([Labels.ask(5, Vector2(410, 150), 10, 40, 14, 3.0, false)], AREA, [])
	assert_bool(fresh.has(5)).is_false()


func test_a_name_that_must_move_keeps_its_side_and_takes_no_others_place() -> void:
	var area := Rect2(0, 0, 600, 300)
	var p := Labels.new()
	var asks := [Labels.ask(1, Vector2(200, 150), 20, 60, 14, 0.0, true), Labels.ask(2, Vector2(400, 150), 20, 60, 14, 3.0, false)]
	var hulls := [[1, 200.0, 150.0, 16.0], [2, 400.0, 150.0, 16.0]]
	p.place(asks, area, hulls)
	var first := p.last.duplicate()
	assert_bool(Labels.right_side(int(first[1])) and Labels.right_side(int(first[2]))).is_true()
	# a card comes down over our name's place: it moves, but stays
	# on our right, and hers, still clear, stays where it was
	var ours: Rect2 = p.place(asks, area, hulls)[1]
	p.place(asks, area, hulls, [ours.grow(2.0)])
	assert_int(int(p.last[1])).is_not_equal(int(first[1]))
	assert_bool(Labels.right_side(int(p.last[1]))).is_true()
	assert_int(int(p.last[2])).is_equal(int(first[2]))


func test_a_card_smaller_than_the_slack_hides_no_name_already_shown() -> void:
	var p := Labels.new()
	p.place([Labels.ask(5, Vector2(200, 150), 10, 40, 14, 3.0, false)], AREA, [])
	# a mood mark a few pixels wide over her: shrunk by the slack it is nothing (no negative rectangle either)
	var again := p.place([Labels.ask(5, Vector2(200, 150), 10, 40, 14, 3.0, false)], AREA, [], [Rect2(196, 146, 8, 8)])
	assert_bool(again.has(5)).is_true()
