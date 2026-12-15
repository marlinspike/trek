"""Are spoken orders heard as well through the Godot screen as on the Pygame screen? `python -m begin.tools.voice_check` [E].

The same orders, spoken by the computer, are heard two ways:

- as on the Pygame screen (ui/battle/voice.py): a 16 kHz mono recording, as SDL records it, goes to the speech
  engine the Voice settings choose, with the battle's names as hints, and the words are checked with
  `understood`, as `spoken` does before running them;
- through the Godot screen, run headless: a 48 kHz stereo recording, as Godot's microphone gives it, goes through
  the screen's own conversion (godot/voice/wav.gd) and `voice.hear` to the game server, which hears it with the
  same engine; the screen asks `orders.understood` and runs it (`--script="hear file.wav"`).

For each order the report says what each way heard, whether the game understood it, and whether the order that
would run is the one meant (the parser's orders for the words heard, against those for the words spoken). The
battle plays in a throwaway folder (BEGIN_HOME); the captain's own Voice settings and speech helper or models are
used read-only, so the engine is the one they play with.

    python -m begin.tools.voice_check --godot /path/to/Godot --out voice-check

On a Mac the orders are spoken with `say` and converted with `afconvert`; elsewhere give `--wavs` a folder that
already has `p-N.wav` (16 kHz mono) and `g-N.wav` (any rate) for each order in ORDERS.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ORDERS = (
    "red alert", "shields up", "fire phasers", "fire torpedoes", "warp 6", "full stop", "come about",
    "hard to port", "target the closest", "status report", "damage report", "evasive maneuvers", "hail them",
    "scan the target", "set course 090", "Mr. Sulu, warp 4", "yellow alert", "come to heading 270", "all stop",
    "number one, you have the conn",
)
GAP = 6.0                  # battle seconds between recordings in the Godot run
GODOT_PROJECT = Path(__file__).resolve().parents[3] / "godot"
TREK = GODOT_PROJECT.parent


def speak(folder: Path, voice: str) -> None:
    """Each order spoken by the computer, as the Pygame mic records it (p-N) and as Godot's does (g-N)."""
    for i, order in enumerate(ORDERS):
        aiff = folder / f"o-{i}.aiff"
        for attempt in range(3):              # `say` now and then hangs on its first use: give it a moment, then again
            try:
                subprocess.run(["say", "-v", voice, "-o", str(aiff), order], check=True, timeout=30)
                break
            except subprocess.TimeoutExpired:
                if attempt == 2:
                    raise
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(folder / f"p-{i}.wav")],
                       check=True)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@48000", "-c", "2", str(aiff), str(folder / f"g-{i}.wav")],
                       check=True)


def home_for(real: Path, home: Path) -> None:
    """A throwaway home with the captain's Voice settings and their speech helper and models (read-only)."""
    home.mkdir(parents=True, exist_ok=True)
    settings: dict[str, Any] = {}
    with_real = real / "settings.json"
    if with_real.is_file():
        try:
            voice = json.loads(with_real.read_text(encoding="utf-8")).get("voice")
            if isinstance(voice, dict):
                settings["voice"] = voice
        except (OSError, ValueError):
            pass
    (home / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    if (real / "voice").is_dir() and not (home / "voice").exists():
        (home / "voice").symlink_to(real / "voice", target_is_directory=True)


def orders_of(session: Any, text: str) -> list[Any]:
    """What the words would do: the parser's orders and screen actions, or the report they show. Words the console
    hands to an officer ("Mr. Sulu, warp 4") have no preview: for those, the words themselves, plainly spelt."""
    from ..remote.values import plain

    res = session.preview(text)
    if res is not None and not res.error and (res.commands or res.actions or res.display):
        return [plain(c) for c in res.commands] + [plain(x) for x in res.actions] + list(res.display)
    words = ["mr" if w == "mister" else w for w in "".join(ch for ch in text.lower() if ch.isalnum() or ch == " ").split()]
    return ["words", *words] if session.understood(text) is None and words else []


def meant(session: Any, heard: str, order: str) -> bool:
    """The words heard do what the words spoken do (and something at all: an error or silence never passes)."""
    want = orders_of(session, order)
    return bool(heard) and not heard.startswith("(error") and bool(want) and orders_of(session, heard) == want


def pygame_way(folder: Path) -> list[dict[str, Any]]:
    """As the Pygame screen hears an order (ui/battle/voice.py `_hear` and `spoken`)."""
    from ..remote.server import open_battle
    from ..remote.voice import hints
    from ..settings import Settings
    from ..voice.engines import VoiceError, make_engine
    from ..voice.heard import as_typed
    from ..voice.settings import VoiceSettings

    session = open_battle({"quick": 3, "difficulty": "captain"})
    engine = make_engine(VoiceSettings.from_dict(Settings.load().voice))
    names = hints(session)
    out = []
    for i, order in enumerate(ORDERS):
        began = time.monotonic()
        try:
            text = as_typed(engine.transcribe((folder / f"p-{i}.wav").read_bytes(), names)).strip()
        except VoiceError as e:
            text = f"(error: {e})"
        took = time.monotonic() - began
        problem = session.understood(text) if text else "nothing heard"
        out.append({"order": order, "text": text, "understood": problem is None, "problem": problem,
                    "seconds": round(took, 2), "meant": meant(session, text, order)})
    session.close()
    return out


def godot_way(godot: str, folder: Path, env: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Through the Godot screen, headless, in lockstep: each recording sent as its mic would send it."""
    from ..remote.server import open_battle

    script = ["0:run"] + [f"{2 + i * GAP:g}:hear {folder / f'g-{i}.wav'}" for i in range(len(ORDERS))]
    report = folder / "godot-report.json"
    run_env = {**env, "BEGIN_REAL_HOME": env.get("HOME", ""), "HOME": str(TREK / "config" / "godot-home")}
    (TREK / "config" / "godot-home").mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [godot, "--headless", "--path", str(GODOT_PROJECT), "--", "--lockstep", "--quick=3", f"--python={sys.executable}",
         f"--report={report}", f"--quit-after={2 + len(ORDERS) * GAP + 4:g}", "--script=" + ";".join(script)],
        env=run_env, capture_output=True, text=True, timeout=1800)
    (folder / "godot.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    data = json.loads(report.read_text(encoding="utf-8"))
    by_file = {e.get("file"): e for e in data.get("voice", [])}
    session = open_battle({"quick": 3, "difficulty": "captain"})
    out = []
    for i, order in enumerate(ORDERS):
        e = by_file.get(f"g-{i}.wav", {})
        text = str(e.get("text", "")) if e.get("kind") != "error" else f"(error: {e.get('text')})"
        out.append({"order": order, "text": text, "understood": bool(e.get("understood", False)),
                    "problem": e.get("problem"), "seconds": e.get("engine_s"), "round_trip": e.get("round_trip_s"),
                    "meant": bool(e) and meant(session, text, order)})
    session.close()
    return out, {k: data.get(k) for k in ("tick", "ended", "frame_ms_median", "voice_lines")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m begin.tools.voice_check", description=__doc__.split("\n")[0])
    ap.add_argument("--godot", default=os.environ.get("GODOT", "godot"), help="the Godot 4.7 binary")
    ap.add_argument("--out", type=Path, default=None, help="folder for the recordings and the report")
    ap.add_argument("--voice", default="Samantha", help="the macOS voice that speaks the orders")
    ap.add_argument("--wavs", type=Path, default=None, help="recordings made elsewhere (p-N.wav and g-N.wav)")
    ap.add_argument("--build-helper", action="store_true",
                    help="on a Mac with no speech helper yet, build it in the captain's config/voice/ first (macOS "
                         "then asks once whether it may recognise speech), so every run uses that one")
    a = ap.parse_args(argv)
    from ..paths import config_dir
    from ..voice.engines import MacSpeech

    real = config_dir()
    if a.build_helper and sys.platform == "darwin" and not MacSpeech().helper().is_file():
        MacSpeech().build()                          # into the captain's config/voice/, kept for the game itself
        print(f"voice_check: built the speech helper in {MacSpeech().helper().parent}")
    out = a.out or Path(tempfile.mkdtemp(prefix="voice-check-"))
    out.mkdir(parents=True, exist_ok=True)
    if a.wavs is not None:
        for f in a.wavs.glob("*.wav"):
            shutil.copy(f, out / f.name)
    elif shutil.which("say") and shutil.which("afconvert"):
        speak(out, a.voice)
    else:
        print("voice_check: no `say` here: give --wavs a folder of recordings", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="voice-check-home-") as tmp:
        home = Path(tmp)
        home_for(real, home)
        os.environ["BEGIN_HOME"] = str(home)
        env = {**os.environ}
        pygame = pygame_way(out)
        godot, run = godot_way(a.godot, out, env)
    rows = []
    for p, g in zip(pygame, godot):
        rows.append({"order": p["order"], "pygame": p, "godot": g, "same_words": p["text"] == g["text"]})
    summary = {
        "orders": len(ORDERS),
        "pygame_understood": sum(r["pygame"]["understood"] for r in rows),
        "godot_understood": sum(r["godot"]["understood"] for r in rows),
        "pygame_meant": sum(r["pygame"]["meant"] for r in rows),
        "godot_meant": sum(r["godot"]["meant"] for r in rows),
        "same_words": sum(r["same_words"] for r in rows),
        "godot_run": run,
    }
    summary["engine_errors"] = sum(r["pygame"]["text"].startswith("(error") for r in rows) + \
        sum(r["godot"]["text"].startswith("(error") for r in rows)
    (out / "voice-check.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    for r in rows:
        print(f"{r['order']!r:36} pygame {r['pygame']['text']!r:36} {'ok' if r['pygame']['meant'] else '--'}  "
              f"godot {r['godot']['text']!r:36} {'ok' if r['godot']['meant'] else '--'}")
    print(f"voice_check: the order meant ran {summary['pygame_meant']}/{len(ORDERS)} on the Pygame way and "
          f"{summary['godot_meant']}/{len(ORDERS)} through Godot; same words {summary['same_words']}/{len(ORDERS)}. "
          f"Report: {out / 'voice-check.json'}")
    if summary["engine_errors"]:
        print(f"voice_check: the engine failed {summary['engine_errors']} times: no result", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
