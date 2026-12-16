"""Taking stock [E]: the fight read at a glance, and the officers' ways forward from it.

Press Space in battle: the fight stops (or slows to a crawl) and the map itself tells the captain what is going on.
Each enemy in the fight carries a few words on what she is doing and how dangerous she is; one line says how the
fight is going, beside a bar of the damage dealt against the damage taken over the last half minute; and along the
foot of the map the officers offer their tactics (their counsel plans), each previewed on the map before it is
chosen. Picking one runs it, exactly as if the captain had typed its steps.

Everything here is read from `Situation` (what our sensors and our officers know), never from the world, so a
cloaked or unscanned ship says only what we could know. Pure: no drawing.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..core.angles import ang_dist, bearing
from ..sim.observation import Observation
from .counsel import Plan
from .situation import EnemyView, Situation

WINDOW = 30.0          # seconds of fighting the momentum bar sums
TACTICS = 3            # tactics offered at once
HEADING_CONE = 15.0    # degrees: a ship whose course points this close at one of ours is going for her
HURT = 0.4             # hull fraction under which a ship is called hurt
BADLY = 0.35           # our own hull under which getting clear comes first
NEAR_SHOT = 6000.0     # a loaded ship this close, with us inside her torpedo reach, is worth a word
HIGH_COUNT = 2         # the most dangerous ships, by `_danger`, marked high
MID_COUNT = 2          # and the next ones, marked middling


@dataclass(frozen=True)
class Note:
    """A few words beside one enemy ship on the map."""
    ship_id: int
    words: str
    level: str            # "high" | "mid" | "low": how much she threatens us now


@dataclass(frozen=True)
class Mark:
    """One stroke of a tactic's preview on the map: from a ship of ours (None: our own ship) toward an enemy, or
    away from her (`to` None with kind "away": away from the nearest)."""
    source: int | None
    to: int | None
    kind: str             # "attack" | "away" | "hail"


@dataclass(frozen=True)
class Stock:
    headline: str          # "Holding our own", in a few words
    tone: str              # "good" | "caution" | "alert" | "dim"
    detail: str            # the numbers behind it, in one short line
    dealt: float           # damage our side dealt over the window
    taken: float           # and took
    notes: tuple[Note, ...]
    tactics: tuple[Plan, ...]
    previews: tuple[tuple[Mark, ...], ...] = ()     # each tactic's strokes on the map, by its place in `tactics`

    @property
    def share(self) -> float | None:
        """Our share of the damage done in the window (0..1), or None when nobody has hit anybody."""
        total = self.dealt + self.taken
        return None if total <= 0 else self.dealt / total


def _going_for(obs: Observation | None, e: EnemyView, s: Situation) -> str | None:
    """The name of the ship of ours her course points at, while she is under way and closing on her."""
    if obs is None:
        return None
    c = obs.contact(e.id)
    if c is None or not c.visible or c.warp < 1.0:
        return None
    best: tuple[float, str] | None = None
    for ship in obs.own_ships():
        d = math.hypot(ship.x - c.x, ship.y - c.y)
        off = ang_dist(c.course, bearing(ship.x - c.x, ship.y - c.y))
        if off <= HEADING_CONE and (best is None or d < best[0]):
            best = (d, "us" if ship.id == s.ship.id else ship.name)
    return best[1] if best is not None else None


def note_for(s: Situation, e: EnemyView, obs: Observation | None = None) -> tuple[str, bool] | None:
    """What she is doing, in the fewest words, and whether it is aimed at us."""
    if e.surrendered:
        return None
    if e.withdrawing:
        return "pulling out", False
    if not e.visible:
        return "lost on sensors" + (", likely cloaked" if e.cloaked_hint else ""), False
    in_her_band = e.her_env is not None and e.her_env[0] <= e.range <= e.her_env[1]
    target = _going_for(obs, e, s)
    if target == "us":
        if e.tubes_loaded and in_her_band:
            return "lining up torpedoes on us", True
        if e.closing > 0:
            return "closing on us" + (", phasers in reach" if e.range <= e.her_phaser_range else ""), True
    if target is not None and target != "us":
        return f"going for {target}", False
    if e.range <= e.her_phaser_range:
        return f"alongside, {e.range:,.0f} off, phasers in reach", True
    if e.hull is not None and e.hull < HURT:
        return f"hull {e.hull * 100:.0f}%, " + ("falling back" if e.closing < 0 else "hurt"), False
    if e.tubes_loaded and in_her_band and e.range < NEAR_SHOT:
        return "torpedoes loaded, we're in her range", True
    if e.closing < -1.0:
        return f"opening the range, now {e.range:,.0f}", False
    return f"standing off at {e.range:,.0f}", False


def _level(e: EnemyView, words: str, at_us: bool, ranked: str) -> str:
    """Her mark on the map: her rank by danger, but a ship lining up torpedoes on us is always high, one coming
    for us at least middling, and a ship we can't see or that is leaving never more than low."""
    if not e.visible or e.withdrawing:
        return "low"
    if words.startswith("lining up"):
        return "high"
    if at_us and ranked == "low":
        return "mid"
    return ranked


def _danger(e: EnemyView, at_us: bool) -> float:
    """How much she threatens us now: her strength, nearer counting more, and more again if she is after us."""
    return e.threat * (2.0 if at_us else 1.0) / max(e.range, 1500.0)


def headline(s: Situation, dealt: float, taken: float) -> tuple[str, str]:
    """How the fight is going, in a few words, and its tone."""
    if s.hull < BADLY:
        return "Badly hurt: get clear", "alert"
    fighting = s.fighting
    if not fighting:
        return "Nobody to fight", "dim"
    total = dealt + taken
    if total <= 0:
        return ("Not yet engaged", "dim") if min(e.range for e in fighting) > 8000 else ("Closing to fight", "caution")
    share = dealt / total
    odds = s.ours / s.theirs if s.theirs > 0 else 2.0
    if share >= 0.65:
        return ("Winning" if odds >= 0.8 else "Hurting them, but outgunned"), "good"
    if share >= 0.4:
        return ("Holding our own" if odds >= 0.8 else "Holding, outgunned"), "caution"
    return ("Losing ground" if odds >= 0.8 else "Losing ground, outgunned"), "alert"


def detail(s: Situation, dealt: float, taken: float) -> str:
    """The numbers behind the headline: the last half minute, and the count of ships."""
    ours = 1 + len([a for a in s.allies if a.hull > 0])
    theirs = len(s.fighting)
    side = f"{ours} against {theirs}" if theirs else f"{ours} of ours"
    if dealt + taken <= 0:
        return side
    return f"last {WINDOW:.0f} s: dealt {dealt:,.0f}, took {taken:,.0f} · {side}"


_ATTACK_VERBS = ("target", "engage", "attack", "disable", "capture", "strike", "fire", "focus", "split", "sweep",
                 "board", "tractor", "scan", "close")
_AWAY_VERBS = ("elude", "withdraw", "retreat", "run", "flee", "break off", "disengage")


def _named(line: str, name: str) -> bool:
    return re.search(r"(?<![\w'])" + re.escape(name) + r"(?![\w'])", line) is not None


def plan_marks(plan: Plan, s: Situation) -> tuple[Mark, ...]:
    """The strokes that show a tactic on the map: who goes for whom, from the console lines it would run."""
    enemies = [(e.handle, e.id) for e in s.enemies]
    allies = [(a.name.lower(), a.id) for a in s.allies]
    out: list[Mark] = []
    for line in plan.lines:
        low = line.lower().strip()
        whom = [sid for h, sid in enemies if _named(low, h)]
        if low.startswith("tell "):
            ally = next((sid for n, sid in allies if _named(low, n)), None)
            if ally is None:
                continue
            if any(v in low for v in _AWAY_VERBS):
                out.append(Mark(ally, None, "away"))
            else:
                out.extend(Mark(ally, w, "attack") for w in whom[:1])
        elif low.startswith("hail "):
            out.extend(Mark(None, w, "hail") for w in whom[:1])
        elif low.startswith(_AWAY_VERBS):
            out.append(Mark(None, whom[0] if whom else None, "away"))
        elif low.startswith(_ATTACK_VERBS) or "," in low:
            out.extend(Mark(None, w, "attack") for w in whom)
    return tuple(dict.fromkeys(out))      # each stroke once, in order


def take_stock(s: Situation, dealt: float, taken: float, plans: list[Plan],
               obs: Observation | None = None) -> Stock:
    """The read of the fight now: a headline, a note on every enemy in it, and the officers' first tactics."""
    read = [(e, n) for e in s.enemies if (n := note_for(s, e, obs)) is not None]
    ranked = sorted(read, key=lambda r: -_danger(r[0], r[1][1]))
    level = {e.id: ("high" if i < HIGH_COUNT else "mid" if i < HIGH_COUNT + MID_COUNT else "low")
             for i, (e, _) in enumerate(ranked)}
    notes = tuple(Note(e.id, words, _level(e, words, at_us, level[e.id])) for e, (words, at_us) in read)
    head, tone = headline(s, dealt, taken)
    tactics = tuple(plans[:TACTICS])
    return Stock(head, tone, detail(s, dealt, taken), dealt, taken, notes, tactics,
                 tuple(plan_marks(p, s) for p in tactics))


__all__ = ["HEADING_CONE", "Mark", "Note", "plan_marks", "Stock", "TACTICS", "WINDOW", "detail", "headline", "note_for", "take_stock"]
