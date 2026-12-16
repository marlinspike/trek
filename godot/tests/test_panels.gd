extends GdUnitTestSuite
## The side panels' small rules, as the Pygame panels keep them.


func test_numbers_take_thousands_commas_as_python_does() -> void:
	assert_str(PanelKit.thousands(0.0)).is_equal("0")
	assert_str(PanelKit.thousands(999.4)).is_equal("999")
	assert_str(PanelKit.thousands(12345.0)).is_equal("12,345")
	assert_str(PanelKit.thousands(-1234567.0)).is_equal("-1,234,567")


func test_wrapped_lines_fit_their_width_and_keep_every_word() -> void:
	var kit: PanelKit = auto_free(PanelKit.new())
	var words := "Torpedo inbound, Captain. Evasive manoeuvres? The Wraith is turning to bring her forward banks round."
	var lines := kit.wrap_lines(words, 12, 160.0)
	assert_int(lines.size()).is_greater(2)
	for line in lines:
		if line.contains(" "):              # a single word wider than the room stays whole on its own row
			assert_float(kit.width_of(line, 12, "ui")).is_less_equal(160.0)
	assert_str(" ".join(lines)).is_equal(words)


func test_bridge_log_rows_are_one_height_so_whole_rows_fit() -> void:
	var log: BridgeLog = auto_free(BridgeLog.new())
	add_child(log)
	var normal := log._bridge.get_theme_font("normal_font")
	var mono := log._bridge.get_theme_font("mono_font")
	assert_float(normal.get_height(BridgeLog.SIZE)).is_equal_approx(mono.get_height(BridgeLog.SIZE), 1.0)
	var room := log.whole_lines(100.0)
	assert_float(room).is_less_equal(100.0)
	remove_child(log)


func test_the_status_line_names_a_condition_in_its_tone() -> void:
	assert_str(StatusBar.CONDITION_TONE["red"]).is_equal("alert")
	assert_str(StatusBar.CONDITION_TONE["yellow"]).is_equal("caution")


func test_a_button_with_no_room_left_in_its_row_draws_nothing_and_takes_no_clicks() -> void:
	var kit: PanelKit = auto_free(PanelKit.new())
	add_child(kit)
	kit.size = Vector2(300, 100)
	kit.button(Rect2(200, 4, -40, 22), "PD: balanced", func() -> void: pass)
	assert_int(kit.spots.size()).is_equal(0)
	remove_child(kit)


func test_a_fired_bank_glows_in_screen_seconds_and_never_past_full() -> void:
	var w: WeaponsPanel = auto_free(WeaponsPanel.new())
	w.picture = {"player": 1, "tick": 400, "session": {"tick_length": 0.1, "speed": 0.25}}
	w.now = 30.0
	w.take([{"kind": "PhaserFired", "ship_id": 1, "bank": 2, "tick": 400}])
	assert_float(w.bank_lit(2)).is_equal_approx(1.0, 0.001)
	w.picture["session"]["speed"] = 1.0       # time crawled for a check-in and runs again: the glow just fades
	w.now += WeaponsPanel.BANK_GLOW / 2.0
	assert_float(w.bank_lit(2)).is_equal_approx(0.5, 0.001)
	w.now += WeaponsPanel.BANK_GLOW
	assert_float(w.bank_lit(2)).is_equal(0.0)
	w.fired_at[3] = w.now + 600.0             # a shot stamped in the future still lights no more than full
	assert_float(w.bank_lit(3)).is_equal(1.0)
	assert_float(w.bank_lit(0)).is_equal(0.0)
