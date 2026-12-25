import io
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import pytest

from agent.clients import (
    ModelAuthenticationError,
    ModelConfigurationError,
    ModelEmptyResponseError,
    ModelProviderError,
    ModelRateLimitError,
    ModelTransportError,
    OpenAIClient,
)
from agent.provider_quota import ProviderQuota, latest_provider_quota
from agent.settings import DEFAULT_OPENAI_MAX_TOKENS


def _response(body: dict, headers: dict | None = None) -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps(body).encode("utf-8")
    response.headers = headers or {}
    response.__enter__.return_value = response
    return response


@patch("agent.clients.build_opener")
def test_openai_client_sends_chat_completion(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": "A dark tower."}}]}
    )
    client = OpenAIClient(
        api_key="secret",
        base_url="https://example.test/v1/",
        model="test-model",
    )

    result = client.get_response("Describe a tower.")

    assert result == "A dark tower."
    assert mock_urlopen.return_value.open.call_args.kwargs["timeout"] == 120.0
    request = mock_urlopen.return_value.open.call_args.args[0]
    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer secret"
    assert request.get_header("User-agent") == "Inkdeep/0.1"
    payload = json.loads(request.data)
    assert payload["model"] == "test-model"
    assert payload["max_tokens"] == DEFAULT_OPENAI_MAX_TOKENS
    assert "reasoning_effort" not in payload
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1] == {
        "role": "user",
        "content": "Describe a tower.",
    }


@patch("agent.clients.build_opener")
def test_openai_client_uses_low_reasoning_effort_for_gpt_oss(
    mock_urlopen: MagicMock,
) -> None:
    mock_urlopen.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": "A dark tower."}}]}
    )
    client = OpenAIClient(
        api_key="<REDACTED:credential>",
        base_url="https://api.groq.com/openai/v1",
        model="openai/gpt-oss-20b",
    )

    client.get_response("Describe a tower.")

    request = mock_urlopen.return_value.open.call_args.args[0]
    payload = json.loads(request.data)
    assert payload["reasoning_effort"] == "low"


def test_openai_client_requires_api_key() -> None:
    with pytest.raises(ModelConfigurationError):
        OpenAIClient(api_key="")


@patch("agent.clients.build_opener")
def test_openai_client_reports_http_errors(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        500,
        "Server error",
        None,
        io.BytesIO(b'{"detail": "model overloaded"}'),
    )
    client = OpenAIClient(api_key="secret")

    with pytest.raises(ModelProviderError, match="status 500"):
        client.get_response("Describe a tower.")


@patch("agent.clients.build_opener")
def test_openai_client_reports_authentication_errors(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        401,
        "Unauthorized",
        None,
        io.BytesIO(b'{"detail": "bad key"}'),
    )
    client = OpenAIClient(api_key="secret")

    with pytest.raises(ModelAuthenticationError, match="status 401"):
        client.get_response("Describe a tower.")


@patch("agent.clients.build_opener")
def test_openai_client_maps_429_to_rate_limit_error(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        429,
        "Too Many Requests",
        {"Retry-After": "12"},
        io.BytesIO(b'{"detail": "quota"}'),
    )
    client = OpenAIClient("<REDACTED:credential>")

    with pytest.raises(ModelRateLimitError, match="temporarily rate limited") as exc:
        client.get_response("Describe a tower.")

    assert exc.value.retry_after == 12
    assert exc.value.scope == "provider"
    assert "own key" not in str(exc.value)


@patch("agent.clients.build_opener")
def test_openai_client_429_defaults_retry_after(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        429,
        "Too Many Requests",
        None,
        io.BytesIO(b"{}"),
    )
    client = OpenAIClient("<REDACTED:credential>")

    with pytest.raises(ModelRateLimitError) as exc:
        client.get_response("Describe a tower.")

    assert exc.value.retry_after == 60
    assert exc.value.scope == "provider"


@patch("agent.clients.build_opener")
def test_openai_client_reports_network_errors(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.side_effect = URLError("connection refused")
    client = OpenAIClient(api_key="secret")

    with pytest.raises(ModelTransportError, match="connection refused"):
        client.get_response("Describe a tower.")


@patch("agent.clients.build_opener")
def test_openai_client_rejects_empty_content(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": " "}, "finish_reason": "length"}]}
    )
    client = OpenAIClient(api_key="secret")

    with pytest.raises(ModelEmptyResponseError, match="finish_reason='length'"):
        client.get_response("Describe a tower.")


@patch("agent.clients.build_opener")
def test_openai_client_rejects_empty_content_without_finish_reason(
    mock_urlopen: MagicMock,
) -> None:
    mock_urlopen.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": ""}}]}
    )
    client = OpenAIClient(api_key="secret")

    with pytest.raises(ModelEmptyResponseError, match="empty response$"):
        client.get_response("Describe a tower.")


@pytest.mark.parametrize("url", [
    "http://provider.example/v1", "http://192.0.2.1/v1", "ftp://localhost/v1",
    "http://localhost.example/v1", "http://[::]/v1", "not-a-url",
])
def test_remote_insecure_endpoint_rejected(url):
    with pytest.raises(ModelConfigurationError, match="HTTPS"):
        OpenAIClient("synthetic-key", base_url=url)


@pytest.mark.parametrize("url", [
    "https://provider.example/v1", "http://localhost:8000/v1",
    "http://127.0.0.1:8000/v1", "http://[::1]:8000/v1",
])
def test_secure_or_loopback_endpoint_allowed(url):
    assert OpenAIClient("synthetic-key", base_url=url).base_url == url


@patch("agent.clients.build_opener")
def test_openai_client_records_provider_quota_headers(mock_opener: MagicMock) -> None:
    mock_opener.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": "result"}}]},
        headers={
            "x-ratelimit-remaining-requests": "12",
            "x-ratelimit-limit-requests": "1000",
            "x-ratelimit-reset-requests": "2m59.56s",
            "x-ratelimit-remaining-tokens": "150000",
        },
    )
    client = OpenAIClient(api_key="<REDACTED:credential>")

    client.get_response("Describe a tower.")

    assert latest_provider_quota() == ProviderQuota(
        remaining_requests=12,
        limit_requests=1000,
        reset_requests="2m59.56s",
        remaining_tokens=150000,
    )


@patch("agent.clients.build_opener")
def test_openai_client_records_provider_quota_on_429(mock_opener: MagicMock) -> None:
    mock_opener.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        429,
        "Too Many Requests",
        {
            "x-ratelimit-remaining-requests": "0",
            "x-ratelimit-limit-requests": "1000",
            "Retry-After": "12",
        },
        io.BytesIO(b'{"detail": "quota"}'),
    )
    client = OpenAIClient("<REDACTED:credential>")

    with pytest.raises(ModelRateLimitError, match="provider quota") as exc:
        client.get_response("Describe a tower.")

    assert exc.value.scope == "provider-quota"
    assert "own key" in str(exc.value)
    quota = latest_provider_quota()
    assert quota is not None
    assert quota.remaining_requests == 0
    assert quota.limit_requests == 1000
    assert quota.reset_requests is None


@patch("agent.clients.build_opener")
def test_openai_client_429_with_remaining_requests_is_transient(
    mock_opener: MagicMock,
) -> None:
    mock_opener.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        429,
        "Too Many Requests",
        {
            "x-ratelimit-remaining-requests": "99",
            "x-ratelimit-limit-requests": "1000",
            "Retry-After": "7",
        },
        io.BytesIO(b'{"detail": "tokens per minute"}'),
    )
    client = OpenAIClient("<REDACTED:credential>")

    with pytest.raises(ModelRateLimitError, match="temporarily rate limited") as exc:
        client.get_response("Describe a tower.")

    assert exc.value.scope == "provider"
    assert exc.value.retry_after == 7
    assert "own key" not in str(exc.value)


@patch("agent.clients.build_opener")
def test_openai_client_byok_429_stays_a_provider_rate_limit(
    mock_opener: MagicMock,
) -> None:
    from game.rate_limit import rate_limit_byok

    mock_opener.return_value.open.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        429,
        "Too Many Requests",
        {"x-ratelimit-remaining-requests": "0", "Retry-After": "4"},
        io.BytesIO(b'{"detail": "quota"}'),
    )
    client = OpenAIClient("<REDACTED:credential>")

    token = rate_limit_byok.set(True)
    try:
        with pytest.raises(ModelRateLimitError, match="provider key is rate limited") as exc:
            client.get_response("Describe a tower.")
    finally:
        rate_limit_byok.reset(token)

    assert exc.value.scope == "provider"
    assert exc.value.retry_after == 4


@patch("agent.clients.build_opener")
def test_openai_client_ignores_unknown_or_malformed_quota_headers(
    mock_opener: MagicMock,
) -> None:
    mock_opener.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": "result"}}]},
        headers={
            "x-ratelimit-remaining-requests": "not-a-number",
            "x-ratelimit-reset-requests": 42,
            "x-secret": "<REDACTED:credential>",
        },
    )
    client = OpenAIClient(api_key="<REDACTED:credential>")

    client.get_response("Describe a tower.")

    assert latest_provider_quota() is None


@patch("agent.clients.build_opener")
@patch("game.rate_limit.record_model_tokens")
def test_openai_client_records_usage_tokens(
    mock_record, mock_opener: MagicMock
) -> None:
    mock_opener.return_value.open.return_value = _response(
        {
            "choices": [{"message": {"content": "result"}}],
            "usage": {"total_tokens": 321},
        }
    )
    OpenAIClient(api_key="<REDACTED:credential>").get_response("Describe a tower.")

    mock_record.assert_called_once_with(321)


@patch("agent.clients.build_opener")
@patch("game.rate_limit.record_model_tokens")
def test_openai_client_ignores_malformed_usage_tokens(
    mock_record, mock_opener: MagicMock
) -> None:
    mock_opener.return_value.open.return_value = _response(
        {
            "choices": [{"message": {"content": "result"}}],
            "usage": {"total_tokens": "321"},
        }
    )
    OpenAIClient(api_key="<REDACTED:credential>").get_response("Describe a tower.")

    mock_record.assert_not_called()


@patch("agent.clients.build_opener")
def test_openai_calls_share_remaining_generation_budget(mock_opener):
    from agent.request_context import GenerationBudget, generation_budget

    mock_opener.return_value.open.return_value = _response(
        {"choices": [{"message": {"content": "result"}}]}
    )
    client = OpenAIClient(api_key="synthetic")
    token = generation_budget.set(GenerationBudget(deadline=110))
    try:
        with patch("agent.request_context.monotonic", side_effect=[10, 100]):
            client.get_response("initial")
            client.get_response("repair")
    finally:
        generation_budget.reset(token)
    assert [call.kwargs["timeout"] for call in mock_opener.return_value.open.call_args_list] == [
        100, 10
    ]
