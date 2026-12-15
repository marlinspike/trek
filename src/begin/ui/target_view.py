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

from ..console import target_words
from ..console.target_words import GROUP_TIPS, KIND_GROUP, group_line, row_keys, soon
from ..sim.commands import SelectTarget
from ..sim.condition import Picture, SystemSeen, picture
from ..sim.ship import SHIELD_FACINGS, TARGETABLE_GROUPS, Kind
from . import gfx, theme
from .hulls import draw_hull, transform

if TYPE_CHECKING:
    from ..sim.observation import ContactView
    from ..sim.ship import Ship
    from .battle_scene import BattleScene

ROW = 15                    # pixels per system row


def tone_colour(tone: str) -> theme.Color:
    """A target word's tone (console/target_words.py) as a colour."""
    if tone.startswith("health:"):
        return theme.health_color(float(tone.split(":", 1)[1]))
    return {"alert": theme.ALERT, "caution": theme.CAUTION, "good": theme.GOOD, "hive": theme.HIVE}.get(
        tone, theme.TEXT_FAINT)


def rows_for(pic: Picture, relay: str | None, room: int) -> list[str | None]:
    """The rows that fit, most useful first."""
    return row_keys(pic, relay)[:max(1, room // ROW)]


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
            hud.ui.add(pygame.Rect(int(px) - 6, int(py) - 6, 12, 12), partial(_aim, hud, ship, c.id, g), target_words.system_tip(s, g))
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


def _rows(surf: pygame.Surface, r: pygame.Rect, hud: BattleScene, ship: Ship, c: ContactView, pic: Picture,
          aim: str | None, relay: str | None) -> None:
    y = r.y
    shown = target_words.rows(pic, c, relay)[:max(1, r.height // ROW)]
    label_w = max(theme.text_width(w.name, 11, "display") for w in shown) + 10
    for w in shown:
        key, name, state, detail, col = w.key, w.name, w.state, w.detail, tone_colour(w.tone)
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
        hud.ui.add(row, partial(_aim, hud, ship, c.id, key),
                   (w.tip + (". Click again to fire at her hull" if on and key is not None else "") + " (R cycles)"))
        y += ROW


__all__ = ["GROUP_TIPS", "KIND_GROUP", "draw_systems", "group_line", "rows_for", "soon"]
