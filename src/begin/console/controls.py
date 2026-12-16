"""The battle's keys and mouse, as the Controls page (F1) lists them [E].

Shared by every screen: the Pygame screen draws the page from this list, and the game server sends it in the
catalogue for the Godot screen, so both list the same controls.
"""

from __future__ import annotations

CONTROLS: list[tuple[str, str]] = [
    ("Space", "Take stock while running / run while paused"),
    ("[  ]", "Slower / faster (0.25× – 4×)"),
    ("W  S", "Warp up / down"),
    ("A  D", "Turn 15° port / starboard (Shift: 5°)"),
    ("Right-click map", "Steer toward that point"),
    ("Right-click ship, E", "Command wheel on that ship (E: your target); 1-8 pick a slice"),
    ("Shift + right-click ship", "Pursue that ship"),
    ("Left-click ship", "Select target"),
    ("Tab", "Next target"),
    ("R", "Cycle subsystem aim (hull, propulsion, weapons…)"),
    ("F  T  P", "Fire phasers / torpedoes / launch probe"),
    ("X", "Scan target"),
    ("G", "Raise / lower shields"),
    ("V", "Cycle point-defense doctrine"),
    ("Q", "Show phaser arcs"),
    ("Wheel, + −", "Zoom"),
    ("Drag, arrows", "Pan the map"),
    ("C", "Centre and follow own ship"),
    ("Enter or /", "Open the command console (type 'help')"),
    ("F2-F8, F10-F12, Ctrl+key", "Run a 'key' macro you defined in the console"),
    ("Wheel over the log", "Scroll the console log"),
    ("I", "Damage assessment (inspect own ship)"),
    ("O, then 1-4", "Counsel from the bridge officers; 1-4 go all in"),
    ("M", "Sound on / off"),
    ("F1 or H", "This reference"),
    ("Esc", "Close overlay / battle menu"),
]


__all__ = ["CONTROLS"]
