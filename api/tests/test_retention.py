import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from agent.dungeon_master import DungeonMaster
from agent.settings import get_settings
from api.dependencies import get_game_service
from api.main import app
from db.repository import GameNotFoundError, InMemoryRepository, SQLiteRepository
from game.core import Game
from game.service import GameService


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


def _row_count(path: str) -> int:
    with sqlite3.connect(path) as connection:
        return connection.execute("SELECT COUNT(*) FROM games").fetchone()[0]


def _row_ids(path: str) -> set[str]:
    with sqlite3.connect(path) as connection:
        rows = connection.execute("SELECT id FROM games").fetchall()
    return {row[0] for row in rows}


def test_settings_read_retention_limits(monkeypatch) -> None:
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.setenv("INK_DEEP_GAME_TTL_HOURS", "1.5")
    monkeypatch.setenv("INK_DEEP_MAX_GAMES", "7")
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.game_ttl_hours == 1.5
    assert settings.max_games == 7


def test_settings_retention_defaults_disable(monkeypatch) -> None:
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.delenv("INK_DEEP_GAME_TTL_HOURS", raising=False)
    monkeypatch.delenv("INK_DEEP_MAX_GAMES", raising=False)
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.game_ttl_hours == 0
    assert settings.max_games == 0


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("INK_DEEP_GAME_TTL_HOURS", "-1"),
        ("INK_DEEP_GAME_TTL_HOURS", "soon"),
        ("INK_DEEP_GAME_TTL_HOURS", "nan"),
        ("INK_DEEP_MAX_GAMES", "-1"),
        ("INK_DEEP_MAX_GAMES", "2.5"),
    ],
)
def test_settings_reject_invalid_retention(monkeypatch, name: str, value: str) -> None:
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.delenv("INK_DEEP_GAME_TTL_HOURS", raising=False)
    monkeypatch.delenv("INK_DEEP_MAX_GAMES", raising=False)
    monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match=name):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_memory_ttl_expires_and_removes_game() -> None:
    clock = FakeClock()
    repository = InMemoryRepository(
        game_ttl_hours=1, clock=clock, prune_interval_seconds=0
    )
    game = Game()
    repository.save_game(game)

    clock.advance(hours=2)

    with pytest.raises(GameNotFoundError):
        repository.find_game(game.game_id)
    assert str(game.game_id) not in repository.games


def test_memory_cap_evicts_least_recently_updated() -> None:
    clock = FakeClock()
    repository = InMemoryRepository(max_games=2, clock=clock)
    first, second, third = Game(), Game(), Game()
    repository.save_game(first)
    clock.advance(minutes=1)
    repository.save_game(second)
    clock.advance(minutes=1)
    repository.save_game(third)

    assert set(repository.games) == {str(second.game_id), str(third.game_id)}
    with pytest.raises(GameNotFoundError):
        repository.find_game(first.game_id)


def test_memory_cap_keeps_locked_in_flight_game() -> None:
    clock = FakeClock()
    repository = InMemoryRepository(max_games=1, clock=clock)
    in_flight = Game()
    repository.save_game(in_flight)
    clock.advance(minutes=1)

    with in_flight.mutation_lock:
        other = Game()
        repository.save_game(other)
        # The held lock protects the older game, so the cap is temporarily exceeded.
        assert set(repository.games) == {str(in_flight.game_id), str(other.game_id)}

    clock.advance(minutes=1)
    third = Game()
    repository.save_game(third)
    assert set(repository.games) == {str(third.game_id)}


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_zero_limits_preserve_unbounded_behaviour(backend, tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    if backend == "memory":
        repository = InMemoryRepository(game_ttl_hours=0, max_games=0, clock=clock)
    else:
        repository = SQLiteRepository(
            path, game_ttl_hours=0, max_games=0, clock=clock
        )
    games = [Game() for _ in range(5)]
    for game in games:
        repository.save_game(game)
        clock.advance(days=1)
    clock.advance(days=30)

    for game in games:
        assert repository.find_game(game.game_id) is game
    if backend == "memory":
        assert len(repository.games) == 5
    else:
        assert _row_count(path) == 5


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
def test_storage_stays_bounded_under_sustained_creation(backend, tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    if backend == "memory":
        repository = InMemoryRepository(max_games=3, clock=clock)
    else:
        repository = SQLiteRepository(path, max_games=3, clock=clock)

    for _ in range(10):
        repository.save_game(Game())
        clock.advance(minutes=1)

    if backend == "memory":
        assert len(repository.games) == 3
    else:
        assert _row_count(path) == 3
        assert len(repository._games) == 3


def test_sqlite_ttl_deletes_row_and_cache(tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    repository = SQLiteRepository(
        path, game_ttl_hours=1, prune_interval_seconds=0, clock=clock
    )
    game = Game()
    repository.save_game(game)
    assert repository.find_game(game.game_id) is game

    clock.advance(hours=2)

    with pytest.raises(GameNotFoundError):
        repository.find_game(game.game_id)
    assert str(game.game_id) not in repository._games
    assert str(game.game_id) not in repository._game_locks
    assert _row_count(path) == 0


def test_sqlite_startup_prunes_expired_rows(tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    first = SQLiteRepository(path, clock=clock)
    stale = Game()
    first.save_game(stale)

    clock.advance(hours=2)
    reopened = SQLiteRepository(path, game_ttl_hours=1, clock=clock)

    assert _row_count(path) == 0
    with pytest.raises(GameNotFoundError):
        reopened.find_game(stale.game_id)


def test_sqlite_cap_evicts_oldest_rows_and_locks(tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    repository = SQLiteRepository(path, max_games=2, clock=clock)
    first, second, third = Game(), Game(), Game()
    repository.save_game(first)
    clock.advance(minutes=1)
    repository.save_game(second)
    clock.advance(minutes=1)
    repository.save_game(third)

    assert _row_ids(path) == {str(second.game_id), str(third.game_id)}
    assert str(first.game_id) not in repository._games
    assert str(first.game_id) not in repository._game_locks
    with pytest.raises(GameNotFoundError):
        repository.find_game(first.game_id)


def test_sqlite_cap_keeps_locked_in_flight_game(tmp_path) -> None:
    clock = FakeClock()
    path = tmp_path / "games.db"
    repository = SQLiteRepository(path, max_games=1, clock=clock)
    in_flight = Game()
    repository.save_game(in_flight)
    clock.advance(minutes=1)

    with in_flight.mutation_lock:
        other = Game()
        repository.save_game(other)
        # The row and its held lock survive while the request is in flight.
        assert str(in_flight.game_id) in _row_ids(path)
        assert repository.find_game(in_flight.game_id) is in_flight
        assert repository._game_locks[str(in_flight.game_id)].locked()

    clock.advance(minutes=1)
    third = Game()
    repository.save_game(third)
    assert _row_ids(path) == {str(third.game_id)}


def test_delete_game_is_idempotent(tmp_path) -> None:
    game = Game()

    memory = InMemoryRepository()
    memory.save_game(game)
    memory.delete_game(game.game_id)
    memory.delete_game(game.game_id)
    with pytest.raises(GameNotFoundError):
        memory.find_game(game.game_id)

    path = tmp_path / "games.db"
    sqlite = SQLiteRepository(path)
    sqlite.save_game(game)
    sqlite.delete_game(game.game_id)
    sqlite.delete_game(game.game_id)
    with pytest.raises(GameNotFoundError):
        sqlite.find_game(game.game_id)
    assert _row_count(path) == 0


def test_expired_game_returns_404(tmp_path, fake_model) -> None:
    clock = FakeClock()
    repository = InMemoryRepository(
        game_ttl_hours=1, clock=clock, prune_interval_seconds=0
    )
    service = GameService(
        repository=repository,
        dungeon_master=DungeonMaster(fake_model),
        max_floors=2,
        max_rerolls=1,
    )
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        with TestClient(app) as client:
            created = client.post("/api/games", json={"heroName": "Mira"})
            assert created.status_code == 201
            game_id = created.json()["uuid"]
            assert client.get(f"/api/games/{game_id}").status_code == 200

            clock.advance(hours=2)

            response = client.get(f"/api/games/{game_id}")
            assert response.status_code == 404
            assert game_id not in repository.games
    finally:
        app.dependency_overrides.clear()
