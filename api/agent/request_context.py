from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event
from time import monotonic

from agent.clients import ModelTransportError

# Leave time for serialization and delivery before the browser's 120s timeout.
GENERATION_TIMEOUT = 110.0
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
