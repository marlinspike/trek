"""Persisted user settings (config/settings.json in the project folder; see begin.paths)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .paths import config_dir


HIDDEN_KEYS = ("rapport",)      # what the game keeps for itself under "hidden"


def settings_dir() -> Path:
    return config_dir()


@dataclass
class Settings:
    window: tuple[int, int] = (1600, 900)
    fullscreen: bool = False
    renderer: str = "auto"                                     # auto (GPU if it can), gpu, or software (see ui/present.py)
    bloom: bool = True                                         # GPU only: soft glow round weapon light, a calm map edge
    ui_scale: float = 0.0                                      # interface size (ui/zoom.py): 0 follows the window
    speed: float = 1.0
    difficulty: str = "captain"                                # how hard the enemy fights: ensign, captain, admiral
    custom: dict[str, object] = field(default_factory=dict)
    llm: dict[str, object] = field(default_factory=dict)       # provider settings (no secrets: keys come from env)
    hidden: dict[str, object] = field(default_factory=dict)    # state the game keeps for itself (officer rapport)
    chatter: bool = True                                       # officers comment on the battle
    keys: dict[str, str] = field(default_factory=dict)         # Begin 2.0 `key` macros: "F5" -> "fire all phasers 10"
    volume: float = 0.6                                        # sound effects, 0 to 1
    muted: bool = False                                        # M in battle
    sounds: dict[str, str] = field(default_factory=dict)       # which version of a sound: {"phaser": "b", "torpedo": "c"}
    hum: float = 0.35                                          # the ship's engine hum, as a share of the volume (0: off)
    jolt: bool = True                                          # the map jolts when our ship takes a heavy blow
    moments: bool = True                                       # a decisive moment slows the battle for a breath (session/moments.py)
    closeup: bool = True                                       # the map eases in on a knife fight (ui/closeup.py)
    warp_scenes: bool = True                                   # Godot screen: film of dropping out of warp and leaving
    bridge: dict[str, object] = field(default_factory=dict)    # the Bridge setting: full|quiet|classic and its parts
    voice: dict[str, object] = field(default_factory=dict)     # speaking orders: engine, push-to-talk key, models
    speech: dict[str, object] = field(default_factory=dict)    # officers' spoken voices: on, what, volume, casting
    career: dict[str, object] = field(default_factory=dict)    # officers' trust and command-style ribbons, across battles

    @staticmethod
    def path() -> Path:
        return settings_dir() / "settings.json"

    @staticmethod
    def load() -> Settings:
        try:
            data = json.loads(Settings.path().read_text())
        except (OSError, ValueError):
            data = {}
        s = Settings()
        for k, v in data.items():
            if hasattr(s, k):
                setattr(s, k, tuple(v) if k == "window" else v)
        s.keys.update(read_key_file(settings_dir() / "begin2.key"))
        s.hidden = {k: v for k, v in s.hidden.items() if k in HIDDEN_KEYS}   # anything else is a retired setting
        rapport = s.hidden.get("rapport")
        if isinstance(rapport, dict) and "scotty" in rapport:
            rapport.setdefault("geordi", rapport.pop("scotty"))     # Geordi La Forge took over engineering
        return s

    def save(self) -> None:
        try:
            p = self.path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(asdict(self), indent=2))
        except OSError:
            pass


def read_key_file(path: Path) -> dict[str, str]:
    """Begin 2.0 read Begin2.key at startup: one `<key> <string>` definition per line, without the word Key."""
    out: dict[str, str] = {}
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and not parts[0].startswith("#"):
            name = parts[0].upper() if parts[0].lower().startswith("f") else parts[0].lower()
            out[name] = parts[1]
    return out


__all__ = ["Settings", "read_key_file", "settings_dir"]
