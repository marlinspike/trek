"""Decisive moments [E]: the battle slows for a breath when an enemy ship is finished, strikes her colours or
is taken, then eases back to the captain's speed.

Presentation only: the simulation runs the same ticks either way, only more of them wait for the wall clock.
`Moments.watch` is told each frame how every hostile ship we have seen stands (from the observation, the same
for every side that can see it), notices the one that has just gone, surrendered or been captured, and
`factor()` says how much to slow down right now: 1 normally, dipping to `LOW` and easing back over `HOLD` +
`EASE` seconds. Settings > Battle > Dramatic moments turns it off.
"""

from __future__ import annotations

from dataclasses import dataclass, field

LOW = 0.3           # the battle's speed at the bottom of the moment, as a share of the captain's
DIP = 0.25          # seconds to slow down
HOLD = 0.9          # seconds held there
EASE = 1.1          # seconds back up to speed
FATES = ("gone", "surrendered", "captured")


@dataclass
class Moments:
    enabled: bool = True
    seen: dict[int, str] = field(default_factory=dict)    # ship id -> how she last stood ('alive', or a fate)
    age: float = -1.0                                     # seconds into the current moment; < 0 when there is none
    last: str = ""                                        # what the last moment was, for tests and the log

    def watch(self, states: dict[int, str], dt: float) -> None:
        """`states`: each hostile ship we have seen -> 'alive', 'gone', 'surrendered' or 'captured'."""
        if self.age >= 0.0:
            self.age += dt
            if self.age > DIP + HOLD + EASE:
                self.age = -1.0
        for sid, st in states.items():
            before = self.seen.get(sid)
            if before == "alive" and st in FATES and self.enabled:
                self.age = 0.0
                self.last = st
            self.seen[sid] = st

    def factor(self) -> float:
        """How much of the captain's speed the battle runs at right now."""
        a = self.age
        if a < 0.0:
            return 1.0
        if a < DIP:
            return 1.0 - (1.0 - LOW) * _smooth(a / DIP)
        if a < DIP + HOLD:
            return LOW
        return LOW + (1.0 - LOW) * _smooth(min(1.0, (a - DIP - HOLD) / EASE))


def _smooth(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


__all__ = ["Moments"]
