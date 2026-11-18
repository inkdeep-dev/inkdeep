import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_FHGENIE_URL = "https://fhgenie.fraunhofer.de/v1"
DEFAULT_FHGENIE_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:8080",
    "http://127.0.0.1:8080",
)


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


@dataclass(frozen=True)
class Settings:
    fhgenie_url: str
    fhgenie_model: str
    fhgenie_api_key: str | None
    fhgenie_timeout: float
    fhgenie_max_tokens: int
    google_api_key: str | None
    cors_origins: list[str]
    max_floors: int
    max_rerolls: int


@lru_cache
def get_settings() -> Settings:
    _load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    origins = _env("CORS_ORIGINS")
    return Settings(
        fhgenie_url=_env(
            "FHGENIE_API_URL",
            "LLM_PROVIDER_URL",
            "LLM_CLIENT_URL",
            default=DEFAULT_FHGENIE_URL,
        )
        or DEFAULT_FHGENIE_URL,
        fhgenie_model=_env(
            "FHGENIE_MODEL",
            "LLM_PROVIDER_MODEL",
            "LLM_CLIENT_MODEL",
            default=DEFAULT_FHGENIE_MODEL,
        )
        or DEFAULT_FHGENIE_MODEL,
        fhgenie_api_key=_env(
            "FHGENIE_API_KEY",
            "LLM_PROVIDER_KEY",
            "LLM_CLIENT_SECRET",
            "OPENAI_API_KEY",
        ),
        fhgenie_timeout=float(_env("FHGENIE_TIMEOUT", default="120") or "120"),
        fhgenie_max_tokens=int(_env("FHGENIE_MAX_TOKENS", default="1200") or "1200"),
        google_api_key=_env("GOOGLE_API_KEY"),
        cors_origins=[
            origin.strip()
            for origin in (origins.split(",") if origins else DEFAULT_CORS_ORIGINS)
            if origin.strip()
        ],
        max_floors=int(_env("MAX_FLOORS", default="10") or "10"),
        max_rerolls=int(_env("MAX_REROLLS", default="3") or "3"),
    )
