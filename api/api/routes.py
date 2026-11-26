from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_game_service
from api.schemas import (
    ChoiceRequest,
    CreateGameRequest,
    GameStateResponse,
    PurchaseRequest,
    SelectIndexRequest,
)
from game.core import Game
from game.rate_limit import RateLimitExceeded
from game.service import (
    GameGenerationError,
    GameNotFound,
    GameService,
    GameStateError,
    ShopItemNotFound,
)

router = APIRouter(prefix="/api")


def _respond(
    service: GameService,
    operation: Callable[[], Game],
) -> GameStateResponse:
    try:
        game = operation()
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except GameNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ShopItemNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except GameStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GameGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GameStateResponse.model_validate(service.snapshot(game))


@router.post("/games", response_model=GameStateResponse, status_code=201)
def create_game(
    request: CreateGameRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.create_game(request.mode, request.hero_name),
    )


@router.get("/games/{game_id}", response_model=GameStateResponse)
def get_game(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(service, lambda: service.get_game(game_id))


@router.post(
    "/games/{game_id}/reroll-scenarios",
    response_model=GameStateResponse,
)
def reroll_scenarios(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(service, lambda: service.reroll_scenarios(game_id))


@router.post(
    "/games/{game_id}/reroll-characters",
    response_model=GameStateResponse,
)
def reroll_characters(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    # Deprecated: the reroll budget now belongs to failed adventure checks.
    # The route stays for one release and answers 409.
    return _respond(service, lambda: service.reroll_characters(game_id))


@router.post(
    "/games/{game_id}/reroll-check",
    response_model=GameStateResponse,
)
def reroll_check(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(service, lambda: service.reroll_check(game_id))


@router.post(
    "/games/{game_id}/select-scenario",
    response_model=GameStateResponse,
)
def select_scenario(
    game_id: UUID,
    request: SelectIndexRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.select_scenario(game_id, request.index, request.option_set_id),
    )


@router.post(
    "/games/{game_id}/select-character",
    response_model=GameStateResponse,
)
def select_character(
    game_id: UUID,
    request: SelectIndexRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.select_character(game_id, request.index, request.option_set_id),
    )


@router.post("/games/{game_id}/choice", response_model=GameStateResponse)
def make_choice(
    game_id: UUID,
    request: ChoiceRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.make_choice(
            game_id, request.choice, use_flourish=request.use_flourish
        ),
    )


@router.post(
    "/games/{game_id}/shop/purchase",
    response_model=GameStateResponse,
)
def purchase_item(
    game_id: UUID,
    request: PurchaseRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.purchase_item(game_id, request.item_id),
    )


@router.post(
    "/games/{game_id}/next-floor",
    response_model=GameStateResponse,
)
def next_floor(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(service, lambda: service.next_floor(game_id))
