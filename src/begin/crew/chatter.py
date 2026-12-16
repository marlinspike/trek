"""Officers commenting on the battle as it happens: callouts, damage and repair reports, morale, objectives."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Iterable

from ..console.reports import morale_words
from ..core.angles import ang_dist, bearing
from ..help.coach import HelpContext
from ..sim.events import (
    ContactChanged, Event, HullHit, MoraleShift, ObjectiveEnded, PhaserFired, ProjectCompleted, ScanCompleted, ShipStatusChanged,
    SubsystemRepaired, TorpedoLaunched,
)
from ..sim.condition import picture
from ..sim.objectives import DISABLE_GROUPS
from ..sim.observation import Observation
from ..sim.ship import HULL, KIND_LABEL, Kind, Ship, Subsystem
from . import collaborations
from .borg_talk import hive_remarks
from .characters import OfficerProfile
from .station_reports import contact_name
from .utterance import Utterance

if TYPE_CHECKING:
    from .conversation import Bridge


# steps worth saying aloud as they start, how long each must last first (seconds), and the gap between callouts
CALLOUT_KINDS = ("evade", "close", "open", "fight", "bait", "salvo", "between", "phasers", "hunt", "seeker", "strike")
CALLOUT_SETTLE = {"evade": 0.0, "bait": 0.0, "salvo": 0.0, "between": 0.0, "close": 2.0, "open": 2.0, "fight": 2.0,
                  "seeker": 0.0, "strike": 0.0}
CALLOUT_GAP = 4.0
ASIDES = frozenset({"bridge_target", "bridge_torpedoes"})   # the conn talking to the bridge: log only
SPOKEN_CALLOUTS = ("evade", "bait")   # the steps said aloud; the rest are on the officers' card already, so log only
CALLOUT_REPEAT = {"bait": 20.0, "salvo": 20.0, "between": 20.0, "phasers": 30.0, "close": 10.0, "open": 10.0,
                  "fight": 15.0, "hunt": 20.0, "evade": 5.0, "seeker": 10.0, "strike": 3.0}   # seconds before the same kind of step is said again
CLOAK_REPEAT = 30.0         # seconds before a ship that cloaks again (after firing) is called again [E]
MORALE_GAP = 20.0           # seconds between remarks on the crew's spirits
REPAIR_REPORT_DAMAGE = 25   # % damage before a system is worth reporting
REPAIR_GAP = 12.0           # seconds between repair reports
QUIET_AFTER = 45.0          # seconds of calm (no enemy in sight, nothing said) before an officer talks off duty
QUIET_CHANCE = 0.08         # then, the chance each second that one does

MORALE_CAUSES = {
    ("damage", False): " after that damage", ("loss", False): " after losing a ship", ("shield", False): "",
    ("hits", True): " with every hit we land", ("kill", True): " after that kill", ("repairs", True): " as repairs come in",
    ("address", True): " after your words",
}



HULL_GRAVE = 0.5          # below this share of her hull, the engineer's hull reports turn grave


def hull_band(frac: float) -> int:
    """Which quarter of her hull the ship is in, for saying so once as she drops through it: 3 down to 75%,
    so the first scratch on a fresh hull isn't news, then 2, 1 and 0."""
    return min(3, int(4 * max(0.0, frac)))


def damage_words(worst: list[Subsystem]) -> str:
    """'reactor 7 is destroyed, and phaser bank 6 is 26% damaged' (the worst three first, then how many more)."""
    said = [f"{sub.label.lower()} {'is destroyed' if sub.destroyed else f'is {sub.damage}% damaged'}"
            for sub in worst[:3]]
    if len(worst) > 3:
        said.append(f"{len(worst) - 3} more {'is' if len(worst) == 4 else 'are'} hit")
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]

class Chatter:
    """The officers' running commentary on the battle, mixed into `Bridge`."""

    def react(self: Bridge, events: Iterable[Event], ctx: HelpContext) -> list[Utterance]:
        """Officers comment on what just happened (rate limited)."""
        s, obs = ctx.ship, ctx.obs
        if s is None or obs is None:
            return []
        for c in obs.contacts().values():
            if c.identified:
                self._names[c.id] = contact_name(obs, c.id)
        out = self._objective_reports(events, s, obs)   # asked-for work is always reported
        out.extend(self._callouts(s, obs))
        out.extend(self._repair_reports(s, obs))
        out.extend(self._cripple_reports(s, obs))
        out.extend(self._morale_remarks(events, s, obs))
        out.extend(hive_remarks(self, events, s, obs))     # the Borg: what the captain needs to decide [E]
        if not self.chatter:
            return out
        commander = self.find(s.conn) if s.conn else None
        if commander is not None and s.target is not None and s.target != self._conn_target:
            self._maybe(out, obs, "", "bridge_target", 1.0, gap=4.0, officer=commander, target=contact_name(obs, s.target))
        self._conn_target = s.target if commander is not None else None
        for ev in events:
            self._event_remark(ev, s, obs, commander, out)
        self._warnings(s, obs, out)
        self._quiet_moment(s, obs, out)
        return out

    def _quiet_moment(self: Bridge, s: Ship, obs: Observation, out: list[Utterance]) -> None:
        """No enemy in sight and nothing said for a while: now and then an officer says something off duty,
        which is where their interests show [E]. Lines come from each officer's `idle` lines; with a language
        model, an officer with interests but no such lines talks about one of them in their own words."""
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - self._last_any < QUIET_AFTER * tpc or s.target is not None or obs.threats():
            return
        if any(c.visible for c in obs.hostile_contacts()):
            return
        if self.rng.random() > QUIET_CHANCE / tpc:     # about once in QUIET_AFTER / QUIET_CHANCE seconds of calm
            return
        crew = [o for o in self.crew.officers.values() if "idle" in o.lines or (o.interests and self.llm is not None)]
        if not crew:
            return
        o = self.rng.choice(crew)
        self._last_line[o.id] = self._last_any = obs.tick
        if "idle" not in o.lines or (o.interests and self.llm is not None and self.rng.random() < 0.5):
            self._voice(o, f"(A quiet moment on the bridge, no enemy in sight. A remark about "
                           f"{self.rng.choice(o.interests)}.)", obs)
            return
        u = self._line(o, "idle")
        if u is not None and not self._voice(o, u.text, obs):
            out.append(u)

    def _event_remark(self: Bridge, ev: Event, s: Ship, obs: Observation, commander: OfficerProfile | None,
                      out: list[Utterance]) -> None:
        """An officer's remark on one event, if it is worth one."""
        if isinstance(ev, ProjectCompleted) and ev.ship_id == s.id:
            collab = collaborations.for_project(ev.project)
            striking = ev.project == "seeker" and any(o.goal == "strike" for o in s.objectives)   # she fires it herself
            if collab is not None and not striking and (ev.tube is not None or "{tube}" not in str(collab.done)):
                out.extend(self._chorus(collab.done, tube=(ev.tube or 0) + 1))
                self._last_any = obs.tick
        elif isinstance(ev, (TorpedoLaunched, PhaserFired)) and ev.ship_id == s.id and s.objectives:
            pass       # the officer working the objective says what she is firing and why
        elif isinstance(ev, TorpedoLaunched) and ev.ship_id == s.id and commander is not None:
            self._maybe(out, obs, "", "bridge_torpedoes", 0.5, gap=20.0, officer=commander)   # not every volley
        elif isinstance(ev, TorpedoLaunched) and ev.ship_id == s.id and "tactical" in s.delegated:
            self._maybe(out, obs, "tactical", "torpedoes", 0.6)
        elif isinstance(ev, PhaserFired) and ev.ship_id == s.id and "tactical" in s.delegated:
            self._maybe(out, obs, "tactical", "phasers", 0.08, gap=30.0)   # the hit lines already say it [E]
        elif isinstance(ev, ShipStatusChanged) and ev.status == "destroyed":
            c = obs.contact(ev.ship_id)
            if c is not None and not (c.side is not None and c.side == s.side):
                self._maybe(out, obs, "tactical", "enemy_destroyed", 0.9, target=contact_name(obs, ev.ship_id))
        elif isinstance(ev, HullHit) and ev.ship_id == s.id and s.structure > 0:
            frac = max(0.0, s.structure) / max(1.0, s.structure_max)
            band = hull_band(frac)
            if band < self._hull_band:
                self._hull_band = band
                eng = self.crew.officer("engineering")
                grave = frac < HULL_GRAVE and eng is not None and "hull_grave" in eng.lines
                self._maybe(out, obs, "engineering", "hull_grave" if grave else "hull", 1.0, n=round(100 * frac))
        elif isinstance(ev, ContactChanged) and ev.side == s.side and ev.acquired and ev.ship_id in self._cloaked:
            self._cloak_report(out, s, obs, ev.ship_id, cloaking=False)
        elif isinstance(ev, ContactChanged) and ev.side == s.side and ev.acquired:
            c = obs.contact(ev.ship_id)
            if c is not None and c.visible:
                self._maybe(out, obs, "science", "contact", 0.5, target=contact_name(obs, ev.ship_id))
        elif isinstance(ev, ContactChanged) and ev.side == s.side and not ev.acquired and self._is_cloaked(obs, ev.ship_id):
            self._cloak_report(out, s, obs, ev.ship_id, cloaking=True)
        elif isinstance(ev, ContactChanged) and ev.side == s.side and not ev.acquired:
            # the science officer gives the last fix, so the captain knows where to look
            c = obs.contact(ev.ship_id)
            if c is not None and not c.visible and not c.cloaked_hint:
                self._maybe(out, obs, "science", "lost", 1.0, gap=4.0, target=contact_name(obs, ev.ship_id),
                            bearing=f"{bearing(c.x - s.x, c.y - s.y):.0f}",
                            range=f"{math.hypot(c.x - s.x, c.y - s.y):,.0f}",
                            heading=f"{c.course:.0f}", warp=f"{c.warp:.1f}")
        elif isinstance(ev, ScanCompleted) and ev.ship_id == s.id:
            self._maybe(out, obs, "science", "scan", 0.7, target=contact_name(obs, ev.target_id))
        elif isinstance(ev, SubsystemRepaired) and ev.ship_id == s.id:
            self._maybe(out, obs, "engineering", "repaired", 0.3, n=ev.label)

    def _cripple_reports(self: Bridge, s: Ship, obs: Observation) -> list[Utterance]:
        """[E] The moment we knock out what matters on an enemy, the officer who cares says so, once: her engines
        (she can't run), her weapons (she can't fight), both (she is ours to decide), her sensors (blind). And the
        science officer warns when her crews bring her engines back. One remark at a time."""
        out: list[Utterance] = []
        for c in obs.hostile_contacts():
            if not (c.visible and c.identified and c.cls is not None):
                continue
            if obs.demeanour(c.id) == "headlong":
                if c.id not in self._headlong and not out:
                    self._headlong.add(c.id)
                    self._headlong_call(s, obs, c.id, out)
                continue
            self._headlong.discard(c.id)
            pic = picture(obs, c)
            if pic is None:
                continue
            now = frozenset(k for k, on in (("engines", pic.engines_out), ("weapons", pic.weapons_out),
                                            ("blind", pic.blind), ("dead", pic.dead_in_water)) if on)
            before = self._crippled.get(c.id, frozenset())
            if now == before or out:
                continue                       # one remark at a time: the next ship's waits for the next look
            self._crippled[c.id] = now
            name = contact_name(obs, c.id)
            short = name.split(" (")[0]
            fresh = now - before
            if "dead" in fresh:
                station, event, text = ("tactical", "dead_in_water",
                                        f"{short} is dead in the water, Captain: no engines, no weapons. Hail her, "
                                        "board her, or finish her.")
            elif "engines" in fresh:
                station, event, text = "tactical", "engines_out", f"{short}'s engines are down, Captain. She cannot run."
            elif "weapons" in fresh:
                station, event, text = "tactical", "weapons_out", f"{short}'s weapons are silent."
            elif "blind" in fresh:
                station, event, text = "science", "blind", f"{short} is blind: her sensors are gone."
            elif "engines" in before - now:
                station, event, text = "science", "engines_back", (f"{short} has her engines back, Captain. "
                                                                    "She can run again.")
            else:
                continue
            o = self.crew.officer(station)
            if o is None:
                continue
            u = self._line(o, event, target=name, short=short) or self._say(o, text)
            self._last_line[o.id] = self._last_any = obs.tick
            if not self._voice(o, u.text, obs):
                out.append(u)
        return out

    def _headlong_call(self: Bridge, s: Ship, obs: Observation, ship_id: int, out: list[Utterance]) -> None:
        """[E] Her captain has lost his head and is coming straight in: tactical calls the shot it gives us."""
        o = self.crew.officer("tactical")
        if o is None:
            return
        name = contact_name(obs, ship_id)
        short = name.split(" (")[0]
        c = obs.contact(ship_id)
        at_us = c is not None and ang_dist(c.course, bearing(s.x - c.x, s.y - c.y)) < 30.0
        whom = "straight at us" if at_us else "straight in"
        u = (self._line(o, "headlong", target=name, short=short)
             or self._say(o, f"{short} is coming {whom}, flat out, Captain. She's stopped evading: "
                             "a full spread will find her."))
        self._last_line[o.id] = self._last_any = obs.tick
        if not self._voice(o, u.text, obs):
            out.append(u)

    @staticmethod
    def _is_cloaked(obs: Observation, ship_id: int) -> bool:
        c = obs.contact(ship_id)
        return c is not None and not c.visible and c.cloaked_hint

    def _cloak_report(self: Bridge, out: list[Utterance], s: Ship, obs: Observation, ship_id: int, cloaking: bool) -> None:
        """[E] The science officer calls it when an enemy cloaks, with the last fix and how to find her, and when she
        shows again (she fired, was hit or lit up). A ship flickering as she fires isn't called every time."""
        o = self.crew.officer("science")
        c = obs.contact(ship_id)
        if o is None or c is None:
            return
        tpc = obs.rules.ticks_per_cycle
        said = self._cloaked.get(ship_id)
        if cloaking and said is not None and obs.tick - said < CLOAK_REPEAT * tpc:
            return
        if not cloaking and (said is None or obs.tick - self._last_line.get(o.id, -10 ** 9) < 4 * tpc):
            return
        name = contact_name(obs, ship_id)
        brg, rng = f"{bearing(c.x - s.x, c.y - s.y):.0f}", f"{math.hypot(c.x - s.x, c.y - s.y):,.0f}"
        if cloaking:
            self._cloaked[ship_id] = obs.tick
            short = name.split(" (")[0].lower()
            u = (self._line(o, "cloaked", target=name, bearing=brg, range=rng, heading=f"{c.course:.0f}", short=short)
                 or self._say(o, f"{name} has cloaked. Last fix: bearing {brg}, {rng} units, heading {c.course:.0f}. "
                                 f"Say 'find {short}' and I will hunt for it."))
        else:
            u = (self._line(o, "decloaked", target=name, bearing=brg, range=rng)
                 or self._say(o, f"{name} is visible: bearing {brg}, {rng} units."))
        self._last_line[o.id] = self._last_any = obs.tick
        if not self._voice(o, u.text, obs):
            out.append(u)

    def _warnings(self: Bridge, s: Ship, obs: Observation, out: list[Utterance]) -> None:
        """Incoming fire (when the captain is flying) and hot engines."""
        threats = len([o for o in obs.threats() if math.hypot(o.x - s.x, o.y - s.y) < 8000])
        if threats > self._threats and "helm" not in s.delegated and not s.evasive and not self.proposals_on:
            self._maybe(out, obs, "helm", "incoming", 0.5, gap=20.0)   # advice (not nagging); an officer at the helm just dodges
        self._threats = threats
        temp = max((d.temp for d in s.drives if not d.destroyed), default=0.0)
        if temp > obs.rules.temp_limit * 0.85:
            self._maybe(out, obs, "engineering", "hot", 1.0, gap=20.0)

    def _callouts(self: Bridge, s: Ship, obs: Observation) -> list[Utterance]:
        """Officers flying the ship or working an objective say what they're doing as they start each step
        [E], so the captain can follow it: "Evading two torpedoes, coming to 270 warp 6." Rate limited."""
        out: list[Utterance] = []
        tpc = obs.rules.ticks_per_cycle
        for a in self.crew.activity(obs):
            if a.kind == self._step_said.get(a.officer_id) or a.kind not in CALLOUT_KINDS:
                if a.kind not in CALLOUT_KINDS:
                    self._step_said[a.officer_id] = a.kind
                continue
            if obs.tick - a.since < CALLOUT_SETTLE.get(a.kind, 1.0) * tpc:
                continue   # wait until the step has stuck, so a helm that changes its mind doesn't chatter
            if obs.tick - self._callout_at.get(a.officer_id, -10 ** 9) < CALLOUT_GAP * tpc:
                continue
            if obs.tick - self._kind_said.get((a.officer_id, a.kind), -10 ** 9) < CALLOUT_REPEAT.get(a.kind, 0.0) * tpc:
                self._step_said[a.officer_id] = a.kind   # the same move again: once is enough for a while
                continue
            o = self.find(a.officer_id)
            if o is None:
                continue
            self._step_said[a.officer_id] = a.kind
            self._callout_at[a.officer_id] = self._kind_said[(a.officer_id, a.kind)] = obs.tick
            u = self._say(o, a.doing.rstrip(".") + ".")
            u.aside = a.kind not in SPOKEN_CALLOUTS
            out.append(u)
        out.extend(self._knockouts(s, obs))
        return out

    def _morale_remarks(self: Bridge, events: Iterable[Event], s: Ship, obs: Observation) -> list[Utterance]:
        """The first officer says when the crew's spirits shift sharply (a band of 20 points)."""
        shifts = [ev for ev in events if isinstance(ev, MoraleShift) and ev.ship_id == s.id and ev.cause != "rest"]
        if not shifts or obs.tick - self._morale_said < MORALE_GAP * obs.rules.ticks_per_cycle:
            return []
        o = self.find("spock") or self.crew.officer("science")
        if o is None:
            return []
        ev = shifts[-1]
        self._morale_said = obs.tick
        word = morale_words(ev.morale)
        why = MORALE_CAUSES.get((ev.cause, ev.rising), "")
        if ev.rising:
            text = f"Morale is rising, Captain{why}: the crew is {word} ({ev.morale:.0f})."
        else:
            text = f"Captain, the crew is {word}{why} (morale {ev.morale:.0f})."
            if ev.morale < 40 and obs.tick - s.last_address >= obs.rules.morale_address_cycles * obs.rules.ticks_per_cycle:
                text += " A word from you might steady them."
        u = self._say(o, text, "crew" if ev.rising else "caution")
        if not ev.rising:
            u.commands = ["address crew "]
        return [u]

    def _repair_reports(self: Bridge, s: Ship, obs: Observation) -> list[Utterance]:
        """Spock (or the engineer) says when systems or the hull need repairs and offers to direct the crews;
        once directing them, says where he sends them. Spoken even with chatter off, like callouts."""
        tpc = obs.rules.ticks_per_cycle
        manager = self.crew.repair_officer(s)
        if manager is not None:
            prio = s.repair_priority
            if prio != self._repair_prio and obs.tick - self._repair_said >= REPAIR_GAP * tpc / 2:
                self._repair_prio = prio
                self._repair_said = obs.tick
                where = ("the hull" if prio == HULL else f"the {KIND_LABEL[prio].lower()}s" if isinstance(prio, Kind)
                         else "every damaged system")
                return [self._say(manager, f"Repair crews to {where}.")]
            return []
        self._repair_prio = s.repair_priority
        reporter = self.find("spock") or self.crew.officer("engineering")
        if reporter is None or not s.alive:
            return []
        damaged = {sub.sid: sub for sub in s.subsystems() if sub.damage >= REPAIR_REPORT_DAMAGE}
        new = [damaged[sid] for sid in damaged if sid not in self._repair_seen]
        self._repair_seen &= set(damaged)
        hull = max(0.0, s.structure) / max(1.0, s.structure_max)
        band = hull_band(hull)
        worse_hull = band < self._repair_band
        if not new and not worse_hull:
            self._repair_band = band     # repaired back up: a later drop is news again
            return []
        if obs.tick - self._repair_said < REPAIR_GAP * tpc:
            return []
        self._repair_said = obs.tick
        self._repair_seen |= {sub.sid for sub in new}
        self._repair_band = band
        parts = []
        if new:
            worst = sorted(new, key=lambda sub: -sub.damage)
            parts.append(damage_words(worst))
        if worse_hull or hull < 0.75:
            parts.append(f"the hull is at {hull * 100:.0f}%")
        text = "Captain, " + "; ".join(parts) + ". Shall I direct the repair crews?"
        u = self._say(reporter, text)
        u.commands = [f"repair auto {reporter.id}"]
        return [u]

    def _knockouts(self: Bridge, s: Ship, obs: Observation) -> list[Utterance]:
        """'Wraith: 3 of 6 shields out.' as each scan shows another of the asked-for systems down."""
        from .objectives import group_state, label

        out: list[Utterance] = []
        for o in s.objectives:
            if o.goal != "disable":
                continue
            officer = (self.find(o.officer) if o.officer else None) or self.crew.officer("science")
            if officer is None:
                continue
            for t in o.targets:
                st = group_state(obs.contact(t), o.group)
                if st is None or st[0] == 0:
                    continue
                key = (o.group, t)
                if st[1] > self._knocked.get(key, 0) and st[1] < st[0] and key not in self._disabled_seen:
                    what = DISABLE_GROUPS.get(o.group, o.group)
                    out.append(self._say(officer, f"{label(obs, t, self.crew.names)}: {st[1]} of {st[0]} {what} out."))
                self._knocked[key] = st[1]
        return out

    def _objective_reports(self: Bridge, events: Iterable[Event], s: Ship, obs: Observation) -> list[Utterance]:
        out = self._objective_progress(s, obs)
        for ev in events:
            if not (isinstance(ev, ObjectiveEnded) and ev.ship_id == s.id and ev.outcome != "cancelled"):
                continue
            o = (self.find(ev.officer) if ev.officer else None) or self.crew.officer("science")
            if o is None:
                continue
            systems = DISABLE_GROUPS.get(ev.group, ev.group)
            names = ", ".join(self._names.get(t, f"#{t}") for t in ev.targets)
            if ev.outcome == "done" and ev.goal == "hunt":
                c = obs.contact(ev.targets[0]) if ev.targets else None
                if c is not None:
                    brg, rng = f"{bearing(c.x - s.x, c.y - s.y):.0f}", f"{math.hypot(c.x - s.x, c.y - s.y):,.0f}"
                    out.append(self._line(o, "hunt_found", target=names, bearing=brg, range=rng)
                               or self._say(o, f"Found {names}: bearing {brg}, {rng} units. She is targeted, Captain."))
                self._last_any = obs.tick
                continue
            if ev.outcome == "done" and ev.goal == "capture":
                out.append(self._line(o, "objective_captured", targets=names)
                           or self._say(o, f"{names} is ours, Captain. The boarding parties hold her."))
            elif ev.outcome == "done" and (ev.goal == "destroy" or ev.goal == "strike" and ev.group == "hull"):
                out.append(self._line(o, "objective_destroyed", targets=names)
                           or self._say(o, f"{names}: destroyed, Captain."))
            elif ev.outcome == "done":
                out.append(self._line(o, "objective_done", targets=names, systems=systems)
                           or self._say(o, f"Done, Captain: {names} has lost her {systems}." if len(ev.targets) == 1
                                        else f"Done, Captain: {names} have lost their {systems}."))
                if ev.goal == "disable":
                    out.append(self._say(o, "Holding fire on her now. Fire on her yourself, or say 'target her hull' "
                                            "or 'destroy her', to finish her.", "dim"))
            else:
                out.append(self._line(o, "objective_failed", reason=ev.reason)
                           or self._say(o, f"I can't finish that: {ev.reason}.", "caution"))
            pl = self.crew.planners.get(o.id)
            if pl is not None and pl.tally_for[:2] == (ev.goal, ev.group):
                from .objectives import summary

                out.append(self._say(o, "That took " + summary(pl, obs.tick, obs.rules.ticks_per_cycle), "dim"))
            self._last_any = obs.tick
        return out

    def _objective_progress(self: Bridge, s: Ship, obs: Observation) -> list[Utterance]:
        """Report each enemy ship as its asked-for systems go down (judged, like the officer does, by scans)."""
        from .objectives import disabled

        out: list[Utterance] = []
        for o in s.objectives:
            if o.goal != "disable":
                continue   # a ship taken out is reported as it goes
            officer = (self.find(o.officer) if o.officer else None) or self.crew.officer("science")
            if officer is None:
                continue
            gone = obs.gone()
            for t in o.targets:
                key = (o.group, t)
                if key in self._disabled_seen or not disabled(obs.contact(t), o.group, obs):
                    continue
                self._disabled_seen.add(key)
                left = [x for x in o.targets if x not in gone and not disabled(obs.contact(x), o.group, obs)]
                if not left:
                    continue   # the closing report says it
                more = f"{len(left)} to go."
                systems = DISABLE_GROUPS.get(o.group, o.group)
                out.append(self._line(officer, "objective_progress", target=contact_name(obs, t), systems=systems, left=more)
                           or self._say(officer, f"{contact_name(obs, t)}'s {systems} are down. {more}"))
        return out

    def outcome(self: Bridge, won: bool | None) -> list[Utterance]:
        o = self.crew.officer("helm") or next(iter(self.crew.officers.values()), None)
        if o is None or won is None:
            return []
        u = self._line(o, "victory" if won else "defeat")
        return [u] if u else []

    def _maybe(self: Bridge, out: list[Utterance], obs: Observation, station: str, event: str, p: float,
               gap: float = 8.0, officer: OfficerProfile | None = None, **fill: object) -> None:
        o = officer or self.crew.officer(station)
        if o is None or event not in o.lines:
            return
        tpc = obs.rules.ticks_per_cycle
        if obs.tick - self._last_line.get(o.id, -10 ** 9) < gap * tpc or obs.tick - self._last_any < 3 * tpc:
            return
        if self.rng.random() > p:
            return
        u = self._line(o, event, **fill)
        if u is not None:
            u.aside = event in ASIDES
            self._last_line[o.id] = self._last_any = obs.tick
            if not self._voice(o, u.text, obs):
                out.append(u)


__all__ = ["Chatter"]
