class_name Wav
extends RefCounted
## Sound as the game's speech engines want it: 16 kHz mono 16-bit WAV (ui/microphone.py records the same).
##
## The microphone comes to Godot as stereo frames at the mix rate (44.1 or 48 kHz); `to_mono` averages each
## sixteen-thousandth of a second of them into one sample (averaging is also the low-pass a drop in rate needs),
## and `encode` writes the WAV. `decode` reads one back as frames, for the pressure test's recordings.

const RATE := 16000


static func to_mono(frames: PackedVector2Array, from_rate: float, to_rate: int = RATE) -> PackedFloat32Array:
	var out := PackedFloat32Array()
	if frames.is_empty() or from_rate <= 0.0:
		return out
	var step := from_rate / float(to_rate)
	var n := int(floor(frames.size() / step))
	out.resize(n)
	for j in n:
		var a := int(floor(j * step))
		var b := maxi(a + 1, mini(frames.size(), int(floor((j + 1) * step))))
		var sum := 0.0
		for i in range(a, b):
			sum += (frames[i].x + frames[i].y) * 0.5
		out[j] = sum / float(b - a)
	return out


static func encode(samples: PackedFloat32Array, rate: int = RATE) -> PackedByteArray:
	var data := samples.size() * 2
	var out := PackedByteArray()
	out.resize(44 + data)
	out.encode_u32(0, 0x46464952)          # "RIFF"
	out.encode_u32(4, 36 + data)
	out.encode_u32(8, 0x45564157)          # "WAVE"
	out.encode_u32(12, 0x20746d66)         # "fmt "
	out.encode_u32(16, 16)
	out.encode_u16(20, 1)                  # PCM
	out.encode_u16(22, 1)                  # mono
	out.encode_u32(24, rate)
	out.encode_u32(28, rate * 2)
	out.encode_u16(32, 2)
	out.encode_u16(34, 16)
	out.encode_u32(36, 0x61746164)         # "data"
	out.encode_u32(40, data)
	for i in samples.size():
		out.encode_s16(44 + i * 2, clampi(int(round(samples[i] * 32767.0)), -32768, 32767))
	return out


## A PCM WAV's frames (mono comes back as the same value in both channels) and its rate, or {} if it isn't one.
static func decode(wav: PackedByteArray) -> Dictionary:
	if wav.size() < 44 or wav.decode_u32(0) != 0x46464952 or wav.decode_u32(8) != 0x45564157:
		return {}
	var at := 12
	var channels := 0
	var rate := 0
	var bits := 0
	while at + 8 <= wav.size():
		var id := wav.decode_u32(at)
		var size := wav.decode_u32(at + 4)
		if id == 0x20746d66:
			if wav.decode_u16(at + 8) != 1:
				return {}                      # not plain PCM
			channels = wav.decode_u16(at + 10)
			rate = wav.decode_u32(at + 12)
			bits = wav.decode_u16(at + 22)
		elif id == 0x61746164:
			if bits != 16 or channels < 1:
				return {}
			var frames := PackedVector2Array()
			var count := mini(size, wav.size() - at - 8) / (2 * channels)
			frames.resize(count)
			for i in count:
				var p := at + 8 + i * 2 * channels
				var l := wav.decode_s16(p) / 32768.0
				var r := wav.decode_s16(p + 2) / 32768.0 if channels > 1 else l
				frames[i] = Vector2(l, r)
			return {"frames": frames, "rate": rate}
		at += 8 + size + (size & 1)
	return {}


static func seconds(wav: PackedByteArray) -> float:
	var d := decode(wav)
	return 0.0 if d.is_empty() else (d["frames"] as PackedVector2Array).size() / float(d["rate"])


## How loud, 0 to 1, for the mic's meter (ui/microphone.py's `level`).
static func level(frames: PackedVector2Array) -> float:
	if frames.is_empty():
		return 0.0
	var sum := 0.0
	var n := 0
	for i in range(0, frames.size(), 4):
		var v := (frames[i].x + frames[i].y) * 0.5
		sum += v * v
		n += 1
	return minf(1.0, sqrt(sum / n) * 32768.0 / 6000.0)
