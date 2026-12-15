"""The words of the target schematic: a row per system group, and a tip for each system [E].

The Pygame Target panel (ui/target_view.py) and the game server's feed (remote/feed.py, for the Godot screen) both
use these, so the two screens say exactly the same about the ship in our sights. Colours are tones, as in
console/hud_words.py: `alert`, `caution`, `good`, `faint`, `hive`, or `health:<0..1>` for a health colour.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..sim.condition import GROUPS, GroupSeen, Picture, SystemSeen
from ..sim.ship import KIND_LABEL, TARGETABLE_GROUPS, Kind

if TYPE_CHECKING:
    from ..sim.observation import ContactView

# which aim a click on a system of each kind means (transporters can't be aimed at)
KIND_GROUP: dict[Kind, str] = {k: g for g, _ in GROUPS for k in TARGETABLE_GROUPS[g]}
GROUP_TIPS: dict[str | None, str] = {
    None: "Fire at her hull: the fastest way to destroy her",
    "propulsion": "Her warp drives and impulse engine. Wrecked, she can't run; aimed hits are slow for her to mend",
    "weapons": "Her phaser banks, torpedo tubes and probe launchers. A hurt bank or tube can't fire until mended",
    "shields": "Her shield generators. A wrecked one leaves a hole to fire and beam through",
    "power": "Her reactors and batteries. Without power her life support fails",
    "sensors": "Her sensors and computer. Blind, she fights by guesswork",
    "cloak": "Her cloaking device. Wrecked, she can't hide; her crews can't mend it in space",
    "tractor": "Her tractor beam: cut it and she lets go of us",
    "crew": "Life support and the crew decks: heavy casualties, little damage to the hull. The way to board her",
    "relay": "Her vinculum relay: cut it and her drones go dormant",
}
STATE_TONE = {"out": "alert", "damaged": "caution", "whole": "good", "seen": "good", "unknown": "faint"}


@dataclass(frozen=True, slots=True)
class Row:
    """One row of the schematic: the aim it selects (None: her hull), its words, their tone, and its tip."""

    key: str | None
    name: str
    state: str
    detail: str
    tone: str
    tip: str


def soon(cycles: float) -> str:
    """'~25s' for an estimate: rounded the way an officer would say it."""
    if cycles < 10:
        return f"~{max(1, round(cycles))}s"
    if cycles < 60:
        return f"~{int(round(cycles / 5.0)) * 5}s"
    return f"~{int(round(cycles / 60.0))}m"


def _health(h: float) -> str:
    return f"health:{max(0.0, min(1.0, h)):.2f}"


def group_line(g: GroupSeen, pic: Picture, c: ContactView) -> tuple[str, str, str]:
    """A row's state word or count, the detail at its right, and the state's tone."""
    st = g.state
    tone = STATE_TONE["out" if g.key == "propulsion" and pic.engines_out else st]
    if g.key == "crew":
        if c.assessed is not None and c.assessed.power_out:
            return "failing", "power out: her crew has moments left", "alert"
        if pic.crew is None:
            return "?", "scan to count her crew", "faint"
        return f"{pic.crew}", f"crew of {pic.crew_max}", _health(pic.crew / max(1, pic.crew_max))
    if st == "unknown":
        return "?", "not seen yet", tone
    if st == "out" or (g.key == "propulsion" and pic.engines_out):
        state = "OUT"
    elif g.known < g.total and g.whole < g.known:
        state = f"{g.known - g.whole} hurt"        # what our hits showed; the rest not seen since
    else:
        state = f"{g.whole}/{g.total}"
    if g.back_in is not None and (st in ("out", "damaged") or state == "OUT"):
        return state, f"back in {soon(g.back_in)}", tone
    detail = f"{g.total - g.known} not seen" if g.known < g.total else ""
    if g.key == "weapons" and c.scan is not None:
        detail = f"{c.scan.charged_banks} charged · {c.scan.loaded_tubes} loaded"
    if g.key == "shields" and g.out:
        detail = f"{g.out} wrecked"
    elif g.key == "cloak" and st == "out":
        detail = "can't mend it in space"
    return state, detail, tone


def row_keys(pic: Picture, relay: str | None) -> list[str | None]:
    """Every row, most useful first: hull, the relay once found, her tractor if she holds ships. A screen shows
    as many from the top as fit."""
    keys: list[str | None] = [None]
    tractor = pic.group("tractor") is not None
    if relay:
        keys += ["relay"] + (["tractor"] if tractor else [])     # a hive ship: her relay, and the beam that holds us
    keys += [g.key for g in pic.groups if g.key not in ("tractor", "crew")]
    keys.append("crew")
    if tractor and not relay:
        keys.append("tractor")
    return keys


def rows(pic: Picture, c: ContactView, relay: str | None) -> tuple[Row, ...]:
    """The schematic's rows, in order (see `row_keys`)."""
    return tuple(_row(key, pic, c, relay) for key in row_keys(pic, relay))


def _row(key: str | None, pic: Picture, c: ContactView, relay: str | None) -> Row:
    tip = GROUP_TIPS.get(key, "")
    if key is None:
        if pic.hull is None:
            return Row(None, "Hull", "?", "not reached yet", "faint", tip)
        return Row(None, "Hull", f"{pic.hull * 100:.0f}%", "", _health(pic.hull), tip)
    if key == "relay":
        return Row(key, "Relay", "found", f"in her {relay}" if relay else "", "hive",
                   f"Her vinculum relay, in her {relay}: cut it and her drones go dormant" if relay else tip)
    g = pic.group(key)
    if g is None:
        return Row(key, key.title(), "", "", "faint", tip)
    state, detail, tone = group_line(g, pic, c)
    return Row(key, g.label, state, detail, tone, tip)


def system_tip(s: SystemSeen, group: str) -> str:
    """What hovering a system on her schematic says."""
    name = KIND_LABEL[s.kind]
    if not s.known:
        state = "not seen yet"
    elif s.out:
        state = "wrecked"
    elif s.whole:
        state = "whole"
    else:
        state = f"about {100 - (s.damage or 0):.0f}%"
    return f"{name}: {state}. Click to aim at her {GROUP_TIPS[group].split('.')[0].lower().removeprefix('her ')}"


__all__ = ["GROUP_TIPS", "KIND_GROUP", "Row", "group_line", "row_keys", "rows", "soon", "system_tip"]
