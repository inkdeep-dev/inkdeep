import json
import sqlite3
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, RLock
from uuid import UUID

from db.snapshot import game_from_dict, game_to_dict
from game.core import Game

# TTL sweeps are throttled so repeated saves do not scan the whole store. The
# hard max-games cap is still enforced on every save.
DEFAULT_PRUNE_INTERVAL_SECONDS = 60.0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ttl_delta(game_ttl_hours: float) -> timedelta | None:
    return timedelta(hours=game_ttl_hours) if game_ttl_hours > 0 else None


def _parse_updated_at(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


class GameNotFoundError(LookupError):
    pass


class GameRepository(ABC):

    @abstractmethod
    def save_game(self, game: Game):
        pass

    @abstractmethod
    def find_game(self, uuid: UUID) -> Game:
        pass

    @abstractmethod
    def delete_game(self, uuid: UUID) -> None:
        """Remove a game if it exists; deleting a missing game is a no-op."""


class InMemoryRepository(GameRepository):

    def __init__(
        self,
        *,
        game_ttl_hours: float = 0.0,
        max_games: int = 0,
        prune_interval_seconds: float = DEFAULT_PRUNE_INTERVAL_SECONDS,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.games: dict[str, Game] = {}
        self._updated_at: dict[str, datetime] = {}
        self._ttl = _ttl_delta(game_ttl_hours)
        self._max_games = max_games if max_games > 0 else 0
        self._prune_interval = timedelta(seconds=prune_interval_seconds)
        self._clock = clock or _utcnow
        self._last_prune: datetime | None = None
        self._lock = RLock()

    def save_game(self, game: Game):
        game_id = str(game.game_id)
        with self._lock:
            now = self._clock()
            self.games[game_id] = game
            self._updated_at[game_id] = now
            self._prune(now, keep={game_id})

    def find_game(self, uuid: UUID) -> Game:
        game_id = str(uuid)
        with self._lock:
            if self._is_expired(game_id, self._clock()):
                self._evict(game_id)
                raise GameNotFoundError(f"Game {uuid} was not found")
            try:
                return self.games[game_id]
            except KeyError as exc:
                raise GameNotFoundError(f"Game {uuid} was not found") from exc

    def delete_game(self, uuid: UUID) -> None:
        with self._lock:
            self._evict(str(uuid))

    def _is_expired(self, game_id: str, now: datetime) -> bool:
        if self._ttl is None:
            return False
        updated_at = self._updated_at.get(game_id)
        return updated_at is not None and now - updated_at >= self._ttl

    def _is_locked(self, game_id: str) -> bool:
        game = self.games.get(game_id)
        return game is not None and game.mutation_lock.locked()

    def _prune(self, now: datetime, keep: set[str]) -> None:
        self._sweep_expired(now, keep)
        self._enforce_cap(keep)

    def _sweep_expired(self, now: datetime, keep: set[str]) -> None:
        if self._ttl is None:
            return
        if self._last_prune is not None and now - self._last_prune < self._prune_interval:
            return
        self._last_prune = now
        for game_id in list(self.games):
            if game_id in keep or self._is_locked(game_id):
                continue
            if self._is_expired(game_id, now):
                self._evict(game_id)

    def _enforce_cap(self, keep: set[str]) -> None:
        if self._max_games <= 0:
            return
        while len(self.games) > self._max_games:
            candidates = [
                game_id
                for game_id in self.games
                if game_id not in keep and not self._is_locked(game_id)
            ]
            if not candidates:
                return
            oldest = min(
                candidates,
                key=lambda game_id: self._updated_at.get(
                    game_id, datetime.min.replace(tzinfo=timezone.utc)
                ),
            )
            self._evict(oldest)

    def _evict(self, game_id: str) -> None:
        self.games.pop(game_id, None)
        self._updated_at.pop(game_id, None)


class SQLiteRepository(GameRepository):
    """
    Stores each game as a versioned JSON snapshot in SQLite.

    Hydrated games are cached in-process so every request shares the same
    ``Game.mutation_lock`` and sees mutations made through this repository.
    A new repository instance still reads the latest committed snapshot.

    Optional retention limits prune the table on startup and lazily on save.
    A game whose mutation lock is held is never evicted, so cleanup cannot
    break an in-flight request.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        game_ttl_hours: float = 0.0,
        max_games: int = 0,
        prune_interval_seconds: float = DEFAULT_PRUNE_INTERVAL_SECONDS,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            self.path = str(Path(self.path).expanduser())
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._ttl = _ttl_delta(game_ttl_hours)
        self._max_games = max_games if max_games > 0 else 0
        self._prune_interval = timedelta(seconds=prune_interval_seconds)
        self._clock = clock or _utcnow
        self._last_prune: datetime | None = None
        self._lock = RLock()
        self._games: dict[str, Game] = {}
        self._updated_at: dict[str, datetime] = {}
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
            # Startup prune bounds an existing database even before the first save.
            removed = self._prune_locked(self._clock(), keep=set())
        for game_id in removed:
            self._drop_cached(game_id)

    def save_game(self, game: Game):
        game_id = str(game.game_id)
        payload = game_to_dict(game)
        snapshot = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        now = self._clock()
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
                    (game_id, payload["version"], snapshot, now.isoformat(), now.isoformat()),
                )
                removed = self._prune_locked(now, keep={game_id})
            self._games[game_id] = game
            self._updated_at[game_id] = now
            for removed_id in removed:
                self._drop_cached(removed_id)

    def find_game(self, uuid: UUID) -> Game:
        game_id = str(uuid)
        with self._lock:
            now = self._clock()
            cached = self._games.get(game_id)
            if cached is not None:
                if self._is_expired(game_id, now):
                    self._expire(game_id)
                    raise GameNotFoundError(f"Game {uuid} was not found")
                return cached

            row = self._connection.execute(
                "SELECT snapshot, updated_at FROM games WHERE id = ?",
                (game_id,),
            ).fetchone()
            if row is None:
                raise GameNotFoundError(f"Game {uuid} was not found")
            if self._row_is_expired(row["updated_at"], now):
                self._expire(game_id)
                raise GameNotFoundError(f"Game {uuid} was not found")

            game = game_from_dict(json.loads(row["snapshot"]))
            lock = self._game_locks.setdefault(game_id, game.mutation_lock)
            game.mutation_lock = lock
            self._games[game_id] = game
            self._updated_at[game_id] = _parse_updated_at(row["updated_at"])
            return game

    def delete_game(self, uuid: UUID) -> None:
        game_id = str(uuid)
        with self._lock:
            with self._connection:
                self._connection.execute("DELETE FROM games WHERE id = ?", (game_id,))
            self._drop_cached(game_id)

    def _is_expired(self, game_id: str, now: datetime) -> bool:
        if self._ttl is None:
            return False
        updated_at = self._updated_at.get(game_id)
        return updated_at is not None and now - updated_at >= self._ttl

    def _row_is_expired(self, updated_at: str, now: datetime) -> bool:
        if self._ttl is None:
            return False
        return now - _parse_updated_at(updated_at) >= self._ttl

    def _is_locked(self, game_id: str) -> bool:
        lock = self._game_locks.get(game_id)
        return lock is not None and lock.locked()

    def _expire(self, game_id: str) -> None:
        with self._connection:
            self._connection.execute("DELETE FROM games WHERE id = ?", (game_id,))
        self._drop_cached(game_id)

    def _drop_cached(self, game_id: str) -> None:
        self._games.pop(game_id, None)
        self._updated_at.pop(game_id, None)
        lock = self._game_locks.get(game_id)
        # A held lock belongs to an in-flight request; keep it so a second
        # request cannot create a fresh lock for the same game.
        if lock is not None and not lock.locked():
            self._game_locks.pop(game_id, None)

    def _prune_locked(self, now: datetime, keep: set[str]) -> set[str]:
        """Delete expired and over-cap rows, returning the removed ids.

        The caller owns ``self._connection``'s transaction and reconciles the
        in-process cache once it commits.
        """
        removed = self._delete_expired_locked(now, keep)
        removed |= self._cap_table_locked(keep | removed)
        return removed

    def _delete_expired_locked(self, now: datetime, keep: set[str]) -> set[str]:
        if self._ttl is None:
            return set()
        if self._last_prune is not None and now - self._last_prune < self._prune_interval:
            return set()
        self._last_prune = now
        cutoff = (now - self._ttl).isoformat()
        rows = self._connection.execute(
            "SELECT id FROM games WHERE updated_at < ?",
            (cutoff,),
        ).fetchall()
        victims = [
            row["id"]
            for row in rows
            if row["id"] not in keep and not self._is_locked(row["id"])
        ]
        self._delete_rows_locked(victims)
        return set(victims)

    def _cap_table_locked(self, keep: set[str]) -> set[str]:
        if self._max_games <= 0:
            return set()
        total = self._connection.execute("SELECT COUNT(*) FROM games").fetchone()[0]
        excess = total - self._max_games
        if excess <= 0:
            return set()
        rows = self._connection.execute(
            "SELECT id FROM games ORDER BY updated_at ASC, id ASC"
        ).fetchall()
        victims: list[str] = []
        for row in rows:
            if len(victims) >= excess:
                break
            game_id = row["id"]
            if game_id in keep or self._is_locked(game_id):
                continue
            victims.append(game_id)
        self._delete_rows_locked(victims)
        return set(victims)

    def _delete_rows_locked(self, game_ids: list[str]) -> None:
        if not game_ids:
            return
        placeholders = ", ".join("?" for _ in game_ids)
        self._connection.execute(
            f"DELETE FROM games WHERE id IN ({placeholders})",
            game_ids,
        )
