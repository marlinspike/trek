extends GdUnitTestSuite
## The map jolts when our ship takes a heavy blow, and only ours (tactical.ingest and draw).


func _effects() -> Effects:
	var fx: Effects = auto_free(Effects.new())
	fx.where = func(_id: int) -> Variant: return null       # nothing on screen: only the jolt is under test
	fx.player = 1
	return fx


func test_a_heavy_blow_on_our_ship_jolts_the_map_then_it_settles() -> void:
	var fx := _effects()
	fx.take([{"kind": "HullHit", "ship_id": 1, "amount": 24.0}])
	fx.settle_jolt(0.0)
	assert_float(fx.shake).is_equal_approx(5.0, 0.001)            # 2 + 24/8 pixels
	assert_bool(fx.jolt() != Vector2.ZERO).is_true()
	fx.settle_jolt(1.0)
	assert_float(fx.shake).is_less(0.3)
	assert_bool(fx.jolt() == Vector2.ZERO).is_true()


func test_a_light_blow_another_ship_or_the_jolt_turned_off_leaves_the_map_still() -> void:
	var fx := _effects()
	fx.take([{"kind": "HullHit", "ship_id": 1, "amount": 4.0}, {"kind": "HullHit", "ship_id": 7, "amount": 40.0}])
	fx.settle_jolt(0.0)
	assert_float(fx.shake).is_equal(0.0)
	fx.take([{"kind": "HullHit", "ship_id": 1, "amount": 80.0}])
	fx.settle_jolt(0.0)
	assert_float(fx.shake).is_equal(Effects.JOLT_MAX)
	fx.jolt_on = false
	assert_bool(fx.jolt() == Vector2.ZERO).is_true()
