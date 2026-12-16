extends GdUnitTestSuite
## The map cards and the pages over the battle keep the Pygame screen's rules: one card at a time, urgent lines
## first, the counsel's keys before a proposal's, the pages' keys, and the manual laid out as ui/markdown.py does.


func _cards() -> MapCards:
	var c: MapCards = auto_free(MapCards.new())
	c.size = Vector2(1100, 720)
	c.picture = {"session": {"prefs": {"subtitles": "all"}}}
	return c


func test_a_line_shows_long_enough_to_read_and_never_lingers() -> void:
	assert_float(MapCards.read_time("Aye.")).is_equal(2.2)
	assert_float(MapCards.read_time("x".repeat(400))).is_equal(6.0)
	assert_float(MapCards.read_time("x".repeat(60))).is_equal_approx(1.4 + 0.045 * 60, 0.001)


func test_an_urgent_line_goes_first_and_cuts_a_routine_one_short() -> void:
	var c := _cards()
	c.hear("Worf", "The Cromoer is the closest, Captain.", Look.CREW, "tactical", "worf", false)
	c._subs_update(0.0)
	assert_str(str(c._subs_now["text"])).is_equal("The Cromoer is the closest, Captain.")
	c.hear("Spock", "Torpedo inbound, Captain.", Look.CREW, "science", "spock", true)
	assert_float(float(c._subs_now["life"])).is_less_equal(0.25)
	c._subs_update(0.3)
	assert_str(str(c._subs_now["text"])).is_equal("Torpedo inbound, Captain.")
	assert_str(c.speaking()).is_equal("spock")


func test_routine_lines_past_three_waiting_are_dropped_but_urgent_ones_kept() -> void:
	var c := _cards()
	for i in 6:
		c.hear("Worf", "Line %d." % i, Look.CREW, null, null, false)
	c.hear("Spock", "Hull breach!", Look.CREW, null, null, true)
	assert_int(c._subs_waiting.size()).is_equal(MapCards.MAX_WAITING)
	assert_bool(bool(c._subs_waiting[0]["urgent"])).is_true()


func test_subtitles_off_hears_nothing_and_urgent_only_hears_warnings() -> void:
	var c := _cards()
	c.picture = {"session": {"prefs": {"subtitles": "off"}}}
	c.hear("Worf", "Aye.", Look.CREW, null, null, true)
	assert_int(c._subs_waiting.size()).is_equal(0)
	c.picture = {"session": {"prefs": {"subtitles": "urgent"}}}
	c.hear("Worf", "Aye.", Look.CREW, null, null, false)
	c.hear("Worf", "Shields failing!", Look.CREW, null, null, true)
	assert_int(c._subs_waiting.size()).is_equal(1)


func test_the_counsel_takes_keys_one_to_four_only_while_open() -> void:
	var c := _cards()
	var followed: Array = []
	c.follow = func(i: int, lines: Variant) -> void: followed.append([i, lines])
	c.plans = [{"lines": ["target hydra", "fire all torpedoes"]}, {"lines": ["evasive"]}]
	assert_bool(c.follow_plan(0)).is_false()          # closed: the key belongs to a proposal's choices
	c.counsel_open = true
	assert_bool(c.follow_plan(3)).is_false()          # no fourth plan
	assert_bool(c.follow_plan(1)).is_true()
	assert_array(followed).is_equal([[1, null]])


func test_one_card_at_a_time_the_proposal_before_an_officers_line() -> void:
	var c := _cards()
	add_child(c)
	c.picture = {"session": {"prefs": {"subtitles": "all"}, "paused": false,
		"proposal": {"officer": "worf", "text": "Target her?", "choices": []}}}
	c.hear("Spock", "Sensors detect Hydra.", Look.CREW, null, null, false)
	c._subs_update(0.0)
	c.queue_redraw()
	await await_idle_frame()
	assert_str(c.shown).is_equal("proposal")
	c.picture = {"session": {"prefs": {"subtitles": "all"}, "paused": false}}
	c.queue_redraw()
	await await_idle_frame()
	assert_str(c.shown).is_equal("subtitle")
	remove_child(c)


func _pages() -> Overlays:
	var o: Overlays = auto_free(Overlays.new())
	add_child(o)
	o.size = Vector2(1600, 900)
	return o


func _key(code: Key) -> InputEventKey:
	var k := InputEventKey.new()
	k.keycode = code
	k.pressed = true
	return k


func test_the_brief_goes_at_any_key_and_lets_the_key_do_its_work() -> void:
	var o := _pages()
	assert_str(o.mode).is_equal("brief")
	assert_bool(o.key(_key(KEY_SPACE))).is_false()     # Space still starts the battle
	assert_str(o.mode).is_equal("")
	remove_child(o)


func test_escape_closes_a_page_and_leaves_from_the_end_pages() -> void:
	var o := _pages()
	var left := [0]
	o.leave = func() -> void: left[0] += 1
	o.show_page("help")
	assert_bool(o.key(_key(KEY_ESCAPE))).is_true()
	assert_str(o.mode).is_equal("")
	o.show_page("debrief")
	assert_bool(o.key(_key(KEY_W))).is_true()            # the end pages keep the keys from the ship
	assert_bool(o.key(_key(KEY_ENTER))).is_true()
	assert_int(left[0]).is_equal(1)
	assert_bool(o.key(_key(KEY_ESCAPE))).is_true()
	assert_int(left[0]).is_equal(2)
	remove_child(o)


func test_the_assessment_waits_for_the_last_blast_when_the_battle_ends() -> void:
	var o := _pages()
	o.show_page("")
	o.show_news("debrief", true)
	assert_str(o.mode).is_equal("")
	o._process(Overlays.END_PAUSE + 0.1)
	assert_str(o.mode).is_equal("starfleet")
	o.show_page("")
	o.show_news("debrief", false)                      # 'debrief' typed: at once
	assert_str(o.mode).is_equal("starfleet")
	remove_child(o)


func test_the_end_pages_draw_from_empty_and_from_real_words() -> void:
	var o := _pages()
	o.show_page("starfleet")
	o.queue_redraw()
	await await_idle_frame()
	o.starfleet = {"headline": "The enemy has been destroyed.", "commendation": {"name": "Star Cross", "citation": "For valour."},
		"bridge": [["Spock", "Point defense stopped 10 rounds meant for us."]], "follows": ["Klingon High Command will hear of it."],
		"words": {"verdict": "A clear victory.", "accent": "good",
			"rows": [{"key": "LIVES", "text": "no one of ours lost", "tone": "text"}]}}
	o.debrief = {"reason": "The enemy has been destroyed.", "verdict": "A clear victory.", "score": 3.5, "cycles": 120,
		"words": {"own_title": "Enterprise · active", "own": [{"label": "hull", "value": "80%", "tone": "text", "health": 0.8}],
			"sides": [["Federation (you)", true, "1 ships"]], "ships": [{"name": "Enterprise (DN)", "ours": true, "numbers": "active"}]}}
	o.queue_redraw()
	await await_idle_frame()
	o.show_page("debrief")
	o.queue_redraw()
	await await_idle_frame()
	assert_int(o.spots.size()).is_greater_equal(2)     # the way out and the way back to Starfleet's page
	remove_child(o)


func test_the_manual_lays_a_table_within_its_width_and_keeps_links_and_examples() -> void:
	var page: ManualView.Page = auto_free(ManualView.Page.new())
	var cell := func(t: String, code := false, link: Variant = null) -> Array:
		return [{"text": t, "code": code, "link": link}]
	var blocks := [
		{"kind": "h2", "spans": cell.call("Torpedo types")},
		{"kind": "table", "rows": [
			[cell.call("Torpedo"), cell.call("Id"), cell.call("Warhead")],
			[cell.call("Federation Mark 8"), cell.call("mk8", true), cell.call("21.6 antimatter, very long words wrap here")]]},
		{"kind": "p", "spans": [{"text": "See "}, {"text": "Phasers", "link": "phasers"}]},
		{"kind": "code", "lang": "console", "lines": ["fire all torpedoes", "# a note"]}]
	page._layout(blocks, 400.0)
	for op: Array in page._ops:
		assert_float((op[1] as Rect2).position.x).is_greater_equal(-3.0)
		if str(op[0]) == "rect":
			assert_float((op[1] as Rect2).end.x).is_less_equal(403.0)
	var kinds := page._hots.map(func(h: Array) -> String: return "%s:%s" % [h[1], h[2]])
	assert_array(kinds).contains(["link:phasers", "try:fire all torpedoes"])
	assert_array(kinds).not_contains(["try:# a note"])
	assert_float(page._height).is_greater(100.0)


func test_spaces_split_off_as_python_splits_them() -> void:
	assert_array(ManualView.Page._split_spaces("fire  all\ttubes")).is_equal(["fire", "  ", "all", "\t", "tubes"])
	assert_array(ManualView.Page._split_spaces(" a")).is_equal([" ", "a"])


func test_taking_stock_sets_its_tactics_in_an_even_row_along_the_map_foot() -> void:
	var v: StockView = auto_free(StockView.new())
	var rects := v.chip_rects(Vector2(1000, 700), [{}, {}, {}])
	assert_int(rects.size()).is_equal(3)
	for r: Rect2 in rects:
		assert_float(r.end.y).is_equal(700.0 - 10.0)
		assert_float(r.size.x).is_equal_approx((rects[0] as Rect2).size.x, 0.01)
	assert_float((rects[2] as Rect2).end.x).is_less_equal(1000.0 - 14.0)
	assert_array(v.chip_rects(Vector2(1000, 700), [])).is_empty()


func test_taking_stock_previews_the_tactic_under_the_pointer_else_the_chosen_one() -> void:
	var v: StockView = auto_free(StockView.new())
	v.size = Vector2(1000, 700)
	v.stock = {"tactics": [{}, {}, {}]}
	v.chosen = 1
	v.mouse = Vector2(-1, -1)
	assert_int(v.previewed()).is_equal(1)
	v.mouse = (v.chip_rects(v.size, [{}, {}, {}])[2] as Rect2).get_center()
	assert_int(v.previewed()).is_equal(2)


func test_a_tactic_card_grows_to_hold_its_officers_whole_reason_up_to_six_lines() -> void:
	var v: StockView = auto_free(StockView.new())
	var short := {"title": "Take her engines", "name": "Worf", "reason": "She is faster."}
	assert_float((v.chip_rects(Vector2(1000, 700), [short])[0] as Rect2).size.y).is_equal(StockView.CHIP_H)
	var long := {"title": "Take her engines", "name": "Worf", "reason": " ".join(PackedStringArray(range(200).map(
		func(i: int) -> String: return "word%d" % i)))}
	var rects := v.chip_rects(Vector2(1000, 700), [short, long])
	assert_float((rects[0] as Rect2).size.y).is_equal((rects[1] as Rect2).size.y)
	assert_float((rects[1] as Rect2).size.y).is_equal(24.0 + 20.0 + 16.0 * StockView.CHIP_LINES)
	assert_int(v._reason(str(long["reason"]), (rects[1] as Rect2).size.x).size()).is_equal(StockView.CHIP_LINES)


func _check(next: bool) -> Dictionary:
	return {"officer": "Worf", "title": "Meet her charge", "headline": "Partly working, Captain.", "tone": "caution",
		"lines": ["Her shields are down by a third.", "We have taken little."],
		"next": {"name": "Spock", "title": "Take her engines from range", "lines": []} if next else null}


func test_a_check_in_stands_low_in_the_middle_and_spoken_lines_keep_above_it() -> void:
	var c: MapCards = auto_free(MapCards.new())
	c.size = Vector2(1200, 800)
	var with_next := c.check_rect(_check(true))
	var without := c.check_rect(_check(false))
	assert_float(with_next.end.y).is_equal(800.0 - 24.0)
	assert_float(with_next.get_center().x).is_equal_approx(600.0, 1.0)
	assert_float(with_next.size.y - without.size.y).is_equal(24.0)
	assert_float(c.subtitle_area().end.y).is_equal(800.0)
	c.check = _check(true)
	assert_float(c.subtitle_area().end.y).is_equal(with_next.position.y - 8.0)


func test_taking_stock_keeps_spoken_lines_above_the_tactics() -> void:
	var c: MapCards = auto_free(MapCards.new())
	c.size = Vector2(1200, 800)
	c.stock_open = true
	c.stock_floor = 600.0
	assert_float(c.subtitle_area().end.y).is_equal(592.0)


func test_spoken_lines_sit_beside_the_tactic_strip_or_below_it_when_narrow() -> void:
	var c: MapCards = auto_free(MapCards.new())
	c.size = Vector2(1200, 800)
	c.strip_box = Rect2(14, 36, 470, 62)
	assert_float(c.subtitle_area().position.x).is_equal(492.0)
	c.size = Vector2(900, 800)
	var a := c.subtitle_area()
	assert_float(a.position.x).is_equal(0.0)
	assert_float(a.position.y).is_equal(104.0)
