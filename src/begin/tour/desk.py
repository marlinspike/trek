"""Tours of duty between the battles, without a screen [E]: which tours there are, commissioning one, the Ready
Room's actions, coming back from a stop, the captain's log and the officers writing it up.

The Pygame tour screen (ui/tour_scene.py) and the game server's outside-the-battle service (remote/outside.py)
both work a tour through a `TourDesk`, so the two screens can't drift. The desk saves after every change
(config/tours/<tour id>.json) and keeps the log as Markdown beside it.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from ..content.schema import ContentDB
from ..crew.career import Career
from ..difficulty import level
from ..paths import config_dir
from ..settings import Settings
from . import generate, squadrons
from .log import OFFICER_ORDER, read_markdown_edits, voice_request, write_markdown
from .model import TourDef, check_tour, load_tours
from .ready import ReadyView, ready_counsel
from .rivals import RivalBook
from .run import TourRun
from .state import ShipRecord, TourState

if TYPE_CHECKING:
    from ..llm.service import LLMService


def tours_dir() -> Path:
    return config_dir() / "tours"


class TourDesk:
    def __init__(self, content: ContentDB, settings: Settings) -> None:
        self.content = content
        self.settings = settings
        self.tours: list[TourDef] = []
        self.problems: list[str] = []
        self.run: TourRun | None = None
        self.note = ""                          # the last word from Starfleet or the crew, shown in the Ready Room
        self.gen_seed: int | None = None        # [E] the generated tour on offer (tour/generate.py)
        self.voices: LLMService | None = None   # the officers' language model, once they have written
        self._asked: dict[int, tuple[int, str]] = {}
        self._ready_key: tuple[object, ...] | None = None   # what the officers' view was last worked out for
        self._ready_cache: list[ReadyView] = []
        self.refresh()

    # ------------------------------------------------------------ tours and saving

    def refresh(self) -> None:
        tours, problems = load_tours(tours_dir())
        classes = set(self.content.classes)
        self.tours = [t for t in tours if not check_tour(t, classes)]
        self.problems = problems + [p for t in tours for p in check_tour(t, classes)]
        gen = generate.current(self.content, tours_dir(), self.gen_seed)     # a fresh patrol, or the one under way
        self.gen_seed = generate.seed_of(gen.id)
        self.tours.append(gen)

    def reroll(self) -> None:
        """A different generated tour in place of the one on offer (only when none is under way)."""
        self.gen_seed = generate.fresh_seed()
        self.refresh()

    def find(self, tour_id: str) -> TourDef | None:
        return next((t for t in self.tours if t.id == tour_id), None)

    def saved(self, tour: TourDef) -> TourState | None:
        return TourState.load(tours_dir(), tour.id)

    def save(self) -> None:
        if self.run is None:
            return
        try:
            self.run.state.save(tours_dir())
            write_markdown(self.run, tours_dir())
        except OSError as e:
            self.note = f"Couldn't save the tour: {e}"

    def resume(self, tour: TourDef) -> bool:
        """Pick up a tour where it was left. False if there is none saved."""
        state = self.saved(tour)
        if state is None:
            return False
        read_markdown_edits(state, tours_dir())      # your edits to the Markdown log, between sessions
        if not state.difficulty:                     # saved before tours kept their own: the one it was played at
            state.difficulty = level(self.settings.difficulty).key
        self.run = self.keep_rivals(TourRun(tour, state, self.content))
        self.save()
        self.note = ""
        return True

    def commission(self, tour: TourDef, escorts: list[str], seed: int,
                   squadron: squadrons.Squadron | None = None) -> TourRun:
        """A new tour, with these escorts, at the difficulty in Settings (the tour keeps it from now on)."""
        self.run = self.keep_rivals(TourRun.new(tour, self.content, list(escorts), seed=seed, squadron=squadron,
                                                difficulty=self.settings.difficulty))
        self.save()
        self.note = ""
        return self.run

    def after_battle(self, run: TourRun) -> None:
        """Back from a stop's battle: save, note Starfleet's word, and have the officers write up the log."""
        self.run = self.keep_rivals(run)
        self.save()
        self.note = run.rival_news
        self.count_win(run)
        self.ask_voices(len(run.state.log) - 1)

    def keep_rivals(self, run: TourRun) -> TourRun:
        """[E] The captain's rivals (tour/rivals.py), kept in the career, come along on every tour."""
        if run.rivals is None:
            run.rivals = RivalBook(Career(self.settings.career))
        return run

    def count_win(self, run: TourRun) -> None:
        """[E] A tour brought home goes on the captain's record; it may earn a starting squadron."""
        if run.state.over != "won":
            return
        before = Career(dict(self.settings.career))
        if squadrons.record_win(Career(self.settings.career), run.tour.id, run.state.seed):
            new = squadrons.newly_unlocked(before, Career(self.settings.career))
            try:
                self.settings.save()
            except OSError:
                pass
            if new:
                self.note = (self.note + "  " if self.note else "") + \
                    f"Starfleet has assigned you a new starting squadron: {new[0].name}."

    # ------------------------------------------------------------ the Ready Room

    def can_launch(self) -> bool:
        run = self.run
        return run is not None and not run.over and not run.needs_choice()

    def reinforce(self) -> str:
        if self.run is not None:
            self.note = self.run.request_from_ready_room()
            self.save()
        return self.note

    def prisoners(self) -> str:
        if self.run is not None:
            self.note = self.run.hand_over_prisoners()
            self.save()
        return self.note

    def choose(self, i: int) -> None:
        if self.run is not None:
            self.run.choose(i)
            self.save()

    def toggle_reserve(self, rec: ShipRecord) -> bool:
        """Leave a ship at the starbase for a refit, or take her back. False for one that can't be."""
        if rec.role == "flagship" or rec.lost:
            return False
        rec.reserve = not rec.reserve
        self.note = (f"USS {rec.name} will stay at {self.run.tour.starbase if self.run else 'the starbase'} for a refit."
                     if rec.reserve else f"USS {rec.name} rejoins the squadron.")
        self.save()
        return True

    def ready_views(self, run: TourRun) -> list[ReadyView]:
        """Each officer's view of the next stop, worked out again only when it changes."""
        st = run.state
        key = (run.tour.id, st.stop, st.choice, st.calls_left, len(st.pending), len(st.squadron))
        if self._ready_key != key:
            self._ready_key = key
            self._ready_cache = ready_counsel(run)
        return self._ready_cache

    # ------------------------------------------------------------ the captain's log

    def edit_entry(self, idx: int, text: str) -> bool:
        """The captain rewrites their entry. True if it changed."""
        if self.run is None or not 0 <= idx < len(self.run.state.log):
            return False
        e = self.run.state.log[idx]
        text = text.strip()
        if not text or text == e.captain.strip():
            return False
        e.captain = text
        e.edited = True
        self.save()
        return True

    def ask_voices(self, idx: int) -> None:
        """With a language model configured, each writer puts their entry in their own voice, in the background."""
        run = self.run
        if run is None or not (0 <= idx < len(run.state.log)):
            return
        if self.voices is None:
            from ..session.models import make_service

            self.voices = make_service(self.settings.llm, workers=2)
            if self.voices is None:
                return          # no model, no voices: the drafted entries stand
        from ..crew.characters import load_officers

        try:
            profiles = load_officers(traits_file=config_dir() / "officers.toml")
        except (OSError, ValueError):
            profiles = {}
        entry = run.state.log[idx]
        writers = [o for o in OFFICER_ORDER if o in entry.stations] + list(entry.captains) + ["captain"]
        for who in writers:
            if who in entry.voiced or (who == "captain" and entry.edited):
                continue
            prof = profiles.get(who)
            persona = (prof.brief() + (" Traits: " + ", ".join(prof.traits) + "." if prof.traits else "")) if prof else ""
            style = prof.response_style if prof else ""
            system, user = voice_request(entry, who, persona, style)
            rid = self.voices.submit(f"log:{who}", system, [{"role": "user", "content": user}])
            self._asked[rid] = (idx, who)

    def poll_voices(self, editing: int | None = None) -> bool:
        """Take in the entries the officers have rewritten (never the captain's while `editing` it). True if any."""
        if self.voices is None or self.run is None or not self._asked:
            return False
        changed = False
        for reply in self.voices.poll():
            idx, who = self._asked.pop(reply.request_id, (-1, ""))
            if idx < 0 or not reply.text or idx >= len(self.run.state.log):
                continue
            entry = self.run.state.log[idx]
            text = " ".join(reply.text.strip().strip('"').split())
            if not text:
                continue
            if who == "captain":
                if entry.edited or editing == idx:
                    continue
                entry.captain = text
            elif who in entry.stations:
                entry.stations[who] = text
            elif who in entry.captains:
                entry.captains[who] = text
            entry.voiced.append(who)
            changed = True
        if changed:
            self.save()
        return changed

    def writing(self) -> bool:
        return bool(self._asked)


__all__ = ["TourDesk", "tours_dir"]
