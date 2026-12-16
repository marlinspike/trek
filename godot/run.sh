#!/bin/sh
# Run the Godot screen from the checkout: ./godot/run.sh [godot arguments]
#
# Godot keeps its logs, caches and settings under $HOME (on macOS, ~/Library/Application Support and
# ~/Library/Caches). The game keeps everything inside its own folder, so the screen runs with HOME pointed at
# config/godot-home instead; the game's Python side gets the real HOME back (BEGIN_REAL_HOME, see net/launcher.gd).
#
# GODOT names the Godot 4.8 binary; otherwise Godot.app in godot/ or `godot` on the PATH is used.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
TREK="$(cd "$HERE/.." && pwd)"
GODOT="${GODOT:-}"
if [ -z "$GODOT" ]; then
  if [ -x "$HERE/Godot.app/Contents/MacOS/Godot" ]; then GODOT="$HERE/Godot.app/Contents/MacOS/Godot"
  else GODOT="$(command -v godot || true)"; fi
fi
[ -n "$GODOT" ] || { echo "Set GODOT to the Godot 4.8 binary." >&2; exit 2; }
PY="${BEGIN_PYTHON:-$TREK/.venv/bin/python}"
[ -x "$PY" ] || PY=python3
# The game's own synthesised sounds as WAV files (python -m begin.tools.sounds), made again when the game's
# synthesiser has changed since they were written.
(cd "$TREK" && PYTHONPATH="$TREK/src" "$PY" -m begin.tools.sounds --if-stale --out "$HERE/sounds")
mkdir -p "$TREK/config/godot-home"
export BEGIN_REAL_HOME="$HOME"
export HOME="$TREK/config/godot-home"
[ -d "$HERE/.godot" ] || "$GODOT" --headless --path "$HERE" --import >/dev/null 2>&1
exec "$GODOT" --path "$HERE" "$@"
