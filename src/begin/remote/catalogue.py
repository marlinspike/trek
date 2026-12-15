"""What never changes during a battle, sent to a screen once: ship classes, hulls, weapons, factions, rules [E].

A picture names a ship's class by its id (`values.plain`); the screen looks the class up here, for her hull's
shapes, her arcs, her colours and her names. The rules carry the numbers a screen needs to draw what moves
(ticks per cycle, the range of beams and tractors), and `layouts` where each class's systems sit in her hull,
for the target schematic.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from ..content.schema import ContentDB, Faction, ProbeDef, ShipClass, TorpedoDef
from ..sim.condition import Layout, layout
from ..sim.rules import Rules
from ..sim.systems.sensors import PLASMA_LIFE
from .values import JSON, plain


@dataclass(frozen=True, slots=True)
class Catalogue:
    classes: dict[str, ShipClass]
    torpedoes: dict[str, TorpedoDef]
    probes: dict[str, ProbeDef]
    factions: dict[str, Faction]
    rules: Rules
    layouts: dict[str, tuple[Layout, ...]]   # by class id
    plasma_life: float                       # cycles a plasma trail lingers: how a screen fades one
    dt: float                                # cycles in a tick (the rules' dt)


def catalogue(content: ContentDB, rules: Rules) -> Catalogue:
    return Catalogue(classes=dict(content.classes), torpedoes=dict(content.torpedoes), probes=dict(content.probes),
                     factions=dict(content.factions), rules=rules,
                     layouts={cid: layout(c) for cid, c in content.classes.items()}, plasma_life=PLASMA_LIFE,
                     dt=rules.dt)


def encode(c: Catalogue) -> JSON:
    """The catalogue as JSON-ready data: classes in full here, where a picture gives only their ids."""
    out = plain(dataclasses.replace(c, classes={}))
    out["classes"] = {cid: _whole(cls) for cid, cls in c.classes.items()}
    return out


def _whole(cls: ShipClass) -> JSON:
    return {f.name: plain(getattr(cls, f.name)) for f in dataclasses.fields(cls)
            if not f.name.startswith("_") and not (getattr(cls, f.name) is None and f.default is None)}
