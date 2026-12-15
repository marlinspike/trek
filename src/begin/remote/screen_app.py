"""Opening the Godot screen: `begin --screen`.

The Godot screen (godot/ in the checkout) plays the game through `--serve`, starting the game itself. In the
downloadable build the game program carries the screen inside it (`screen/`: Godot's program, the screen's pack,
the game's sounds), and `begin --screen` opens it; the screen then starts the same program again as its game
server, which it finds in BEGIN_SERVER. From the checkout the same flag opens `godot/` with the Godot program
GODOT names, and the screen starts this Python.

Godot keeps its logs, caches and settings under the home folder (HOME; APPDATA and LOCALAPPDATA on Windows; the
XDG folders on Linux), and the game keeps everything inside its own folder. So the screen is opened with all of
those pointed at `godot-home` in the game's config folder, and is told what they were (BEGIN_REAL_<NAME>, and
BEGIN_REAL_UNSET for those that weren't set), so it can give the game server the real ones back
(godot/net/launcher.gd).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

SCREEN_DIR = "screen"                    # inside the downloadable build
SCREEN_NAME = "begin-screen"             # Godot's program and the screen's pack, by this name
HOME_DIR = "godot-home"                  # in the config folder: the screen's home folder
KEPT = ("HOME", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")
NO_SCREEN = ("This copy of the game has no Godot screen. From the checkout, set GODOT to the Godot 4.7 program "
             "(or put Godot.app in godot/), or run godot/run.sh.")


@dataclass(frozen=True)
class Screen:
    """Where the screen's parts are."""

    program: Path                        # Godot's program (the export template in the downloadable build)
    project: Path | None                 # the godot/ folder, from the checkout
    pack: Path | None                    # the screen's exported pack, in the downloadable build
    assets: Path                         # the game's assets (ships, fonts)
    sounds: Path                         # the game's sounds as WAV files

    def command(self, extra: list[str]) -> list[str]:
        """The command line that opens the screen; `extra` goes to the screen itself (after `--`), except what comes
        before a `--` in it, which goes to Godot. Godot's
        program finds the pack beside it by its own name (an exported Godot takes no --main-pack)."""
        where = [] if self.pack is not None else ["--path", str(self.project)]
        engine: list[str] = []
        if "--" in extra:                    # `--screen --audio-driver Dummy -- --quick=3`: Godot's, then the screen's
            cut = extra.index("--")
            engine, extra = extra[:cut], extra[cut + 1:]
        return [str(self.program), *where, *engine, *(["--", *extra] if extra else [])]


def program_name(name: str, windows: bool) -> str:
    return name + ".exe" if windows else name


def bundled(base: Path, windows: bool = sys.platform == "win32") -> Screen | None:
    """The screen packed into the downloadable build, whose files are in `base` (PyInstaller's folder)."""
    folder = base / SCREEN_DIR
    program = folder / program_name(SCREEN_NAME, windows)
    pack = folder / (SCREEN_NAME + ".pck")
    if not (program.is_file() and pack.is_file()):
        return None
    return Screen(program, None, pack, base / "begin" / "assets", folder / "sounds")


def checkout(root: Path, environ: Mapping[str, str]) -> Screen | None:
    """The screen in the checkout's godot/ folder, run by the Godot program GODOT names (or godot/Godot.app,
    or `godot` on the PATH)."""
    project = root / "godot"
    if not (project / "project.godot").is_file():
        return None
    named = environ.get("GODOT", "")
    app = project / "Godot.app" / "Contents" / "MacOS" / "Godot"
    found = named or (str(app) if app.is_file() else shutil.which("godot") or "")
    if not found or not Path(found).is_file():
        return None
    return Screen(Path(found), project, None, root / "src" / "begin" / "assets", project / "sounds")


def find(environ: Mapping[str, str] | None = None) -> Screen | None:
    """The screen this copy of the game can open, if any."""
    from ..paths import is_packaged, project_root

    env = os.environ if environ is None else environ
    base = getattr(sys, "_MEIPASS", None)
    if is_packaged() and base is not None:
        return bundled(Path(base))
    root = project_root()
    return checkout(root, env) if root is not None else None


def environment(screen: Screen, home: Path, environ: Mapping[str, str], server: str | None,
                python: str | None, windows: bool = sys.platform == "win32") -> dict[str, str]:
    """The screen's environment: `environ` with the home folders moved to `home`, what they were, the assets
    and sounds, and how to start the game (`server`, the downloadable game's program, or `python`)."""
    env = dict(environ)
    unset = [name for name in KEPT if name not in environ]
    for name in KEPT:
        env.pop("BEGIN_REAL_" + name, None)
        if name in environ:
            env["BEGIN_REAL_" + name] = environ[name]
    env["BEGIN_REAL_UNSET"] = ",".join(unset)
    env["HOME"] = str(home)
    if windows:
        env["APPDATA"] = str(home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
    else:
        env["XDG_DATA_HOME"] = str(home / ".local" / "share")
        env["XDG_CONFIG_HOME"] = str(home / ".config")
        env["XDG_CACHE_HOME"] = str(home / ".cache")
    env["BEGIN_ASSETS"] = str(screen.assets)
    env["BEGIN_SOUNDS"] = str(screen.sounds)
    env.pop("BEGIN_SERVER", None)
    if server is not None:
        env["BEGIN_SERVER"] = server
    if python is not None:
        env["BEGIN_PYTHON"] = python
    return env


def _prepare(screen: Screen, env: dict[str, str]) -> None:
    """From the checkout: write the sounds and import the project the first time, as godot/run.sh does."""
    if screen.project is None:
        return
    if not (screen.sounds / "sounds.json").is_file():
        from ..tools.sounds import write_all

        write_all(screen.sounds)
    if not (screen.project / ".godot").is_dir():
        subprocess.run([str(screen.program), "--headless", "--path", str(screen.project), "--import"], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def open_screen(extra: list[str]) -> int:
    """Open the Godot screen, which plays the game through this program; on macOS and Linux the screen takes this
    process over. Returns its exit code (2 when there is no screen to open)."""
    from ..paths import config_dir, is_packaged

    screen = find()
    if screen is None:
        print(NO_SCREEN, file=sys.stderr)
        return 2
    home = config_dir() / HOME_DIR
    home.mkdir(parents=True, exist_ok=True)
    packaged = is_packaged()
    env = environment(screen, home, os.environ, sys.executable if packaged else None,
                      None if packaged else sys.executable)
    _prepare(screen, env)
    cmd = screen.command(extra)
    if sys.platform == "win32":
        return subprocess.call(cmd, env=env)
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(cmd[0], cmd, env)
    return 0                              # not reached
