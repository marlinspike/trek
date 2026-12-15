# PyInstaller recipe for the game with the Godot screen: run `python packaging/build_screen.py`, which exports the
# screen first and then runs this with BEGIN_SCREEN_STAGE naming what it made.
#
# One folder, not one file: the game program, Python's files, and `screen/` (Godot's program, the screen's pack,
# the game's sounds). macOS gets "Begin Godot.app". Opened by itself the program opens the screen
# (packaging/screen_launcher.py), which starts the same program as its game server; Godot's logs and caches go to
# "godot-home" in the "Begin config" folder beside the program, as the Pygame build's settings do (begin.paths).
# ruff: noqa
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
STAGE = Path(os.environ["BEGIN_SCREEN_STAGE"]).resolve()
NAME = "Begin Godot"
PROGRAM = "begin-screen.exe" if sys.platform == "win32" else "begin-screen"

datas = collect_data_files("begin", excludes=["**/__pycache__", "**/*.pyc"])
datas += [(str(ROOT / "packaging" / "config_seed" / "README.md"), "config_seed")]
datas += [(str(f), "config_seed") for f in sorted((ROOT / "config").glob("*.example.*"))]
datas += [(str(STAGE / "begin-screen.pck"), "screen")]
datas += [(str(f), "screen/sounds") for f in sorted((STAGE / "sounds").iterdir())]
binaries = [(str(STAGE / PROGRAM), "screen")]
hiddenimports = collect_submodules("begin")
from begin import __version__ as VERSION

a = Analysis(
    [str(ROOT / "packaging" / "screen_launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    # the Godot screen draws the game: the Pygame window's GPU presenter stays out
    excludes=["tkinter", "pytest", "mypy", "moderngl", "glcontext"],
    noarchive=False,
)
pyz = PYZ(a.pure)
mac = sys.platform == "darwin"
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Begin" if mac or sys.platform == "win32" else "begin",
          console=not (mac or sys.platform == "win32"), upx=False, argv_emulation=False, target_arch=None,
          icon=str(ROOT / "packaging" / ("icon.icns" if mac else "icon.ico")))
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)

if mac:
    app = BUNDLE(
        coll,
        name=NAME + ".app",
        icon=str(ROOT / "packaging" / "icon.icns"),
        bundle_identifier="net.marlinspike.begin.godot",
        info_plist={
            "CFBundleName": NAME,
            "CFBundleDisplayName": NAME,
            "NSHumanReadableCopyright": "A personal, non-commercial fan project. Code: MIT.",
            "LSApplicationCategoryType": "public.app-category.simulation-games",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            # speaking orders (voice/): macOS asks before the microphone and the speech recogniser are used
            "NSMicrophoneUsageDescription": "Begin hears the orders you speak on the bridge.",
            "NSSpeechRecognitionUsageDescription": "Begin hears the orders you speak on the bridge.",
        },
    )
