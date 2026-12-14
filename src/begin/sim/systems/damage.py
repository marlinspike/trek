"""Damage resolution: shields, hull, crew, subsystems, ordnance, blasts.

Shield absorption follows Begin 1.65 [R]. Beyond the shields the default
REMAKE model [E] uses a structural hull pool and location-aware subsystem
rolls, so ships can be crippled without being destroyed and subsystem
targeting is a real mechanic. The CLASSIC_165 model reproduces 1.65's
`dealDamageToHull` for comparison and fidelity tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from ...core.angles import bearing, norm360
from ...content.schema import CollectiveRules
from ..events import HullHit, ShieldHit, SubsystemDamaged
from .. import collective
from ..rules import DamageModel
from .sensors import Assessment, assess
from ..ship import CREW_DECKS, DAMAGE_WEIGHT, TARGETABLE_GROUPS, Kind, Ship, ShipStatus, Subsystem

if TYPE_CHECKING:
    from ..world import World


class DamageKind(str, Enum):
    PHASER = "phaser"
    BLAST = "blast"          # antimatter torpedo, probe or ship explosion
    PLASMA = "plasma"
    SHIELD_BORE = "bore"     # Orion Shield Auger: x4 vs shields, never penetrates [R]


@dataclass(frozen=True, slots=True)
class Aim:
    """A deliberate attempt to hit particular subsystems."""

    selector: str     # TARGETABLE_GROUPS key or a specific subsystem sid
    accuracy: float   # 0..1 chance that each damage roll goes to the selection


def subsystems_for(ship: Ship, selector: str) -> list[Subsystem]:
    if selector == "relay":
        selector = ship.weak_point or "relay"     # [E] the system the hive hid its relay in
    kinds = TARGETABLE_GROUPS.get(selector)
    if kinds is not None:
        return [s for s in ship.subsystems() if s.kind in kinds and not s.destroyed]
    s = ship.subsystem(selector)
    return [s] if s is not None and not s.destroyed else []


def exposure(ship: Ship, sub: Subsystem, rel_bearing: float) -> float:
    """How exposed a subsystem is to a hit arriving from `rel_bearing` (0..1)."""
    px, py = sub.pos[0] / 50.0, sub.pos[1] / 50.0
    r = math.radians(rel_bearing)
    ux, uy = math.sin(r), math.cos(r)
    return max(0.0, min(1.0, 0.5 + 0.5 * (px * ux + py * uy)))


def relative_bearing_from(ship: Ship, x: float, y: float) -> float:
    """Bearing of point (x, y) seen from the ship, relative to its bow."""
    return norm360(bearing(x - ship.x, y - ship.y) - ship.course)


def apply_damage(
    world: World,
    target: Ship,
    amount: float,
    from_x: float,
    from_y: float,
    kind: DamageKind,
    attacker: int | None = None,
    aim: Aim | None = None,
    family: str = "",
) -> float:
    """Apply a hit to a ship. Returns damage that penetrated the shields.

    `family` names the weapon ("phaser", "torpedo", "harmonic", "probe"; "" for explosions and the like): a Borg
    ship adapts to what hurts her, and our tuned shields turn aside some of a Borg beam (sim/collective.py)."""
    if not target.exists or target.docked_to is not None:
        return 0.0
    att = world.ships.get(attacker) if attacker is not None else None
    raw = float(round(amount))
    factor, pierce = collective.incoming(world, target, att, family) if family else (1.0, False)
    amount = float(round(amount * factor))
    if family:
        collective.learn(world, target, att, family, raw, amount)
    if amount <= 0:
        return 0.0
    rules = world.rules
    rel = relative_bearing_from(target, from_x, from_y)
    target.reveal_time = max(target.reveal_time, rules.cloak_hit_reveal_cycles)
    if att is not None:
        att.stats.damage_dealt += amount
    target.stats.damage_taken += amount

    # ---- shields [R]
    remaining = amount
    shield = target.shield_for_bearing(rel)
    seen = assess(world, att.side, target) if att is not None and att.side != target.side else None
    if shield is not None and shield.up and not shield.destroyed and not pierce:
        capacity = target.cls.shield_strength * shield.effective / 100.0
        incoming = amount * 4.0 if kind == DamageKind.SHIELD_BORE else amount
        absorbed = min(incoming, capacity)
        loss = 1.0 + absorbed * (1.0 - target.cls.shield_absorption)
        if shield.reinforced:
            loss *= 0.5
        was_up = shield.strength > 1.0
        shield.strength = max(0.0, shield.strength - loss)
        shield.effective = min(shield.effective, shield.strength)
        shield.flash = 0.6
        target.stats.shield_damage_absorbed += absorbed
        if seen is not None:
            seen.shields[shield.index] = shield.effective
        if kind == DamageKind.SHIELD_BORE:
            world.emit(ShieldHit(world.tick, target.id, shield.index, absorbed, 0.0,
                                 was_up and shield.strength <= 1.0, attacker, shield.effective))
            return 0.0
        remaining = max(0.0, amount - absorbed)
        world.emit(ShieldHit(world.tick, target.id, shield.index, absorbed, remaining,
                             was_up and shield.strength <= 1.0, attacker, shield.effective))
    elif kind == DamageKind.SHIELD_BORE:
        return 0.0
    elif shield is not None and seen is not None and not pierce:
        seen.shields[shield.index] = 0.0      # it went straight through: that facing is down
    if remaining <= 0.0:
        return 0.0

    before = {sub.sid: sub.damage for sub in target.subsystems()} if seen is not None else None
    aimed_at = {sub.sid for sub in subsystems_for(target, aim.selector)} if seen is not None and aim is not None else set()
    if rules.damage_model == DamageModel.CLASSIC_165:
        _hull_classic(world, target, remaining, attacker)
    else:
        # no shield touched it: aimed at a hive ship, that is a strike through an opening [E]
        strike = collective.strike_rules(world, target, att) if aim is not None and remaining == amount else None
        if strike is not None and att is not None and collective.down_the_beam(target, att):
            strike = None                          # down her tractor beam: in, but no clear sight of the system
        _hull_remake(world, target, remaining, rel, attacker, aim, strike)
    if seen is not None:
        seen.hull = max(0.0, target.structure / max(1.0, target.structure_max))
        if before is not None:
            _note_systems(world, target, seen, before, aimed_at)
    return remaining


def _note_systems(world: World, ship: Ship, seen: Assessment, before: dict[str, int], aimed: set[str]) -> None:
    """What our gunners saw their blow do inside her: each system it damaged, and whether it was aimed at [E].
    The picture holds until she repairs it out of our sight; a fresh scan tells us more."""
    for sub in ship.subsystems():
        if sub.kind != Kind.SHIELD and sub.damage > before.get(sub.sid, 0):
            was = seen.systems.get(sub.sid)
            seen.systems[sub.sid] = (sub.damage, world.tick, sub.sid in aimed or (was is not None and was[2]))


def _hull_classic(world: World, ship: Ship, dmg: float, attacker: int | None) -> None:
    rng = world.rng
    ship.stats.hull_damage_taken += dmg
    if dmg >= 50.0:
        world.emit(HullHit(world.tick, ship.id, dmg, ship.crew, attacker))
        world.destroy_ship(ship, "hull breach", attacker)
        return
    d = int(dmg)
    lost = int(rng.irange(0, d) / 100.0 * ship.crew) + rng.irange(0, d // 3)
    _crew_loss(world, ship, lost, attacker)
    world.emit(HullHit(world.tick, ship.id, dmg, lost, attacker))
    if ship.status != ShipStatus.ACTIVE:
        return
    for _ in range(int(dmg / 10.0)):
        for kind, p in DAMAGE_WEIGHT.items():
            if kind == Kind.COMPUTER or not rng.chance(p):
                continue
            items = [s for s in ship.subsystems() if s.kind == kind]
            if items:
                _hit_subsystem(world, ship, rng.choice(items), False)


def _hull_remake(
    world: World, ship: Ship, dmg: float, rel: float, attacker: int | None, aim: Aim | None,
    strike: CollectiveRules | None = None,
) -> None:
    """Damage that got past the shields. `strike` is a hive's rules when this was aimed fire through an opening
    in her shields (collective.strike_rules): the gunners can see the system they want, so it is wrecked."""
    rng = world.rng
    rules = world.rules
    ship.stats.hull_damage_taken += dmg

    # armour (2.0 Armadillo) soaks hull damage before structure [R gate, E pool]
    hull_dmg = dmg
    if aim is not None:
        # precision fire goes into her systems or her crew decks, not her spine [E]
        hull_dmg *= rules.crew_deck_structure if aim.selector == CREW_DECKS else rules.aimed_structure
    if ship.armour > 0:
        soak = min(ship.armour, hull_dmg * 0.6)
        ship.armour -= soak
        hull_dmg -= soak
    ship.structure -= hull_dmg
    ship.last_hull_hit = world.tick

    frac = dmg / max(1.0, ship.structure_max)
    lost = int(round(ship.crew * frac * rng.uniform(0.4, 1.2) * rules.crew_loss_scale))

    # subsystem rolls: Begin's n = dmg/10, with the fractional part as a chance; an aimed hit that gets
    # through always has at least one go at what it was aimed at [E]
    rolls_f = dmg * rules.subsystem_rolls_per_damage
    rolls = int(rolls_f) + (1 if rng.unit() < rolls_f - int(rolls_f) else 0)
    precise = aim is not None
    if precise:
        rolls = max(1, rolls)
    if aim is not None and strike is not None:
        # a strike through an opening: the gunners can see what they are hitting [E]
        aim = Aim(aim.selector, max(aim.accuracy, strike.strike_accuracy))
        if aim.selector != CREW_DECKS:
            rolls = max(rolls, strike.strike_rolls)
    if aim is not None and aim.selector == CREW_DECKS:
        # fire aimed at life support and the crew decks: each roll that lands kills a slice of the crew [E]
        landed = sum(1 for _ in range(rolls) if rng.unit() < aim.accuracy)
        rolls -= landed
        lost += sum(int(round(ship.cls.crew * rng.uniform(*rules.crew_deck_kill))) for _ in range(landed))
        aim = None
    lost = min(lost, ship.crew)
    world.emit(HullHit(world.tick, ship.id, dmg, lost, attacker))
    _crew_loss(world, ship, lost, attacker)

    if ship.structure <= 0.0:
        world.destroy_ship(ship, "structural failure", attacker)
        return
    if ship.status != ShipStatus.ACTIVE and ship.status != ShipStatus.SURRENDERED:
        return

    targeted = subsystems_for(ship, aim.selector) if aim is not None else []
    subs = [s for s in ship.subsystems() if not s.destroyed]
    if not subs:
        return
    by_kind: dict[Kind, list[Subsystem]] = {}
    for s in subs:
        by_kind.setdefault(s.kind, []).append(s)
    for _ in range(rolls):
        if precise and (not targeted or aim is None or rng.unit() >= aim.accuracy):
            # an aimed shot that misses its mark is one stray hit, not a sweep through the ship [E]
            live = [s for s in subs if not s.destroyed]
            weights = [DAMAGE_WEIGHT[s.kind] * (0.1 + exposure(ship, s, rel)) for s in live]
            if live:
                _hit_subsystem(world, ship, _weighted(rng.unit(), live, weights), False)
            continue
        if targeted and aim is not None:
            # gunners keep after a system they have already hurt, so aimed fire knocks things out one by one
            weights = [(0.15 + exposure(ship, s, rel)) * (1.0 + s.damage / 25.0) for s in targeted]
            pick = _weighted(rng.unit(), targeted, weights)
            _hit_subsystem(world, ship, pick, True, strike.strike_damage if strike is not None else 1.0)
            if strike is not None:
                collective.struck(world, ship, pick, strike, attacker)
            targeted = [s for s in targeted if not s.destroyed]
            continue
        for kind, items in by_kind.items():
            exps = [exposure(ship, s, rel) for s in items]
            p = DAMAGE_WEIGHT[kind] * max(0.25, min(1.4, 1.6 * sum(exps) / len(exps)))
            if rng.unit() >= p:
                continue
            live = [s for s in items if not s.destroyed]
            if not live:
                continue
            weights = [0.1 + exposure(ship, s, rel) ** 2 for s in live]
            _hit_subsystem(world, ship, _weighted(rng.unit(), live, weights), False)


def _weighted(u: float, items: list[Subsystem], weights: list[float]) -> Subsystem:
    total = sum(weights)
    acc = 0.0
    x = u * total
    for s, w in zip(items, weights):
        acc += w
        if x <= acc:
            return s
    return items[-1]


def _hit_subsystem(world: World, ship: Ship, sub: Subsystem, targeted: bool, scale: float = 1.0) -> None:
    rng = world.rng
    if sub.destroyed:
        return
    amount = 5 + rng.irange(0, 25)
    if targeted:
        amount += 10
        sub.aimed_hit = True   # gunners hit what holds it together, not just its casing [E]
    amount = int(round(amount * scale))
    if sub.kind == Kind.REACTOR:
        # [R] 25% of reactor hits destroy it outright, otherwise double damage
        sub.damage = 100 if rng.chance(0.25) else min(100, sub.damage + amount * 2)
    elif sub.kind == Kind.TRANSPORTER:
        sub.damage = min(100, sub.damage + amount * 2)
    else:
        sub.damage = min(100, sub.damage + amount)
    sub.repair_progress = 0.0
    sub.on_damaged()
    if sub.kind == Kind.CLOAK:
        ship.cloaked = False
    if sub.kind == Kind.TRACTOR:
        ship.tractor_target = None
    world.emit(SubsystemDamaged(world.tick, ship.id, sub.sid, sub.label, sub.damage, sub.destroyed, targeted))
    if sub.destroyed:
        ship.stats.subsystems_disabled += 1


def _crew_loss(world: World, ship: Ship, lost: int, attacker: int | None) -> None:
    if lost <= 0:
        return
    lost = min(lost, ship.crew)
    ship.crew -= lost
    ship.stats.crew_lost += lost
    if ship.boarders > 0:
        ship.boarders = max(0, ship.boarders - world.rng.irange(0, lost))
    if 0 < ship.crew < 6 or ship.crew == 0:
        world.lose_all_hands(ship, "casualties", attacker)
