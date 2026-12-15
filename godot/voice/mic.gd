class_name Mic
extends Node
## Push to talk: the microphone, kept from the moment the key goes down until it comes up (ui/microphone.py).
##
## Godot hears the microphone through a player on a bus of its own, where a capture effect takes the sound and the
## bus is turned all the way down, so the captain never hears themselves. `stop` returns the recording as a 16 kHz
## mono WAV, or nothing if it was a slip of the finger. The first time, the computer asks whether the game may use
## the microphone.

const MAX_SECONDS := 15.0         # a held key never records more than this
const MIN_SECONDS := 0.35         # shorter than this was a slip of the finger
const BUS := "Mic"

var level := 0.0                  # 0 to 1, for the meter
var listening := false
var error := ""                   # why the last recording came to nothing

var _player: AudioStreamPlayer
var _capture: AudioEffectCapture
var _frames := PackedVector2Array()


func _ready() -> void:
	var i := AudioServer.get_bus_index(BUS)
	if i < 0:
		AudioServer.add_bus()
		i = AudioServer.bus_count - 1
		AudioServer.set_bus_name(i, BUS)
	AudioServer.set_bus_volume_db(i, -80.0)       # heard by the capture, never played back
	_capture = AudioEffectCapture.new()
	_capture.buffer_length = 0.5
	AudioServer.add_bus_effect(i, _capture)
	_player = AudioStreamPlayer.new()
	_player.stream = AudioStreamMicrophone.new()
	_player.bus = BUS
	add_child(_player)


func start() -> bool:
	error = ""
	if not ProjectSettings.get_setting("audio/driver/enable_input", false):
		error = "The microphone is off in this build."
		return false
	_frames.clear()
	_capture.clear_buffer()
	_player.play()
	listening = true
	level = 0.0
	return true


func _process(_delta: float) -> void:
	if listening:
		_take()


func _take() -> void:
	var n := _capture.get_frames_available()
	if n <= 0:
		return
	var got := _capture.get_buffer(n)
	level = Wav.level(got)
	var room := int(MAX_SECONDS * AudioServer.get_mix_rate()) - _frames.size()
	if room > 0:
		_frames.append_array(got if got.size() <= room else got.slice(0, room))


func seconds() -> float:
	return _frames.size() / AudioServer.get_mix_rate()


## The recording as a WAV, or empty (and `error` says why).
func stop() -> PackedByteArray:
	if not listening:
		return PackedByteArray()
	_take()
	_player.stop()
	listening = false
	level = 0.0
	if _frames.is_empty():
		error = "The microphone gave nothing: is the game allowed to use it (System Settings, Privacy, Microphone)?"
		return PackedByteArray()
	if seconds() < MIN_SECONDS:
		return PackedByteArray()
	var wav := Wav.encode(Wav.to_mono(_frames, AudioServer.get_mix_rate()))
	_frames.clear()
	return wav
