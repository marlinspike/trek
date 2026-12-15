extends GdUnitTestSuite


func test_the_nearest_ship_within_the_radius() -> void:
	var at := {1: Vector2(100, 100), 2: Vector2(110, 100), 3: Vector2(300, 300)}
	assert_that(Picking.nearest(at, Vector2(108, 101), 22.0)).is_equal(2)
	assert_that(Picking.nearest(at, Vector2(101, 99), 22.0)).is_equal(1)


func test_nothing_when_the_mouse_is_off_every_ship() -> void:
	var at := {1: Vector2(100, 100)}
	assert_that(Picking.nearest(at, Vector2(140, 100), 22.0)).is_null()
	assert_that(Picking.nearest({}, Vector2.ZERO, 22.0)).is_null()
