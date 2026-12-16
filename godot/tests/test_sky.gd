extends GdUnitTestSuite
## The Godot sky moves by Pygame's numbers: still at low warp, turns with us, a new sky after a warp run.


func test_low_warp_hardly_moves_the_stars() -> void:
	var slow := SkyMotion.new()
	var fast := SkyMotion.new()
	for i in 200:
		slow.update(1.0, 0.0, 0.05)
		fast.update(9.0, 0.0, 0.05)
	assert_float(slow.travel).is_less(0.01)
	assert_float(fast.travel).is_greater(20.0 * slow.travel)
	assert_float(slow.streak()).is_equal(0.0)


func test_the_sky_turns_with_us_and_holds_while_paused() -> void:
	var m := SkyMotion.new()
	m.update(2.0, 0.0, 0.05)
	for i in 60:
		m.update(2.0, 90.0, 0.05)
	assert_float(m.turn).is_equal_approx(PI / 2.0, 0.01)
	var held := m.travel
	m.update(2.0, 180.0, 0.0)
	assert_float(m.travel).is_equal(held)
	assert_float(m.turn).is_equal_approx(PI / 2.0, 0.01)


func test_a_warp_run_brings_one_new_sky() -> void:
	var m := SkyMotion.new()
	for i in 400:
		m.update(9.0, 0.0, 0.05)
	assert_float(m.now).is_equal(1.0)
	for i in 400:
		m.update(9.0, 0.0, 0.05)
	assert_float(m.now).is_equal(1.0)
