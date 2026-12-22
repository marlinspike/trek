extends GdUnitTestSuite
## The title screen's showpiece (title/showpiece.gd): her passes cross the whole frame, the warp passes drop out of
## and go to warp in full view, and each enemy is met, fought and destroyed.

const STEP := 1.0 / 30.0


func _showpiece(seed: int) -> Showpiece:
	var view: SubViewport = auto_free(SubViewport.new())     # the Pygame menu's 1600 × 900
	view.size = Vector2i(1600, 900)
	view.own_world_3d = true
	add_child(view)
	var sp := Showpiece.new()
	sp.seed_with(seed)
	view.add_child(sp)
	sp.camera.make_current()
	return sp


func _run(sp: Showpiece, seconds: float, until := Callable()) -> void:
	var t := 0.0
	while t < seconds:
		sp._process(STEP)          # the showpiece runs the passes, the fights and every shot itself
		t += STEP
		if until.is_valid() and bool(until.call()):
			return


func test_the_klingon_model_is_baked_from_its_sprite_s_design() -> void:
	var mesh := StarshipModel.model_mesh(StarshipModel.KLINGON)
	assert_int(mesh.get_surface_count()).is_equal(1)
	var box := mesh.get_aabb()
	assert_float(box.size.z).is_greater(box.size.y)          # long and flat, the pod forward along −Z
	assert_float(box.size.z).is_less(StarshipModel.model_mesh().get_aabb().size.z)    # smaller than she is
	assert_float(box.position.z).is_less(-4.0)


func test_a_pass_runs_from_wholly_off_screen_to_wholly_off_screen() -> void:
	var sp := _showpiece(3)
	sp.summon("glide")
	for i in 6:
		var p := sp._plan()
		assert_bool(sp.off_screen(p.start, Showpiece.LENGTH * 0.62)).is_true()
		assert_bool(sp.off_screen(p.start + p.dir * p.length, Showpiece.LENGTH * 0.62)).is_true()
		assert_float(p.view_out).is_greater_equal(p.view_in)


func test_she_drops_out_of_warp_and_goes_to_warp_where_she_is_seen_whole() -> void:
	var sp := _showpiece(22)
	sp.summon("warp_in")
	var p := sp._plan()
	assert_str(p.kind).is_equal("warp_in")
	assert_bool(sp.wholly_on_screen(p.start + p.dir * p.arrive_s, Showpiece.LENGTH * 0.5)).is_true()
	sp.summon("warp_out")
	p = sp._plan()
	assert_str(p.kind).is_equal("warp_out")
	assert_bool(sp.wholly_on_screen(p.start + p.dir * p.leave_s, Showpiece.LENGTH * 0.5)).is_true()


func test_the_first_enemy_is_the_borg_and_the_cube_is_destroyed() -> void:
	var sp := _showpiece(3)
	var met := [false, false]
	_run(sp, 60.0, func() -> bool:
		if sp.fight is CubeFight:
			met[0] = true
			met[1] = met[1] or not (sp.fight as CubeFight).alive
		return met[0] and sp.fight == null)
	assert_bool(met[0]).is_true()
	assert_bool(met[1]).is_true()
	assert_object(sp.fight).is_null()


func test_a_summoned_klingon_decloaks_fights_and_breaks_up() -> void:
	var sp := _showpiece(7)
	sp.summon("klingon")
	var seen: Array = [null, false]
	_run(sp, 60.0, func() -> bool:
		if sp.fight is KlingonFight:
			seen[0] = sp.fight
			if (sp.fight as KlingonFight).t < 0.5:
				seen[1] = (sp.fight as KlingonFight).model.cloak > 0.5    # it comes out of its cloak
		return seen[0] != null and sp.fight == null)
	assert_object(seen[0]).is_not_null()
	assert_bool(seen[1]).is_true()
	assert_object(sp.fight).is_null()


func test_a_strike_ends_with_her_going_to_warp() -> void:
	var sp := _showpiece(7)
	sp.summon("strike")
	var gone := [false, false]
	_run(sp, 60.0, func() -> bool:
		if sp.fight is KlingonFight:
			gone[0] = true
		if gone[0] and sp.current != null and sp.current.kind == "strike" and sp.current.leave_t >= 0.0 \
				and sp.current.t > sp.current.leave_t + 1.6 and not sp.ship.visible:
			gone[1] = true                  # past the engines' build-up, and gone in the flash
		return gone[1])
	assert_bool(gone[0]).is_true()
	assert_bool(gone[1]).is_true()


func test_a_battle_on_the_command_line_goes_straight_in() -> void:
	for k: String in ["quick", "preset", "patrol", "script"]:
		assert_bool(k in Launch.STRAIGHT_IN).is_true()


func test_her_passes_keep_clear_of_the_title_and_the_menu() -> void:
	var sp := _showpiece(11)
	sp.keep_out = [Rect2(80, 40, 714, 101), Rect2(84, 140, 420, 257)]   # as the title screen lays them out
	var touching := 0
	var planned := 0
	for i in 120:
		var p := sp._plan()
		if p.foe == "":
			planned += 1
			touching += 1 if sp.covers(p) > 0.05 else 0
	assert_int(planned).is_greater(60)
	assert_int(touching).is_less_equal(planned / 25)    # random lines touch them more than half the time (58%)


func test_every_sound_the_showpiece_plays_is_one_the_game_has() -> void:
	var sp := _showpiece(3)
	var heard := {}
	sp.sound.connect(func(name: String, _at: Vector3, _level: float) -> void: heard[name] = true)
	sp.summon("borg")
	_run(sp, 40.0)
	sp.summon("klingon")
	_run(sp, 40.0)
	assert_int(heard.size()).is_greater(6)
	for n: String in heard:
		assert_bool(FileAccess.file_exists("res://sounds/%s.wav" % n)).override_failure_message(n).is_true()
