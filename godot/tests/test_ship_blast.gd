extends GdUnitTestSuite


func _art() -> Texture2D:
	var img := Image.create(64, 64, false, Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 0))
	img.fill_rect(Rect2i(8, 8, 48, 48), Color.WHITE)
	return ImageTexture.create_from_image(img)


func test_her_hull_is_torn_into_pieces_that_fly_apart() -> void:
	var b := ShipBlast.start(40.0, 3, _art(), 1.0, 30.0)
	var chunks: Array = b["chunks"]
	assert_that(chunks.size()).is_greater(8)
	var before := Vector2(float(chunks[0]["x"]), float(chunks[0]["y"])).length()
	ShipBlast.update(b, 0.5)
	assert_that(Vector2(float(chunks[0]["x"]), float(chunks[0]["y"])).length()).is_greater(before)


func test_without_art_there_are_no_pieces_but_still_the_fire() -> void:
	var b := ShipBlast.start(40.0, 3)
	assert_that((b["chunks"] as Array).size()).is_equal(0)
	assert_that((b["embers"] as Array).size()).is_equal(90)
	assert_that(float(ShipBlast.light(b, Vector2.ZERO, 1.0)[3])).is_greater(0.5)
	for i in 100:
		ShipBlast.update(b, 0.05)
	assert_that(float(b["t"])).is_greater_equal(ShipBlast.LIFE)
