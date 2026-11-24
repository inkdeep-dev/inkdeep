from functools import lru_cache
from threading import Lock

from fastapi import HTTPException

from agent.clients import ModelConfigurationError
from agent.dungeon_master import DungeonMaster
from agent.factory import create_model_client
from agent.settings import get_settings
from db.repository import GameRepository, InMemoryRepository, SQLiteRepository
from game.images import ImageMatcher, build_image_matcher
from game.service import GameService

_repository_lock = Lock()
_image_matcher_lock = Lock()


@lru_cache
def _cached_repository() -> GameRepository:
    settings = get_settings()
    if settings.storage == "sqlite":
        return SQLiteRepository(settings.sqlite_path)
    return InMemoryRepository()


def get_repository() -> GameRepository:
    with _repository_lock:
        return _cached_repository()


get_repository.cache_clear = _cached_repository.cache_clear
get_repository.cache_info = _cached_repository.cache_info


@lru_cache
def _cached_image_matcher() -> ImageMatcher | None:
    """Load the committed library and embedder once per process.

    Returns ``None`` whenever images are disabled or the library, vectors, or
    model cannot be used. Every caller treats that as "keep the gradient".
    """
    settings = get_settings()
    return build_image_matcher(
        enabled=settings.images_enabled,
        library_path=settings.image_library_path,
        embeddings_path=settings.image_embeddings_path,
        model_name=settings.image_embedding_model,
        dimensions=settings.image_embedding_dimensions,
        model_cache_dir=settings.image_embedding_cache_dir,
        threshold=settings.image_match_threshold,
        margin=settings.image_match_margin,
        miss_log_path=settings.image_miss_log_path,
    )


def get_image_matcher() -> ImageMatcher | None:
    with _image_matcher_lock:
        return _cached_image_matcher()


get_image_matcher.cache_clear = _cached_image_matcher.cache_clear
get_image_matcher.cache_info = _cached_image_matcher.cache_info


def get_game_service() -> GameService:
    try:
        model = create_model_client()
    except ModelConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    dungeon_master = DungeonMaster(model)
    return GameService.build(
        repository=get_repository(),
        dungeon_master=dungeon_master,
        image_matcher=get_image_matcher(),
    )
