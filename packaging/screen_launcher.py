"""Start the game with the Godot screen (packaging/screen.spec runs this file).

Opened by itself (a double click), the program opens the Godot screen packed inside it; the screen then starts the
same program again with `--serve` as its game server, and any other arguments work as for `begin`.
"""

from __future__ import annotations

import sys

from begin.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["--screen"]))
