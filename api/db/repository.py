from abc import ABC, abstractmethod
from game import Game
from uuid import UUID

class GameRepository(ABC):

    @abstractmethod
    def save_game(self, game: Game):
        pass

    @abstractmethod
    def find_game(self, uuid: UUID):
        pass

class InMemoryRepository(GameRepository):

    def __init__(self) -> None:
        self.games = {}

    def save_game(self, game: Game):
        self.games[str(game.game_id)] = game

    def find_game(self, uuid: UUID):
        return self.games[str(uuid)]
