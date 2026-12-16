"""The mission card's words, shared by every screen [E].

The Pygame card (ui/counsel_view.py) and the game server's feed (remote/feed.py, for the Godot screen) both use
these, so the two screens say exactly the same thing. Colours are named as tones (`good`, `caution`, `alert`,
`dim`), which each screen turns into its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..crew.situation import MissionView

KIND_WORD = {"rescue": "RESCUE", "escort": "ESCORT", "intercept": "INTERCEPT"}


@dataclass(frozen=True, slots=True)
class MissionWords:
    """How the mission stands, what to do (or what happened), the card's tone, and a progress fraction."""
    stand: str
    hint: str
    tone: str
    frac: float | None


def mission_lines(m: MissionView) -> MissionWords:
    if m.state == "done":
        return MissionWords("Mission accomplished.", _done_line(m), "good", 1.0 if m.kind != "rescue" else
                            (m.saved / m.people if m.people else 1.0))
    if m.state == "failed":
        return MissionWords("Mission failed.", _done_line(m), "alert",
                            m.saved / m.people if m.kind == "rescue" and m.people else None)
    if m.kind == "rescue":
        left = f"  ·  {m.time_left:.0f} cycles left" if m.time_left is not None else ""
        stand = f"{m.saved} of {m.people} safe, {m.aboard} aboard{left}"
        if m.beaming:
            hint, tone = "Transporters working.", "good"
        elif m.blocked == "shield":
            hint, tone = "In range: lower the shield facing her to beam.", "caution"
        elif m.ward_id is None:
            hint, tone = "", "dim"
        else:
            hint, tone = f"Close to 3,000 of her ({m.ward_range:,.0f} now), then lower the shield facing her.", "dim"
        if m.time_left is not None and m.time_left < 30:
            tone = "alert"
        return MissionWords(stand, hint, tone, m.saved / m.people if m.people else None)
    if m.kind == "escort":
        stand = f"{m.to_range:,.0f} from safety  ·  hull {m.ward_hull * 100:.0f}%"
        hunt = f"{len(m.hunter_ids)} ship{'s' if len(m.hunter_ids) != 1 else ''} hunting her" if m.hunter_ids else \
            "No one is hunting her now."
        return MissionWords(stand, hunt, "caution" if m.ward_hull < 0.5 else "dim", None)
    esc = f"clear in about {m.runner_escape:.0f} cycles" if m.runner_escape is not None else "position unknown"
    return MissionWords(f"She is running: {esc}.", "Destroy, disable or take her before she reaches the edge.",
                        "caution", None)


def _done_line(m: MissionView) -> str:
    if m.kind == "rescue" and m.people:
        return f"{m.saved} of {m.people} people safe."
    return ""


__all__ = ["KIND_WORD", "MissionWords", "mission_lines"]
