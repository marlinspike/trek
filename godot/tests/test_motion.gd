extends GdUnitTestSuite
## Ships drawn between pictures follow the path the game gave, one tick late.


func _picture(tick: int, x: float, course: float, paused := false) -> Dictionary:
	return {"tick": tick, "session": {"paused": paused}, "own": {"1": {"x": x, "y": 0.0, "course": course}},
		"contacts": {}, "ordnance": {}}


func test_it_blends_from_the_last_picture_to_the_latest() -> void:
	var m := Motion.new()
	m.record(_picture(1, 0.0, 10.0), 0.0)
	m.record(_picture(2, 100.0, 20.0), 0.1)
	assert_that(m.at("own:1", 0.1)).is_equal(Vector3(0.0, 0.0, 10.0))
	assert_vector(m.at("own:1", 0.15) as Vector3).is_equal_approx(Vector3(50.0, 0.0, 15.0), Vector3(0.01, 0.01, 0.01))
	assert_that(m.at("own:1", 5.0)).is_equal(Vector3(100.0, 0.0, 20.0))         # never past the latest


func test_a_turn_through_north_takes_the_short_way() -> void:
	var m := Motion.new()
	m.record(_picture(1, 0.0, 350.0), 0.0)
	m.record(_picture(2, 0.0, 10.0), 0.1)
	var mid: Vector3 = m.at("own:1", 0.15)
	assert_float(mid.z).is_equal_approx(0.0, 0.01)


func test_paused_it_shows_the_latest_and_new_ships_appear_at_once() -> void:
	var m := Motion.new()
	m.record(_picture(1, 0.0, 0.0), 0.0)
	m.record(_picture(2, 100.0, 0.0, true), 0.1)
	assert_that(m.at("own:1", 0.12)).is_equal(Vector3(100.0, 0.0, 0.0))
	var p := _picture(2, 100.0, 0.0)
	p["contacts"] = {"7": {"view": {"x": 5.0, "y": 6.0, "course": 90.0}}}
	m.record(p, 0.13)
	assert_that(m.at("contact:7", 0.14)).is_equal(Vector3(5.0, 6.0, 90.0))
	assert_that(m.at("ordnance:9", 0.14)).is_null()


func _contact(tick: int, x: float, visible: bool) -> Dictionary:
	return {"tick": tick, "session": {"paused": false}, "own": {},
		"contacts": {"5": {"view": {"x": x, "y": 0.0, "course": 0.0, "visible": visible}}}, "ordnance": {}}


func test_a_ship_found_again_glides_from_her_guess_to_her_fix() -> void:
	var m := Motion.new()
	m.record(_contact(1, 0.0, false), 0.0)
	m.record(_contact(2, 0.0, false), 0.1)
	m.record(_contact(3, 600.0, true), 0.2)              # found 600 units from where her guess was drawn
	var start: Vector3 = m.at("contact:5", 0.2)
	assert_float(start.x).is_equal_approx(0.0, 1.0)      # not on her fix at once
	var mid: Vector3 = m.at("contact:5", 0.45)
	assert_float(mid.x).is_between(100.0, 500.0)         # on her way
	assert_float((m.at("contact:5", 0.8) as Vector3).x).is_equal_approx(600.0, 0.01)   # there after the ease
