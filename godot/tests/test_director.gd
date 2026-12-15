extends GdUnitTestSuite
## The calm rules: one big moment at a time, quieter at the edges, nothing over the glow cap, stillness on pause.

const MAP := Rect2(0, 0, 1600, 700)


func test_only_one_big_moment_fills_the_screen_at_a_time() -> void:
	var d := Director.new()
	assert_float(d.moment(Vector2(800, 350), MAP, true, 10.0)).is_equal_approx(1.0, 0.0001)
	assert_float(d.moment(Vector2(700, 300), MAP, true, 10.5)).is_equal_approx(Director.HELD_BACK, 0.0001)   # held back
	assert_float(d.moment(Vector2(700, 300), MAP, false, 10.5)).is_equal_approx(Director.UNDER_BIG, 0.0001)  # small ones step back
	assert_float(d.moment(Vector2(700, 300), MAP, true, 10.0 + Director.BIG_HOLD + 0.01)).is_equal_approx(1.0, 0.0001)
	assert_int(d.counters["big"]).is_equal(2)
	assert_int(d.counters["held_back"]).is_equal(1)


func test_a_long_big_moment_keeps_the_screen_for_its_whole_life() -> void:
	var d := Director.new()
	d.moment(Vector2(800, 350), MAP, true, 10.0, 2.4)                  # a ship breaking up plays 2.4 s
	assert_float(d.moment(Vector2(700, 300), MAP, true, 12.2)).is_equal_approx(Director.HELD_BACK, 0.0001)
	assert_float(d.moment(Vector2(700, 300), MAP, true, 12.41)).is_equal_approx(1.0, 0.0001)


func test_what_happens_off_the_map_is_smaller_and_far_off_not_at_all() -> void:
	var d := Director.new()
	assert_float(d.moment(Vector2(800, 350), MAP, false, 0.0)).is_equal_approx(1.0, 0.0001)
	var edge := d.moment(Vector2(1600 + 400, 350), MAP, false, 0.0)       # half a map beyond the edge
	assert_float(edge).is_between(0.4, 0.6)
	assert_float(d.moment(Vector2(1600 * 3, 350), MAP, false, 0.0)).is_equal_approx(0.0, 0.0001)


func test_sound_pans_with_the_map_as_the_pygame_screen_hears_it() -> void:
	var left: Vector2 = Director.heard(Vector2(0, 350), MAP)
	var right: Vector2 = Director.heard(Vector2(1600, 350), MAP)
	assert_float(left.x).is_equal_approx(-0.7, 0.001)
	assert_float(right.x).is_equal_approx(0.7, 0.001)
	assert_float(left.y).is_equal_approx(0.8, 0.0001)


func test_no_colour_is_drawn_over_the_glow_cap() -> void:
	var d := Director.new()
	var c := d.capped(Color(4.0, 2.0, 1.0, 1.0))
	assert_float(maxf(c.r, maxf(c.g, c.b))).is_equal_approx(Director.GLOW_CAP, 0.0001)
	assert_float(c.g / c.r).is_equal_approx(0.5, 0.0001)                    # same hue, only dimmer
	assert_float(d.counters["brightest"]).is_equal_approx(Director.GLOW_CAP, 0.0001)


func test_the_screen_settles_within_half_a_second_of_a_pause() -> void:
	var d := Director.new()
	var t := 0.0
	d.settle(false, true, t, 1.0 / 60.0)
	var busy := true
	while t < 2.0:
		t += 1.0 / 60.0
		busy = d.calm > 0.0 or t < 0.3            # an effect still playing for 0.3 s after the pause
		d.settle(true, busy, t, 1.0 / 60.0)
	assert_float(d.calm).is_equal_approx(0.0, 0.0001)
	assert_float(d.counters["settle_max"]).is_less_equal(0.5)
