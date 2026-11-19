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
DAY_SECONDS = 24 * 60 * 60
MINUTE_RETRY_MESSAGE = "Too many model requests. Wait a moment and try again."
GAME_RETRY_MESSAGE = (
    "This adventure has reached its model-call limit. Start a new adventure."
)
DAILY_RETRY_MESSAGE = (
    "The daily model-call budget has been exhausted. Try again tomorrow."
)


@dataclass(frozen=True)
class RateLimitConfig:
    """Runtime limits. A limit at or below zero is disabled."""

    enabled: bool = True
    calls_per_minute: int = 30
    calls_per_game: int = 60
    daily_calls: int = 0


class RateLimitExceeded(Exception):
    """Raised before a provider request when a model-call limit is reached."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))


class RateLimiter:
    """Thread-safe, per-process limiter keyed by session and game."""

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
        self._game_calls: dict[str, int] = {}
        self._daily_day: int | None = None
        self._daily_calls = 0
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
            )
        )

    def reserve(self, session_key: str, game_id: str | None = None) -> None:
        """Reserve one model call or raise ``RateLimitExceeded``."""

        config = self.config
        if not config.enabled:
            return

        now = self._clock()
        with self._lock:
            self._reset_daily(now)
            self._prune_windows(now)

            if config.daily_calls > 0 and self._daily_calls >= config.daily_calls:
                raise RateLimitExceeded(
                    DAILY_RETRY_MESSAGE,
                    self._seconds_until_utc_midnight(now),
                )

            window: deque[float] | None = None
            if config.calls_per_minute > 0:
                window = self._minute_windows.setdefault(session_key, deque())
                cutoff = now - WINDOW_SECONDS
                while window and window[0] <= cutoff:
                    window.popleft()
                if len(window) >= config.calls_per_minute:
                    raise RateLimitExceeded(
                        MINUTE_RETRY_MESSAGE,
                        math.ceil(window[0] + WINDOW_SECONDS - now),
                    )

            if game_id is not None and config.calls_per_game > 0:
                game_calls = self._game_calls.get(game_id, 0)
                if game_calls >= config.calls_per_game:
                    raise RateLimitExceeded(GAME_RETRY_MESSAGE, 60)

            if config.daily_calls > 0:
                self._daily_calls += 1
            if window is not None:
                window.append(now)
            if game_id is not None and config.calls_per_game > 0:
                self._game_calls[game_id] = self._game_calls.get(game_id, 0) + 1

    def _reset_daily(self, now: float) -> None:
        day = int(now // DAY_SECONDS)
        if day != self._daily_day:
            self._daily_day = day
            self._daily_calls = 0

    def _prune_windows(self, now: float) -> None:
        if now - self._last_prune < WINDOW_SECONDS:
            return
        cutoff = now - WINDOW_SECONDS
        for session_key, window in list(self._minute_windows.items()):
            while window and window[0] <= cutoff:
                window.popleft()
            if not window:
                del self._minute_windows[session_key]
        self._last_prune = now

    @staticmethod
    def _seconds_until_utc_midnight(now: float) -> int:
        day = int(now // DAY_SECONDS)
        return max(1, math.ceil((day + 1) * DAY_SECONDS - now))


rate_limiter: ContextVar[RateLimiter | None] = ContextVar(
    "rate_limiter", default=None
)
rate_limit_session: ContextVar[str | None] = ContextVar(
    "rate_limit_session", default=None
)
current_game_id: ContextVar[str | None] = ContextVar(
    "current_game_id", default=None
)


def reserve_model_call() -> None:
    """Count a provider request against the current session and game."""

    limiter = rate_limiter.get()
    session_key = rate_limit_session.get()
    if limiter is not None and session_key:
        limiter.reserve(session_key, current_game_id.get())
