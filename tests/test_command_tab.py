"""The Command tab [E]: who has each station, what they are doing, and the bridge handed over or taken back."""

from __future__ import annotations


def _command_tab(content, size):  # type: ignore[no-untyped-def]
    from begin.ui.hud import CrewPanel
    from tests.test_target_systems import _scene

    sc, surf, _ = _scene(content, size)
    sc.side_tabs.show(CrewPanel)
    return sc, surf


def _tips(sc) -> list[str]:  # type: ignore[no-untyped-def]
    return [h.tooltip for h in sc.ui.hotspots]


def test_the_command_tab_says_who_has_each_station_and_hands_it_over(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf = _command_tab(content, (1600, 900))
    me = sc.player
    sc.draw(surf)
    tips = _tips(sc)
    assert any(t.startswith("Hand the helm station to") for t in tips)
    next(h for h in sc.ui.hotspots if h.tooltip.startswith("Hand the helm station to")).action()
    sc.update(0.05)
    assert "helm" in me.delegated
    sc.draw(surf)
    assert any(t.startswith("Take the helm station back from") for t in _tips(sc))
    assert sc.side_tabs.tabs[2].tab_label(sc) == "Command · 1 on duty"


def test_officers_take_all_and_i_have_every_station(content) -> None:  # type: ignore[no-untyped-def]
    sc, surf = _command_tab(content, (1600, 900))
    me = sc.player
    sc.draw(surf)
    next(h for h in sc.ui.hotspots if h.tooltip.startswith("Hand every station")).action()
    sc.update(0.05)
    assert set(me.delegated) >= {"helm", "tactical", "engineering", "science"}
    sc.draw(surf)
    next(h for h in sc.ui.hotspots if h.tooltip.startswith("Take every station back")).action()
    sc.update(0.05)
    assert not me.delegated


def test_where_there_is_room_each_officer_says_what_they_are_doing(content) -> None:  # type: ignore[no-untyped-def]
    for size in ((1024, 640), (1280, 800), (1600, 900), (1920, 1080)):
        sc, surf = _command_tab(content, size)
        sc.paused = False
        sc.run_console("delegate helm")
        for _ in range(30):
            sc.update(1 / 30)
        sc.paused = True
        sc.draw(surf)                                      # never raises, and every station row is there at every size
        tips = _tips(sc)
        assert sum(1 for t in tips if "station" in t and ("Hand the" in t or "Take the" in t)) == 4, size
