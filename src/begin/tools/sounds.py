"""Write the game's synthesised sounds as WAV files: `python -m begin.tools.sounds [--out godot/sounds]`.

The Godot screen plays the very sounds the Pygame screen makes, so it needs them as files. This writes one mono
16-bit WAV per sound (`phaser.wav`), one per version of the sounds that have several (`phaser-b.wav`), and a
muffled far copy of the sounds heard from a distance (`blast-far.wav`, `phaser-b-far.wav`). Beside them goes
`sounds.json`, the rules for playing them, taken from the same tables the Pygame screen uses: the shortest gap
between two of the same sound, the level below which the far copy plays, which sounds duck the hum, which loop.

A player's own WAVs in config/sounds/ are not copied: the screen reads that folder itself.
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
from pathlib import Path
from typing import Any

from ..sound import synth

LOOPS = ("hum",)


def file_name(name: str, variant: str = "", far: bool = False) -> str:
    """The WAV's name for a sound, a version of it, or its muffled far copy."""
    return name + (f"-{variant}" if variant else "") + ("-far" if far else "") + ".wav"


def manifest() -> dict[str, Any]:
    """How the screen plays the sounds, from the game's own tables."""
    return {
        "rate": synth.RATE,
        "sounds": sorted(synth.SOUNDS),
        "variants": {name: sorted(versions) for name, versions in sorted(synth.VARIANTS.items())},
        "aliases": dict(sorted(synth.ALIASES.items())),
        "far": list(synth.FAR),
        "far_level": synth.FAR_LEVEL,
        "loud": list(synth.LOUD),
        "loops": list(LOOPS),
        "min_gap": dict(sorted(synth.MIN_GAP.items())),
        "hum_level": synth.HUM_LEVEL,
        "hive_heard": list(synth.HIVE_HEARD),
        "made_by": hashlib.sha256(Path(synth.__file__).read_bytes()).hexdigest()[:16],   # the synthesiser's own code
    }


def stale(out: Path) -> bool:
    """True when `out` has no sounds yet, or ones made by an older synthesiser (new sounds, changed ones)."""
    try:
        return bool(json.loads((out / "sounds.json").read_text(encoding="utf-8")) != manifest())
    except (OSError, ValueError):
        return True


def write_all(out: Path) -> list[Path]:
    """Make every sound, version and far copy, write them into `out` with sounds.json, and return the files."""
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def save(name: str, samples: array.array, variant: str = "") -> None:
        for far in (False, True) if name in synth.FAR else (False,):
            path = out / file_name(name, variant, far)
            synth.write_wav(path, synth.lowpass(samples) if far else samples)
            written.append(path)

    for name, make in sorted(synth.SOUNDS.items()):
        save(name, make())
        for variant, made in sorted(synth.VARIANTS.get(name, {}).items()):
            save(name, made(), variant)
    rules = out / "sounds.json"
    rules.write_text(json.dumps(manifest(), indent=2) + "\n", encoding="utf-8")
    written.append(rules)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m begin.tools.sounds", description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("godot/sounds"), help="folder to write into")
    parser.add_argument("--if-stale", action="store_true", help="only if the sounds there are missing or out of date")
    args = parser.parse_args(argv)
    if args.if_stale and not stale(args.out):
        return 0
    files = write_all(args.out)
    size = sum(f.stat().st_size for f in files)
    print(f"wrote {len(files)} files ({size / 1e6:.1f} MB) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
