extends GdUnitTestSuite
## Push to talk (voice/voice_link.gd): which key, and that it does nothing while voice is off.


func _key(code: Key, where: KeyLocation, down := true) -> InputEventKey:
	var k := InputEventKey.new()
	k.keycode = code
	k.location = where
	k.pressed = down
	return k


func test_the_push_to_talk_key_is_the_one_the_settings_name() -> void:
	var v := VoiceLink.new()
	v.info = {"enabled": true, "key": "right alt"}
	assert_bool(v.is_key(_key(KEY_ALT, KEY_LOCATION_RIGHT))).is_true()
	assert_bool(v.is_key(_key(KEY_ALT, KEY_LOCATION_LEFT))).is_false()     # left Option still types
	v.info["key"] = "caps lock"
	assert_bool(v.is_key(_key(KEY_CAPSLOCK, KEY_LOCATION_UNSPECIFIED))).is_true()
	assert_bool(v.is_key(_key(KEY_ALT, KEY_LOCATION_RIGHT))).is_false()
	v.free()


func test_with_voice_off_the_key_is_an_ordinary_key() -> void:
	var v := VoiceLink.new()
	v.info = {"enabled": false, "key": "right alt"}
	assert_bool(v.key(_key(KEY_ALT, KEY_LOCATION_RIGHT))).is_false()
	assert_str(v.state).is_equal("idle")
	v.free()
