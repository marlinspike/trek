# The Godot screen

A second screen for BEGIN : TREK, built with [Godot 4.7](https://godotengine.org). It holds no game: it plays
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

## What is here

| Path | What it does |
| --- | --- |
| `net/framing.gd` | Messages on the socket: `Content-Length` header, then JSON |
| `net/changes.gd` | Rebuilds the picture from the changes the game sends, step for step as `remote/changes.py` |
| `net/game_link.gd` | Listens, starts the game with a one-time password, checks it, keeps the picture, sends requests |
| `net/launcher.gd` | Finds Python, starts it with the real home folder, makes sure it ends |
| `world/motion.gd` | Smooth movement: draws one tick behind, blending the last two pictures |
| `scenes/main.tscn` | For now, a page that proves the link by listing our ships; the battle screen replaces it |
| `tools/feed_dump.gd` | Headless: plays a battle in lockstep and writes every rebuilt picture, for `godot_check` |
| `tests/` | gdUnit4 tests of the pieces above |

## Checks

`python -m begin.tools.godot_check --godot /path/to/Godot` plays seeded battles through this screen and through
the Python client and compares every picture, step by step.

The Godot tests use gdUnit4, fetched (not kept in the repo) by `tools/fetch_gdunit.sh`:

```sh
cd godot && ./tools/fetch_gdunit.sh
GODOT_BIN=/path/to/Godot sh addons/gdUnit4/runtest.sh --headless --ignoreHeadlessMode -a res://tests
```

Neither runs in CI, which stays lint only.
