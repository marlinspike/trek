"""The session's news as plain data [E].

The session tells whoever presents it what to show and say as `News` (session/news.py): log lines, notices,
officers' voices, sound cues, printouts, and each tick's events for effects and sounds. Here each becomes a dict
with its kind under "kind" (the class name), and so does each event inside a `Ticked`.

    >>> from ..session.news import Line
    >>> encode(Line("Phasers fired.", "crew", "bridge", tick=12))
    {'text': 'Phasers fired.', 'tone': 'crew', 'channel': 'bridge', 'mono': False, 'tick': 12, 'kind': 'Line'}
"""

from __future__ import annotations

from ..session.news import News, Ticked
from ..sim.events import Event
from .values import JSON, plain


def encode(n: News) -> JSON:
    """One piece of news as JSON-ready data."""
    out = plain(n)
    out["kind"] = type(n).__name__
    if isinstance(n, Ticked):
        out["events"] = [event(e) for e in n.events]
    return out


def event(e: Event) -> JSON:
    """One of the world's events as JSON-ready data."""
    out = plain(e)
    out["kind"] = type(e).__name__
    return out
