"""The target's systems as our sensors and gunners know them: her schematic and a row per system group.

Click a system on the schematic, or its row, to aim precision fire at it; click the aim again (or Hull) to fire at her
hull. What is drawn comes from `sim.condition.picture`: our latest scan, the systems our hits were seen to damage,
and an estimate of her repairs since. Unknown systems are drawn faint, never guessed at.
"""

from __future__ import annotations

import math
from functools import partial
from typing import TYPE_CHECKING

import pygame

from ..sim.commands import SelectTarget
from ..sim.condition import GROUPS, GroupSeen, Picture, SystemSeen, picture
from ..sim.ship import SHIELD_FACINGS, TARGETABLE_GROUPS, Kind
from . import gfx, theme
from .hulls import draw_hull, transform

if TYPE_CHECKING:
    from ..sim.observation import ContactView
    from ..sim.ship import Ship
    from .battle_scene import BattleScene

# which aim a click on a system of each kind means (transporters can't be aimed at)
KIND_GROUP: dict[Kind, str] = {k: g for g, _ in GROUPS for k in TARGETABLE_GROUPS[g]}
GROUP_TIPS = {
    None: "Fire at her hull: the fastest way to destroy her",
    "propulsion": "Her warp drives and impulse engine. Wrecked, she can't run; aimed hits are slow for her to mend",
    "weapons": "Her phaser banks, torpedo tubes and probe launchers. A hurt bank or tube can't fire until mended",
    "shields": "Her shield generators. A wrecked one leaves a hole to fire and beam through",
    "power": "Her reactors and batteries. Without power her life support fails",
    "sensors": "Her sensors and computer. Blind, she fights by guesswork",
    "cloak": "Her cloaking device. Wrecked, she can't hide; her crews can't mend it in space",
    "tractor": "Her tractor beam: cut it and she lets go of us",
    "crew": "Life support and the crew decks: heavy casualties, little damage to the hull. The way to board her",
    "relay": "Her vinculum relay: cut it and her drones go dormant",
}
ROW = 15                    # pixels per system row
STATE_COLOR = {"out": theme.ALERT, "damaged": theme.CAUTION, "whole": theme.GOOD, "seen": theme.GOOD,
               "unknown": theme.TEXT_FAINT}


def soon(cycles: float) -> str:
    """'~25s' for an estimate: rounded the way an officer would say it."""
    if cycles < 10:
        return f"~{max(1, round(cycles))}s"
    if cycles < 60:
        return f"~{int(round(cycles / 5.0)) * 5}s"
    return f"~{int(round(cycles / 60.0))}m"


def group_line(g: GroupSeen, pic: Picture, c: ContactView) -> tuple[str, str, theme.Color]:
    """A row's state word or count, the detail at its right, and the state's colour."""
    st = g.state
    col = STATE_COLOR["out" if g.key == "propulsion" and pic.engines_out else st]
    if g.key == "crew":
        if c.assessed is not None and c.assessed.power_out:
            return "failing", "power out: her crew has moments left", theme.ALERT
        if pic.crew is None:
            return "?", "scan to count her crew", theme.TEXT_FAINT
        share = pic.crew / max(1, pic.crew_max)
        return f"{pic.crew}", f"crew of {pic.crew_max}", theme.health_color(share)
    if st == "unknown":
        return "?", "not seen yet", col
    if st == "out" or (g.key == "propulsion" and pic.engines_out):
        state = "OUT"
    elif g.known < g.total and g.whole < g.known:
        state = f"{g.known - g.whole} hurt"        # what our hits showed; the rest not seen since
    else:
        state = f"{g.whole}/{g.total}"
    if g.back_in is not None and (st in ("out", "damaged") or state == "OUT"):
        return state, f"back in {soon(g.back_in)}", col
    detail = f"{g.total - g.known} not seen" if g.known < g.total else ""
    if g.key == "weapons" and c.scan is not None:
        detail = f"{c.scan.charged_banks} charged · {c.scan.loaded_tubes} loaded"
    if g.key == "shields" and g.out:
        detail = f"{g.out} wrecked"
    elif g.key == "cloak" and st == "out":
        detail = "can't mend it in space"
    return state, detail, col


def rows_for(pic: Picture, relay: str | None, room: int) -> list[str | None]:
    """The rows that fit, most useful first: hull, the relay once found, her tractor if she holds ships."""
    keys: list[str | None] = [None]
    tractor = pic.group("tractor") is not None
    if relay:
        keys += ["relay"] + (["tractor"] if tractor else [])     # a hive ship: her relay, and the beam that holds us
    keys += [g.key for g in pic.groups if g.key not in ("tractor", "crew")]
    keys.append("crew")
    if tractor and not relay:
        keys.append("tractor")
    return keys[:max(1, room // ROW)]


def draw_systems(surf: pygame.Surface, area: pygame.Rect, hud: BattleScene, ship: Ship, c: ContactView) -> None:
    """Her schematic on the left, a row per system group on the right."""
    pic = picture(hud.obs, c)
    if pic is None or c.cls is None:
        theme.para(surf, "Not identified yet: close in or scan her to see her systems.", (area.x + 4, area.y + 4),
                   area.width - 8, theme.TEXT_FAINT, 12)
        return
    side = min(area.height, max(96, int(area.width * 0.42)), 180)
    box = pygame.Rect(area.x, area.y, side, side)
    aim = ship.target_subsystem
    relay = hud.obs.weak_point(c.id)
    _schematic(surf, box, hud, ship, c, pic, aim)
    rx = box.right + 10
    _rows(surf, pygame.Rect(rx, area.y, area.right - rx, area.height), hud, ship, c, pic, aim, relay)


def _aim(hud: BattleScene, ship: Ship, tid: int, group: str | None) -> None:
    """Aim at a group; aiming at the one already aimed at goes back to the hull."""
    if group is not None and ship.target_subsystem == group:
        group = None
    hud.issue(SelectTarget(ship_id=ship.id, target=tid, subsystem=group))


def _schematic(surf: pygame.Surface, box: pygame.Rect, hud: BattleScene, ship: Ship, c: ContactView, pic: Picture,
               aim: str | None) -> None:
    assert c.cls is not None
    k = min(box.width, box.height) / 125.0
    cx, cy = box.centerx, box.centery
    draw_hull(surf, c.cls.hull, cx, cy, 0.0, k, theme.HOSTILE_DIM, fill_alpha=0.18)
    aimed_kinds = set(TARGETABLE_GROUPS.get(aim, ())) if aim is not None else set()
    pulse = 0.6 + 0.4 * math.sin(pygame.time.get_ticks() / 260.0)
    for s in pic.systems:
        if s.kind == Kind.SHIELD:
            continue
        (px, py), = transform([s.pos], cx, cy, 0.0, k)
        _dot(surf, s, int(px), int(py), s.kind in aimed_kinds, pulse)
        g = KIND_GROUP.get(s.kind)
        if g is not None:
            hud.ui.add(pygame.Rect(int(px) - 6, int(py) - 6, 12, 12), partial(_aim, hud, ship, c.id, g), _tip(s, g))
    _arcs(surf, cx, cy, 58 * k, c)


def _dot(surf: pygame.Surface, s: SystemSeen, x: int, y: int, aimed: bool, pulse: float) -> None:
    r = 4 if s.kind in (Kind.REACTOR, Kind.DRIVE) else 3
    if not s.known:
        gfx.draw.circle(surf, theme.TEXT_FAINT, (x, y), r, 1)
    elif s.out:
        col = theme.health_color(0.0, True)
        gfx.draw.line(surf, col, (x - r, y - r), (x + r, y + r), 2)
        gfx.draw.line(surf, col, (x - r, y + r), (x + r, y - r), 2)
    else:
        gfx.draw.circle(surf, theme.health_color(1.0 - (s.damage or 0.0) / 100.0), (x, y), r)
    if aimed:
        gfx.draw.circle(surf, theme.dim(theme.CAUTION, pulse), (x, y), r + 4, 1)


def _arcs(surf: pygame.Surface, cx: int, cy: int, rad: float, c: ContactView) -> None:
    """Her shield facings as we last saw them: bright where strong, red where down, grey where unknown."""
    n = len(c.scan.shields) if c.scan is not None else len(c.assessed.shields) if c.assessed is not None else 0
    fresh = c.assessed is not None and (c.scan is None or c.assessed.tick >= c.scan.tick)
    rect = pygame.Rect(0, 0, int(rad * 2), int(rad * 2))
    rect.center = (cx, cy)
    for i in range(n):
        v: float | None = c.scan.shields[i] if c.scan is not None else None
        if fresh and c.assessed is not None and i < len(c.assessed.shields) and c.assessed.shields[i] is not None:
            v = c.assessed.shields[i]
        facing = SHIELD_FACINGS[i % 6]
        a0, a1 = math.radians(90 - (facing + 27)), math.radians(90 - (facing - 27))
        if v is None:
            col = theme.dim(theme.TEXT_FAINT, 0.6)
        elif v <= 0.5:
            col = theme.dim(theme.ALERT, 0.8)
        else:
            col = theme.mix(theme.ALERT, theme.SHIELD, max(0.0, v) / 100.0)
        gfx.draw.arc(surf, col, rect, a0, a1, 2)


def _tip(s: SystemSeen, group: str) -> str:
    from ..sim.ship import KIND_LABEL

    name = KIND_LABEL[s.kind]
    if not s.known:
        state = "not seen yet"
    elif s.out:
        state = "wrecked"
    elif s.whole:
        state = "whole"
    else:
        state = f"about {100 - (s.damage or 0):.0f}%"
    return f"{name}: {state}. Click to aim at her {GROUP_TIPS[group].split('.')[0].lower().removeprefix('her ')}"


def _rows(surf: pygame.Surface, r: pygame.Rect, hud: BattleScene, ship: Ship, c: ContactView, pic: Picture,
          aim: str | None, relay: str | None) -> None:
    y = r.y
    keys = rows_for(pic, relay, r.height)
    words = [_row_words(key, pic, c, relay) for key in keys]
    label_w = max(theme.text_width(w[0], 11, "display") for w in words) + 10
    for key, (name, state, detail, col) in zip(keys, words):
        row = pygame.Rect(r.x, y, r.width, ROW - 1)
        on = aim == key
        hover = row.collidepoint(hud.ui.mouse)
        accent = theme.HIVE if key == "relay" else theme.CAUTION
        if on or hover:
            gfx.draw.rect(surf, theme.mix(theme.BG_INPUT, accent, 0.22 if on else 0.08), row, border_radius=2)
        if on:
            gfx.draw.rect(surf, accent, row, 1, border_radius=2)
        theme.text(surf, name, (row.x + 5, row.y + 1), theme.TEXT if on else theme.TEXT_DIM, 11, "display")
        theme.text(surf, state, (row.x + 5 + label_w, row.y + 1), col, 11)
        room = row.right - 5 - (row.x + 5 + label_w + theme.text_width(state, 11) + 8)
        if detail and room > 30:
            hot = detail.startswith("back in")
            theme.text(surf, theme.fit(detail, 10, room), (row.right - 5, row.y + 2),
                       theme.CAUTION if hot else theme.TEXT_FAINT, 10, anchor="topright")
        tip = GROUP_TIPS.get(key, "")
        if key == "relay" and relay:
            tip = f"Her vinculum relay, in her {relay}: cut it and her drones go dormant"
        hud.ui.add(row, partial(_aim, hud, ship, c.id, key),
                   (tip + (". Click again to fire at her hull" if on and key is not None else "") + " (R cycles)"))
        y += ROW


def _row_words(key: str | None, pic: Picture, c: ContactView, relay: str | None) -> tuple[str, str, str, theme.Color]:
    if key is None:
        if pic.hull is None:
            return "Hull", "?", "not reached yet", theme.TEXT_FAINT
        return "Hull", f"{pic.hull * 100:.0f}%", "", theme.health_color(pic.hull)
    if key == "relay":
        return "Relay", "found", f"in her {relay}" if relay else "", theme.HIVE
    g = pic.group(key)
    if g is None:
        return key.title(), "", "", theme.TEXT_FAINT
    state, detail, col = group_line(g, pic, c)
    return g.label, state, detail, col


__all__ = ["GROUP_TIPS", "KIND_GROUP", "draw_systems", "group_line", "rows_for", "soon"]
