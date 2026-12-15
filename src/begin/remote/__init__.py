"""The game as a local server: what any screen needs, as plain data, over a socket [E].

The Pygame screen plays a battle in this process through `session.interface.Session`. Another screen, in
another program, cannot hold Python objects, so this package turns everything the captain's screen shows into
plain values, and (in later steps) carries it over a local socket with the captain's orders coming back:

- `values`: any game value as JSON-ready data, refusing what it doesn't know rather than guessing;
- `feed`: the picture of a battle for one side, built only from that side's `Observation` and its session,
  so it can never show what the side's sensors don't;
- `changes`: a picture as the changes since the last one sent;
- `catalogue`: what never changes in a battle (ship classes, hulls, factions, rules), sent once;
- `news`: the session's news (log lines, voices, cues, the tick's events) as plain data;
- `schema`: the shape of all of it as JSON Schema, versioned, so two screens cannot drift apart silently;
- `coverage`: where the feed serves every value the Pygame screen reads, checked by tests/test_remote_coverage.py.

Nothing here imports pygame or the screen (tests/test_architecture.py).
"""
