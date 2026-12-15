"""A picture as the changes since the last one [E].

A battle's picture is a tree of dicts. `diff(old, new)` keeps only what changed: a dict that changed in part is
described by its changed keys (recursively), keys that went away are listed under `REMOVED`, and anything else
that changed (a number, a list, a string) is sent whole. `apply(old, changes)` rebuilds `new` exactly.

Over a local socket every message arrives, in order, so the base for the next changes is simply the last
picture *sent*: a screen that falls behind skips pictures, and the next changes are taken against the last one
it actually got. Games over unreliable networks have to wait for the receiver to confirm a picture before using
it as a base; this one doesn't.

    >>> a = {"tick": 1, "own": {"1": {"x": 0.0, "y": 0.0}}, "gone": []}
    >>> b = {"tick": 2, "own": {"1": {"x": 5.0, "y": 0.0}}, "gone": [3]}
    >>> diff(a, b)
    {'tick': 2, 'own': {'1': {'x': 5.0}}, 'gone': [3]}
    >>> apply(a, diff(a, b)) == b
    True
"""

from __future__ import annotations

from typing import Any

JSON = Any
REMOVED = "$removed"      # no game key starts with "$"


def diff(old: JSON, new: JSON) -> JSON:
    """What changed from `old` to `new`; `{}` when nothing did. Only dicts are compared in part."""
    if not (isinstance(old, dict) and isinstance(new, dict)):
        return new
    out: dict[str, JSON] = {}
    for k, v in new.items():
        if k not in old:
            out[k] = v
        else:
            was = old[k]
            if was != v:
                out[k] = diff(was, v) if isinstance(was, dict) and isinstance(v, dict) else v
    gone = [k for k in old if k not in new]
    if gone:
        out[REMOVED] = gone
    return out


def apply(old: JSON, changes: JSON) -> JSON:
    """`old` with `changes` applied: the picture `changes` was taken towards. `old` is left as it was."""
    if not (isinstance(old, dict) and isinstance(changes, dict)):
        return changes
    out = dict(old)
    for k in changes.get(REMOVED, ()):
        out.pop(k, None)
    for k, v in changes.items():
        if k == REMOVED:
            continue
        was = out.get(k)
        out[k] = apply(was, v) if isinstance(was, dict) and isinstance(v, dict) else v
    return out
