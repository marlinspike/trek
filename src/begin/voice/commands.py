"""`voice ...` at the console: how spoken orders are heard, set by words [E].

Shared by every screen: the Pygame battle screen (ui/battle/voice.py) and the game server, which answers a screen in
another program (remote/voice.py). `voice_command` changes the settings it is given and says what else the screen
should do; `voice_summary` is the line the log shows after.
"""

from __future__ import annotations

from dataclasses import dataclass

from .settings import ENGINE_WORDS, MODELS, PTT_KEYS, VoiceSettings

ENGINE_TITLES = {"mac": "Mac speech (on this Mac)", "whisper-local": "Whisper on this computer",
                 "whisper-server": "Whisper server (this computer or the network)", "cloud": "Cloud transcription"}
VOICE_HELP = ("voice · voice on|off · voice engine mac|local|server|cloud · voice server <url> · "
              f"voice model {'|'.join(MODELS)} · voice key {'|'.join(PTT_KEYS)} · voice test · voice download")


@dataclass(frozen=True)
class VoiceAnswer:
    """What the screen does after `voice ...`: `page` (open the Voice page), `saved` (keep the settings and show the
    summary), `test` (listen for a few seconds and say what was heard), `download` (fetch the Whisper model) or
    `help`."""
    what: str


def voice_command(v: VoiceSettings, val: object) -> VoiceAnswer:
    words = str(val or "").strip().lower().split()
    if not words:
        return VoiceAnswer("page")
    head, rest = words[0], " ".join(words[1:])
    if head in ("on", "off"):
        v.enabled = head == "on"
    elif head == "engine" and rest in ENGINE_WORDS or head in ENGINE_WORDS and not rest:
        v.engine = ENGINE_WORDS[rest if head == "engine" else head]
    elif head == "server" and rest:
        v.server_url = rest if rest.startswith("http") else f"http://{rest}"
    elif head == "model" and rest in MODELS:
        v.model = rest
    elif head == "key" and rest in PTT_KEYS:
        v.key = rest
    elif head in ("test", "download"):
        return VoiceAnswer(head)
    else:
        return VoiceAnswer("help")
    return VoiceAnswer("saved")


def voice_summary(v: VoiceSettings, problem: str | None) -> str:
    """`problem` is the engine's: what it still needs before it can hear, or None."""
    if not v.enabled:
        return "Voice off. 'voice on' brings it back."
    state = "ready" if problem is None else problem
    return f"Voice: {ENGINE_TITLES[v.engine]}, {state}. Hold {v.key.title()} and speak an order."


__all__ = ["ENGINE_TITLES", "VOICE_HELP", "VoiceAnswer", "voice_command", "voice_summary"]
