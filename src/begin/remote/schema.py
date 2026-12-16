"""The shape of everything the server sends, as JSON Schema, and the protocol's version [E].

The schema is generated from the type hints of the feed's dataclasses (and the game's own, which the feed carries
as they are), so it can't fall behind the code. It is committed as docs/protocol/schema.json for screens written
in other languages to read, and tests/test_remote_feed.py fails when the two differ or when the shape changes
without `PROTOCOL_VERSION` going up: a screen refuses a server that speaks another version.

    python -m begin.remote.schema > docs/protocol/schema.json
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
import types
import typing
from enum import Enum
from typing import Any, Literal, Union

from ..content.schema import ShipClass
from ..session import news
from ..sim import events
from .catalogue import Catalogue
from .feed import Picture
from .values import JSON

PROTOCOL_VERSION = 10

NUMBER: JSON = {"type": ["number", "null"]}       # null: not a finite number (an unbounded range)


class _Builder:
    def __init__(self) -> None:
        self.defs: dict[str, JSON] = {}

    def of(self, hint: Any, whole_classes: bool = False) -> JSON:
        if hint is Any or hint is object:
            return {}
        if hint is type(None) or hint is None:
            return {"type": "null"}
        if hint is bool:
            return {"type": "boolean"}
        if hint is int:
            return {"type": "integer"}
        if hint is float:
            return dict(NUMBER)
        if hint is str:
            return {"type": "string"}
        if hint is events.Event:
            return {"$ref": "#/event"}              # any of the world's events, tagged with its kind
        if hint is ShipClass and not whole_classes:
            return {"type": "string", "description": "a ship class id (see the catalogue)"}
        origin = typing.get_origin(hint)
        args = typing.get_args(hint)
        if origin is Literal:
            return {"enum": list(args)}
        if origin in (Union, types.UnionType):
            return {"anyOf": [self.of(a, whole_classes) for a in args]}
        if origin in (list, set, frozenset) or (origin is tuple and len(args) == 2 and args[1] is Ellipsis):
            return {"type": "array", "items": self.of(args[0], whole_classes) if args else {}}
        if origin is tuple:
            return {"type": "array", "prefixItems": [self.of(a, whole_classes) for a in args],
                    "minItems": len(args), "maxItems": len(args)}
        if origin is dict:
            return {"type": "object", "additionalProperties": self.of(args[1], whole_classes)}
        if isinstance(hint, type) and issubclass(hint, Enum):
            return {"enum": [m.value for m in hint]}
        if isinstance(hint, type) and dataclasses.is_dataclass(hint):
            return self.dataclass(hint, whole_classes)
        raise TypeError(f"no schema for {hint!r}")

    def dataclass(self, cls: type, whole_classes: bool = False, kind: bool = False) -> JSON:
        name = cls.__name__ + ("_kind" if kind else "")
        if name not in self.defs:
            self.defs[name] = {}                       # placeholder: recursive types end here
            hints = typing.get_type_hints(cls, vars(sys.modules[cls.__module__]))
            props: dict[str, JSON] = {}
            required: list[str] = []
            for f in dataclasses.fields(cls):
                if f.name.startswith("_"):
                    continue
                key = "what" if kind and f.name == "kind" else f.name     # as remote/news.py tags them
                props[key] = self.of(hints[f.name], whole_classes)
                if f.default is not None:
                    required.append(key)
            if kind:
                props["kind"] = {"const": cls.__name__}
                required.append("kind")
            self.defs[name] = {"type": "object", "properties": props, "required": required,
                               "additionalProperties": False}
        return {"$ref": f"#/$defs/{name}"}


def schema() -> JSON:
    """The whole protocol's shape: a picture, the catalogue, and every kind of news and event."""
    b = _Builder()
    root = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "BEGIN : TREK game server protocol",
        "version": PROTOCOL_VERSION,
        "picture": b.dataclass(Picture),
        "catalogue": b.dataclass(Catalogue, whole_classes=True),
        "news": {"anyOf": [b.dataclass(c, kind=True) for c in _news_kinds()]},
        "event": {"anyOf": [b.dataclass(c, kind=True) for c in _event_kinds()]},
    }
    root["$defs"] = dict(sorted(b.defs.items()))
    return root


def digest(s: JSON | None = None) -> str:
    """A short fingerprint of the schema: it changes whenever the protocol's shape does."""
    text = json.dumps(schema() if s is None else s, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _news_kinds() -> list[type]:
    return list(typing.get_args(news.News))


def _event_kinds() -> list[type]:
    out: list[type] = []

    def walk(cls: type) -> None:
        sub: type
        for sub in cls.__subclasses__():
            out.append(sub)
            walk(sub)

    walk(events.Event)
    return sorted(out, key=lambda c: c.__name__)


if __name__ == "__main__":
    json.dump(schema(), sys.stdout, indent=1, sort_keys=False)
    sys.stdout.write("\n")
