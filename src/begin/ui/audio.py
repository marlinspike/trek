"""Synthesised sound: every effect is generated at start-up from original synthesis [E].

Sounds follow what the player can see: a beam, a launch, a blast, a shield
taking a hit, a ship breaking up, a cloak engaging. Each is panned to where it
happened on the map and quieter the farther it is from the middle of the view.
They are kept soft and short, a little under the battle rather than over it,
and the same kind of sound never stacks more than a few deep.

Each sound has a job: a blow landing, a shield giving way, a torpedo closing, an order taken. Blows from
a phaser wait until the beam lands; sounds off at the edge of the view are muffled as well as quieter;
and a quiet engine hum loops under the battle, ducking under big blasts (`hum` in settings.json).

Volume comes from `volume` in config/settings.json (0 to 1); M mutes. The phaser
and the torpedo launch come in four versions each (`sounds` in settings.json
picks one), and a WAV of the player's own in config/sounds/ replaces any sound. Without
an audio device (a server, the tests) everything here quietly does nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pygame

from ..sim.events import Detonation, Event, HiveEvent, HullHit, PhaserFired, ShieldHit, TorpedoLaunched
from ..sound.synth import (  # noqa: F401  (re-exported: tests and older callers read them from here)
    ALIASES,
    CHANNELS,
    FAR,
    FAR_LEVEL,
    HIVE_HEARD,
    HUM_LEVEL,
    HUM_SECONDS,
    LOUD,
    MIN_GAP,
    RATE,
    SOUNDS,
    VARIANTS,
    _samples,
    launch_b,
    lowpass,
    own_sounds,
    write_wav,
)


class Audio:
    """The battle's sound. Does nothing at all when there is no audio device.

    `choice` picks a version of a sound that has several ({"phaser": "b"}); a WAV of the player's own in
    `folder` (config/sounds/phaser.wav, torpedo.wav, ...) replaces the made one outright. `hum` is the ship's
    engine drone as a share of the volume (0 turns it off).
    """

    focus: float = 0.0     # 0..1 while the captain gives an order in tactical focus: the battle steps back

    def __init__(self, volume: float = 0.6, muted: bool = False, choice: dict[str, str] | None = None,
                 folder: Path | None = None, hum: float = HUM_LEVEL) -> None:
        self.volume = max(0.0, min(1.0, float(volume)))
        self.muted = muted
        self.hum = max(0.0, min(1.0, float(hum)))
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self._last: dict[str, float] = {}
        self._later: list[tuple[float, str, float, float]] = []    # (when, sound, pan, level)
        self._hum_ch: pygame.mixer.Channel | None = None
        self._duck = 0.0              # when the last big moment was: the hum dips under it
        self._drive = 0.0             # how hard the engines are working, 0..1
        self.problems: list[str] = []
        picks = {ALIASES.get(k, k): str(v).strip().lower() for k, v in (choice or {}).items()}
        self.choice = {k: v for k, v in picks.items() if v in VARIANTS.get(k, {})}
        self._stereo = False
        self.own: dict[str, Path] = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 2, 512)
            pygame.mixer.set_num_channels(CHANNELS)
            try:
                pygame.mixer.set_reserved(1)                  # channel 0 keeps the hum
            except pygame.error:
                pass
            init = pygame.mixer.get_init()
            self._stereo = stereo = init is not None and init[2] == 2
            for name in SOUNDS:
                self.sounds[name] = pygame.mixer.Sound(buffer=_samples(name, stereo, self.choice.get(name, "")))
            for name in FAR:
                self.sounds[name + "~"] = pygame.mixer.Sound(buffer=_samples(name, stereo, self.choice.get(name, ""), far=True))
        except (pygame.error, OSError, TypeError):
            self.sounds = {}       # no device: a silent battle
            return
        for name, path in own_sounds(folder).items():
            try:
                self.sounds[name] = pygame.mixer.Sound(str(path))
                self.sounds.pop(name + "~", None)          # their own sound is heard as it is
                self.own[name] = path
            except (pygame.error, OSError) as e:
                self.problems.append(f"{path.name}: {e}")

    def choose(self, name: str, variant: str) -> None:
        """Switch to another version of a sound (phaser or launch: a, b or c). A WAV of the player's own still wins."""
        name = ALIASES.get(name, name)
        if variant not in VARIANTS.get(name, {}):
            return
        self.choice[name] = variant
        if self.available and name not in self.own:
            if name in FAR:
                self.sounds[name + "~"] = pygame.mixer.Sound(buffer=_samples(name, self._stereo, variant, far=True))
            self.sounds[name] = pygame.mixer.Sound(buffer=_samples(name, self._stereo, variant))

    def settings(self) -> dict[str, str]:
        """The versions chosen, as settings.json keeps them ("torpedo" for the launch)."""
        back = {v: k for k, v in ALIASES.items()}
        return {back.get(k, k): v for k, v in sorted(self.choice.items())}

    @property
    def available(self) -> bool:
        return bool(self.sounds)

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.muted and self.available:
            pygame.mixer.stop()
            self._hum_ch = None
            self._later.clear()
        return self.muted

    def play(self, name: str, now: float, pan: float = 0.0, level: float = 1.0, delay: float = 0.0) -> None:
        """pan -1 (left) .. 1 (right); level 0..1 before the master volume; `delay` seconds from now."""
        if delay > 0.005:
            if self.available and not self.muted:
                self._later.append((now + delay, name, pan, level))
            return
        snd = self.sounds.get(name)
        if snd is None or self.muted or self.volume <= 0 or level <= 0.02:
            return
        if now - self._last.get(name, -99.0) < MIN_GAP.get(name, 0.05):
            return
        if level < FAR_LEVEL and name + "~" in self.sounds:   # far off: duller as well as quieter
            snd = self.sounds[name + "~"]
            level = min(1.0, level * 1.3)
        ch = pygame.mixer.find_channel()
        if ch is None:
            return
        self._last[name] = now
        if name in LOUD and level > 0.5:
            self._duck = now
        v = self.volume * level * (1.0 - 0.45 * self.focus)
        ch.set_volume(v * min(1.0, 1 - pan), v * min(1.0, 1 + pan))
        ch.play(snd)

    def tick(self, now: float, drive: float | None = None, running: bool = True) -> None:
        """Every frame: play what was waiting for its moment, and keep the ship's hum going (or quiet)."""
        if not self.available:
            return
        if self._later:
            due = [x for x in self._later if x[0] <= now]
            if due:
                self._later = [x for x in self._later if x[0] > now]
                for _, name, pan, level in due:
                    self.play(name, now, pan, level)
        if drive is not None:
            self._drive = max(0.0, min(1.0, drive))
        want = 0.0
        if running and not self.muted and self.hum > 0 and "hum" in self.sounds:
            dip = min(1.0, max(0.0, now - self._duck) / 1.2)          # ducks under a blast, then swells back
            want = self.volume * self.hum * (0.55 + 0.45 * self._drive) * (0.35 + 0.65 * dip) * (1.0 - 0.4 * self.focus)
        if want <= 0.002:
            if self._hum_ch is not None:
                self._hum_ch.fadeout(400)
                self._hum_ch = None
            return
        if self._hum_ch is None or not self._hum_ch.get_busy():
            try:
                self._hum_ch = pygame.mixer.Channel(0)
                self._hum_ch.play(self.sounds["hum"], loops=-1, fade_ms=800)
            except pygame.error:
                self._hum_ch = None
                return
        self._hum_ch.set_volume(want)

    def stop(self) -> None:
        """The battle is over: let the hum die away and drop anything still waiting."""
        self._later.clear()
        if self._hum_ch is not None:
            self._hum_ch.fadeout(600)
            self._hum_ch = None

    def events(self, events: list[Event], now: float, place: Callable[[float, float], tuple[float, float] | None],
               visible: set[int], styles: Callable[[int], str], where: Callable[[int], tuple[float, float] | None],
               landing: dict[tuple[int, int], float] | None = None) -> None:
        """Play what the player can see happen. `place` gives (pan, level) for a map point, None if far off.
        `landing` says how long each phaser shot takes to land, so its blow is heard when it gets there."""
        if not self.available or self.muted:
            return
        landing = landing or {}
        for ev in events:
            spot: tuple[float, float] | None = None
            name = ""
            weight = 1.0
            wait = 0.0
            extra = ""
            if isinstance(ev, PhaserFired) and ev.ship_id in visible:
                style = styles(ev.ship_id)
                name, spot = (style if style in ("pulse", "cutter") else "phaser"), ev.origin
                weight = 0.3 if ev.defensive else 0.55 + 0.45 * max(0.0, min(1.0, getattr(ev, "power", 1.0)))
            elif isinstance(ev, HiveEvent) and ev.kind in HIVE_HEARD:
                name, spot = "hive", where(ev.target if ev.kind == "beamed" and ev.target is not None else ev.ship_id)
            elif isinstance(ev, TorpedoLaunched) and ev.ship_id in visible:
                name, spot, extra = "launch", where(ev.ship_id), "thunk"
            elif isinstance(ev, Detonation):
                name = "fizzle" if ev.cause == "intercepted" else "breakup" if ev.source in ("ship", "destruct") else "blast"
                spot = (ev.x, ev.y)
            elif isinstance(ev, ShieldHit) and ev.ship_id in visible:
                name, spot = ("collapse" if ev.collapsed else "shield"), where(ev.ship_id)
                weight = 0.6 + 0.4 * max(0.0, min(1.0, ev.strength / 100.0)) if not ev.collapsed else 1.0
                wait = landing.get((ev.attacker, ev.ship_id), 0.0) if ev.attacker is not None else 0.0
            elif isinstance(ev, HullHit) and ev.ship_id in visible and ev.amount > 0:
                name, spot = "hull", where(ev.ship_id)
                weight = 0.45 + 0.55 * min(1.0, ev.amount / 30.0)
                wait = landing.get((ev.attacker, ev.ship_id), 0.0) if ev.attacker is not None else 0.0
            if not name or spot is None:
                continue
            heard = place(*spot)
            if heard is not None:
                pan, level = heard
                self.play(name, now, pan, level * weight, delay=wait)
                if extra:
                    self.play(extra, now, pan, level * 0.8)


__all__ = ["ALIASES", "Audio", "SOUNDS", "VARIANTS", "own_sounds", "write_wav"]
