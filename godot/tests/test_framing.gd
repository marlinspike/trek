extends GdUnitTestSuite
## Framing must read exactly what the game writes (src/begin/remote/framing.py).


func test_a_message_round_trips_and_matches_the_game_s_header() -> void:
	var data := Framing.encode({"jsonrpc": "2.0", "method": "orders.say", "params": {"text": "red alert"}})
	# the game's own doctest: this message is 69 bytes of body
	assert_str(data.slice(0, 20).get_string_from_utf8()).is_equal("Content-Length: 69\r\n")
	var r := Framing.Reader.new()
	var got := r.feed(data)
	assert_int(got.size()).is_equal(1)
	assert_dict(got[0]).is_equal({"jsonrpc": "2.0", "method": "orders.say", "params": {"text": "red alert"}})


func test_messages_split_anywhere_and_run_together_come_out_whole() -> void:
	var data := Framing.encode({"n": 1}) + Framing.encode({"n": 2}) + Framing.encode({"text": "é ✦"})
	for cut in range(1, data.size()):
		var r := Framing.Reader.new()
		var got := r.feed(data.slice(0, cut)) + r.feed(data.slice(cut))
		assert_int(got.size()).is_equal(3)
		assert_dict(got[2]).is_equal({"text": "é ✦"})


func test_a_body_that_is_not_an_object_comes_back_as_null() -> void:
	var body := "[1, 2]".to_utf8_buffer()
	var r := Framing.Reader.new()
	var got := r.feed(("Content-Length: %d\r\n\r\n" % body.size()).to_utf8_buffer() + body)
	assert_array(got).is_equal([null])
	assert_str(r.broken).is_empty()


func test_a_broken_header_breaks_the_stream() -> void:
	var r := Framing.Reader.new()
	r.feed("Content-Length: lots\r\n\r\n{}".to_utf8_buffer())
	assert_str(r.broken).is_not_empty()
	var long := Framing.Reader.new()
	long.feed(("x".repeat(2000)).to_utf8_buffer())
	assert_str(long.broken).is_not_empty()
