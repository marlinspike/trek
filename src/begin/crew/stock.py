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
from dataclasses import dataclass, replace

from ..core.angles import ang_dist, bearing
from ..sim.observation import Observation
from .counsel import Plan
from .situation import EnemyView, Situation

WINDOW = 30.0          # seconds of fighting the momentum bar sums
TACTICS = 3            # tactics offered at once
CHECK_IN = 30.0        # seconds of battle a chosen tactic runs before its officer reports on it
DUEL_CHECK_IN = 15.0   # one on one, fights are short: the officer reports sooner
CLOSING = 150.0        # units a cycle: faster than this she is closing, not standing off
WORN = 0.15            # her shields' mean strength worn down this much: we are reaching her
LANDED = 0.05          # hull off her that counts as reaching her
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
    if e.headlong:
        return f"coming headlong, not dodging, now {e.range:,.0f}", True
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
    if e.closing > CLOSING:
        return f"closing, now {e.range:,.0f}", False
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


_ATTACK_VERBS = ("target", "engage", "attack", "disable", "capture", "strike", "fire", "focus", "split", "sweep", "pursue", "hunt",
                 "board", "tractor", "scan", "close")
_AWAY_VERBS = ("elude", "withdraw", "retreat", "run", "flee", "break off", "disengage")


def _named(line: str, name: str) -> bool:
    return re.search(r"(?<![\w'])" + re.escape(name) + r"(?![\w'])", line) is not None


def plan_marks(plan: Plan, s: Situation) -> tuple[Mark, ...]:
    """The strokes that show a tactic on the map: who goes for whom, from the console lines it would run."""
    enemies = [(e.handle, e.id) for e in s.enemies]
    allies = [(a.name.lower(), a.id) for a in s.allies]
    out: list[Mark] = []
    own: int | None = None                  # the ship the tactic's own `target` line names
    for line in plan.lines:
        low = line.lower().strip()
        whom = [sid for h, sid in enemies if _named(low, h)]
        if low.startswith("target ") and whom:
            own = whom[0]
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
            # an order that names nobody goes where the tactic aimed, else at our target
            out.extend(Mark(None, w, "attack") for w in whom or ([own] if own is not None else _aimed(s)))
    return tuple(dict.fromkeys(out))      # each stroke once, in order


def _aimed(s: Situation) -> list[int]:
    """Whom an order that names nobody goes for: our target, or the one enemy in the fight."""
    if s.target is not None:
        return [s.target]
    live = [e.id for e in s.enemies if not e.surrendered and not e.withdrawing]
    return live if len(live) == 1 else []


def _board_plan(s: Situation, plans: list[Plan]) -> Plan | None:
    """[E] Board the nearest ship it is safe to take, put to the captain by the tactical officer, straight from the
    situation (crew/objectives.safe_to_board), when none of the officers' plans already has it."""
    from ..core.words import the
    from .counsel import Step

    if "capture" in s.objectives:
        return None
    e = min((e for e in s.enemies if e.boardable), key=lambda e: e.range, default=None)
    who = next((p for p in plans if p.station == "tactical"), None)
    if e is None or who is None:
        return None
    return Plan("tactical", who.officer, who.name, who.perspective, f"Board {the(e.name)}",
                "She's weakened and no whole ship is near her. Open one shield, thin her crew through the gap and "
                "board her: a ship taken is a ship that fights for us.",
                (Step(f"capture {e.handle}", "board and keep her"),), ("prize",))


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
    board = next((p for p in plans if "prize" in p.keys), None) or _board_plan(s, plans)
    if board is not None and board not in tactics and tactics:
        # [E] a ship it is safe to board always gets a place: the officers' plans left it out at 357 of 357
        # moments one could have been taken (Mac pressure test, 2026-12-16)
        tactics = (*tactics[:-1], board)
    return Stock(head, tone, detail(s, dealt, taken), dealt, taken, notes, tactics,
                 tuple(plan_marks(p, s) for p in tactics))


# ------------------------------------------------------------------ a tactic, played out

@dataclass(frozen=True)
class Tactic:
    """A tactic the captain chose, with the fight as it stood then, so its officer can say how it went."""
    plan: Plan
    since: float              # battle time it was chosen
    check_at: float           # battle time its officer reports
    dealt0: float             # our side's damage dealt and taken, all battle, when it was chosen
    taken0: float
    hull0: float              # our hull then
    targets: tuple[int, ...]  # the enemies it goes for
    their_hull0: tuple[float | None, ...]
    their_down0: tuple[int, ...] = ()   # shields down on each, then
    their_shield0: tuple[float | None, ...] = ()   # and their shields' mean strength
    names: tuple[str, ...] = ()                    # and their names, to say what became of them
    their_out0: tuple[tuple[bool, bool, int | None], ...] = ()   # engines out, weapons out, weapons whole, then


@dataclass(frozen=True)
class TacticView:
    """The tactic on the map's strip: its title, how it is going in a few words, and the time to its check-in."""
    title: str
    officer: str
    words: str
    fraction: float | None    # progress 0..1, when there is something to measure
    left: float               # seconds to the check-in
    span: float


@dataclass(frozen=True)
class CheckIn:
    """The officer's report on a tactic: is it working, the numbers, and what they would do next."""
    officer: str
    title: str
    headline: str
    tone: str
    lines: tuple[str, ...]
    next: Plan | None


def targets_of(marks: tuple[Mark, ...]) -> tuple[int, ...]:
    return tuple(dict.fromkeys(m.to for m in marks if m.kind == "attack" and m.to is not None))


def stretch(s: Situation) -> float:
    """How long a tactic runs before its officer reports: half a minute, less in a duel, which is over sooner."""
    live = [e for e in s.enemies if not _out(e)]
    return DUEL_CHECK_IN if len(live) <= 1 else CHECK_IN


def finished(t: Tactic, s: Situation) -> bool:
    """Every ship the tactic went for is out of the fight: its officer need not wait to say so."""
    return bool(t.targets) and all(_out(_enemy(s, x)) for x in t.targets)


def begin(plan: Plan, marks: tuple[Mark, ...], s: Situation, dealt: float, taken: float,
          seconds: float | None = None) -> Tactic:
    """The tactic chosen now: `dealt` and `taken` are our side's totals for the whole battle so far."""
    seconds = stretch(s) if seconds is None else seconds
    goes = targets_of(marks)
    return _measured(Tactic(plan, s.time, s.time + seconds, dealt, taken, s.hull, goes, ()), s)


def again(t: Tactic, s: Situation, dealt: float, taken: float, seconds: float | None = None) -> Tactic:
    """The same tactic kept on: measured afresh from now, so its next report is about the next stretch."""
    seconds = stretch(s) if seconds is None else seconds
    # [E] a ship already out of the fight was reported on: the next stretch is judged on the ones left
    keep = [i for i, x in enumerate(t.targets) if not _out(_enemy(s, x))]
    names = tuple(t.names[i] if i < len(t.names) else "" for i in keep)
    return _measured(replace(Tactic(t.plan, s.time, s.time + seconds, dealt, taken, s.hull,
                                    tuple(t.targets[i] for i in keep), ()), names=names), s)


def _measured(t: Tactic, s: Situation) -> Tactic:
    """The tactic with each ship it goes for as she stands now."""
    seen = {e.id: e for e in s.enemies}
    es = [seen.get(x) for x in t.targets]
    return replace(t, their_hull0=tuple(e.hull if e else None for e in es),
                   their_down0=tuple(_down(e) if e else 0 for e in es),
                   their_shield0=tuple(_shield(e) if e else None for e in es),
                   their_out0=tuple(_outages(e) if e else (False, False, None) for e in es),
                   names=tuple(e.name if e else (t.names[i] if i < len(t.names) else "")
                               for i, e in enumerate(es)))


def _outages(e: EnemyView) -> tuple[bool, bool, int | None]:
    return e.engines_out, e.weapons_out, (e.weapons[0] if e.weapons is not None else None)


def _down(e: EnemyView) -> int:
    return sum(1 for x in (e.shields or ()) if x <= 0)


def _enemy(s: Situation, sid: int) -> EnemyView | None:
    return next((e for e in s.enemies if e.id == sid), None)


def _out(e: EnemyView | None) -> bool:
    return e is None or e.surrendered or e.withdrawing


def view(t: Tactic, s: Situation, dealt: float, taken: float) -> TacticView:
    """How the tactic is going, in a few words, for the strip."""
    left = max(0.0, t.check_at - s.time)
    span = max(1.0, t.check_at - t.since)
    if t.targets:
        e = _enemy(s, t.targets[0])
        h0 = t.their_hull0[0]
        if _out(e):
            return TacticView(t.plan.title, t.plan.name, "she is out of the fight", 1.0, left, span)
        assert e is not None
        if e.hull is not None:
            done = None if h0 is None or h0 <= 0 else max(0.0, min(1.0, (h0 - e.hull) / h0))
            down = _down(e)
            words = f"{e.name} hull {e.hull * 100:.0f}%" + (f" · shields {down}/{len(e.shields)} down" if e.shields else "")
            return TacticView(t.plan.title, t.plan.name, words, done, left, span)
    d, k = dealt - t.dealt0, taken - t.taken0
    return TacticView(t.plan.title, t.plan.name, f"dealt {d:,.0f} · took {k:,.0f} · our hull {s.hull * 100:.0f}%",
                      None, left, span)


def _shield(e: EnemyView) -> float | None:
    """Her shields as one figure: the mean strength of her sectors, a downed one counting nothing."""
    return None if not e.shields else sum(max(0.0, x) for x in e.shields) / (100.0 * len(e.shields))


def _went(t: Tactic, i: int, e: EnemyView) -> tuple[str, bool, bool]:
    """One ship the tactic went for: a line on her, whether we reached her, and whether we hurt her badly."""
    h0 = t.their_hull0[i] if i < len(t.their_hull0) else None
    sh0 = t.their_shield0[i] if i < len(t.their_shield0) else None
    down = _down(e) - (t.their_down0[i] if i < len(t.their_down0) else 0)
    hit = (h0 - e.hull) if h0 is not None and e.hull is not None else 0.0
    sh = _shield(e)
    worn = (sh0 - sh) if sh0 is not None and sh is not None else 0.0
    parts = []
    if h0 is not None and e.hull is not None:
        parts.append(f"hull {h0 * 100:.0f}% → {e.hull * 100:.0f}%")
    if sh0 is not None and sh is not None:
        parts.append(f"shields {sh0 * 100:.0f}% → {sh * 100:.0f}%")
    if e.engines_out:
        parts.append("engines out")
    if e.weapons_out:
        parts.append("weapons out")
    elif e.weapons is not None and e.weapons[0] < e.weapons[1]:
        parts.append(f"weapons {e.weapons[0]} of {e.weapons[1]}")
    # [E] only what this stretch did counts: engines already out when it began, coming back meanwhile, are not ours
    eng0, wout0, whole0 = t.their_out0[i] if i < len(t.their_out0) else (False, False, None)
    lost = e.weapons is not None and e.weapons[0] < (whole0 if whole0 is not None else e.weapons[1])
    new_eng, new_wout = e.engines_out and not eng0, e.weapons_out and not wout0
    crippled = new_eng or new_wout or lost
    reached = hit >= LANDED or down > 0 or worn >= WORN or crippled
    words = f"{e.name}: " + (", ".join(parts) if parts else "no reading")
    if e.her_phaser_range and e.range <= e.her_phaser_range and not e.weapons_out:
        words += f"; she is inside, {e.range:,.0f} off, in her phaser reach"
    elif not reached:
        words += f"; still {e.range:,.0f} off"
    else:
        words += f"; {e.range:,.0f} off"
    return words + ".", reached, hit >= 0.15 or down > 0 or new_eng or new_wout


def check_in(t: Tactic, s: Situation, dealt: float, taken: float, plans: list[Plan]) -> CheckIn:
    """The officer's report when the tactic's time is up: judged first by what it did to the ships it went for."""
    d, k = dealt - t.dealt0, taken - t.taken0
    lines: list[str] = []
    gone = reached = 0
    main_reached = main_hurt = False
    for i, sid in enumerate(t.targets):
        e = _enemy(s, sid)
        if _out(e):
            gone += 1
            name = e.name if e is not None else (t.names[i] if i < len(t.names) else "")
            fate = "destroyed" if e is None else "surrendered" if e.surrendered else "pulling out"
            if name:
                lines.append(f"{name}: {fate}.")
            if i == 0:
                main_reached = main_hurt = True
            continue
        assert e is not None
        words, got, hurt = _went(t, i, e)
        lines.append(words)
        reached += got
        if i == 0:
            main_reached, main_hurt = got, hurt
    lines.append(f"In {s.time - t.since:.0f} s we dealt {d:,.0f} and took {k:,.0f}. Our hull {s.hull * 100:.0f}%.")
    many = len(t.targets) > 1
    if t.targets and gone == len(t.targets):
        head, tone = ("Done, Captain: they are out of the fight." if many else
                      "Done, Captain: she is out of the fight."), "good"
    elif t.hull0 - s.hull > 0.15 or (k > 0 and k > d * 1.2):
        head, tone = "It isn't working, Captain.", "alert"
    elif t.targets and not reached and not gone:
        head, tone = f"Slow going, Captain: we haven't reached {'them' if many else 'her'} yet.", "caution"
    elif t.targets and not main_reached:
        head, tone = "Partly working, Captain.", "caution"
    elif main_hurt or (not t.targets and d > 0 and d >= k * 1.5):
        head, tone = "It is working, Captain.", "good"
    else:
        head, tone = "Slow going, Captain.", "caution"
    nxt = next((p for p in plans if p.title != t.plan.title), None)
    if "goad" in t.plan.keys and t.targets and gone < len(t.targets):
        head, tone, nxt = _goaded(t, s, plans, head, tone, nxt)
    return CheckIn(t.plan.name, t.plan.title, head, tone, tuple(lines), nxt)


def _goaded(t: Tactic, s: Situation, plans: list[Plan], head: str, tone: str,
            nxt: Plan | None) -> tuple[str, str, Plan | None]:
    """[E] A goad is judged by her temper, not by how far we got: she is meant to come to us. Coming headlong,
    it worked, and the next thing is the full spread on her line; not yet, the officer keeps at it (no other
    tactic offered over it) unless she is hurting us."""
    e = _enemy(s, t.targets[0])
    if e is None:
        return head, tone, nxt
    if e.headlong:
        spread = next((p for p in plans if "headlong" in p.keys), nxt)
        return "It is working, Captain: her blood is up, and she is coming headlong.", "good", spread
    if tone == "alert":
        return head, tone, nxt
    return "Not yet, Captain: she's angry, but not charging. Give it time, or goad her again.", "caution", None


__all__ = ["CHECK_IN", "CheckIn", "HEADING_CONE", "Mark", "Note", "Tactic", "TacticView", "DUEL_CHECK_IN", "again", "begin", "check_in", "finished", "stretch", "plan_marks", "targets_of", "view", "Stock", "TACTICS", "WINDOW", "detail", "headline", "note_for", "take_stock"]
