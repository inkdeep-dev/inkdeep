from collections.abc import Callable
from ipaddress import ip_address
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from agent.clients import ModelRateLimitError
from agent.provider_quota import latest_provider_quota
from agent.settings import get_settings
from api.dependencies import get_game_service
from api.schemas import (
    BudgetResponse,
    ByokBudgetResponse,
    ChoiceRequest,
    CreateGameRequest,
    GameStateResponse,
    ProviderBudgetResponse,
    PurchaseRequest,
    SelectIndexRequest,
    TokenBudgetResponse,
    UseItemRequest,
)
from game.core import ContentBoundaries, Game
from game.rate_limit import (
    RateLimitExceeded,
    estimated_calls_per_run,
    reserve_game_creation,
)
from game.service import (
    GameGenerationError,
    GameNotFound,
    GameService,
    GameStateError,
    ItemNotFound,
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
            headers={
                "Retry-After": str(exc.retry_after),
                "X-Rate-Limit-Scope": exc.scope,
            },
        ) from exc
    except ModelRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={
                "Retry-After": str(exc.retry_after),
                "X-Rate-Limit-Scope": exc.scope,
            },
        ) from exc
    except GameNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ShopItemNotFound, ItemNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except GameStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GameGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GameStateResponse.model_validate(service.snapshot(game))


def _server_model_configured(settings: object) -> bool:
    """Whether the server itself can reach a model for the shared path."""
    model = str(getattr(settings, "model", "auto") or "auto")
    if model == "fake":
        return True
    if model == "openai":
        return bool(getattr(settings, "openai_api_key", None))
    if model == "gemini":
        return bool(getattr(settings, "google_api_key", None))
    return bool(
        getattr(settings, "openai_api_key", None)
        or getattr(settings, "google_api_key", None)
    )


def _is_local_base_url(base_url: object) -> bool:
    if not isinstance(base_url, str) or not base_url.strip():
        return False
    host = (urlsplit(base_url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


@router.get("/budget", response_model=BudgetResponse)
def get_budget(request: Request, response: Response) -> BudgetResponse:
    """Report the shared daily budget without spending a model call."""

    response.headers["Cache-Control"] = "no-store"
    limiter = getattr(request.app.state, "rate_limiter", None)
    status = limiter.budget() if limiter is not None else None
    server_enabled = bool(status and status.enabled)

    quota = latest_provider_quota()
    settings = get_settings()
    fake_model = settings.model == "fake"
    configured = _server_model_configured(settings)
    local_model = fake_model or _is_local_base_url(
        getattr(settings, "openai_base_url", "")
    )
    byok_accepted = not local_model
    byok_required = not configured
    # The provider's request window is the ceiling the demo really lives under,
    # so the landing page translates it into full runs instead of only the
    # request count. Flooring the division keeps the promise conservative.
    provider_runs = (
        quota.remaining_requests
        // estimated_calls_per_run(settings.max_floors)
        if quota is not None and quota.remaining_requests is not None
        else None
    )
    provider = (
        ProviderBudgetResponse(
            remaining_requests=quota.remaining_requests,
            limit_requests=quota.limit_requests,
            reset_requests=quota.reset_requests,
            remaining_tokens=quota.remaining_tokens,
            estimated_runs=provider_runs,
        )
        if quota is not None
        else None
    )

    if server_enabled and provider is not None and provider.remaining_requests is not None:
        # Never overpromise: the provider's org-wide quota may be lower.
        remaining = min(status.remaining or 0, provider.remaining_requests)
    elif server_enabled:
        remaining = status.remaining
    elif provider is not None:
        remaining = provider.remaining_requests
    else:
        remaining = None

    if server_enabled and provider is not None:
        source = "both"
    elif provider is not None:
        source = "provider"
    else:
        source = "server"

    token_status = limiter.token_budget() if limiter is not None else None
    tokens_enabled = not fake_model and bool(token_status and token_status.enabled)
    capped = not fake_model and (server_enabled or tokens_enabled)

    return BudgetResponse(
        enabled=not fake_model
        and (server_enabled or provider is not None or tokens_enabled),
        configured=configured,
        capped=capped,
        byok=ByokBudgetResponse(
            required=byok_required,
            accepted=byok_accepted,
        ),
        source=source,
        limit=status.limit if status else 0,
        used=status.used if status else 0,
        remaining=remaining,
        resets_at=status.resets_at if status else 0,
        provider=provider,
        tokens=TokenBudgetResponse(
            enabled=tokens_enabled,
            limit=token_status.limit if token_status else 0,
            used=token_status.used if token_status else 0,
            remaining=token_status.remaining if token_status else None,
        ),
    )


@router.post("/games", response_model=GameStateResponse, status_code=201)
def create_game(
    request: CreateGameRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    def operation() -> Game:
        reserve_game_creation()
        boundaries = ContentBoundaries(
            tone=request.boundaries.tone,
            opt_outs=list(request.boundaries.opt_outs),
            custom=request.boundaries.custom,
        )
        return service.create_game(request.mode, request.hero_name, boundaries=boundaries)

    return _respond(service, operation)


@router.get("/games/{game_id}", response_model=GameStateResponse)
def get_game(
    game_id: UUID,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(service, lambda: service.get_game(game_id))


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
    "/games/{game_id}/items/use",
    response_model=GameStateResponse,
)
def use_item(
    game_id: UUID,
    request: UseItemRequest,
    service: GameService = Depends(get_game_service),
) -> GameStateResponse:
    return _respond(
        service,
        lambda: service.use_item(game_id, request.item_id),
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
