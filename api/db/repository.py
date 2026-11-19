import json
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, RLock
from uuid import UUID

from db.snapshot import game_from_dict, game_to_dict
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


class SQLiteRepository(GameRepository):
    """
    Stores each game as a versioned JSON snapshot in SQLite.

    Hydrated games are cached in-process so every request shares the same
    ``Game.mutation_lock`` and sees mutations made through this repository.
    A new repository instance still reads the latest committed snapshot.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            self.path = str(Path(self.path).expanduser())
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._games: dict[str, Game] = {}
        self._game_locks: dict[str, Lock] = {}
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        with self._lock, self._connection:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA busy_timeout=5000")
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    id TEXT PRIMARY KEY,
                    version INTEGER NOT NULL,
                    snapshot TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def save_game(self, game: Game):
        game_id = str(game.game_id)
        payload = game_to_dict(game)
        snapshot = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            lock = self._game_locks.setdefault(game_id, game.mutation_lock)
            game.mutation_lock = lock
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO games (id, version, snapshot, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        version = excluded.version,
                        snapshot = excluded.snapshot,
                        updated_at = excluded.updated_at
                    """,
                    (game_id, payload["version"], snapshot, now, now),
                )
            self._games[game_id] = game

    def find_game(self, uuid: UUID) -> Game:
        game_id = str(uuid)
        with self._lock:
            cached = self._games.get(game_id)
            if cached is not None:
                return cached

            row = self._connection.execute(
                "SELECT snapshot FROM games WHERE id = ?",
                (game_id,),
            ).fetchone()
            if row is None:
                raise GameNotFoundError(f"Game {uuid} was not found")

            game = game_from_dict(json.loads(row["snapshot"]))
            lock = self._game_locks.setdefault(game_id, game.mutation_lock)
            game.mutation_lock = lock
            self._games[game_id] = game
            return game
