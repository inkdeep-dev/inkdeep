from agent.clients import (
    FHGenieClient,
    GeminiModelClient,
    ModelClient,
    ModelConfigurationError,
)
from agent.settings import Settings, get_settings


def create_model_client(settings: Settings | None = None) -> ModelClient:
    settings = settings or get_settings()
    if settings.fhgenie_api_key:
        return FHGenieClient(
            api_key=settings.fhgenie_api_key,
            base_url=settings.fhgenie_url,
            model=settings.fhgenie_model,
            timeout=settings.fhgenie_timeout,
            max_tokens=settings.fhgenie_max_tokens,
        )
    if settings.google_api_key:
        return GeminiModelClient(settings.google_api_key)
    raise ModelConfigurationError(
        "No model is configured. Set FHGENIE_API_KEY or GOOGLE_API_KEY."
    )
