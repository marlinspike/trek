extends GdUnitTestSuite
## The map's view: compass world to screen, the opening frame, and the close-up in a knife fight.


func _view() -> View:
	var v := View.new()
	v.rect = Rect2(0, 0, 1600, 700)
	return v


func test_north_is_up_and_east_is_right() -> void:
	var v := _view()
	v.centre = Vector2(1000, 1000)
	v.zoom = 0.1
	assert_vector(v.to_screen(1000, 1100)).is_equal(Vector2(800, 340))
	assert_vector(v.to_screen(1100, 1000)).is_equal(Vector2(810, 350))
	assert_vector(v.to_world(v.to_screen(1234, -567))).is_equal_approx(Vector2(1234, -567), Vector2(0.01, 0.01))


func test_it_opens_framing_the_nearest_enemy_and_no_further_than_the_farthest_frame() -> void:
	var v := _view()
	v.follow(Vector2.ZERO, [Vector2(20000, 0), Vector2(0, 60000)], [Vector2(20000, 0), Vector2(0, 60000)], 0.016)
	var reach := (800.0 - View.EDGE) / v.zoom
	assert_float(reach).is_greater_equal(20000.0 + View.FRAME_MARGIN - 1.0)
	var far := _view()
	far.follow(Vector2.ZERO, [Vector2(500000, 0)], [Vector2(500000, 0)], 0.016)
	assert_float(far.display_range()).is_less_equal(View.FRAME_FARTHEST + 1.0)


func test_a_knife_fight_eases_in_and_the_map_eases_back_out_after() -> void:
	var v := _view()
	v.follow(Vector2.ZERO, [Vector2(9000, 0)], [Vector2(9000, 0)], 0.016)
	var start := v.zoom
	for i in 300:
		v.follow(Vector2.ZERO, [Vector2(1200, 0)], [Vector2(1200, 0)], 1.0 / 60.0)
	assert_bool(v.close).is_true()
	assert_float(v.zoom).is_greater(start * View.ZOOM_GAIN)
	assert_float(v.zoom).is_less_equal(View.MAX_CLOSE_ZOOM)
	for i in 600:
		v.follow(Vector2.ZERO, [Vector2(9000, 0)], [Vector2(9000, 0)], 1.0 / 60.0)
	assert_bool(v.close).is_false()
	assert_float(v.zoom).is_equal_approx(start, start * 0.05)


func test_the_arrow_keys_pan_off_our_ship_and_c_brings_the_map_back() -> void:
	var v := View.new()
	v.rect = Rect2(0, 0, 1600, 900)
	v.zoom = 0.1
	v.follow(Vector2(100, 200), [], [], 0.016)
	v.pan(80, 0)                                 # left arrow: the map moves right, so it looks further west
	assert_bool(v.following).is_false()
	assert_float(v.centre.x).is_equal_approx(100.0 - 800.0, 0.01)
	v.pan(0, 80)                                 # up arrow: it looks further north (+y)
	assert_float(v.centre.y).is_equal_approx(200.0 + 800.0, 0.01)
	v.follow(Vector2(100, 200), [], [], 0.016)
	assert_float(v.centre.x).is_equal_approx(-700.0, 0.01)   # left where the captain put it
	v.following = true
	v.follow(Vector2(100, 200), [], [], 0.016)
	assert_vector(v.centre).is_equal(Vector2(100, 200))


func test_a_knife_fight_sits_above_the_card() -> void:
	var v := View.new()
	v.rect = Rect2(0, 0, 1600, 900)
	var me := Vector2(0, 0)
	for i in 300:
		v.follow(me, [Vector2(800, 0)], [Vector2(800, 0)], 0.05, 200.0)
	assert_that(v.close).is_true()
	assert_that(v.lift).is_equal_approx(100.0, 2.0)
	assert_that(v.to_screen(0, 0).y).is_equal_approx(450.0 - v.lift, 1.0)
	for i in 300:
		v.follow(me, [Vector2(800, 0)], [Vector2(800, 0)], 0.05, 0.0)
	assert_that(v.lift).is_less(2.0)


func test_a_close_view_is_held_while_ships_wheel() -> void:
	var v := _view()
	v.follow(Vector2.ZERO, [Vector2(9000, 0)], [Vector2(9000, 0)], 0.016)
	for i in 600:
		v.follow(Vector2.ZERO, [Vector2(1500, 1500)], [Vector2(1500, 1500)], 1.0 / 60.0)
	var held := v.zoom
	# she comes closer for a second: the fight wants more zoom, but not for long enough to move the view
	for i in 60:
		v.follow(Vector2.ZERO, [Vector2(900, 900)], [Vector2(900, 900)], 1.0 / 60.0)
	assert_float(v.zoom).is_equal_approx(held, held * 0.01)
	# she swings out wide: the view widens at once
	for i in 30:
		v.follow(Vector2.ZERO, [Vector2(2000, 2000)], [Vector2(2000, 2000)], 1.0 / 60.0)
	assert_float(v.zoom).is_less(held * 0.95)
