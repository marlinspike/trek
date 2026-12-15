extends GdUnitTestSuite
## The link takes the game's call only with the right password, and hears it go.


func _connect(link: GameLink) -> StreamPeerTCP:
	var port := int(str(link.game_env()["BEGIN_SCREEN"]).split(":")[1])
	var peer := StreamPeerTCP.new()
	peer.connect_to_host("127.0.0.1", port)
	return peer


func _pump(link: GameLink, peer: StreamPeerTCP, frames := 20) -> void:
	for i in frames:
		peer.poll()
		link._process(0.016)
		await get_tree().process_frame


func test_a_caller_without_the_password_is_refused() -> void:
	var link: GameLink = auto_free(GameLink.new())
	add_child(link)
	var why := []
	link.closed.connect(func(w: String) -> void: why.append(w))
	assert_bool(link.listen()).is_true()
	var peer := _connect(link)
	await _pump(link, peer)
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "method": "server.hello", "params": {"token": "guess"}}))
	await _pump(link, peer)
	assert_str(link.state).is_equal("closed")
	assert_array(why).has_size(1)
	assert_str(why[0]).contains("password")


func test_a_game_speaking_another_protocol_is_refused() -> void:
	var link: GameLink = auto_free(GameLink.new())
	add_child(link)
	var why := []
	link.closed.connect(func(w: String) -> void: why.append(w))
	link.listen()
	var token: String = link.game_env()["BEGIN_TOKEN"]
	var peer := _connect(link)
	await _pump(link, peer)
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "method": "server.hello", "params": {"token": token, "protocol": 1}}))
	await _pump(link, peer)
	assert_str(link.state).is_equal("closed")
	assert_str(why[0]).contains("protocol")


func test_the_game_s_call_is_taken_and_its_picture_rebuilt_and_its_end_heard() -> void:
	var link: GameLink = auto_free(GameLink.new())
	add_child(link)
	var why := []
	link.closed.connect(func(w: String) -> void: why.append(w))
	link.listen()
	var token: String = link.game_env()["BEGIN_TOKEN"]
	var peer := _connect(link)
	await _pump(link, peer)
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "method": "server.hello", "params": {"token": token, "protocol": GameLink.PROTOCOL}}))
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "method": "battle.picture",
		"params": {"tick": 1, "full": {"tick": 1, "own": {"1": {"x": 0.0}}}}}))
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "method": "battle.picture",
		"params": {"tick": 2, "changes": {"tick": 2, "own": {"1": {"x": 5.0}}}}}))
	await _pump(link, peer)
	assert_str(link.state).is_equal("connected")
	assert_dict(link.picture).is_equal({"tick": 2.0, "own": {"1": {"x": 5.0}}})   # JSON numbers arrive as floats
	var answers := []
	link.request("orders.say", {"text": "red alert"}, func(r: Variant, e: Dictionary) -> void: answers.append([r, e]))
	await _pump(link, peer)
	var sent := Framing.Reader.new().feed(peer.get_partial_data(peer.get_available_bytes())[1])
	assert_str(sent[0]["method"]).is_equal("orders.say")
	peer.put_data(Framing.encode({"jsonrpc": "2.0", "id": sent[0]["id"], "result": null}))
	await _pump(link, peer)
	assert_array(answers).is_equal([[null, {}]])
	peer.disconnect_from_host()
	await _pump(link, peer)
	assert_str(link.state).is_equal("closed")
	assert_str(why[0]).contains("ended")
