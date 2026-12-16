"""The game's sounds, synthesised from scratch [E]: no recordings, no pygame.

Every sound is a function that returns mono 16-bit samples at RATE. The Pygame screen (ui/audio.py) plays
them; tools/sounds.py writes the same sounds as WAV files for the Godot screen, so both screens sound alike.
The tables at the bottom say how the sounds are used: which have versions, which have a muffled far copy,
which are big enough to duck the hum, and how close together the same sound may play.
"""

from __future__ import annotations

import array
import math
import random
import wave
from collections.abc import Callable
from pathlib import Path

RATE = 22050
MIN_GAP = {"phaser": 0.12, "pulse": 0.07, "launch": 0.12, "blast": 0.08, "fizzle": 0.08, "shield": 0.06,
           "breakup": 0.3, "cloak": 0.3, "alert": 6.0, "thunk": 0.12, "incoming": 0.5, "collapse": 0.15, "hull": 0.1,
           "lock": 0.2, "confirm": 0.05, "deny": 0.3, "hail_open": 0.5, "hail_close": 0.5,
           "cutter": 0.4, "hive": 2.0, "warp_engage": 2.0, "warp_arrive": 1.5}
HUM_LEVEL = 0.35       # the ship's hum, as a share of the master volume, unless settings say otherwise
CHANNELS = 16


def _env(i: int, n: int, attack: float, release: float) -> float:
    """A simple attack-release envelope over n samples (attack and release as fractions)."""
    t = i / n
    if t < attack:
        return t / attack
    return max(0.0, 1.0 - (t - attack) / max(1e-6, 1.0 - attack)) ** (1.0 / max(1e-6, release))


def _render(seconds: float, sample: Callable[[int, int, random.Random], float], peak: float = 0.6,
            seed: int = 1) -> array.array:
    """Mono 16-bit samples from a function of (index, count, rng), scaled so the loudest is `peak` (no clipping)."""
    n = int(RATE * seconds)
    rng = random.Random(seed)
    raw = [sample(i, n, rng) for i in range(n)]
    top = max((abs(v) for v in raw), default=0.0) or 1.0
    k = peak * 32767 / top
    return array.array("h", (int(v * k) for v in raw))


def _flange(x: list[float], rate: float = 0.9, lo: float = 0.0006, hi: float = 0.003, mix: float = 0.7,
            feedback: float = 0.35) -> list[float]:
    """A swept short delay mixed back in: the shimmering, jet-like comb that makes a beam sound alive."""
    buf = [0.0] * len(x)
    out = [0.0] * len(x)
    for i, v in enumerate(x):
        d = (lo + (hi - lo) * 0.5 * (1 - math.cos(math.tau * rate * i / RATE))) * RATE
        j = i - d
        k = int(j)
        late = 0.0
        if k >= 0:
            f = j - k
            late = buf[k] * (1 - f) + buf[min(k + 1, i)] * f
        buf[i] = v + feedback * late
        out[i] = v + mix * late
    return out


def _saw(phase: float, f: float, top: int = 0) -> float:
    """A band-limited sawtooth (harmonics only up to the Nyquist limit, so it doesn't alias into hiss)."""
    n = top or max(1, int(RATE / 2 / f))
    return sum(math.sin(k * phase) / k for k in range(1, n + 1))


def _square(phase: float, f: float) -> float:
    n = max(1, int(RATE / 2 / f))
    return sum(math.sin(k * phase) / k for k in range(1, n + 1, 2))


def _beam(tone: Callable[[float, random.Random], float], seconds: float = 0.7, peak: float = 0.32,
          seed: int = 1, flange: float = 0.9) -> array.array:
    """A held beam: steady pitch, a fast attack, held flat while it fires, and a quick cut-off."""
    n = int(RATE * seconds)
    rng = random.Random(seed)
    raw = []
    for i in range(n):
        t = i / RATE
        gate = min(1.0, t / 0.008) * min(1.0, (n - i) / (RATE * 0.025))
        raw.append(math.tanh(1.8 * tone(t, rng)) * gate)      # driven a little: harsh, and loud for its peak
    shimmer = _flange(raw, rate=flange)
    return _render(seconds, lambda i, _n, _r: shimmer[i], peak, seed)


def phaser_buzz() -> array.array:
    """A harsh square tone chopped seventy times a second: a hard electric buzz."""
    def tone(t: float, rng: random.Random) -> float:
        sq = _square(math.tau * 1250 * t, 1250)
        chop = 0.55 + 0.45 * math.copysign(1.0, math.sin(math.tau * 70 * t)) * min(1.0, abs(math.sin(math.tau * 70 * t)) * 6)
        return sq * chop + 0.4 * math.sin(math.tau * 625 * t) * chop + rng.uniform(-0.04, 0.04)
    return _beam(tone, seed=12, flange=1.3)


def _resonate(x: list[float], pitch: Callable[[float], float], g: float = 0.985, damp: float = 0.35) -> list[float]:
    """Feed a signal round a short, tuned delay loop: noise in, a ringing pitched tone out, like feedback."""
    y = [0.0] * len(x)
    for i, v in enumerate(x):
        d = RATE / pitch(i / RATE)
        j = i - d
        k = int(j)
        back = 0.0
        if k >= 1:
            f = j - k
            a = y[k] * (1 - f) + y[min(k + 1, i - 1)] * f
            back = (1 - damp) * a + damp * y[k - 1]       # a touch of damping in the loop: warm, not shrill
        y[i] = v + g * back
    return y


def _pink(rng: random.Random, n: int) -> list[float]:
    """Soft-edged noise (most of its energy low), the excitation for the rays."""
    b0 = b1 = b2 = 0.0
    out = []
    for _ in range(n):
        w = rng.uniform(-1, 1)
        b0 = 0.997 * b0 + 0.029 * w
        b1 = 0.985 * b1 + 0.032 * w
        b2 = 0.950 * b2 + 0.048 * w
        out.append(b0 + b1 + b2 + 0.05 * w)
    return out


def _highpass(x: list[float], f: float) -> list[float]:
    """A one-pole high-pass at f Hz."""
    k = 1 / (1 + math.tau * f / RATE)
    out = [0.0] * len(x)
    prev = y = 0.0
    for i, v in enumerate(x):
        y = k * (y + v - prev)
        prev = v
        out[i] = y
    return out


def _ray(pitches: tuple[float, ...], seconds: float = 0.9, seed: int = 31, wobble: float = 0.004,
         under: Callable[[], array.array] | None = None, peak: float = 0.34) -> array.array:
    """A ray: noise fed round tuned feedback loops so it sings at a steady pitch and sizzles, held, then cut."""
    n = int(RATE * seconds)
    rng = random.Random(seed)
    src = _highpass(_highpass(_pink(rng, n), 400), 400)      # nothing low to feed the loop: it sings, not booms
    mix = [0.0] * n
    for k, f0 in enumerate(pitches):
        rate = 5.5 + 1.3 * k
        def pitch(t: float, f0: float = f0, rate: float = rate) -> float:
            return f0 * (1 + wobble * math.sin(math.tau * rate * t))      # the faint waver of a live beam
        loop = _resonate(src, pitch)
        for i in range(n):
            mix[i] += loop[i]
    mix = _highpass(mix, 300)
    top = max(abs(v) for v in mix) or 1.0
    hp = prev = 0.0
    out = []
    bed = list(under()) if under is not None else []
    bed_top = max((abs(v) for v in bed), default=1) or 1
    for i in range(n):
        t = i / RATE
        v = math.tanh(2.2 * mix[i] / top)                    # driven: the edge of a beam cutting the air
        hp = 0.97 * (hp + v - prev)                          # take out the rumble, keep the sizzle
        prev = v
        gate = min(1.0, t / 0.01) * min(1.0, (n - i) / (RATE * 0.04))
        sizzle = rng.uniform(-1, 1) * 0.06 * (0.6 + 0.4 * math.sin(math.tau * 37 * t))
        bedv = 0.45 * bed[i] / bed_top if i < len(bed) else 0.0
        out.append((hp + sizzle + bedv) * gate)
    return _render(seconds, lambda i, _n, _r: out[i], peak, seed)


def phaser_a() -> array.array:
    """A singing ray: one tuned feedback loop, steady and piercing, with a fine sizzle."""
    return _ray((1180.0,), seed=31)


def phaser_b() -> array.array:
    """A brighter ray: two loops a hair apart, so it shimmers as it beats, higher and thinner."""
    return _ray((1480.0, 1491.0), seed=32, wobble=0.003)


def phaser_c() -> array.array:
    """The ray over the buzz you liked: the singing loop on top, version d's buzz underneath."""
    return _ray((990.0, 1485.0), seed=33, under=phaser_buzz)


def _comb_tail(x: list[float], wet: float = 0.5) -> list[float]:
    """A short, airy room: three feedback combs (29, 37 and 43 ms) blended under the dry sound."""
    out = list(x)
    for ms, fb in ((0.029, 0.6), (0.037, 0.57), (0.043, 0.54)):
        d = int(ms * RATE)
        y = [0.0] * len(x)
        for i, v in enumerate(x):
            y[i] = v + (fb * y[i - d] if i >= d else 0.0)
            out[i] += wet / 3 * (y[i] - v)
    return out


def _torpedo(seconds: float, thump: tuple[float, float, float], sweep: tuple[float, float, float],
             damp: float, seed: int, drop: tuple[float, float, float] | None = None, peak: float = 0.5) -> array.array:
    """A launch: a low thump, a noise whoosh through a resonant filter whose pitch falls away, and a short tail.

    thump = (start Hz, end Hz, decay), sweep = (start Hz, end Hz, seconds), drop = an optional falling tone like thump.
    """
    n = int(RATE * seconds)
    rng = random.Random(seed)
    low = band = hiss = 0.0
    ph = ph2 = 0.0
    raw = []
    for i in range(n):
        t = i / RATE
        f0 = thump[0] * (thump[1] / thump[0]) ** min(1.0, t / 0.25)
        ph += math.tau * f0 / RATE
        out = math.sin(ph) * math.exp(-t * thump[2]) * min(1.0, t / 0.003) * 1.4
        u = min(1.0, t / sweep[2])
        fc = sweep[0] * (sweep[1] / sweep[0]) ** u
        k = 2 * math.sin(math.pi * min(fc, RATE / 6) / RATE)
        hiss = 0.55 * hiss + 0.45 * rng.uniform(-1, 1)          # take the fizz off the noise: air, not static
        high = hiss * 1.6 - low - damp * band
        band += k * high
        low += k * band
        whoosh = min(1.0, t / 0.012) * math.exp(-t * 3.2) * (1.0 if t < sweep[2] else math.exp(-(t - sweep[2]) * 12))
        out += band * whoosh * 1.1
        if drop is not None:
            f2 = drop[0] * (drop[1] / drop[0]) ** min(1.0, t / 0.35)
            ph2 += math.tau * f2 / RATE
            out += (math.sin(ph2) + 0.3 * math.sin(2 * ph2)) * math.exp(-t * drop[2]) * min(1.0, t / 0.005) * 0.7
        raw.append(out)
    room = _comb_tail(raw)
    return _render(seconds, lambda i, _n, _r: room[i], peak, seed)


def launch_thoom() -> array.array:
    """"Thoom": a deep thump under a whoosh that falls from bright to dull."""
    return _torpedo(0.9, (90, 45, 9), (2500, 400, 0.45), 0.5, seed=21)


def _pulse(seconds: float, f0: float, f1: float, fall: float, seed: int, thoom: float = 0.0,
           charge: float = 0.0, peak: float = 0.5) -> array.array:
    """An energy pulse: a bright pitched burst that drops away fast (f0 to f1 over `fall` seconds), rung through a
    tuned loop so it sings, with a short room behind it. `thoom` lays the launch thump underneath; `charge`
    gives it a quick rising wind-up first."""
    n = int(RATE * seconds)
    rng = random.Random(seed)
    ph = 0.0
    burst = []
    pitch_at: list[float] = []
    for i in range(n):
        t = i / RATE
        if t < charge:
            f = f1 * (f0 / f1) ** (t / charge)              # winding up to the release
            amp = 0.35 * t / charge
        else:
            u = t - charge
            f = f0 * (f1 / f0) ** min(1.0, u / fall)
            amp = min(1.0, u / 0.003) * math.exp(-u * 7.5)
        pitch_at.append(f)
        ph += math.tau * f / RATE
        tone = _saw(ph, f) * 0.6 + math.sin(ph) * 0.6
        burst.append((math.tanh(1.6 * tone) + rng.uniform(-0.5, 0.5) * math.exp(-t * 30)) * amp)
    rung = _resonate([v * 0.2 for v in burst], lambda t: pitch_at[min(n - 1, int(t * RATE))], g=0.9, damp=0.4)
    top = max(abs(v) for v in rung) or 1.0
    btop = max(abs(v) for v in burst) or 1.0
    raw = [0.6 * burst[i] / btop + 0.7 * rung[i] / top for i in range(n)]
    if thoom:
        base = list(launch_thoom())
        bt = max(abs(v) for v in base) or 1
        for i in range(min(n, len(base))):
            raw[i] += thoom * base[i] / bt
    room = _comb_tail(raw, wet=0.6)
    return _render(seconds, lambda i, _n, _r: room[i], peak, seed)


def launch_a() -> array.array:
    """A pulse: a bright burst that drops from high to low in a quarter second and rings away."""
    return _pulse(0.75, 1900, 260, 0.25, seed=41)


def launch_b() -> array.array:
    """A heavier pulse: a quick wind-up, then the release, deeper, with the thump you liked under it."""
    return _pulse(0.85, 1400, 180, 0.3, seed=42, thoom=0.55, charge=0.07)


def launch_c() -> array.array:
    """A short, sharp pulse: higher and quicker, more of a crack."""
    return _pulse(0.6, 2600, 420, 0.16, seed=43)


VARIANTS: dict[str, dict[str, Callable[[], array.array]]] = {
    "phaser": {"a": phaser_a, "b": phaser_b, "c": phaser_c, "d": phaser_buzz},
    "launch": {"a": launch_a, "b": launch_b, "c": launch_c, "d": launch_thoom},
}
ALIASES = {"torpedo": "launch"}       # config/sounds/torpedo.wav is the launch sound


def phaser() -> array.array:
    return phaser_buzz()          # the captain's pick so far (version d)


def launch() -> array.array:
    return launch_thoom()         # the captain's pick so far (version d)


def pulse() -> array.array:
    """Three quick buzzing bolts: a disruptor."""
    def s(i: int, n: int, _: random.Random) -> float:
        t = i / RATE
        bolt = (i * 3 // n)
        local = (i - bolt * n / 3) / (n / 3)
        tone = math.copysign(1.0, math.sin(math.tau * (520 - 60 * bolt) * t)) * 0.35 + math.sin(math.tau * 260 * t) * 0.4
        return tone * max(0.0, 1 - local) ** 2 * (1 - 0.25 * bolt)
    return _render(0.3, s, 0.3, seed=2)


def blast(seconds: float = 0.9, depth: float = 0.97, seed: int = 4, peak: float = 0.55) -> array.array:
    """Rumbling noise that dies away: a warhead going off. Longer and deeper for a ship."""
    state = [0.0, 0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        state[0] = state[0] * depth + rng.uniform(-1, 1) * (1 - depth)
        state[1] = state[1] * depth + state[0] * (1 - depth)
        crack = rng.uniform(-1, 1) * max(0.0, 1 - i / (n * 0.04)) * 0.4
        return (state[0] * 9 + state[1] * 30 + crack) * _env(i, n, 0.01, 2.2)
    return _render(seconds, s, peak, seed=seed)


def fizzle() -> array.array:
    """A short dull pop: a round shot down."""
    state = [0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        state[0] = state[0] * 0.8 + rng.uniform(-1, 1) * 0.2
        return state[0] * 2.2 * _env(i, n, 0.01, 2.5)
    return _render(0.18, s, 0.28, seed=5)


def shield() -> array.array:
    """A bright, wavering ring: a shield turning a blow."""
    def s(i: int, n: int, _: random.Random) -> float:
        t = i / RATE
        wob = 1 + 0.02 * math.sin(math.tau * 30 * t)
        return (math.sin(math.tau * 880 * wob * t) * 0.5 + math.sin(math.tau * 1320 * wob * t) * 0.3) * _env(i, n, 0.02, 1.6)
    return _render(0.25, s, 0.22, seed=6)


def cloak() -> array.array:
    """A rising, airy sweep: a cloak engaging or dropping."""
    state = [0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        t = i / RATE
        state[0] = state[0] * 0.6 + rng.uniform(-1, 1) * 0.4
        f = 300 + 900 * (i / n)
        return (math.sin(math.tau * f * t) * 0.3 + state[0] * 0.25) * math.sin(math.pi * i / n)
    return _render(0.7, s, 0.26, seed=7)


def cutter() -> array.array:
    """A Borg cutting beam: a low, even grind under a thin whine that never quite settles."""
    lp = [0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        t = i / RATE
        lp[0] += 0.08 * (rng.uniform(-1, 1) - lp[0])
        grind = _saw(t * 73.0, 73.0, 6) * 0.35 * (0.8 + 0.2 * math.sin(math.tau * 9.0 * t))
        whine = math.sin(math.tau * (1180 + 40 * math.sin(math.tau * 0.7 * t)) * t) * 0.12
        return (grind + whine + lp[0] * 0.3) * min(1.0, i / 900, (n - i) / 3000)
    return _render(1.3, s, 0.3, seed=41)


def hive() -> array.array:
    """The hive at work (drones aboard, a ship taken): many low voices in one, felt more than heard."""
    def s(i: int, n: int, _: random.Random) -> float:
        t = i / RATE
        chord = sum(math.sin(math.tau * f * t + k) for k, f in enumerate((61.0, 61.7, 92.0, 122.6, 183.3)))
        return chord * 0.2 * (0.7 + 0.3 * math.sin(math.tau * 3.0 * t)) * math.sin(math.pi * i / n)
    return _render(1.6, s, 0.34, seed=43)


def alert() -> array.array:
    """Red alert [E]: a two-tone whoop, rising then falling, sounded three times and then left alone."""
    whoop = 0.62
    phase = [0.0]

    def s(i: int, n: int, _: random.Random) -> float:
        t = i / RATE
        k = (t % whoop) / whoop                          # where we are in this whoop
        if t // whoop >= 3 or k > 0.82:
            return 0.0
        u = k / 0.82
        f = 420 + 380 * math.sin(math.pi * min(1.0, u * 1.15) / 2) ** 1.3 - (90 * max(0.0, u - 0.8) / 0.2)
        phase[0] += math.tau * f / RATE
        tone = math.sin(phase[0]) * 0.6 + math.sin(2 * phase[0]) * 0.22 + math.sin(3 * phase[0]) * 0.08
        return tone * min(1.0, u * 25) * min(1.0, (1 - u) * 12) * (1.0 - 0.15 * (t // whoop))
    return _render(whoop * 3, s, 0.26, seed=8)


def thunk() -> array.array:
    """A torpedo tube firing [E]: a short, heavy mechanical knock under the launch sound."""
    state = [0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        t = i / RATE
        state[0] = state[0] * 0.55 + rng.uniform(-1, 1) * 0.45
        knock = math.sin(math.tau * (95 - 40 * t / 0.2) * t) * math.exp(-t * 26)
        click = state[0] * math.exp(-t * 160) * 0.8
        return knock + click
    return _render(0.2, s, 0.42, seed=12)


def incoming() -> array.array:
    """An enemy torpedo bearing down [E]: a rising, rushing whoosh that swells as it closes."""
    lp = [0.0, 0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        u = i / n
        cut = 0.04 + 0.28 * u * u                        # the rush brightens as it closes
        lp[0] += cut * (rng.uniform(-1, 1) - lp[0])
        lp[1] += cut * (lp[0] - lp[1])
        hiss = (lp[0] - lp[1]) * 3.0
        whine = math.sin(math.tau * (300 + 700 * u * u) * i / RATE) * 0.18
        return (hiss + whine) * u ** 1.6 * min(1.0, (1 - u) * 14)
    return _render(1.1, s, 0.3, seed=13)


def collapse() -> array.array:
    """A shield facing giving way [E]: a falling electric tone breaking up into crackle."""
    phase = [0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        u = i / n
        f = 900 * (1 - u) ** 1.8 + 120
        phase[0] += math.tau * f / RATE
        tone = math.sin(phase[0]) * 0.5 * (1 - u)
        crackle = (rng.uniform(-1, 1) if rng.random() < 0.08 + 0.3 * u else 0.0) * 0.7 * (1 - u) ** 0.7
        return (tone + crackle) * min(1.0, i / (RATE * 0.005))
    return _render(0.55, s, 0.3, seed=14)


def hull_hit() -> array.array:
    """A blow reaching the hull [E]: a metallic crunch over a low boom."""
    lp = [0.0]
    parts = ((183.0, 1.0, 9.0), (427.0, 0.7, 13.0), (683.0, 0.5, 17.0), (1151.0, 0.35, 24.0))   # inharmonic: metal

    def s(i: int, n: int, rng: random.Random) -> float:
        t = i / RATE
        lp[0] += 0.08 * (rng.uniform(-1, 1) - lp[0])
        metal = sum(a * math.sin(math.tau * f * t) * math.exp(-t * d) for f, a, d in parts) * 0.35
        crunch = lp[0] * 4.0 * math.exp(-t * 11)
        boom = math.sin(math.tau * (62 - 20 * t) * t) * math.exp(-t * 5) * 0.9
        return (metal + crunch + boom) * min(1.0, i / (RATE * 0.003))
    return _render(0.6, s, 0.5, seed=15)


def _chirp(notes: tuple[tuple[float, float], ...], peak: float, seed: int, glide: float = 0.0) -> array.array:
    """Short clean tones one after another: (frequency, seconds) each, optionally bending up by `glide`."""
    total = sum(d for _, d in notes)
    edges: list[tuple[float, float, float]] = []
    t0 = 0.0
    for f, d in notes:
        edges.append((t0, t0 + d, f))
        t0 += d
    phase = [0.0]

    def s(i: int, n: int, _: random.Random) -> float:
        t = i / RATE
        for a, b, f in edges:
            if a <= t < b:
                u = (t - a) / (b - a)
                phase[0] += math.tau * f * (1 + glide * u) / RATE
                return (math.sin(phase[0]) * 0.8 + math.sin(2 * phase[0]) * 0.12) * min(1.0, u * 30) * (1 - u) ** 1.2
        return 0.0
    return _render(total, s, peak, seed=seed)


def lock() -> array.array:
    """A target locked [E]: a clean rising pair of notes."""
    return _chirp(((1320.0, 0.06), (1760.0, 0.09)), 0.16, 16)


def confirm() -> array.array:
    """An order taken [E]: one soft chirp that lifts at the end."""
    return _chirp(((990.0, 0.07),), 0.12, 17, glide=0.12)


def deny() -> array.array:
    """'Unable to comply' [E]: a low double tone."""
    return _chirp(((330.0, 0.1), (0.0, 0.04), (330.0, 0.12)), 0.16, 18)


def _whistle(f0: float, f1: float, seed: int) -> array.array:
    phase = [0.0]

    def s(i: int, n: int, _: random.Random) -> float:
        u = i / n
        f = f0 + (f1 - f0) * (0.5 - 0.5 * math.cos(math.pi * u)) + 14 * math.sin(math.tau * 9 * i / RATE)
        phase[0] += math.tau * f / RATE
        return (math.sin(phase[0]) * 0.75 + math.sin(2 * phase[0]) * 0.1) * math.sin(math.pi * u) ** 0.6
    return _render(0.32, s, 0.16, seed=seed)


def hail_open() -> array.array:
    """A channel opening [E]: a short rising whistle."""
    return _whistle(620.0, 1480.0, 19)


def hail_close() -> array.array:
    """A channel closing [E]: the same whistle, falling."""
    return _whistle(1480.0, 620.0, 20)


HUM_SECONDS = 2.0      # the hum's loop: every partial fits a whole number of cycles in it, so it never clicks


def hum() -> array.array:
    """The ship herself [E]: a low engine drone, looped quietly under everything while the battle runs."""
    lp = [0.0, 0.0]

    def s(i: int, n: int, rng: random.Random) -> float:
        t = i / RATE
        lp[0] += 0.01 * (rng.uniform(-1, 1) - lp[0])
        lp[1] += 0.01 * (lp[0] - lp[1])
        beat = 1 + 0.12 * math.sin(math.tau * 1.0 * t)        # one slow swell per second (two per loop)
        drone = (math.sin(math.tau * 55 * t) * 0.55 + math.sin(math.tau * 110 * t) * 0.3
                 + math.sin(math.tau * 165.5 * t) * 0.08) * beat
        edge = min(1.0, i / 2000, (n - i) / 2000)            # the rumble's ends meet softly
        return drone + lp[1] * 22 * edge
    return _render(HUM_SECONDS, s, 0.5, seed=21)


def lowpass(samples: array.array, k: float = 0.18) -> array.array:
    """A dull, distant copy of a sound: a one-pole low-pass filter over it."""
    out = array.array("h", bytes(2 * len(samples)))
    y = 0.0
    for i, v in enumerate(samples):
        y += k * (v - y)
        out[i] = int(y)
    return out


def _svf_noise(rng: random.Random, n: int, cutoff: Callable[[float], float], damp: float) -> list[float]:
    """Noise through a resonant band-pass whose centre follows `cutoff(seconds)`: wind, rush, roar."""
    low = band = hiss = 0.0
    out = []
    for i in range(n):
        fc = cutoff(i / RATE)
        k = 2 * math.sin(math.pi * min(fc, RATE / 6) / RATE)
        hiss = 0.5 * hiss + 0.5 * rng.uniform(-1, 1)
        high = hiss - low - damp * band
        band += k * high
        low += k * band
        out.append(band)
    return out


WARP_JUMP = 1.9        # seconds into warp_engage when the ship leaps away (the warp scene's flash lines up with it)


def warp_engage() -> array.array:
    """Going to warp: the warp engines' hum climbs and thickens, a bright whine rises over it, and at the leap a deep
    boom with a rush of air that falls away into a shimmering tail."""
    seconds = 3.4
    n = int(RATE * seconds)
    rng = random.Random(71)
    rush = _svf_noise(rng, n, lambda t: 300 + 3200 * min(1.0, max(0.0, (t - WARP_JUMP + 0.15) / 0.25)) *
                      math.exp(-max(0.0, t - WARP_JUMP) * 4.5), 0.12)
    raw = []
    ph = [0.0, 0.0, 0.0, 0.0]
    for i in range(n):
        t = i / RATE
        build = min(1.0, t / WARP_JUMP) ** 1.6
        after = max(0.0, t - WARP_JUMP)
        hum_f = 62 + 70 * build
        ph[0] += math.tau * hum_f / RATE
        ph[1] += math.tau * hum_f * 1.503 / RATE
        swell = (0.25 + 0.75 * build) * (1.0 if t < WARP_JUMP else math.exp(-after * 3.5))
        out = (math.sin(ph[0]) * 0.6 + math.sin(ph[1]) * 0.3 + math.sin(2 * ph[0]) * 0.2) * swell
        whine_f = 380 * (1 + 4.5 * build ** 2)
        ph[2] += math.tau * whine_f / RATE
        whine = (math.sin(ph[2]) + 0.35 * math.sin(2 * ph[2] + 0.4)) * 0.22 * build ** 2
        out += whine * (1.0 if t < WARP_JUMP else math.exp(-after * 9))
        if t >= WARP_JUMP:                                  # the leap: a falling boom under the rush
            ph[3] += math.tau * (70 * math.exp(-after * 2.0) + 28) / RATE
            out += math.sin(ph[3]) * 1.5 * math.exp(-after * 2.6) * min(1.0, after / 0.01)
        out += rush[i] * 0.9 * (min(1.0, max(0.0, (t - WARP_JUMP + 0.3) / 0.3)) * math.exp(-after * 3.8) + 0.04 * build)
        raw.append(out)
    wide = _flange(raw, rate=0.6, mix=0.5)
    room = _comb_tail(wide, 0.45)
    edge = int(0.05 * RATE)
    return _render(seconds, lambda i, n_, _r: room[i] * min(1.0, (n_ - i) / edge), 0.7, 71)


def warp_arrive() -> array.array:
    """Dropping out of warp: a rush that falls from high to low as the ship pours out of the streak, a soft boom
    under it, and the engines' hum settling."""
    seconds = 2.0
    n = int(RATE * seconds)
    rng = random.Random(73)
    rush = _svf_noise(rng, n, lambda t: 220 + 3400 * math.exp(-t * 4.5), 0.12)
    raw = []
    ph = [0.0, 0.0]
    for i in range(n):
        t = i / RATE
        ph[0] += math.tau * (55 + 90 * math.exp(-t * 4.0)) / RATE
        out = math.sin(ph[0]) * 1.2 * math.exp(-t * 2.8) * min(1.0, t / 0.01)
        ph[1] += math.tau * 110 / RATE
        out += math.sin(ph[1]) * 0.18 * min(1.0, t / 0.4) * math.exp(-max(0.0, t - 0.8) * 2.5)
        out += rush[i] * 1.0 * min(1.0, t / 0.02) * math.exp(-t * 3.2)
        raw.append(out)
    room = _comb_tail(_flange(raw, rate=0.8, mix=0.4), 0.4)
    edge = int(0.05 * RATE)
    return _render(seconds, lambda i, n_, _r: room[i] * min(1.0, (n_ - i) / edge), 0.6, 73)


SOUNDS: dict[str, Callable[[], array.array]] = {
    "phaser": phaser, "pulse": pulse, "launch": launch, "blast": blast, "fizzle": fizzle, "shield": shield,
    "breakup": lambda: blast(1.8, 0.985, seed=9, peak=0.75), "cloak": cloak, "alert": alert,
    "thunk": thunk, "incoming": incoming, "collapse": collapse, "hull": hull_hit, "lock": lock, "confirm": confirm,
    "deny": deny, "hail_open": hail_open, "hail_close": hail_close, "hum": hum, "cutter": cutter, "hive": hive,
    "warp_engage": warp_engage, "warp_arrive": warp_arrive,
}
FAR = ("phaser", "pulse", "cutter", "launch", "blast", "fizzle", "shield", "hull", "breakup", "collapse")   # have a muffled copy
FAR_LEVEL = 0.45       # below this level a sound is heard muffled, as from far off
HIVE_HEARD = ("beamed", "assimilated")   # hive moments with a sound of their own
LOUD = ("blast", "breakup", "hull", "warp_engage", "warp_arrive")   # big moments: the ship's hum ducks under them


_made: dict[tuple[str, str, bool], bytes] = {}


def _samples(name: str, stereo: bool, variant: str = "", far: bool = False) -> bytes:
    """A sound's samples, made once per run (a fraction of a second each). `variant` picks a, b or c where there are
    versions; `far` gives the muffled copy heard from a distance."""
    key = (name + ("~" if far else ""), variant, stereo)
    if key not in _made:
        make = VARIANTS.get(name, {}).get(variant, SOUNDS[name])
        mono = make()
        if far:
            mono = lowpass(mono)
        if stereo:
            both = array.array("h", bytes(4 * len(mono)))
            both[0::2] = mono
            both[1::2] = mono
            mono = both
        _made[key] = mono.tobytes()
    return _made[key]


def own_sounds(folder: Path | None) -> dict[str, Path]:
    """The player's own WAV files in config/sounds/, by sound name (torpedo.wav counts as the launch)."""
    out: dict[str, Path] = {}
    if folder is None or not folder.is_dir():
        return out
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() in (".wav", ".ogg"):
            name = ALIASES.get(f.stem.lower(), f.stem.lower())
            if name in SOUNDS:
                out[name] = f
    return out


def write_wav(path: Path, samples: array.array) -> None:
    """Save mono 16-bit samples as a WAV file (to listen to the versions outside the game)."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
