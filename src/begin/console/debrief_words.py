"""The words of the end-of-battle pages, shared by every screen [E].

Starfleet's assessment (the story of the battle) and the battle assessment behind it (the numbers) are laid out by
the Pygame screen (ui/battle/render.py) and the Godot screen (through the game server's `display.starfleet` and
`display.debrief`) from these, so the two say exactly the same thing. Colours are named as tones (`text`, `good`,
`caution`, `alert`), or given as a health from 0 to 1 that each screen colours as it colours a system's health.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .reports import morale_words

if TYPE_CHECKING:
    from ..session.assessment import StarfleetAssessment
    from ..session.debrief import Debrief, SideTally
    from ..sim.ship import Ship


@dataclass(frozen=True, slots=True)
class Row:
    """One line of Starfleet's assessment: its key (MISSION, LIVES...), the words and their tone."""
    key: str
    text: str
    tone: str


@dataclass(frozen=True, slots=True)
class Stat:
    """One number on our ship's record card: label, value, and a tone or a health (0 to 1) to colour it by."""
    label: str
    value: str
    tone: str = "text"
    health: float | None = None


@dataclass(frozen=True, slots=True)
class ShipLine:
    """One ship's tally: her name (and class), ours or theirs, and the numbers."""
    name: str
    ours: bool
    numbers: str


@dataclass(frozen=True, slots=True)
class DebriefWords:
    """The battle assessment page in words."""
    own_title: str                       # "Enterprise · active"
    own: list[Stat]
    sides: list[tuple[str, bool, str]]   # (side's name, ours, its tally)
    ships: list[ShipLine]


@dataclass(frozen=True, slots=True)
class StarfleetWords:
    """Starfleet's assessment page in words."""
    verdict: str
    accent: str                          # the page's tone: good (won), alert (lost), caution (broken off)
    rows: list[Row]


def starfleet_rows(a: StarfleetAssessment) -> list[Row]:
    """MISSION, LIVES, CONDUCT and COST, as the assessment page shows them."""
    rows: list[Row] = []
    if a.mission:
        rows.append(Row("MISSION", a.mission, "good" if a.mission_state == "done" else
                        "alert" if a.mission_state == "failed" else "text"))
    lives = []
    if a.mission_kind == "rescue" and a.people:
        lives.append(f"{a.rescued} of {a.people} rescued")
    lives.append(f"{a.crew_lost} of our crew lost" if a.crew_lost else "no one of ours lost")
    theirs = [x for x in (f"{a.enemy_spared} spared" if a.enemy_spared else "",
                          f"{a.enemy_lost} lost" if a.enemy_lost else "") if x]
    if theirs:
        lives.append("their crews: " + ", ".join(theirs))
    rows.append(Row("LIVES", "  ·  ".join(lives), "text"))
    rows.append(Row("CONDUCT", a.conduct, "alert" if a.treachery else "text"))
    cost = [f"hull {a.hull:.0%}"]
    if 0 < a.torps_full < 1000:          # a Dreadnought's magazine is as good as bottomless
        cost.append(f"torpedoes {a.torps_left} of {a.torps_full}")
    if a.systems_down:
        cost.append("down: " + ", ".join(a.systems_down[:4]) + ("…" if len(a.systems_down) > 4 else ""))
    if a.ships_lost:
        cost.append("lost: " + ", ".join(a.ships_lost))
    rows.append(Row("COST", "  ·  ".join(cost), "text"))
    return rows


def starfleet_words(a: StarfleetAssessment, d: Debrief) -> StarfleetWords:
    verdict = f"In the field: {d.verdict[0].lower() + d.verdict[1:]}" if a.mission and d.verdict else d.verdict
    return StarfleetWords(verdict, {"won": "good", "lost": "alert"}.get(a.outcome, "caution"), starfleet_rows(a))


def own_stats(me: Ship) -> list[Stat]:
    """Our ship's record: hull, crew, morale, hits, damage and kills."""
    st = me.stats
    hull = max(0.0, me.structure / me.structure_max)
    return [Stat("hull", f"{hull:.0%}", health=hull),
            Stat("crew", f"{me.crew}/{me.cls.crew}"),
            Stat(f"morale · {morale_words(me.morale)}", f"{me.morale:.0f}", health=me.morale / 100),
            Stat("phasers", f"{st.phaser_hits}/{st.phaser_shots}"),
            Stat("torpedoes", f"{st.torpedo_hits}/{st.torpedoes_fired}"),
            Stat("dealt", f"{st.damage_dealt:,.0f}", "good"),
            Stat("taken", f"{st.damage_taken:,.0f}", "caution"),
            Stat("kills", str(st.kills))]


def side_tally(t: SideTally) -> str:
    sr = t.result
    return (f"{sr.ships} ships · lost {sr.lost} · disabled {sr.disabled} · escaped {sr.escaped} · "
            f"surrendered {sr.surrendered} · strength {sr.loss * -100:+.0f}%")


def ship_line(s: Ship, side: int) -> ShipLine:
    st = s.stats
    return ShipLine(f"{s.name} ({s.cls.abbrev})", s.side == side,
                    f"{s.status.value:<11} dealt {st.damage_dealt:6.0f}  taken {st.damage_taken:6.0f}  "
                    f"phaser hits {st.phaser_hits}/{st.phaser_shots}  torps {st.torpedo_hits}/{st.torpedoes_fired}  "
                    f"intercepts {st.ordnance_intercepted}")


def debrief_words(d: Debrief) -> DebriefWords:
    me = d.ship
    return DebriefWords(f"{me.name} · {me.status.value}" if me is not None else "",
                        own_stats(me) if me is not None else [],
                        [(t.name + (" (you)" if t.ours else ""), t.ours, side_tally(t)) for t in d.sides],
                        [ship_line(s, d.side) for s in d.ships])


__all__ = ["DebriefWords", "Row", "ShipLine", "Stat", "StarfleetWords", "debrief_words", "own_stats", "ship_line",
           "side_tally", "starfleet_rows", "starfleet_words"]
