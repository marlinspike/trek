extends GdUnitTestSuite
## The ships' art comes from the game's own files, sized as the Pygame map sizes it.


func test_every_class_in_the_game_has_its_art_at_every_heading() -> void:
	var dir := Look.assets_dir().path_join("ships/fleet")
	var classes := {}
	for f in DirAccess.get_files_at(dir):
		if f.ends_with("-000.png"):
			classes[f.trim_suffix("-000.png").replace("-", ".")] = true
	for cls: String in Art.SHOWPIECES:
		classes[cls] = true
	assert_int(classes.size()).is_greater(20)
	for cls: String in classes:
		for h in range(0, 360, 30):
			assert_object(Art.sprite(cls, float(h) + 4.0)).override_failure_message("%s at %d" % [cls, h]).is_not_null()


func test_sizes_match_the_pygame_map() -> void:
	assert_float(Art.art_px(330.0)).is_equal(4.0)              # fleet_art.art_px
	assert_float(Art.hull_k(330.0, 0.01)).is_equal(0.3)        # never below 30 pixels on the map
	assert_float(Art.hull_k(330.0, 1.0)).is_equal(3.3)


func test_a_faint_wash_is_as_faint_as_pygame_s_over_the_dark_map() -> void:
	# the map blends in linear light: Pygame's 18/255 over black is 7% of the colour; so is this, once shown
	var w := Look.wash(Look.GOOD, 18.0 / 255.0)
	assert_float(pow(w.a, 1.0 / 2.2)).is_equal_approx(18.0 / 255.0, 0.0001)
	assert_float(w.a).is_less(0.01)
	assert_float(Look.wash(Look.GOOD, 1.0).a).is_equal(1.0)


func test_the_warp_scenes_enterprise_is_the_baked_heavy_cruiser() -> void:
	var mesh := StarshipModel.model_mesh()
	assert_int(mesh.get_surface_count()).is_equal(1)
	var box := mesh.get_aabb()
	assert_float(box.size.z).is_greater(box.size.x)          # longer than she is wide, forward along −Z
	assert_float(box.size.x).is_greater(box.size.y)          # wider than she is tall
	assert_float(box.position.z).is_less(-6.0)               # the saucer leads
