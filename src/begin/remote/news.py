"""The session's news as plain data [E].

The session tells whoever presents it what to show and say as `News` (session/news.py): log lines, notices,
officers' voices, sound cues, printouts, and each tick's events for effects and sounds. Here each becomes a dict
with its kind under "kind" (the class name), and so does each event inside a `Ticked`. The few with a `kind`
field of their own (a Voice, a HiveEvent, OrdnanceDestroyed, ShipArrived) carry it under "what".

    >>> from ..session.news import Line
    >>> encode(Line("Phasers fired.", "crew", "bridge", tick=12))
    {'text': 'Phasers fired.', 'tone': 'crew', 'channel': 'bridge', 'mono': False, 'tick': 12, 'kind': 'Line'}
"""

from __future__ import annotations

from ..session.news import News, Ticked
from ..sim.events import Event
from .values import JSON, plain


def _tagged(x: object) -> JSON:
    """`x` as JSON-ready data with its class name under "kind". A dataclass with a `kind` field of its own (a
    Voice's, a HiveEvent's) carries that under "what" instead, so neither is lost."""
    out = plain(x)
    if "kind" in out:
        out["what"] = out["kind"]
    out["kind"] = type(x).__name__
    return out


def encode(n: News) -> JSON:
    """One piece of news as JSON-ready data."""
    out = _tagged(n)
    if isinstance(n, Ticked):
        out["events"] = [event(e) for e in n.events]
    return out


def event(e: Event) -> JSON:
    """One of the world's events as JSON-ready data."""
    return _tagged(e)
