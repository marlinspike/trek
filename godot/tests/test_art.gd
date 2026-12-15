extends GdUnitTestSuite
## The ships' art comes from the game's own files, sized as the Pygame map sizes it.


func test_every_class_in_the_game_has_its_art_at_every_heading() -> void:
	var dir := Look.assets_dir().path_join("ships/fleet")
	var classes := {}
	for f in DirAccess.get_files_at(dir):
		if f.ends_with("-000.png"):
			classes[f.trim_suffix("-000.png").replace("-", ".")] = true
	classes[Art.SHOWPIECE] = true
	assert_int(classes.size()).is_greater(20)
	for cls: String in classes:
		for h in range(0, 360, 30):
			assert_object(Art.sprite(cls, float(h) + 4.0)).override_failure_message("%s at %d" % [cls, h]).is_not_null()


func test_sizes_match_the_pygame_map() -> void:
	assert_float(Art.art_px(330.0)).is_equal(4.0)              # fleet_art.art_px
	assert_float(Art.hull_k(330.0, 0.01)).is_equal(0.3)        # never below 30 pixels on the map
	assert_float(Art.hull_k(330.0, 1.0)).is_equal(3.3)
