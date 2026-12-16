"""[E] Enemy captains in a nebula (nebula phase 3): how each navy uses the gas, and how it hunts a ship that hides there.

Ship sensors see nothing of a ship deep in the gas (sim/terrain.py), so a captain who loses his target there has the
same tools as the player: sensor probes sent to where she should be, a fleeting glimpse by a good crew, and his
own nerve. What he does with them is his navy's habit (doctrine `_follow`, `_cover`, `_ambush`):

* **Following her in.** A captain whose blood is up, or whose navy goes in after its prey, steers for where she
  should be by now (`probing.reckon`) and hunts at the gas's crawl. One who won't holds off the edge nearest her last
  fix, lets his probes do the looking, and goes in when they find her. A hive ship never enters the gas at all.
* **Probing.** A captain with sensor probes sends a spread after a ship lost in the gas (`probing.search_points`),
  once his last spread has had time to listen, while his side has few out. A fix from a probe or a glimpse turns the
  hunt back into a fight, and his ordinary fire discipline takes the shot.
* **Firing blind.** A hot-blooded navy waiting at the edge, and the hive, put a salvo now and then into the gas where
  she should be, fused to burst there: it rarely hits, but it reminds her she is hunted.
* **Taking cover.** A captain whose nerve breaks, or a raider who won't die for a prize, may run for the nearest
  deep gas rather than off the field, go silent there, and hold his fire unless she blunders close.
* **Lying in wait.** A patient navy (the Romulans) may slip into the fringe of a cloud near its prey before the fight,
  run silent, and strike when she comes within reach, or when its patience runs out.

Everything here reads only the side's own `Observation`: the clouds are public, the target is a last fix.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..core.angles import bearing
from ..sim.commands import Command, FireAtPoint, LaunchProbe, RunSilent
from ..sim.observation import ContactView, Observation
from ..sim.probing import FAN_SPACING, Point, at_bearing, deep_point, reckon, search_points
from ..sim.terrain import HIDDEN_AT, PROBE_LISTEN, PROBE_SIGHT, Terrain

if TYPE_CHECKING:
    from ..core.rng import Rng
    from ..sim.ship import Ship
    from .personality import Personality

GAS_PROBE_EVERY = 0.75      # × a probe's listening time: how soon a captain sends a fresh spread after his last
GAS_PROBE_WAIT = 8.0        # cycles a fix must be stale before a captain probes for her: he looks first, then probes
SIDE_PROBES_MAX = 6         # sensor probes a side keeps listening at once round the search: more is a waste
SEARCH_AFTER = 8.0          # cycles before the search starts to widen beyond where she should be
SEARCH_GROW = 120.0         # ... then its ring grows this much a cycle (she may crawl on, turn, or double back)
SEARCH_MAX = 24000.0        # ... to at most this
SEARCH_SWEEP = 4.0          # degrees a cycle each hunter's spot on the ring turns, so the ring is swept, not watched
PROBE_APART = 6000.0        # a new probe goes no nearer than this to one of the side's that is already looking
EDGE_STANDOFF = 2500.0      # how far outside the gas a captain who won't follow her in holds
EDGE_STEP = 250.0           # step when walking a line to the edge of the gas
EDGE_ARRIVED = 1500.0       # this close to his post at the edge, he waits there
BLIND_EVERY = 25.0          # cycles between one captain's blind salvos into the gas
BLIND_REACH = 0.8           # × the torpedo envelope's far edge: a blind salvo goes no farther
BLIND_FIRST = 0.6           # the first blind salvo comes (1 - up to this) × BLIND_EVERY after she is lost
BLIND_SPREAD = 1500.0       # the ring a blind salvo bursts on round where she should be
BLIND_TUBES = 2             # tubes a blind salvo spends
BLIND_MAX = 3               # blind salvos at one ship before she is found again: torpedoes are few
COVER_REACH = 40000.0       # deep gas this close is near enough to run for when beaten
COVER_HURT = 0.25           # damage (AICaptain.damage_ratio) a beaten captain must have taken before he hides
COVER_ARRIVED = 1500.0      # this close to his deep point, a captain taking cover stops and goes silent
STRIKE_FROM_COVER = 1.2     # × our phaser range: a ship this close to a captain in cover draws his fire
LURK_REACH = 40000.0        # a captain lies in wait only in gas this close to him
LURK_LEAD = 30.0            # cycles ahead along her track: he waits where she is going, not where she was
LURK_FAR = 15000.0          # ... and only while his prey is farther than this (else there's no time to hide)
LURK_DEPTH = 0.7            # gas density a lurking captain sits in: hidden, but near the fringe, looking out
LURK_PATIENCE = 120.0       # cycles he waits before he comes out anyway
LURK_STRIKE = 0.8           # × the torpedo envelope's far edge: his prey this close, he strikes
GAS_AHEAD = 3.0             # cycles of travel a hive ship looks ahead for gas it won't enter


@dataclass
class GasState:
    """One captain's dealings with the gas (lives on the `AICaptain`)."""

    lost: int | None = None            # the target we last decided about, lost in the gas
    follow: bool = False               # ... and whether we go in after her
    probed: int = -10 ** 9             # tick of our last sensor spread
    blind: int = -10 ** 9              # tick of our last blind salvo
    blinds: int = 0                    # blind salvos since we last had a fix on her
    cover: Point | None = None         # deep gas we are running for (or sitting in), beaten
    cover_tried: bool = False          # we've decided once already whether to take cover this time
    lurk: Point | None = None          # where we lie in wait for her, before the fight
    lurk_until: int = 0                # tick our patience runs out
    lurk_tried: bool = False
    silenced: bool = False             # we rigged for silent running ourselves (and must end it)


# ------------------------------------------------------------------ what a side knows

def lost_in_gas(obs: Observation, c: ContactView | None) -> bool:
    """Our target is a stale fix in (or at the edge of) the gas: lost there."""
    return c is not None and not c.visible and obs.gas(c.x, c.y) > 0.0


def edge_point(terrain: Terrain, sx: float, sy: float, fx: float, fy: float, standoff: float = EDGE_STANDOFF) -> Point:
    """Where to wait outside the gas for a ship lost at (fx, fy), coming from (sx, sy): walk back from her fix toward
    us until the gas ends, then `standoff` farther. Where we are, if the gas never ends on that line."""
    d = math.hypot(sx - fx, sy - fy)
    if d < 1e-6:
        return sx, sy
    ux, uy = (sx - fx) / d, (sy - fy) / d
    k = 0.0
    while k < d and terrain.gas(fx + ux * k, fy + uy * k) > 0.0:
        k += EDGE_STEP
    if k >= d:
        return sx, sy
    k = min(d, k + standoff)
    return fx + ux * k, fy + uy * k


def lurk_point(terrain: Terrain, sx: float, sy: float, tx: float, ty: float) -> Point | None:
    """Where to lie in wait for a ship at (tx, ty): the gas nearest her that is just deep enough to hide in, close
    enough to us. None when no cloud will do."""
    if not terrain:
        return None
    deep = deep_point(terrain, tx, ty)
    if deep is None:
        return None
    d = math.hypot(deep[0] - tx, deep[1] - ty)
    if d < 1e-6:
        return None                                  # she is in the gas herself: no ambush from it
    ux, uy = (deep[0] - tx) / d, (deep[1] - ty) / d
    k = 0.0
    while k < d and terrain.gas(tx + ux * k, ty + uy * k) < LURK_DEPTH:
        k += EDGE_STEP
    p = (tx + ux * k, ty + uy * k)
    if terrain.gas(*p) < HIDDEN_AT or math.hypot(p[0] - sx, p[1] - sy) > LURK_REACH:
        return None
    return p


def _looking(obs: Observation) -> list[Point]:
    """Where our side's sensor probes are looking (or on their way to look)."""
    return [o.stop if o.stop is not None else (o.x, o.y) for o in obs.ordnance()
            if o.friendly and o.kind == "probe" and (o.stop is not None or o.listening > 0)]


def sensor_probes_out(obs: Observation, near: Point | None = None, reach: float = math.inf) -> int:
    """Our side's sensor probes on their way to listen, or listening (only those within `reach` of `near`: a probe
    she has long since left behind doesn't count against a fresh spread)."""
    return sum(1 for p in _looking(obs) if near is None or math.hypot(p[0] - near[0], p[1] - near[1]) <= reach)


def search_ring(terrain: Terrain, c: ContactView) -> tuple[Point, float]:
    """Where the search for a ship lost in the gas centres (where she should be by now) and how wide it has grown:
    the longer she is missing, the farther she may be from there."""
    return reckon(terrain, c), min(SEARCH_MAX, SEARCH_GROW * max(0.0, c.age - SEARCH_AFTER))


def ring_point(terrain: Terrain, centre: Point, r: float, angle: float) -> Point:
    """The point on the search ring at `angle`, drawn in toward the centre until it is in the gas."""
    k = r
    while k > 0.0:
        p = at_bearing(centre[0], centre[1], angle, k)
        if terrain.gas(*p) > 0.0:
            return p
        k -= 1000.0
    return centre


def hunt_points(terrain: Terrain, c: ContactView, taken: list[Point], n: int, turn: float) -> list[Point]:
    """[E] Up to `n` places for sensor probes after a ship lost in the gas: where she should be and either side of her
    track at first, then round the widening search ring and half way in, none near a probe already looking."""
    centre, r = search_ring(terrain, c)
    if r < FAN_SPACING:
        cands = search_points(terrain, c)
    else:
        cands = [ring_point(terrain, centre, rr, turn + a) for rr in (r, r * 0.5) for a in range(0, 360, 60)]
    out: list[Point] = []
    for p in cands:
        if len(out) >= n:
            break
        if all(math.hypot(p[0] - q[0], p[1] - q[1]) >= PROBE_APART for q in (*taken, *out)):
            out.append(p)
    return out


def hunter_rank(obs: Observation, ship: Ship) -> tuple[int, int]:
    """This ship's place among her side's ships that can move, and how many there are: each takes its own part of a
    search."""
    ids = sorted(s.id for s in obs.own_ships() if not s.cls.is_base)
    return (ids.index(ship.id) if ship.id in ids else 0), max(1, len(ids))


def has_sensor_probe(obs: Observation, ship: Ship) -> bool:
    f = obs.content.factions.get(ship.faction)
    return f is not None and any((p := obs.content.probes.get(pid)) is not None and p.is_data_probe for pid in f.probes)


def gas_ahead(obs: Observation, ship: Ship, course: float, warp: float) -> bool:
    """Would this heading take her into the gas within `GAS_AHEAD` cycles (or a fringe's breadth)?"""
    a = math.radians(course)
    reach = max(warp, 1.0) * obs.rules.units_per_warp * GAS_AHEAD + 1500.0
    return any(obs.gas(ship.x + math.sin(a) * r, ship.y + math.cos(a) * r) > 0.0
               for r in (reach * 0.25, reach * 0.5, reach * 0.75, reach))


# ------------------------------------------------------------------ the captain's part

class GasTactics:
    """Mixed into `AICaptain`: what a captain does about the gas. Every method reads `self.gas`, a `GasState`."""

    if TYPE_CHECKING:                            # supplied by AICaptain
        gas: GasState
        personality: Personality
        rng: Rng
        retreating: bool
        withdrawing: bool

        def _cmd(self, cls: type[Command], ship: Ship, **kw: object) -> Command: ...
        def _log(self, obs: Observation, text: str) -> None: ...
        def _helm(self, obs: Observation, ship: Ship, course: float, warp: float) -> Command | None: ...
        def _lured(self, ship: Ship) -> bool: ...
        def combat_speed(self, ship: Ship, obs: Observation) -> float: ...
        def damage_ratio(self, ship: Ship) -> float: ...

    def _gas_doctrine(self) -> tuple[float, float, float]:
        d = self.personality.doctrine
        return d.follow, d.cover, d.ambush

    # -------------------------------------------------------------- hunting a ship lost in the gas

    def _gas_hunt(self, obs: Observation, ship: Ship, c: ContactView) -> Command | None:
        """The helm while our target is lost in the gas: in after her, or hold off the edge nearest her last fix."""
        g = self.gas
        follow, _cover, _ambush = self._gas_doctrine()
        if g.lost != c.id:
            g.lost = c.id
            p = self.personality
            g.follow = follow > 0 and self.rng.unit() < follow * (0.5 + p.aggression * 0.5)
            g.blinds = 0
            g.blind = obs.tick - round(self.rng.uniform(0.0, BLIND_FIRST) * BLIND_EVERY * obs.rules.ticks_per_cycle)
            plan = ("going in after her" if g.follow else
                    "blood up: going in after her" if self._lured(ship) and follow >= 0 else "holding off the edge")
            self._log(obs, f"{c.label} lost in the gas: {plan}")
        centre, r = search_ring(obs.terrain(), c)
        brg = bearing(centre[0] - ship.x, centre[1] - ship.y)
        if follow >= 0 and (g.follow or self._lured(ship) or obs.gas(ship.x, ship.y) >= HIDDEN_AT):
            # in the gas already, or going in: each hunter sweeps his own part of the widening ring round where she
            # should be, at whatever the gas allows
            k, n = hunter_rank(obs, ship)
            turn = 360.0 * k / n + SEARCH_SWEEP * obs.tick / obs.rules.ticks_per_cycle
            px, py = ring_point(obs.terrain(), centre, r, turn) if r > 1500.0 else centre
            if math.hypot(px - ship.x, py - ship.y) < 1000.0:
                return self._helm(obs, ship, ship.course + 30.0, 1.0)
            return self._helm(obs, ship, bearing(px - ship.x, py - ship.y), self.combat_speed(ship, obs))
        ex, ey = edge_point(obs.terrain(), ship.x, ship.y, c.x, c.y)
        d = math.hypot(ex - ship.x, ey - ship.y)
        if d <= EDGE_ARRIVED:
            return self._helm(obs, ship, brg, 0.0)
        warp = min(self.combat_speed(ship, obs), max(1.0, d / 1500.0))
        return self._helm(obs, ship, bearing(ex - ship.x, ey - ship.y), warp)

    def _gas_found(self, obs: Observation, c: ContactView) -> None:
        """A fix on a ship we lost in the gas (a probe heard her, or a glimpse): now we know where she hides, and a
        navy that enters the gas at all goes in after her when she is lost again."""
        g = self.gas
        if c.visible and g.lost == c.id:
            g.blinds = 0
        if c.visible and g.lost == c.id and not g.follow and self.personality.doctrine.follow >= 0:
            g.follow = True
            self._log(obs, f"fix on {c.label} in the gas: going in")

    def _gas_probes(self, obs: Observation, ship: Ship, c: ContactView | None) -> list[Command]:
        """A spread of sensor probes after a target lost in the gas: to where she should be, and either side."""
        g = self.gas
        p = self.personality
        if not lost_in_gas(obs, c) or not ship.launchers or p.doctrine.probe_use <= 0:
            return []
        assert c is not None
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - g.probed < GAS_PROBE_EVERY * PROBE_LISTEN * tpc or c.age < GAS_PROBE_WAIT:
            return []
        centre, r = search_ring(obs.terrain(), c)
        out = sensor_probes_out(obs, centre, r + 2.0 * PROBE_SIGHT)
        loaded = [i for i, lch in enumerate(ship.launchers) if lch.loaded is not None]
        if out >= SIDE_PROBES_MAX or not loaded or not has_sensor_probe(obs, ship):
            return []
        g.probed = obs.tick                    # one look either way: a captain who won't, won't for a while
        if self.rng.unit() > p.doctrine.probe_use + p.competence * 0.5:
            return []
        k, n = hunter_rank(obs, ship)
        points = tuple(hunt_points(obs.terrain(), c, _looking(obs), min(len(loaded), SIDE_PROBES_MAX - out),
                                   360.0 * k / n / 6.0 + 30.0 * (obs.tick // round(PROBE_LISTEN * tpc) % 2)))
        if not points:
            return []
        self._log(obs, f"sensor probes x{len(points)} into the gas after {c.label}")
        return [self._cmd(LaunchProbe, ship, launchers=tuple(loaded[:len(points)]), points=points, sensor=True)]

    def _blind_fire(self, obs: Observation, ship: Ship, c: ContactView | None) -> list[Command]:
        """[E] A hot-blooded navy (or the hive) at the edge puts a salvo into the gas where she should be, now and
        then: a long chance, and a reminder to her that she is hunted."""
        g = self.gas
        d = self.personality.doctrine
        if not lost_in_gas(obs, c) or not (d.rage > 0 or d.follow < 0) or g.follow:
            return []
        assert c is not None
        if g.lost != c.id:
            return []                          # not yet decided what to do about her (`_gas_hunt` does, at the helm)
        if g.blinds >= BLIND_MAX:
            return []
        if obs.tick - g.blind < BLIND_EVERY * obs.rules.ticks_per_cycle or obs.gas(ship.x, ship.y) > 0.0:
            return []
        spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo) if ship.tubes else None
        ready = [t.index for t in ship.tubes if t.loaded is not None and t.intact and t.enabled
                 and not obs.content.torpedoes[t.loaded.ordnance].special]
        if spec is None or len(ready) < BLIND_TUBES or ship.torps_remaining <= BLIND_TUBES:
            return []
        px, py = reckon(obs.terrain(), c, ahead=0.0)
        reach = (spec.arm_time + spec.max_time_fuse) * spec.velocity * obs.rules.units_per_warp * BLIND_REACH
        if math.hypot(px - ship.x, py - ship.y) > reach:
            return []
        g.blind = obs.tick
        g.blinds += 1
        self._log(obs, f"blind salvo into the gas at {c.label}'s reckoned position")
        return [self._cmd(FireAtPoint, ship, x=px, y=py, tubes=tuple(ready[:BLIND_TUBES]), spread=BLIND_SPREAD,
                          target=c.id)]

    # -------------------------------------------------------------- the hive won't enter

    def _keep_out(self, obs: Observation, ship: Ship, course: float, warp: float) -> tuple[float, float]:
        """[E] A navy that never enters the gas (doctrine follow < 0, the hive) stops at its edge instead."""
        if self.personality.doctrine.follow >= 0 or warp <= 0.0 or not obs.terrain():
            return course, warp
        if obs.gas(ship.x, ship.y) > 0.0 or gas_ahead(obs, ship, course, warp):
            # turn out of it if we're in it, else hold at the edge
            if obs.gas(ship.x, ship.y) > 0.0:
                out = edge_point(obs.terrain(), ship.x + math.sin(math.radians(course + 180)) * 50000.0,
                                 ship.y + math.cos(math.radians(course + 180)) * 50000.0, ship.x, ship.y, 500.0)
                return bearing(out[0] - ship.x, out[1] - ship.y), warp
            return course, 0.0
        return course, warp

    # -------------------------------------------------------------- taking cover

    def _choose_cover(self, obs: Observation, ship: Ship) -> None:
        """Beaten (retreating), a captain whose navy likes the gas may run for it rather than off the field."""
        g = self.gas
        if not self.retreating:
            g.cover_tried = False
            if g.cover is not None:
                g.cover = None
                self._log(obs, "recovered: coming out of the gas")
            return
        if g.cover is not None or g.cover_tried or ship.cls.is_base or not ship.can_move():
            return
        if self.damage_ratio(ship) < COVER_HURT:
            return                             # leaving a stalled fight unhurt: no need to hide, just go
        g.cover_tried = True
        _follow, cover, _ambush = self._gas_doctrine()
        if cover <= 0 or not obs.terrain() or self.rng.unit() >= cover:
            return
        p = deep_point(obs.terrain(), ship.x, ship.y)
        if p is None or math.hypot(p[0] - ship.x, p[1] - ship.y) > COVER_REACH:
            return
        g.cover = p
        self.withdrawing = False
        self._log(obs, f"beaten: running for the gas ({math.hypot(p[0] - ship.x, p[1] - ship.y):,.0f})")

    def _cover_helm(self, obs: Observation, ship: Ship) -> Command | None:
        g = self.gas
        assert g.cover is not None
        d = math.hypot(g.cover[0] - ship.x, g.cover[1] - ship.y)
        if d <= COVER_ARRIVED and obs.gas(ship.x, ship.y) >= HIDDEN_AT:
            return self._helm(obs, ship, ship.course, 1.0 if d > 300.0 else 0.0)
        return self._helm(obs, ship, bearing(g.cover[0] - ship.x, g.cover[1] - ship.y),
                          ship.max_attainable_warp)

    def hidden_in_cover(self, obs: Observation, ship: Ship) -> bool:
        """Sitting in the gas, waiting (cover or ambush): the moment to keep quiet."""
        g = self.gas
        spot = g.cover or g.lurk
        return (spot is not None and obs.gas(ship.x, ship.y) >= HIDDEN_AT
                and math.hypot(spot[0] - ship.x, spot[1] - ship.y) <= COVER_ARRIVED)

    def _quiet(self, obs: Observation, ship: Ship, c: ContactView | None) -> tuple[list[Command], bool]:
        """Silent running while hidden and waiting, and ended when we move on. Returns the commands, and whether to
        hold fire (hidden, and she is not close enough to be worth giving ourselves away)."""
        g = self.gas
        out: list[Command] = []
        hidden = self.hidden_in_cover(obs, ship)
        if hidden and not ship.silent:
            g.silenced = True
            out.append(self._cmd(RunSilent, ship, on=True))
        elif not hidden and ship.silent and g.silenced:
            g.silenced = False
            out.append(self._cmd(RunSilent, ship, on=False))
        hold = hidden and (c is None or not c.visible
                           or c.distance_to(ship.x, ship.y) > ship.cls.banks_range * STRIKE_FROM_COVER)
        return out, hold

    # -------------------------------------------------------------- lying in wait

    def _choose_lurk(self, obs: Observation, ship: Ship, c: ContactView | None) -> None:
        """Before the fight: a patient navy may slip into the fringe of a cloud near its prey and wait there."""
        g = self.gas
        if g.lurk_tried or c is None or not c.visible or ship.cls.is_base or not ship.can_move():
            return
        _follow, _cover, ambush = self._gas_doctrine()
        if ambush <= 0 or not obs.terrain() or c.distance_to(ship.x, ship.y) < LURK_FAR:
            return
        g.lurk_tried = True
        if self.rng.unit() >= ambush:
            return
        p = lurk_point(obs.terrain(), ship.x, ship.y, c.x + c.vx * LURK_LEAD, c.y + c.vy * LURK_LEAD)
        if p is None:
            return
        g.lurk = p
        g.lurk_until = obs.tick + round(LURK_PATIENCE * obs.rules.ticks_per_cycle)
        self._log(obs, f"lying in wait in the gas for {c.label}")

    def _lurk_helm(self, obs: Observation, ship: Ship, c: ContactView) -> Command | None:
        """To the ambush point and wait there, until she comes within reach, she hurts us, or patience runs out."""
        g = self.gas
        assert g.lurk is not None
        spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo) if ship.tubes else None
        reach = ((spec.arm_time + spec.max_time_fuse) * spec.velocity * obs.rules.units_per_warp * LURK_STRIKE
                 if spec is not None else ship.cls.banks_range * 2.0)
        close = c.visible and c.distance_to(ship.x, ship.y) <= reach
        hurt = ship.structure < ship.structure_max * 0.97
        if close or hurt or obs.tick >= g.lurk_until:
            why = "she's in reach" if close else ("we're hit" if hurt else "patience gone")
            self._log(obs, f"ambush sprung: {why}")
            g.lurk = None
            return None
        d = math.hypot(g.lurk[0] - ship.x, g.lurk[1] - ship.y)
        if d <= COVER_ARRIVED and obs.gas(ship.x, ship.y) >= HIDDEN_AT:
            return self._helm(obs, ship, bearing(c.x - ship.x, c.y - ship.y), 0.0)
        return self._helm(obs, ship, bearing(g.lurk[0] - ship.x, g.lurk[1] - ship.y),
                          self.combat_speed(ship, obs))


__all__ = [
    "BLIND_EVERY", "COVER_REACH", "EDGE_STANDOFF", "GasState", "GasTactics", "LURK_PATIENCE", "SIDE_PROBES_MAX",
    "edge_point", "gas_ahead", "has_sensor_probe", "lost_in_gas", "lurk_point", "sensor_probes_out",
]
