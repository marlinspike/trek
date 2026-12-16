"""Voice through the game server (remote/voice.py): spoken orders heard for a screen in another program, the
officers' voices played by it, and `speak`/`voice` at the console answered by the server."""

from __future__ import annotations

import base64
import io
import socket
import threading
import time
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from begin.remote import voice as rv
from begin.remote.client import Client, ServerError
from begin.remote.server import Server, open_battle
from begin.session.news import Notice, Request, Voice
from begin.settings import Settings
from begin.speech.casting import VoiceInfo
from begin.speech.engines import Spoken
from begin.voice.engines import VoiceError


def _wav(seconds: float = 0.5) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * int(16000 * seconds))
    return out.getvalue()


class Ear:
    """An engine that hears what it is told to."""

    def __init__(self, text: str = "red alert", fail: Exception | None = None) -> None:
        self.text, self.fail = text, fail
        self.hints: list[str] = []
        self.heard: list[bytes] = []

    def ready(self) -> str | None:
        return None

    def transcribe(self, wav: bytes, hints: list[str]) -> str:
        self.heard.append(wav)
        self.hints = hints
        if self.fail is not None:
            raise self.fail
        return f"  {self.text} "


class Piperish:
    """A speech engine that, like Piper, makes a WAV and hands it to the screen to play."""
    kind, title = "piper", "Piper"

    def __init__(self) -> None:
        self.play: Any = None
        self.spoken: list[str] = []

    def problem(self) -> str | None:
        return None

    def voices(self) -> list[VoiceInfo]:
        return []

    def speak(self, line: Spoken) -> None:
        self.spoken.append(line.text)
        self.play(_wav(0.2), line.volume)

    def stop(self) -> None:
        pass

    def close(self) -> None:
        pass


def _until(desk: rv.VoiceDesk, name: str, timeout: float = 5.0) -> list[tuple[str, Any]]:
    got: list[tuple[str, Any]] = []
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        got += desk.take()
        if any(n == name for n, _ in got):
            return got
        time.sleep(0.01)
    raise AssertionError(f"no {name} in {got}")


# ------------------------------------------------------------------ the recording


def test_a_recording_must_be_a_wav_in_base64() -> None:
    assert rv.decode_wav(base64.b64encode(_wav()).decode()) == _wav()
    for bad, why in ((None, "base64 WAV"), ("not base64!", "not base64"),
                     (base64.b64encode(b"RIFFjunk").decode(), "not a WAV"),
                     (base64.b64encode(_wav(0)).decode(), "empty")):
        with pytest.raises(rv.VoiceError400, match=why):
            rv.decode_wav(bad)
    assert rv.wav_seconds(_wav(1.5)) == pytest.approx(1.5)


# ------------------------------------------------------------------ hearing


def test_the_engine_hears_on_its_own_thread_and_the_screen_is_told() -> None:
    desk = rv.VoiceDesk(Settings())
    ear = Ear("fire phasers")
    desk.hear(_wav(), "order", ["Enterprise"], engine=ear)
    (name, params), = [x for x in _until(desk, "voice.heard") if x[0] == "voice.heard"]
    assert params["kind"] == "order" and params["text"] == "fire phasers" and params["seconds"] >= 0
    assert ear.hints == ["Enterprise"]
    desk.hear(_wav(), "order", [], engine=Ear(fail=VoiceError("No speech recognised.")))
    heard = dict(_until(desk, "voice.heard"))["voice.heard"]
    assert heard == {"kind": "error", "text": "No speech recognised.", "seconds": 0.0}
    desk.hear(_wav(), "test", [], engine=Ear(fail=RuntimeError("boom")))
    assert dict(_until(desk, "voice.heard"))["voice.heard"]["text"] == "RuntimeError: boom"


def test_ready_says_the_key_and_what_the_engine_lacks() -> None:
    s = Settings(voice={"engine": "whisper-server", "key": "right ctrl"})
    r = rv.VoiceDesk(s).ready()
    assert r["enabled"] and r["engine"] == "whisper-server" and r["key"] == "right ctrl"
    assert r["listen"] == rv.TEST_SECONDS
    s.voice = {"enabled": False}
    assert rv.VoiceDesk(s).ready()["problem"] == "Voice is off."


# ------------------------------------------------------------------ speaking


def test_voices_are_off_by_default_and_mute_hushes_them() -> None:
    eng = Piperish()
    desk = rv.VoiceDesk(Settings(), engine=eng)
    eng.play = desk._play
    desk.news(Voice("Spock", "Shields at forty percent.", officer="Spock"))
    time.sleep(0.2)
    assert eng.spoken == [] and desk.take() == []
    desk.settings.speech = {"enabled": True, "speak": "all", "version": 2}
    desk.mute(True)
    desk.news(Voice("Spock", "Shields at forty percent.", officer="Spock"))
    time.sleep(0.2)
    assert eng.spoken == []
    desk.close()


def test_piper_lines_go_to_the_screen_to_play_and_warnings_and_proposals_are_said() -> None:
    eng = Piperish()
    desk = rv.VoiceDesk(Settings(speech={"enabled": True, "speak": "all", "version": 2}), engine=eng)
    eng.play = desk._play
    desk.news(Notice("Hull breach on deck four.", tone="alert"))
    said = dict(_until(desk, "voice.say"))["voice.say"]
    assert rv.wav_seconds(base64.b64decode(said["audio"])) == pytest.approx(0.2)
    assert 0.0 <= said["volume"] <= 1.0 and said["seconds"] == pytest.approx(0.2)
    desk.news(Notice("Nothing to say aloud.", tone="dim"))

    class P:
        text, officer, urgent = "Recommend we come about.", "Sulu", False
    p = P()
    desk.proposal(p)
    desk.proposal(p)                    # the same proposal is said once
    time.sleep(1.0)
    assert eng.spoken.count("Recommend we come about.") == 1
    assert "Nothing to say aloud." not in eng.spoken
    desk.close()


# ------------------------------------------------------------------ `speak ...` and `voice ...`


def test_speak_and_voice_at_the_console_change_and_save_the_settings() -> None:
    saved: list[int] = []
    s = Settings()
    desk = rv.VoiceDesk(s, lambda: saved.append(1), engine=Piperish())
    assert desk.request(Request("speak", "on"))
    assert s.speech["enabled"] is True and saved == [1]
    (name, note), = desk.take()
    assert name == "voice.note" and note["tone"] == "dim" and note["text"].startswith("Officers' voices")
    desk.request(Request("speak", "volume 40"))
    assert s.speech["volume"] == pytest.approx(0.4)
    notes = [p for n, p in desk.take() if n == "voice.note"]
    assert notes[-1]["text"].startswith("Officers' voices:") and "volume 40" in notes[-1]["text"]
    desk.request(Request("speak", "nonsense"))
    assert desk.take()[-1][1]["tone"] == "caution"
    desk.request(Request("voice", "key right ctrl"))
    got = dict(desk.take())
    assert s.voice["key"] == "right ctrl" and got["voice.ready"]["key"] == "right ctrl"
    assert "Hold Right Ctrl" in got["voice.note"]["text"]
    desk.request(Request("voice", "test"))
    assert dict(desk.take())["voice.listen"] == {"seconds": rv.TEST_SECONDS}
    assert not desk.request(Request("range", "in"))          # the screen's own
    assert len(saved) == 3
    desk.close()



def test_the_bridge_voices_page_reads_and_changes_the_speech_settings() -> None:
    saved: list[int] = []
    s = Settings()
    desk = rv.VoiceDesk(s, lambda: saved.append(1), engine=Piperish())
    assert desk.request(Request("speak", None))
    assert desk.take() == [("voice.page", {})]          # `speak` alone opens the page, as on Pygame
    page: Any = rv.VOICE["speech.page"].handler(desk, None, {})
    assert page["enabled"] is False and page["engine"] == "Piper" and page["problem"] is None
    assert [m["mode"] for m in page["modes"]] == ["all", "orders", "urgent"]
    parts = {r["part"] for r in page["officers"] + page["races"]}
    assert "computer" in parts and all(not r["mine"] for r in page["officers"])
    page = rv.VOICE["speech.set"].handler(desk, None, {"enabled": True, "speak": "urgent", "volume": 0.5})
    assert page["enabled"] is True and page["speak"] == "urgent" and s.speech["volume"] == 0.5 and saved
    for bad in ({"volume": 2.0}, {"speak": "never"}, {"loud": True}):
        with pytest.raises(rv.ParamError):
            rv.VOICE["speech.set"].handler(desk, None, bad)
    with pytest.raises(rv.ParamError):
        rv.VOICE["speech.recast"].handler(desk, None, {"part": "nobody", "step": 1})
    rv.VOICE["speech.uncast"].handler(desk, None, {"part": "computer"})
    desk.close()


# ------------------------------------------------------------------ through the socket


@contextmanager
def _served(session: bool = True) -> Iterator[tuple[Server, Client]]:
    start = {"preset": "dreadnought-duel", "difficulty": "captain"}
    server = Server(open_battle(start) if session else None, start, lockstep=True, heartbeat=3.0)
    a, b = socket.socketpair()
    server.attach(a)
    c = Client(b)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        c.wait_hello()
        yield server, c
    finally:
        c.close()
        t.join(5)


def _notice(c: Client, name: str, timeout: float = 5.0) -> Any:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for m in c.take_inbox():
            if m.get("method") == name:
                return m["params"]
        c.pump(0.05)
        if c.battle is not None:
            c.step(0.05)               # the lockstep server tells the screens at its updates
        else:
            c.call("screen.alive")
    raise AssertionError(f"no {name}")


def test_a_spoken_order_through_the_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    ear = Ear("red alert")
    monkeypatch.setattr(rv, "make_engine", lambda v: ear)
    with _served() as (server, c):
        audio = base64.b64encode(_wav(1.0)).decode()
        assert c.call("voice.hear", audio=audio) == {"seconds": 1.0}
        assert _notice(c, "voice.heard")["text"] == "red alert"
        assert "Enterprise" in " ".join(ear.hints)
        with pytest.raises(ServerError) as e:
            c.call("voice.hear", audio="nope")
        assert e.value.code == -32602
        with pytest.raises(ServerError):
            c.call("voice.hear", audio=audio, kind="shout")
        c.call("speech.mute", muted=True)
        assert server.voice.muted
        c.say("speak on")                          # the console's `speak`: the server answers it
        assert _notice(c, "voice.note")["text"].startswith("Officers' voices")


def test_voice_works_before_any_battle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rv, "make_engine", lambda v: Ear("engage"))
    with _served(session=False) as (server, c):
        assert c.call("voice.ready")["key"] == "right alt"
        c.call("voice.hear", audio=base64.b64encode(_wav()).decode(), kind="test")
        assert _notice(c, "voice.heard") == {"kind": "test", "text": "engage", "seconds": pytest.approx(0, abs=1)}
