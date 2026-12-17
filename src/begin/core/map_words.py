"""The words under a contact's name on the tactical map, shared by every screen [E].

The Pygame map (ui/tactical.py) and the game server's feed (remote/feed.py, for the Godot screen) both use these,
so the two screens say exactly the same thing. Colours are named as tones, which each screen turns into its own:
`solution`, `exhaust`, `hive`, `hive-dim`, `faint`, `crew`, `alert`, `caution`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

ADAPT_NOTE = 0.25         # the target's name says how far her hive has adapted, past this


@dataclass(frozen=True, slots=True)
class Note:
    """The line under a contact's name."""

    words: str
    tone: str
    weight: str           # regular | medium | semibold | mono
    inline: bool = False  # on the same line as the note before it, after it


def crippled(badges: Sequence[tuple[str, str]], aboard: int) -> Note | None:
    """Once we know she is hobbled: 'ENGINES OUT · BLIND', toned by the worst of it (badges are (words, level),
    worst first, from sim/condition.py). Our boarders on her decks lead."""
    if aboard:
        return Note(" · ".join([f"OUR {aboard} ABOARD"] + [words for words, _ in badges[:1]]), "crew", "semibold")
    if not badges:
        return None
    tone = "alert" if any(level == "alert" for _, level in badges) else "caution"
    return Note(" · ".join(words for words, _ in badges), tone, "semibold")


def hive(phaser: float, torpedo: float, dormant: float, relay: str, targeted: bool) -> str:
    """A Borg ship's line: dark and when she wakes; for the target, what the hive has learned and where her relay
    is ("" when there's nothing to say)."""
    if dormant > 0:
        return f"DORMANT · wakes in {dormant:.0f}"
    if not targeted:
        return ""
    parts = []
    if max(phaser, torpedo) >= ADAPT_NOTE:
        parts.append(f"adapted: phasers {phaser * 100:.0f}% · torpedoes {torpedo * 100:.0f}%")
    if relay:
        parts.append(f"relay: {relay}")
    return "  ·  ".join(parts)


def relay_words(weak_point: str | None) -> str:
    """'shields 2' for the system id 'shields2' her relay runs through; '' until we know it."""
    if not weak_point:
        return ""
    stem = weak_point.rstrip("0123456789")
    return f"{stem} {weak_point[len(stem):]}".strip()


def contact_note(solution: float, exhaust: bool, visible: bool, age: float, hive_words: str | None,
                 dormant: float, hobbled: Note | None) -> Note | None:
    """The line under a contact's name, most urgent first: a firing solution on her, a rough fix from her exhaust,
    a Borg ship's state (`hive_words` is None for any other ship), how long since we lost her, or what is out."""
    if solution > 0:
        return Note(f"FIRING SOLUTION · {solution:.0f}s", "solution", "semibold")
    if exhaust:
        return Note("EXHAUST · rough fix", "exhaust", "semibold")
    if hive_words is not None and visible:
        return Note(hive_words, "hive" if dormant > 0 else "hive-dim", "medium") if hive_words else None
    if not visible:
        return Note(f"lost {age:.0f}s", "lost", "regular")
    return hobbled


def own_label(name: str, status: str | None, docked: bool) -> str:
    """One of our ships' names on the map: '— destroyed' (or her other fate) once she is out of it, '· docked'."""
    label = name if status is None else f"{name} — {status}"
    return label + " · docked" if docked else label


def shuttle_words(members: Sequence[str], phase: str, label: str, where: str) -> str:
    """An away team's shuttle in flight: who is aboard and what they are doing ('Worf, Data · crossing to Cube 73')."""
    crew = ", ".join(m.capitalize() for m in members)
    doing = {"outbound": f"crossing to {where}", "aboard": f"{label} aboard {where}", "return": "coming home"}.get(phase, phase)
    return f"{crew} · {doing}"


def own_lines(*, player: bool, warp: float, cloaked: bool, leaking: bool, mission: str = "",
              shuttle: tuple[str, bool] | None = None, boarders: int = 0, gas: str = "",
              silent: bool = False) -> tuple[Note, ...]:
    """The lines under one of our ships' names. Ours: her warp, CLOAKED beside it, and plasma venting from a damaged
    drive. Another of ours: her away team's doings if she is a shuttle in flight (`shuttle` is (words, noticed)), or
    the standing orders she was given. Any of them: enemy boarders on her decks. `gas`: ours is in a nebula, and
    what it does to her (nebula_words). `silent`: ours is running silent."""
    out: list[Note] = []
    if player:
        out.append(Note(f"w{warp:.1f}", "dim", "mono"))
        if cloaked:
            out.append(Note("CLOAKED", "cloak", "semibold", inline=True))
        if silent:
            out.append(Note("SILENT", "nebula", "semibold", inline=True))   # [E] silent running, for as long as it lasts
        if leaking:
            out.append(Note("venting plasma", "exhaust", "regular"))
        if gas:
            out.append(Note(gas, "nebula", "regular"))     # [E] in a nebula: what the gas does to her
    elif shuttle is not None:
        out.append(Note(shuttle[0], "alert" if shuttle[1] else "hive", "regular"))
    elif mission:
        out.append(Note(mission, "faint", "regular"))
    if boarders > 0:
        out.append(Note(f"boarders aboard: {boarders}", "alert", "medium"))
    return tuple(out)


def nebula_words(name: str, density: float, hidden_at: float) -> str:
    """[E] The line under our ship in a nebula: her speed held down, and (deep in) her sensors blind."""
    if density <= 0.0:
        return ""
    return f"{name}: impulse only, sensors blind" if density >= hidden_at else f"{name}: slowing to impulse"


__all__ = ["ADAPT_NOTE", "nebula_words", "Note", "contact_note", "crippled", "hive", "own_label", "own_lines", "relay_words",
           "shuttle_words"]
