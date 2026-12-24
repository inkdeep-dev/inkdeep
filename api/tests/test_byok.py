"""Bring-your-own-key request handling.

The supplied secret must reach exactly one request-scoped model client and must
never appear in a response, a log record, or a game snapshot.
"""

import logging
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from agent.byok import BYOKCredential, BYOKError, resolve_credential
from agent.clients import ModelAuthenticationError
from agent.fake import FakeModel
from api.dependencies import get_repository
from api.main import app
from game.rate_limit import RateLimitConfig, RateLimiter

SUPPLIED = "synthetic-byok-value-123"
HEADERS = {
    "X-Provider": "groq",
    "X-Provider-Key": SUPPLIED,
}
GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = "openai/gpt-oss-20b"


def _install_model(monkeypatch, model):
    """Replace the factory and record the credential each request resolved."""

    calls = []

    def factory(*, credential=None):
        calls.append(credential)
        return model

    monkeypatch.setattr("api.dependencies.create_model_client", factory)
    return calls


def _create(client: TestClient, headers: dict | None = None):
    return client.post(
        "/api/games",
        json={"mode": "fantasy", "heroName": "Mira"},
        headers=headers or {},
    )


def _select_first_hero(client: TestClient, created, headers: dict | None = None):
    return client.post(
        f"/api/games/{created['uuid']}/select-character",
        json={"index": 0, "optionSetId": created["characterOptionSetId"]},
        headers=headers or {},
    )


def test_resolve_returns_none_without_headers() -> None:
    assert resolve_credential(None, None, None) is None


def test_resolve_uses_the_allowlisted_endpoint() -> None:
    credential = resolve_credential("groq", SUPPLIED, None)

    assert credential == BYOKCredential(
        provider="groq",
        supplied=SUPPLIED,
        model=GROQ_MODEL,
        base_url=GROQ_URL,
    )


def test_resolve_accepts_an_explicit_allowlisted_model() -> None:
    credential = resolve_credential("openai", SUPPLIED, "gpt-4o")

    assert credential is not None
    assert credential.model == "gpt-4o"
    assert credential.base_url == "https://api.openai.com/v1"


def test_resolve_checks_presence_and_length_not_shape() -> None:
    # A value with spaces and symbols is accepted; only presence and length are
    # checked so future provider formats keep working.
    assert resolve_credential("gemini", "not a real key!", None) is not None

    with pytest.raises(BYOKError):
        resolve_credential("gemini", "", None)
    with pytest.raises(BYOKError):
        resolve_credential("gemini", "x" * 513, None)
    with pytest.raises(BYOKError):
        resolve_credential(None, SUPPLIED, None)
    with pytest.raises(BYOKError):
        resolve_credential("mystery", SUPPLIED, None)
    with pytest.raises(BYOKError):
        resolve_credential("openai", SUPPLIED, "gpt-5-unlisted")


def test_unknown_provider_is_rejected(monkeypatch) -> None:
    _install_model(monkeypatch, FakeModel())
    with TestClient(app) as client:
        response = client.post(
            "/api/games",
            json={"mode": "fantasy", "heroName": "Mira"},
            headers={"X-Provider": "http://169.254.169.254", "X-Provider-Key": SUPPLIED},
        )

    assert response.status_code == 400
    assert SUPPLIED not in response.text


def test_unknown_model_is_rejected(monkeypatch) -> None:
    _install_model(monkeypatch, FakeModel())
    with TestClient(app) as client:
        response = client.post(
            "/api/games",
            json={"mode": "fantasy", "heroName": "Mira"},
            headers={**HEADERS, "X-Provider-Model": "made-up-model"},
        )

    assert response.status_code == 400
    assert SUPPLIED not in response.text


def test_supplied_secret_alone_is_rejected(monkeypatch) -> None:
    _install_model(monkeypatch, FakeModel())
    with TestClient(app) as client:
        response = client.post(
            "/api/games",
            json={"mode": "fantasy", "heroName": "Mira"},
            headers={"X-Provider-Key": SUPPLIED},
        )

    assert response.status_code == 400
    assert SUPPLIED not in response.text


def test_overlong_secret_is_rejected(monkeypatch) -> None:
    _install_model(monkeypatch, FakeModel())
    oversized = "x" * 513
    with TestClient(app) as client:
        response = client.post(
            "/api/games",
            json={"mode": "fantasy", "heroName": "Mira"},
            headers={"X-Provider": "openai", "X-Provider-Key": oversized},
        )

    assert response.status_code == 400
    assert oversized not in response.text


def test_byok_uses_the_supplied_key_for_the_session(monkeypatch) -> None:
    calls = _install_model(monkeypatch, FakeModel())
    with TestClient(app) as client:
        created = _create(client, HEADERS)
        assert created.status_code == 201
        state = _select_first_hero(client, created.json(), HEADERS)
        assert state.status_code == 200

        fetched = client.get(f"/api/games/{created.json()['uuid']}", headers=HEADERS)
        assert fetched.status_code == 200
        assert SUPPLIED not in created.text
        assert SUPPLIED not in state.text
        assert SUPPLIED not in fetched.text
        stored = get_repository().find_game(UUID(created.json()["uuid"]))
        assert SUPPLIED not in repr(stored)

    assert calls
    assert all(call is not None for call in calls)
    assert calls[-1].supplied == SUPPLIED
    assert calls[-1].provider == "groq"
    assert calls[-1].model == GROQ_MODEL
    assert calls[-1].base_url == GROQ_URL


def test_custom_base_url_header_is_rejected(monkeypatch) -> None:
    calls = _install_model(monkeypatch, FakeModel())
    with TestClient(app) as client:
        response = client.post(
            "/api/games",
            json={"mode": "fantasy", "heroName": "Mira"},
            headers={
                **HEADERS,
                "X-Provider-Base-URL": "http://169.254.169.254/latest",
            },
        )

    assert response.status_code == 400
    assert "not supported" in response.json()["detail"]
    assert calls == []
    assert SUPPLIED not in response.text


def test_provider_rejection_is_a_clean_401(monkeypatch, caplog) -> None:
    rejecting = MagicMock()
    rejecting.get_response.side_effect = ModelAuthenticationError(
        "provider detail that must not be forwarded"
    )
    _install_model(monkeypatch, rejecting)

    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        created = _create(client, HEADERS)
        response = _select_first_hero(client, created.json(), HEADERS)

    assert response.status_code == 401
    assert response.json() == {"detail": "The provider rejected this key."}
    assert SUPPLIED not in response.text
    assert "provider detail" not in response.text
    assert SUPPLIED not in caplog.text


def test_shared_key_rejection_keeps_the_existing_502(monkeypatch) -> None:
    rejecting = MagicMock()
    rejecting.get_response.side_effect = ModelAuthenticationError(
        "provider detail that must not be forwarded"
    )
    _install_model(monkeypatch, rejecting)

    with TestClient(app) as client:
        created = _create(client)
        response = _select_first_hero(client, created.json())

    assert response.status_code == 502
    assert SUPPLIED not in response.text


def test_byok_skips_the_shared_budget_but_has_its_own_bucket(monkeypatch) -> None:
    _install_model(monkeypatch, FakeModel())
    previous = app.state.rate_limiter
    app.state.rate_limiter = RateLimiter(
        RateLimitConfig(
            calls_per_minute=0,
            calls_per_game=0,
            daily_calls=1,
            daily_calls_per_ip=1,
        )
    )
    try:
        with TestClient(app) as client:
            first = _select_first_hero(client, _create(client, HEADERS).json(), HEADERS)
            second = _select_first_hero(client, _create(client, HEADERS).json(), HEADERS)

            # The shared daily call and the shared per-IP day counter are
            # untouched by the earlier BYOK calls.
            shared = _select_first_hero(client, _create(client).json())

        assert first.status_code == 200
        assert second.status_code == 429
        assert second.headers["X-Rate-Limit-Scope"] == "daily-ip-byok"
        assert "own key" in second.json()["detail"]
        assert shared.status_code == 200
    finally:
        app.state.rate_limiter = previous


def test_byok_does_not_overwrite_the_shared_provider_quota() -> None:
    from agent.clients import _record_shared_provider_headers
    from agent.provider_quota import latest_provider_quota
    from game.rate_limit import rate_limit_byok

    reset = rate_limit_byok.set(True)
    try:
        _record_shared_provider_headers({"x-ratelimit-remaining-requests": "1"})
    finally:
        rate_limit_byok.reset(reset)

    assert latest_provider_quota() is None

    _record_shared_provider_headers({"x-ratelimit-remaining-requests": "1"})
    quota = latest_provider_quota()
    assert quota is not None
    assert quota.remaining_requests == 1


def test_gemini_rejected_key_is_an_authentication_error() -> None:
    from unittest.mock import patch

    from agent.clients import GeminiModelClient, ModelAuthenticationError

    with patch("agent.clients.genai") as genai:
        genai.GenerativeModel.return_value.generate_content.side_effect = RuntimeError(
            "API_KEY_INVALID"
        )
        with pytest.raises(ModelAuthenticationError):
            GeminiModelClient("synthetic-value").get_response("hello")


def test_byok_gemini_failures_stay_generic() -> None:
    from unittest.mock import patch

    from agent.clients import GeminiModelClient, ModelClientError
    from game.rate_limit import rate_limit_byok

    reset = rate_limit_byok.set(True)
    try:
        with patch("agent.clients.genai") as genai:
            genai.GenerativeModel.return_value.generate_content.side_effect = RuntimeError(
                "provider detail that must not be forwarded"
            )
            with pytest.raises(ModelClientError) as exc:
                GeminiModelClient("synthetic-value").get_response("hello")
    finally:
        rate_limit_byok.reset(reset)

    assert "provider detail" not in str(exc.value)


def test_cors_preflight_allows_the_byok_headers() -> None:
    with TestClient(app) as client:
        response = client.options(
            "/api/games",
            headers={
                "Origin": "http://localhost:8080",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": (
                    "content-type,x-provider,x-provider-key,x-provider-model"
                ),
            },
        )

    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-provider" in allowed
    assert "x-provider-key" in allowed
