# The Godot screen

A second screen for BEGIN : TREK, built with [Godot 4.8](https://godotengine.org). It holds no game: it plays
the Python game through `python -m begin --serve`, exactly as `docs/protocol/README.md` describes, so everything
the officers say and decide stays in one place. The Pygame window remains the game's release until the switch at
the end of phase 4 of the plan.

## Running it

```sh
GODOT=/path/to/Godot ./godot/run.sh
```

`run.sh` starts Godot with `HOME` pointed at `config/godot-home`, because Godot keeps its logs, caches and
settings under the home folder and the game keeps everything inside its own. The game's Python side, started by
the screen from the checkout's `.venv`, gets the real home folder back. `BEGIN_PYTHON` names a different Python.
On its first run it also writes the game's sounds into `godot/sounds/` (`python -m begin.tools.sounds`).

It opens a quick battle; arguments after `--` choose another and drive it for filming and testing:

```sh
./godot/run.sh -- --preset=dreadnought-duel                 # a preset; --quick=7 a quick battle
./godot/run.sh -- --quick=3 --auto --again --minutes=60 --report=soak.json   # the soak: officers fight, back to back
```

The report has the frame times (and every frame over 100 ms, with when it came), the calm counters, and once a
minute Godot's memory with its object, resource, node and orphan-node counts.

```sh
./godot/run.sh --write-movie clip.png --fixed-fps 60 -- --lockstep --skip=20 --script="0:run;25:fire phasers"
```

The battle screen keeps the Pygame screen's keys: Space pauses, `[` and `]` change speed, Enter or `/` opens the
order line (Tab completes, Up and Down recall), Y and N answer a proposal, 1 to 4 pick an officer's choice, the
wheel zooms, M mutes.

`python -m begin --screen` opens the same screen from the game's side (GODOT naming the Godot program), with the
same home-folder rule; whatever follows `--screen` goes to the screen (`--screen --preset=fleet-action`), except what comes before a `--`,
which goes to Godot (`--screen --audio-driver Dummy -- --quick=3`).

## If the game stops

Should the game's Python side stop in the middle of a battle (a crash, or the process killed), the screen starts it
again with `--resume`, up to three times a battle. The game marks its journal (`config/logs/journal-*.jsonl`) every
second of play, so it replays the battle to where it was and carries on, at most a second behind; the log says
"The game stopped unexpectedly. Picking the battle up where it left off…". `--script="10:crash"` stops it on purpose
for the pressure test.

## The downloadable build

`python packaging/build_screen.py --godot GODOT --templates TEMPLATES` builds the game with this screen inside it:
`dist/Begin Godot/` (Windows and Linux) or `dist/Begin Godot.app` (macOS). It exports the screen's pack
(`export_presets.cfg`; only the pack, which needs no export templates), takes Godot's program for the computer it
runs on from the export templates (Godot's `.tpz`, or a folder of its files), writes the sounds, and runs PyInstaller
on `packaging/screen.spec`. Opened, the game program opens the screen (`begin --screen`), which starts the same
program again as its game server (BEGIN_SERVER); the ship art and fonts come from the game's own files
(BEGIN_ASSETS, BEGIN_SOUNDS). Godot's logs and caches go to `godot-home` in the `Begin config` folder beside the
program, and the game's settings and journals sit beside them, so nothing lands in the home folder.

## Speaking orders

Hold Right Alt (Option on a Mac; `voice key` changes it), say the order and let go: the pill by the log shows the
level while it listens and "Hearing…" while the game's speech engine works. The recording, 16 kHz mono, goes to
the game, which hears it with the engine the Voice settings choose (the same as the Pygame screen's), and the words
run exactly as if typed, with `heard: "…"` in the log. Words the game can't make sense of wait in the order line to
be fixed. The officers' voices are off by default; `speak on` turns them on, and the game speaks them (Piper's
voices it sends here to play). M hushes them too. `speak ...` and `voice ...` work as on the Pygame screen; `voice
test` listens for three seconds. The first time, macOS asks whether the game may use the microphone.

For the pressure test, `--script="4:hear order.wav"` sends a recording as if the mic had heard it (any rate,
mono or stereo, goes through the mic's own conversion), and the report lists what each was heard as, whether the
game understood it, and how long it took.

## The calm rules

The screen is meant for thinking. `world/director.gd` lets only one big moment (a ship breaking up, a shield giving
way, a heavy blast) fill the screen at a time, for as long as it plays, and draws any other meanwhile small; sizes and sounds fall off
toward the map's edges exactly as the Pygame screen's sounds do; nothing is drawn brighter than a glow cap; the
camera never shakes; and when the battle pauses or the captain starts typing, everything still playing ends
within half a second and the nebula stops drifting. Engine glow is steady, and a torpedo bursting on a shield is
a flash and a ripple round the bubble, not a fireball.

## What is here

| Path | What it does |
| --- | --- |
| `net/framing.gd` | Messages on the socket: `Content-Length` header, then JSON |
| `net/changes.gd` | Rebuilds the picture from the changes the game sends, step for step as `remote/changes.py` |
| `net/game_link.gd` | Listens, starts the game with a one-time password, checks it, keeps the picture, sends requests |
| `net/launcher.gd` | Finds the game (the downloadable game's program, or Python), starts it with the real home folders, makes sure it ends |
| `world/motion.gd` | Smooth movement: draws one tick behind, blending the last two pictures |
| `world/view.gd` | Where the map looks: follows our ship, frames the nearest enemy, eases in for a knife fight |
| `world/map.gd` | The tactical map: grid, ships (baked art close up, hull silhouettes far off), wakes, shields, names, ordnance |
| `world/effects.gd` | Beams, shield hits and ripples, blows to the hull, blasts, ships breaking up, in added light |
| `world/director.gd` | The calm rules, and the counters the pressure test reads |
| `world/art.gd` | The ships' baked sprites, read from `src/begin/assets/ships`, sized as the Pygame map sizes them |
| `ui/look.gd` | The game's colours, log tones and fonts (`src/begin/assets/fonts`) |
| `hud/` | The bridge log, the order line with its preview, the proposal card, the words across the top |
| `sound/sounds.gd` | The game's synthesised sounds, played by the Pygame screen's rules |
| `voice/` | Push to talk: the mic (`mic.gd`), 16 kHz WAVs (`wav.gd`), and the game's voice notices (`voice_link.gd`) |
| `shaders/` | The nebula, the shield bubble, the blast ring |
| `scenes/battle.tscn` | The battle screen, putting the rest together |
| `export_presets.cfg` | How the screen's pack is exported for the downloadable build |
| `tools/feed_dump.gd` | Headless: plays a battle in lockstep and writes every rebuilt picture, for `godot_check` |
| `tests/` | gdUnit4 tests of the pieces above |

The ships' art, the fonts and the sounds are the game's own files, read at run time, so both screens always
look and sound alike.

## Checks

`python -m begin.tools.godot_check --godot /path/to/Godot` plays seeded battles through this screen and through
the Python client and compares every picture, step by step.

The Godot tests use gdUnit4, fetched (not kept in the repo) by `tools/fetch_gdunit.sh`:

```sh
cd godot && ./tools/fetch_gdunit.sh
GODOT_BIN=/path/to/Godot sh addons/gdUnit4/runtest.sh --headless --ignoreHeadlessMode -a res://tests
```

Neither runs in CI, which stays lint only.
