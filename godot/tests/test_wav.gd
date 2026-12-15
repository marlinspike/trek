extends GdUnitTestSuite
## The mic's recording as the speech engines want it (voice/wav.gd).


func _tone(seconds: float, rate: int, hz: float) -> PackedVector2Array:
	var out := PackedVector2Array()
	for i in int(seconds * rate):
		var v := 0.5 * sin(TAU * hz * i / float(rate))
		out.append(Vector2(v, v))
	return out


func test_48_khz_stereo_becomes_16_khz_mono_of_the_same_length() -> void:
	var mono := Wav.to_mono(_tone(1.5, 48000, 440.0), 48000.0)
	assert_int(mono.size()).is_equal(24000)
	var mono44 := Wav.to_mono(_tone(1.0, 44100, 440.0), 44100.0)
	assert_int(mono44.size()).is_equal(16000)
	var peak := 0.0
	for v in mono:
		peak = maxf(peak, absf(v))
	assert_float(peak).is_between(0.45, 0.5)          # a speech-band tone comes through at its own loudness


func test_a_tone_above_8_khz_is_mostly_gone() -> void:
	var mono := Wav.to_mono(_tone(0.5, 48000, 15000.0), 48000.0)
	var peak := 0.0
	for v in mono:
		peak = maxf(peak, absf(v))
	assert_float(peak).is_less(0.2)                   # averaging is the low-pass: no loud alias


func test_a_wav_written_reads_back() -> void:
	var samples := PackedFloat32Array([0.0, 0.5, -0.5, 1.0, -1.0])
	var wav := Wav.encode(samples)
	assert_int(wav.size()).is_equal(44 + 10)
	assert_str(wav.slice(0, 4).get_string_from_ascii()).is_equal("RIFF")
	var d := Wav.decode(wav)
	assert_int(int(d["rate"])).is_equal(16000)
	var frames: PackedVector2Array = d["frames"]
	assert_int(frames.size()).is_equal(5)
	assert_float(frames[1].x).is_equal_approx(0.5, 0.001)
	assert_float(frames[4].y).is_equal_approx(-1.0, 0.001)
	assert_float(Wav.seconds(Wav.encode(PackedFloat32Array(range(8000))))).is_equal_approx(0.5, 0.001)
	assert_dict(Wav.decode(PackedByteArray([1, 2, 3]))).is_empty()


func test_level_is_loudness_from_0_to_1() -> void:
	assert_float(Wav.level(PackedVector2Array())).is_equal(0.0)
	assert_float(Wav.level(_tone(0.1, 16000, 300.0))).is_equal(1.0)
	assert_float(Wav.level(PackedVector2Array([Vector2(0.01, 0.01), Vector2(0.01, 0.01)]))).is_between(0.05, 0.06)


func test_an_officers_line_from_the_game_plays_as_a_stream() -> void:
	var stream := AudioStreamWAV.load_from_buffer(Wav.encode(Wav.to_mono(_tone(0.75, 48000, 220.0), 48000.0)))
	assert_object(stream).is_not_null()
	assert_float(stream.get_length()).is_equal_approx(0.75, 0.01)
