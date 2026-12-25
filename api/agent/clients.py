import json
from abc import ABC, abstractmethod
from ipaddress import ip_address
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import google.generativeai as genai

from agent.provider_quota import record_provider_headers
from agent.settings import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_OPENAI_MAX_TOKENS,
    DEFAULT_OPENAI_MODEL,
)


class ModelClientError(RuntimeError):
    """Raised when a model request fails."""


class ModelConfigurationError(ModelClientError):
    """Raised when no usable model configuration is available."""


class ModelAuthenticationError(ModelConfigurationError):
    """Raised when the provider rejects the configured credentials."""


class BYOKAuthenticationError(ModelAuthenticationError):
    """Raised when a caller-supplied provider credential is rejected.

    Kept distinct so the API can answer ``401`` after the request-scoped BYOK
    flag has already been reset by dependency teardown.
    """


class ModelTransportError(ModelClientError):
    """Raised when the provider cannot be reached or times out."""


class ModelProviderError(ModelClientError):
    """Raised when the provider returns an unsuccessful response."""


class ModelEmptyResponseError(ModelProviderError):
    """Raised when a completion has no content, often after a token-budget cut."""


class ModelRateLimitError(ModelClientError):
    """Raised when the provider reports an exhausted quota or rate limit."""

    def __init__(
        self, message: str, retry_after: int = 60, *, scope: str = "provider"
    ) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))
        self.scope = scope


class ModelResponseError(ModelClientError):
    """Raised when model output remains invalid after one repair attempt."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _reasoning_effort(model: str) -> str | None:
    """Keep reasoning models fast and inside low per-minute token windows.

    GPT-OSS on Groq reasons at medium effort by default, which can spend more
    tokens than the prompt and reply together. The structured replies here are
    short, so low effort keeps latency and provider token usage down.
    """

    if "gpt-oss" in model.casefold():
        return "low"
    return None


DEFAULT_RETRY_AFTER = 60


def _retry_after_seconds(headers: object) -> int:
    """Read a numeric ``Retry-After`` without trusting provider error bodies."""

    raw = None
    try:
        raw = headers.get("Retry-After") if headers is not None else None
    except (AttributeError, TypeError):
        raw = None
    if raw:
        try:
            return max(1, int(float(str(raw).strip())))
        except (TypeError, ValueError):
            pass
    return DEFAULT_RETRY_AFTER


def _record_token_usage(total: object) -> None:
    """Count provider-reported tokens without trusting malformed usage data."""

    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        return
    # Import lazily: the limiter lives in the game layer.
    from game.rate_limit import record_model_tokens

    record_model_tokens(total)


def _byok_request() -> bool:
    """Whether this request pays for its own provider calls."""

    # Import lazily: the limiter lives in the game layer.
    from game.rate_limit import rate_limit_byok

    return rate_limit_byok.get()


def _provider_rate_limit_scope() -> str:
    """Tell an exhausted provider quota apart from a temporary rate limit."""

    if _byok_request():
        return "provider"
    # Import lazily to keep the quota cache out of the client module's imports.
    from agent.provider_quota import latest_provider_quota

    quota = latest_provider_quota()
    if quota is not None and quota.remaining_requests == 0:
        return "provider-quota"
    return "provider"


def _rate_limit_message(scope: str) -> str:
    """Explain the limit without leaking provider details."""

    if _byok_request():
        return "Your provider key is rate limited. Try again later."
    if scope == "provider-quota":
        return (
            "The shared demo key has reached its provider quota. "
            "Try again later, or use your own key."
        )
    return "The shared demo key is temporarily rate limited. Try again shortly."


def _record_shared_provider_headers(headers: object) -> None:
    """Keep the shared quota gauge free of another payer's responses."""

    if _byok_request():
        return
    record_provider_headers(headers)


def _is_auth_error(error: Exception) -> bool:
    """Detect Gemini's rejected-key classes without importing grpc types."""

    code = getattr(error, "code", None)
    if code is not None:
        if code in {401, 403}:
            return True
        text = str(code).upper()
        if "UNAUTHENTICATED" in text or "PERMISSION_DENIED" in text:
            return True
    text = str(error).upper()
    return any(
        marker in text
        for marker in (
            "API_KEY_INVALID",
            "API KEY NOT VALID",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
        )
    )


def _is_quota_error(error: Exception) -> bool:
    """Detect Gemini's resource-exhausted class without importing grpc types."""

    code = getattr(error, "code", None)
    if code is not None:
        if code == 429:
            return True
        text = str(code).upper()
        if "RESOURCE_EXHAUSTED" in text or "429" in text:
            return True
    text = str(error).upper()
    return "RESOURCE_EXHAUSTED" in text or "429" in text


class ModelClient(ABC):
    """
    Abstract base class to interface with LLM models.
    """

    @abstractmethod
    def get_response(self, prompt: str) -> str:
        """
        Method to get a response from the model based on the provided prompt.
        """
        pass


class GeminiModelClient(ModelClient):
    """
    Class object for the Gemini model client.
    """

    def __init__(self, api_key: str, model_name: str = DEFAULT_GEMINI_MODEL) -> None:
        """
        Initialize the Gemini model client.

        Args:
            api_key (str): Your Google API key for Gemini access.
            model_name (str): The name of the Gemini model to use.
        """
        self.api_key = api_key
        self.model_name = model_name

    # ``google.generativeai`` keeps the API key in process-global state, so a
    # request-scoped BYOK key could otherwise be used by a concurrent request.
    # Configure and call under one lock; Gemini calls serialize, which is an
    # acceptable cost for the demo and keeps every key inside its request.
    _lock = Lock()

    def get_response(self, prompt: str) -> str:
        """
        Get a response from the Gemini model.

        Args:
            prompt (str): The input prompt string.

        Returns:
            str: The model's response.
        """
        try:
            with self._lock:
                genai.configure(**{"api_key": self.api_key})
                model = genai.GenerativeModel(model_name=self.model_name)
                response = model.generate_content(prompt)
            usage = getattr(response, "usage_metadata", None)
            _record_token_usage(getattr(usage, "total_token_count", None))
            return response.text
        except Exception as e:
            if _is_quota_error(e):
                raise ModelRateLimitError(_rate_limit_message("provider")) from e
            if _is_auth_error(e):
                raise ModelAuthenticationError(
                    "The Gemini provider rejected the API key."
                ) from e
            if _byok_request():
                # Never forward a provider error body for another payer's key.
                raise ModelClientError(
                    "Error communicating with the Gemini model."
                ) from e
            raise ModelClientError(f"Error communicating with Gemini model: {e}") from e


class OpenAIClient(ModelClient):
    """
    Client for the OpenAI chat completions API.
    """

    DEFAULT_SYSTEM_PROMPT = (
        "You are a creative dungeon master for a solo text adventure. "
        "Follow the requested output format exactly."
    )

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_OPENAI_BASE_URL,
        model: str = DEFAULT_OPENAI_MODEL,
        timeout: float = 120.0,
        temperature: float = 0.8,
        max_tokens: int = DEFAULT_OPENAI_MAX_TOKENS,
    ) -> None:
        if not api_key:
            raise ModelConfigurationError("OpenAI API key is not configured")
        try:
            endpoint = urlsplit(base_url)
            host = endpoint.hostname or ""
            try:
                local = ip_address(host).is_loopback
            except ValueError:
                local = host.lower() == "localhost"
            valid = bool(host) and (
                endpoint.scheme == "https" or (endpoint.scheme == "http" and local)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ModelConfigurationError(
                "OpenAI base URL must use HTTPS, except for loopback HTTP endpoints"
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def get_response(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt or self.DEFAULT_SYSTEM_PROMPT,
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        reasoning_effort = _reasoning_effort(self.model)
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                # Groq's edge rejects urllib's default user agent with 403.
                "User-Agent": "Inkdeep/0.1",
            },
            method="POST",
        )

        # Import lazily: request_context uses the typed transport error above.
        from agent.request_context import generation_budget

        budget = generation_budget.get()
        timeout = min(self.timeout, budget.remaining()) if budget else self.timeout
        try:
            with build_opener(_NoRedirects()).open(request, timeout=timeout) as response:
                _record_shared_provider_headers(response.headers)
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                exc.close()
            except OSError:
                pass  # Cleanup must not mask the provider status.
            if exc.code == 429:
                _record_shared_provider_headers(exc.headers)
                scope = _provider_rate_limit_scope()
                raise ModelRateLimitError(
                    _rate_limit_message(scope),
                    _retry_after_seconds(exc.headers),
                    scope=scope,
                ) from exc
            error_class = (
                ModelAuthenticationError if exc.code in {401, 403} else ModelProviderError
            )
            raise error_class(
                f"OpenAI request failed with status {exc.code}"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ModelTransportError(f"OpenAI request failed: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ModelProviderError("OpenAI returned an invalid JSON response") from exc

        usage = body.get("usage") if isinstance(body, dict) else None
        if isinstance(usage, dict):
            _record_token_usage(usage.get("total_tokens"))

        try:
            choice = body["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelProviderError(
                "OpenAI response did not contain message content"
            ) from exc

        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            finish_reason = (
                choice.get("finish_reason") if isinstance(choice, dict) else None
            )
            detail = f" (finish_reason={finish_reason!r})" if finish_reason else ""
            raise ModelEmptyResponseError(
                f"OpenAI returned an empty response{detail}"
            )

        return content.strip()
