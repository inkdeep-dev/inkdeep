import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from agent.clients import ModelClientError
from agent.dungeon_master import DungeonMaster
from agent.settings import get_settings
from api.dependencies import get_game_service, get_repository
from api.main import app
from db.repository import GameNotFoundError, InMemoryRepository, SQLiteRepository
from db.snapshot import SNAPSHOT_VERSION, SnapshotVersionError
from game.core import Game
from game.service import GameGenerationError, GameService, GameStateError


def _build_service(path, fake_model) -> GameService:
    return GameService(
        repository=SQLiteRepository(path),
        dungeon_master=DungeonMaster(fake_model),
        max_floors=2,
        max_rerolls=1,
    )


def test_game_survives_new_repository_instance(tmp_path, fake_model):
    path = tmp_path / "games.db"
    service = _build_service(path, fake_model)
    game = service.create_game("fantasy", "Mira")
    selected_scenario = service.select_scenario(
        game.game_id,
        0,
        service.snapshot(game)["scenarioOptionSetId"],
    )
    started = service.select_character(
        game.game_id,
        0,
        service.snapshot(selected_scenario)["characterOptionSetId"],
    )
    service.make_choice(game.game_id, "Cross carefully")

    reopened = SQLiteRepository(path)
    loaded = reopened.find_game(game.game_id)

    assert GameService.snapshot(loaded) == service.snapshot(
        service.get_game(game.game_id)
    )
    assert loaded.player.player_name == "Mira"
    assert loaded.scenario.scenario_id == started.scenario.scenario_id
    assert loaded.player.player_character.character_id == (
        started.player.player_character.character_id
    )
    assert loaded.event_history[0].player_input == "Cross carefully"
    assert loaded.current_event.event_outcome is not None


def test_unknown_game_is_not_found(tmp_path):
    repository = SQLiteRepository(tmp_path / "games.db")
    with pytest.raises(GameNotFoundError):
        repository.find_game(uuid4())


def test_snapshot_is_versioned_and_timestamped(tmp_path):
    path = tmp_path / "games.db"
    repository = SQLiteRepository(path)
    game = Game()
    repository.save_game(game)

    with sqlite3.connect(path) as connection:
        version, snapshot, created_at, updated_at = connection.execute(
            "SELECT version, snapshot, created_at, updated_at FROM games WHERE id = ?",
            (str(game.game_id),),
        ).fetchone()

    assert version == SNAPSHOT_VERSION
    assert json.loads(snapshot)["version"] == SNAPSHOT_VERSION
    assert created_at
    assert updated_at


def test_unsupported_snapshot_version_is_rejected(tmp_path):
    path = tmp_path / "games.db"
    repository = SQLiteRepository(path)
    game = Game()
    repository.save_game(game)

    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE games SET version = ?, snapshot = ? WHERE id = ?",
            (
                99,
                json.dumps({"version": 99, "game": {}}),
                str(game.game_id),
            ),
        )

    reopened = SQLiteRepository(path)
    with pytest.raises(SnapshotVersionError, match="Unsupported"):
        reopened.find_game(game.game_id)


def test_concurrent_mutations_share_lock_and_persist(tmp_path, fake_model):
    path = tmp_path / "games.db"
    service = _build_service(path, fake_model)
    other = GameService(
        repository=service.repository,
        dungeon_master=service.dungeon_master,
        max_floors=2,
        max_rerolls=1,
    )
    game = service.create_game("fantasy", "Mira")

    entered, release = Event(), Event()
    original = fake_model.get_response

    def fail_model(prompt):
        entered.set()
        assert release.wait(5)
        raise ModelClientError("offline")

    with patch.object(fake_model, "get_response", side_effect=fail_model):
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(service.reroll_scenarios, game.game_id)
            try:
                assert entered.wait(5)
                with pytest.raises(GameStateError, match="in progress"):
                    other.reroll_scenarios(game.game_id)
            finally:
                release.set()
            with pytest.raises(GameGenerationError):
                first.result(timeout=5)

    assert service.get_game(game.game_id).current_rerolls == 0
    fake_model.get_response = original
    service.reroll_scenarios(game.game_id)

    reopened = SQLiteRepository(path)
    assert reopened.find_game(game.game_id).current_rerolls == 1


def test_api_reads_game_after_repository_replacement(tmp_path, fake_model):
    path = tmp_path / "games.db"
    app.dependency_overrides[get_game_service] = lambda: _build_service(path, fake_model)
    try:
        with TestClient(app) as client:
            created = client.post("/api/games", json={"heroName": "Mira"}).json()

        app.dependency_overrides[get_game_service] = lambda: _build_service(path, fake_model)
        with TestClient(app) as client:
            response = client.get(f"/api/games/{created['uuid']}")
            assert response.status_code == 200
            assert response.json()["uuid"] == created["uuid"]
            assert response.json()["heroName"] == "Mira"
    finally:
        app.dependency_overrides.clear()


def test_startup_creates_sqlite_table(monkeypatch, tmp_path):
    path = tmp_path / "startup.db"
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.setenv("INK_DEEP_STORAGE", "sqlite")
    monkeypatch.setenv("INK_DEEP_SQLITE_PATH", str(path))
    get_settings.cache_clear()
    get_repository.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
        with sqlite3.connect(path) as connection:
            table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'games'"
            ).fetchone()
        assert table == ("games",)
    finally:
        get_repository.cache_clear()
        get_settings.cache_clear()


def test_storage_defaults_to_memory(monkeypatch):
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.delenv("INK_DEEP_STORAGE", raising=False)
    monkeypatch.delenv("INK_DEEP_SQLITE_PATH", raising=False)
    get_settings.cache_clear()
    get_repository.cache_clear()
    try:
        assert get_settings().storage == "memory"
        assert isinstance(get_repository(), InMemoryRepository)
    finally:
        get_settings.cache_clear()
        get_repository.cache_clear()


def test_invalid_storage_backend_is_rejected(monkeypatch):
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.setenv("INK_DEEP_STORAGE", "postgres")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="INK_DEEP_STORAGE"):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_sqlite_storage_is_selected(monkeypatch, tmp_path):
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.setenv("INK_DEEP_STORAGE", "sqlite")
    monkeypatch.setenv("INK_DEEP_SQLITE_PATH", str(tmp_path / "api.db"))
    get_settings.cache_clear()
    get_repository.cache_clear()
    try:
        repository = get_repository()
        assert isinstance(repository, SQLiteRepository)
        assert repository is get_repository()
    finally:
        get_repository.cache_clear()
        get_settings.cache_clear()



def test_cold_repository_is_shared(monkeypatch):
    from threading import Barrier
    from time import sleep

    from api import dependencies

    start = Barrier(8)

    def slow_repository():
        sleep(0.02)
        return InMemoryRepository()

    monkeypatch.setattr(dependencies, "InMemoryRepository", slow_repository)
    monkeypatch.setattr("agent.settings._load_dotenv", lambda _: None)
    monkeypatch.setenv("INK_DEEP_STORAGE", "memory")
    get_settings.cache_clear()
    get_repository.cache_clear()
    try:
        def load(_):
            start.wait(timeout=5)
            return get_repository()

        with ThreadPoolExecutor(max_workers=8) as pool:
            repositories = list(pool.map(load, range(8)))
        assert all(repository is repositories[0] for repository in repositories)
    finally:
        get_repository.cache_clear()
        get_settings.cache_clear()


@pytest.mark.parametrize("path", ["~/nested/games.db", "relative/games.db", ":memory:"])
def test_sqlite_path_handling(path, tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    repository = SQLiteRepository(path)
    game = Game()
    repository.save_game(game)
    assert repository.find_game(game.game_id) is game
    if path == ":memory:":
        assert not Path(path).exists()
    else:
        expected = Path(path).expanduser()
        assert repository.path == str(expected)
        assert SQLiteRepository(expected).find_game(game.game_id).game_id == game.game_id


@pytest.mark.parametrize("operation", [
    "reroll_scenarios", "select_scenario", "reroll_characters", "select_character",
    "make_choice", "next_floor", "complete",
])
def test_failed_save_restores_shared_game(operation, tmp_path, fake_model):
    from db.snapshot import game_to_dict

    path = tmp_path / "games.db"
    service = _build_service(path, fake_model)
    game = service.create_game("fantasy", "Mira")
    if operation != "select_scenario":
        service.select_scenario(
            game.game_id, 0, service.snapshot(game)["scenarioOptionSetId"]
        )
    if operation == "reroll_scenarios":
        game.player.player_character = game.character_options[0]
        service.repository.save_game(game)
    if operation in {"make_choice", "next_floor", "complete"}:
        service.select_character(
            game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
        )
    if operation in {"next_floor", "complete"}:
        service.make_choice(game.game_id, "Cross carefully")
    if operation == "complete":
        service.next_floor(game.game_id)
        service.make_choice(game.game_id, "Cross carefully")

    arguments = {
        "select_scenario": (0, service.snapshot(game)["scenarioOptionSetId"]),
        "select_character": (0, service.snapshot(game)["characterOptionSetId"]),
        "make_choice": ("Cross carefully",),
    }.get(operation, ())
    mutate = getattr(service, "next_floor" if operation == "complete" else operation)
    before = game_to_dict(game)
    lock = game.mutation_lock
    service.repository._connection.execute("PRAGMA query_only=ON")
    try:
        with pytest.raises(sqlite3.OperationalError):
            mutate(game.game_id, *arguments)
        assert service.get_game(game.game_id) is game
        assert game.mutation_lock is lock
        assert game_to_dict(game) == before
        assert game_to_dict(SQLiteRepository(path).find_game(game.game_id)) == before
        assert not lock.locked()
    finally:
        service.repository._connection.execute("PRAGMA query_only=OFF")
    mutate(game.game_id, *arguments)
    assert game_to_dict(game) != before
    assert game_to_dict(SQLiteRepository(path).find_game(game.game_id)) == game_to_dict(game)
