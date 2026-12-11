"""Bring-your-own-key (BYOK) credentials for the public demo.

The caller's secret arrives per request through headers and lives only in the
request-scoped :class:`BYOKCredential`. It is never written to ``Settings``, the
repository, a log record, or a game snapshot, and it is not part of any URL or
request body.

Only allowlisted providers, fixed base URLs, and known model IDs are accepted.
A caller-supplied base URL would turn the API into an SSRF probe or a relay that
forwards the secret to an attacker-controlled host, so it is not supported.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent.settings import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_OPENAI_MODEL,
)

OPENAI_PROVIDER = "openai"
GROQ_PROVIDER = "groq"
GEMINI_PROVIDER = "gemini"

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
# Groq retires models on a rolling basis; check GET /openai/v1/models before
# changing this list. The llama-3.3 and llama-3.1 chat models were retired.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"

# Presence and length only. Secret formats differ by provider and change over
# time; rejecting on shape would break valid values without improving safety.
MAX_PROVIDER_KEY_LENGTH = 512


@dataclass(frozen=True)
class ProviderSpec:
    """A provider the API is willing to proxy for, with fixed endpoints."""

    base_url: str | None
    default_model: str
    models: tuple[str, ...]


PROVIDERS: dict[str, ProviderSpec] = {
    OPENAI_PROVIDER: ProviderSpec(
        base_url=DEFAULT_OPENAI_BASE_URL,
        default_model=DEFAULT_OPENAI_MODEL,
        models=(DEFAULT_OPENAI_MODEL, "gpt-4o"),
    ),
    GROQ_PROVIDER: ProviderSpec(
        base_url=GROQ_BASE_URL,
        default_model=DEFAULT_GROQ_MODEL,
        models=(DEFAULT_GROQ_MODEL, "openai/gpt-oss-120b"),
    ),
    GEMINI_PROVIDER: ProviderSpec(
        base_url=None,
        default_model=DEFAULT_GEMINI_MODEL,
        models=(DEFAULT_GEMINI_MODEL, "gemini-2.5-flash"),
    ),
}


class BYOKError(ValueError):
    """Raised when the supplied BYOK headers are unusable.

    The message is safe to return to the caller: it names providers and models
    but never echoes the supplied secret.
    """


@dataclass(frozen=True)
class BYOKCredential:
    """A provider credential resolved for one request only."""

    provider: str
    supplied: str = field(repr=False)
    model: str
    base_url: str | None


def resolve_credential(
    provider: str | None,
    supplied: str | None,
    model: str | None,
    base_url: str | None = None,
) -> BYOKCredential | None:
    """Turn the request headers into a credential, or ``None`` for the demo key.

    Raises :class:`BYOKError` for a custom base URL, an unknown provider or
    model, a missing secret, or an over-long secret.
    """

    if (base_url or "").strip():
        raise BYOKError(
            "Custom provider base URLs are not supported."
        )

    provider = (provider or "").strip().lower()
    supplied = (supplied or "").strip()
    model = (model or "").strip()

    if provider == "" and supplied == "":
        return None
    if provider == "":
        raise BYOKError(
            "X-Provider is required when X-Provider-Key is supplied."
        )
    spec = PROVIDERS.get(provider)
    if spec is None:
        raise BYOKError(
            "Unsupported provider. Expected one of: "
            + ", ".join(sorted(PROVIDERS))
            + "."
        )
    if supplied == "":
        raise BYOKError(
            "X-Provider-Key is required when X-Provider is supplied."
        )
    if len(supplied) > MAX_PROVIDER_KEY_LENGTH:
        raise BYOKError(
            f"X-Provider-Key must be at most {MAX_PROVIDER_KEY_LENGTH} characters."
        )

    selected_model = model or spec.default_model
    if selected_model not in spec.models:
        raise BYOKError(
            f"Unsupported model for {provider}. Expected one of: "
            + ", ".join(spec.models)
            + "."
        )

    return BYOKCredential(
        provider=provider,
        supplied=supplied,
        model=selected_model,
        base_url=spec.base_url,
    )
