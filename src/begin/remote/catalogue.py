"""What never changes during a battle, sent to a screen once: ship classes, hulls, weapons, factions, rules [E].

A picture names a ship's class by its id (`values.plain`); the screen looks the class up here, for her hull's
shapes, her arcs, her colours and her names. The rules carry the numbers a screen needs to draw what moves
(ticks per cycle, the range of beams and tractors), and `layouts` where each class's systems sit in her hull,
for the target schematic.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from ..console import controls, hud_words
from ..console.wheels import WheelSlice, as_sent, load_wheels
from ..paths import config_dir
from ..crew.career import STYLES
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
    tips: dict[str, str]                     # the side panels' fixed tooltips (console/hud_words.py)
    styles: dict[str, str]                   # a career style's name by its key, for the status line (crew/career.py)
    controls: list[tuple[str, str]]          # the Controls page (F1): keys and what they do (console/controls.py)
    wheels: dict[str, list[WheelSlice]]      # [E] the command wheel's slices for an enemy, an ally, our own ship
    aim_groups: list[str | None]             # what R steps the aim through: whole ship first (hud.SUB_GROUPS)


def catalogue(content: ContentDB, rules: Rules) -> Catalogue:
    return Catalogue(classes=dict(content.classes), torpedoes=dict(content.torpedoes), probes=dict(content.probes),
                     factions=dict(content.factions), rules=rules,
                     layouts={cid: layout(c) for cid, c in content.classes.items()}, plasma_life=PLASMA_LIFE,
                     dt=rules.dt, tips={"pd": hud_words.PD_TIP, "damage": hud_words.DAMAGE_TIP,
                                        "shields": hud_words.SHIELDS_TIP},
                     styles={k: st.name for k, st in STYLES.items()}, controls=list(controls.CONTROLS),
                     wheels=as_sent(load_wheels(config_dir() / "wheel.toml")), aim_groups=list(hud_words.AIM_GROUPS))


def encode(c: Catalogue) -> JSON:
    """The catalogue as JSON-ready data: classes in full here, where a picture gives only their ids."""
    out = plain(dataclasses.replace(c, classes={}))
    out["classes"] = {cid: _whole(cls) for cid, cls in c.classes.items()}
    return out


def _whole(cls: ShipClass) -> JSON:
    return {f.name: plain(getattr(cls, f.name)) for f in dataclasses.fields(cls)
            if not f.name.startswith("_") and not (getattr(cls, f.name) is None and f.default is None)}
