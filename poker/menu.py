"""The list of games, the table's side of it: how often each was played, what people like, and what the host puts on.
Everything here comes from hands that are over, never from one that runs."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from poker.games import FAMILY, READY, game as game_of, playable
from poker.recipes import LONGEST

ENOUGH = 20  # hands before there is a "most played"
MOST_LIKES = 60  # games of one person: those that somebody puts together are without end
MOST_LIKERS = 40


def entry(game: str) -> str:
    """The one name for all games of a family, which are one entry in the menu."""
    return FAMILY.get(game, game)


def _key(game: str) -> str:
    if not playable(game):
        raise ValueError
    return game


def _named(name: str) -> str:
    from poker.table import _clean
    return _clean(name)


def _distinct(games: list) -> list:
    if len(set(games)) != len(games):
        raise ValueError
    return games


class _Msg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Key = Annotated[str, Field(max_length=LONGEST), AfterValidator(_key)]  # a game with a name, or one that somebody put together
Name = Annotated[str, Field(min_length=1, max_length=24), AfterValidator(_named)]

Build = Literal["off", "host", "all"]  # who may put a game together where they pick theirs: nobody, the host, everybody at the table


class Like(_Msg):
    games: Annotated[list[Key], Field(max_length=MOST_LIKES), AfterValidator(_distinct)]  # all of them, in place of what was said before
    names: Annotated[dict[Key, Name], Field(max_length=MOST_LIKES)] = {}  # what they call games they put together


class Docket(_Msg):
    games: Annotated[list[Key], Field(min_length=1, max_length=len(READY)), AfterValidator(_distinct)]
    on: bool
    names: Annotated[dict[Key, Name], Field(max_length=len(READY))] = {}  # for games that somebody put together


class MenuTable:
    def _menu(self) -> None:
        self.counts: dict[str, int] = {}  # game -> hands of it that were played to their end. No flips. Rounds with a bank count too
        self.usual: dict = {"games": [], "at": 0}  # the entries of the menu, most played first, as they were after so many hands
        self.build: Build = "host"
        self.likes: dict[str, list[str]] = {}  # person -> the entries they starred. SECRET: a person is told of their own, the host gets numbers
        self.like_names: dict[str, str] = {}  # what the first who starred it called a game that has no name of its own

    def _count(self, game: str) -> None:
        """A hand is over. The order changes once per orbit at most, so that nothing moves under somebody's finger."""
        self.counts = {**self.counts, game: self.counts.get(game, 0) + 1}
        played = sum(self.counts.values())
        if played < ENOUGH or self.usual["games"] and played - self.usual["at"] < max(2, len(self.dealt)):
            return
        by: dict[str, int] = {}
        for g, n in self.counts.items():
            by[entry(g)] = by.get(entry(g), 0) + n
        was = {g: i for i, g in enumerate(self.usual["games"])}
        self.usual = {"games": sorted(by, key=lambda g: (-by[g], was.get(g, len(was)))), "at": played}

    def _do_like(self, p, m: Like, now: float) -> None:
        """Nothing about it goes into a log: that would say who. Those who left are forgotten only when it gets too many."""
        self.likes = {**{k: v for k, v in self.likes.items() if k != p.id}, p.id: list(dict.fromkeys(map(entry, m.games)))}
        gone = [k for k in self.likes if k not in self.people]
        for k in gone[:max(0, len(self.likes) - MOST_LIKERS)]:
            del self.likes[k]
        liked = {g for v in self.likes.values() for g in v}
        names = {**{k: v for k, v in m.names.items() if k not in READY}, **self.like_names}  # the first name stays
        self.like_names = {k: v for k, v in names.items() if k in liked}

    def _do_docket(self, p, m: Docket, now: float) -> None:
        """The host puts games on the list or takes them off, on top of what already waits for the next hand."""
        from poker.table import Settings, parse
        have = self.docket_view()
        games = [*have, *(g for g in m.games if g not in have)] if m.on else [g for g in have if g not in m.games]
        if not games:
            raise self.no("last_game")
        names = {k: v for k, v in {**self.like_names, **m.names}.items() if m.on and k in m.games and k not in READY}
        self._do_settings(p, parse(Settings, {"games": games, **({"names": names} if names else {})}), now)

    def _builds(self, p, game: str) -> bool:
        """May this person deal a game that is not on the list, because they put it together? One with a name is the host's to put on."""
        from poker.table import MOST_OWN
        return (self.build == "all" or self.build == "host" and p.id == self.host) and game not in READY and playable(game) \
            and len(self.people) <= game_of(game).seats and len(self.games) < len(READY) + MOST_OWN

    def _as_pick(self, m) -> dict:
        """Nobody else learns of it, not from the list either: a new game comes on it with the deal."""
        return {"game": m.game, "bomb": m.bomb, "double": m.double, "always": m.always, **({"name": m.name} if m.name and m.game not in self.games else {})}

    def _put_on(self, game: str, name: str | None) -> int:
        """Its place on the list. One that somebody put together is there from its first deal on."""
        if game not in self.games:
            self.games = [*self.games, game]
            self.own_names = {**self.own_names, **({game: name} if name else {})}
        return self.games.index(game)

    def _likes_follow(self, old: str, new: str) -> None:
        """Somebody is back under a new id."""
        if old in self.likes:
            self.likes = {k: v for k, v in {**self.likes, new: self.likes.get(new) or self.likes[old]}.items() if k != old}

    def likes_view(self) -> dict:
        """For the host: how many like a game, never who. Who left still counts: a number that went down with them would say that it was theirs."""
        n: dict[str, int] = {}
        for v in self.likes.values():
            for g in v:
                n[g] = n.get(g, 0) + 1
        return {"games": dict(sorted(n.items(), key=lambda x: (-x[1], x[0]))), "names": self.like_names}

    def docket_view(self) -> list[str]:
        """For the host's switches: what is on from the next hand, also when it was changed during this one."""
        return self.new_settings.get("games", self.games)

    def _menu_view(self) -> dict:
        return {"counts": self.counts, "usual": self.usual["games"]}
