"""The command wheel's slices [E]: each a console line, read from `content/data/wheel.toml` or the captain's own
`config/wheel.toml` (kind by kind). Shared by the Pygame wheel (ui/wheel.py) and the game server, which sends them
to other screens in the catalogue (remote/catalogue.py)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

WHEEL_FILE = Path(__file__).resolve().parent.parent / "content" / "data" / "wheel.toml"


@dataclass
class Slice:
    label: str
    line: str = ""
    station: str | None = None
    ring: list[Slice] = field(default_factory=list)


def _slice(d: dict[str, object], station: str | None = None) -> Slice:
    st = d.get("station", station)
    raw = d.get("ring")
    ring = raw if isinstance(raw, list) else []
    return Slice(str(d.get("label", "?")), str(d.get("line", "")), str(st) if st else None,
                 [_slice(r, str(st) if st else None) for r in ring if isinstance(r, dict)])


def load_wheels(override: Path | None = None) -> dict[str, list[Slice]]:
    """{'enemy': [...], 'ally': [...], 'own': [...]}: the captain's file wins, kind by kind."""
    wheels: dict[str, list[Slice]] = {}
    for path in (WHEEL_FILE, override):
        if path is None or not path.exists():
            continue
        try:
            data = tomllib.loads(path.read_text())
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for kind in ("enemy", "ally", "own"):
            rows = data.get(kind)
            if isinstance(rows, list) and rows:
                wheels[kind] = [_slice(r) for r in rows if isinstance(r, dict)][:8]
    return wheels


def fill(line: str, ship: str, me: str, target: str | None) -> str:
    return line.replace("{ship}", ship).replace("{me}", me).replace("{target}", target or ship)


@dataclass(frozen=True)
class WheelChoice:
    """A choice in a slice's second ring."""
    label: str
    line: str
    station: str | None


@dataclass(frozen=True)
class WheelSlice:
    """A slice as a screen gets it: its line, or the choices of its second ring."""
    label: str
    line: str
    station: str | None
    ring: tuple[WheelChoice, ...]


def as_sent(wheels: dict[str, list[Slice]]) -> dict[str, list[WheelSlice]]:
    return {kind: [WheelSlice(s.label, s.line, s.station, tuple(WheelChoice(r.label, r.line, r.station) for r in s.ring))
                   for s in slices] for kind, slices in wheels.items()}


__all__ = ["Slice", "WHEEL_FILE", "WheelChoice", "WheelSlice", "as_sent", "fill", "load_wheels"]
