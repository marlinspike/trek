"""Voice through the game server: the captain's spoken orders heard, and the officers' voices spoken [E].

A screen that isn't Python can't run the speech engines, so the server does it for it, exactly as the Pygame
screen does in-process (`ui/battle/voice.py` and `ui/battle/speech.py`):

- `voice.hear {audio, kind}`: the screen recorded the captain (push to talk) and sends the recording, a 16 kHz
  mono WAV in base64. The engine the Voice settings choose hears it on a thread of its own, with the battle's
  names as hints, and the screen is told `voice.heard {kind, text, seconds}` (or `{kind: "error", text}`). What
  to do with the words stays with the screen, as on the Pygame screen: it asks `orders.understood`, then runs
  them with `orders.say` (so they are journaled like any order) or leaves them in the order line to be fixed.
- The officers' voices: every `Voice` line in the news, each new proposal, and every warning the computer flashes
  go to a `Speaker`, which decides from the Speech settings what is heard (off by default). The system voices
  (`say` on a Mac and the like) speak on this computer by themselves; Piper's voices are files, so the server
  sends each as `voice.say {audio, volume, seconds}` for the screen to play, and `voice.hush` to cut one short.
- `speech.mute {muted}`: the screen's mute (M) hushes the bridge too.
- `speak ...` and `voice ...` typed (or said) at the console are the screen's on the Pygame screen; here the server
  answers them itself, since it keeps the settings and the voices: it changes and saves the settings as the Pygame
  screen does (speech/commands.py, voice/commands.py) and tells the screen `voice.note {text, tone}` for its log,
  `voice.ready {...}` when the push-to-talk key or engine changed, and `voice.listen {seconds}` for `voice test`.

Nothing here blocks the server: engines run on their own threads and hand their results back through a queue the
server drains each time round its loop.
"""

from __future__ import annotations

import base64
import binascii
import io
import queue
import threading
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..session.news import News, Notice, Request, Voice
from ..settings import Settings
from ..speech import CAST, OFFICERS, RACES, SPEAK, SPEAK_TITLES, choices
from ..speech.commands import SPEAK_HELP, speech_command, speech_summary
from ..speech.settings import RATE_MAX, RATE_MIN, SpeechSettings
from ..speech.speaker import Speaker
from ..voice.commands import VOICE_HELP, voice_command, voice_summary
from ..voice.engines import VoiceError, download_model, make_engine
from ..voice.heard import as_typed
from ..voice.heard import hints as heard_hints
from ..voice.settings import VoiceSettings
from .methods import ParamError

JSON = Any
MAX_AUDIO = 2_000_000          # bytes of WAV: 15 s of 16 kHz mono 16-bit is under 500 KB
KINDS = ("order", "test")
SPOKEN_TONES = ("caution", "alert")      # a Notice in these tones is a warning the computer says aloud
TEST_SECONDS = 3.0                       # `voice test` listens this long (ui/battle/voice.py)


class VoiceError400(ValueError):
    """A recording the server won't take: not base64, not a WAV, too long."""


def decode_wav(audio: object) -> bytes:
    """The recording a screen sent: base64 of a WAV, checked enough to be sure it is one."""
    if not isinstance(audio, str):
        raise VoiceError400("'audio' must be a base64 WAV")
    try:
        data = base64.b64decode(audio, validate=True)
    except (binascii.Error, ValueError):
        raise VoiceError400("'audio' is not base64") from None
    if len(data) > MAX_AUDIO:
        raise VoiceError400("the recording is too long")
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            if w.getnframes() == 0:
                raise VoiceError400("the recording is empty")
    except (wave.Error, EOFError):
        raise VoiceError400("'audio' is not a WAV") from None
    return data


def wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (wave.Error, EOFError):
        return 0.0


def hints(session: Any) -> list[str]:
    """What an engine should expect to hear: our ships, the contacts we know, the officers, then the bridge's own
    words (as the Pygame screen's `_voice_hints`; voice/heard.py)."""
    obs = session.obs
    names = [s.name for s in obs.own_ships()]
    names += [c.label.split(" (")[0] for c in obs.contacts().values() if c.identified]
    names += [o.name for o in session.officers().values()]
    return heard_hints(names)


class VoiceDesk:
    """The server's ear and voice. `settings` is the game's (its `voice` and `speech` groups are read afresh each
    time: Settings or a screen may have replaced them) and `save` keeps them; `notices` are taken by the server and
    sent to every screen."""

    def __init__(self, settings: Settings, save: Callable[[], None] = lambda: None, engine: Any = None) -> None:
        self.settings = settings
        self._save = save
        self.notices: queue.Queue[tuple[str, JSON]] = queue.Queue()
        self.muted = False
        self._stop_line = threading.Event()
        self.speaker = Speaker(dict(settings.speech), self._play, self._stop_play, engine=engine)
        self._proposal: object = None

    @property
    def vset(self) -> VoiceSettings:
        return VoiceSettings.from_dict(self.settings.voice)

    # ------------------------------------------------------------ hearing

    def hear(self, wav: bytes, kind: str, names: list[str], engine: Any = None) -> None:
        """Hear a recording on a thread; `voice.heard` follows. `engine` replaces the settings' choice (tests)."""
        eng = engine if engine is not None else make_engine(self.vset)
        started = time.monotonic()

        def work() -> None:
            try:
                text = as_typed(eng.transcribe(wav, names))
                self.notices.put(("voice.heard", {"kind": kind, "text": text.strip(),
                                                  "seconds": round(time.monotonic() - started, 2)}))
            except VoiceError as e:
                self.notices.put(("voice.heard", {"kind": "error", "text": str(e), "seconds": 0.0}))
            except Exception as e:  # noqa: BLE001 - an engine failing must never stop a battle
                self.notices.put(("voice.heard", {"kind": "error", "text": f"{type(e).__name__}: {e}",
                                                  "seconds": 0.0}))

        threading.Thread(target=work, daemon=True, name="voice-hear").start()

    def ready(self) -> JSON:
        """Whether the chosen engine can hear now, and the push-to-talk key: for the screen's mic."""
        v = self.vset
        return {"enabled": v.enabled, "engine": v.engine, "key": v.key, "listen": TEST_SECONDS,
                "problem": make_engine(v).ready() if v.enabled else "Voice is off."}

    # ------------------------------------------------------------ `speak ...` and `voice ...`

    def request(self, item: Request) -> bool:
        """A console order that is the screen's on the Pygame screen. True when it was one of the voice's."""
        if item.name == "speak":
            self._speak_command(item.value)
        elif item.name == "voice":
            self._voice_command(item.value)
        else:
            return False
        return True

    def _note(self, text: str, tone: str = "dim") -> None:
        self.notices.put(("voice.note", {"text": text, "tone": tone}))

    def _speak_command(self, val: object) -> None:
        s = SpeechSettings.from_dict(self.settings.speech)
        answer = speech_command(s, val)
        if answer.what == "page":
            self.notices.put(("voice.page", {}))      # `speak` alone: the Bridge voices page, as on Pygame
            return
        if answer.what == "hush":
            self.speaker.stop()
            return
        if answer.what == "hear":
            self._sync()
            self.speaker.hear(answer.part)
            return
        if answer.what == "help":
            self._note(SPEAK_HELP, "caution")
            return
        if answer.what == "saved":
            self.settings.speech = s.to_dict()
            self._save()
            self._sync()
            if not s.enabled:
                self.speaker.stop()
        self._note(speech_summary(s, self.speaker.problem() if s.enabled else None))   # also `speak` alone

    def _voice_command(self, val: object) -> None:
        v = self.vset
        answer = voice_command(v, val)
        if answer.what == "help":
            self._note(VOICE_HELP, "caution")
            return
        if answer.what == "test":
            self.notices.put(("voice.listen", {"seconds": TEST_SECONDS}))
            self._note(f"Listening for {TEST_SECONDS:g} seconds: say an order.")
            return
        if answer.what == "download":
            self._download(v.model)
            return
        if answer.what == "saved":
            self.settings.voice = v.to_dict()
            self._save()
            self.notices.put(("voice.ready", self.ready()))
        self._note(voice_summary(v, make_engine(v).ready() if v.enabled else None))

    def _download(self, name: str) -> None:
        self._note(f"Downloading the {name} model…")

        def work() -> None:
            try:
                path = download_model(name)
                self._note(f"The {name} model is ready ({path.stat().st_size / 1e6:.0f} MB).", "good")
                self.notices.put(("voice.ready", self.ready()))
            except VoiceError as e:
                self._note(str(e), "caution")

        threading.Thread(target=work, daemon=True, name="voice-download").start()

    # ------------------------------------------------------------ the Bridge voices page

    def page(self, session: Any) -> JSON:
        """What the Bridge voices page shows (ui/battle/speech.py `_speech_page`): the switches, and each part's voice."""
        self._sync()
        s = SpeechSettings.from_dict(self.settings.speech)
        sp = self.speaker

        def row(part: str) -> JSON:
            cast = CAST[part]
            name = session.officer_name(part) if session is not None and part in OFFICERS and part != "computer" \
                else cast.title
            return {"part": part, "name": name, "voice": sp.voice_for(part) or "default", "mine": part in s.cast,
                    "title": cast.title, "manner": cast.manner}

        return {"enabled": s.enabled, "speak": s.speak, "captains": s.captains, "volume": round(s.volume, 2),
                "rate": round(s.rate, 2), "engine": sp.engine.title if sp.engine is not None else "",
                "problem": sp.problem() if s.enabled else None,
                "modes": [{"mode": m, "title": SPEAK_TITLES[m]} for m in SPEAK], "rate_min": RATE_MIN,
                "rate_max": RATE_MAX, "officers": [row(p) for p in OFFICERS], "races": [row(p) for p in RACES]}

    def _keep(self, s: SpeechSettings) -> None:
        self.settings.speech = s.to_dict()
        self._save()
        self._sync()
        if not s.enabled:
            self.speaker.stop()

    def set(self, values: dict[str, Any]) -> None:
        s = SpeechSettings.from_dict(self.settings.speech)
        for k, v in values.items():
            setattr(s, k, v)
        self._keep(s)

    def recast(self, part: str, step: int) -> None:
        """The voice before or after this part's, from the voices that suit them; it says a line in it."""
        self._sync()
        voices = choices(part, self.speaker.voices())
        if not voices:
            return
        now = self.speaker.voice_for(part)
        i = voices.index(now) if now in voices else -1
        s = SpeechSettings.from_dict(self.settings.speech)
        s.cast[part] = voices[(i + step) % len(voices)]
        self._keep(s)
        self.speaker.hear(part)

    def uncast(self, part: str) -> None:
        s = SpeechSettings.from_dict(self.settings.speech)
        s.cast.pop(part, None)
        self._keep(s)
        self.speaker.hear(part)

    def hear_part(self, part: str) -> None:
        self._sync()
        self.speaker.hear(part)

    # ------------------------------------------------------------ speaking

    def _sync(self) -> None:
        store = self.settings.speech
        if store != self.speaker.store:
            self.speaker.store.clear()
            self.speaker.store.update(store)

    def say(self, text: str, officer: str | None = None, faction: str | None = None, kind: str = "report",
            urgent: bool = False) -> None:
        if self.muted:
            return
        self._sync()
        self.speaker.say(text, officer, faction, kind, urgent)

    def news(self, item: News) -> None:
        """A news item from the battle: the lines that are said aloud on the Pygame screen are said here."""
        if isinstance(item, Voice):
            self.say(item.text, item.officer, item.faction, item.kind, item.urgent)
        elif isinstance(item, Notice) and item.tone in SPOKEN_TONES:
            self.say(item.text, urgent=True)                     # the computer says a warning aloud
        elif isinstance(item, Request):
            self.request(item)

    def proposal(self, p: Any) -> None:
        """Each new proposal is said aloud by the officer who makes it."""
        if p is self._proposal:
            return
        self._proposal = p
        if p is not None:
            self.say(p.text, p.officer, kind="proposal", urgent=p.urgent)

    def mute(self, muted: bool) -> None:
        self.muted = muted
        if muted:
            self.speaker.stop()

    def _play(self, wav: bytes, volume: float) -> None:
        """Piper made a line: the screen plays it. Blocks for as long as it lasts (or until cut short), as a line
        played on the Pygame screen does, so the speaker keeps one voice at a time."""
        self._stop_line.clear()
        seconds = wav_seconds(wav)
        self.notices.put(("voice.say", {"audio": base64.b64encode(wav).decode("ascii"),
                                        "volume": round(max(0.0, min(1.0, volume)), 3), "seconds": round(seconds, 2)}))
        self._stop_line.wait(seconds + 0.15)

    def _stop_play(self) -> None:
        self._stop_line.set()
        self.notices.put(("voice.hush", {}))

    def take(self) -> list[tuple[str, JSON]]:
        out: list[tuple[str, JSON]] = []
        while True:
            try:
                out.append(self.notices.get_nowait())
            except queue.Empty:
                return out

    def close(self) -> None:
        self.speaker.close()


# ------------------------------------------------------------------ the methods


@dataclass(frozen=True)
class VoiceMethod:
    handler: Callable[[VoiceDesk, Any, dict[str, Any]], JSON]
    doc: str


def _only(p: dict[str, Any], *names: str) -> None:
    extra = set(p) - set(names)
    if extra:
        raise ParamError(f"unexpected {', '.join(sorted(extra))}")


def _hear(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p, "audio", "kind")
    kind = p.get("kind", "order")
    if kind not in KINDS:
        raise ParamError(f"'kind' must be one of {', '.join(KINDS)}")
    try:
        wav = decode_wav(p.get("audio"))
    except VoiceError400 as e:
        raise ParamError(str(e)) from None
    v.hear(wav, kind, hints(session) if session is not None else [])
    return {"seconds": round(wav_seconds(wav), 2)}


def _ready(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p)
    return v.ready()


def _mute(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p, "muted")
    muted = p.get("muted")
    if not isinstance(muted, bool):
        raise ParamError("'muted' must be true or false")
    v.mute(muted)
    return None


def _part(p: dict[str, Any]) -> str:
    part = p.get("part")
    if not isinstance(part, str) or part not in CAST:
        raise ParamError("'part' must be an officer, the computer or a race the page lists")
    return part


def _page(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p)
    return v.page(session)


_SETTABLE: dict[str, Callable[[Any], bool]] = {
    "enabled": lambda x: isinstance(x, bool), "captains": lambda x: isinstance(x, bool),
    "speak": lambda x: x in SPEAK,
    "volume": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 <= x <= 1.0,
    "rate": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and RATE_MIN <= x <= RATE_MAX,
}


def _speech_set(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    for k, x in p.items():
        check = _SETTABLE.get(k)
        if check is None:
            raise ParamError(f"unexpected {k}")
        if not check(x):
            raise ParamError(f"'{k}' can't be {x!r}")
    v.set({k: float(x) if k in ("volume", "rate") else x for k, x in p.items()})
    return v.page(session)


def _recast(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p, "part", "step")
    step = p.get("step")
    if step not in (-1, 1):
        raise ParamError("'step' must be -1 or 1")
    v.recast(_part(p), int(step))
    return v.page(session)


def _uncast(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p, "part")
    v.uncast(_part(p))
    return v.page(session)


def _hear_part(v: VoiceDesk, session: Any, p: dict[str, Any]) -> JSON:
    _only(p, "part")
    v.hear_part(_part(p))
    return None


VOICE: dict[str, VoiceMethod] = {
    "voice.hear": VoiceMethod(_hear, "{audio, kind?}: a spoken order recorded (base64 of a 16 kHz mono WAV, kind "
                                     "order or test); replies {seconds}, and voice.heard follows"),
    "voice.ready": VoiceMethod(_ready, "{}: {enabled, engine, key, listen, problem}: whether spoken orders can be "
                                       "heard, and the push-to-talk key"),
    "speech.mute": VoiceMethod(_mute, "{muted}: the screen's mute: hush the officers' voices too"),
    "speech.page": VoiceMethod(_page, "{}: the Bridge voices page: the switches, and each officer's and race's voice"),
    "speech.set": VoiceMethod(_speech_set, "{enabled?, speak?, captains?, volume?, rate?}: change them; replies "
                                           "the page"),
    "speech.recast": VoiceMethod(_recast, "{part, step}: the voice before (-1) or after (1); it says a line; "
                                          "replies the page"),
    "speech.uncast": VoiceMethod(_uncast, "{part}: back to the voice cast for them; replies the page"),
    "speech.hear": VoiceMethod(_hear_part, "{part}: say a line in their voice"),
}
NOTICES: tuple[tuple[str, str], ...] = (
    ("voice.heard", "{kind, text, seconds}: what a recording said (kind order, test or error)"),
    ("voice.say", "{audio, volume, seconds}: an officer's line to play (base64 WAV; Piper's voices only)"),
    ("voice.hush", "{}: stop the line being played"),
    ("voice.note", "{text, tone}: the answer to `speak ...` or `voice ...` at the console, for the log"),
    ("voice.ready", "{enabled, engine, key, listen, problem}: the voice settings changed"),
    ("voice.listen", "{seconds}: `voice test`: record this long, then send it as voice.hear kind test"),
    ("voice.page", "{}: `speak` alone at the console: open the Bridge voices page"),
)


__all__ = ["KINDS", "NOTICES", "VOICE", "VoiceDesk", "VoiceError400", "VoiceMethod", "decode_wav", "hints",
           "wav_seconds"]
