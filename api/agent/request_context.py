from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event
from time import monotonic, sleep

from agent.clients import ModelTransportError

# Leave time for serialization and delivery before the browser's 120s timeout.
GENERATION_TIMEOUT = 110.0
# A retry must leave enough of the request budget for the provider call itself.
RETRY_CALL_MARGIN = 10.0
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


@dataclass
class GenerationBudget:
    deadline: float = field(default_factory=lambda: monotonic() + GENERATION_TIMEOUT)
    cancelled: Event = field(default_factory=Event)

    def remaining(self) -> float:
        remaining = self.deadline - monotonic()
        if self.cancelled.is_set() or remaining <= 0:
            raise ModelTransportError("Generation request expired or disconnected")
        return remaining


generation_budget: ContextVar[GenerationBudget | None] = ContextVar(
    "generation_budget", default=None
)


def check_generation_budget() -> None:
    budget = generation_budget.get()
    if budget is not None:
        budget.remaining()


def wait_for_retry(seconds: float) -> bool:
    """Wait out a short provider cooldown inside the generation budget.

    Returns ``False`` when the client disconnected or the remaining budget
    cannot fit the wait plus another model call, so the caller can surface the
    original rate-limit error instead of starting a call that would expire.
    """

    delay = max(0.0, float(seconds))
    budget = generation_budget.get()
    if budget is None:
        sleep(delay)
        return True
    try:
        remaining = budget.remaining()
    except ModelTransportError:
        return False
    if delay + RETRY_CALL_MARGIN >= remaining:
        return False
    if budget.cancelled.wait(timeout=delay):
        return False
    try:
        budget.remaining()
    except ModelTransportError:
        return False
    return True
