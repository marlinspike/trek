extends GdUnitTestSuite
## Phaser shots ride on the ships that fire and take them, as on the Pygame screen (tests/test_beams_ride.py).


func test_an_anchor_keeps_its_place_on_the_ship_as_she_moves_and_turns() -> void:
	var a := Beams.anchor_of(1, Vector3(100, 200, 90), 160.0, 200.0)     # 60 ahead of a ship heading east
	assert_float(float(a["along"])).is_equal_approx(60.0, 1e-6)
	assert_float(float(a["right"])).is_equal_approx(0.0, 1e-6)
	assert_vector(Beams.anchor_at(a, Vector3(100, 200, 90))).is_equal_approx(Vector2(160, 200), Vector2(1e-4, 1e-4))
	assert_vector(Beams.anchor_at(a, Vector3(0, 0, 0))).is_equal_approx(Vector2(0, 60), Vector2(1e-4, 1e-4))
	var side := Beams.anchor_of(1, Vector3(0, 0, 0), 25.0, 0.0)           # 25 to starboard of a ship heading north
	assert_vector(Beams.anchor_at(side, Vector3(0, 0, 90))).is_equal_approx(Vector2(0, -25), Vector2(1e-4, 1e-4))


func test_a_shot_leaves_her_bank_where_she_is_drawn_and_stays_on_her_target() -> void:
	var poses := {1: Vector3(0, 0, 0), 2: Vector3(0, 1500, 180)}
	var shot := Beams.make({"origin": [-5.0, -40.0], "end": [0.0, 1480.0], "spread": 10.0, "facing": 0.0},
		Color.WHITE, "beam", 60.0, 2, true, 7)
	shot["shooter"] = Beams.anchor(1, 40.0, 10.0, 0.0)                    # her bank: 40 forward, 10 to starboard
	shot["struck"] = Beams.anchor_of(2, poses[2], 0.0, 1480.0)
	poses[1] = Vector3(300, 50, 90)          # she has moved on and turned east
	poses[2] = Vector3(100, 1600, 180)
	Beams.follow(shot, func(id: int) -> Variant: return poses.get(id))
	assert_float(float(shot["x0"])).is_equal_approx(340.0, 1e-3)          # 40 ahead (east), 10 to starboard (south)
	assert_float(float(shot["y0"])).is_equal_approx(40.0, 1e-3)
	assert_float(Vector2(float(shot["x1"]) - 100.0, float(shot["y1"]) - 1600.0).length()).is_equal_approx(20.0, 1e-3)
	assert_float(float(shot["facing"])).is_equal_approx(90.0, 1e-3)       # the bank's cone turned with her
