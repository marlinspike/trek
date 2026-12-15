"""Build the game with the Godot screen: `python packaging/build_screen.py --godot GODOT --templates TPZ`.

1. exports the screen's pack from godot/ (`--export-pack`; Godot's export templates aren't needed for that),
2. takes Godot's program for this computer out of the export templates (the .tpz Godot publishes, or a folder of
   its files): linux_release.<arch>, windows_release_x86_64.exe, or the macOS one from macos.zip,
3. writes the game's sounds (begin.tools.sounds),
4. runs PyInstaller on packaging/screen.spec, which puts all three in `screen/` inside the game.

The result is dist/Begin Godot/ (Windows and Linux) or dist/Begin Godot.app (macOS). Godot runs with its home
folder inside build/, so the build leaves nothing in the home folder either.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRESETS = {"linux": "Linux", "darwin": "macOS", "win32": "Windows"}


def template_member() -> str:
    """The export template this computer runs, as named inside the templates."""
    if sys.platform == "darwin":
        return "macos.zip"
    if sys.platform == "win32":
        return "windows_release_x86_64.exe"
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    return f"linux_release.{arch}"


def read_template(templates: Path, member: str) -> bytes:
    if templates.is_dir():
        return (templates / member).read_bytes()
    with zipfile.ZipFile(templates) as z:
        return z.read(f"templates/{member}")


def godot_program(templates: Path, out: Path) -> None:
    """Godot's program, from the templates, written to `out`."""
    data = read_template(templates, template_member())
    if sys.platform == "darwin":                 # a whole template app: only its program is wanted
        zipped = out.with_suffix(".zip")
        zipped.write_bytes(data)
        arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
        with zipfile.ZipFile(zipped) as z:          # 4.8 ships one program per chip; 4.7 shipped one for both
            names = set(z.namelist())
            for name in (f"godot_macos_release.{arch}", "godot_macos_release.universal"):
                if f"macos_template.app/Contents/MacOS/{name}" in names:
                    data = z.read(f"macos_template.app/Contents/MacOS/{name}")
                    break
            else:
                raise SystemExit(f"no macOS {arch} program in the templates")
        zipped.unlink()
    out.write_bytes(data)
    out.chmod(out.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def export_pack(godot: str, out: Path, home: Path) -> None:
    env = dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / "share"), XDG_CONFIG_HOME=str(home / "config"),
               XDG_CACHE_HOME=str(home / "cache"), APPDATA=str(home / "AppData"), LOCALAPPDATA=str(home / "Local"))
    project = ROOT / "godot"
    subprocess.run([godot, "--headless", "--path", str(project), "--import"], env=env, check=True)
    subprocess.run([godot, "--headless", "--path", str(project), "--export-pack", PRESETS[sys.platform], str(out)],
                   env=env, check=True)
    if not out.is_file():
        raise SystemExit(f"Godot didn't write {out}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--godot", default=os.environ.get("GODOT"), help="the Godot 4.8 program (the editor)")
    ap.add_argument("--templates", type=Path, required=True,
                    help="Godot's export templates: the .tpz file, or a folder of its files")
    ap.add_argument("--stage", type=Path, default=ROOT / "build" / "screen-stage")
    args = ap.parse_args(argv)
    if not args.godot:
        ap.error("name the Godot program with --godot or GODOT")
    sys.path.insert(0, str(ROOT / "src"))
    from begin.tools.sounds import write_all

    stage: Path = args.stage
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "sounds").mkdir(parents=True)
    export_pack(args.godot, stage / "begin-screen.pck", ROOT / "build" / "godot-home")
    godot_program(args.templates, stage / ("begin-screen.exe" if sys.platform == "win32" else "begin-screen"))
    write_all(stage / "sounds")
    env = dict(os.environ, BEGIN_SCREEN_STAGE=str(stage))
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(ROOT / "packaging" / "screen.spec")],
                   cwd=ROOT, env=env, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
