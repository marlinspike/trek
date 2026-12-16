"""The words on the battle screen's side panels, shared by every screen [E].

The Pygame panels (ui/hud.py) and the game server's feed (remote/feed.py, for the Godot screen) both use these, so
the two screens say exactly the same thing. Where a line has to fit a narrow panel, `tries` lists the ways of
saying it from fullest to shortest and the screen shows the first that fits its own fonts. Colours are named as
tones, which each screen turns into its own: `good`, `caution`, `alert`, `dim`, `repair`, `repair-dim`, `text`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..sim.ship import PDDoctrine, repair_words
from .reports import morale_words


AIM_GROUPS: tuple[str | None, ...] = (None, "shields", "power", "crew", "weapons", "propulsion", "sensors")
"""What R steps the aim through, the whole ship first (both screens; the server sends it in the catalogue)."""

if TYPE_CHECKING:
    from ..sim.rules import Rules
    from ..sim.ship import Ship

PD_CYCLE = [PDDoctrine.OFF, PDDoctrine.CONSERVATIVE, PDDoctrine.BALANCED, PDDoctrine.AGGRESSIVE]
PD_TIP = ("Point defense: phasers shoot down incoming torpedoes and probes on their own. Click (or V) cycles "
          "off, conservative (reserved banks, imminent threats), balanced (reserved banks, plus free ones against a "
          "dangerous salvo) and aggressive (any idle bank). Right-click turns it off or back on. "
          "Right-click a phaser bank to reserve it for point defense. Console: 'pd balanced'.")
DAMAGE_TIP = "Damage assessment (I). Dots are systems, coloured by health; rings mark repairs."
SHIELDS_TIP = "Toggle all shields (G)"


@dataclass(frozen=True, slots=True)
class Line:
    """One of a panel's lines: the ways of saying it (fullest first), its tone, and what hovering it says."""

    tries: tuple[str, ...]
    tone: str
    tip: str


def tube_state(ship: Ship, i: int) -> tuple[str, str]:
    """What tube `i` holds, as (state, mark): state is loaded, arming, empty, damaged or dry (magazine empty);
    mark is the ordnance in it, or the one it is loading, in capitals ("MK7")."""
    t = ship.tubes[i]
    if t.loaded:
        return "loaded", t.loaded.ordnance.upper()
    mark = (t.load_ordnance or "").upper()
    if not t.intact:
        return "damaged", mark
    if ship.torps_remaining <= 0:
        return "dry", mark
    if not t.autoload and not t.manual_load_pending:
        return "empty", mark
    return "arming", mark


def torpedo_summary(ship: Ship) -> tuple[int, int, str]:
    """(tubes loaded, tubes, the marks loaded or loading, "MK7" or "MK7/MK8"), for the one-line readout."""
    states = [tube_state(ship, i) for i in range(len(ship.tubes))]
    marks: list[str] = []
    for st, mark in states:
        if mark and st in ("loaded", "arming") and mark not in marks:
            marks.append(mark)
    return sum(st == "loaded" for st, _ in states), len(states), "/".join(marks)


def torpedoes(ship: Ship, detail: bool) -> Line:
    """Torpedoes at a glance: how many tubes are loaded, with what, and what is left."""
    if not ship.tubes:
        return Line(("none fitted",), "dim", "")
    loaded, n, marks = torpedo_summary(ship)
    left = "" if ship.cls.torps_carried >= 1000 else f"{ship.torps_remaining} left"
    tries = [" · ".join(w for w in (f"{loaded}/{n} loaded", marks, left) if w),
             " · ".join(w for w in (f"{loaded}/{n}", marks, left) if w), f"{loaded}/{n} {marks}".strip(), f"{loaded}/{n}"]
    if detail:
        tries.insert(0, tries[0] + f" · {ship.probes_remaining} probes")
    arming = any(tube_state(ship, i)[0] == "arming" for i in range(n))
    tone = "good" if loaded else "caution" if arming else "dim"
    tip = (f"{loaded} of {n} tubes loaded" + (f" with {marks}" if marks else "")
           + (f"; {ship.torps_remaining} torpedoes in the magazine" if left else "")
           + f"; {ship.probes_remaining} probes. The Weapons panel shows each tube. Hover the panel for more numbers"
           " ('hud detail' keeps them).")
    return Line(tuple(tries), tone, tip)


def repairs(ship: Ship, fixing: int, hull_fixing: bool, officer: str | None, rules: Rules) -> Line:
    """The repair crews: how many jobs, on what first, and who directs them; slowed while a team nurses the engines.
    `fixing` counts the systems under repair, `officer` is the full name of whoever directs the crews."""
    n = fixing + (1 if hull_fixing else 0)
    boosting = ship.engine_boost > 0.0
    if n == 0:
        tries: tuple[str, ...] = ("nothing to repair",)
    elif boosting:   # the engine boost took a team off them [E]
        tries = (f"{n} · slowed · team on engines", f"{n} · slowed · engines", f"{n} · slowed")
    else:
        tries = (f"{n} · {repair_words(ship.repair_priority)}" + (f" · {officer.split()[0]}" if officer else ""),)
    tone = ("repair-dim" if boosting else "repair") if n else "dim"
    team = (f"An engineering team is on the engines, so the other repairs run at "
            f"{rules.boost_repair_share * 100:.0f}% speed ('boost off' sends them back). ") if boosting else ""
    tip = (team + f"{n} under repair{' including the hull' if hull_fixing else ''}; priority: "
           f"{repair_words(ship.repair_priority, 'none')}; "
           + (f"{officer} directs the crews ('repair manual' to take them back)" if officer
              else "'repair auto' lets an officer direct the crews"))
    return Line(tries, tone, tip)


def drives_tip(ship: Ship, rules: Rules) -> str:
    """What the drive-heat bars mean, and the engine boost's time left while a team nurses them."""
    left = ship.engine_boost
    if left > 0.0:
        return (f"Engine boost: a team keeps the drives cooler, so they run {(rules.boost_endurance - 1) * 100:.0f}% "
                f"longer before they overheat. {left:.0f} cycles left; other repairs are slower till it ends "
                "('boost off' to end it now).")
    return ("Drive heat. Above cruise warp they heat up, and past the limit one burns out. "
            "Ask engineering for all she's got ('boost') and a team keeps them cooler for a while.")


def morale(ship: Ship, rules: Rules) -> Line:
    """Crew morale as a word and a number (the number alone when narrow), and what it does to the crew's work."""
    m = ship.morale
    f = ship.morale_factor
    effect = ("no effect on the crew's work" if abs(f) < 0.05 else
              f"repairs {rules.morale_repair * f:+.0%}, torpedo loading {rules.morale_reload * f:+.0%}, "
              f"point defense and aim {rules.morale_accuracy * f:+.0%}")
    tip = (f"Morale {m:.0f} of 100 ({morale_words(m)}): {effect}. Damage and losses lower it; "
           "hits, kills, repairs and 'address crew' raise it.")
    return Line((morale_words(m),), "text", tip)


def power(ship: Ship) -> str:
    """The power balance in a word: charging or draining."""
    p = ship.power
    return "charging" if p.generation - p.consumption >= 0 else "draining"


def pd_labels(doctrine: PDDoctrine) -> tuple[str, ...]:
    """The point-defence button's label, fullest first."""
    word = doctrine.value
    return (f"Point defense: {word}", f"PD: {word}", f"PD {word}")


def pd_next(doctrine: PDDoctrine) -> tuple[PDDoctrine, PDDoctrine]:
    """(a click's doctrine: the next in the cycle, a right-click's: off, or balanced when off)."""
    nxt = PD_CYCLE[(PD_CYCLE.index(doctrine) + 1) % len(PD_CYCLE)]
    return nxt, PDDoctrine.BALANCED if doctrine == PDDoctrine.OFF else PDDoctrine.OFF


__all__ = ["AIM_GROUPS", "DAMAGE_TIP", "Line", "PD_CYCLE", "PD_TIP", "SHIELDS_TIP", "drives_tip", "morale", "pd_labels", "pd_next",
           "power", "repairs", "torpedo_summary", "torpedoes", "tube_state"]
