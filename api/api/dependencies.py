from functools import lru_cache

from fastapi import HTTPException

from agent.clients import ModelConfigurationError
from agent.dungeon_master import DungeonMaster
from agent.factory import create_model_client
from agent.settings import get_settings
from db.repository import GameRepository, InMemoryRepository, SQLiteRepository
from game.service import GameService


@lru_cache
def get_repository() -> GameRepository:
    settings = get_settings()
    if settings.storage == "sqlite":
        return SQLiteRepository(settings.sqlite_path)
    return InMemoryRepository()


def get_game_service() -> GameService:
    try:
        model = create_model_client()
    except ModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    dungeon_master = DungeonMaster(model)
    return GameService.build(
        repository=get_repository(),
        dungeon_master=dungeon_master,
    )
