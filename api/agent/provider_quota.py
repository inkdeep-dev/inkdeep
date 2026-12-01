"""Latest provider-reported rate-limit headers, cached per process.

Only the four documented quota fields are kept. Headers, keys, and provider
error bodies are never logged or exposed.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock

_REMAINING_REQUESTS = "x-ratelimit-remaining-requests"
_LIMIT_REQUESTS = "x-ratelimit-limit-requests"
_RESET_REQUESTS = "x-ratelimit-reset-requests"
_REMAINING_TOKENS = "x-ratelimit-remaining-tokens"


@dataclass(frozen=True)
class ProviderQuota:
    """Advisory quota from the last provider response. Values are org-wide."""

    remaining_requests: int | None = None
    limit_requests: int | None = None
    reset_requests: str | None = None
    remaining_tokens: int | None = None


_lock = Lock()
_latest: ProviderQuota | None = None


def _header(headers: object, name: str) -> object | None:
    getter = getattr(headers, "get", None)
    if callable(getter):
        try:
            value = getter(name)
        except (AttributeError, TypeError):
            value = None
        if value is not None:
            return value

    items = getattr(headers, "items", None)
    if callable(items):
        try:
            for key, value in items():
                if str(key).lower() == name:
                    return value
        except (AttributeError, TypeError):
            pass
    return None


def _int_header(headers: object, name: str) -> int | None:
    raw = _header(headers, name)
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _text_header(headers: object, name: str) -> str | None:
    raw = _header(headers, name)
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    return value or None


def record_provider_headers(headers: object) -> None:
    """Keep the latest quota headers without trusting anything else."""

    global _latest
    if headers is None:
        return

    quota = ProviderQuota(
        remaining_requests=_int_header(headers, _REMAINING_REQUESTS),
        limit_requests=_int_header(headers, _LIMIT_REQUESTS),
        reset_requests=_text_header(headers, _RESET_REQUESTS),
        remaining_tokens=_int_header(headers, _REMAINING_TOKENS),
    )
    if quota == ProviderQuota():
        return
    with _lock:
        _latest = quota


def latest_provider_quota() -> ProviderQuota | None:
    """Return the last quota snapshot, or ``None`` before the first call."""

    with _lock:
        return _latest


def reset_provider_quota() -> None:
    """Forget the cached snapshot (tests only)."""

    global _latest
    with _lock:
        _latest = None
