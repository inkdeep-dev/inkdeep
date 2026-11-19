import asyncio
from contextlib import suppress

from agent.request_context import GenerationBudget, generation_budget


class RequestBudgetMiddleware:
    """Observe disconnects even while a synchronous route waits on the model."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        budget = GenerationBudget()
        token = generation_budget.set(budget)
        messages = asyncio.Queue(maxsize=1)

        async def forward_requests():
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    budget.cancelled.set()
                    await messages.put(message)
                    return
                await messages.put(message)

        receiver = asyncio.create_task(forward_requests())
        try:
            await self.app(scope, messages.get, send)
        finally:
            budget.cancelled.set()
            receiver.cancel()
            with suppress(asyncio.CancelledError):
                await receiver
            generation_budget.reset(token)
