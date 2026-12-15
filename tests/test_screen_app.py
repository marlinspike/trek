"""Opening the Godot screen (`begin --screen`): where its parts are found and the environment it gets."""

from __future__ import annotations

from pathlib import Path

from begin.remote import screen_app
from begin.remote.screen_app import Screen, bundled, checkout, environment


def _bundle(base: Path, windows: bool = False) -> None:
    folder = base / "screen"
    (folder / "sounds").mkdir(parents=True)
    (folder / ("begin-screen.exe" if windows else "begin-screen")).write_bytes(b"godot")
    (folder / "begin-screen.pck").write_bytes(b"pack")


def test_the_downloadable_build_opens_the_screen_packed_inside_it(tmp_path: Path) -> None:
    assert bundled(tmp_path) is None
    _bundle(tmp_path)
    s = bundled(tmp_path, windows=False)
    assert s is not None
    assert s.program == tmp_path / "screen" / "begin-screen"
    assert s.assets == tmp_path / "begin" / "assets"
    assert s.sounds == tmp_path / "screen" / "sounds"
    # an exported Godot finds its pack beside it by name and refuses --main-pack
    assert s.command([]) == [str(s.program)]
    assert s.command(["--quick=3"]) == [str(s.program), "--", "--quick=3"]
    assert s.command(["--audio-driver", "Dummy", "--", "--quick=3"]) == [str(s.program), "--audio-driver", "Dummy",
                                                                         "--", "--quick=3"]


def test_windows_looks_for_the_exe(tmp_path: Path) -> None:
    _bundle(tmp_path, windows=True)
    assert bundled(tmp_path, windows=False) is None
    s = bundled(tmp_path, windows=True)
    assert s is not None and s.program.name == "begin-screen.exe"


def test_the_checkout_opens_godot_with_the_program_godot_names(tmp_path: Path) -> None:
    godot_dir = tmp_path / "godot"
    godot_dir.mkdir()
    assert checkout(tmp_path, {"GODOT": "/nowhere"}) is None       # no project.godot: not a checkout
    (godot_dir / "project.godot").write_text("")
    godot = tmp_path / "godot-program"           # not "Godot": macOS disks ignore case, and godot/ is here
    godot.write_bytes(b"")
    assert checkout(tmp_path, {"GODOT": str(tmp_path / "missing")}) is None
    s = checkout(tmp_path, {"GODOT": str(godot)})
    assert s is not None
    assert s.command(["--preset=fleet-action"]) == [str(godot), "--path", str(tmp_path / "godot"), "--",
                                                    "--preset=fleet-action"]
    assert s.assets == tmp_path / "src" / "begin" / "assets"
    assert s.sounds == tmp_path / "godot" / "sounds"


def _screen(tmp_path: Path) -> Screen:
    return Screen(tmp_path / "g", None, tmp_path / "g.pck", tmp_path / "assets", tmp_path / "sounds")


def test_the_screen_keeps_its_files_in_the_games_folder_and_hands_the_game_the_real_ones(tmp_path: Path) -> None:
    home = tmp_path / "config" / "godot-home"
    before = {"HOME": "/Users/someone", "PATH": "/bin", "XDG_CACHE_HOME": "/c", "BEGIN_REAL_HOME": "stale"}
    env = environment(_screen(tmp_path), home, before, server="/apps/Begin", python=None, windows=False)
    assert env["HOME"] == str(home)
    assert env["XDG_DATA_HOME"] == str(home / ".local" / "share")
    assert env["XDG_CONFIG_HOME"] == str(home / ".config")
    assert env["XDG_CACHE_HOME"] == str(home / ".cache")
    assert env["BEGIN_REAL_HOME"] == "/Users/someone"
    assert env["BEGIN_REAL_XDG_CACHE_HOME"] == "/c"
    assert set(env["BEGIN_REAL_UNSET"].split(",")) == {"APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"}
    assert env["BEGIN_SERVER"] == "/apps/Begin" and "BEGIN_PYTHON" not in env
    assert env["BEGIN_ASSETS"] == str(tmp_path / "assets") and env["BEGIN_SOUNDS"] == str(tmp_path / "sounds")
    assert env["PATH"] == "/bin"
    assert before["HOME"] == "/Users/someone"           # the game's own environment is left alone


def test_on_windows_appdata_moves_too(tmp_path: Path) -> None:
    home = tmp_path / "h"
    env = environment(_screen(tmp_path), home, {"APPDATA": "C:/r", "USERPROFILE": "C:/u", "BEGIN_SERVER": "old"},
                      server=None, python="C:/py.exe", windows=True)
    assert env["APPDATA"] == str(home / "AppData" / "Roaming")
    assert env["LOCALAPPDATA"] == str(home / "AppData" / "Local")
    assert env["BEGIN_REAL_APPDATA"] == "C:/r"
    assert "LOCALAPPDATA" in env["BEGIN_REAL_UNSET"].split(",")
    assert "XDG_DATA_HOME" not in env
    assert "BEGIN_SERVER" not in env and env["BEGIN_PYTHON"] == "C:/py.exe"


def test_with_no_screen_the_game_says_how_to_get_one(monkeypatch, capsys) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(screen_app, "find", lambda environ=None: None)
    assert screen_app.open_screen([]) == 2
    assert "GODOT" in capsys.readouterr().err


def test_begin_screen_hands_everything_after_it_to_the_screen(monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    from begin import __main__

    seen: list[list[str]] = []
    monkeypatch.setenv("BEGIN_HOME", str(tmp_path))
    monkeypatch.setattr(screen_app, "open_screen", lambda extra: seen.append(extra) or 0)
    assert __main__.main(["--screen", "--audio-driver", "Dummy", "--", "--quick=3", "--lockstep"]) == 0
    assert __main__.main(["--screen"]) == 0
    assert seen == [["--audio-driver", "Dummy", "--", "--quick=3", "--lockstep"], []]
