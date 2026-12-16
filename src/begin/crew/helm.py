"""How an officer at the helm flies the ship in a fight [E].

The AI captain's helm (weave toward the target, open to torpedo standoff) is
good enough for enemy ships, but an officer flying for the captain is asked for
more: get out of the way of incoming torpedoes, keep the ship out of harm's
way, and give whoever is working the weapons the best chance.

`plan_helm` tries a spread of helm orders (course and warp), predicts where
each takes the ship over the next few seconds with the ship's real turn and
acceleration limits, and scores the outcome:

- incoming torpedoes: each one is flown along its straight course; a helm
  order whose path passes within its proximity fuse (plus a margin) is
  penalised by the warhead. Torpedoes are aimed at where the ship would be
  if it held its course, so turning or changing speed as soon as one is
  launched is what makes it miss;
- range: the distance the weapons officer wants (just inside torpedo reach
  for a salvo, out of the enemy's phaser reach while reloading);
- shields: the strongest shield toward the enemy, a weak one away.

The winner becomes an ordinary `SetHelm`, and the plan's reason is what the
officer reports ("Evading two torpedoes, coming to 270").
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.angles import bearing, norm360, turn_delta
from ..sim.observation import ContactView, Observation, OrdnanceView
from ..sim.ship import Ship

STEP = 0.25            # seconds per prediction step
HORIZON = 4.0          # seconds of prediction for range and facing
THREAT_LOOK = 6.0      # seconds a torpedo is followed
MARGIN = 150.0         # units beyond a torpedo's proximity fuse that still counts as too close
THREAT_RANGE = 9000.0  # torpedoes further than this are ignored
STANDOFF_MARGIN = 2.0  # [E] × her phaser reach: the least range the helm holds an armed ship at by default
TURN_COST = 0.8        # [E] score lost for turning right round (less for less): near-equal orders don't swing the helm
REL_COURSES = (0.0, 30.0, -30.0, 60.0, -60.0, 90.0, -90.0, 135.0, -135.0, 180.0)


@dataclass(frozen=True)
class HelmPlan:
    course: float
    warp: float
    reason: str             # "evade" | "close" | "open" | "hold", or the captain's own "approach" | "fight"
    threats: int            # torpedoes that would have hit on the old course
    dodged: int             # of those, how many miss on the new one
    want: float             # the range being kept
    range_now: float
    since: int = 0          # tick this kind of manoeuvre began

    def describe(self, target: str) -> str:
        if self.reason == "evade":
            n = "a torpedo" if self.threats == 1 else f"{self.threats} torpedoes"
            return f"Evading {n}, coming to {self.course:.0f} warp {self.warp:.0f}"
        if self.reason == "close":
            return f"Closing on {target} to {self.want:,.0f}"
        if self.reason == "open":
            return f"Opening the range from {target} to {self.want:,.0f}"
        if self.reason == "fight":
            return f"Fighting {target} at close range, strongest shield toward it"
        if self.reason == "approach":
            return f"Closing on {target}, weaving ({self.range_now:,.0f} away)"
        if self.range_now <= 0:
            return f"Holding course {self.course:.0f} warp {self.warp:.0f}"
        return f"Holding {target} at {self.range_now:,.0f}, best shield toward it"


def _path(ship: Ship, course: float, warp: float, upw: float, seconds: float) -> list[tuple[float, float]]:
    """Where the ship will be every STEP seconds under this helm order (the helm system's own limits)."""
    cls = ship.cls
    x, y, crs, w = ship.x, ship.y, ship.course, ship.warp
    want = max(0.0, min(warp, ship.max_attainable_warp))
    out: list[tuple[float, float]] = []
    target = norm360(course)
    n = int(seconds / STEP)
    for i in range(n):
        if w == want and crs == target:
            # settled on the new course and speed: the rest of the path is a straight line
            r = math.radians(crs)
            dx, dy = math.sin(r) * w * upw * STEP, math.cos(r) * w * upw * STEP
            for _ in range(n - i):
                x += dx
                y += dy
                out.append((x, y))
            break
        diff = want - w
        if abs(diff) < 0.05 or (want <= 1.0 and w <= 1.0):
            w = want
        elif diff > 0:
            w += min((cls.w1accel / w if w >= 1.0 else cls.w1accel) * STEP, diff)
        else:
            w -= min(cls.decel * STEP, -diff)
        d = turn_delta(crs, course)
        if d and cls.w1turn > 0:
            rate = cls.w1turn / max(abs(w), 1.0) * STEP
            crs = norm360(course) if abs(d) <= rate else norm360(crs + math.copysign(rate, d))
        r = math.radians(crs)
        x += math.sin(r) * w * upw * STEP
        y += math.cos(r) * w * upw * STEP
        out.append((x, y))
    return out


def _miss(path: list[tuple[float, float]], t: OrdnanceView) -> float:
    """The closest this torpedo comes to the ship along the predicted path.

    Between samples the torpedo moves far, so each step checks the closest point of its segment to where
    the ship is at the end of that step (which includes the sample itself). Squared distances, one root:
    this runs for every candidate helm order against every torpedo, so it is the planner's hot loop."""
    if not path:
        return 1e9
    r = math.radians(t.course)
    sx, sy = math.sin(r) * t.speed * STEP, math.cos(r) * t.speed * STEP
    seg = sx * sx + sy * sy
    tx, ty = t.x, t.y
    x0, y0 = path[0]
    best = (tx - x0) * (tx - x0) + (ty - y0) * (ty - y0)
    for x, y in path:
        ax, ay = tx - x, ty - y
        if seg > 0:
            u = -(ax * sx + ay * sy) / seg
            if u > 1.0:
                u = 1.0
            elif u < 0.0:
                u = 0.0
            ax += sx * u
            ay += sy * u
        d = ax * ax + ay * ay
        if d < best:
            best = d
        tx += sx
        ty += sy
    return math.sqrt(best)


def _relevant(ship: Ship, threats: list[OrdnanceView], upw: float, seconds: float) -> list[OrdnanceView]:
    """The torpedoes that could come near the ship under some helm order in the next `seconds`.

    However the helm turns, the ship stays within (her top speed × time) of where she is now, so a
    torpedo whose own straight path never comes within that reach of her start (plus its fuse and the
    planner's margins) scores nothing on any path. Dropping it up front changes no plan."""
    top = max(abs(ship.warp), ship.max_attainable_warp) * upw
    out = []
    for t in threats:
        r = math.radians(t.course)
        vx, vy = math.sin(r) * t.speed, math.cos(r) * t.speed
        ax, ay = t.x - ship.x, t.y - ship.y
        v2 = vx * vx + vy * vy
        k = 0.0 if v2 <= 0 else max(0.0, min(seconds, -(ax * vx + ay * vy) / v2))
        closest = math.hypot(ax + vx * k, ay + vy * k)
        if closest <= top * seconds + t.prox + MARGIN + 300.0 + t.speed * STEP:
            out.append(t)
    return out


def incoming(obs: Observation, ship: Ship) -> list[OrdnanceView]:
    """Enemy torpedoes close enough to matter and not flying away from us."""
    out = []
    for t in obs.threats():
        if t.kind != "torpedo":
            continue
        dx, dy = ship.x - t.x, ship.y - t.y
        d = math.hypot(dx, dy)
        if d > THREAT_RANGE:
            continue
        r = math.radians(t.course)
        if d > 1500 and (math.sin(r) * dx + math.cos(r) * dy) <= 0:
            continue   # heading away
        out.append(t)
    return out


def threatened(obs: Observation, ship: Ship, threats: list[OrdnanceView]) -> int:
    """How many of these torpedoes would go off on us if the helm held its present order."""
    if not threats:
        return 0
    return _danger(_path(ship, ship.desired_course, ship.desired_warp, obs.rules.units_per_warp, THREAT_LOOK), threats)[1]


def _danger(path: list[tuple[float, float]], threats: list[OrdnanceView]) -> tuple[float, int]:
    cost, hits = 0.0, 0
    if not path:
        return cost, hits
    xs = [p[0] for p in path]
    ys = [p[1] for p in path]
    px0, px1, py0, py1 = min(xs), max(xs), min(ys), max(ys)
    reach = len(path) * STEP
    for t in threats:
        zone = t.prox + MARGIN
        # a torpedo whose whole flight stays well clear of the box round the path can't score: skip the sums
        r = math.radians(t.course)
        ex, ey = t.x + math.sin(r) * t.speed * reach, t.y + math.cos(r) * t.speed * reach
        gx = max(0.0, min(t.x, ex) - px1, px0 - max(t.x, ex))
        gy = max(0.0, min(t.y, ey) - py1, py0 - max(t.y, ey))
        if gx * gx + gy * gy >= (zone + 300.0) ** 2:
            continue
        m = _miss(path, t)
        if m < zone + 300.0:
            cost += t.yield_ * t.count * min(1.0, (zone + 300.0 - m) / 300.0)
        if m < zone:
            hits += t.count     # a salvo flies as one group: count its rounds
    return cost, hits


def plan_helm(obs: Observation, ship: Ship, c: ContactView | None, want: float | None,
              max_warp: float) -> HelmPlan | None:
    """The best helm order for the next few seconds, or None when there is nothing to fly against."""
    threats = incoming(obs, ship)
    if c is None and not threats:
        return None
    upw = obs.rules.units_per_warp
    look = max(HORIZON, THREAT_LOOK if threats else HORIZON)
    threats = _relevant(ship, threats, upw, look)
    base = ship.desired_course
    courses = {norm360(base + d) for d in REL_COURSES}
    if c is not None:
        brg = bearing(c.x - ship.x, c.y - ship.y)
        courses |= {norm360(brg + d) for d in (0.0, 45.0, -45.0, 90.0, -90.0, 135.0, -135.0, 180.0)}
    top = max(1.0, min(max_warp, ship.max_attainable_warp))
    warps = sorted({round(top, 1), round(max(1.0, top * 0.6), 1), round(max(1.0, top * 0.3), 1), 0.0,
                    round(min(top, max(0.0, ship.desired_warp)), 1)})
    hold = _path(ship, ship.desired_course, ship.desired_warp, upw, look)
    _, threatened = _danger(hold, threats)
    best: tuple[float, float, float, int] | None = None
    h_idx = int(HORIZON / STEP) - 1
    for crs in courses:
        for w in warps:
            path = _path(ship, crs, w, upw, look)
            danger, hits = _danger(path, threats)
            score = -danger
            if c is not None:
                px, py = path[h_idx]
                tx, ty = c.x + c.vx * HORIZON, c.y + c.vy * HORIZON
                d = math.hypot(tx - px, ty - py)
                if want is not None:
                    score -= 4.0 * abs(d - want) / 1000.0
                # shields: the sector facing the enemy at the end of the turn, weighted by how hurt it is
                rel = norm360(bearing(tx - px, ty - py) - crs)
                sh = ship.shield_for_bearing(rel)
                if sh is not None:
                    score -= 2.0 * (1.0 - max(0.0, sh.effective) / 100.0)
            # a small preference for the order already given keeps the helm steady when nothing better is on offer
            if abs(turn_delta(crs, ship.desired_course)) < 1 and abs(w - ship.desired_warp) < 0.2:
                score += 0.3
            # [E] and a cost for swinging the bow: two courses that scored within a hair of each other had the helm
            # reversing its turn every few seconds in a close fight. A torpedo's danger far outweighs it
            score -= TURN_COST * abs(turn_delta(crs, ship.desired_course)) / 180.0
            if best is None or score > best[0]:
                best = (score, crs, w, hits)
    assert best is not None
    _, crs, w, hits = best
    d_now = c.distance_to(ship.x, ship.y) if c is not None else 0.0
    if threatened and hits < threatened:
        reason = "evade"
    elif want is not None and c is not None and d_now > want + 600:
        reason = "close"
    elif want is not None and c is not None and d_now < want - 600:
        reason = "open"
    else:
        reason = "hold"
    return HelmPlan(crs, w, reason, threatened, threatened - hits, want or 0.0, d_now)


def support_range(obs: Observation, ship: Ship, c: ContactView) -> float | None:
    """The range that gives the weapons officer her torpedo shot: when a salvo is loaded, just inside torpedo
    reach and outside the enemy's phasers. None when there is no salvo to set up (then the captain's usual
    helm does the rest). A faster ship is held off too, as far as she lets us: no knife fight while she's armed."""
    rules = obs.rules
    from .objectives import boarding_ready

    if boarding_ready(obs, ship, c):
        return rules.beam_range * 0.5       # [E] her crew is few enough: in to transporter range to board her
    loaded = [t for t in ship.tubes if t.intact and t.enabled and t.loaded is not None]
    usable = [t for t in ship.tubes if t.intact and t.enabled]
    if not usable or ship.torps_remaining <= 0 or len(loaded) < max(1, len(usable) // 2):
        return None
    if _torpedoes_held(obs, ship, c):
        return ship.cls.banks_range * 0.6   # [E] disabling her, torpedoes held back: in to phaser range instead
    their_banks = c.cls.banks_range if c.cls is not None else 2200.0
    spec = obs.content.torpedoes.get(loaded[0].loaded.ordnance)  # type: ignore[union-attr]
    if spec is None:
        return None
    speed = spec.velocity * rules.units_per_warp
    lo = speed * spec.arm_time * 1.3
    hi = min(speed * (spec.arm_time + spec.max_time_fuse) * 0.9, speed * (spec.arm_time + 1.5))
    return max(lo + 300.0, min(hi - 500.0, lo + (hi - lo) * 0.3), their_banks + 600.0)



def standoff_range(obs: Observation, ship: Ship, c: ContactView) -> float | None:
    """[E] Where the helm holds an armed enemy when no objective sets the range: inside our torpedo reach and
    outside her phasers, so the fight is fought at our range and she is crippled before she can answer. None when
    she is weakened (disarmed, or opened up and crippled: then we close to finish her with phasers and boarders), when
    her torpedoes are spent (tubes out, or her whole magazine counted off) and our phasers match hers, or when we have
    no torpedoes to fight at range with.
    A faster ship that gets inside is still not fought there while she is armed: the helm keeps opening the range
    (Reuben, 2026-12-16: stand off and weaken her first; phasers and boarders are the finish, not the fight)."""
    from ..ai.captain import AICaptain
    from .objectives import clear_to_finish, torpedoes_spent, weakened

    if c.cls is None or not c.visible or obs.is_hive(c.id) or c.cls.is_base:
        return None
    if weakened(c, obs) and clear_to_finish(c, obs):
        return None                         # [E] the finish: in with phasers, unless whole ships are beside her
    if torpedoes_spent(c) and AICaptain._phasers_match(ship, c) and clear_to_finish(c, obs):
        return None                         # [E] her torpedoes are spent and our banks match hers: closing costs little
    usable = [t for t in ship.tubes if t.intact and t.enabled]
    if not usable or ship.torps_remaining <= 0:
        return None
    spec = obs.content.torpedoes.get(usable[0].load_ordnance or ship.cls.torpedo)
    if spec is None:
        return None
    rules = obs.rules
    their_banks = c.cls.banks_range
    speed = spec.velocity * rules.units_per_warp
    lo = speed * spec.arm_time * 1.3
    hi = min(speed * (spec.arm_time + spec.max_time_fuse) * 0.9, speed * (spec.arm_time + 1.5))
    return max(lo + 300.0, min(hi - 500.0, lo + (hi - lo) * 0.3), their_banks * STANDOFF_MARGIN)


def _hobbled(obs: Observation, c: ContactView) -> bool:
    """[E] Her engines are out: whatever her class can make, she can't run us down, so the range is ours to hold."""
    from .objectives import disabled

    return disabled(c, "propulsion", obs)


def _torpedoes_held(obs: Observation, ship: Ship, c: ContactView) -> bool:
    """[E] An officer disabling or taking a ship that can't run holds torpedoes once her hull is low, so only
    phasers will do, and the helm goes in to phaser range."""
    from .objectives import DISABLE_TORPEDO_HULL, clear_to_finish, hull_seen, weakened
    from .officers import _cannot_run

    jobs = [o for o in ship.objectives if o.goal in ("disable", "capture") and c.id in o.targets]
    if not jobs:
        return False
    hobbling = any(o.goal == "disable" and o.group == "propulsion" for o in jobs)
    if not hobbling and not _cannot_run(obs, c) and not (weakened(c, obs) and clear_to_finish(c, obs)):
        # she can still fight and run: closing to phaser range on her is how ships are lost. A weakened ship with
        # no whole one beside her is the exception: boarding her starts with thinning her crew at phaser range [E]
        return False
    # [E] taking out her engines is the exception: with torpedoes held, only phasers can finish the job, and
    # standing off at torpedo range would leave her to limp on forever
    hull = hull_seen(c)
    return hull is not None and hull <= DISABLE_TORPEDO_HULL


__all__ = ["HelmPlan", "incoming", "plan_helm", "standoff_range", "support_range", "threatened"]
