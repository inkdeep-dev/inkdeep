"""HTTP middleware that binds the caller's rate-limit identity."""

from starlette.types import ASGIApp, Receive, Scope, Send

from game.rate_limit import rate_limit_session, rate_limiter

SESSION_HEADER = b"x-session-id"
MAX_SESSION_KEY_LENGTH = 128


class RateLimitMiddleware:
    """Resolve a session key once per request for ``reserve_model_call``."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limiter = getattr(getattr(scope.get("app"), "state", None), "rate_limiter", None)
        limiter_token = rate_limiter.set(limiter)
        session_token = rate_limit_session.set(_session_key(scope))
        try:
            await self.app(scope, receive, send)
        finally:
            rate_limit_session.reset(session_token)
            rate_limiter.reset(limiter_token)


def _session_key(scope: Scope) -> str:
    headers = dict(scope.get("headers") or [])
    raw_session = headers.get(SESSION_HEADER)
    if raw_session:
        session = raw_session.decode("latin-1").strip()
        if session:
            return f"session:{session[:MAX_SESSION_KEY_LENGTH]}"

    client = scope.get("client")
    host = client[0] if client else "unknown"
    return f"ip:{host}"
