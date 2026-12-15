"""What the speech engine heard, made ready for the console, and the words it should listen for [E].

Shared by every screen (ui/battle/voice.py on the Pygame screen; remote/voice.py for a screen in another program).

- `hints`: the battle's names, then the bridge's own words. Engines lean toward the phrases they are given, and the
  Mac's recogniser otherwise hears "hail them" as "hey Dan" and "come about" as "come out". The Mac helper reads
  the first 40, so names come first and are capped.
- `as_typed`: a spoken number becomes figures where the console wants one ("warp six" and the recogniser's
  "war six" are `warp 6`; "course two seven zero" is `course 270`), and two words the recogniser spells its own
  way are put right ("the con" is the conn, "Mr. Zulu" is Mr. Sulu). Nothing else is changed: a misheard order
  is still never guessed at.
"""

from __future__ import annotations

import re

MAX_HINTS = 40
MAX_NAMES = 16
ORDER_WORDS = (
    "red alert", "yellow alert", "shields up", "fire phasers", "fire torpedoes", "warp", "full stop", "all stop",
    "come about", "hard to port", "hard to starboard", "evasive maneuvers", "hail them", "target", "the closest",
    "scan", "status report", "damage report", "course", "heading", "you have the conn", "number one", "Mr. Sulu",
    "belay that", "make it so", "engage", "impulse", "cloak", "launch probe", "transporter", "tractor beam",
)
NUMBERS = {"zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10}
WANTS_NUMBER = ("warp", "war", "course", "heading", "bearing", "speed", "impulse", "turn")
_RUN = re.compile(r"\b(" + "|".join(WANTS_NUMBER) + r")((?:[ ,-]+(?:" + "|".join(NUMBERS) + r"))+)\b", re.I)


def hints(names: list[str]) -> list[str]:
    out = list(dict.fromkeys(names))[:MAX_NAMES]
    return (out + [w for w in ORDER_WORDS if w not in out])[:MAX_HINTS]


def _figures(m: re.Match[str]) -> str:
    words = re.split(r"[ ,-]+", m.group(2).strip(" ,-").lower())
    values = [NUMBERS[w] for w in words]
    if len(values) == 1:
        return f"{m.group(1)} {values[0]}"
    if all(v < 10 for v in values):                # "two seven zero": digits, as a heading is said
        return f"{m.group(1)} {''.join(map(str, values))}"
    return m.group(0)


def as_typed(text: str) -> str:
    t = _RUN.sub(_figures, text)
    t = re.sub(r"\bwar (\d)", r"warp \1", t, flags=re.I)        # the console reads it as warp; an officer may not
    t = re.sub(r"\b(the|have) con\b", r"\1 conn", t, flags=re.I)
    t = re.sub(r"\b(mr\.?|mister) zulu\b", r"\1 Sulu", t, flags=re.I)
    return t


__all__ = ["MAX_HINTS", "ORDER_WORDS", "as_typed", "hints"]
