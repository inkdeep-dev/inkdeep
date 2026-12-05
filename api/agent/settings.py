import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
# Reasoning models spend output tokens on hidden reasoning as well as content,
# so a small cap can return an empty or truncated reply. Keep room for both.
DEFAULT_OPENAI_MAX_TOKENS = 4000
DEFAULT_CORS_ORIGINS = (
    "http://localhost:8080",
    "http://127.0.0.1:8080",
)
DEFAULT_STORAGE = "memory"
# ``0`` disables each retention limit and preserves unbounded behavior.
DEFAULT_GAME_TTL_HOURS = 0.0
DEFAULT_MAX_GAMES = 0
DEFAULT_MAX_FLOORS = 15
DEFAULT_MAX_REROLLS = 3
DEFAULT_SQLITE_PATH = str(Path(__file__).resolve().parents[1] / "inkdeep.db")
DEFAULT_RATE_LIMIT_ENABLED = True
DEFAULT_RATE_LIMIT_CALLS_PER_MINUTE = 30
DEFAULT_RATE_LIMIT_CALLS_PER_GAME = 60
DEFAULT_RATE_LIMIT_DAILY_CALLS = 0
DEFAULT_RATE_LIMIT_DAILY_CALLS_PER_IP = 0
DEFAULT_RATE_LIMIT_DAILY_TOKENS = 0
# Rough UI-only estimate for translating a token budget into full runs. The
# limiter never uses this; deployments can tune it against measured runs.
DEFAULT_DEMO_TOKENS_PER_RUN = 60_000
DEFAULT_RATE_LIMIT_GAMES_PER_HOUR = 20
DEFAULT_MAX_TURNS = 40
DEFAULT_MAX_ACTION_LENGTH = 500
DEFAULT_MODEL = "auto"
DEFAULT_FAKE_DELAY_MS = 0
DEFAULT_FAKE_FAIL_MODE = "none"
DEFAULT_IMAGES_ENABLED = False
DEFAULT_IMAGE_LIBRARY_PATH = str(
    Path(__file__).resolve().parents[1] / "game" / "data" / "image_library.json"
)
DEFAULT_IMAGE_EMBEDDINGS_PATH = str(
    Path(__file__).resolve().parents[1] / "game" / "data" / "image_embeddings.json"
)
DEFAULT_IMAGE_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_IMAGE_EMBEDDING_DIMENSIONS = 384
DEFAULT_IMAGE_MATCH_THRESHOLD = 0.45
DEFAULT_IMAGE_MATCH_MARGIN = 0.05
DEFAULT_IMAGE_MISS_LOG_PATH = str(
    Path(__file__).resolve().parents[1] / "asset_misses.jsonl"
)
# Bootstrap-only: Cloudflare Workers AI text-to-image, used by
# ``scripts/bootstrap_images.py --provider cloudflare``. Never called at runtime.
DEFAULT_CLOUDFLARE_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
VALID_STORAGE_BACKENDS = {"memory", "sqlite"}
VALID_MODELS = {"auto", "openai", "gemini", "fake"}
VALID_FAKE_FAIL_MODES = {"none", "timeout", "invalid-json", "http-500", "http-502"}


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


def _env_non_negative_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"{name} must be a non-negative integer, got {raw!r}"
        ) from exc
    if value < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {raw!r}")
    return value


def _env_non_negative_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"{name} must be a non-negative number, got {raw!r}"
        ) from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative number, got {raw!r}")
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean, got {raw!r}")


def _env_ratio(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number between 0 and 1, got {raw!r}") from exc
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a number between 0 and 1, got {raw!r}")
    return value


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
    # Bounded retention for stored games. ``0`` disables each limit.
    game_ttl_hours: float = DEFAULT_GAME_TTL_HOURS
    max_games: int = DEFAULT_MAX_GAMES
    gemini_model: str = DEFAULT_GEMINI_MODEL
    rate_limit_enabled: bool = DEFAULT_RATE_LIMIT_ENABLED
    rate_limit_calls_per_minute: int = DEFAULT_RATE_LIMIT_CALLS_PER_MINUTE
    rate_limit_calls_per_game: int = DEFAULT_RATE_LIMIT_CALLS_PER_GAME
    rate_limit_daily_calls: int = DEFAULT_RATE_LIMIT_DAILY_CALLS
    rate_limit_daily_calls_per_ip: int = DEFAULT_RATE_LIMIT_DAILY_CALLS_PER_IP
    rate_limit_daily_tokens: int = DEFAULT_RATE_LIMIT_DAILY_TOKENS
    demo_tokens_per_run: int = DEFAULT_DEMO_TOKENS_PER_RUN
    rate_limit_games_per_hour: int = DEFAULT_RATE_LIMIT_GAMES_PER_HOUR
    max_turns: int = DEFAULT_MAX_TURNS
    max_action_length: int = DEFAULT_MAX_ACTION_LENGTH
    model: str = DEFAULT_MODEL
    fake_delay_ms: int = DEFAULT_FAKE_DELAY_MS
    fake_fail_mode: str = DEFAULT_FAKE_FAIL_MODE
    # When set, every game starts from this seed instead of a random one. The
    # dice, loot, and encounter ids become reproducible, which the end-to-end
    # fake-model runs need in order to be repeatable.
    rng_seed: int | None = None
    # Encounter images are opt-in and fully disabled until the committed
    # library and its vectors both validate.
    images_enabled: bool = DEFAULT_IMAGES_ENABLED
    image_library_path: str = DEFAULT_IMAGE_LIBRARY_PATH
    image_embeddings_path: str = DEFAULT_IMAGE_EMBEDDINGS_PATH
    image_embedding_model: str = DEFAULT_IMAGE_EMBEDDING_MODEL
    image_embedding_dimensions: int = DEFAULT_IMAGE_EMBEDDING_DIMENSIONS
    image_embedding_cache_dir: str | None = None
    image_match_threshold: float = DEFAULT_IMAGE_MATCH_THRESHOLD
    image_match_margin: float = DEFAULT_IMAGE_MATCH_MARGIN
    image_miss_log_path: str | None = DEFAULT_IMAGE_MISS_LOG_PATH
    # Offline library growth only; the API never reads these.
    cloudflare_account_id: str | None = None
    cloudflare_api_token: str | None = None
    cloudflare_image_model: str = DEFAULT_CLOUDFLARE_IMAGE_MODEL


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
    model = (_env("INK_DEEP_MODEL", default=DEFAULT_MODEL) or DEFAULT_MODEL).strip().lower()
    if model not in VALID_MODELS:
        raise ValueError(
            f"INK_DEEP_MODEL must be one of {sorted(VALID_MODELS)}, got {model!r}"
        )
    delay_raw = (
        _env("INK_DEEP_FAKE_DELAY_MS", default=str(DEFAULT_FAKE_DELAY_MS))
        or str(DEFAULT_FAKE_DELAY_MS)
    )
    try:
        fake_delay_ms = int(delay_raw)
    except ValueError as exc:
        raise ValueError(
            f"INK_DEEP_FAKE_DELAY_MS must be a non-negative integer, got {delay_raw!r}"
        ) from exc
    if fake_delay_ms < 0:
        raise ValueError(
            f"INK_DEEP_FAKE_DELAY_MS must be a non-negative integer, got {delay_raw!r}"
        )
    fake_fail_mode = (
        _env("INK_DEEP_FAKE_FAIL_MODE", default=DEFAULT_FAKE_FAIL_MODE)
        or DEFAULT_FAKE_FAIL_MODE
    ).strip().lower()
    if fake_fail_mode not in VALID_FAKE_FAIL_MODES:
        raise ValueError(
            "INK_DEEP_FAKE_FAIL_MODE must be one of "
            f"{sorted(VALID_FAKE_FAIL_MODES)}, got {fake_fail_mode!r}"
        )
    seed_raw = _env("INK_DEEP_RNG_SEED")
    rng_seed: int | None = None
    if seed_raw is not None:
        try:
            rng_seed = int(seed_raw.strip())
        except ValueError as exc:
            raise ValueError(
                f"INK_DEEP_RNG_SEED must be a non-negative integer, got {seed_raw!r}"
            ) from exc
        if rng_seed < 0:
            raise ValueError(
                f"INK_DEEP_RNG_SEED must be a non-negative integer, got {seed_raw!r}"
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
        openai_max_tokens=int(
            _env("OPENAI_MAX_TOKENS", default=str(DEFAULT_OPENAI_MAX_TOKENS))
            or str(DEFAULT_OPENAI_MAX_TOKENS)
        ),
        google_api_key=_env("GOOGLE_API_KEY"),
        cloudflare_account_id=_env("CLOUDFLARE_ACCOUNT_ID"),
        cloudflare_api_token=_env("CLOUDFLARE_API_TOKEN"),
        cloudflare_image_model=_env(
            "CLOUDFLARE_IMAGE_MODEL", default=DEFAULT_CLOUDFLARE_IMAGE_MODEL
        )
        or DEFAULT_CLOUDFLARE_IMAGE_MODEL,
        gemini_model=_env("GEMINI_MODEL", default=DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL,
        cors_origins=[
            origin.strip()
            for origin in (origins.split(",") if origins else DEFAULT_CORS_ORIGINS)
            if origin.strip()
        ],
        max_floors=int(
            _env("MAX_FLOORS", default=str(DEFAULT_MAX_FLOORS)) or DEFAULT_MAX_FLOORS
        ),
        max_rerolls=int(
            _env("MAX_REROLLS", default=str(DEFAULT_MAX_REROLLS)) or DEFAULT_MAX_REROLLS
        ),
        storage=storage,
        sqlite_path=_env("INK_DEEP_SQLITE_PATH", default=DEFAULT_SQLITE_PATH)
        or DEFAULT_SQLITE_PATH,
        game_ttl_hours=_env_non_negative_float(
            "INK_DEEP_GAME_TTL_HOURS", DEFAULT_GAME_TTL_HOURS
        ),
        max_games=_env_non_negative_int("INK_DEEP_MAX_GAMES", DEFAULT_MAX_GAMES),
        rate_limit_enabled=_env_bool(
            "RATE_LIMIT_ENABLED", DEFAULT_RATE_LIMIT_ENABLED
        ),
        rate_limit_calls_per_minute=int(
            _env(
                "RATE_LIMIT_CALLS_PER_MINUTE",
                default=str(DEFAULT_RATE_LIMIT_CALLS_PER_MINUTE),
            )
            or DEFAULT_RATE_LIMIT_CALLS_PER_MINUTE
        ),
        rate_limit_calls_per_game=int(
            _env(
                "RATE_LIMIT_CALLS_PER_GAME",
                default=str(DEFAULT_RATE_LIMIT_CALLS_PER_GAME),
            )
            or DEFAULT_RATE_LIMIT_CALLS_PER_GAME
        ),
        rate_limit_daily_calls=int(
            _env(
                "RATE_LIMIT_DAILY_CALLS",
                default=str(DEFAULT_RATE_LIMIT_DAILY_CALLS),
            )
            or DEFAULT_RATE_LIMIT_DAILY_CALLS
        ),
        rate_limit_daily_calls_per_ip=int(
            _env(
                "RATE_LIMIT_DAILY_CALLS_PER_IP",
                default=str(DEFAULT_RATE_LIMIT_DAILY_CALLS_PER_IP),
            )
            or DEFAULT_RATE_LIMIT_DAILY_CALLS_PER_IP
        ),
        rate_limit_daily_tokens=int(
            _env(
                "RATE_LIMIT_DAILY_TOKENS",
                default=str(DEFAULT_RATE_LIMIT_DAILY_TOKENS),
            )
            or DEFAULT_RATE_LIMIT_DAILY_TOKENS
        ),
        demo_tokens_per_run=int(
            _env(
                "DEMO_TOKENS_PER_RUN",
                default=str(DEFAULT_DEMO_TOKENS_PER_RUN),
            )
            or DEFAULT_DEMO_TOKENS_PER_RUN
        ),
        rate_limit_games_per_hour=int(
            _env(
                "RATE_LIMIT_GAMES_PER_HOUR",
                default=str(DEFAULT_RATE_LIMIT_GAMES_PER_HOUR),
            )
            or DEFAULT_RATE_LIMIT_GAMES_PER_HOUR
        ),
        max_turns=int(_env("MAX_TURNS", default=str(DEFAULT_MAX_TURNS)) or DEFAULT_MAX_TURNS),
        max_action_length=int(
            _env("MAX_ACTION_LENGTH", default=str(DEFAULT_MAX_ACTION_LENGTH))
            or DEFAULT_MAX_ACTION_LENGTH
        ),
        model=model,
        fake_delay_ms=fake_delay_ms,
        fake_fail_mode=fake_fail_mode,
        rng_seed=rng_seed,
        images_enabled=_env_bool(
            "INK_DEEP_IMAGES_ENABLED", DEFAULT_IMAGES_ENABLED
        ),
        image_library_path=_env(
            "INK_DEEP_IMAGE_LIBRARY", default=DEFAULT_IMAGE_LIBRARY_PATH
        )
        or DEFAULT_IMAGE_LIBRARY_PATH,
        image_embeddings_path=_env(
            "INK_DEEP_IMAGE_EMBEDDINGS", default=DEFAULT_IMAGE_EMBEDDINGS_PATH
        )
        or DEFAULT_IMAGE_EMBEDDINGS_PATH,
        image_embedding_model=_env(
            "INK_DEEP_IMAGE_EMBEDDING_MODEL",
            default=DEFAULT_IMAGE_EMBEDDING_MODEL,
        )
        or DEFAULT_IMAGE_EMBEDDING_MODEL,
        image_embedding_dimensions=int(
            _env(
                "INK_DEEP_IMAGE_EMBEDDING_DIMENSIONS",
                default=str(DEFAULT_IMAGE_EMBEDDING_DIMENSIONS),
            )
            or DEFAULT_IMAGE_EMBEDDING_DIMENSIONS
        ),
        image_embedding_cache_dir=_env("INK_DEEP_IMAGE_EMBEDDING_CACHE"),
        image_match_threshold=_env_ratio(
            "INK_DEEP_IMAGE_MATCH_THRESHOLD", DEFAULT_IMAGE_MATCH_THRESHOLD
        ),
        image_match_margin=_env_ratio(
            "INK_DEEP_IMAGE_MATCH_MARGIN", DEFAULT_IMAGE_MATCH_MARGIN
        ),
        image_miss_log_path=_env(
            "INK_DEEP_IMAGE_MISS_LOG", default=DEFAULT_IMAGE_MISS_LOG_PATH
        )
        or None,
    )
