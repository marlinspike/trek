"""AI captain: Begin 2.0's decoded ship AI, adapted to real time [R + E].

The decision tree follows the reconstruction (fireflyk64 AI_AND_COMBAT.md
and `ai/behavior.rs`): reflexes, morale, target scoring with distance
bands, phaser and torpedo fire discipline, weapon-dominance maneuvering
(phaser range vs torpedo standoff with weaving) and temperature panic.

Remake additions [E]:
* it sees only its side's `Observation` (fog of war, stale tracks, cloaks);
* layered cadence: reflexes every couple of ticks, tactics at the crew's
  reaction cadence, strategy (target choice, morale) once a cycle;
* captain competence and creativity gate subsystem targeting, shield
  reinforcement and probe use; doctrine biases weapons, focus and surrender;
* every decision is written to a trace;
* it fights to its ship's strengths (`smart`): it weighs its own banks, tubes,
  warheads and shields against the target's, closes for phasers only when that
  is the better trade (or the target's shields or hull are gone), keeps a torpedo
  boat outside the target's phaser reach, stays out of a stronger enemy's reach
  when it is the faster ship, and turns a fresh shield toward the enemy when the
  one facing it fails.

Fighting as a force [E] (`smart`):
* captains prefer a target their scans show is already badly hurt, and leave a
  base for last while it still has mobile defenders close by;
* a second ship closing on a target its shipmate is already fighting comes in
  on the flank, so the two of them hit different shields;
* a damaged ship with a friendly base on the field docks to repair, then
  rejoins the fight;
* when nobody has landed a hit for a long while, the stronger side presses
  the attack and the weaker one leaves, so fights end instead of stalling.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

from ..content.schema import FireHabit
from ..core.angles import ang_dist, bearing, norm360
from ..core.rng import Rng
from ..sim.commands import (
    Authority, Command, ConfigureAutoload, ControlProbe, Dock, FirePhasers, FireTorpedoes, LaunchProbe, ReinforceShield,
    Remodulate,
    SelectTarget, SelfDestruct, SetCloak, SetHelm, SetShields, Surrender, Tractor, Transport,
)
from ..crew.helm import incoming, plan_helm, threatened
from ..sim.allies import DEFAULT_APPROACH_RANGE, DEFAULT_ESCORT_RANGE, DEFEND_RANGE, AllyStanding
from ..sim.observation import ContactView, Observation
from ..sim.ship import SHIELD_FACINGS, Ship
from ..sim.ship import bank_ready
from ..sim.systems.phasers import bank_bears_point
from .computer import torpedo_envelope
from .nebula import GasState, GasTactics, lost_in_gas
from .personality import Personality
from .trace import Trace

# decoded constants [R] (constants.rs)
AI_DISTANCE_BANDS = (3.0, 1.9, 1.75, 1.5, 1.4, 1.3, 1.2, 1.15, 1.125, 1.1)
AI_SCORE_BAND_WIDTH = 2000.0
AI_FAR_BAND_MULT = 0.5
AI_TARGET_STICKINESS = 1.25
AI_STALE_CONTACT_MULT = 0.1
AI_PHASER_SPREAD = 10.0
AI_FF_TOLERANCE = 5.0
AI_AGGR_FIRE_BIAS = 0.1
AI_RETREAT_DAMAGE = 0.75
AI_RETREAT_RECOVER = 0.5
AI_TEMP_PANIC_ENTER = 0.85
AI_TEMP_PANIC_EXIT = 0.4
AI_TEMP_NORM_BASE = 12.0
AI_TEMP_NORM_RANGE = 28.0
AI_APPROACH_CONE = 10.0
AI_APPROACH_WARP_AGGR = 4.0
AI_JINK_LEAD_OFFSET = 20.0
AI_WEAVE_THREAT_RANGE = 25000.0
AI_WEAVE_DIST_DIV = 833.33
AI_WEAVE_AMP_MAX = 31.0
AI_WEAVE_AGGR_BASE = 1.1
AI_SIDESTEP = 90.0
AI_KNIFE_FIGHT_RANGE = 1.5       # [E] × phaser range: inside it, fight rather than reopen the range
DANGER_CLOSE_COMPETENCE = 0.5   # [E] a captain this competent never launches a probe the target can burst on us
SLIP_CYCLES = 4.0               # cycles a captain who cloaked to slip a tractor beam stays hidden [E]
AI_BASE_STANDOFF = 0.6           # [E] × phaser range: the closest an attacker comes to a base
AI_STANDOFF_OPEN_ANGLE = 70.0     # [E] degrees off dead astern when opening to torpedo standoff
AI_FANATIC_RAM = 0.9
AI_REMODULATE_AT = 0.6           # [E] the Borg's grip on our phasers at which a captain changes frequency
AI_WEAVE_CADENCE = 2.0           # [R] cycles a weave leg is held before the helm swings to the other side
AI_INCOMING_CONE = 10.0          # [R] degrees: a ship heading at us within this is "incoming"
AI_FLEE_MARGIN = 1.2             # × a self-destruct's blast radius: inside it, run [R reflex, margin E]
AI_SIDESTEP_CYCLES = 3.0         # [E] how long a captain whose torpedo lane is blocked by a friend steps aside
# torpedo evasion [E]: the officers' predictor (crew/helm.py), flown as well as captain and crew can
AI_DODGE_BASE = 0.3              # chance a tactics turn reacts to a torpedo it would otherwise fly into, at no skill
AI_DODGE_SKILL = 0.7             # added at full skill (captain and crew competence averaged)
# signature styles [E] (doctrine `styles`, Personality.style)
AI_STYLE_REACH = 6.0             # × own phaser range: a charge or raid starts inside this
AI_STYLE_BREAK_CYCLES = 10.0     # longest a ship spends breaking away before it comes again
AI_STYLE_COOLDOWN = 6.0          # cycles between one run and the next
AI_FEINT_CYCLES = 6.0            # how long a feigned retreat runs before the ship turns on its pursuer
AI_FEINT_TURN_CYCLES = 5.0       # how long it has to land its spread once it has turned
# fighting to the ship's strengths [E]
AI_SHIELD_HOLD = 3.0             # [E] cycles a fresh shield, once turned toward the enemy, is held there
AI_SPRINT_RANGE = 20000.0        # [E] inside this, a ship held off at torpedo range runs her down flat out
AI_SPRINT_JINK = 8.0             # [E] degrees each side of the bearing while sprinting: enough to spoil a lead
AI_HEADLONG_PICK = 25.0          # [E] × target score for the ship a captain whose blood is up wants
AI_OPENING_SHIELD = 40.0         # [E] % our shield toward a patient cloaked captain must fall below to tempt her out
AI_OPENING_HULL = 0.6            # [E] ... or our hull, as her scans or her hits show it
AI_STRIKE_CLOSE = 1.6            # [E] × her phaser range: this close in she strikes, opening or not
AI_HEADLONG_CLOSE = 0.7          # × our phaser range: inside it a headlong captain presses in as any would
AI_PRIZE_RANGE = (0.25, 4.0)     # [E] limits on how much a greedy raider favours a ship for being smaller than hers
AI_GREED_BREAK = 0.5             # [E] hull fraction below which a greedy raider breaks off: no prize is worth dying for
AI_AID_REACH = 1.5               # [E] × her phaser reach: a friend this close to her is one she can hurt
AI_AID_HURT = 0.3                # [E] hull lost before a friend is in trouble
AI_AID_PULL = 4.0                # [E] × the navy's `aid` × the friend's hull lost: the pull toward (or away from) her
AI_AID_FLOOR = 0.2               # [E] the least a mercenary will think of a ship beating up a friend
AI_LURED_ANGER = 0.75           # [E] anger × the navy's rage at which a hot-blooded captain forgets the face-off
AI_STANDOFF_MARGIN = 2.0         # [E] × her phaser range: where a Starfleet torpedo ship holds an armed enemy
AI_HOLD_OFF_MARGIN = 1.6         # [E] × her phaser range: where a Starfleet ship with an empty magazine waits
AI_FINISHERS = 2                 # [E] Starfleet ships that go in close to finish one weakened enemy; the rest cover
AI_FINISH_PICK = 3.0             # [E] × target score for a weakened enemy, to a Starfleet ship with nothing to stand off with
AI_FIRE_CLOSE = 1.5              # [E] × her phaser range: inside it a captain spends the torpedoes kept in reserve
AI_FIRE_PILE = 50.0              # [E] torpedo pressure on her above which a captain with a fire habit waits
AI_FIRE_ANGER_SHARE = 0.5       # [E] share of the navy's fury that anger short of blood-up can bring out
AI_FIRE_HEAT_QUICKEN = 0.6       # [E] at full heat the salvos come this much sooner (never at every reload)
AI_FIRE_ANGRY_OPEN = 0.9         # [E] share of the envelope an angry or desperate captain fires from, whatever the habit
AI_KITE_MARGIN = 1.3             # × an enemy's phaser range: a torpedo boat keeps at least this far out
AI_SHIELD_BACK_OFF = 35.0        # % effective on the shield facing the enemy: below it, turn a fresh one toward it
# [E] an ally told (through the flagship's own orders) to disable a ship, not destroy her: Federation captains always
# obey; others when loyal and disciplined enough, on average, to put the flagship's wishes before a kill
ALLY_OBEY = 0.6
ALLY_DISABLE_TORPEDO_HULL = 0.5   # as our own officers: below half her hull, torpedoes would tear her apart
AI_CLOSE_HYSTERESIS = 1.15       # closing needs odds this much better than standing off, and the reverse
AI_TORP_HIT = 0.45               # rough chance a torpedo connects; homing ones more often
AI_TORP_HIT_HOMING = 0.7
AI_BATTERY_CRAWL = 0.25
# fighting as a force [E]
AI_DOCK_DAMAGE = 0.45            # damage ratio (or hull lost) at which a ship goes to a friendly base to repair
AI_UNDOCK_HULL = 0.9             # hull fraction a docked ship waits for before rejoining
AI_UNDOCK_SYSTEMS = 30           # % damage left on any weapon, drive or shield before it rejoins
AI_HOME_RANGE = 12000.0          # a ship with a friendly base fights within this of it, under its guns
AI_LULL_RANGE = 25000.0          # no enemy this close: a lull, time to dock and repair
AI_STALL_CYCLES = 100.0          # cycles with no damage done or taken by anyone on our side: the fight has stalled
AI_PRESS_EDGE = 0.8              # our strength / theirs at or above which a stalled side presses the attack
AI_FLANK_ANGLE = 40.0            # degrees off the direct bearing for the second ship on a target
AI_HURT_BONUS = 1.0              # target score × (1 + this × structure lost), from scans
AI_BASE_SCREENED = 0.5           # × score of a base while its mobile defenders are close by
AI_SCREEN_RANGE = 10000.0
STRENGTH_DIVISOR = 1000.0


def strength(banks: int, bank_range: float, tubes: int) -> float:
    return 1.0 + banks * bank_range / STRENGTH_DIVISOR + tubes * 6.0


@dataclass
class AICaptain(GasTactics):
    ship_id: int
    side: int
    personality: Personality
    rng: Rng
    period: int = 2
    phase: int = 0
    trace: Trace = field(default_factory=Trace)

    target: int | None = None
    retreating: bool = False
    overheat_latch: bool = False
    weave_side: float = 1.0
    last_tactics: int = -999
    last_strategy: int = -999
    last_helm: tuple[float, float] | None = None
    autoload_set_for: int | None = None
    last_shield_reinforce: int | None = None
    last_stand: bool = False
    order_seen: int = -1
    order_done: bool = False   # the current movement order has been carried out (tow delivered, party beamed)
    smart: bool = True         # [E] fight to the ship's strengths; False keeps Begin's weapon-dominance rule alone
    cloaked_at: int | None = None   # [E] tick she last cloaked (her patience runs from it)
    sprints: bool = True       # [E] a hot-blooded navy runs down a ship that holds her off (not the player's officers)
    docking: bool = False      # [E] on the way to (or docked at) a friendly base for repairs
    last_salvo: int = -10 ** 9      # tick of our last torpedo salvo [E]
    holding_off: bool = False  # [E] magazine dry, her weapons up: keeping out of her reach until she's weakened
    pressing: bool = False     # [E] the fight stalled and we are the stronger side: close and finish it
    withdrawing: bool = False  # [E] the fight stalled and we are the weaker side: leave the field
    stall_mark: float = -1.0
    stall_since: int = 0
    wishes: tuple[frozenset[int], dict[int, str]] = (frozenset(), {})   # the flagship's: spared, and disabling
    weave_leg: int = -10 ** 9  # tick the current weave leg began [R: brain+1Ch steering cadence]
    weave_offset: float = 0.0  # degrees off the base bearing for this leg
    lane_blocked: int = -10 ** 9   # tick a friend last blocked our torpedo lane [R: word_38684]
    dodges: int = 0            # torpedo evasions flown (for traces and tests)
    style_phase: str = ""      # [E] where a signature tactic is: "" idle, "run_in", "break", "feint", "turn"
    style_since: int = 0       # tick the phase began
    style_mark: int = 0        # shots fired (phaser shots + torpedoes) when the phase began
    style_ready: int = 0       # tick the next run may start
    slipped: int | None = None # tick we cloaked to slip a hive ship's tractor beam [E]
    fresh_shield: int | None = None   # [E] the shield we turned toward the enemy, held until `fresh_until`
    fresh_until: int = 0
    gas: GasState = field(default_factory=GasState)   # [E] hunting in, hiding in and waiting in nebula gas

    def obeys_flagship(self, ship: Ship) -> bool:
        """Will this captain hold back from a kill because the flagship wants the ship disabled? [E]"""
        if ship.cls.faction == "federation":
            return True
        p = self.personality
        return (p.loyalty + p.discipline) / 2.0 >= ALLY_OBEY

    def _flagship_wishes(self, obs: Observation, ship: Ship) -> tuple[frozenset[int], dict[int, str]]:
        """What the other ships of our side, the player's above all, want done with enemy ships: those to spare
        (disabled already) and those being disabled, with the system. Empty for a captain who won't listen."""
        if not self.obeys_flagship(ship):
            return frozenset(), {}
        spare: set[int] = set()
        disable: dict[int, str] = {}
        for s in obs.own_ships():
            if s.id == ship.id:
                continue
            spare |= s.spared
            for o in s.objectives:
                if o.goal == "capture":
                    spare |= set(o.targets)   # [E] she's being boarded: hold fire (allies destroyed 28 of 65 first)
                elif o.goal == "disable":
                    for t in o.targets:
                        disable.setdefault(t, o.group)
        return frozenset(spare - set(disable)), disable

    # ------------------------------------------------------------ entry

    def think(self, obs: Observation) -> Iterable[Command]:
        ship = obs.own(self.ship_id)
        if ship is None or not ship.alive or ship.crew <= 0:
            return []
        out: list[Command] = []
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - self.last_strategy >= tpc:
            self.last_strategy = obs.tick
            out.extend(self._strategy(obs, ship))
        if obs.tick - self.last_tactics >= self.personality.reaction_ticks:
            self.last_tactics = obs.tick
            out.extend(self._tactics(obs, ship))
        return out

    def seat(self, world: object) -> None:
        """Taking command: the ship's mood takes this captain's temperament [E] (called by World.add_controller)."""
        from ..sim.systems.disposition import seat

        ship = getattr(world, "ships", {}).get(self.ship_id)
        if ship is not None:
            seat(ship, self.personality)

    def _cmd(self, cls: type[Command], ship: Ship, **kw: object) -> Command:
        return cls(ship_id=ship.id, issuer=Authority.AI_CAPTAIN, source=f"Captain {ship.captain}".strip(), **kw)  # type: ignore[arg-type]

    def _log(self, obs: Observation, text: str) -> None:
        self.trace.add(obs.tick, text)

    def helm_aggression(self, obs: Observation, ship: Ship) -> float:
        """How boldly the helm flies: how little it weaves and how fast it closes. Officers temper it [E].

        An enraged captain flies harder at us, a shaken one more warily [E]."""
        m = ship.mood
        return max(0.0, min(1.0, self.personality.aggression + 0.25 * m.anger - 0.25 * m.fear))

    # ------------------------------------------------------------ strategy: morale and target

    def damage_ratio(self, ship: Ship) -> float:
        """[R] 1 − current fighting strength / design strength (crew counts ×4)."""
        cls = ship.cls
        op_banks = sum(1 for b in ship.banks if b.intact)
        op_tubes = sum(1 for t in ship.tubes if t.intact)
        now = 1.0 + op_banks * cls.banks_range / STRENGTH_DIVISOR + op_tubes * 6.0 + ship.crew / max(1, cls.crew) * 4.0
        mx = 1.0 + cls.banks * cls.banks_range / STRENGTH_DIVISOR + cls.tubes * 6.0 + 4.0
        hull = 1.0 - max(0.0, ship.structure) / max(1.0, ship.structure_max)
        return max(0.0, 1.0 - now / mx, hull * 0.9)  # [E] structural damage also counts

    def _strategy(self, obs: Observation, ship: Ship) -> list[Command]:
        out: list[Command] = []
        p = self.personality
        self.wishes = self._flagship_wishes(obs, ship)
        dmg = self.damage_ratio(ship)
        # [E] a shaken crew makes a captain quicker to break off, a keen one slower
        m = ship.mood
        threshold = (p.bravery * AI_RETREAT_DAMAGE * p.doctrine.retreat_threshold_scale
                     * (1.0 + obs.rules.morale_nerve * ship.morale_factor)
                     * (1.0 - 0.5 * m.fear) * (1.0 + 0.6 * m.anger))   # [E] what they've watched happen to their side
        if m.terms == "withdraw" and not self.withdrawing and not ship.cls.is_base:
            self.withdrawing = self.retreating = True                  # [E] they agreed to leave over a hail
            self._log(obs, "agreed to withdraw: leaving the field, weapons cold")
        hull = max(0.0, ship.structure) / max(1.0, ship.structure_max)
        if (not self.retreating and p.doctrine.greed > 0 and hull < AI_GREED_BREAK and not ship.cls.is_base
                and ship.can_move()):
            self.retreating = self.withdrawing = True     # [E] a raider won't die for a prize: she leaves the field
            self._log(obs, f"hull {hull:.2f}: no prize is worth this; breaking off")
        if not self.retreating and dmg > threshold and not m.headlong:   # [E] blood up: heedless of the damage
            self.retreating = True
            self._log(obs, f"morale broken: damage {dmg:.2f} > {threshold:.2f}; retreating")
        if self.retreating and not self.withdrawing and m.fear > 0.6 and not ship.cls.is_base:
            self.withdrawing = True     # [E] cowed by what they've watched: they leave the field rather than hover
            self._log(obs, f"cowed (fear {m.fear:.2f}): leaving the field")
        self._choose_cover(obs, ship)         # [E] beaten: the gas, if the navy likes it, rather than off the field
        st = obs.ally_order(ship.id)
        if st is not None and st.movement == "run":
            self.retreating = True  # told to run: never rejoins until the order is cancelled
        elif self.retreating and dmg < p.bravery * AI_RETREAT_RECOVER and not self.withdrawing:
            self.retreating = False
            self._log(obs, "recovered nerve; re-engaging")
        if self.smart:
            self._plan_repairs(obs, ship, dmg, st, out)
            self._check_stall(obs, ship)
            if self.retreating and not self.withdrawing and not ship.cls.is_base and all(
                    c.cls is not None and c.cls.is_base for c in obs.hostile_contacts() if c.visible):
                self.withdrawing = True   # beaten, and only a base left to fight: it won't follow, so leave for good
                self._log(obs, "only a base left against us: leaving the field")

        # last stand: fanatics (and crippled ships of a self-destruct doctrine) blow themselves up
        if (not self.last_stand and ship.self_destruct < 0 and dmg > 0.8
                and (p.fanaticism > AI_FANATIC_RAM or (not ship.can_move() and
                     self.rng.unit() < 0.02 * p.doctrine.self_destruct))):
            self.last_stand = True
            self._log(obs, "last stand: self-destruct and ram")
            out.append(self._cmd(SelfDestruct, ship, cycles=6.0))

        # surrender when beaten and unable to run; [E] or cowed by what they've seen, and still trusting us
        if (self.retreating and (not ship.can_move() or m.fear > 0.6) and dmg > 0.7 and not self.last_stand
                and self.rng.unit() < 0.05 * p.doctrine.surrender_willingness * (1.0 - p.bravery * 0.5)
                * (1.0 - 0.5 * ship.morale_factor) * (1.0 + 3.0 * m.fear) * (1.0 - m.distrust)):
            self._log(obs, "striking colours")
            out.append(self._cmd(Surrender, ship))
            return out

        # target choice
        forced = st.target if st is not None else None
        if st is not None and st.movement == "defend" and st.move_target is not None:
            ward = obs.own(st.move_target)
            if ward is not None:
                near = [c for c in obs.hostile_contacts() if c.visible]
                if near:
                    forced = min(near, key=lambda c: c.distance_to(ward.x, ward.y)).id
        best, best_score = None, 0.0
        probed, focused = self._scoring_sets(obs, ship)
        for c in obs.hostile_contacts():
            if c.side is not None and c.side == self.side:
                continue
            s = self._score(obs, ship, c, probed, focused)
            if forced is not None and c.id == forced:
                s *= 100.0
            if s > best_score:
                best, best_score = c, s
        new_target = best.id if best is not None else None
        if st is None or st.movement is None:
            self._choose_lurk(obs, ship, best)   # [E] a patient navy may wait for her in a cloud's fringe
        if new_target != self.target:
            self._log(obs, f"target -> {best.label if best else 'none'} (score {best_score:.1f})")
            self.target = new_target
        wanted = self.wishes[1].get(self.target) if self.target is not None else None
        wanted = wanted or self._relay_aim(obs, best)
        if self.target is not None and (ship.target != self.target or
                                        (wanted is not None and ship.target_subsystem != wanted)):
            sub = wanted or self._subsystem_choice(obs, ship, best)
            out.append(self._cmd(SelectTarget, ship, target=self.target, subsystem=sub))
        # proximity tuned to the target's agility [R]: min(max warp × 50, design max)
        if best is not None and best.cls is not None and ship.tubes and self.autoload_set_for != best.id:
            spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo)
            if spec is not None:
                prox = max(obs.rules.prox_floor, min(best.cls.max_warp * 50.0, spec.max_prox))
                out.append(self._cmd(ConfigureAutoload, ship, weapon="tube", prox=prox))
                self.autoload_set_for = best.id
        return out

    # ------------------------------------------------------------ fighting as a force [E]

    def repair_base(self, obs: Observation, ship: Ship) -> Ship | None:
        """The nearest friendly base with room to take this ship aboard."""
        bases = [b for b in obs.own_ships() if b.cls.is_base and b.cls.mass_capacity >= ship.cls.mass and b.id != ship.id]
        if not bases or ship.cls.is_base:
            return None
        return min(bases, key=lambda b: math.hypot(b.x - ship.x, b.y - ship.y))

    def dock_threshold(self, obs: Observation, ship: Ship) -> float:
        """Damage at which a ship breaks off to dock."""
        return AI_DOCK_DAMAGE

    def ready_to_rejoin(self, ship: Ship) -> bool:
        hull = ship.structure / max(1.0, ship.structure_max)
        vital = [*ship.banks, *ship.tubes, *ship.drives, *ship.shields, *ship.reactors]
        return hull >= AI_UNDOCK_HULL and all(x.damage < AI_UNDOCK_SYSTEMS for x in vital) and ship.crew > 0

    def _plan_repairs(self, obs: Observation, ship: Ship, dmg: float, st: AllyStanding | None,
                      out: list[Command]) -> None:
        """A badly hurt ship with a friendly base on the field goes and docks, and rejoins once she is fit."""
        ordered = st is not None and st.movement is not None
        base = self.repair_base(obs, ship)
        hull = ship.structure / max(1.0, ship.structure_max)
        if base is None or ordered or self.last_stand:
            if self.docking and ship.docked_to is None:
                self.docking = False
            return
        quiet = not any(c.visible and c.distance_to(ship.x, ship.y) < AI_LULL_RANGE for c in obs.hostile_contacts())
        if not self.docking and (dmg > self.dock_threshold(obs, ship) or hull < 1.0 - self.dock_threshold(obs, ship)):
            self.docking = True
            self.retreating = False
            self._log(obs, f"damage {dmg:.2f}, hull {hull:.0%}: going to {base.name} for repairs")
        elif not self.docking and quiet and ship.docked_to is None and not self.ready_to_rejoin(ship):
            self.docking = True       # a lull between attacks: use it to put her right at the base
            self._log(obs, f"lull in the fighting, hull {hull:.0%}: docking at {base.name} to repair")
        if self.docking and not self.withdrawing:
            self.retreating = False
        if self.docking and ship.docked_to is not None and self.ready_to_rejoin(ship):
            self.docking = False
            self.last_helm = None
            self._log(obs, "repaired: undocking to rejoin the fight")
            out.append(self._cmd(Dock, ship, host=None))

    def _stay_home(self, obs: Observation, ship: Ship, c: ContactView | None) -> Command | None:
        """With a friendly base on the field, fight near it [E]: don't chase an enemy far from its guns, and
        come back to it when there's nobody to fight. Returns the helm order, or None to fight as usual."""
        base = self.repair_base(obs, ship)
        if base is None:
            return None
        d_home = math.hypot(base.x - ship.x, base.y - ship.y)
        brg_home = bearing(base.x - ship.x, base.y - ship.y)
        if c is None:
            if d_home > AI_HOME_RANGE * 0.4:
                return self._helm(obs, ship, brg_home, min(self.combat_speed(ship, obs), max(1.0, d_home / 1500.0)))
            return self._helm(obs, ship, ship.course, 0.0)
        if d_home > AI_HOME_RANGE and c.distance_to(base.x, base.y) > AI_HOME_RANGE:
            return self._weave(obs, ship, brg_home, c.distance_to(ship.x, ship.y))
        return None

    def _go_dock(self, obs: Observation, ship: Ship) -> list[Command]:
        base = self.repair_base(obs, ship)
        if base is None:
            self.docking = False
            return []
        if ship.docked_to is not None:
            return []
        d = math.hypot(base.x - ship.x, base.y - ship.y)
        if d <= obs.rules.dock_range * 0.9:
            return [c for c in (self._helm(obs, ship, ship.course, 0.0), self._cmd(Dock, ship, host=base.id)) if c is not None]
        warp = self.combat_speed(ship, obs) if d > obs.rules.dock_range * 4 else max(1.0, min(3.0, d / 400.0))
        return [c for c in (self._helm(obs, ship, bearing(base.x - ship.x, base.y - ship.y), warp),) if c is not None]

    def _check_stall(self, obs: Observation, ship: Ship) -> None:
        """Nobody on our side has dealt or taken damage for a long while: press if we're stronger, else leave."""
        mark = sum(s.stats.damage_dealt + s.stats.damage_taken for s in obs.own_ships(alive_only=False))
        if mark != self.stall_mark:
            self.stall_mark = mark
            self.stall_since = obs.tick
            return
        if self.pressing or self.withdrawing or self.gas.lurk is not None:
            return                    # [E] lying in wait is not a stalled fight: his patience has its own limit
        if (obs.tick - self.stall_since) * obs.rules.dt < AI_STALL_CYCLES:
            return
        hostiles = [c for c in obs.hostile_contacts() if c.visible and c.cls is not None]
        if not hostiles:
            return
        ours = sum(strength(sum(1 for b in s.banks if b.intact), s.cls.banks_range, sum(1 for t in s.tubes if t.intact))
                   * max(0.1, s.structure / max(1.0, s.structure_max)) for s in obs.own_ships())
        theirs = sum(strength(cls.banks, cls.banks_range, cls.tubes) * (c.scan.structure_frac if c.scan is not None else 1.0)
                     for c in hostiles if (cls := c.cls) is not None)
        if ours >= theirs * AI_PRESS_EDGE:
            self.pressing = True
            self._log(obs, f"stalled {AI_STALL_CYCLES:.0f} cycles; stronger ({ours:.0f} vs {theirs:.0f}): pressing the attack")
        elif not ship.cls.is_base:
            self.withdrawing = self.retreating = True
            self._log(obs, f"stalled {AI_STALL_CYCLES:.0f} cycles; weaker ({ours:.0f} vs {theirs:.0f}): leaving the field")

    @staticmethod
    def _scoring_sets(obs: Observation, ship: Ship) -> tuple[set[int | None], set[int | None]]:
        """What `_score` needs about the whole side, gathered once per choice rather than once per contact
        (the scoring is otherwise quadratic in the number of ships)."""
        probed = {o.target for o in obs.ordnance() if o.friendly and o.kind == "probe"}
        focused = {o.target for o in obs.own_ships() if o.id != ship.id}
        return probed, focused

    def _score(self, obs: Observation, ship: Ship, c: ContactView, probed: set[int | None],
               focused: set[int | None]) -> float:
        """Begin's target score [R]: threat strength × distance band × modifiers. `probed` holds the contacts our
        probes are chasing, `focused` the targets of the side's other ships."""
        if c.cls is not None:
            sc = c.scan
            banks = sc.charged_banks if sc is not None else c.cls.banks
            tubes = sc.loaded_tubes if sc is not None else c.cls.tubes
            st = strength(banks, c.cls.banks_range, tubes)
        else:
            st = strength(4, 2000.0, 2)
        d = c.distance_to(ship.x, ship.y)
        band = int(d // AI_SCORE_BAND_WIDTH)
        mult = AI_DISTANCE_BANDS[band] if band < len(AI_DISTANCE_BANDS) else 1.0
        if d >= 20000:
            mult *= AI_FAR_BAND_MULT
        score = st * mult
        if d < ship.cls.banks_range:
            score *= 2.0
        if c.id == self.target:
            score *= AI_TARGET_STICKINESS
        if c.id in self.wishes[0]:
            return 0.0      # the flagship disabled her and wants her spared
        if c.id == ship.mood.nemesis:
            score *= 1.0 + 1.5 * ship.mood.anger     # [E] the ship they blame for their friends
            if ship.mood.headlong and c.visible:
                score *= AI_HEADLONG_PICK            # [E] blood up: nobody else exists
        if c.id in probed:
            score *= 0.5
        if not c.visible:
            score *= AI_STALE_CONTACT_MULT
        # doctrine: focus on the side's common target
        focus = self.personality.doctrine.focus_fire
        if c.id in focused:
            score *= 1.0 + 0.5 * focus
        if self.smart:
            # [E] finish what the scans show is hurt; leave a screened base for last
            if c.scan is not None:
                score *= 1.0 + AI_HURT_BONUS * (1.0 - c.scan.structure_frac)
            if self.personality.doctrine.standoff > 0 and ship.torps_remaining <= 0:
                from ..crew.objectives import weakened
                if weakened(c, obs):
                    score *= AI_FINISH_PICK      # [E] nothing left to stand off with: go where the finish is
            aid = self.personality.doctrine.aid
            if aid != 0.0:
                score *= self._aid_weight(obs, ship, c, aid)
            greed = self.personality.doctrine.greed
            if greed > 0 and c.cls is not None and not c.cls.is_base:
                # [E] a raider's eye: the smaller and more hurt the ship, the better the prize
                lo, hi = AI_PRIZE_RANGE
                prize = max(lo, min(hi, ship.cls.mass / max(1.0, c.cls.mass)))
                hurt = 1.0 - (c.scan.structure_frac if c.scan is not None else 1.0)
                score *= prize ** greed * (1.0 + greed * hurt)
            if c.cls is not None and c.cls.is_base and any(
                    o.id != c.id and o.visible and o.cls is not None and not o.cls.is_base
                    and o.distance_to(c.x, c.y) < AI_SCREEN_RANGE for o in obs.hostile_contacts()):
                score *= AI_BASE_SCREENED
        return score

    @staticmethod
    def _aid_weight(obs: Observation, ship: Ship, c: ContactView, aid: float) -> float:
        """[E] A friend hurt and under her guns: a loyal navy turns to that ship's aid (Starfleet leaves no one behind,
        Klingons fight as a pack), a mercenary one sheers away from her and lets the friend take it (Orions).
        The worse the friend is hurt, the stronger the pull either way."""
        reach = (c.cls.banks_range if c.cls is not None else 2200.0) * AI_AID_REACH
        worst = 0.0
        for o in obs.own_ships():
            if o.id == ship.id or not o.alive or o.structure_max <= 0:
                continue
            hurt = 1.0 - o.structure / o.structure_max
            if hurt >= AI_AID_HURT and math.hypot(o.x - c.x, o.y - c.y) < reach:
                worst = max(worst, hurt)
        if worst <= 0.0:
            return 1.0
        return max(AI_AID_FLOOR, 1.0 + aid * AI_AID_PULL * worst)

    def _relay_aim(self, obs: Observation, c: ContactView | None) -> str | None:
        """[E] A competent captain held in a hive ship's tractor beam aims at the emitter; one who knows where her
        vinculum relay runs aims at it while she is awake: it puts her whole crew to sleep."""
        if c is None or self.personality.competence < DANGER_CLOSE_COMPETENCE or not obs.is_hive(c.id):
            return None
        if obs.held_by(self.ship_id) == c.id:
            return "tractor"               # first cut the beam that holds us: fire down it gets through her shields
        return "relay" if obs.weak_point(c.id) is not None and obs.dormant(c.id) <= 0 else None

    def _subsystem_choice(self, obs: Observation, ship: Ship, c: ContactView | None) -> str | None:
        """Competent captains of disabling doctrines aim at weapons or engines [E]."""
        p = self.personality
        if c is None or not p.doctrine.prefers_disabling:
            return None
        if p.competence < 0.55 or self.rng.unit() > p.creativity + 0.2:
            return None
        return "weapons" if self.rng.unit() < 0.6 else "propulsion"

    # ------------------------------------------------------------ tactics

    def _tactics(self, obs: Observation, ship: Ship) -> list[Command]:
        out: list[Command] = []
        self.wishes = self._flagship_wishes(obs, ship)   # fresh each turn: a ship spared a moment ago is not fired on
        c = obs.contact(self.target) if self.target is not None else None
        st = obs.ally_order(ship.id)
        if st is not None and st.issued != self.order_seen:
            self.order_seen = st.issued
            self.order_done = False
            self.last_helm = None
        hold_fire = (st is not None and st.hold_fire) or ship.hold_fire   # [E] or they agreed to stand down
        quiet, hidden = self._quiet(obs, ship, c)   # [E] hidden in the gas: silent, and no shot that gives us away
        out.extend(quiet)
        hold_fire = hold_fire or hidden
        # Begin's reflexes [R]: run from a blast, snap phasers at whoever charges us, set our probes off
        flee = self._flee_blast(obs, ship)
        if flee is not None:
            out.append(flee)
        if not hold_fire:
            out.extend(self._snap_phasers(obs, ship, c))
            out.extend(self._remote_detonate(obs, ship))
        # a running ship still uses its weapons while an enemy is in range (manual p. 23)
        if c is not None and not hold_fire:
            if not lost_in_gas(obs, c):       # [E] no aimed shot at a fix gone stale in the gas: only a blind one
                out.extend(self._weapons(obs, ship, c, st))
            out.extend(self._blind_fire(obs, ship, c))
        out.extend(self._gas_probes(obs, ship, c))
        out.extend(self._shields(obs, ship, c))
        out.extend(self._cloak(obs, ship, c))
        out.extend(self._remodulate(obs, ship, c))
        handled = False
        if st is not None:
            handled = self._standing_orders(obs, ship, c, st, out)
        if not handled and self.docking:
            out.extend(self._go_dock(obs, ship))
            handled = True
        if flee is not None:
            handled = True
        if not handled:
            helm = self._maneuver(obs, ship, c, st)
            dodge = None if self._headlong(ship, c) else self._dodge(obs, ship, c, st)
            if dodge is not None:
                helm = dodge
            if helm is not None:
                out.append(helm)
        return out

    def _remodulate(self, obs: Observation, ship: Ship, c: ContactView | None) -> list[Command]:
        """[E] Against the Borg: once they have our phaser frequency, change it."""
        if c is None or not ship.banks or ship.remodulating > 0 or not obs.is_hive(c.id) or obs.is_hive(ship.id):
            return []
        if obs.adaptation(c.id, ship.id).get("phaser", 0.0) < AI_REMODULATE_AT:
            return []
        return [self._cmd(Remodulate, ship)]

    # ------------------------------------------------------------ reflexes [R]

    def _incoming(self, obs: Observation, ship: Ship) -> tuple[ContactView | None, float]:
        """[R] The nearest visible enemy heading straight at us (within 10°), and its distance."""
        best, best_d = None, float("inf")
        for h in obs.hostile_contacts():
            if not h.visible or (h.cls is not None and h.cls.is_base) or h.warp <= 0.5:
                continue
            if ang_dist(h.course, bearing(ship.x - h.x, ship.y - h.y)) > AI_INCOMING_CONE:
                continue
            d = h.distance_to(ship.x, ship.y)
            if d < best_d:
                best, best_d = h, d
        return best, best_d

    def _flee_blast(self, obs: Observation, ship: Ship) -> Command | None:
        """[R] A ship counting down to self-destruct with us inside its blast: run directly away at full speed."""
        if not ship.can_move() or ship.docked_to is not None or ship.cls.is_base or self.last_stand:
            return None
        worst = None
        for sid, x, y, _left, radius in obs.countdowns():
            if sid == ship.id:
                continue
            d = math.hypot(ship.x - x, ship.y - y)
            if d < radius * AI_FLEE_MARGIN and (worst is None or d < worst[0]):
                worst = (d, x, y)
        if worst is None:
            return None
        _, x, y = worst
        self._log(obs, "self-destruct countdown nearby: running from the blast")
        return self._helm(obs, ship, bearing(ship.x - x, ship.y - y), ship.max_attainable_warp)

    def _snap_phasers(self, obs: Observation, ship: Ship, target: ContactView | None) -> list[Command]:
        """[R] A ship boring in on us inside phaser range gets exactly enough banks to break its facing shield,
        even when it is not the ship we are fighting (the target is handled by the normal fire discipline)."""
        if not ship.banks:
            return []
        h, d = self._incoming(obs, ship)
        if h is None or (target is not None and h.id == target.id) or d >= ship.cls.banks_range:
            return []
        if h.id in self.wishes[0]:
            return []
        charged = [i for i, b in enumerate(ship.banks) if bank_ready(ship, b) and b.role.value != "defense"
                   and bank_bears_point(ship, b, h.x, h.y)]
        if not charged:
            return []
        brg = bearing(h.x - ship.x, h.y - ship.y)
        if self._friendly_blocks(obs, ship, brg, ship.cls.banks_range, AI_FF_TOLERANCE):
            return []
        n = self._snap_count(obs, ship, h, charged, 1, any_captain=True)
        self._log(obs, f"snap phasers x{n} at {h.label} closing ({d:,.0f})")
        return [self._cmd(FirePhasers, ship, banks=tuple(charged[:n]), target=h.id, spread=AI_PHASER_SPREAD)]

    def _remote_detonate(self, obs: Observation, ship: Ship) -> list[Command]:
        """[R] One of our probes chasing a ship that now outruns it: set it off while she is inside its blast
        and we are not."""
        out: list[Command] = []
        for o in obs.ordnance():
            if not o.friendly or o.kind != "probe" or o.owner != ship.id or o.target is None or not o.code:
                continue
            c = obs.contact(o.target)
            if c is None:
                continue
            radius = o.yield_ * obs.rules.splash_mult * obs.rules.splash_radius_per_damage
            d = c.distance_to(o.x, o.y)
            outrun = math.hypot(c.vx, c.vy) >= o.speed or o.fuse < 1.0
            if d < radius * 0.8 and outrun and math.hypot(ship.x - o.x, ship.y - o.y) > radius:
                self._log(obs, f"probe {o.code}: target outrunning it, detonating ({d:,.0f})")
                out.append(self._cmd(ControlProbe, ship, code=o.code, detonate=True))
        return out

    def dodge_skill(self, ship: Ship) -> float:
        """How reliably this captain and crew react to a torpedo they are about to fly into [E]."""
        p = self.personality
        skill = (p.competence + p.crew_competence) / 2.0
        crew = max(0.0, min(1.0, ship.crew / max(1, ship.cls.crew)))
        return max(0.0, min(1.0, (AI_DODGE_BASE + AI_DODGE_SKILL * skill) * (0.5 + 0.5 * crew)))

    def _dodge(self, obs: Observation, ship: Ship, c: ContactView | None, st: AllyStanding | None) -> Command | None:
        """[E] Fly out of the path of incoming torpedoes, as the player's officers do, keeping the range we had."""
        if (ship.cls.is_base or not ship.can_move() or ship.docked_to is not None or self.last_stand
                or (st is not None and st.movement in ("stop", "dock", "tow", "tractor", "board"))):
            return None
        threats = incoming(obs, ship)
        if not threats or not threatened(obs, ship, threats):
            return None
        if self.rng.unit() >= self.dodge_skill(ship):
            return None
        want = c.distance_to(ship.x, ship.y) if c is not None else None
        plan = plan_helm(obs, ship, c, want, self.combat_speed(ship, obs))
        if plan is None or plan.reason != "evade":
            return None
        self.dodges += 1
        self._log(obs, f"evading {plan.threats} torpedo{'es' if plan.threats != 1 else ''}: {plan.course:.0f} warp {plan.warp:.0f}")
        return self._helm(obs, ship, plan.course, plan.warp)

    def _friendly_blocks(self, obs: Observation, ship: Ship, brg: float, rng_: float, tol: float) -> bool:
        for s in obs.own_ships():
            if s.id == ship.id:
                continue
            d = math.hypot(s.x - ship.x, s.y - ship.y)
            if d < rng_ and ang_dist(bearing(s.x - ship.x, s.y - ship.y), brg) < tol:
                return True
        return False

    def _weapons(self, obs: Observation, ship: Ship, c: ContactView, st: AllyStanding | None = None) -> list[Command]:
        p = self.personality
        out: list[Command] = []
        if c.id in self.wishes[0]:
            return out          # spared on the flagship's word
        aim = self.wishes[1].get(c.id)     # the flagship is disabling her: just that system, and gently
        d = c.distance_to(ship.x, ship.y)
        brg = bearing(c.x - ship.x, c.y - ship.y)

        # phasers [R]: aggressive captains wait for an alpha strike, timid ones fire half now
        if ship.banks and d < ship.cls.banks_range:
            charged = [i for i, b in enumerate(ship.banks) if bank_ready(ship, b) and b.role.value != "defense"
                       and bank_bears_point(ship, b, c.x, c.y)]
            op = [i for i, b in enumerate(ship.banks) if b.intact and b.enabled and b.role.value != "defense"
                  and bank_bears_point(ship, b, c.x, c.y)]
            if charged and not self._friendly_blocks(obs, ship, brg, ship.cls.banks_range, AI_FF_TOLERANCE):
                n = 0
                if self.rng.unit() + AI_AGGR_FIRE_BIAS <= p.aggression:
                    if len(charged) == len(op):
                        n = len(charged)
                else:
                    n = (len(charged) + 1) // 2
                # snap fire: exactly enough to break a scanned shield (competent captains) [R]
                n = self._snap_count(obs, ship, c, charged, n)
                if n > 0:
                    spread = AI_PHASER_SPREAD if p.competence > 0.35 else 30.0
                    out.append(self._cmd(FirePhasers, ship, banks=tuple(charged[:n]), target=c.id, spread=spread,
                                         subsystem=aim))
                    self._log(obs, f"phasers x{n} at {c.label} ({d:,.0f})")

        # torpedoes [R]: inside the envelope, volley sized by torpedo pressure
        loaded = [i for i, t in enumerate(ship.tubes) if t.loaded is not None]
        if self.style_phase == "feint":
            loaded = []                         # [E] holding the spread for when she turns on her pursuer
        if aim is not None and c.scan is not None and c.scan.structure_frac <= ALLY_DISABLE_TORPEDO_HULL:
            loaded = []
        if loaded:
            spec = obs.content.torpedoes[ship.tubes[loaded[0]].loaded.ordnance]  # type: ignore[union-attr]
            lo, hi = torpedo_envelope(ship, c.x, c.y, c.vx, c.vy, spec.velocity, spec.arm_time,
                                      spec.max_time_fuse, obs.rules.units_per_warp)
            if lo <= d <= hi * self._opens_at(ship, c):
                pressure = obs.torpedo_pressure(c.id)
                op_tubes = sum(1 for t in ship.tubes if t.intact)
                tmax = c.cls.max_warp if c.cls is not None else 6.0
                if self.rng.unit() < 0.1:
                    volley = 0
                elif op_tubes == 1 or spec.homing:
                    volley = 1
                elif tmax < 2.0 or pressure < 30 or pressure > 80:
                    volley = op_tubes
                elif pressure > 60:
                    volley = 0 if self.rng.unit() < 0.35 else 1
                else:
                    volley = op_tubes // 2
                tol = (12.0 + (AI_JINK_LEAD_OFFSET if pressure > 80 else 0.0)) / 2.0
                habit = self._habit()
                if habit is not None and not obs.is_hive(c.id):    # a hive ship asleep is everything at once
                    volley = self._measured(obs, ship, c, d, op_tubes, volley, habit, len(loaded))
                volley = min(volley, len(loaded))  # fire what is loaded rather than wait for a full volley
                blocked = volley > 0 and self._friendly_blocks(obs, ship, brg, hi, tol)
                if blocked:
                    self.lane_blocked = obs.tick        # [R] step aside next time the helm is set
                if volley > 0 and not blocked:
                    fan = AI_JINK_LEAD_OFFSET if (pressure > 80 and not spec.homing and volley > 1) else 0.0
                    out.append(self._cmd(FireTorpedoes, ship, tubes=tuple(loaded[:volley]), target=c.id, fan=fan,
                                         subsystem=aim))
                    self.last_salvo = obs.tick
                    self._log(obs, f"torpedoes x{volley} at {c.label} ({d:,.0f}, pressure {pressure:.0f})")

        # probes [R]: launch when the target is slow or has no charged banks; doctrine scales use
        loaded_p = [i for i, lch in enumerate(ship.launchers) if lch.loaded is not None and aim is None]
        if loaded_p:
            pspec = obs.content.probes[ship.launchers[loaded_p[0]].loaded.ordnance]  # type: ignore[union-attr]
            reach = pspec.velocity * obs.rules.units_per_warp * pspec.max_time_fuse * 0.7
            chasing = sum(1 for o in obs.ordnance() if o.friendly and o.kind == "probe" and o.target == c.id)
            slow = c.cls is not None and c.cls.max_warp < pspec.velocity
            sc = c.scan
            no_banks = sc is not None and sc.charged_banks == 0
            # [E] danger close: a probe shot down near us bursts on us. A competent captain launches only
            # when the target's beams can't reach the probe inside its own blast of our hull.
            blast = pspec.damage * obs.rules.splash_mult * obs.rules.splash_radius_per_damage
            close = d < blast + (c.cls.banks_range if c.cls is not None else 0.0)
            careful = p.competence >= DANGER_CLOSE_COMPETENCE
            want = (d < reach and chasing <= p.aggression * 6 and not (close and careful) and
                    (no_banks or (slow and self.rng.unit() < p.doctrine.probe_use * (0.5 + p.creativity) * 0.25)))
            if st is not None and st.weapon == "probe":
                # ordered to probe: release only with a good chance of a hit (manual p. 24)
                want = chasing == 0 and (d < reach * 0.4 or (slow and d < reach * 0.7))
            if want and pspec.damage > 0:
                out.append(self._cmd(LaunchProbe, ship, launchers=(loaded_p[0],), target=c.id))
                self._log(obs, f"probe at {c.label}")
        return out

    def _habit(self) -> FireHabit | None:
        """[E] The torpedo fire discipline this captain keeps: their navy's."""
        return self.personality.doctrine.fire

    @staticmethod
    def _heat(ship: Ship, habit: FireHabit) -> float:
        """[E] How far temper has thrown the fire discipline away, × the navy's fury: all of it once their blood is up
        (headlong at the ship they blame), and up to half of it as anger rises past the middle. (Anger alone ran to 0.9
        across a whole Klingon line inside 40 seconds of Fleet Action; at full fury that was the hailstorm again.)"""
        if ship.mood.headlong:
            return habit.fury
        return habit.fury * AI_FIRE_ANGER_SHARE * max(0.0, ship.mood.anger - 0.5) / 0.5

    @staticmethod
    def _desperate(ship: Ship, habit: FireHabit) -> bool:
        """[E] Hurt past the navy's breaking point: everything left goes, as fast as the tubes load."""
        return habit.desperate > 0 and ship.structure < ship.structure_max * habit.desperate

    def _opens_at(self, ship: Ship, c: ContactView) -> float:
        """[E] Share of the torpedo envelope inside which this captain fires. Begin's rule (0.6 to 0.9 by competence)
        for a navy with no habit; otherwise the navy's trigger (Orions early, Romulans late, Starfleet when a hit is
        likely), a little further for a sharper captain, and from far out once angry or desperate."""
        p = self.personality
        habit = self._habit()
        if habit is None:
            return 0.6 + 0.3 * p.competence
        reach = min(0.95, habit.open * (0.85 + 0.3 * p.competence))
        if self._desperate(ship, habit) or self._heat(ship, habit) >= 0.5:
            reach = max(reach, AI_FIRE_ANGRY_OPEN)
        return reach

    def _measured(self, obs: Observation, ship: Ship, c: ContactView, d: float, op_tubes: int, volley: int,
                  habit: FireHabit, loaded: int | None = None) -> int:
        """[E] The navy's fire discipline in place of Begin's volley rule (Reuben, 2026-12-16: "space battles aren't
        hailstorms of torpedoes"; ships carry a few dozen rounds, and each race fires by its nature). An ordinary
        salvo is the habit's share of the tubes, no sooner than its spacing, never while one of ours is still on its
        way to her, only once the whole salvo is loaded, and the last `reserve` of the magazine is kept for a moment that counts. A full salvo goes at once
        through a shield that is down toward us (if the navy fights that way), or at a weakened ship. Anger widens
        and quickens the salvos; a captain past their breaking point fires everything as fast as it loads. Begin's
        `volley` (0: a roll held this one back) still stands for an ordinary salvo."""
        from ..crew.objectives import facing_sector, open_shields, weakened
        p = self.personality
        if self._desperate(ship, habit):
            return op_tubes
        heat = self._heat(ship, habit)
        toward = facing_sector(c, ship.x, ship.y) in open_shields(c, obs.rules.shield_gap)
        moment = (toward and habit.opening * (0.5 + p.competence) >= 0.5) or weakened(c, obs)
        size = max(1, round(op_tubes * min(1.0, habit.volley + heat * (1.0 - habit.volley))))
        if moment:
            return op_tubes
        if volley <= 0 or obs.torpedo_pressure(c.id) > AI_FIRE_PILE:
            return 0            # a salvo is already on its way to her: let it land (point defense eats a stream)
        volley = size           # the habit sizes the salvo, not Begin's pressure rule (that left mostly single rounds)
        if loaded is not None and loaded < size:
            return 0            # wait until the whole salvo is loaded: tubes that fire as each one loads make a stream
        gap = (obs.tick - self.last_salvo) * obs.rules.dt
        if gap < habit.spacing * (0.75 + 0.5 * p.discipline) * (1.0 - AI_FIRE_HEAT_QUICKEN * heat):
            return 0
        reach = (c.cls.banks_range if c.cls is not None else 2200.0) * AI_FIRE_CLOSE
        kept = math.ceil(ship.cls.torps_carried * habit.reserve)
        if ship.torps_remaining <= kept and d > reach and heat < 0.5:
            return 0            # the reserve waits for her to come close or open up
        return volley

    def _snap_count(self, obs: Observation, ship: Ship, c: ContactView, charged: list[int], n: int,
                    any_captain: bool = False) -> int:
        """Fire exactly enough banks to break the facing shield, if a scan says how strong it is. The aimed volley
        at the target needs a competent captain; the snap reflex at a ship charging us is Begin's, for everyone."""
        if c.scan is None or c.cls is None or (self.personality.competence < 0.5 and not any_captain):
            return n
        rel = norm360(bearing(ship.x - c.x, ship.y - c.y) - c.course)
        facings = (0.0, 60.0, 300.0, 120.0, 240.0, 180.0)
        k = min(range(len(facings)), key=lambda i: ang_dist(rel, facings[i]))
        if k >= len(c.scan.shields):
            return n
        sh = c.scan.shields[k]
        if sh < 0:
            return max(n, 1)  # shield down: any hit goes through
        capacity = c.cls.shield_strength * sh / 100.0
        d = c.distance_to(ship.x, ship.y)
        per = ship.cls.banks_charge * (45.0 / AI_PHASER_SPREAD) * math.sqrt(max(0.0, 1.0 - d / ship.cls.banks_range)) * 0.5
        if per <= 0:
            return n
        need = int(capacity // per) + 1
        if need <= len(charged):
            return need
        return n

    # ------------------------------------------------------------ shields and cloak

    def _shields(self, obs: Observation, ship: Ship, c: ContactView | None) -> list[Command]:
        p = self.personality
        if c is None or not ship.shields or p.competence < 0.5:
            return []
        if ship.power.shields_starved:
            return []
        if ship.battery_charge() < ship.battery_capacity() * 0.4:
            if self.last_shield_reinforce is not None:
                self.last_shield_reinforce = None
                return [self._cmd(ReinforceShield, ship, sector=None)]
            return []
        rel = norm360(bearing(c.x - ship.x, c.y - ship.y) - ship.course)
        sh = ship.shield_for_bearing(rel)
        if sh is None or sh.destroyed:
            return []
        d = c.distance_to(ship.x, ship.y)
        if d < ship.cls.banks_range * 2.5 and self.last_shield_reinforce != sh.index:
            self.last_shield_reinforce = sh.index
            return [self._cmd(ReinforceShield, ship, sector=sh.index)]
        return []

    def _cloak(self, obs: Observation, ship: Ship, c: ContactView | None) -> list[Command]:
        slip = self._slip(obs, ship)
        if slip is not None:
            return slip
        if ship.cloak is None or not ship.cloak.intact or self.personality.doctrine.cloak_ambush <= 0:
            return []
        if c is None:
            return []
        d = c.distance_to(ship.x, ship.y)
        loaded = any(t.loaded is not None for t in ship.tubes)
        # Romulan habit: cloak while closing or reloading, decloak to strike
        want = (d > ship.cls.banks_range * 2.0 and not loaded) or self.retreating or self.style_phase == "feint"
        if want and not ship.cloaked and self.rng.unit() < self.personality.doctrine.cloak_ambush:
            self._log(obs, "cloaking")
            self.cloaked_at = obs.tick
            return [self._cmd(SetCloak, ship, on=True)]
        if ship.cloaked and loaded and not self.retreating and self.style_phase != "feint":
            spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo)
            if spec is not None:
                _, hi = torpedo_envelope(ship, c.x, c.y, c.vx, c.vy, spec.velocity, spec.arm_time,
                                         spec.max_time_fuse, obs.rules.units_per_warp)
                why = self._strike_now(obs, ship, c, d, hi) if d < hi * 0.7 else None
                if why is not None:
                    self._log(obs, "decloaking to strike: " + why)
                    self.cloaked_at = None
                    return [self._cmd(SetCloak, ship, on=False)]
        return []

    def _strike_now(self, obs: Observation, ship: Ship, c: ContactView, d: float, hi: float) -> str | None:
        """[E] Why a cloaked captain in torpedo reach shows herself now, or None to stay hidden and close in. Without
        patience (Begin's rule) she strikes at once. A patient one (Romulans) waits for an opening, strikes anyway
        once close in, and gives up waiting when her patience runs out."""
        patience = self.personality.doctrine.patience
        if patience <= 0:
            return "in reach"
        opening = self._opening(c, ship)
        if opening:
            return opening
        if d < max(ship.cls.banks_range * AI_STRIKE_CLOSE, 1.0):
            return "close in"
        if self.cloaked_at is None:
            self.cloaked_at = obs.tick
        if obs.tick - self.cloaked_at >= patience * obs.rules.ticks_per_cycle:
            return "done waiting"
        return None

    @staticmethod
    def _opening(c: ContactView, ship: Ship) -> str | None:
        """[E] What a patient captain sees as a chance: the target's shield toward her failing, its hull hurt, or the
        target turning to leave. Read only from what her scans and her own hits show, and how it moves."""
        shields: list[float] = list(c.scan.shields) if c.scan is not None else []
        a = c.assessed
        if a is not None and a.shields and (c.scan is None or a.tick >= c.scan.tick):
            base = shields if len(shields) == len(a.shields) else [100.0] * len(a.shields)
            shields = [b if x is None else x for b, x in zip(base, a.shields)]
        if shields:
            rel = norm360(bearing(ship.x - c.x, ship.y - c.y) - c.course)
            face = min(range(min(len(shields), len(SHIELD_FACINGS))),
                       key=lambda i: ang_dist(rel, SHIELD_FACINGS[i]))
            if shields[face] < AI_OPENING_SHIELD:
                return "her shield toward us is failing"
        hull = a.hull if a is not None and a.hull is not None else (c.scan.structure_frac if c.scan else None)
        if hull is not None and hull < AI_OPENING_HULL:
            return "she is hurt"
        if c.warp > 2.0 and ang_dist(c.course, bearing(c.x - ship.x, c.y - ship.y)) < 45.0:
            return "she is running"
        return None

    def _slip(self, obs: Observation, ship: Ship) -> list[Command] | None:
        """[E] Held in a hive ship's tractor beam, a competent captain with a cloak vanishes to slip it, and comes
        back a few cycles later to fight on. None: nothing to do with the beam."""
        if ship.cloak is None or not ship.cloak.intact or self.personality.competence < DANGER_CLOSE_COMPETENCE:
            return None
        holder = obs.held_by(ship.id)
        if holder is not None and obs.is_hive(holder) and not ship.cloaked:
            self.slipped = obs.tick
            self._log(obs, "cloaking to slip her tractor beam")
            return [self._cmd(SetCloak, ship, on=True)]
        if self.slipped is not None and ship.cloaked and \
                obs.tick - self.slipped >= SLIP_CYCLES * obs.rules.ticks_per_cycle:
            self.slipped = None
            self._log(obs, "out of her grip: decloaking")
            return [self._cmd(SetCloak, ship, on=False)]
        return [] if self.slipped is not None else None

    # ------------------------------------------------------------ standing orders from the flagship

    def _position_of(self, obs: Observation, sid: int | None) -> tuple[float, float, float, float] | None:
        """(x, y, course, warp) of an own ship or a contact, as this side knows it."""
        if sid is None:
            return None
        s = obs.own(sid)
        if s is not None:
            return s.x, s.y, s.course, s.warp
        c = obs.contact(sid)
        if c is not None:
            return c.x, c.y, c.course, c.warp
        return None

    def _keep_range(self, obs: Observation, ship: Ship, pos: tuple[float, float, float, float], want: float,
                    slack: float = 1000.0) -> Command | None:
        """Close to / open to `want` from a point, then match its course and speed (escort rule, manual p. 23)."""
        x, y, crs, w = pos
        d = math.hypot(x - ship.x, y - ship.y)
        brg = bearing(x - ship.x, y - ship.y)
        speed = self.combat_speed(ship, obs)
        if d > want + slack:
            return self._helm(obs, ship, brg, speed)
        if d < want - slack:
            return self._helm(obs, ship, brg + 180.0, max(1.0, min(speed, w + 1.0)))
        return self._helm(obs, ship, crs, max(0.0, min(speed, w)))

    def _standing_orders(self, obs: Observation, ship: Ship, c: ContactView | None, st: AllyStanding,
                         out: list[Command]) -> bool:
        """Carry out the flagship's movement order. Returns True when it decided the helm."""
        self._recover(obs, ship, st, out)
        m = st.movement
        if m is None or m == "run" or ship.cls.is_base or not ship.can_move():
            return False  # run is handled by the normal retreat behaviour
        speed = self.combat_speed(ship, obs)
        if m == "stop":
            out.extend(filter(None, [self._helm(obs, ship, ship.desired_course, 0.0)]))
            return True
        if m == "course":
            self._hold_course(obs, ship, st, speed, out)
            return True
        if m == "withdraw":
            self._withdraw_order(obs, ship, speed, out)
            return True
        pos = self._position_of(obs, st.move_target)
        if pos is None:
            return False  # lost the ship: fight on normally
        return self._order_at(obs, ship, st, m, pos, speed, out)

    def _recover(self, obs: Observation, ship: Ship, st: AllyStanding, out: list[Command]) -> None:
        """A base told to recover a ship brings it aboard once it is alongside."""
        if st.recover is not None:
            guest = obs.own(st.recover)
            if guest is not None and guest.docked_to is None and \
                    math.hypot(guest.x - ship.x, guest.y - ship.y) <= obs.rules.dock_range:
                out.append(Dock(ship_id=guest.id, host=ship.id, issuer=Authority.AI_CAPTAIN, source=f"{ship.name} recovery"))

    def _hold_course(self, obs: Observation, ship: Ship, st: AllyStanding, speed: float, out: list[Command]) -> None:
        base = st.move_value or 0.0
        threat = min((h.distance_to(ship.x, ship.y) for h in obs.hostile_contacts() if h.visible), default=1e9)
        torps = any(not o.friendly for o in obs.ordnance())
        if threat < AI_WEAVE_THREAT_RANGE or torps:
            cmd = self._weave(obs, ship, base, threat)  # zig-zag around the course for self-defence
        else:
            cmd = self._helm(obs, ship, base, speed)
        out.extend(filter(None, [cmd]))

    def _withdraw_order(self, obs: Observation, ship: Ship, speed: float, out: list[Command]) -> None:
        """Pull back out of the nearest enemy's torpedo reach and wait there, facing her."""
        near = [h for h in obs.hostile_contacts() if h.visible]
        if not near:
            out.extend(filter(None, [self._helm(obs, ship, ship.desired_course, 0.0)]))
            return
        h = min(near, key=lambda k: k.distance_to(ship.x, ship.y))
        d = h.distance_to(ship.x, ship.y)
        reach = 12000.0
        if h.cls is not None and h.cls.tubes > 0:
            spec = obs.content.torpedoes.get(h.cls.torpedo)
            if spec is not None:
                reach = spec.velocity * obs.rules.units_per_warp * (spec.arm_time + spec.max_time_fuse)
        brg = bearing(h.x - ship.x, h.y - ship.y)
        if d < reach * 1.1:
            cmd = self._weave(obs, ship, brg + 180.0, d)
        elif d > reach * 1.5:
            cmd = self._helm(obs, ship, brg, speed)
        else:
            cmd = self._helm(obs, ship, brg, 0.0)  # in reserve, facing the enemy
        out.extend(filter(None, [cmd]))

    def _order_at(self, obs: Observation, ship: Ship, st: AllyStanding, m: str, pos: tuple[float, float, float, float],
                  speed: float, out: list[Command]) -> bool:
        """The movement orders that are about another ship: keep station on her, dock, tow, board."""
        rules = obs.rules
        d = math.hypot(pos[0] - ship.x, pos[1] - ship.y)
        if m == "escort":
            out.extend(filter(None, [self._keep_range(obs, ship, pos, st.move_value or DEFAULT_ESCORT_RANGE)]))
            return True
        if m == "defend":
            out.extend(filter(None, [self._keep_range(obs, ship, pos, DEFEND_RANGE, 600.0)]))
            return True
        if m == "approach":
            out.extend(filter(None, [self._keep_range(obs, ship, pos, st.move_value or DEFAULT_APPROACH_RANGE, 400.0)]))
            return True
        if m == "dock":
            if ship.docked_to == st.move_target:
                return True
            if d <= rules.dock_range * 0.9:
                out.extend(filter(None, [self._helm(obs, ship, ship.course, 0.0)]))
                out.append(self._cmd(Dock, ship, host=st.move_target))
            else:
                out.extend(filter(None, [self._keep_range(obs, ship, pos, rules.dock_range * 0.5, rules.dock_range * 0.3)]))
            return True
        if m in ("tractor", "tow"):
            return self._tow_order(obs, ship, st, m, pos, d, speed, out)
        if m == "board":
            return self._board_order(obs, ship, st, d, speed, out)
        return False

    def _tow_order(self, obs: Observation, ship: Ship, st: AllyStanding, m: str, pos: tuple[float, float, float, float],
                   d: float, speed: float, out: list[Command]) -> bool:
        rules = obs.rules
        if ship.tractor_target != st.move_target:
            if self.order_done:
                out.extend(filter(None, [self._helm(obs, ship, ship.course, 0.0)]))
                return True
            if d <= rules.tractor_range * 0.8:
                out.append(self._cmd(Tractor, ship, target=st.move_target))
            out.extend(filter(None, [self._keep_range(obs, ship, pos, rules.tractor_range * 0.5, rules.tractor_range * 0.25)]))
            return True
        if m == "tractor":
            out.extend(filter(None, [self._helm(obs, ship, ship.course, 0.0)]))
            return True
        dest = self._position_of(obs, st.destination)
        if dest is None:
            return False
        dd = math.hypot(dest[0] - ship.x, dest[1] - ship.y)
        if dd < 3000.0:
            out.append(self._cmd(Tractor, ship, target=None))
            self.order_done = True
            return True
        out.extend(filter(None, [self._helm(obs, ship, bearing(dest[0] - ship.x, dest[1] - ship.y), min(speed, 3.0))]))
        return True

    def _board_order(self, obs: Observation, ship: Ship, st: AllyStanding, d: float, speed: float,
                     out: list[Command]) -> bool:
        if self.order_done:
            return False  # party away: carry on fighting
        t = obs.contact(st.move_target) if st.move_target is not None else None
        if t is None:
            return False
        if d <= obs.rules.beam_range * 0.8:
            from ..sim.systems.damage import relative_bearing_from

            own = ship.shield_for_bearing(relative_bearing_from(ship, t.x, t.y))
            if own is not None and own.up:
                out.append(self._cmd(SetShields, ship, sectors=(own.index,), up=False))
            else:
                party = min(st.party, max(0, ship.crew - 6))
                if party > 0:
                    out.append(self._cmd(Transport, ship, target=t.id, count=party))
                out.append(self._cmd(SetShields, ship, sectors=None, up=True))
                self.order_done = True
            out.extend(filter(None, [self._helm(obs, ship, bearing(t.x - ship.x, t.y - ship.y), max(1.0, t.warp))]))
        else:
            out.extend(filter(None, [self._helm(obs, ship, bearing(t.x - ship.x, t.y - ship.y), speed)]))
        return True

    # ------------------------------------------------------------ maneuver

    def combat_speed(self, ship: Ship, obs: Observation) -> float:
        """[R] max warp × drive health × efficiency, with temperature panic hysteresis."""
        maxw = ship.max_attainable_warp
        cap = ship.battery_capacity()
        if maxw <= 1.0 or (cap > 0 and ship.battery_charge() / cap < AI_BATTERY_CRAWL):
            return min(1.0, maxw)
        max_dmg = max((d.damage for d in ship.drives), default=0)
        w = maxw * (100 - max_dmg) / 100.0 * ship.cls.warp_efficiency
        max_temp = max((d.temp for d in ship.drives if not d.destroyed), default=12.0)
        norm = (max_temp - AI_TEMP_NORM_BASE) / AI_TEMP_NORM_RANGE
        if norm > AI_TEMP_PANIC_ENTER:
            self.overheat_latch = True
        if self.overheat_latch:
            if norm < AI_TEMP_PANIC_EXIT:
                self.overheat_latch = False
            else:
                w *= 0.5 if norm > AI_TEMP_PANIC_ENTER else 0.9
        return max(1.0, w)

    def _helm(self, obs: Observation, ship: Ship, course: float, warp: float) -> Command | None:
        course, warp = self._keep_out(obs, ship, course, warp)   # [E] the hive stops at the gas's edge
        course = norm360(course)
        warp = max(0.0, warp)
        if self.last_helm is not None and ang_dist(self.last_helm[0], course) < 2 and abs(self.last_helm[1] - warp) < 0.2:
            return None
        self.last_helm = (course, warp)
        return self._cmd(SetHelm, ship, course=course, warp=warp)

    def _weave(self, obs: Observation, ship: Ship, base: float, d: float) -> Command | None:
        """[R] weave around a base bearing. Each leg is held for two cycles (Begin's steering cadence) while the
        base bearing follows the target; the amplitude grows as the nearest ship heading at us (within 10°) gets
        closer, and is nil when nobody is. `d` (range to whoever the caller is flying against) is not used."""
        if obs.tick - self.weave_leg >= AI_WEAVE_CADENCE * obs.rules.ticks_per_cycle:
            self.weave_leg = obs.tick
            self.weave_side = -self.weave_side
            _, near = self._incoming(obs, ship)
            amp = 0.0
            if near < AI_WEAVE_THREAT_RANGE:
                cap = (AI_WEAVE_AGGR_BASE - self.helm_aggression(obs, ship)) \
                    * max(0.0, AI_WEAVE_AMP_MAX - near / AI_WEAVE_DIST_DIV)
                amp = self.rng.uniform(0.0, max(0.0, cap))
            self.weave_offset = self.weave_side * amp
        course = norm360(base + self.weave_offset)
        warp = self.combat_speed(ship, obs)
        turn = ang_dist(ship.course, course)
        cur = max(1.0, abs(ship.warp))
        if turn > (ship.cls.w1turn / cur) * 2.0:
            warp = max(1.0, min(warp, ship.cls.w1turn * 2.0 / turn))
        return self._helm(obs, ship, course, warp)

    def _close_for_phasers(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float) -> Command | None:
        rng_ = ship.cls.banks_range
        if c.cls is not None and c.cls.is_base and d < rng_ * AI_BASE_STANDOFF and not self.pressing:
            # [E] a base's banks cover every bearing, so sitting on top of one is suicide: stand off and shoot
            side = 1.0 if ship.id % 2 else -1.0
            return self._weave(obs, ship, brg + 180.0 - side * AI_STANDOFF_OPEN_ANGLE, d)
        if d < rng_:
            rel = norm360(brg - ship.course)
            sh = ship.shield_for_bearing(rel)
            if sh is None or sh.effective < AI_APPROACH_CONE:
                return self._helm(obs, ship, self.rng.uniform(0, 360), self.combat_speed(ship, obs))  # jink
            return self._helm(obs, ship, brg, c.warp + 1.0)
        if self.smart and d > rng_ * 1.2:
            # [E] a shipmate is already closer on this target: come in on her flank, onto another shield
            mate = next((s for s in obs.own_ships() if s.id != ship.id and s.target == c.id
                         and math.hypot(s.x - c.x, s.y - c.y) < d), None)
            if mate is not None:
                # swing to the other side of the line from the target than the one she is on
                cross = (mate.x - c.x) * (ship.y - c.y) - (mate.y - c.y) * (ship.x - c.x)
                brg = norm360(brg + (AI_FLANK_ANGLE if cross >= 0 else -AI_FLANK_ANGLE))
        if d > rng_ * 2.0:
            if (self.sprints and self.smart and self.personality.doctrine.rage > 0 and d < AI_SPRINT_RANGE
                    and self._kited(ship, c)):
                return self._sprint(obs, ship, brg)
            return self._weave(obs, ship, brg, d)
        return self._helm(obs, ship, brg, c.warp + self.helm_aggression(obs, ship) * AI_APPROACH_WARP_AGGR)

    @staticmethod
    def _finishers(obs: Observation, ship: Ship, c: ContactView) -> int:
        """[E] Shipmates already in close on her to finish her (each holding her as target, inside phaser reach)."""
        return sum(1 for o in obs.own_ships() if o.id != ship.id and o.target == c.id
                   and math.hypot(o.x - c.x, o.y - c.y) < o.cls.banks_range * AI_KNIFE_FIGHT_RANGE)

    def _hold_off(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float) -> Command | None:
        """[E] Out of torpedoes, she still armed: open to outside her reach, then hold there across her bearing,
        ready to go in on whichever ship the line weakens. (Taking station on the flagship's flank instead put the
        escorts in her knife fights: our ships lost rose from 20 to 29 in 24 fleet actions.)"""
        reach = (c.cls.banks_range if c.cls is not None else 2200.0) * AI_HOLD_OFF_MARGIN
        side = 1.0 if ship.id % 2 else -1.0
        if d < reach:
            return self._weave(obs, ship, brg + 180.0 - side * AI_STANDOFF_OPEN_ANGLE, d)
        if d < reach * 1.6:
            return self._helm(obs, ship, norm360(brg + 90.0 * side), self.combat_speed(ship, obs) * 0.6)
        return self._weave(obs, ship, brg, d)

    def _headlong(self, ship: Ship, c: ContactView | None) -> bool:
        """[E] Blood up (sim/systems/disposition.py) and the ship they blame in front of them."""
        return (ship.mood.headlong and c is not None and c.id == ship.mood.nemesis and c.visible
                and not self.retreating and not ship.cls.is_base)

    def _charge_headlong(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float) -> Command | None:
        """[E] A hot-blooded captain who has lost their head: straight at her, flat out, no weave, no dodge, no fresh
        shield turned, no breaking off to recharge. They get there fast, and they get there angry; but a ship coming
        in on a straight line is the easiest torpedo shot there is."""
        if self.style_phase:
            self._phase(obs, ship, "", "blood up: going straight in")
        if d <= ship.cls.banks_range * AI_HEADLONG_CLOSE:
            return self._helm(obs, ship, brg, c.warp + self.helm_aggression(obs, ship) * AI_APPROACH_WARP_AGGR)
        hard = ship.max_attainable_warp * (100 - max((x.damage for x in ship.drives), default=0)) / 100.0
        return self._helm(obs, ship, brg, max(self.combat_speed(ship, obs), hard * ship.cls.warp_efficiency))

    @staticmethod
    def _kited(ship: Ship, c: ContactView) -> bool:
        """[E] She is holding us off: not coming toward us, while we try to close."""
        toward = ang_dist(c.course, bearing(ship.x - c.x, ship.y - c.y)) < 60.0
        return c.warp < 0.5 or not toward

    def _sprint(self, obs: Observation, ship: Ship, brg: float) -> Command | None:
        """[E] Held off at torpedo range, a captain who wants her close stops weaving at cruising speed and runs
        her down flat out, drives permitting: every cycle out there is another salvo taken without answer. The
        drives' heat limit still applies, so the sprint can't last forever."""
        flat_out = ship.max_attainable_warp * (100 - max((x.damage for x in ship.drives), default=0)) / 100.0
        warp = max(self.combat_speed(ship, obs), flat_out * (0.5 if self.overheat_latch else 1.0))
        jink = self.weave_side * AI_SPRINT_JINK
        if obs.tick - self.weave_leg >= AI_WEAVE_CADENCE * obs.rules.ticks_per_cycle:
            self.weave_leg = obs.tick
            self.weave_side = -self.weave_side
        return self._helm(obs, ship, brg + jink, warp)

    def _maneuver(self, obs: Observation, ship: Ship, c: ContactView | None,
                  st: AllyStanding | None = None) -> Command | None:
        if ship.cls.is_base or not ship.can_move() or ship.docked_to is not None:
            return None
        if self.smart and not st and not self.retreating and not self.pressing:
            home = self._stay_home(obs, ship, c)
            if home is not None:
                return home
        if c is None:
            return self._no_contact(obs, ship)
        d = c.distance_to(ship.x, ship.y)
        brg = bearing(c.x - ship.x, c.y - ship.y)
        decided, cmd = self._overriding_helm(obs, ship, c, st, d, brg)
        if decided:
            return cmd

        p = self.personality
        ph_dom, tp_dom = self._dominance(ship, c, p)
        weapon = st.weapon if st is not None else None
        if weapon == "probe" and ship.launchers:
            pspec = obs.content.probes.get(ship.launchers[0].load_ordnance or ship.cls.probe)
            if pspec is not None:
                reach = pspec.velocity * obs.rules.units_per_warp * pspec.max_time_fuse * 0.4
                return self._weave(obs, ship, brg if d > reach else brg + 90.0 * self.weave_side, d)
        if weapon == "phaser":
            ph_dom, tp_dom = max(ph_dom, 1.0) * 1000.0, tp_dom
        elif weapon == "torpedo":
            ph_dom, tp_dom = ph_dom, max(tp_dom, 1.0) * 1000.0

        knife_ok = True
        if self.smart and weapon is None:
            fresh = self._fresh_shield(obs, ship, c, d, brg)
            if fresh is not None:
                return fresh
            ph_dom, knife_ok = self._weigh_range(obs, ship, c, p, ph_dom, tp_dom)
        if self.holding_off:
            return self._hold_off(obs, ship, c, d, brg)
        if ph_dom > 0 and ph_dom > tp_dom:
            return self._close_for_phasers(obs, ship, c, d, brg)
        if tp_dom > 0:
            return self._torpedo_helm(obs, ship, c, d, brg, p, ph_dom, knife_ok)
        return self._helm(obs, ship, ship.course, 0.0)  # helpless: full stop

    def _no_contact(self, obs: Observation, ship: Ship) -> Command | None:
        if self.withdrawing:
            # [E] leaving the field with no enemy left on sensors: hold the course away, full speed, until clear
            return self._helm(obs, ship, ship.desired_course, ship.max_attainable_warp)
        # wander [R]: hold course at cruise, occasionally sidestep
        turn = 0.0
        if self.rng.unit() < 0.05:
            turn = AI_SIDESTEP if self.rng.unit() < 0.5 else -AI_SIDESTEP
        return self._helm(obs, ship, ship.desired_course + turn, ship.cls.cruise_warp)

    def _overriding_helm(self, obs: Observation, ship: Ship, c: ContactView, st: AllyStanding | None, d: float,
                         brg: float) -> tuple[bool, Command | None]:
        """The moods and moments that decide the helm before any weighing of weapons: running, pressing in, a last
        stand, standing off while our probes work, a signature tactic. (True, command) when one of them did."""
        free = st is None or st.movement is None
        if self.retreating and self.gas.cover is not None:
            return True, self._cover_helm(obs, ship)         # [E] beaten: into the gas, and quiet there
        if self.gas.lurk is not None and free and not self.retreating:
            lurk = self._lurk_helm(obs, ship, c)
            if self.gas.lurk is not None:
                return True, lurk                            # [E] waiting for her in the fringe
        self._gas_found(obs, c)
        if lost_in_gas(obs, c) and free and not self.retreating:
            return True, self._gas_hunt(obs, ship, c)        # [E] she's in the gas: after her, or hold the edge
        if self.retreating:
            self.style_phase = ""               # a broken captain has no tricks left
            if self.withdrawing and d >= AI_WEAVE_THREAT_RANGE:
                return True, self._helm(obs, ship, norm360(brg + 180.0), ship.max_attainable_warp)   # [E] clear out
            return True, self._weave(obs, ship, brg + 180.0, d)
        if (ship.cloaked and self.personality.doctrine.patience > 0 and (st is None or st.movement is None)
                and self.style_phase != "feint" and any(x.loaded is not None for x in ship.tubes)):
            # [E] a patient captain closes unseen, to strike from close in when the chance comes
            return True, self._helm(obs, ship, brg, self.combat_speed(ship, obs))
        if self._headlong(ship, c) and (st is None or st.movement is None):
            return True, self._charge_headlong(obs, ship, c, d, brg)
        if self.pressing and not st:
            return True, self._close_for_phasers(obs, ship, c, d, brg)
        if self.last_stand:
            return True, self._helm(obs, ship, brg, ship.max_attainable_warp)  # ram
        if (st is None or st.weapon is None) and any(
                o.friendly and o.kind == "probe" and o.owner == ship.id and o.target == c.id for o in obs.ordnance()):
            return True, self._weave(obs, ship, brg + 180.0, d)   # [R] our probes are working: stand off and let them
        if (st is None or st.weapon is None) and self.personality.style:
            styled = self._style_helm(obs, ship, c, d, brg)
            if styled is not None:
                return True, styled
        return False, None

    def _lured(self, ship: Ship) -> bool:
        """[E] A hot-blooded captain drawn into the fight they want: their blood up (headlong), or anger past the
        point where the navy's discipline holds (Klingons, said Reuben, "would just be lured into a fight")."""
        rage = self.personality.doctrine.rage
        return ship.mood.headlong or (rage > 0 and ship.mood.anger * rage >= AI_LURED_ANGER)

    @staticmethod
    def _worth_closing(obs: Observation, ship: Ship, c: ContactView) -> bool:
        """[E] Closing on her costs little: she is weakened, or her torpedo tubes are out and our phasers are a match
        for hers (a Klingon with no tubes left still brings her phasers to the knife fight)."""
        from ..crew.objectives import torpedoes_spent, weakened
        return weakened(c, obs) or (torpedoes_spent(c) and AICaptain._phasers_match(ship, c))

    @staticmethod
    def _phasers_match(ship: Ship, c: ContactView) -> bool:
        """[E] Our working banks at least a match for hers at knife range, as far as our scans show hers."""
        if c.cls is None:
            return False
        ours = sum(1 for b in ship.banks if b.intact) * ship.cls.banks_charge
        theirs = c.cls.banks
        if c.scan is not None:
            hit = sum(1 for sid, dmg in c.scan.subsystems.items() if sid.rstrip("0123456789") == "phaser" and dmg > 0)
            theirs = max(0, theirs - hit)
        return ours >= theirs * c.cls.banks_charge

    def _holds_faceoff(self, ship: Ship) -> bool:
        """[E] Does this captain keep to the face-off (stand off at torpedo range while she is armed, and close only
        once she is weakened or her tubes are out)? The navy's habit (doctrine `standoff`, 0..1) weighed by the
        captain's own discipline, until anger lures a hot-blooded one in."""
        p = self.personality
        return p.doctrine.standoff * (0.5 + p.discipline) >= 0.5 and not self._lured(ship)

    def _dominance(self, ship: Ship, c: ContactView, p: Personality) -> tuple[float, float]:
        """How far our phasers and our torpedoes outclass hers, each weighted by the navy's taste for it."""
        bias = p.doctrine.weapon_bias
        my_ph = strength(sum(1 for b in ship.banks if b.intact), ship.cls.banks_range, 0) - 1.0
        armed = ship.torps_remaining > 0  # magazine empty: the last loads go when they bear, but close for phasers
        my_tp = sum(1 for t in ship.tubes if t.intact) * 6.0 if armed else 0.0  # out of torpedoes: close for phasers
        if c.cls is not None:
            their_ph = c.cls.banks * c.cls.banks_range / STRENGTH_DIVISOR
            their_tp = c.cls.tubes * 6.0
        else:
            their_ph, their_tp = 8.0, 12.0
        ph_dom = 0.0 if my_ph <= 0 else (1000.0 if their_ph <= 0 else my_ph / their_ph) * bias.get("phaser", 1.0)
        tp_dom = 0.0 if my_tp <= 0 else (1000.0 if their_tp <= 0 else my_tp / their_tp) * bias.get("torpedo", 1.0)
        return ph_dom, tp_dom

    def _weigh_range(self, obs: Observation, ship: Ship, c: ContactView, p: Personality, ph_dom: float,
                     tp_dom: float) -> tuple[float, bool]:
        """[E] Close in or stand off, by the odds at each range. Returns the phaser dominance as adjusted, and
        whether a knife fight is acceptable."""
        armed_us = ship.torps_remaining + sum(t.loaded is not None for t in ship.tubes) > 0 and tp_dom > 0
        self.holding_off = False
        if self._holds_faceoff(ship) and c.cls is not None and c.cls.banks:
            from ..crew.objectives import clear_to_finish, disabled
            if obs.is_hive(c.id):
                if armed_us and not disabled(c, "weapons", obs):
                    return min(ph_dom, tp_dom * 0.5), False     # a hive ship: Starfleet stands off, no more
                return self._weigh_odds(obs, ship, c, p, ph_dom, tp_dom)
            if (self._worth_closing(obs, ship, c) and self._finishers(obs, ship, c) < AI_FINISHERS
                    and clear_to_finish(c, obs)):
                # [E] she is opened up and crippled, or her tubes are out so closing costs little: in with phasers
                return max(ph_dom, tp_dom * 2.0, 1.0), True
            if armed_us:
                # [E] Starfleet stands off while she can answer: tubes from outside her reach, no knife fight
                return min(ph_dom, tp_dom * 0.5), False
            d = c.distance_to(ship.x, ship.y)
            if not (c.cls.max_warp > ship.max_attainable_warp and d < c.cls.banks_range * AI_KNIFE_FIGHT_RANGE):
                # [E] magazine dry and she isn't beaten yet: keep back out of her reach rather than charge her
                # alone (a faster ship already on us can't be kept off, and is fought where she is)
                self.holding_off = True
                return 0.0, False
        return self._weigh_odds(obs, ship, c, p, ph_dom, tp_dom)

    def _weigh_odds(self, obs: Observation, ship: Ship, c: ContactView, p: Personality, ph_dom: float,
                    tp_dom: float) -> tuple[float, bool]:
        """[E] Close in or stand off by the odds at each range (any navy, and Starfleet once standoff is done)."""
        close, stand = self._odds(obs, ship, c)
        # [E] what this navy has learned on the tour: wary of our aimed fire, or sure our magazines are low
        close *= 1.0 + 0.6 * p.press - 0.4 * p.caution
        stand *= 1.0 + 0.4 * p.caution
        armed = ship.torps_remaining + sum(t.loaded is not None for t in ship.tubes) > 0 and tp_dom > 0
        quicker = c.cls is not None and ship.max_attainable_warp > c.cls.max_warp
        if armed and quicker and max(close, stand) < 1.0:
            ph_dom = 0.0                   # outgunned either way but faster: stay out of its reach, tubes only
        elif close > stand * AI_CLOSE_HYSTERESIS:
            ph_dom = max(ph_dom, tp_dom * 2.0, 1.0)
        elif armed and stand > close * AI_CLOSE_HYSTERESIS:
            ph_dom = min(ph_dom, tp_dom * 0.5)
        return ph_dom, close >= stand

    def _torpedo_helm(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float, p: Personality,
                      ph_dom: float, knife_ok: bool) -> Command | None:
        """Fight with the tubes: hold the range where a torpedo arms and still reaches her."""
        spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo) if ship.tubes else None
        if spec is None:
            return self._helm(obs, ship, ship.course, 0.0)  # helpless: full stop
        lo, hi = torpedo_envelope(ship, c.x, c.y, c.vx, c.vy, spec.velocity, spec.arm_time,
                                  spec.max_time_fuse, obs.rules.units_per_warp)
        standoff = lo + (1.0 - p.aggression) * (hi - lo) * 0.6
        if self.smart and c.cls is not None and c.cls.banks:
            # [E] a torpedo boat keeps outside the reach of the target's banks
            standoff = max(standoff, min(c.cls.banks_range * AI_KITE_MARGIN, hi * 0.6))
            if self._holds_faceoff(ship) and not obs.is_hive(c.id):
                # [E] a disciplined navy holds well outside her reach (Starfleet as our own helm does,
                # crew/helm.STANDOFF_MARGIN; each race at its own face-off distance, doctrine `faceoff`)
                margin = p.doctrine.faceoff or AI_STANDOFF_MARGIN
                standoff = max(standoff, min(c.cls.banks_range * margin, hi * 0.8))
        # [E] a faster enemy cannot be held off, and one already inside phaser reach must be fought there:
        # turning away only shows it the weaker shields and the tubes' blind arcs
        faster = c.cls is not None and c.cls.max_warp >= ship.max_attainable_warp
        if knife_ok and ph_dom > 0 and d < ship.cls.banks_range * AI_KNIFE_FIGHT_RANGE and (faster or d < lo):
            return self._close_for_phasers(obs, ship, c, d, brg)
        if obs.tick - self.lane_blocked < AI_SIDESTEP_CYCLES * obs.rules.ticks_per_cycle:
            # [R] a friend is in the torpedo lane: step 90° aside to clear it
            side = 1.0 if ship.id % 2 else -1.0
            return self._weave(obs, ship, brg + side * AI_SIDESTEP, d)
        if d < standoff:
            # open the range obliquely, not straight away: running dead astern only invites a chase
            side = 1.0 if ship.id % 2 else -1.0
            return self._weave(obs, ship, brg + 180.0 - side * AI_STANDOFF_OPEN_ANGLE, d)
        return self._weave(obs, ship, brg, d)

    # ------------------------------------------------------------ signature styles [E]

    @staticmethod
    def _shots(ship: Ship) -> int:
        return ship.stats.phaser_shots + ship.stats.torpedoes_fired

    def _phase(self, obs: Observation, ship: Ship, phase: str, why: str) -> None:
        self.style_phase = phase
        self.style_since = obs.tick
        self.style_mark = self._shots(ship)
        if phase == "":
            self.style_ready = obs.tick + int(AI_STYLE_COOLDOWN * obs.rules.ticks_per_cycle)
        self._log(obs, why)

    def _charge_worth_it(self, obs: Observation, ship: Ship, c: ContactView) -> bool:
        """A Klingon charge needs a reason: a target already hurt, or close-in odds that aren't hopeless once the
        shipmates going in on the same target are counted (they split her banks and her shields)."""
        sc = c.scan
        if sc is not None:
            up = [x for x in sc.shields if x >= 0]
            if sc.structure_frac < 0.6 or (up and min(up) < 30.0) or (sc.shields and not up):
                return True
        close, _ = self._odds(obs, ship, c)
        reach = ship.cls.banks_range * AI_STYLE_REACH
        mates = sum(1 for o in obs.own_ships() if o.id != ship.id and o.target == c.id
                    and math.hypot(o.x - c.x, o.y - c.y) < reach)
        return close * (1 + mates) >= 1.0

    def _style_helm(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float) -> Command | None:
        """Fly the captain's signature tactic when it fits the moment; None leaves the helm to the normal rules."""
        style = self.personality.style
        tpc = obs.rules.ticks_per_cycle
        def age() -> float:
            return (obs.tick - self.style_since) / tpc
        rng_ = ship.cls.banks_range
        speed = self.combat_speed(ship, obs)
        side = 1.0 if ship.id % 2 else -1.0
        banks = [b for b in ship.banks if b.intact and b.enabled and b.role.value != "defense"]
        charged = sum(1 for b in banks if bank_ready(ship, b))
        facing = ship.shield_for_bearing(norm360(brg - ship.course))
        their_reach = c.cls.banks_range if c.cls is not None else 2000.0
        if c.cls is not None and c.cls.is_base:
            return None                                    # bases get the stand-off rule
        if style in ("charge", "raid"):
            if self.style_phase == "":
                if obs.tick < self.style_ready or d > rng_ * AI_STYLE_REACH or len(banks) < 2:
                    return None
                if charged < max(2, int(len(banks) * 0.6)):
                    return None
                if style == "charge" and (facing is None or facing.effective < 50.0):
                    return None
                if style == "charge" and not self._charge_worth_it(obs, ship, c):
                    return None
                if style == "charge" and self._holds_faceoff(ship) and not self._worth_closing(obs, ship, c):
                    return None                            # [E] still disciplined, and her tubes still dangerous
                if style == "raid" and c.cls is not None and ship.max_attainable_warp < c.cls.max_warp * 0.95:
                    return None                            # a raider needs the legs to get away again
                self._phase(obs, ship, "run_in", "charging in for an alpha strike" if style == "charge"
                            else "raiding: one pass, then out of reach")
            if self.style_phase == "run_in":
                fired = self._shots(ship) > self.style_mark
                hurt = facing is not None and facing.effective < 25.0
                if fired or hurt or age() > AI_STYLE_BREAK_CYCLES * 2:
                    self._phase(obs, ship, "break", "breaking away to recharge" if style == "charge"
                                else "pass made: running out of reach")
                else:
                    return self._helm(obs, ship, brg, speed)
            if self.style_phase == "break":
                clear = their_reach * (2.5 if style == "raid" else 1.5)
                ready = charged >= max(2, int(len(banks) * 0.7))
                if (d > clear and ready) or age() > AI_STYLE_BREAK_CYCLES:
                    self._phase(obs, ship, "", "coming about for another run")
                    return None
                return self._helm(obs, ship, brg + 180.0 - side * AI_STANDOFF_OPEN_ANGLE, speed)
            return None
        if style == "feint":
            loaded = sum(1 for t in ship.tubes if t.loaded is not None)
            if self.style_phase == "":
                if obs.tick < self.style_ready or not ship.tubes or loaded < max(1, len(ship.tubes) // 2):
                    return None
                closing = c.warp > 0.5 and ang_dist(c.course, bearing(ship.x - c.x, ship.y - c.y)) < 25.0
                if not (closing and d < their_reach * 4.0):
                    return None
                self._phase(obs, ship, "feint", "breaking off: let her think we're running")
            if self.style_phase == "feint":
                if age() > AI_FEINT_CYCLES or d < their_reach * 0.9:
                    self._phase(obs, ship, "turn", "turning on the pursuer: full spread")
                else:
                    return self._helm(obs, ship, brg + 180.0 + side * 15.0, speed)
            if self.style_phase == "turn":
                if self._shots(ship) > self.style_mark or age() > AI_FEINT_TURN_CYCLES:
                    self._phase(obs, ship, "", "spread away")
                    return None
                return self._helm(obs, ship, brg, speed)
        return None

    # ------------------------------------------------------------ fighting to the ship's strengths [E]

    @staticmethod
    def phaser_rate(banks: int, charge: float, rate: float, rules: object, frac: float = 0.5) -> float:
        """Hull-and-shield damage a cycle from a ship's banks at `frac` of their range (the [R] phaser formula)."""
        mult = getattr(rules, "phaser_dam_mult", 45.0) / getattr(rules, "spread_min", 10.0) * getattr(rules, "phaser_half", 0.5)
        return banks * charge * mult * math.sqrt(max(0.0, 1.0 - frac)) / max(0.5, rate)

    @staticmethod
    def torpedo_rate(tubes: int, spec: object, rules: object) -> float:
        """Expected blast damage a cycle from a ship's tubes: yield × splash, by the chance of a hit, per reload."""
        if spec is None or tubes <= 0:
            return 0.0
        hit = AI_TORP_HIT_HOMING if getattr(spec, "homing", False) else AI_TORP_HIT
        hit *= min(1.0, getattr(spec, "max_prox", 500.0) / 600.0)
        blast = getattr(spec, "damage", 0.0) * getattr(rules, "splash_mult", 5.0) * getattr(spec, "blast_scale", 1.0)
        return tubes * blast * hit / max(0.5, getattr(spec, "charge_time", 3.0))

    @staticmethod
    def toughness(cls: object, rules: object) -> float:
        """Roughly how much punishment a class takes: what a shield soaks, plus the hull behind it."""
        hull = getattr(cls, "mass", 100.0) * getattr(rules, "hull_per_mass", 1.0) + getattr(rules, "hull_base", 0.0)
        return getattr(cls, "shield_strength", 200.0) * getattr(cls, "shield_absorption", 0.6) + hull + 1.0

    def _odds(self, obs: Observation, ship: Ship, c: ContactView) -> tuple[float, float]:
        """(our edge closing to phaser range, our edge standing off with torpedoes): damage dealt / taken."""
        rules = obs.rules
        spec = obs.content.torpedoes.get(ship.tubes[0].load_ordnance or ship.cls.torpedo) if ship.tubes else None
        tubes = sum(1 for t in ship.tubes if t.intact) if ship.torps_remaining > 0 or any(
            t.loaded is not None for t in ship.tubes) else 0
        my_tp = self.torpedo_rate(tubes, spec, rules)
        my_ph = self.phaser_rate(sum(1 for b in ship.banks if b.intact), ship.cls.banks_charge, ship.cls.banks_rate, rules)
        k = c.cls
        if k is not None:
            sc = c.scan
            banks = sc.charged_banks if sc is not None and obs.tick - sc.tick < 3 * rules.ticks_per_cycle else k.banks
            their_ph = self.phaser_rate(banks, k.banks_charge, k.banks_rate, rules)
            their_tp = self.torpedo_rate(k.tubes, obs.content.torpedoes.get(k.torpedo), rules)
        else:
            their_ph, their_tp = self.phaser_rate(4, 10.0, 3.0, rules), self.torpedo_rate(2, spec, rules)
        # how much punishment each can take: shields (by how much they soak) and hull
        tough = self.toughness(ship.cls, rules) / self.toughness(k if k is not None else ship.cls, rules)
        # up close the tubes still fire, but the arcs and the arming run cost about half of them
        close = (my_ph + 0.5 * my_tp + 1.0) / (their_ph + 0.5 * their_tp + 1.0) * tough
        stand = (my_tp + 1.0) / (their_tp + 1.0) * tough
        # a target that is already broken is worth closing on: shields down where we'd hit, or hull going
        sc = c.scan
        if sc is not None and (sc.structure_frac < 0.35 or (sc.shields and max(sc.shields) <= 10.0)):
            close *= 1.6
        return close, stand

    def _fresh_shield(self, obs: Observation, ship: Ship, c: ContactView, d: float, brg: float) -> Command | None:
        """The shield facing the enemy is nearly gone: turn a fresh one toward it (Begin's own advice) [E]."""
        facing = ship.shield_for_bearing(norm360(brg - ship.course))
        reach = c.cls.banks_range if c.cls is not None else 2000.0
        low = AI_SHIELD_BACK_OFF * (1.0 + self.personality.caution)
        if d > reach * AI_KITE_MARGIN * 1.5:
            self.fresh_shield = None
            return None
        # [E] the fresh shield, once turned, is held toward her a few cycles while it lasts: else the next tactics
        # turn, seeing a healthy shield in front, turned the ship back and showed her the weak one again, and the
        # helm swung to and fro every few seconds in a close fight
        held = next((sh for sh in ship.shields if sh.index == self.fresh_shield), None)
        if held is not None and obs.tick < self.fresh_until and held.up and held.effective >= low:
            return self._helm(obs, ship, brg - held.facing, self.combat_speed(ship, obs))
        self.fresh_shield = None
        if facing is None or facing.effective >= low:
            return None
        best = max((sh for sh in ship.shields if sh.up), key=lambda sh: sh.effective, default=None)
        if best is None or best.effective < facing.effective + 20.0:
            return None
        self._log(obs, f"shield {facing.effective:.0f}%: turning shield {best.index + 1} to {c.label}")
        self.fresh_shield = best.index
        self.fresh_until = obs.tick + int(AI_SHIELD_HOLD * obs.rules.ticks_per_cycle)
        return self._helm(obs, ship, brg - best.facing, self.combat_speed(ship, obs))


__all__ = ["AICaptain", "strength"]
