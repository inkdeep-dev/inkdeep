from contextvars import ContextVar

# Set at the HTTP boundary and inherited by synchronous route worker threads.
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
