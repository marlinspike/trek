class_name Framing
extends RefCounted
## Messages on the socket to the game, framed as language servers frame them (src/begin/remote/framing.py):
## a header `Content-Length: <bytes>`, a blank line, then that many bytes of UTF-8 JSON.

const MAX_MESSAGE := 8 * 1024 * 1024   # the game's own cap; anything bigger means the stream is broken
const MAX_HEADER := 1024
const _END := "\r\n\r\n"


## One message, ready to write.
static func encode(message: Dictionary) -> PackedByteArray:
	var body := JSON.stringify(message, "", false, true).to_utf8_buffer()
	return ("Content-Length: %d\r\n\r\n" % body.size()).to_utf8_buffer() + body


## Collects bytes as they arrive and hands back whole messages.
class Reader:
	extends RefCounted

	var _buf := PackedByteArray()
	## Set once the stream can't be trusted: the connection should be closed.
	var broken := ""

	## The messages completed by `data`, in order. A body that isn't a JSON object comes back as null, so the
	## caller can say so; a broken header sets `broken`.
	func feed(data: PackedByteArray) -> Array:
		var out: Array = []
		if broken != "":
			return out
		_buf.append_array(data)
		while true:
			var head_end := _find_end()
			if head_end < 0:
				if _buf.size() > MAX_HEADER:
					broken = "a header longer than %d bytes" % MAX_HEADER
				break
			var length := _length(_buf.slice(0, head_end).get_string_from_utf8())
			if length < 0 or length > MAX_MESSAGE:
				broken = "a header without a usable Content-Length"
				break
			var start := head_end + _END.length()
			if _buf.size() < start + length:
				break
			var parsed: Variant = JSON.parse_string(_buf.slice(start, start + length).get_string_from_utf8())
			out.append(parsed if parsed is Dictionary else null)
			_buf = _buf.slice(start + length)
		return out

	func _find_end() -> int:
		var limit := mini(_buf.size(), MAX_HEADER + _END.length())
		for i in range(limit - 3):
			if _buf[i] == 13 and _buf[i + 1] == 10 and _buf[i + 2] == 13 and _buf[i + 3] == 10:
				return i
		return -1

	static func _length(header: String) -> int:
		for line in header.split("\r\n"):
			var parts := line.split(":", true, 1)
			if parts.size() == 2 and parts[0].strip_edges().to_lower() == "content-length":
				var value := parts[1].strip_edges()
				return value.to_int() if value.is_valid_int() else -1
		return -1
