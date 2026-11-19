import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:8080",
    "http://127.0.0.1:8080",
)
DEFAULT_STORAGE = "memory"
DEFAULT_SQLITE_PATH = str(Path(__file__).resolve().parents[1] / "inkdeep.db")
VALID_STORAGE_BACKENDS = {"memory", "sqlite"}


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
    openai_base_url: str
    openai_model: str
    openai_api_key: str | None
    openai_timeout: float
    openai_max_tokens: int
    google_api_key: str | None
    cors_origins: list[str]
    max_floors: int
    max_rerolls: int
    storage: str = DEFAULT_STORAGE
    sqlite_path: str = DEFAULT_SQLITE_PATH
    gemini_model: str = DEFAULT_GEMINI_MODEL


@lru_cache
def get_settings() -> Settings:
    _load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    origins = _env("CORS_ORIGINS")
    storage = (
        _env("INK_DEEP_STORAGE", default=DEFAULT_STORAGE) or DEFAULT_STORAGE
    ).strip().lower()
    if storage not in VALID_STORAGE_BACKENDS:
        raise ValueError(
            f"INK_DEEP_STORAGE must be one of {sorted(VALID_STORAGE_BACKENDS)}, got {storage!r}"
        )
    return Settings(
        openai_base_url=_env(
            "OPENAI_BASE_URL",
            default=DEFAULT_OPENAI_BASE_URL,
        )
        or DEFAULT_OPENAI_BASE_URL,
        openai_model=_env(
            "OPENAI_MODEL",
            default=DEFAULT_OPENAI_MODEL,
        )
        or DEFAULT_OPENAI_MODEL,
        openai_api_key=_env("OPENAI_API_KEY"),
        openai_timeout=float(_env("OPENAI_TIMEOUT", default="120") or "120"),
        openai_max_tokens=int(_env("OPENAI_MAX_TOKENS", default="1200") or "1200"),
        google_api_key=_env("GOOGLE_API_KEY"),
        gemini_model=_env("GEMINI_MODEL", default=DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL,
        cors_origins=[
            origin.strip()
            for origin in (origins.split(",") if origins else DEFAULT_CORS_ORIGINS)
            if origin.strip()
        ],
        max_floors=int(_env("MAX_FLOORS", default="10") or "10"),
        max_rerolls=int(_env("MAX_REROLLS", default="3") or "3"),
        storage=storage,
        sqlite_path=_env("INK_DEEP_SQLITE_PATH", default=DEFAULT_SQLITE_PATH)
        or DEFAULT_SQLITE_PATH,
    )
