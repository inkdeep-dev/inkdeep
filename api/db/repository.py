from abc import ABC, abstractmethod
from threading import RLock
from uuid import UUID

from game.core import Game


class GameNotFoundError(LookupError):
    pass


class GameRepository(ABC):

    @abstractmethod
    def save_game(self, game: Game):
        pass

    @abstractmethod
    def find_game(self, uuid: UUID) -> Game:
        pass


class InMemoryRepository(GameRepository):

    def __init__(self) -> None:
        self.games: dict[str, Game] = {}
        self._lock = RLock()

    def save_game(self, game: Game):
        with self._lock:
            self.games[str(game.game_id)] = game

    def find_game(self, uuid: UUID) -> Game:
        with self._lock:
            try:
                return self.games[str(uuid)]
            except KeyError as exc:
                raise GameNotFoundError(f"Game {uuid} was not found") from exc
