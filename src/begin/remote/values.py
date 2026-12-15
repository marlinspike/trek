"""Game values as plain JSON data [E].

`plain` walks dataclasses, enums, tuples, sets and dicts, and turns them into dicts, lists, strings, numbers,
booleans and None. It refuses anything else with `FeedError`, so a new kind of value is noticed the day it is
added instead of being sent as a useless string. A ship class travels as its id: the screen has the catalogue.
A field whose default is None is left out while it is None. Floats are rounded to the precision a screen can
show (motion fields, `MOTION`, to a tenth), which is what keeps the changes between ticks small.
"""

from __future__ import annotations

import dataclasses
from enum import Enum
from typing import Any

from ..content.schema import ShipClass

JSON = Any

DIGITS = 3          # the default: a thousandth is far below anything a screen draws or prints
MOTION_DIGITS = 1   # positions and speeds in world units, courses in degrees: a battle spans tens of thousands
#                     of units, so a tenth is still far below a pixel, and motion is most of what changes each tick
MOTION = frozenset({"x", "y", "vx", "vy", "speed", "course"})
NOT_MOTION = {"not_motion": True}   # field metadata for a field named like motion that isn't (the clock's speed)


class FeedError(TypeError):
    """A value the feed doesn't know how to send."""


def number(v: float, digits: int = DIGITS) -> float | None:
    """A float rounded for the screen; None for a value that isn't a number at all (inf, nan)."""
    if v - v != 0.0:                  # inf and nan: cheaper than math.isfinite on the hot path
        return None
    return round(v, digits) + 0.0     # + 0.0: no "-0.0" flicker in the changes


def plain(v: object, digits: int = DIGITS) -> JSON:
    """`v` as JSON-ready data."""
    t = type(v)
    if t is float:
        return number(v, digits)  # type: ignore[arg-type]
    if v is None or t is int or t is str or t is bool:
        return v
    if t is list or t is tuple:
        return [plain(x, digits) for x in v]  # type: ignore[attr-defined]
    if t is dict:
        return {_key(k): plain(x, digits) for k, x in v.items()}  # type: ignore[attr-defined]
    if t is ShipClass:
        return v.id  # type: ignore[attr-defined]
    fields = _FIELDS.get(t)
    if fields is None and dataclasses.is_dataclass(v) and not isinstance(v, type):
        fields = _FIELDS[t] = tuple((f.name, f.default is None, f.name in MOTION and not f.metadata.get("not_motion"))
                                    for f in dataclasses.fields(v)
                                    if not f.name.startswith("_"))
    if fields is not None:
        out: dict[str, JSON] = {}
        for name, optional, motion in fields:
            x = getattr(v, name)
            tx = type(x)
            if tx is int or tx is str or tx is bool:
                out[name] = x           # the common case, without a call
            elif x is None:
                if not optional:        # an optional field left at None is left out: the schema says so
                    out[name] = None
            elif motion and tx is float:
                out[name] = number(x, MOTION_DIGITS)
            else:
                out[name] = plain(x, digits)
        return out
    if isinstance(v, Enum):
        return plain(v.value, digits)
    if isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return number(v, digits)
    if isinstance(v, dict):
        return {_key(k): plain(x, digits) for k, x in v.items()}
    if isinstance(v, (set, frozenset)):
        return sorted((plain(x, digits) for x in v), key=_order)
    if isinstance(v, (list, tuple)):
        return [plain(x, digits) for x in v]
    raise FeedError(f"the feed can't send a {type(v).__module__}.{type(v).__qualname__}")


_FIELDS: dict[type, tuple[tuple[str, bool, bool], ...]] = {}   # (name, left out at None, motion)


def _key(k: object) -> str:
    if isinstance(k, Enum):
        k = k.value
    if isinstance(k, (str, int)) and not isinstance(k, bool):
        return str(k)
    raise FeedError(f"the feed can't key a dict by {type(k).__qualname__}")


def _order(x: JSON) -> tuple[str, str]:
    return (type(x).__name__, repr(x))
