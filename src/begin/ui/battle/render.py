"""Drawing the battle screen: map, panels, printouts, banners and the overlays (help, damage, scan, debrief).

Part of `BattleScene` (see `ui/battle_scene.py`), which mixes these methods in; they share its state."""

from __future__ import annotations

import math
import time
from functools import lru_cache, partial
from typing import TYPE_CHECKING, Sequence

import pygame

from ...console import debrief_words
from ...sim.ship import Kind
from .. import comms_view, counsel_view, lesson_view, officer_view, order_marks, stock_view, theme
from ..tactical import lerp_pose
from ..hud import TABS_MIN_HEIGHT, Panel, TargetPanel, WeaponsPanel, diagram_legend, hull_diagram
from ...session.news import ALERT_TONE
from .common import (TONE_COLOR, CONTROLS, RED_ALERT_FLOOR, RED_ALERT_PERIOD, RED_ALERT_PULSE, RED_ALERT_SETTLE, SPEEDS,
                     LogLine)
from .stage import COMMS_FRESH, news_key
from .state import SceneState
from .. import gfx

if TYPE_CHECKING:
    from ..battle_scene import BattleScene

LOG_SIZE = 12        # the log's lettering
LOG_ROW = 16         # pixels from one row of the log to the next
LOG_INDENT = 14      # a wrapped line's later rows sit this far in, so each line reads as one
PRINTOUT_PX = 12     # the printout's lettering
PRINTOUT_ROW = 15    # pixels from one row of the printout to the next
LOW_CARD_ROOM = 520  # a card at the map's foot goes beside the printout when this much is left, otherwise above it


@lru_cache(maxsize=1024)
def _log_rows(text: str, family: str, width: int) -> tuple[str, ...]:
    """A log line broken into rows that fit `width`, the later rows `LOG_INDENT` narrower (cached: the log is
    drawn every frame and its lines don't change). A line that fits is kept exactly as written."""
    if theme.text_width(text, LOG_SIZE, family) <= width:
        return (text,)
    first = theme.wrap(text, LOG_SIZE, width, family)[0]
    used = 0                                   # how much of `text` the first row took, spacing as written
    for word in first.split(" "):
        used = text.index(word, used) + len(word)
    rest = theme.wrap(text[used:].strip(), LOG_SIZE, max(40, width - LOG_INDENT), family)
    return (first, *(r for r in rest if r))


class RenderMixin(SceneState):
    def _drawn_at(self: BattleScene, alpha: float) -> comms_view.Where:
        """Where the map draws each ship this frame (blended between ticks, eased when found again)."""
        was, seen = self.prev, self.now

        def where(sid: int) -> tuple[float, float] | None:
            b = seen.ships.get(sid) if seen is not None else None
            if b is None:
                return None
            x, y, _ = self.view.ease(sid, lerp_pose(was.ships.get(sid) if was else None, b, alpha), b, seen)
            return x, y
        return where

    def _keep_names_off(self: BattleScene, where: comms_view.Where) -> None:
        """Ships' names keep off the cards, the mood marks, a call's waves and a printout."""
        p = self.player
        marks = comms_view.mood_marks(self.obs, self.cam, self.comms, self.map_rect, p.target if p else None, where)
        pr = self.printout_rect()
        self.view.keep_out = (self.stage.cards + comms_view.mark_rects(marks) + ([pr] if pr else [])
                              + comms_view.wave_room(self.obs, self.cam, self.player_id, self.comms, time.monotonic(),
                                                     where))
        self.view.scale_floor = pr.top if pr else None       # the scale bar stands above the printout, not under it

    def draw(self: BattleScene, surf: pygame.Surface) -> None:
        self.ui.begin_frame()
        m, W, H = self.map_rect, surf.get_width(), surf.get_height()
        for strip in ((0, 0, W, m.top), (0, m.bottom, W, H - m.bottom), (0, m.top, m.left, m.height),
                      (m.right, m.top, W - m.right, m.height)):
            surf.fill((5, 9, 18), strip)    # the map paints its own field: only the frame round it is cleared
        alert = self._red_alert()
        theme.set_alert(alert)
        if alert > 0 and not self._was_alert:
            self.audio.play("alert", time.monotonic(), 0.0, 0.6)
        self._was_alert = alert > 0
        tick_len = self.clock.tick_length
        alpha = 1.0 if self.paused else max(0.0, min(1.0, self.acc / tick_len))
        obs = self.obs
        p = self.player
        where = self._drawn_at(alpha)
        self._keep_names_off(where)
        self.view.draw(surf, obs, self.prev, self.now, alpha, self.player_id,
                       p.target if p else None, p.target_subsystem if p else None, self.selected_ally)
        self.ui.add(self.map_rect, lambda: None)
        acts = self.crew.officer_activity(obs)
        officer_view.draw_intent(surf, self.cam, obs, p, acts, self.crew.officer_name)
        if self.prefs.map_orders:
            order_marks.draw_orders(surf, self.cam, obs, p)
        self._draw_preview(surf)
        comms_view.draw_map(surf, self.cam, self.obs, self.player_id, self.comms, time.monotonic(),
                            self.map_rect, p.target if p else None, where)
        mission = self.crew.mission()
        if mission is not None:
            counsel_view.draw_marks(surf, self.cam, mission, self.now.ships, self.map_rect, time.monotonic())
        shown = self._pick_card()
        cards = self._map_overlay_text(surf, shown)
        counsel_box = None
        tbox: pygame.Rect | None = None
        if self.counsel_open and not obs.outcome.over:
            area = counsel_view.counsel_rect(self.map_rect)
            if self._proposal_height() and self.map_rect.right - area.right <= 300:
                area.height -= self._proposal_height() + 14     # no room beside it: the proposal sits below the counsel
            counsel_box = counsel_view.draw_counsel(surf, area, self.crew.counsel(), self.ui,
                                      lambda plan: self._follow(plan, None), self._follow,
                                      lambda: self.toggle_counsel(False), self.counsel_ran, time.monotonic(),
                                      self.paused, self.crew.counsel_goal.text if self.crew.counsel_goal else "",
                                      lambda: self.crew.counsel_order("general"))
        else:
            left, top = self.map_rect.x + 14, self.map_rect.y + 36
            span = pygame.Rect(left, top, officer_view.PANEL_W, 1)
            for c in sorted((c for c in cards if c is not None), key=lambda c: c.top):
                if c.top > self.map_rect.y + 6 and c.left < span.right and c.right > span.left and c.bottom > top:
                    top = c.bottom + 4          # below the banners and corner cards it would cover
            tv = self.crew.tactic_view() if not self.stock_open else None
            if tv is not None:              # [E] the chosen tactic, above the officers' card
                tbox = stock_view.draw_strip(surf, (left, top), officer_view.PANEL_W, tv)
                cards.append(tbox)
                top = tbox.bottom + 6
            if not self.stock_open:         # taking stock: the read sits where the officers' card would
                panel = officer_view.draw_panel(surf, (left, top), acts,
                                                self.crew.officer_name, obs.tick, obs.rules.ticks_per_cycle,
                                                self.subs.speaking)
                cards.append(panel)
                if panel is not None and self._conn_on_card():
                    self.ui.add(panel, lambda: self.run_console("I have the bridge"), "Take the bridge back")
        self.counsel_box = counsel_box
        cards.append(counsel_box)
        printout = self.printout_box = self._draw_printout(surf)
        cards.append(printout)
        self._draw_focus(surf)
        lift = self._proposal_height()
        area = self.low_area(self.map_rect)          # off the printout, as the proposal is
        area = pygame.Rect(area.x, area.y, area.width, max(0, area.height - lift)) if lift else area
        if counsel_box is not None:      # subtitles keep to the open part of the map
            area = area.clip(pygame.Rect(counsel_box.right + 8, area.y, area.right - counsel_box.right - 8, area.height))
        if tbox is not None:             # [E] and clear of the tactic's strip: beside it, or below it if narrow
            beside = pygame.Rect(tbox.right + 8, area.y, area.right - tbox.right - 8, area.height)
            area = area.clip(beside if beside.width >= 520 else
                             pygame.Rect(area.x, tbox.bottom + 6, area.width, area.bottom - tbox.bottom - 6))
        st = self.stock() if self.stock_open else None
        floor = (stock_view.chips_top(self.map_rect, st) if st is not None
                 else stock_view.check_rect(self.map_rect, self.check).y if self.check is not None else None)
        if printout is not None:         # spoken lines keep above a printout: never one text over another
            floor = printout.y if floor is None else min(floor, printout.y)
        if floor is not None:            # [E] spoken lines keep above the tactics or the officer's report
            area = area.clip(pygame.Rect(area.x, area.y, area.width, max(0, floor - 8 - area.y)))
        if self.stage.subtitle:          # one card at a time: otherwise the line waits in the log
            cards.append(self.subs.draw(surf, area, self._keep_clear(p), self._other_ships(p), [self.view.scale_rect]))
        cards.append(self._draw_proposal(surf))
        self.stage.cards = [c for c in cards if c is not None]
        if self.check is not None:
            secs = max(0.0, self.check_until - time.monotonic())
            stock_view.draw_check(surf, self.map_rect, self.check, self.ui, lambda: self.answer_check("next"),
                                  lambda: self.answer_check("keep"), lambda: self.answer_check("stock"), secs,
                                  f"{self.effective_speed():.2g}×")
        if self.stock_open:
            if st is None:
                self.take_stock(False)
            else:
                rate = "paused" if self.paused else f"{self.effective_speed():.2g}×"
                stock_view.draw(surf, self.cam, st, self.now.ships, self.player_id, self.map_rect, self.ui,
                                self.choose_tactic, 0, rate, self.view.label_rects + self.stage.cards)
        self._draw_wheel(surf)
        self._bottom(surf)
        self._column(surf)
        if self.overlay:
            self._draw_overlay(surf)
            gfx.set_stage((0, 0, 0, 0))          # a page over the map: no viewscreen edge on it
        if self.toast and (self.prefs.classic or self.prefs.subtitles == "off"):
            msg, col, t = self.toast
            w = theme.text_width(msg, 13) + 24
            r = pygame.Rect(0, 0, w, 30)
            low = self.low_area(self.map_rect)
            r.midbottom = (low.centerx, low.bottom - 14)
            theme.shadow(surf, r)
            gfx.draw.rect(surf, theme.BG_PANEL_HI, r, border_radius=4)
            gfx.draw.rect(surf, col, r, 1, border_radius=4)
            theme.text(surf, msg, r.center, col, 13, anchor="center")
        self.ui.draw_tooltip(surf)
        theme.set_alert(0.0)
        now = time.monotonic()
        for name, x, y in self.view.take_sounds():
            if name == "lock":                      # our own console: heard dead centre, wherever the target is
                self.audio.play(name, now, 0.0, 0.7)
                continue
            heard = self._heard_at(x, y)
            if heard is not None:
                self.audio.play(name, now, *heard)
        self._hear_channels(now)
        p = self.player
        drive = min(1.0, p.warp / 9.0) if p is not None and p.alive else 0.0
        self.audio.tick(now, drive, running=p is not None and p.alive and not self.paused and not self.obs.outcome.over)

    def _keep_clear(self: BattleScene, p: object) -> list[tuple[float, float]]:
        """Screen points nothing of ours may cover: our ship and her target."""
        pts = []
        for sid in (self.player_id, getattr(p, "target", None)):
            pose = self.now.ships.get(sid) if sid is not None else None
            if pose is not None:
                pts.append(self.cam.to_screen(pose[0], pose[1]))
        return pts

    def _other_ships(self: BattleScene, p: object) -> list[tuple[float, float]]:
        """[E] Screen points of every other ship we know of on the map: a card covers them only if it must."""
        keep = {self.player_id, getattr(p, "target", None)}
        r = self.map_rect
        out = []
        for sid, pose in self.now.ships.items():
            if sid not in keep:
                pt = self.cam.to_screen(pose[0], pose[1])
                if r.collidepoint(pt):
                    out.append(pt)
        return out

    def _hear_channels(self: BattleScene, now: float) -> None:
        """A hail channel opening or closing gets its whistle."""
        for sid, ch in self.comms.channels.items():
            was = self._channels.get(sid)
            if ch.status != was:
                if ch.status == "open" and was != "open":
                    self.audio.play("hail_open", now, 0.0, 0.7)
                elif ch.status == "closed" and was == "open":
                    self.audio.play("hail_close", now, 0.0, 0.7)
                self._channels[sid] = ch.status

    def _red_alert(self: BattleScene) -> float:
        """How red the panel borders are right now: a slow pulse while the ship is in a fight, else 0."""
        if not self.clock.in_battle():
            return 0.0
        now = time.monotonic()
        if not self._was_alert:
            self._alert_since = now
        # it pulses while the alert is new, then settles to a steady edge so a long fight isn't one long flash
        settle = max(0.0, min(1.0, (now - self._alert_since - RED_ALERT_SETTLE) / 2.0))
        beat = 0.5 + 0.5 * math.sin((now - self._alert_since) * math.tau / RED_ALERT_PERIOD)
        return RED_ALERT_FLOOR + RED_ALERT_PULSE * ((1 - settle) * beat + settle * 0.35)

    def _pick_card(self: BattleScene) -> str | None:
        """The one transient card the map shows this frame (see `stage.py`)."""
        m = self.crew.mission()
        news = None
        if m is not None:
            _, hint, tone, _ = counsel_view.mission_lines(m)
            news = news_key(m.state, m.kind, hint, tone)
        elif (lesson := self.campaign.lesson()) is not None:
            news = ("lesson", lesson.step)              # a new step is news, like a mission's turn
        sub = self.subs.current
        return self.stage.pick(
            time.monotonic(), counsel=self.counsel_open and not self.obs.outcome.over,
            proposal=self._proposal_height() > 0,
            comms=comms_view.talking(self.comms, self.obs, COMMS_FRESH),
            urgent=sub is not None and sub.urgent, news=news,
            hover=self._mission_box is not None and self._mission_box.collidepoint(self.ui.mouse),
            subtitle=sub is not None)

    def _map_overlay_text(self: BattleScene, surf: pygame.Surface, shown: str | None) -> list[pygame.Rect | None]:
        """The map's own writing (the clock, the speed, the banners, the title) and the cards in its top right
        corner. Returns the areas they cover, so ships' names keep off them."""
        r = self.map_rect
        t = self.obs.time
        slow = self.check_slow
        rate = min(self.speed, slow[1]) if slow is not None and self.speed == slow[0] else self.speed
        state = "PAUSED" if self.paused else f"{rate:g}×"      # [E] a check-in's slow rate shows as it runs
        col = theme.CAUTION if self.paused else theme.GOOD
        theme.text(surf, f"Cycle {t:7.1f}", (r.x + 14, r.y + 10), theme.TEXT, 14, "mono")
        theme.text(surf, state, (r.x + 130, r.y + 10), col, 14, "mono", weight="medium")
        x = r.x + 130 + theme.text_width(state, 14, "mono", "medium") + 16
        if self.focus_k > 0.05:                 # tactical focus: the battle has stepped back while you give an order
            eff = self.effective_speed()
            tag = f"FOCUS {eff:.2g}×" if eff > 0.01 else "FOCUS ‖"
            theme.text(surf, tag, (x, r.y + 12), theme.mix(theme.TEXT_DIM, theme.CAUTION, self.focus_k), 11,
                       weight="semibold")
            x += theme.text_width(tag, 11, weight="semibold") + 16
        if self.condition is not None:
            tag = f"CONDITION {self.condition.upper()}"
            theme.text(surf, tag, (x, r.y + 12), TONE_COLOR[ALERT_TONE[self.condition]], 11, weight="semibold")
            x += theme.text_width(tag, 11, weight="semibold") + 16
        if self.recording is not None:
            tag = f"● REC {self.recording.name}"
            blink = (pygame.time.get_ticks() // 600) % 2 == 0
            theme.text(surf, tag, (x, r.y + 12), theme.ALERT if blink else theme.dim(theme.ALERT, 0.6), 11,
                       weight="semibold")
            x += theme.text_width(tag, 11, weight="semibold") + 16
        if self.style is not None:
            from ...crew.career import STYLES

            tag = STYLES[self.style].name.upper() + (" · broken" if self.style_broken else "")
            theme.text(surf, tag, (x, r.y + 12), theme.TEXT_FAINT if self.style_broken else theme.CREW, 11,
                       weight="semibold")
            x += theme.text_width(tag, 11, weight="semibold") + 16
        if theme.border() != theme.BORDER:      # after the speed or PAUSED, never on top of it
            theme.text(surf, "RED ALERT", (x, r.y + 12), theme.mix(theme.TEXT_DIM, theme.ALERT, 0.8), 11,
                       weight="semibold")
            x += theme.text_width("RED ALERT", 11, weight="semibold") + 16
        cards: list[pygame.Rect | None] = [pygame.Rect(r.x + 8, r.y + 6, x - r.x - 8, 24)]
        title = theme.text(surf, self.clock.title, (r.right - 14, r.y + 10), theme.TEXT_DIM, 12, anchor="topright")
        rng = theme.text(surf, f"range {self.display_range():,.0f}  ·  F1 controls", (r.right - 14, r.y + 28),
                         theme.TEXT_FAINT, 11, anchor="topright")
        cards += [title.union(rng).inflate(8, 6)]
        banner_top = r.y + 10
        if self.paused and not self.obs.outcome.over and not self.stock_open:
            # hard to miss: nothing moves, charges or reloads while paused
            msg = "PAUSED  ·  press Space to run"
            b = pygame.Rect(0, 0, theme.text_width(msg, 14, weight="semibold") + 32, 30)
            b.midtop = (r.centerx, banner_top)
            _below(b, cards)                # a narrow map: below the status line and the title rather than over them
            banner_top = b.top
            if self.counsel_open:           # beside the counsel, or at the foot of the map if there's no room
                c = counsel_view.counsel_rect(r)
                if b.colliderect(c):
                    b.left = c.right + 12
                    if b.right > r.right - 8:
                        b.midbottom = (r.centerx + c.width // 2, r.bottom - 34)
                        b.left = max(b.left, c.right + 12)
                        if b.right > r.right - 8:
                            b.midbottom = (r.centerx, r.bottom - 34)
            theme.shadow(surf, b)
            gfx.draw.rect(surf, theme.BG_PANEL_HI, b, border_radius=4)
            gfx.draw.rect(surf, theme.CAUTION, b, 1, border_radius=4)
            theme.text(surf, msg, b.center, theme.CAUTION, 14, weight="semibold", anchor="center")
            cards.append(b)
        # [E] taking stock: the read holds the top left, and the game is stopped; who has the conn can wait
        conn = None if self._conn_on_card() or self.stock_open else self._draw_conn_banner(surf, banner_top + (36 if self.paused and not self.obs.outcome.over else 0),
                                      [c for c in cards if c is not None])
        if conn is not None:
            cards.append(conn)
        y = r.y + 48
        for names, eta in self.readout.inbound():
            # reinforcements on the way: a countdown that pulses as they get close
            close = eta < 15
            pulse = 0.5 + 0.5 * math.sin(time.monotonic() * math.tau / 0.9) if close else 1.0
            col = theme.mix(theme.TEXT_DIM, theme.GOOD, 0.4 + 0.6 * pulse)
            cards.append(theme.text(surf, f"{names}  ·  ETA {eta:4.0f} cycles", (r.right - 14, y), col, 13, "mono",
                                    anchor="topright"))
            y += 20
        corner = r.right - 14 - counsel_view.MISSION_W
        for b in sorted((c for c in cards if c is not None), key=lambda c: c.top):
            if b.right > corner and b.bottom > y and r.y + 6 < b.top < y + 200:
                y = b.bottom + 4            # a narrow map: the corner cards start below a banner they would cover
        return cards + self._corner_cards(surf, shown, y)

    def _corner_cards(self: BattleScene, surf: pygame.Surface, shown: str | None, y: int) -> list[pygame.Rect | None]:
        """The mission and comms cards, in full when it is their turn, else folded to a line each."""
        r = self.map_rect
        now = time.monotonic()
        out: list[pygame.Rect | None] = []
        mission = self.crew.mission()
        self._mission_box = None
        lesson = self.campaign.lesson() if mission is None else None
        if lesson is not None:
            if shown == "mission":
                box = lesson_view.draw_lesson(surf, (r.right - 14, y + 4), lesson)
            else:
                box = pygame.Rect(r.right - 14 - counsel_view.MISSION_W, y + 4, counsel_view.MISSION_W, 26)
                if self.counsel_open and box.colliderect(counsel_view.counsel_rect(r)):
                    box = None
                else:
                    box = lesson_view.draw_lesson_strip(surf, (r.right - 14, y + 4), lesson)
            self._mission_box = box
            out.append(box)
            if box is not None:
                y = box.bottom + 4
        if mission is not None:
            if shown == "mission":
                box = counsel_view.draw_mission(surf, (r.right - 14, y + 4), mission, now)
            else:
                box = pygame.Rect(r.right - 14 - counsel_view.MISSION_W, y + 4, counsel_view.MISSION_W, 26)
                if self.counsel_open and box.colliderect(counsel_view.counsel_rect(r)):
                    box = None            # the counsel is the mission's plans: no room for the strip beside it
                else:
                    box = counsel_view.draw_mission_strip(surf, (r.right - 14, y + 4), mission)
            self._mission_box = box
            out.append(box)
            if box is not None:
                y = box.bottom + 4
        if shown == "comms" and not self.stock_open:     # taking stock: the channel folds to its chip
            out.append(comms_view.draw_card(surf, (r.right - 14, y + 4), self.obs, self.player_id, self.comms, self.ui,
                                            now, self._comms_button))
        else:
            chip = pygame.Rect(r.right - 14 - comms_view.CARD_W, y + 4, comms_view.CARD_W, 26)
            if not (self.counsel_open and chip.colliderect(counsel_view.counsel_rect(r))):
                out.append(comms_view.draw_chip(surf, (r.right - 14, y + 4), self.obs, self.comms, self.ui, now))
        return out

    def _conn_on_card(self: BattleScene) -> bool:
        """The officer with the conn shows on the officers' card at the top left, which then says so and takes
        the click that hands the bridge back: no banner across the map as well. The card is off while the
        counsel is open or the captain takes stock, and then the banner carries it."""
        if self.crew.in_command() is None or self.stock_open or (self.counsel_open and not self.obs.outcome.over):
            return False
        return any(a.role == "conn" for a in self.crew.officer_activity(self.obs))

    def _draw_conn_banner(self: BattleScene, surf: pygame.Surface, top: int,
                          avoid: list[pygame.Rect] | None = None) -> pygame.Rect | None:
        """Who has the conn, when it isn't the captain; click it to take the bridge back."""
        ship, o = self.player, self.crew.in_command()
        if o is None:
            if ship is not None and ship.evasive:
                return self._draw_evasive_banner(surf, top, avoid)
            return None
        msg = f"{o.name.upper()} HAS THE CONN  ·  say \"I have the bridge\" to take it back"
        box = self._banner(surf, msg, top, theme.CREW, avoid)
        self.ui.add(box, lambda: self.run_console("I have the bridge"), "Take the bridge back")
        return box

    def _banner(self: BattleScene, surf: pygame.Surface, msg: str, top: int, col: theme.Color,
                avoid: list[pygame.Rect] | None = None) -> pygame.Rect:
        """A banner across the top of the map, centred: who has the conn, evasive manoeuvres. It drops below
        anything in `avoid` it would cover (the status line and the title, on a narrow map). Returns its box."""
        box = pygame.Rect(0, 0, theme.text_width(msg, 13, weight="semibold") + 32, 28)
        box.midtop = (self.map_rect.centerx, top)
        _below(box, avoid or [])
        theme.shadow(surf, box)
        gfx.draw.rect(surf, theme.BG_PANEL_HI, box, border_radius=4)
        gfx.draw.rect(surf, col, box, 2, border_radius=4)
        theme.text(surf, msg, box.center, col, 13, weight="semibold", anchor="center")
        return box

    def _draw_evasive_banner(self: BattleScene, surf: pygame.Surface, top: int,
                             avoid: list[pygame.Rect] | None = None) -> pygame.Rect:
        """Evasive manoeuvres are on: amber while the helm is dodging; click to end them."""
        dodging = any(a.role == "evasive" and a.kind == "evade" for a in self.crew.officer_activity(self.obs))
        msg = "EVASIVE MANOEUVRES  ·  " + ("dodging torpedoes" if dodging else "watching for torpedoes") + \
              "  ·  any helm order ends them"
        box = self._banner(surf, msg, top, theme.CAUTION if dodging else theme.FRIEND, avoid)
        self.ui.add(box, lambda: self.run_console("evasive off"), "End evasive manoeuvres (or give any helm order)")
        return box

    def _printout_lines(self: BattleScene) -> list[str]:
        """The printout's rows that fit the map, each cut to the width the printout takes."""
        lines = (self.printout or [])[:max(1, min(30, (self.map_rect.height - 54) // PRINTOUT_ROW))]
        if not lines:
            return []
        w = self._printout_width(lines)
        return [theme.fit(t, PRINTOUT_PX, w - 24, "mono") for t in lines]   # a narrow map: long lines are cut, not run on

    def _printout_width(self: BattleScene, lines: list[str]) -> int:
        return min(self.map_rect.width - 24, max(theme.text_width(t, PRINTOUT_PX, "mono") for t in lines) + 24)

    def printout_rect(self: BattleScene) -> pygame.Rect | None:
        """Where the printout sits (the map's lower-left corner), or None while there is none. Taking stock and an
        officer's check-in have the foot of the map to themselves: the printout steps aside until they close."""
        if not self.printout or self.stock_open or self.check is not None:
            return None
        lines = self.printout[:max(1, min(30, (self.map_rect.height - 54) // PRINTOUT_ROW))]
        h = PRINTOUT_ROW * len(lines) + 30
        return pygame.Rect(self.map_rect.x + 12, self.map_rect.bottom - h - 12, self._printout_width(lines), h)

    def low_area(self: BattleScene, r: pygame.Rect) -> pygame.Rect:
        """`r`, a part of the map whose foot holds a card (a proposal, a spoken line, a notice), kept off the printout:
        beside it when there is room for a card there, otherwise above it. Cards never cover the printout."""
        pr = self.printout_rect()
        if pr is None or not pr.colliderect(r):
            return r
        beside = pygame.Rect(pr.right + 8, r.y, r.right - pr.right - 8, r.height)
        if beside.width >= LOW_CARD_ROOM:
            return beside
        return pygame.Rect(r.x, r.y, r.width, max(0, pr.top - 8 - r.y))

    def _draw_printout(self: BattleScene, surf: pygame.Surface) -> pygame.Rect | None:
        """The latest Begin text display, in the map's lower-left corner. Returns the area it covers, so the
        subtitles and the proposal keep clear of it."""
        r = self.printout_rect()
        if r is None:
            return None
        size = PRINTOUT_PX
        lh = PRINTOUT_ROW
        lines = self._printout_lines()
        theme.shadow(surf, r)
        panel = gfx.Surface(r.size, pygame.SRCALPHA)
        panel.fill((*theme.BG_PANEL, 246))     # nearly solid: the map's scale bar mustn't show through the text
        surf.blit(panel, r)
        gfx.draw.rect(surf, theme.BORDER_HI, r, 1, border_radius=4)
        y = r.y + 8
        for t in lines:
            theme.text(surf, t, (r.x + 12, y), theme.TEXT, size, "mono")
            y += lh
        theme.text(surf, "Esc closes" + (" · live" if self.printout_cmd else ""), (r.right - 10, r.bottom - 17),
                   theme.TEXT_FAINT, 10, anchor="topright")
        return r

    def _bottom(self: BattleScene, surf: pygame.Surface) -> None:
        r = self.bottom_rect
        theme.frame(surf, r)
        gfx.draw.rect(surf, theme.BG_PANEL, r, border_radius=4)
        gfx.draw.rect(surf, theme.border(), r, 1, border_radius=4)
        # time controls
        x = r.x + 10
        y = r.y + 8
        self.ui.button(surf, pygame.Rect(x, y, 70, 24), "Run" if self.paused else "Pause",
                       lambda: setattr(self, "paused", not self.paused), "Space", active=not self.paused, accent=theme.GOOD,
                       icon="play" if self.paused else "pause")
        x += 78
        for s in SPEEDS:
            label = f"{s:g}×"
            self.ui.button(surf, pygame.Rect(x, y, 46, 24), label, partial(setattr, self, "speed", s),
                           "Simulation speed ([ and ])", active=self.speed == s)
            x += 50
        # log: two columns, the bridge (who said what) and the computer (everything else), when there is room
        lines_area = pygame.Rect(r.x + 10, r.y + 40, r.width - 20, r.height - 76)
        two = not self.prefs.classic and lines_area.width >= 760
        hint_room = (lines_area.x + int(lines_area.width * 0.56) - 70 if two else r.right - 12) - (x + 8)
        hint = next((h for h in ("Orders also work while paused.", "Orders work paused.")
                     if theme.text_width(h, 11) <= hint_room), None)
        if hint is not None:
            theme.text(surf, hint, (x + 8, y + 5), theme.TEXT_FAINT, 11)
        if not two:
            self._log_column(surf, lines_area, self.log)
        else:
            left = pygame.Rect(lines_area.x, lines_area.y, int(lines_area.width * 0.56) - 10, lines_area.height)
            right = pygame.Rect(left.right + 20, lines_area.y, lines_area.right - left.right - 20, lines_area.height)
            gfx.draw.line(surf, theme.BORDER, (left.right + 10, left.y + 2), (left.right + 10, left.bottom - 4))
            theme.text(surf, "BRIDGE", (left.right + 4, r.y + 14), theme.TEXT_FAINT, 10, weight="semibold",
                       anchor="topright")
            theme.text(surf, "COMPUTER", (right.x, r.y + 14), theme.TEXT_FAINT, 10, weight="semibold")
            self._log_column(surf, left, [ln for ln in self.log if ln.channel == "bridge"])
            self._log_column(surf, right, [ln for ln in self.log if ln.channel != "bridge"])
        if self.log_scroll:
            theme.text(surf, f"↑ {self.log_scroll} older · wheel to scroll", (lines_area.right, lines_area.y),
                       theme.TEXT_FAINT, 11, anchor="topright")
        # console
        self.console_rect = pygame.Rect(r.x + 8, r.bottom - 32, r.width - 16, 26)
        gfx.draw.rect(surf, theme.BG_INPUT, self.console_rect, border_radius=3)
        gfx.draw.rect(surf, theme.FRIEND if self.console_focus else theme.BORDER, self.console_rect, 1, border_radius=3)
        prompt = "› " + self.console
        if self.console_focus and (pygame.time.get_ticks() // 500) % 2 == 0:
            prompt += "|"
        if not self.console and not self.console_focus:
            theme.text(surf, "Command console: press Enter and type an order (e.g. 'al tor al mk7 250', 'fp all s 10', 'help')",
                       (self.console_rect.x + 10, self.console_rect.y + 5), theme.TEXT_FAINT, 12)
        else:
            theme.text(surf, prompt, (self.console_rect.x + 10, self.console_rect.y + 4), theme.TEXT, 13, "mono")
            hint = self.preview_text()
            if hint:      # what Enter would do, in the words the officer will read it back with
                room = self.console_rect.width - theme.text_width(prompt, 13, "mono") - 60
                hint = "→ " + hint
                while len(hint) > 6 and theme.text_width(hint, 12) > room:
                    hint = hint[:-4] + "…"
                if room > 80:
                    theme.text(surf, hint, (self.console_rect.right - 10, self.console_rect.y + 6), theme.TEXT_DIM, 12,
                               anchor="topright")
        self._draw_completions(surf)
        self._draw_mic(surf)

    def _log_column(self: BattleScene, surf: pygame.Surface, area: pygame.Rect, lines: list[LogLine]) -> None:
        """The newest lines that fit, each wrapped whole under a small indent rather than cut short: a briefing
        or a long report reads to its end. Scrolling moves a line at a time."""
        n = area.height // LOG_ROW
        end = max(0, len(lines) - self.log_scroll)
        rows: list[tuple[str, LogLine, int]] = []
        for line in reversed(lines[:end]):
            if len(rows) >= n:
                break
            family = "mono" if line.mono else "ui"
            parts = _log_rows(line.text, family, area.width)
            rows[:0] = [(t, line, 0 if i == 0 else LOG_INDENT) for i, t in enumerate(parts)]
        rows = rows[-n:] if n > 0 else []          # the oldest line shown may lose its first rows, never the newest
        for i, (text, line, indent) in enumerate(rows):
            theme.text(surf, text, (area.x + indent, area.y + i * LOG_ROW), line.color, LOG_SIZE,
                       "mono" if line.mono else "ui")

    def _column(self: BattleScene, surf: pygame.Surface) -> None:
        r = self.col_rect
        gap = 8
        panels = self.column_panels(r.height, gap)
        fixed = sum(p.min_height for p in panels if p.weight == 0)
        free = r.height - fixed - gap * (len(panels) - 1)
        wsum = sum(p.weight for p in panels) or 1.0
        y = r.y
        for p in panels:
            h = p.min_height if p.weight == 0 else max(p.min_height, int(free * p.weight / wsum))
            p.draw(surf, pygame.Rect(r.x, y, r.width, h), self)
            y += h + gap

    def column_panels(self: BattleScene, height: int, gap: int = 8) -> list[Panel]:
        """The panels down the right-hand column. A window too short for all of them moves Target, then Weapons,
        into the tabs at the bottom, so every panel keeps the height its contents need. Weapons stays out longest:
        the tubes' loads and marks are what a captain glances at most (and the Own ship panel's torpedo line keeps
        them in view even when Weapons is a tab)."""
        shown = list(self.panels)
        folded: list[Panel] = []

        def need() -> int:
            tabs_h = max([TABS_MIN_HEIGHT] + [p.min_height for p in folded])
            return sum(p.min_height if p is not self.side_tabs else tabs_h for p in shown) + gap * (len(shown) - 1)

        for cls in (TargetPanel, WeaponsPanel):
            if need() <= height:
                break
            p = next((q for q in shown if isinstance(q, cls)), None)
            if p is not None:
                shown.remove(p)
                folded.insert(0, p)
        self.side_tabs.fold(folded)
        return shown

    def _modal(self: BattleScene, surf: pygame.Surface, w: int, h: int, title: str, accent: theme.Color = theme.FRIEND) -> pygame.Rect:
        shade = gfx.Surface(surf.get_size(), pygame.SRCALPHA)
        shade.fill((2, 5, 12, 170))
        surf.blit(shade, (0, 0))
        r = pygame.Rect(0, 0, w, h)
        r.center = (surf.get_width() // 2, surf.get_height() // 2)
        theme.panel(surf, r, title, accent)
        return r

    def _draw_overlay(self: BattleScene, surf: pygame.Surface) -> None:
        o = self.overlay
        if o == "help_brief":
            r = pygame.Rect(0, 0, 520, 132)
            r.center = self.map_rect.center
            theme.shadow(surf, r, 6)
            gfx.draw.rect(surf, theme.BG_PANEL, r, border_radius=6)
            gfx.draw.rect(surf, theme.BORDER_HI, r, 1, border_radius=6)
            theme.text(surf, "Space to begin.  Left-click a contact to target it,", (r.centerx, r.y + 22), theme.TEXT, 15, anchor="center")
            theme.text(surf, "right-click the map to steer, F / T / P to fire.", (r.centerx, r.y + 46), theme.TEXT, 15, anchor="center")
            theme.text(surf, "Enter opens the console. H opens the manual, F1 the controls.", (r.centerx, r.y + 78),
                       theme.TEXT_DIM, 13, anchor="center")
            theme.text(surf, "(any key or click to dismiss)", (r.centerx, r.y + 104), theme.TEXT_FAINT, 11, anchor="center")
        elif o == "help":
            r = self._modal(surf, 640, 40 + 22 * len(CONTROLS) + 20, "Controls")
            y = r.y + 34
            for k, v in CONTROLS:
                theme.text(surf, k, (r.x + 24, y), theme.FRIEND, 13, "mono")
                theme.text(surf, v, (r.x + 250, y), theme.TEXT, 13)
                y += 22
        elif o == "menu":
            r = self._modal(surf, 360, 234, "Battle")
            self.ui.button(surf, pygame.Rect(r.x + 30, r.y + 44, r.width - 60, 34), "Resume",
                           lambda: setattr(self, "overlay", None), size=14)
            self.ui.button(surf, pygame.Rect(r.x + 30, r.y + 88, r.width - 60, 34), "Manual",
                           lambda: self.open_manual(), size=14)
            self.ui.button(surf, pygame.Rect(r.x + 30, r.y + 132, r.width - 60, 34), "Bridge voices",
                           lambda: setattr(self, "overlay", "speech"), size=14)
            self.ui.button(surf, pygame.Rect(r.x + 30, r.y + 176, r.width - 60, 34), "Leave battle",
                           self.on_exit, size=14, accent=theme.ALERT)
        elif o == "manual":
            w, h = surf.get_size()
            self.manual.draw(surf, pygame.Rect(24, 24, w - 48, h - 48), self.ui)
        elif o == "damage":
            self._damage_view(surf)
        elif o == "scan":
            self._scan_view(surf)
        elif o == "debrief":
            self._starfleet(surf)
        elif o == "debrief_details":
            self._debrief(surf)
        elif o == "voice":
            self._voice_page(surf)
        elif o == "speech":
            self._speech_page(surf)

    def _damage_view(self: BattleScene, surf: pygame.Surface) -> None:
        p = self.player
        if p is None:
            self.overlay = None
            return
        r = self._modal(surf, 860, 560, f"Damage assessment — {p.name}")
        fixing, hull_fixing = self.obs.repairs(p.id)
        hull_diagram(surf, p, pygame.Rect(r.x + 20, r.y + 40, 380, 400), repairing=fixing, ui=self.ui)
        diagram_legend(surf, r.x + 20, r.y + 446)
        x = r.x + 420
        y = r.y + 40
        hf = max(0.0, p.structure) / p.structure_max
        hull_note = "  under repair" if hull_fixing else ""
        theme.text(surf, f"Hull {hf * 100:.0f}%{hull_note}", (x, y), theme.REPAIR if hull_fixing else theme.TEXT_DIM, 12)
        if hull_fixing and p.docked_to is None and hf < self.obs.rules.hull_field_limit:
            theme.text(surf, f"(crews patch it to {self.obs.rules.hull_field_limit * 100:.0f}%; a base does the rest)",
                       (x + 170, y), theme.TEXT_FAINT, 11)
        y += 24
        groups: dict[Kind, list] = {}
        for s in p.subsystems():
            groups.setdefault(s.kind, []).append(s)
        for kind, subs in groups.items():
            theme.text(surf, subs[0].label.split(" ")[0] if len(subs) > 1 else subs[0].label, (x, y), theme.TEXT_DIM, 12)
            xx = x + 120
            for s in subs:
                col = theme.health_color(s.health, s.destroyed)
                rr = pygame.Rect(xx, y + 2, 34, 12)
                theme.bar(surf, rr, s.health, col)
                if s.sid in fixing:
                    prio = s.kind == p.repair_priority
                    gfx.draw.rect(surf, theme.REPAIR, rr.inflate(4, 4), 2 if prio else 1, border_radius=2)
                if s.damage:
                    theme.text(surf, f"{s.damage}", (rr.centerx, rr.bottom + 1), col, 10, "mono", anchor="midtop")
                xx += 40
                if xx > r.right - 40:
                    xx = x + 120
                    y += 26
            y += 28
        theme.text(surf, "Outlined: under repair (bold: the priority).  Damaged weapons must be fully repaired before they "
                         "charge again.  'repair <system>' sets priority.",
                   (r.x + 20, r.bottom - 26), theme.TEXT_FAINT, 11)

    def _scan_view(self: BattleScene, surf: pygame.Surface) -> None:
        p = self.player
        c = self.obs.contact(p.target) if p and p.target is not None else None
        if c is None or c.scan is None:
            self.overlay = None
            return
        sc = c.scan
        r = self._modal(surf, 720, 420, f"Scan — {c.label}", theme.HOSTILE)
        y = r.y + 40
        theme.text(surf, f"Confidence {sc.confidence * 100:.0f}% · {((self.obs.tick - sc.tick) * self.obs.rules.dt):.0f} cycles old",
                   (r.x + 20, y), theme.TEXT_DIM, 12)
        y += 24
        for i, v in enumerate(sc.shields):
            theme.text(surf, f"Shield {i + 1}", (r.x + 20, y), theme.TEXT_DIM, 12)
            theme.bar(surf, pygame.Rect(r.x + 110, y + 3, 200, 10), max(0, v) / 100, theme.SHIELD if v > 0 else theme.ALERT)
            theme.text(surf, "down" if v < 0 else f"{v:.0f}%", (r.x + 320, y), theme.TEXT, 12, "mono")
            y += 20
        y += 8
        theme.text(surf, f"Crew ~{sc.crew} · hull {sc.structure_frac * 100:.0f}% · charged banks {sc.charged_banks} · "
                         f"loaded tubes {sc.loaded_tubes} · probes {sc.probes_loaded}", (r.x + 20, y), theme.TEXT, 13)
        y += 28
        bad = sorted(((d, sid) for sid, d in sc.subsystems.items() if d > 0), reverse=True)[:12]
        theme.text(surf, "Damaged systems (estimated):" if bad else "No damage resolved.", (r.x + 20, y), theme.TEXT_DIM, 12)
        y += 20
        for i, (d, sid) in enumerate(bad):
            theme.text(surf, f"{sid}: {d}%", (r.x + 20 + (i % 3) * 220, y + (i // 3) * 18),
                       theme.health_color(1 - d / 100, d >= 100), 12, "mono")

    def _starfleet(self: BattleScene, surf: pygame.Surface) -> None:
        """Starfleet's assessment [E]: the story of the battle. The table of numbers is one click behind it."""
        a = self.readout.starfleet()
        W = min(860, surf.get_width() - 80)
        inner = W - 48
        d = self.readout.debrief()
        words = debrief_words.starfleet_words(a, d)
        rows = [(row.key, row.text, _TONES[row.tone]) for row in words.rows]
        wrapped = [(k, theme.clip_lines(theme.wrap(v, 13, inner - 110), 2, 13, inner - 110), c) for k, v, c in rows]
        bridge = [(who, theme.clip_lines(theme.wrap(line, 13, inner - 130), 2, 13, inner - 130))
                  for who, line in a.bridge]
        follows = [theme.clip_lines(theme.wrap(f, 12, inner - 16), 2, 12, inner - 16) for f in a.follows]
        h = (110 + sum(10 + 19 * len(ls) for _, ls, _ in wrapped) + (64 if a.commendation else 0)
             + (30 + sum(8 + 19 * len(ls) for _, ls in bridge) if bridge else 0)
             + (30 + sum(4 + 17 * len(ls) for ls in follows) if follows else 0) + 70)
        h = min(h, surf.get_height() - 40)
        accent = _TONES[words.accent]
        r = self._modal(surf, W, h, "Starfleet's assessment", accent)
        theme.text(surf, theme.fit(a.headline, 22, inner, "display", "semibold"), (r.x + 24, r.y + 38), theme.TEXT, 22,
                   "display", weight="semibold")
        theme.text(surf, theme.fit(words.verdict, 13, inner), (r.x + 24, r.y + 72), accent, 13)
        y = r.y + 104
        for key, lines, col in wrapped:
            theme.text(surf, key, (r.x + 24, y + 2), theme.TEXT_FAINT, 10, "display", weight="medium")
            for ln in lines:
                theme.text(surf, ln, (r.x + 130, y), col, 13)
                y += 19
            y += 10
        if a.commendation is not None:
            c = pygame.Rect(r.x + 16, y, r.width - 32, 54)
            gfx.draw.rect(surf, theme.mix(theme.BG_PANEL_HI, theme.CAUTION, 0.10), c, border_radius=5)
            gfx.draw.rect(surf, theme.dim(theme.CAUTION, 0.7), c, 1, border_radius=5)
            theme.text(surf, "COMMENDATION", (c.x + 12, c.y + 8), theme.CAUTION, 10, "display", weight="medium")
            theme.text(surf, theme.fit(a.commendation.name, 15, c.width - 140, weight="medium"), (c.x + 120, c.y + 6),
                       theme.CAUTION, 15, weight="medium")
            theme.text(surf, theme.fit(a.commendation.citation, 12, c.width - 140), (c.x + 120, c.y + 30), theme.TEXT, 12)
            y = c.bottom + 10
        if bridge:
            theme.text(surf, "THE BRIDGE", (r.x + 24, y + 4), theme.TEXT_DIM, 11, "display", weight="medium")
            y += 26
            for who, lines in bridge:
                theme.text(surf, theme.fit(who, 13, 120, weight="medium"), (r.x + 24, y), theme.CREW, 13, weight="medium")
                for ln in lines:
                    theme.text(surf, ln, (r.x + 150, y), theme.TEXT, 13)
                    y += 19
                y += 8
        if follows:
            theme.text(surf, "WHAT FOLLOWS", (r.x + 24, y + 4), theme.TEXT_DIM, 11, "display", weight="medium")
            y += 26
            for lines in follows:
                for ln in lines:
                    theme.text(surf, ln, (r.x + 24, y), theme.TEXT_DIM, 12)
                    y += 17
                y += 4
        self.ui.button(surf, pygame.Rect(r.right - 224, r.bottom - 46, 200, 30), self.exit_label, self.on_exit, size=13)
        self.ui.button(surf, pygame.Rect(r.right - 392, r.bottom - 46, 160, 30), "Details",
                       lambda: setattr(self, "overlay", "debrief_details"), size=13)
        self.ui.button(surf, pygame.Rect(r.right - 560, r.bottom - 46, 160, 30), "Review the field",
                       lambda: setattr(self, "overlay", None), size=13)

    def _debrief(self: BattleScene, surf: pygame.Surface) -> None:
        """The end of the battle: how it went, your ship's record, the officer who stood out, every ship's tally."""
        d = self.readout.debrief()
        r = self._modal(surf, 800, 330 + 46 * len(d.sides) + 18 * len(d.ships), "Battle assessment", theme.CAUTION)
        theme.text(surf, d.reason, (r.x + 24, r.y + 36), theme.TEXT, 20, "display", weight="semibold")
        theme.text(surf, d.verdict, (r.x + 24, r.y + 68), theme.CAUTION, 14)
        theme.text(surf, f"Score {d.score:+.1f}   ·   {d.cycles:.0f} cycles", (r.right - 24, r.y + 44), theme.TEXT, 14,
                   "mono", anchor="topright")
        y = r.y + 100
        dw = debrief_words.debrief_words(d)
        if d.ship is not None:
            card = pygame.Rect(r.x + 16, y, r.width - 32, 72)
            gfx.draw.rect(surf, theme.BG_PANEL_HI, card, border_radius=4)
            theme.text(surf, dw.own_title, (card.x + 12, card.y + 8), theme.FRIEND, 14, weight="medium")
            stats = [(st.label, st.value, theme.health_color(st.health) if st.health is not None else _TONES[st.tone])
                     for st in dw.own]
            col_w = (card.width - 24) / len(stats)
            for k, (label, val, colr) in enumerate(stats):
                x = card.x + 12 + k * col_w
                theme.text(surf, theme.fit(label, 10, int(col_w) - 6), (x, card.y + 32), theme.TEXT_FAINT, 10)
                theme.text(surf, theme.fit(val, 13, int(col_w) - 6, "mono"), (x, card.y + 46), colr, 13, "mono")
            y = card.bottom + 14
        if d.standout is not None:
            theme.text(surf, "STANDOUT OFFICER", (r.x + 24, y - 2), theme.TEXT_DIM, 11, "display", weight="medium")
            theme.text(surf, d.standout, (r.x + 24, y + 15), theme.CREW, 13)
        elif d.had_crew:
            theme.text(surf, "You fought the ship yourself: your officers gave no orders of their own.", (r.x + 24, y + 8),
                       theme.TEXT_DIM, 12)
        if d.honours:
            theme.text(surf, "  ·  ".join(d.honours), (r.right - 24, y - 2), theme.GOOD, 12, weight="medium",
                       anchor="topright")
        y += 44
        for name, ours, tally in dw.sides:
            theme.text(surf, name, (r.x + 24, y), theme.FRIEND if ours else theme.HOSTILE, 14, weight="medium")
            theme.text(surf, tally, (r.x + 24, y + 20), theme.TEXT_DIM, 12)
            y += 46
        y += 6
        for line in dw.ships:
            theme.text(surf, line.name, (r.x + 24, y), theme.FRIEND if line.ours else theme.HOSTILE, 12)
            theme.text(surf, line.numbers, (r.x + 200, y), theme.TEXT_DIM, 11, "mono")
            y += 18
        self.ui.button(surf, pygame.Rect(r.right - 224, r.bottom - 46, 200, 30), self.exit_label, self.on_exit, size=13)
        self.ui.button(surf, pygame.Rect(r.right - 392, r.bottom - 46, 160, 30), "Starfleet's assessment",
                       lambda: setattr(self, "overlay", "debrief"), size=13)


_TONES = {"text": theme.TEXT, "good": theme.GOOD, "caution": theme.CAUTION, "alert": theme.ALERT}   # debrief_words' tones


def _below(box: pygame.Rect, others: Sequence[pygame.Rect | None]) -> None:
    """Move `box` down until it covers none of `others`."""
    for _ in range(8):
        hit = [o for o in others if o is not None and box.colliderect(o)]
        if not hit:
            return
        box.top = max(o.bottom for o in hit) + 4


__all__ = ["RenderMixin"]
