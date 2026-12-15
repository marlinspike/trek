"""Messages on a byte stream, framed the way language servers frame them [E].

Each message is a header, `Content-Length: <bytes>`, a blank line, then that many bytes of UTF-8 JSON. This is
the base protocol of the Language Server Protocol (microsoft.github.io/language-server-protocol, base protocol
0.9): proven, documented, readable in a log, and able to carry raw bytes later (audio) without a second channel.

    >>> data = frame({"jsonrpc": "2.0", "method": "orders.say", "params": {"text": "red alert"}})
    >>> data[:20]
    b'Content-Length: 69\\r\\n'
    >>> r = Reader()
    >>> r.feed(data[:9]), r.feed(data[9:])
    ([], [{'jsonrpc': '2.0', 'method': 'orders.say', 'params': {'text': 'red alert'}}])
"""

from __future__ import annotations

import json
from typing import Any

MAX_MESSAGE = 8 * 1024 * 1024     # [E] bytes: a full picture of the largest battle is ~140 KB; anything near this is wrong
MAX_HEADER = 1024                 # bytes of header before the blank line


class FrameError(ValueError):
    """The stream isn't framed messages: the connection can't be trusted to carry on."""


def frame(message: Any) -> bytes:
    """One message, framed."""
    body = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


class Reader:
    """Turns bytes, as they arrive in any pieces, into messages."""

    def __init__(self, limit: int = MAX_MESSAGE) -> None:
        self._buf = bytearray()
        self._need: int | None = None     # body length, once the header is read
        self.limit = limit

    def feed(self, data: bytes) -> list[Any]:
        """The messages completed by `data`. A body that isn't JSON comes out as a `BadMessage`, so the server
        can answer it; a broken header raises `FrameError`, since nothing after it can be found."""
        self._buf += data
        out: list[Any] = []
        while True:
            if self._need is None:
                end = self._buf.find(b"\r\n\r\n")
                if end < 0:
                    if len(self._buf) > MAX_HEADER:
                        raise FrameError("no end to the message header")
                    return out
                self._need = _length(bytes(self._buf[:end]), self.limit)
                del self._buf[:end + 4]
            if len(self._buf) < self._need:
                return out
            body = bytes(self._buf[:self._need])
            del self._buf[:self._need]
            self._need = None
            try:
                out.append(json.loads(body.decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError) as e:
                out.append(BadMessage(str(e)))


class BadMessage:
    """A framed body that wasn't JSON."""

    __slots__ = ("why",)

    def __init__(self, why: str) -> None:
        self.why = why

    def __repr__(self) -> str:
        return f"BadMessage({self.why!r})"


def _length(header: bytes, limit: int) -> int:
    length: int | None = None
    for line in header.split(b"\r\n"):
        name, sep, value = line.partition(b":")
        if not sep:
            raise FrameError(f"not a header line: {line[:40]!r}")
        if name.strip().lower() == b"content-length":
            try:
                length = int(value.strip())
            except ValueError:
                raise FrameError(f"Content-Length is not a number: {value[:20]!r}") from None
    if length is None:
        raise FrameError("no Content-Length header")
    if not 0 <= length <= limit:
        raise FrameError(f"a message of {length} bytes is more than the {limit} allowed")
    return length


__all__ = ["BadMessage", "FrameError", "MAX_MESSAGE", "Reader", "frame"]
