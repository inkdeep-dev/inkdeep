from agent.byok import BYOKCredential
from agent.clients import (
    GeminiModelClient,
    ModelClient,
    ModelConfigurationError,
    OpenAIClient,
)
from agent.fake import FakeModel
from agent.settings import VALID_MODELS, Settings, get_settings


def create_model_client(
    settings: Settings | None = None,
    *,
    credential: BYOKCredential | None = None,
) -> ModelClient:
    """Build the model client for this request.

    ``credential`` is a bring-your-own-key credential resolved by the API
    dependency. It overrides the configured provider for this request only; the
    fake model still wins so tests and local runs never leave the process.
    """

    settings = settings or get_settings()
    if settings.model not in VALID_MODELS:
        raise ModelConfigurationError(
            f"Unsupported model {settings.model!r}; expected one of {sorted(VALID_MODELS)}"
        )
    if settings.model == "fake":
        return FakeModel(
            delay_ms=settings.fake_delay_ms,
            fail_mode=settings.fake_fail_mode,
        )
    if credential is not None:
        if credential.base_url is None:
            return GeminiModelClient(credential.supplied, model_name=credential.model)
        return OpenAIClient(
            credential.supplied,
            base_url=credential.base_url,
            model=credential.model,
            timeout=settings.openai_timeout,
            max_tokens=settings.openai_max_tokens,
        )
    if settings.model == "openai":
        if not settings.openai_api_key:
            raise ModelConfigurationError("OPENAI_API_KEY is required when INK_DEEP_MODEL=openai")
        return OpenAIClient(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            timeout=settings.openai_timeout,
            max_tokens=settings.openai_max_tokens,
        )
    if settings.model == "gemini":
        if not settings.google_api_key:
            raise ModelConfigurationError("GOOGLE_API_KEY is required when INK_DEEP_MODEL=gemini")
        return GeminiModelClient(settings.google_api_key, model_name=settings.gemini_model)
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
