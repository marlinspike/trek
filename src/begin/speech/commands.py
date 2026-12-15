"""`speak ...` at the console: the officers' voices set by words [E].

Shared by every screen: the Pygame battle screen (ui/battle/speech.py) and the game server, which answers a screen
in another program (remote/voice.py). `speech_command` changes the settings it is given and says what else the
screen should do; `speech_summary` is the line the log shows after.
"""

from __future__ import annotations

from dataclasses import dataclass

from .settings import RATE_MAX, RATE_MIN, SPEAK, SPEAK_TITLES, SpeechSettings

PARTS = {"spock": "spock", "worf": "worf", "geordi": "geordi", "la forge": "geordi", "laforge": "geordi",
         "seven": "seven", "sulu": "sulu", "chekov": "chekov", "doctor": "doctor", "computer": "computer",
         "klingon": "klingon", "klingons": "klingon", "romulan": "romulan", "romulans": "romulan", "orion": "orion",
         "orions": "orion", "borg": "borg"}
SPEAK_HELP = ("speak · speak on|off · speak all|orders|urgent · speak volume 0-100 · speak rate 70-140 · "
              "speak captains on|off · speak hear <officer> · speak hush")


@dataclass(frozen=True)
class SpeakAnswer:
    """What the screen does after `speak ...`: `page` (open the Bridge voices page), `saved` (the settings changed:
    keep them and show the summary), `hush`, `hear` (say a sample in `part`'s voice) or `help`."""
    what: str
    part: str = ""


def number(text: str) -> float | None:
    try:
        return float(text.strip().rstrip("%×x"))
    except ValueError:
        return None


def speech_command(s: SpeechSettings, val: object) -> SpeakAnswer:
    words = str(val or "").strip().lower().split()
    if not words:
        return SpeakAnswer("page")
    head, rest = words[0], " ".join(words[1:])
    n = number(rest)
    if head in ("on", "off"):
        s.enabled = head == "on"
    elif head in SPEAK:
        s.speak, s.enabled = head, True
    elif head in ("hush", "quiet", "stop"):
        return SpeakAnswer("hush")
    elif head == "volume" and n is not None:
        s.volume = max(0.0, min(1.0, n / 100 if n > 1 else n))
    elif head in ("rate", "pace", "speed") and n is not None:
        s.rate = max(RATE_MIN, min(RATE_MAX, n / 100 if n > 3 else n))
    elif head == "captains" and rest in ("on", "off"):
        s.captains = rest == "on"
    elif head == "hear" and rest in PARTS:
        return SpeakAnswer("hear", PARTS[rest])
    else:
        return SpeakAnswer("help")
    return SpeakAnswer("saved")


def speech_summary(s: SpeechSettings, problem: str | None) -> str:
    """`problem` is the speaker's: why nothing will be heard, or None."""
    if not s.enabled:
        return "Officers' voices off. 'speak on' brings them back."
    state = "" if problem is None else f" ({problem})"
    return (f"Officers' voices: {SPEAK_TITLES[s.speak].lower()}, volume {s.volume * 100:.0f}, "
            f"pace {s.rate:.2f}×{state}.")


__all__ = ["PARTS", "SPEAK_HELP", "SpeakAnswer", "number", "speech_command", "speech_summary"]
