"""The picture of a battle for one side: everything that side's captain's screen shows, as plain data [E].

`picture(session)` is built only from what a screen is already allowed to read: the session's `Observation` of
its own side, and the session itself (the same `Session` protocol the Pygame screen is typed against). So it can
never carry what the side's sensors don't show: a cloaked ship is exactly as hidden here as on the map.

Where the Pygame screen works something out with the game's own code (a contact's systems as our scans and hits
have shown them, whether a bank is charged, the crew's spirits in a word) the picture carries the answer, so
every screen says the same words and draws the same facts. `remote/coverage.py` lists where each value the
Pygame screen reads comes from, and tests hold the two to each other.

Values are rounded to what a screen can show (positions to a thousandth of a unit, a system's health and charge
to a hundredth), which keeps the changes from tick to tick small (`remote/changes.py`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..console import hud_words
from ..console.hud_words import Line
from ..console import target_words
from ..console.target_words import Row
from ..console.orders import TacticalOrder
from ..core import map_words
from ..core.map_words import Note
from ..console.mission_words import MissionWords, mission_lines
from ..console.reports import morale_words
from ..crew.helm import incoming
from ..crew.hails import Channel, mood_label
from ..crew.officers import Activity
from ..crew.proposals import Proposal
from ..crew.situation import MissionView
from ..crew.stock import TacticView
from ..session.command import Recording
from ..session.interface import Session
from ..session.prefs import BridgePrefs
from ..sim.allies import AllyStanding
from ..sim.away import AwayOp
from ..sim.map_lines import own_ship_lines
from ..sim.commands.targeting import split_locks
from ..sim.condition import picture as seen
from ..sim.observation import ContactView, Observation, OrdnanceView
from ..sim.ship import Launcher, PhaserBank, PowerReport, Shield, Ship, Subsystem, Tube, Drive, bank_ready, \
    repair_words
from ..sim.systems.disposition import Reading
from ..sim.world import Outcome, PendingScan
from ..tour.drill import LessonView
from .values import JSON, NOT_MOTION, number, plain

SYSTEM_DIGITS = 2       # health, charge and heat as a screen shows them


@dataclass(frozen=True, slots=True)
class SystemFeed:
    """One of a ship's systems. Fields after `pos` belong to some kinds of system only."""

    sid: str
    kind: str
    label: str
    damage: int
    health: float | None
    intact: bool
    destroyed: bool
    pos: tuple[float, float]
    charge: float | None = None           # phaser banks and torpedo tubes
    ready: bool | None = None             # a phaser bank: intact and fully charged
    lock: int | None = None               # banks and tubes: the ship it is locked on
    fire_mode: str | None = None          # banks
    role: str | None = None               # banks: attack or point defence
    spread: float | None = None           # banks
    arc: tuple[float, float] | None = None    # banks and tubes: the arc they bear on, (centre, width) off the bow
    autoload: bool | None = None          # tubes
    load_ordnance: str | None = None      # tubes: what they load next
    load_prox: float | None = None
    loaded: str | None = None             # tubes: the torpedo in the tube; launchers: the probe's code
    loaded_prox: float | None = None
    temp: float | None = None             # warp drives
    up: bool | None = None                # shields
    effective: float | None = None
    flash: float | None = None
    reinforced: bool | None = None
    state: str | None = None              # tubes: loaded, arming, empty, damaged or dry (console/hud_words.tube_state)


@dataclass(frozen=True, slots=True)
class PanelWords:
    """The side panels' words about one of our ships (console/hud_words.py), so both screens say the same."""

    torpedoes: Line
    torpedoes_more: Line                  # the same with every number, for 'hud detail' or a hovered panel
    repairs: Line
    morale: Line
    drives_tip: str
    power: str                            # charging or draining
    pd: tuple[str, ...]                   # the point-defence button's label, fullest first
    pd_click: str                         # the doctrine a click sets, and a right-click
    pd_right: str


@dataclass(frozen=True, slots=True)
class ShipFeed:
    """One of our own ships, as her captain's screen shows her."""

    id: int
    name: str
    cls: str
    faction: str
    side: int
    x: float
    y: float
    course: float
    warp: float
    desired_course: float
    desired_warp: float
    max_warp: float
    structure: float
    structure_max: float
    crew: int
    alive: bool
    exists: bool
    cloaked: bool
    evasive: bool
    hold_fire: bool
    engine_boost: float
    pd_doctrine: str
    morale: float
    morale_factor: float
    morale_words: str
    last_address: int
    boarding_party: int
    boarders: int
    boarder_side: int
    our_boarders: int                     # our people aboard her (an enemy's boarders aboard ours don't count)
    repair_priority: str | None
    repair_words: str
    repair_officer: str | None            # the officer running repairs, when one is
    under_repair: tuple[str, ...]         # system ids being repaired now
    hull_under_repair: bool
    delegated: tuple[str, ...]            # stations her officers hold
    docked_to: int | None
    target: int | None
    target_subsystem: str | None
    tractor: str | None                   # the tractor beam's system id
    tractor_target: int | None
    torps_remaining: int
    probes_remaining: int
    sensor_range: float
    power: PowerReport
    power_consumption: float
    leaking: bool                         # a damaged warp drive is leaving a plasma trail
    helm_mode: str                        # course, pursue, elude ... (sim.ship.HelmMode)
    helm_target: int | None               # the ship a pursue or elude is about
    helm_keep: float | None               # pursue/elude: the range she holds instead of closing or running
    conn: str                             # the officer in command of the whole bridge ("" = the captain)
    systems: dict[str, SystemFeed]
    banks: tuple[str, ...]                # system ids, in the ship's own order
    tubes: tuple[str, ...]
    launchers: tuple[str, ...]
    shields: tuple[str, ...]
    drives: tuple[str, ...]
    transporters: tuple[str, ...]
    split_locks: dict[int, tuple[tuple[int, ...], tuple[int, ...]]]   # target -> (banks, tubes), when divided
    incoming: tuple[int, ...]             # enemy torpedoes close enough to matter and not flying away
    ally_order: AllyStanding | None       # the standing orders the flagship has given her
    ally_summary: str                     # those orders in words, for the Fleet tab ("" on her own initiative)
    label: str                            # her name as the map shows it ('— destroyed', '· docked')
    lines: tuple[Note, ...]               # the lines under her name on the map (core/map_words.own_lines)
    aboard_hive: bool                     # a shuttle latched to the hive ship's hull: the map leaves her unnamed
    panel: PanelWords                     # the side panels' words about her


@dataclass(frozen=True, slots=True)
class SystemSeenFeed:
    """One of a contact's systems, as our scans and hits have shown it."""

    kind: str
    pos: tuple[float, float]
    damage: int | None                    # estimated damage now, whole percent (None: never seen)
    seen: int | None                      # damage when last seen
    seen_tick: int | None                 # when it was last seen (None: never)
    aimed: bool                           # last hurt by our aimed fire: her crews repair it slowly
    out: bool
    whole: bool
    aim: str | None = None                # the aim a click on it selects (None: it can't be aimed at)
    tip: str | None = None                # what hovering it on the schematic says


@dataclass(frozen=True, slots=True)
class GroupSeenFeed:
    """A contact's weapons, shields, engines... as a whole: what the target schematic's rows show."""

    label: str
    state: str                            # unknown | out | damaged | whole | seen
    total: int
    whole: int
    out: int
    known: int
    back_in: float | None                 # cycles until the first hurt one is whole again, by our estimate
    health: float | None


@dataclass(frozen=True, slots=True)
class SeenFeed:
    """A contact's condition as our scans and hits have shown it (sim/condition.py)."""

    systems: dict[str, SystemSeenFeed]
    groups: dict[str, GroupSeenFeed]      # by aim selector, in the schematic's order
    hull: float | None
    crew: int | None
    crew_max: int
    engines_out: bool
    weapons_out: bool
    blind: bool
    dead_in_water: bool
    badges: tuple[tuple[str, str], ...]   # short words for the map, worst first: (text, tone)
    rows: tuple[Row, ...] = ()            # the schematic's rows, most useful first (console/target_words.py)


@dataclass(frozen=True, slots=True)
class ContactFeed:
    """A ship on our sensors, or one we have lost: what we know of her, and nothing more."""

    view: ContactView
    name: str
    fate: str                             # alive | surrendered | gone
    demeanour: str
    is_hive: bool
    opening: str                          # a Borg ship's weakness we hold: harmonic | stolen | ""
    weak_point: str | None
    dormant: float
    pending_scan: PendingScan | None      # our ship's scan of her, while it runs
    adaptation: dict[str, float]          # a hive ship: how far it has adapted to each of our weapons
    reading: Reading | None               # the counsellor's read of her captain
    seen: SeenFeed | None                 # her systems as our scans and hits have shown them
    our_boarders: int                     # our people aboard her
    note: Note | None                     # the line under her name on the map (core/map_words.py)


@dataclass(frozen=True, slots=True)
class Countdown:
    """A ship about to blow up, which she announces to everyone."""

    ship: int
    x: float
    y: float
    left: float                           # cycles
    radius: float


@dataclass(frozen=True, slots=True)
class OfficerFeed:
    id: str
    name: str
    title: str
    aliases: tuple[str, ...]
    trust: str


@dataclass(frozen=True, slots=True)
class ChannelFeed:
    channel: Channel
    mood_words: str


@dataclass(frozen=True, slots=True)
class CommsFeed:
    channels: tuple[ChannelFeed, ...]     # newest first
    focus: int | None
    pinned: bool


@dataclass(frozen=True, slots=True)
class ProposalFeed:
    proposal: Proposal
    life: float                           # seconds it waits for Y or N


@dataclass(frozen=True, slots=True)
class SessionFeed:
    """What the bridge is doing: the alert, the officers, what they propose, the comms panel."""

    title: str
    in_battle: bool
    tick_length: float                    # seconds of battle in a tick, for smooth motion between ticks
    paused: bool
    speed: float = field(metadata=NOT_MOTION)  # the captain's clock (0.25, 0.5, 1 ...): not rounded to a tenth
    chart_auto: bool
    condition: str | None
    proposal: ProposalFeed | None
    recording: Recording | None
    style: str | None
    style_broken: str | None
    prefs: BridgePrefs
    classic: bool                         # the bridge kept as the original game had it (prefs.classic)
    mission: MissionView | None
    mission_words: MissionWords | None   # the mission card's words (console/mission_words.py)
    counsel_goal: str | None              # what the captain told the officers to plan for ('counsel <goal>')
    tactic: TacticView | None             # the tactic chosen while taking stock, for its strip (crew/stock.py)
    in_command: str | None                # the officer who has the conn
    officers: dict[str, OfficerFeed]
    activity: tuple[Activity, ...]
    inbound: tuple[tuple[str, float], ...]
    live_chart: tuple[str, ...] | None
    displays: dict[str, tuple[str, ...] | None]    # the live displays the screen keeps open, as they read now
    allies: tuple[int, ...]
    bases: dict[int, int | None]          # ally -> the nearest base she could dock at
    named_orders: dict[str, TacticalOrder]
    running_order: str | None
    lesson: LessonView | None
    comms: CommsFeed


@dataclass(frozen=True, slots=True)
class Picture:
    """Everything one side's screen shows of a battle at one tick."""

    tick: int
    time: float
    side: int
    player: int | None
    outcome: Outcome
    own: dict[int, ShipFeed]
    contacts: dict[int, ContactFeed]
    ordnance: dict[int, OrdnanceView]
    gone: tuple[int, ...]
    destroyed: tuple[int, ...]
    surrendered: tuple[int, ...]
    countdowns: tuple[Countdown, ...]
    plasma: dict[int, dict[str, tuple[float, float, int]]]      # trails we can see, by ship: point -> (x, y, tick laid)
    venting: dict[int, dict[str, tuple[float, float, int]]]     # trails our own ships are leaving
    harmonics: int                        # hits left with stolen Borg shield harmonics
    session: SessionFeed
    extra: dict[str, JSON] = field(default_factory=dict)        # reserved: nothing yet


def picture(session: Session, watching: Iterable[str] = ()) -> Picture:
    """The battle as `session`'s side sees it now. `watching` names the live displays the screen keeps open."""
    obs = session.obs
    player = session.player_id
    names = {x.id: x.name for x in obs.own_ships(alive_only=False)}
    names.update({c.id: c.label if c.identified else f"#{c.id}" for c in obs.contacts().values()})
    ops = {op.shuttle: op for op in obs.away_ops() if op.shuttle is not None}
    own = {s.id: _ship(s, obs, session, names, ops) for s in obs.own_ships(alive_only=False)}
    contacts = {c.id: _contact(c, obs, player) for c in obs.contacts().values()}
    return Picture(
        tick=obs.tick, time=obs.time, side=obs.side, player=player, outcome=obs.outcome,
        own=own, contacts=contacts, ordnance={o.id: o for o in obs.ordnance()},
        gone=tuple(sorted(obs.gone())), destroyed=tuple(sorted(obs.destroyed())),
        surrendered=tuple(sorted(obs.surrendered())),
        countdowns=tuple(Countdown(*c) for c in obs.countdowns()),
        plasma={sid: _trail(pts) for sid, pts in obs.plasma().items()},
        venting={sid: _trail(pts) for sid, pts in obs.venting().items()},
        harmonics=obs.insight().harmonics,
        session=_session(session, obs, watching),
    )


def _trail(points: list[tuple[float, float, int]]) -> dict[str, tuple[float, float, int]]:
    """A plasma trail keyed by when each point was laid ("1200", or "1200.1" for a second point that tick), so a
    trail that grows or fades changes by a point at a time, not as a whole new list."""
    out: dict[str, tuple[float, float, int]] = {}
    for x, y, tick in points:
        key = str(tick)
        n = 0
        while key in out:
            n += 1
            key = f"{tick}.{n}"
        out[key] = (x, y, tick)
    return out


def encode(p: Picture) -> JSON:
    """A picture as JSON-ready data."""
    return plain(p)


# ------------------------------------------------------------------ own ships

def _ship(s: Ship, obs: Observation, session: Session, names: dict[int, str], ops: dict[int, AwayOp]) -> ShipFeed:
    repairing, hull = obs.repairs(s.id)
    officer = session.repair_officer(s)
    op = ops.get(s.id) if s.alive and s.cls.craft else None
    return ShipFeed(
        label=map_words.own_label(s.name, None if s.alive else s.status.value, s.alive and s.docked_to is not None),
        lines=own_ship_lines(obs, s, s.id == session.player_id, op, names),
        aboard_hive=op is not None and op.phase == "aboard",
        panel=_panel(s, len(repairing), hull, officer.name if officer is not None else None, obs),
        id=s.id, name=s.name, cls=s.cls.id, faction=s.faction, side=s.side, x=s.x, y=s.y, course=s.course, warp=s.warp,
        desired_course=s.desired_course, desired_warp=s.desired_warp, max_warp=s.max_attainable_warp,
        structure=s.structure, structure_max=s.structure_max, crew=s.crew, alive=s.alive, exists=s.exists,
        cloaked=s.cloaked, evasive=s.evasive, hold_fire=s.hold_fire, engine_boost=s.engine_boost,
        pd_doctrine=s.pd_doctrine.value, morale=s.morale, morale_factor=s.morale_factor,
        morale_words=morale_words(s.morale), last_address=s.last_address,
        boarding_party=s.boarding_party(), boarders=s.boarders, boarder_side=s.boarder_side,
        our_boarders=obs.our_boarders(s.id),
        repair_priority=plain(s.repair_priority), repair_words=repair_words(s.repair_priority),
        repair_officer=officer.id if officer is not None else None,
        under_repair=tuple(sorted(repairing)), hull_under_repair=hull, delegated=tuple(sorted(s.delegated)),
        docked_to=s.docked_to, target=s.target, target_subsystem=s.target_subsystem,
        tractor=s.tractor.sid if s.tractor is not None else None, tractor_target=s.tractor_target,
        torps_remaining=s.torps_remaining, probes_remaining=s.probes_remaining, sensor_range=s.sensor_range(),
        power=s.power, power_consumption=s.power.consumption, leaking=obs.leaking(s.id),
        helm_mode=plain(s.helm_mode), helm_target=s.helm_target, helm_keep=s.helm_keep, conn=s.conn,
        systems={x.sid: _system(s, x) for x in s.subsystems()},
        banks=_sids(s.banks), tubes=_sids(s.tubes), launchers=_sids(s.launchers), shields=_sids(s.shields),
        drives=_sids(s.drives), transporters=_sids(s.transporters),
        split_locks={t: (tuple(b), tuple(u)) for t, (b, u) in split_locks(s).items()},
        incoming=tuple(o.id for o in incoming(obs, s)) if s.id == session.player_id else (),
        ally_order=obs.ally_order(s.id), ally_summary=_summary(obs, s.id),
    )


def _panel(s: Ship, fixing: int, hull: bool, officer: str | None, obs: Observation) -> PanelWords:
    click, right = hud_words.pd_next(s.pd_doctrine)
    return PanelWords(torpedoes=hud_words.torpedoes(s, False), torpedoes_more=hud_words.torpedoes(s, True),
                      repairs=hud_words.repairs(s, fixing, hull, officer, obs.rules),
                      morale=hud_words.morale(s, obs.rules), drives_tip=hud_words.drives_tip(s, obs.rules),
                      power=hud_words.power(s), pd=hud_words.pd_labels(s.pd_doctrine), pd_click=click.value,
                      pd_right=right.value)


def _summary(obs: Observation, sid: int) -> str:
    st = obs.ally_order(sid)
    if st is None:
        return ""
    names = {i: obs.name_of(i) for i in [*obs.contacts(), *(x.id for x in obs.own_ships(False))]}
    return st.summary(names)


def _sids(group: Iterable[Subsystem]) -> tuple[str, ...]:
    return tuple(x.sid for x in group)


def _n(v: float) -> float | None:
    return number(v, SYSTEM_DIGITS)


def _system(s: Ship, x: Subsystem) -> SystemFeed:
    base = dict(sid=x.sid, kind=plain(x.kind), label=x.label, damage=x.damage, health=_n(x.health), intact=x.intact,
                destroyed=x.destroyed, pos=(x.pos[0], x.pos[1]))
    if isinstance(x, PhaserBank):
        return SystemFeed(**base, charge=_n(x.charge), ready=bank_ready(s, x), lock=x.lock, fire_mode=plain(x.fire_mode),
                          role=plain(x.role), spread=_n(x.spread),
                          arc=(x.mount.arc_center, x.mount.arc_width))
    if isinstance(x, Tube):
        return SystemFeed(**base, charge=_n(x.charge), lock=x.lock, autoload=x.autoload, load_ordnance=x.load_ordnance,
                          load_prox=_n(x.load_prox), loaded=x.loaded.ordnance if x.loaded is not None else None,
                          loaded_prox=_n(x.loaded.prox) if x.loaded is not None else None,
                          state=hud_words.tube_state(s, s.tubes.index(x))[0],
                          arc=(x.mount.arc_center, x.mount.arc_width))
    if isinstance(x, Launcher):
        return SystemFeed(**base, loaded=x.loaded.code if x.loaded is not None else None)
    if isinstance(x, Drive):
        return SystemFeed(**base, temp=_n(x.temp))
    if isinstance(x, Shield):
        return SystemFeed(**base, up=x.up, effective=_n(x.effective), flash=_n(x.flash), reinforced=x.reinforced)
    return SystemFeed(**base)


# ------------------------------------------------------------------ contacts

def _note(c: ContactView, obs: Observation, player: int | None, seen: SeenFeed | None, aboard: int) -> Note | None:
    """The line under her name, as the Pygame map words it (core/map_words.py), for the player's side."""
    sid = c.id
    hive_words = None
    if obs.is_hive(sid):
        me = obs.own(player) if player is not None else None
        adapt = obs.adaptation(sid, player) if player is not None else {}
        hive_words = map_words.hive(adapt.get("phaser", 0.0), adapt.get("torpedo", 0.0), obs.dormant(sid),
                                    map_words.relay_words(obs.weak_point(sid)),
                                    me is not None and me.target == sid)
    hobbled = map_words.crippled(seen.badges if seen is not None else (), aboard) if c.visible else None
    return map_words.contact_note(c.solution, c.exhaust, c.visible, c.age, hive_words, obs.dormant(sid), hobbled)


def _scanning(obs: Observation, player: int | None, sid: int) -> PendingScan | None:
    """Our ship's scan of her, while it runs."""
    pend = obs.pending_scan(player) if player is not None else None
    return pend if pend is not None and pend.target_id == sid else None


def _contact(c: ContactView, obs: Observation, player: int | None) -> ContactFeed:
    sid = c.id
    seen_now = _seen(obs, c) if c.identified and c.cls is not None else None
    aboard = obs.our_boarders(sid)
    return ContactFeed(
        view=c, name=obs.name_of(sid), fate=obs.fate(sid), demeanour=obs.demeanour(sid), is_hive=obs.is_hive(sid),
        opening=obs.opening(sid), weak_point=obs.weak_point(sid), dormant=obs.dormant(sid),
        pending_scan=_scanning(obs, player, sid),
        adaptation=obs.adaptation(sid, player) if player is not None else {},
        reading=obs.read_captain(sid, player) if player is not None else None,
        seen=seen_now, our_boarders=aboard, note=_note(c, obs, player, seen_now, aboard),
    )


def _seen(obs: Observation, c: ContactView) -> SeenFeed | None:
    pic = seen(obs, c)
    if pic is None:
        return None
    dt = obs.rules.dt
    systems = {x.sid: SystemSeenFeed(
        kind=plain(x.kind), pos=(x.pos[0], x.pos[1]), damage=round(x.damage) if x.damage is not None else None,
        seen=x.seen, seen_tick=obs.tick - round(x.age / dt) if x.seen is not None else None, aimed=x.aimed,
        out=x.out, whole=x.whole, aim=target_words.KIND_GROUP.get(x.kind),
        tip=target_words.system_tip(x, target_words.KIND_GROUP[x.kind]) if x.kind in target_words.KIND_GROUP else None)
        for x in pic.systems}
    groups = {g.key: GroupSeenFeed(g.label, g.state, g.total, g.whole, g.out, g.known,
                                   number(g.back_in, 1) if g.back_in is not None else None,
                                   _n(g.health) if g.health is not None else None) for g in pic.groups}
    return SeenFeed(systems, groups, _n(pic.hull) if pic.hull is not None else None, pic.crew, pic.crew_max,
                    pic.engines_out, pic.weapons_out, pic.blind, pic.dead_in_water, tuple(pic.badges()),
                    target_words.rows(pic, c, obs.weak_point(c.id)))


# ------------------------------------------------------------------ the bridge

def _session(session: Session, obs: Observation, watching: Iterable[str]) -> SessionFeed:
    p = session.proposal
    boss = session.in_command()
    comms = session.comms
    allies = session.allies()
    mission = session.mission()
    return SessionFeed(
        title=session.title, in_battle=session.in_battle(), tick_length=session.tick_length, paused=session.paused,
        speed=session.speed, chart_auto=session.chart_auto, condition=session.condition,
        proposal=ProposalFeed(p, p.life) if p is not None else None,
        recording=session.recording, style=session.style, style_broken=session.style_broken, prefs=session.prefs,
        classic=session.prefs.classic,
        mission=mission, mission_words=mission_lines(mission) if mission is not None else None,
        counsel_goal=session.counsel_goal.text if session.counsel_goal is not None else None,
        tactic=session.tactic_view(),
        in_command=boss.id if boss is not None else None,
        officers={station: OfficerFeed(o.id, o.name, o.title, tuple(o.aliases), session.trust(o.id))
                  for station, o in session.officers().items()},
        activity=tuple(session.officer_activity(obs)), inbound=tuple(session.inbound()),
        live_chart=_lines(session.live_chart()),
        displays={live: _lines(session.display(live)) for live in sorted(set(watching))},
        allies=tuple(a.id for a in allies),
        bases={a.id: (b.id if (b := session.nearest_base(a)) is not None else None) for a in allies},
        named_orders=session.named_orders(), running_order=session.running_order(), lesson=session.lesson(),
        comms=CommsFeed(tuple(ChannelFeed(ch, mood_label(ch.mood)) for ch in comms.visible()), comms.focus,
                        comms.pinned),
    )


def _lines(lines: list[str] | None) -> tuple[str, ...] | None:
    return tuple(lines) if lines is not None else None
