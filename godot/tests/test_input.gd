extends GdUnitTestSuite
## The battle's keys and mouse send what the Pygame screen's do (ui/battle/input.py), and the command wheel finds
## its slices and rings as ui/wheel.py does.

const OWN := {"id": 1, "x": 0.0, "y": 0.0, "desired_warp": 2.4, "desired_course": 355.0, "max_warp": 6.0,
	"target": 7, "target_subsystem": null, "shields": [10, 11],
	"systems": {"10": {"up": false}, "11": {"up": true}}}


func test_w_and_s_step_to_the_next_whole_warp_factor() -> void:
	assert_float(float(ShipKeys.warp(OWN, 1)["warp"])).is_equal(3.0)
	assert_float(float(ShipKeys.warp(OWN, -1)["warp"])).is_equal(2.0)
	var top := OWN.duplicate()
	top["desired_warp"] = 6.0
	assert_float(float(ShipKeys.warp(top, 1)["warp"])).is_equal(6.0)
	var stopped := OWN.duplicate()
	stopped["desired_warp"] = 0.4
	assert_float(float(ShipKeys.warp(stopped, -1)["warp"])).is_equal(0.0)


func test_a_and_d_turn_fifteen_degrees_or_five_with_shift_round_north() -> void:
	assert_float(float(ShipKeys.turn(OWN, 1, false)["course"])).is_equal(10.0)
	assert_float(float(ShipKeys.turn(OWN, -1, true)["course"])).is_equal(350.0)


func test_tab_steps_through_contacts_by_distance_and_wraps() -> void:
	var contacts := {"7": {"view": {"x": 100.0, "y": 0.0}}, "8": {"view": {"x": 50.0, "y": 0.0}},
		"9": {"view": {"x": 500.0, "y": 0.0}}}
	assert_int(int(ShipKeys.cycle_target(OWN, contacts, 1)["target"])).is_equal(9)
	assert_int(int(ShipKeys.cycle_target(OWN, contacts, -1)["target"])).is_equal(8)
	var none := OWN.duplicate()
	none["target"] = null
	assert_int(int(ShipKeys.cycle_target(none, contacts, 1)["target"])).is_equal(8)
	assert_that(ShipKeys.cycle_target(OWN, {}, 1)).is_null()


func test_r_aims_at_the_next_system_whole_ship_first() -> void:
	var groups := [null, "shields", "power"]
	assert_str(str(ShipKeys.next_aim(OWN, groups)["subsystem"])).is_equal("shields")
	var last := OWN.duplicate()
	last["target_subsystem"] = "power"
	assert_that(ShipKeys.next_aim(last, groups)["subsystem"]).is_null()
	var none := OWN.duplicate()
	none["target"] = null
	assert_that(ShipKeys.next_aim(none, groups)).is_null()


func test_g_lowers_shields_when_any_is_up() -> void:
	assert_bool(bool(ShipKeys.shields(OWN)["up"])).is_false()
	var down := OWN.duplicate(true)
	down["systems"]["11"]["up"] = false
	assert_bool(bool(ShipKeys.shields(down)["up"])).is_true()


func test_a_right_click_steers_for_the_point_at_her_warp_or_cruise() -> void:
	var o := ShipKeys.steer(OWN, {}, Vector2(100, 0))
	assert_float(float(o["course"])).is_equal(90.0)
	assert_float(float(o["warp"])).is_equal(2.4)
	var stopped := OWN.duplicate()
	stopped["desired_warp"] = 0.0
	var c := ShipKeys.steer(stopped, {"max_warp": 8.0, "warp_efficiency": 0.75}, Vector2(0, 100))
	assert_float(float(c["course"])).is_equal(0.0)
	assert_float(float(c["warp"])).is_equal(6.0)         # cruise 6, within her best of 6


func test_macro_names_are_f_keys_and_ctrl_letters() -> void:
	var f5 := InputEventKey.new()
	f5.keycode = KEY_F5
	assert_str(ShipKeys.macro_name(f5)).is_equal("F5")
	var f1 := InputEventKey.new()
	f1.keycode = KEY_F1
	assert_str(ShipKeys.macro_name(f1)).is_equal("")
	var ca := InputEventKey.new()
	ca.keycode = KEY_A
	ca.ctrl_pressed = true
	assert_str(ShipKeys.macro_name(ca)).is_equal("^a")


func _wheel() -> CommandWheel:
	var w: CommandWheel = auto_free(CommandWheel.new())
	var rows: Array = []
	for i in 8:
		rows.append({"label": "S%d" % i, "line": "line %d {ship}" % i, "station": null, "ring": []})
	rows[2]["ring"] = [{"label": "Shields", "line": "disable shields {ship}"},
		{"label": "Weapons", "line": "disable weapons {ship}"}]
	w.open(5, "enemy", "Mamba", rows, Vector2(300, 300))
	return w


func test_the_wheel_finds_slices_clockwise_from_the_top() -> void:
	var w := _wheel()
	assert_array(w.locate(Vector2(300, 220))).is_equal(["slice", 0])
	assert_array(w.locate(Vector2(380, 300))).is_equal(["slice", 2])
	assert_array(w.locate(Vector2(300, 380))).is_equal(["slice", 4])
	assert_array(w.locate(Vector2(305, 300))).is_equal(["hub", null])
	assert_array(w.locate(Vector2(600, 300))).is_equal(["out", null])


func test_a_slice_with_a_ring_opens_it_and_a_ring_choice_runs() -> void:
	var w := _wheel()
	assert_that(w.key(2)).is_equal("stay")
	assert_that(w.sub).is_equal(2)
	var pick: Variant = w.key(1)
	assert_str(str(pick["label"])).is_equal("Weapons")
	assert_str(str(w.key(0)["label"])).is_equal("Shields")
	var plain := _wheel()
	assert_str(str(plain.key(0)["line"])).is_equal("line 0 {ship}")
	assert_that(plain.click(Vector2(900, 900))).is_null()


func test_a_slice_line_names_her_us_and_our_target() -> void:
	assert_str(CommandWheel.fill("fire at {ship} from {me} then {target}", "Mamba", "Enterprise", null)) \
		.is_equal("fire at Mamba from Enterprise then Mamba")
	assert_str(CommandWheel.fill("{target}", "Mamba", "Enterprise", "Hydra")).is_equal("Hydra")
