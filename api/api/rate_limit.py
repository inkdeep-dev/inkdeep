"""HTTP middleware that binds the caller's rate-limit identity."""

from starlette.types import ASGIApp, Receive, Scope, Send

from game.rate_limit import rate_limit_identity, rate_limiter


def _bind(var, value):
    """Bind a request-scoped context variable and return its reset handle."""

    return var.set(value)


class RateLimitMiddleware:
    """Resolve a trusted client identity once per request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limiter = getattr(getattr(scope.get("app"), "state", None), "rate_limiter", None)
        limiter_ctx = _bind(rate_limiter, limiter)
        identity_ctx = _bind(rate_limit_identity, _identity_key(scope))
        try:
            await self.app(scope, receive, send)
        finally:
            rate_limit_identity.reset(identity_ctx)
            rate_limiter.reset(limiter_ctx)


def _identity_key(scope: Scope) -> str:
    """Return the trusted client key.

    Uvicorn rewrites ``scope["client"]`` from the forwarding headers only when
    proxy-header handling is enabled and the peer is in
    ``FORWARDED_ALLOW_IPS``. Without that trust, the peer address is the only
    safe identity. The client-supplied ``X-Session-ID`` is deliberately ignored
    because a script can rotate it.
    """

    client = scope.get("client")
    host = client[0] if client else "unknown"
    return f"ip:{host}"
