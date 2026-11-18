from agent.clients import (
    GeminiModelClient,
    ModelClient,
    ModelConfigurationError,
    OpenAIClient,
)
from agent.settings import Settings, get_settings


def create_model_client(settings: Settings | None = None) -> ModelClient:
    settings = settings or get_settings()
    if settings.openai_api_key:
        return OpenAIClient(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            timeout=settings.openai_timeout,
            max_tokens=settings.openai_max_tokens,
        )
    if settings.google_api_key:
        return GeminiModelClient(settings.google_api_key, model_name=settings.gemini_model)
    raise ModelConfigurationError(
        "No model is configured. Set OPENAI_API_KEY or GOOGLE_API_KEY."
    )
