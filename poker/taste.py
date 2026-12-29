"""What this table likes to play, for the random games: mostly that, now and then something else. `games.draw_game` draws.
Only what people chose counts, never what chance brought, or the first games would win for ever. Nothing of it is sent to anybody."""
from poker.games import READY, START
from poker.menu import entry

HALF = .5 ** (1 / 30)  # after 30 hands of dealer's choice a choice counts half
STAR = 2  # somebody's star counts like two fresh choices, and does not fade


class TasteTable:
    def _taste(self) -> None:
        self.liked: dict[str, float] = {}  # game -> how often people chose it, newer choices counting more
        self.even = False  # random games: every one as often as the others

    def _like(self, games: list[str]) -> None:
        """Somebody chose this game. Several at once, as the host does on the list, share the one choice."""
        self.liked = {**self.liked, **{g: self.liked.get(g, 0) + 1 / len(games) for g in games}}

    def _listed(self, had: list[str]) -> None:
        """The host changed the list. What they put on is a choice, and a game that somebody put together is forgotten with its place on it."""
        if new := [g for g in self.games if g not in had]:
            self._like(new)
        self.liked = {g: n for g, n in self.liked.items() if g in READY or g in self.games}

    def _fade(self) -> None:
        """At a deal with dealer's choice. While chance picks for everybody nobody chooses, and what they like stays as it is."""
        self.liked = {g: n * HALF for g, n in self.liked.items() if n > .01}

    def _favourites(self) -> dict[str, int]:
        """Game -> how many of the people here starred its entry of the menu. An entry whose first game is off counts for the one that is on."""
        out: dict[str, int] = {}
        for g in (g for pid, stars in self.likes.items() if pid in self.people for g in stars):
            if on := g if g in self.games else next((x for x in self.games if entry(x) == g), None):
                out[on] = out.get(on, 0) + 1
        return out

    def _weights(self) -> dict[str, float] | None:
        """None: all alike."""
        if self.even:
            return None
        stars = self._favourites()
        return {g: START.get(g, 0) + self.liked.get(g, 0) + STAR * stars.get(g, 0) for g in {*START, *self.liked, *stars}}
