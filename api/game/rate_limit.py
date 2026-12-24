"""In-process model-call rate limiting and cost guardrails."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from threading import Lock
from typing import Any

WINDOW_SECONDS = 60.0
HOUR_SECONDS = 60 * 60
DAY_SECONDS = 24 * 60 * 60
MINUTE_RETRY_MESSAGE = "Too many model requests. Wait a moment and try again."
GAME_RETRY_MESSAGE = (
    "This adventure has reached its model-call limit. Start a new adventure."
)
DAILY_RETRY_MESSAGE = (
    "The daily model-call budget has been exhausted. Try again tomorrow."
)
IP_DAILY_RETRY_MESSAGE = (
    "Your daily model-call budget has been exhausted. Try again tomorrow."
)
IP_DAILY_BYOK_RETRY_MESSAGE = (
    "Your daily request budget for your own key has been exhausted. "
    "Try again tomorrow."
)
DAILY_TOKEN_RETRY_MESSAGE = (
    "The daily model-token budget has been exhausted. Try again tomorrow."
)
GAME_CREATION_RETRY_MESSAGE = (
    "Too many adventures started. Wait a moment and try again."
)

# A free-text action spends one call on the assessment and one on the
# resolution, every floor spends one on the next encounter, and the first
# encounter is one more. Suggested options save the assessment call, so this is
# the expensive path and the number the demo budgets against.
CALLS_PER_FREE_TEXT_FLOOR = 3


def estimated_calls_per_run(max_floors: int) -> int:
    """Provider calls one run needs when the player types an action each floor.

    This is an estimate for budget reporting, never a limit: rerolls and repair
    calls cost extra, so the real run can be slightly more expensive.
    """

    return max(1, CALLS_PER_FREE_TEXT_FLOOR * max(0, int(max_floors)) + 1)


@dataclass(frozen=True)
class RateLimitConfig:
    """Runtime limits. A limit at or below zero is disabled."""

    enabled: bool = True
    calls_per_minute: int = 30
    calls_per_game: int = 60
    daily_calls: int = 0
    daily_calls_per_ip: int = 0
    daily_tokens: int = 0
    games_per_hour: int = 20


@dataclass(frozen=True)
class BudgetStatus:
    """Snapshot of the process-wide daily model-call budget."""

    enabled: bool
    limit: int
    used: int
    remaining: int | None
    resets_at: int


@dataclass(frozen=True)
class TokenBudgetStatus:
    """Snapshot of the process-wide daily model-token budget."""

    enabled: bool
    limit: int
    used: int
    remaining: int | None


class RateLimitExceeded(Exception):
    """Raised before a provider request when a model-call limit is reached."""

    def __init__(self, message: str, retry_after: int, *, scope: str) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))
        self.scope = scope


class RateLimiter:
    """Thread-safe, per-process limiter keyed by client IP and game."""

    def __init__(
        self,
        config: RateLimitConfig | None = None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.config = config or RateLimitConfig()
        self._clock = clock
        self._lock = Lock()
        self._minute_windows: dict[str, deque[float]] = {}
        self._game_creation_windows: dict[str, deque[float]] = {}
        self._game_calls: dict[str, int] = {}
        self._daily_day: int | None = None
        self._daily_calls = 0
        self._daily_tokens = 0
        self._ip_daily_calls: dict[str, int] = {}
        # BYOK gets its own per-IP day bucket. It cannot drain the shared
        # process-wide budget or the visitor's shared per-IP allowance.
        self._ip_daily_byok_calls: dict[str, int] = {}
        self._last_prune = 0.0

    @classmethod
    def from_settings(cls, settings: Any) -> RateLimiter:
        """Build a limiter without importing the settings module into the domain."""

        return cls(
            RateLimitConfig(
                enabled=bool(settings.rate_limit_enabled),
                calls_per_minute=int(settings.rate_limit_calls_per_minute),
                calls_per_game=int(settings.rate_limit_calls_per_game),
                daily_calls=int(settings.rate_limit_daily_calls),
                daily_calls_per_ip=int(settings.rate_limit_daily_calls_per_ip),
                daily_tokens=int(settings.rate_limit_daily_tokens),
                games_per_hour=int(settings.rate_limit_games_per_hour),
            )
        )

    def reserve(
        self,
        identity: str,
        game_id: str | None = None,
        *,
        byok: bool = False,
    ) -> None:
        """Reserve one model call or raise ``RateLimitExceeded``.

        ``identity`` is the trusted client key (the connection IP). BYOK traffic
        still consumes the minute and per-game limits but not the shared daily
        budget, because the caller pays the provider directly. It uses a
        separate per-IP day bucket so it can neither drain the shared budget nor
        run without any daily cap when one is configured.
        """

        config = self.config
        if not config.enabled:
            return

        now = self._clock()
        with self._lock:
            self._reset_daily(now)
            self._prune_windows(now)

            if not byok:
                if config.daily_calls > 0 and self._daily_calls >= config.daily_calls:
                    raise RateLimitExceeded(
                        DAILY_RETRY_MESSAGE,
                        self._seconds_until_utc_midnight(now),
                        scope="daily",
                    )
                if (
                    config.daily_calls_per_ip > 0
                    and self._ip_daily_calls.get(identity, 0)
                    >= config.daily_calls_per_ip
                ):
                    raise RateLimitExceeded(
                        IP_DAILY_RETRY_MESSAGE,
                        self._seconds_until_utc_midnight(now),
                        scope="daily-ip",
                    )
                if (
                    config.daily_tokens > 0
                    and self._daily_tokens >= config.daily_tokens
                ):
                    raise RateLimitExceeded(
                        DAILY_TOKEN_RETRY_MESSAGE,
                        self._seconds_until_utc_midnight(now),
                        scope="daily-token",
                    )
            elif (
                config.daily_calls_per_ip > 0
                and self._ip_daily_byok_calls.get(identity, 0)
                >= config.daily_calls_per_ip
            ):
                raise RateLimitExceeded(
                    IP_DAILY_BYOK_RETRY_MESSAGE,
                    self._seconds_until_utc_midnight(now),
                    scope="daily-ip-byok",
                )

            window: deque[float] | None = None
            if config.calls_per_minute > 0:
                window = self._minute_windows.setdefault(identity, deque())
                cutoff = now - WINDOW_SECONDS
                while window and window[0] <= cutoff:
                    window.popleft()
                if len(window) >= config.calls_per_minute:
                    raise RateLimitExceeded(
                        MINUTE_RETRY_MESSAGE,
                        math.ceil(window[0] + WINDOW_SECONDS - now),
                        scope="minute",
                    )

            if game_id is not None and config.calls_per_game > 0:
                game_calls = self._game_calls.get(game_id, 0)
                if game_calls >= config.calls_per_game:
                    raise RateLimitExceeded(GAME_RETRY_MESSAGE, 60, scope="game")

            if not byok:
                if config.daily_calls > 0:
                    self._daily_calls += 1
                if config.daily_calls_per_ip > 0:
                    self._ip_daily_calls[identity] = (
                        self._ip_daily_calls.get(identity, 0) + 1
                    )
            elif config.daily_calls_per_ip > 0:
                self._ip_daily_byok_calls[identity] = (
                    self._ip_daily_byok_calls.get(identity, 0) + 1
                )
            if window is not None:
                window.append(now)
            if game_id is not None and config.calls_per_game > 0:
                self._game_calls[game_id] = self._game_calls.get(game_id, 0) + 1

    def reserve_game_creation(self, identity: str) -> None:
        """Limit how many games one client can create without model calls."""

        config = self.config
        if not config.enabled or config.games_per_hour <= 0:
            return

        now = self._clock()
        with self._lock:
            self._prune_windows(now)
            window = self._game_creation_windows.setdefault(identity, deque())
            cutoff = now - HOUR_SECONDS
            while window and window[0] <= cutoff:
                window.popleft()
            if len(window) >= config.games_per_hour:
                raise RateLimitExceeded(
                    GAME_CREATION_RETRY_MESSAGE,
                    math.ceil(window[0] + HOUR_SECONDS - now),
                    scope="game-creation",
                )
            window.append(now)

    def budget(self) -> BudgetStatus:
        """Return the process-wide daily budget with used and remaining counts."""

        now = self._clock()
        with self._lock:
            self._reset_daily(now)
            limit = self.config.daily_calls
            enabled = limit > 0
            used = self._daily_calls
            return BudgetStatus(
                enabled=enabled,
                limit=max(0, limit),
                used=used,
                remaining=max(0, limit - used) if enabled else None,
                resets_at=math.ceil(
                    (int(now // DAY_SECONDS) + 1) * DAY_SECONDS
                ),
            )

    def token_budget(self) -> TokenBudgetStatus:
        """Return the process-wide daily token budget."""

        now = self._clock()
        with self._lock:
            self._reset_daily(now)
            limit = self.config.daily_tokens
            enabled = limit > 0
            used = self._daily_tokens
            return TokenBudgetStatus(
                enabled=enabled,
                limit=max(0, limit),
                used=used,
                remaining=max(0, limit - used) if enabled else None,
            )

    def record_tokens(self, tokens: int, *, byok: bool = False) -> None:
        """Add actual provider token usage to the process-wide daily budget."""

        config = self.config
        if not config.enabled or config.daily_tokens <= 0 or byok or tokens <= 0:
            return
        now = self._clock()
        with self._lock:
            self._reset_daily(now)
            self._daily_tokens += int(tokens)

    def _reset_daily(self, now: float) -> None:
        day = int(now // DAY_SECONDS)
        if day != self._daily_day:
            self._daily_day = day
            self._daily_calls = 0
            self._daily_tokens = 0
            self._ip_daily_calls.clear()
            self._ip_daily_byok_calls.clear()

    def _prune_windows(self, now: float) -> None:
        if now - self._last_prune < WINDOW_SECONDS:
            return
        cutoff = now - WINDOW_SECONDS
        for identity, window in list(self._minute_windows.items()):
            while window and window[0] <= cutoff:
                window.popleft()
            if not window:
                del self._minute_windows[identity]

        cutoff = now - HOUR_SECONDS
        for identity, window in list(self._game_creation_windows.items()):
            while window and window[0] <= cutoff:
                window.popleft()
            if not window:
                del self._game_creation_windows[identity]

        self._last_prune = now

    @staticmethod
    def _seconds_until_utc_midnight(now: float) -> int:
        day = int(now // DAY_SECONDS)
        return max(1, math.ceil((day + 1) * DAY_SECONDS - now))


rate_limiter: ContextVar[RateLimiter | None] = ContextVar(
    "rate_limiter", default=None
)
rate_limit_identity: ContextVar[str | None] = ContextVar(
    "rate_limit_identity", default=None
)
# Set by the bring-your-own-key dependency (#107) only after it resolves a
# supplied key. Never infer it from an unvalidated client header.
rate_limit_byok: ContextVar[bool] = ContextVar(
    "rate_limit_byok", default=False
)
current_game_id: ContextVar[str | None] = ContextVar(
    "current_game_id", default=None
)


def reserve_model_call() -> None:
    """Count a provider request against the current client and game."""

    limiter = rate_limiter.get()
    identity = rate_limit_identity.get()
    if limiter is not None and identity:
        limiter.reserve(
            identity,
            current_game_id.get(),
            byok=rate_limit_byok.get(),
        )


def reserve_game_creation() -> None:
    """Count a game creation against the current client."""

    limiter = rate_limiter.get()
    identity = rate_limit_identity.get()
    if limiter is not None and identity:
        limiter.reserve_game_creation(identity)


def record_model_tokens(tokens: int) -> None:
    """Count provider-reported tokens against the shared daily budget."""

    limiter = rate_limiter.get()
    if limiter is not None:
        limiter.record_tokens(tokens, byok=rate_limit_byok.get())
