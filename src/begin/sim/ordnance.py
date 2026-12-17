"""In-flight ordnance: torpedoes and probes."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..content.schema import ProbeDef, TorpedoDef


@dataclass(slots=True, eq=False)
class Torpedo:
    id: int
    owner: int
    side: int
    spec: TorpedoDef
    x: float
    y: float
    course: float
    velocity: float          # warp
    prox: float
    arm: float               # cycles until armed
    fuse: float              # cycles of time fuse after arming
    strength: float          # plasma: remaining internal energy (yield scales with it)
    target: int | None = None
    salvo: int = 1
    target_subsystem: str | None = None
    detonate: bool = False   # set when a fuse or a hit triggers it
    fizzle: bool = False     # time fuse expired: removed quietly
    aim_ship: int | None = None  # [E] whose systems a point-fused blast is aimed at (no homing)
    burst_at_fuse: bool = False  # [E] fused to burst at a chosen point instead of expiring
    shot_down: bool = False      # [E] set off by a phaser beam rather than by its own fuse
    blind: int | None = None     # [E] fired at this ship while it was off our sensors: report how the shot went
    trail: list[tuple[float, float]] = field(default_factory=list)
    follow: int | None = None    # [E] a plasma-seeker: the ship whose plasma trail it flies
    follow_i: int = 0            # ... and the trail point it is making for

    @property
    def armed(self) -> bool:
        return self.arm <= 0.0

    @property
    def yield_(self) -> float:
        """Warhead energy if it detonated now [R]."""
        if not self.armed:
            return 0.0
        if self.spec.is_plasma and self.spec.max_time_fuse > 0:
            return self.spec.damage * max(0.0, min(1.0, self.strength / self.spec.max_time_fuse))
        return self.spec.damage


@dataclass(slots=True, eq=False)
class Probe:
    id: int
    owner: int
    side: int
    spec: ProbeDef
    code: str
    x: float
    y: float
    course: float
    prox: float
    arm: float
    fuse: float
    target: int | None = None
    deliberate_target: bool = False  # locked on a same-side ship on purpose
    detonate: bool = False
    remote: bool = False             # detonated on command: bypasses the arming timer [R]
    trail: list[tuple[float, float]] = field(default_factory=list)
    stop: tuple[float, float] | None = None   # [E] a sensor probe coasts to this point, then stops to listen
    listen: float = 0.0              # [E] seconds left listening there (> 0: stopped); then it goes dark
    dark: bool = False               # [E] done listening: removed quietly, no blast

    @property
    def listening(self) -> bool:
        return self.listen > 0.0

    @property
    def armed(self) -> bool:
        return self.arm <= 0.0

    @property
    def yield_(self) -> float:
        return self.spec.damage if (self.armed or self.remote or self.detonate) else 0.0
