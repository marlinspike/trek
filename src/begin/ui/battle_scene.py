"""The battle screen: the tactical map, HUD, console and overlays, presenting a `BattleSession`.

The game is the session's (`session/battle.py`): the clock, the orders, the officers, hails, the outcome. This
screen draws what our side knows, turns keys, clicks and spoken words into orders for the session, and turns
what the session says (`session/news.py`) into log lines, subtitles, sounds and printouts. Rendering
interpolates between the session's last two ticks.

This module holds the screen's state and frame loop. Its other parts live in `ui/battle/` and are mixed in:
input (keys and mouse), comms (the hail and officer shortcuts), bridge (focus, pointing, the wheel, proposals),
voice (push-to-talk) and render (drawing). `ui/battle/state.py` declares the state they share.
"""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Callable

import pygame

from ..battle import Battle
from ..console.complete import Completer
from ..help.coach import HelpContext
from ..paths import config_dir
from ..session.battle import BattleSession
from ..session.common import CHART
from ..session.interface import Campaign, Channels, Clock, Crew, Display, Orders, Session
from ..session.moments import Moments, fates
from ..session.news import Commanding, Cue, Line, News, Notice, Printout, Prompt, Request, Show, Ticked, Voice
from ..session.prefs import BridgePrefs
from ..sim.commands import Command
from ..sim.events import PhaserFired
from ..sim.ship import Ship
from . import gfx, stock_view, theme
from .audio import HUM_LEVEL as HUM_DEFAULT, Audio
from .battle.bridge import BridgeMixin
from .battle.common import CONTROLS, SPEEDS, TONE_COLOR, LogLine
from .battle.comms import CommsMixin
from .battle.input import InputMixin
from .battle.render import RenderMixin
from .battle.speech import SpeechMixin
from .battle.stage import Stage
from ..speech import Speaker
from .battle.voice import VoiceMixin
from .camera import Camera
from .hud import ContactsPanel, CrewPanel, FleetPanel, OwnShipPanel, Panel, TabbedPanel, TargetPanel, WeaponsPanel
from .manual import ManualView
from .orders_panel import OrdersPanel
from .subtitles import Subtitles
from .closeup import CloseUp
from .tactical import Snapshot, TacticalView
from .tween import Tweens
from .wheel import load_wheels
from .widgets import UI

FRAME_MARGIN = 3000.0       # world units round the farthest ship when the map frames the battle at the start
FRAME_FARTHEST = 32000.0    # world units: the start never zooms out further than this from the centre to the edge
STOCK_REACH = 20000.0      # [E] world units from us: an enemy further out is left off the frame when taking stock
STOCK_MAX_ZOOM = 0.12      # [E] taking stock never frames closer than this, so a duel still shows the room round it
CHECK_SPEED = 0.25         # [E] time runs this slow while an officer reports on the chosen tactic
CHECK_LINGER = 8.0         # [E] seconds the report stays before the tactic simply carries on
STOCK_EASE = 5.0           # [E] how quickly the map eases out to the whole fight (per second)
LIFT_EASE = 3.0            # [E] how quickly the map makes room above the readout and cards (per second)
END_PAUSE = 2.5            # [E] seconds the last blast plays before Starfleet's assessment opens over it

if TYPE_CHECKING:
    from ..crew.counsel import Plan
    from ..crew.stock import CheckIn, Stock


class BattleScene(InputMixin, CommsMixin, BridgeMixin, VoiceMixin, SpeechMixin, RenderMixin):
    def __init__(self, battle: Battle | Session, size: tuple[int, int], on_exit: Callable[[], None],
                 keys: dict[str, str] | None = None, hidden: dict[str, object] | None = None,
                 llm: dict[str, object] | None = None, chatter: bool = True, volume: float = 0.6,
                 muted: bool = False, sounds: dict[str, str] | None = None, hum: float = 0.35,
                 jolt: bool = True, bridge: dict[str, object] | None = None,
                 career: dict[str, object] | None = None, voice: dict[str, object] | None = None,
                 speaker: Speaker | None = None, closeup: bool = True,
                 moments: bool = True) -> None:
        # the Bridge setting (full, quiet, classic and its parts), kept in settings.json's "bridge"
        self.bridge_store: dict[str, object] = bridge if bridge is not None else {}
        self.session: Session
        if isinstance(battle, Battle):
            self.session = BattleSession(battle, hidden=hidden, llm=llm, chatter=chatter,
                                         prefs=BridgePrefs.from_dict(self.bridge_store), career=career)
        else:
            self.session = battle
        self.clock: Clock = self.session
        self.orders: Orders = self.session
        self.crew: Crew = self.session
        self.channels: Channels = self.session
        self.readout: Display = self.session
        self.campaign: Campaign = self.session
        self.on_exit: Callable[[], None] = on_exit
        self.exit_label: str = "Return to menu"
        self.ui: UI = UI()
        self.omniscient: bool = False
        self.cam: Camera = Camera(pygame.Rect(0, 0, 100, 100), zoom=0.035, follow=self.player_id)
        self.view: TacticalView = TacticalView(self.cam)
        self.view.nebulae.prepare(self.obs.terrain())   # [E] the clouds are painted now, not on the first frame
        self.view.stars.prepare(theme.BG)               # [E] and the sky behind them
        self.prev: Snapshot | None = None
        self.now: Snapshot = Snapshot.take(self.obs)
        self.log: list[LogLine] = []
        self.console: str = ""
        self.console_focus: bool = False
        self.history: list[str] = []
        self.hist_i: int = 0
        self.toast: tuple[str, theme.Color, float] | None = None
        self.overlay: str | None = "help_brief"
        self.side_tabs: TabbedPanel = TabbedPanel([ContactsPanel(), FleetPanel(), CrewPanel(), OrdersPanel()])
        self.panels: list[Panel] = [OwnShipPanel(), TargetPanel(), WeaponsPanel(), self.side_tabs]
        self.selected_ally: int | None = None
        self.drag: tuple[int, int] | None = None
        self.dragged: bool = False
        # Begin's text displays: the latest one stays on the map, refreshed live, until dismissed
        self.printout: list[str] | None = None
        self.printout_cmd: str | None = None
        self.printout_box: pygame.Rect | None = None   # where the printout sat last frame, for the proposal
        self.printout_tick: int = -1
        self.log_scroll: int = 0
        self.hud_detail: bool = False             # every number on the panels; otherwise hover a panel to see them
        self.tweens: Tweens = Tweens()              # panel numbers easing to their new values
        self.keys: dict[str, str] = keys if keys is not None else {}
        self.subs: Subtitles = Subtitles()
        self._toast_seen: object = None
        self.focus_k: float = 0.0           # tactical focus, eased 0..1
        self.focus_idle: float = 0.0        # seconds since the captain's last keystroke in the console
        self.wheel: object | None = None    # the open command wheel, if any
        self.counsel_open: bool = False     # [E] the officers' plans over the map (O, `counsel`)
        self.counsel_ran: dict[str, float] = {}   # steps run from the panel: line -> when, for a moment's tick
        self.counsel_box: pygame.Rect | None = None   # where the panel was last drawn: other cards keep clear of it
        self.stock_open: bool = False       # [E] taking stock (Space): the fight stops and the map reads it out
        self.stock_was_paused: bool = False # whether the fight was paused before, to leave it so on the way out
        self._stock: tuple[int, Stock | None] = (-1, None)
        self._stock_cam: tuple[float, float, float, int | None] | None = None   # the view to go back to
        self.check: CheckIn | None = None   # [E] an officer's report on the chosen tactic, while time runs slow
        self.check_until: float = 0.0       # when (screen clock) it closes on its own and the tactic carries on
        self.check_slow: tuple[float, float] | None = None   # [E] (the captain's speed then, the slow rate)
        self._wheel_t: float = 0.0
        self.stage: Stage = Stage()                   # one card on the map at a time
        self._mission_box: pygame.Rect | None = None  # the mission card or strip, as last drawn
        self.completer: Completer = Completer()
        self._preview_key: object = None
        self._preview = None
        self._voice_setup(voice)
        self._speech_setup(speaker)
        self.wheels = load_wheels(config_dir() / "wheel.toml")
        self.manual: ManualView = ManualView(self._help_context, self._try_command, self._close_manual)
        self.audio: Audio = Audio(volume, muted, sounds, config_dir() / "sounds", hum=hum)
        self.view.jolt = jolt
        self.closeup = CloseUp(enabled=closeup)   # a knife fight drawn close in, then the captain's zoom again [E]
        self.moments = Moments(enabled=moments)   # a decisive moment slows the battle for a breath [E]
        self._debrief_wait: float | None = None   # seconds until Starfleet's assessment opens, once the battle ends
        self._channels: dict[int, str] = {}     # how each hail channel stood last frame, to hear it open and close
        self._was_alert: bool = False
        self._alert_since: float = 0.0
        self.fired_at: dict[int, float] = {}   # our phaser banks: when each last fired
        self.layout(size)
        self._frame_all()
        self.clock.subscribe(self._hear_session)
        for problem in self.audio.problems:
            self._log(f"Couldn't use your sound {problem}", theme.TEXT_DIM)

    # ------------------------------------------------------------ layout

    def layout(self, size: tuple[int, int]) -> None:
        w, h = size
        self.size = size
        col = max(420, int(w * 0.29))
        bottom = 168
        self.map_rect = pygame.Rect(8, 8, w - col - 24, h - bottom - 16)
        self.cam.rect = self.map_rect
        self.col_rect = pygame.Rect(w - col - 8, 8, col, h - 16)
        self.bottom_rect = pygame.Rect(8, h - bottom, w - col - 24, bottom - 8)

    def _frame_all(self) -> None:
        """At the start the map shows our ship and at least the nearest enemy: it opens at its usual scale and only
        steps back as far as that enemy needs (never so far that the ships shrink to specks; the contacts list has
        anyone beyond)."""
        here = self.now.ships.get(self.cam.follow) if self.cam.follow is not None else None
        if here is None:
            return
        foes = [self.now.ships[c.id] for c in self.obs.contacts().values()
                if c.id in self.now.ships and not (c.side is not None and c.side == self.obs.side)]
        if not foes:
            return
        near = min(foes, key=lambda p: math.hypot(p[0] - here[0], p[1] - here[1]))
        half_x = abs(near[0] - here[0]) + FRAME_MARGIN
        half_y = abs(near[1] - here[1]) + FRAME_MARGIN
        r = self.map_rect
        need = min((r.width / 2 - 60) / half_x, (r.height / 2 - 60) / half_y)    # clear of the banners at the top
        floor = min(r.width, r.height) / 2 / FRAME_FARTHEST
        self.cam.zoom = max(self.cam.min_zoom, floor, min(self.cam.zoom, need))

    def display_range(self) -> float:
        """World units from the map centre to its nearer edge (Begin's display 'range')."""
        r = self.map_rect
        return min(r.width, r.height) / 2.0 / self.cam.zoom

    def set_display_range(self, units: float) -> None:
        self.closeup.captain_zoomed(self.cam.zoom)
        r = self.map_rect
        self.cam.zoom = max(self.cam.min_zoom, min(self.cam.max_zoom, min(r.width, r.height) / 2.0 / units))
        if self.player_id is not None:
            self.cam.follow = self.player_id

    # ------------------------------------------------------------ the game, for the panels and keys

    @property
    def player(self) -> Ship | None:
        return self.clock.player

    def issue(self, cmd: Command) -> str | None:
        return self.orders.submit(cmd)

    def run_console(self, text: str) -> None:
        self.orders.say(text)

    def fire_phasers(self, banks: tuple[int, ...] | None) -> None:
        self.orders.fire_phasers(banks)

    def fire_torpedoes(self, tubes: tuple[int, ...] | None) -> None:
        self.orders.fire_torpedoes(tubes)

    def launch_probe(self) -> None:
        self.orders.launch_probe()

    def toggle_reserve(self, i: int) -> None:
        self.orders.toggle_reserve(i)

    def order_ally(self, ally: int, order: str, target: int | None = None, value: float | None = None) -> None:
        self.orders.order_ally(ally, order, target, value)

    def ally_report(self, sid: int) -> None:
        self.channels.ally_report(sid)

    def take_command(self, sid: int) -> None:
        self.orders.take_command(sid)

    def allies(self) -> list[Ship]:
        return self.readout.allies()

    def nearest_base(self, ally: Ship) -> Ship | None:
        return self.readout.nearest_base(ally)

    def accept_proposal(self, choice: int = 0) -> bool:
        return self.orders.accept_proposal(choice)

    def belay_proposal(self) -> bool:
        return self.orders.belay_proposal()

    def style_check(self, cmd: Command | None = None, why: str | None = None) -> None:
        self.orders.style_check(cmd, why)

    def ship_name(self, sid: int) -> str:
        return self.readout.ship_name(sid)

    def _help_context(self) -> HelpContext:
        return self.readout.help_context()

    def toggle_counsel(self, on: bool | None = None) -> None:
        """Open or close the officers' counsel over the map."""
        self.counsel_open = (not self.counsel_open) if on is None else on
        self.focus_idle = 0.0
        if self.counsel_open:
            if self.overlay == "help_brief":
                self.overlay = None
            self.crew.counsel(force=True)

    def take_stock(self, on: bool | None = None) -> None:
        """Space: stop the running fight and read it on the map, or go back to it [E]. A paused fight (every
        battle starts paused) just runs."""
        want = (not self.stock_open) if on is None else on
        if want == self.stock_open:
            return
        if want:
            if self.obs.outcome.over or self.player is None or self.paused:
                self.paused = not self.paused       # paused already (or nothing to read): Space runs the fight
                return
            self.stock_was_paused = self.paused
            self.paused = True
            self._stock_cam = (self.cam.cx, self.cam.cy, self.cam.zoom, self.cam.follow)
            self.counsel_open = False
            if self.overlay == "help_brief":
                self.overlay = None
            self._stock = (-1, None)
        else:
            self.paused = self.stock_was_paused
            if self._stock_cam is not None:     # back to the view the captain had
                self.cam.cx, self.cam.cy, self.cam.zoom, self.cam.follow = self._stock_cam
                self._stock_cam = None
        self.stock_open = want
        self.focus_idle = 0.0

    def stock(self) -> Stock | None:
        """The read of the fight, rebuilt once a tick while taking stock."""
        tick = self.obs.tick
        if self._stock[0] != tick:
            self._stock = (tick, self.crew.stock())
        return self._stock[1]

    def choose_tactic(self, i: int) -> bool:
        """Keys 1 to 3 (or a click) while taking stock: run that officer's tactic, and back to the fight."""
        st = self.stock() if self.stock_open else None
        if st is None or not 0 <= i < len(st.tactics):
            return False
        self.take_stock(False)
        self.paused = False                 # a tactic chosen is a fight resumed
        self._adopt(st.tactics[i])
        return True

    def _adopt(self, plan: Plan) -> None:
        now = time.monotonic()
        for ln in plan.lines:
            self.counsel_ran[ln] = now
        self.crew.adopt(plan)

    def _watch_tactic(self) -> None:
        """[E] When the chosen tactic's time is up, time slows and its officer reports; the report closes on its
        own after a few seconds and the tactic carries on."""
        if self.check is not None and self.obs.outcome.over:
            self.answer_check("keep")
            return
        if self.check is None:
            if self.stock_open or self.paused:
                return
            c = self.crew.tactic_check()
            if c is None:
                return
            self.check = c
            self.check_until = time.monotonic() + CHECK_LINGER
            self.check_slow = (self.speed, CHECK_SPEED)   # the captain's own speed is left as it was
        elif time.monotonic() >= self.check_until and not self.paused:
            self.answer_check("keep")

    def answer_check(self, how: str) -> bool:
        """The captain's answer to a check-in: "next" (the officer's suggestion), "keep" or "stock"."""
        c = self.check
        if c is None:
            return False
        self.check = None
        self.check_slow = None
        if how == "next" and c.next is not None:
            self._adopt(c.next)
        elif how == "stock":
            self.crew.tactic_keep()
            self.take_stock(True)
        else:
            self.crew.tactic_keep()
        return True

    def follow_plan(self, i: int) -> bool:
        """Keys 1 to 4 while the counsel is open: go all in on that officer's plan."""
        plans = self.crew.counsel()
        if not self.counsel_open or not 0 <= i < len(plans):
            return False
        self._follow(plans[i], None)
        return True

    def _follow(self, plan: Plan, line: str | None) -> None:
        lines = [line] if line is not None else plan.lines
        now = time.monotonic()
        for ln in lines:
            self.counsel_ran[ln] = now
        self.crew.follow(plan, lines if line is not None else None)
        if line is None:
            self.counsel_open = False      # all in: the orders are given, the battle runs on at your speed

    def toggle_overlay(self, name: str) -> None:
        self.overlay = None if self.overlay == name else name

    def center_on(self, sid: int) -> None:
        pose = self.now.ships.get(sid)
        if pose:
            self.cam.follow = None
            self.cam.cx, self.cam.cy = pose[0], pose[1]

    def select_ally(self, sid: int) -> None:
        self.selected_ally = sid
        self.side_tabs.show(FleetPanel)

    def _log(self, text: str, color: theme.Color = theme.TEXT, mono: bool = False, channel: str = "computer") -> None:
        """A line of the screen's own (sound settings, voice problems): the game's come through `_hear_session`."""
        self.log.append(LogLine(self.obs.tick, text, color, mono, channel))
        self.log_scroll = 0
        if len(self.log) > 400:
            del self.log[:100]

    def _show(self, lines: list[str], live: str | None = None) -> None:
        """Put a display of the screen's own on the map (and in the log)."""
        self._hear_session(Printout(tuple(lines), live))
        for line in lines:
            self._log(line, theme.TEXT, mono=True)

    def _voice(self, speaker: str, text: str, color: theme.Color, station: str | None = None,
               officer: str | None = None, urgent: bool = False) -> None:
        """Say a line in a subtitle, as far as the captain's Bridge setting wants them."""
        mode = self.prefs.subtitles
        if mode == "off" or (mode == "urgent" and not urgent):
            return
        self.subs.say(speaker, text, color, station, officer, urgent)

    # ------------------------------------------------------------ what the session says

    def _hear_session(self, item: News) -> None:
        if isinstance(item, Line):
            self.log.append(LogLine(item.tick, item.text, TONE_COLOR.get(item.tone, theme.TEXT), item.mono, item.channel))
            self.log_scroll = 0
            if len(self.log) > 400:
                del self.log[:100]
        elif isinstance(item, Ticked):
            self._ticked(item)
        elif isinstance(item, Voice):
            self._voice(item.speaker, item.text, TONE_COLOR.get(item.tone, theme.CREW), item.station, item.officer,
                        item.urgent)
            self._speak(item.text, item.officer, item.faction, item.kind, item.urgent)
        elif isinstance(item, Notice):
            self.toast = (item.text, TONE_COLOR.get(item.tone, theme.CAUTION), item.seconds)
        elif isinstance(item, Cue):
            self.audio.play(item.name, time.monotonic(), 0.0, item.level)
        elif isinstance(item, Printout):
            if not item.lines:
                if self.printout_cmd == item.live:
                    self.printout = None
                return
            self.printout = list(item.lines)
            self.printout_cmd = item.live
            self.printout_tick = self.obs.tick
        elif isinstance(item, Prompt):
            if item.text is not None:
                self.console = item.text
            self.console_focus = True
            pygame.key.start_text_input()
        elif isinstance(item, Show):
            if item.ending and END_PAUSE > 0:
                self._debrief_wait = END_PAUSE      # [E] the last ship's end is seen before the assessment covers it
                return
            self.overlay = item.overlay
        elif isinstance(item, Commanding):
            self.cam.follow = item.ship_id
        elif isinstance(item, Request):
            self._request(item.name, item.value)

    def _ticked(self, t: Ticked) -> None:
        obs = self.obs
        events = list(t.events)
        self.view.ingest(events, obs)
        if self.audio.available:
            visible = {s.id for s in obs.own_ships()} | {c.id for c in obs.contacts().values() if c.visible}
            self.audio.events(events, time.monotonic(), self._heard_at, visible, self._beam_style, self._ship_at,
                              self.view.effects.landing)
        for ev in events:
            if isinstance(ev, PhaserFired) and ev.ship_id == self.player_id:
                self.fired_at[ev.bank] = time.monotonic()      # its button glows while the beam is out
        if t.stepped:
            self.prev = self.now
            self.now = Snapshot.take(obs)

    def _request(self, name: str, val: object) -> None:
        """Console orders that are the screen's to carry out."""
        if name == "range":
            if val is None:
                self._log(f"Display range {self.display_range():,.0f} units.", theme.TEXT_DIM)
            else:
                r = (self.display_range() / 2 if val == "in" else self.display_range() * 2) if isinstance(val, str) \
                    else float(val)  # type: ignore[arg-type]
                r = max(200.0, min(500000.0, r))
                self.set_display_range(r)
                self._log(f"Display range set to {r:,.0f} units.", theme.TEXT_DIM)
        elif name == "counsel":
            self.toggle_counsel(None if val is None else val == "on")
        elif name == "key":
            self._key_binding(val)  # type: ignore[arg-type]
        elif name == "manual":
            self.open_manual(val)  # type: ignore[arg-type]
        elif name == "sound":
            self._sound(val)
        elif name == "bridge":
            self.bridge_setting(val)
        elif name == "voice":
            self.voice_command(val)
        elif name == "speak":
            self.speech_command(val)
        elif name == "hud" and isinstance(val, str) and val.startswith("jolt"):
            self.view.jolt = val.endswith("on")
            self._log("The map jolts when your ship takes a heavy blow." if self.view.jolt else
                      "The map stays still when your ship is hit. 'hud jolt on' brings the jolt back.", theme.TEXT_DIM)
        elif name == "hud":
            if val is not None:
                self.hud_detail = val == "detail"
            self._log("Panels show every number." if self.hud_detail else
                      "Panels show what matters; hover one for its numbers. 'hud detail' shows them all.", theme.TEXT_DIM)

    # ------------------------------------------------------------ time

    def update(self, dt: float) -> None:
        self.tweens.update(dt)
        if self._debrief_wait is not None:
            self._debrief_wait -= dt
            if self._debrief_wait <= 0.0 or self.overlay is not None:
                self._debrief_wait = None
                if self.overlay is None:
                    self.overlay = "debrief"
        self.ui.mouse = gfx.mouse_pos()
        s = self.session
        s.captain_typing = self.console_focus
        s.busy_elsewhere = self.overlay is not None
        if self.toast:
            msg, col, t = self.toast
            if self.toast is not self._toast_seen and col in (theme.CAUTION, theme.ALERT):
                self._speak(msg, urgent=True)                                       # the computer says it aloud
            if self.toast is not self._toast_seen and not self.prefs.classic and self.prefs.subtitles != "off":
                self.subs.say("", msg, col, urgent=col in (theme.CAUTION, theme.ALERT))   # the computer's voice
            self.toast = (msg, col, t - dt) if t - dt > 0 else None
            self._toast_seen = self.toast
        self.subs.update(dt)
        self._speak_proposal()
        self._focus_update(dt)
        self._voice_poll()
        self.view.update(dt)
        self._watch_tactic()
        self._close_in(dt)
        self._watch_moments(dt)
        if self.printout is None:
            chart = s.live_chart()
            if chart is not None:
                self.printout, self.printout_cmd, self.printout_tick = chart, CHART, self.obs.tick
        self._refresh_printout()
        s.update(dt, self.effective_speed())

    def _watch_moments(self, dt: float) -> None:
        """How each enemy we have seen stands, for the decisive-moment slow-down (session/moments.py)."""
        self.moments.watch(fates(self.obs, set(self.moments.seen)), 0.0 if self.paused else dt)

    def _frame_fight(self, dt: float) -> None:
        """[E] Taking stock: ease the map out to show the whole fight, every ship of ours and every enemy in it
        within reach, clear of the read at the top and the tactics along the foot."""
        pts = [(p[0], p[1]) for s in self.obs.own_ships() if (p := self.now.ships.get(s.id))]
        me = self.now.ships.get(self.player_id) if self.player_id is not None else None
        for c in self.obs.hostile_contacts():
            p = self.now.ships.get(c.id)
            if p is not None and c.visible and (me is None or math.hypot(p[0] - me[0], p[1] - me[1]) < STOCK_REACH):
                pts.append((p[0], p[1]))
        if not pts:
            return
        r = self.map_rect
        top, foot = 116, stock_view.CHIP_H + 30          # the read, and the tactics
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        zoom = min((r.width - 160) / max(x1 - x0, 1.0), (r.height - top - foot - 80) / max(y1 - y0, 1.0))
        zoom = max(self.cam.min_zoom, min(zoom, self._stock_cam[2] if self._stock_cam else zoom, STOCK_MAX_ZOOM))
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2 + ((foot - top) / 2) / zoom    # the fight's middle in the middle of the clear part
        k = min(1.0, dt * STOCK_EASE)
        self.cam.follow = None
        self.cam.lift = 0.0
        self.cam.cx += (cx - self.cam.cx) * k
        self.cam.cy += (cy - self.cam.cy) * k
        self.cam.zoom *= (zoom / self.cam.zoom) ** k

    def _close_in(self, dt: float) -> None:
        """Ease the map in on a knife fight, and back out to the captain's zoom when it opens (ui/closeup.py)."""
        if self.stock_open:
            self._frame_fight(dt)
            return
        me = self.now.ships.get(self.player_id) if self.player_id is not None else None
        following = me is not None and self.cam.follow == self.player_id
        foes = [(p[0], p[1]) for c in self.obs.hostile_contacts() if c.visible and (p := self.now.ships.get(c.id))]
        r = self.map_rect
        # [E] a knife fight is framed in the part of the map that the scan readout and an officer's card leave clear
        cover = self._bottom_cover() if self.closeup.active else 0.0
        self.cam.zoom = self.closeup.step(self.cam.zoom, dt, r.width / 2 - 60, (r.height - cover) / 2 - 60,
                                          (me[0], me[1]) if me is not None and following else None, foes)
        want = cover / 2 if self.closeup.active and following else 0.0
        self.cam.lift += (want - self.cam.lift) * min(1.0, dt * LIFT_EASE)

    def _bottom_cover(self) -> float:
        """Pixels at the foot of the map under the scan readout or an officer's card."""
        cover = float(self._proposal_height() + 18) if self._proposal_height() else 0.0
        if self.printout:
            rows = max(1, min(30, (self.map_rect.height - 54) // 15, len(self.printout)))
            cover = max(cover, 15.0 * rows + 42.0)
        return min(cover, self.map_rect.height * 0.45)

    def _refresh_printout(self) -> None:
        if self.printout is None or self.obs.tick - self.printout_tick < 5:
            return
        self.printout_tick = self.obs.tick
        if self.printout_cmd:
            lines = self.readout.display(self.printout_cmd)
            if lines is not None:
                self.printout = lines

    def open_manual(self, query: str | None = None) -> None:
        msg = self.manual.open(query)
        if msg:
            self._log(msg, theme.TEXT_DIM)
        self.overlay = "manual"
        self.console_focus = False
        pygame.key.start_text_input()

    def _close_manual(self) -> None:
        if self.overlay == "manual":
            self.overlay = None

    def _try_command(self, text: str) -> None:
        self._close_manual()
        self.console = text
        self.console_focus = True
        pygame.key.start_text_input()

    def close(self) -> None:
        """Leaving the battle: the session remembers how the officers feel and stops its LLM requests."""
        self.clock.close()
        self.speaker.stop()
        self.audio.stop()

    # ------------------------------------------------------------ sound

    def _heard_at(self, x: float, y: float) -> tuple[float, float] | None:
        """(pan, level) for something at a map point: full in view, fading off its edges, silent far away."""
        sx, sy = self.cam.to_screen(x, y)
        r = self.map_rect
        dx = (sx - r.centerx) / max(1, r.width / 2)
        dy = (sy - r.centery) / max(1, r.height / 2)
        out = max(abs(dx), abs(dy))
        if out > 2.0:
            return None
        level = 0.8 if out <= 1.0 else 0.8 * (2.0 - out)
        return max(-0.8, min(0.8, dx * 0.7)), level

    def _ship_at(self, sid: int) -> tuple[float, float] | None:
        s = self.obs.own(sid)
        if s is not None:
            return s.x, s.y
        c = self.obs.contact(sid)
        return (c.x, c.y) if c is not None else None

    def _beam_style(self, sid: int) -> str:
        from .tactical import faction_seen

        f = faction_seen(self.obs, sid)
        return f.phaser_style if f is not None else "beam"

    def _sound(self, val: object) -> None:
        a = self.audio
        if isinstance(val, tuple) and val[0] == "hum":
            level = val[1]
            a.hum = HUM_DEFAULT if level is None else max(0.0, min(1.0, float(level)))   # type: ignore[arg-type]
            self._log(f"Ship's hum: {a.hum * 100:.0f}% of the volume. 'sound hum off' silences it." if a.hum > 0 else
                      "Ship's hum off. 'sound hum on' brings it back.", theme.TEXT_DIM)
            return
        if isinstance(val, tuple):
            which, variant = val
            name = "launch" if which == "torpedo" else which
            if variant is not None:
                a.choose(name, variant)
            a.muted = False
            a._last.pop(name, None)
            a.play(name, time.monotonic())          # a sample, so the captain hears what they picked
            pick = a.choice.get(name, "d")
            self._log(f"{which.capitalize()} sound: your own {a.own[name].name}." if name in a.own else
                      f"{which.capitalize()} sound: version {pick} of a, b, c, d. 'sound {which} b' tries another; "
                      "it's kept for next time.", theme.TEXT_DIM)
            return
        if val is None:
            pass
        elif val == "on":
            a.muted = False
        elif val == "off":
            a.muted = True
        else:
            a.volume = max(0.0, min(1.0, float(val) / 100))   # type: ignore[arg-type]
            a.muted = False
        state = "no audio device" if not a.available else "muted" if a.muted else f"volume {a.volume * 100:.0f}"
        self._log(f"Sound: {state}. M mutes; 'sound <0-100>' sets the volume.", theme.TEXT_DIM)

__all__ = ["BattleScene", "CONTROLS", "SPEEDS"]
