"""Constants and small helpers shared by the battle screen's parts."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from ...console import controls
from .. import theme

SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0)
# the session's tones (see session/news.py) in this screen's colours
TONE_COLOR: dict[str, theme.Color] = {
    "text": theme.TEXT, "dim": theme.TEXT_DIM, "good": theme.GOOD, "caution": theme.CAUTION, "alert": theme.ALERT,
    "crew": theme.CREW, "friend": theme.FRIEND, "hail": theme.HAIL, "readback": theme.mix(theme.TEXT_DIM, theme.CREW, 0.45),
}

CONTROLS = controls.CONTROLS


@dataclass
class LogLine:
    tick: int
    text: str
    color: theme.Color
    mono: bool = False
    channel: str = "computer"     # "bridge": people speaking (the captain, officers, other captains); "computer": the rest


FKEYS = {getattr(pygame, f"K_F{n}"): f"F{n}" for n in (2, 3, 4, 5, 6, 7, 8, 10, 11, 12)}


RED_ALERT_FLOOR, RED_ALERT_PULSE, RED_ALERT_PERIOD = 0.22, 0.38, 1.8   # border tint and its pulse (seconds)
RED_ALERT_SETTLE = 6.0     # seconds the red alert pulses before it settles to a steady edge


def ratio(hits: int, shots: int) -> str:
    return f"{hits}/{shots}"
