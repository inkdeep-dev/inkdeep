import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agent.clients import (
    BYOKAuthenticationError,
    ModelAuthenticationError,
    ModelClientError,
    ModelRateLimitError,
)
from agent.request_context import request_id
from agent.settings import get_settings
from api.dependencies import get_image_matcher, get_repository
from api.rate_limit import RateLimitMiddleware
from api.request_budget import RequestBudgetMiddleware
from api.routes import router
from game.rate_limit import RateLimiter

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_repository()
    # Load the optional scene matcher off the request path. It stays off until
    # enabled, and an unusable embedding index falls back to exact curated
    # matches instead of failing startup.
    get_image_matcher()
    yield


app = FastAPI(
    title="Inkdeep API",
    description="Solo text-adventure API backed by an LLM.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After", "X-Rate-Limit-Scope"],
)


@app.middleware("http")
async def request_id_context(request: Request, call_next):
    token = request_id.set(str(uuid4()))
    try:
        return await call_next(request)
    finally:
        request_id.reset(token)


app.state.rate_limiter = RateLimiter.from_settings(settings)
app.add_middleware(RequestBudgetMiddleware)
# Added last so it wraps the request budget and every route.
app.add_middleware(RateLimitMiddleware)

app.include_router(router)


@app.exception_handler(ModelRateLimitError)
async def model_rate_limit_error_handler(
    request: Request,
    exc: ModelRateLimitError,
) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": str(exc)},
        headers={
            "Retry-After": str(exc.retry_after),
            "X-Rate-Limit-Scope": "provider",
        },
    )


@app.exception_handler(BYOKAuthenticationError)
async def byok_authentication_error_handler(
    request: Request,
    exc: BYOKAuthenticationError,
) -> JSONResponse:
    # The caller owns this secret; never echo the provider body or the value.
    return JSONResponse(
        status_code=401,
        content={"detail": "The provider rejected this key."},
    )


@app.exception_handler(ModelAuthenticationError)
async def model_authentication_error_handler(
    request: Request,
    exc: ModelAuthenticationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "The model provider rejected the server's credentials."},
    )


@app.exception_handler(ModelClientError)
async def model_client_error_handler(
    request: Request,
    exc: ModelClientError,
) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/")
def read_root():
    return {"message": "Welcome to Inkdeep"}


@app.get("/health")
def health():
    """Liveness probe. Render sets RENDER_GIT_COMMIT, which lets the release
    workflow confirm that the new commit is the one serving traffic."""
    commit = os.environ.get("RENDER_GIT_COMMIT", "").strip()
    payload = {"status": "ok"}
    if commit:
        payload["commit"] = commit
    return payload
