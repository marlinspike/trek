"""The lines under our ships' names on the tactical map, from what this side knows, for every screen [E].

The Pygame map draws them and the game server's feed sends them (ShipFeed.lines), so both screens say the same
thing; the words themselves are core/map_words.py's.
"""

from __future__ import annotations

from ..core import map_words
from .away import AwayOp
from .observation import Observation
from .ship import Ship
from .terrain import HIDDEN_AT


def own_ship_lines(obs: Observation, s: Ship, is_player: bool, op: AwayOp | None,
                   names: dict[int, str]) -> tuple[map_words.Note, ...]:
    """[E] The lines under one of our ships' names (core/map_words.own_lines), as the feed also sends them."""
    st = obs.ally_order(s.id) if s.alive and not is_player and op is None else None
    shuttle = None
    if op is not None:
        words = map_words.shuttle_words(op.members, op.phase, op.label, names.get(op.target, "the hive ship"))
        shuttle = (words, op.noticed)
    boarders = s.boarders if s.alive and s.boarders > 0 and s.boarder_side != s.side else 0
    gas = ""
    if is_player and s.alive and (terrain := obs.terrain()):
        cloud = terrain.cloud_at(s.x, s.y)
        if cloud is not None:
            gas = map_words.nebula_words(cloud.name, cloud.density(s.x, s.y), HIDDEN_AT)
    return map_words.own_lines(player=is_player, warp=s.warp, cloaked=s.alive and s.cloaked, leaking=obs.leaking(s.id),
                               mission=st.summary(names) if st is not None else "", shuttle=shuttle, boarders=boarders,
                               gas=gas, silent=s.alive and s.silent)


__all__ = ["own_ship_lines"]
