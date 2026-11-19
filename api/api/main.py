from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agent.clients import ModelClientError
from agent.settings import get_settings
from api.dependencies import get_repository
from api.routes import router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_repository()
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
)

app.include_router(router)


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
    return {"status": "ok"}
