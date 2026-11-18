import io
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import pytest

from agent.clients import FHGenieClient, ModelClientError, ModelConfigurationError


def _response(body: dict) -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps(body).encode("utf-8")
    response.__enter__.return_value = response
    return response


@patch("agent.clients.urlopen")
def test_fhgenie_client_sends_chat_completion(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response(
        {"choices": [{"message": {"content": "A dark tower."}}]}
    )
    client = FHGenieClient(
        api_key="secret",
        base_url="https://example.test/v1/",
        model="test-model",
    )

    result = client.get_response("Describe a tower.")

    assert result == "A dark tower."
    request = mock_urlopen.call_args.args[0]
    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer secret"
    payload = json.loads(request.data)
    assert payload["model"] == "test-model"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1] == {
        "role": "user",
        "content": "Describe a tower.",
    }


def test_fhgenie_client_requires_api_key() -> None:
    with pytest.raises(ModelConfigurationError):
        FHGenieClient(api_key="")


@patch("agent.clients.urlopen")
def test_fhgenie_client_reports_http_errors(mock_urlopen: MagicMock) -> None:
    mock_urlopen.side_effect = HTTPError(
        "https://example.test/v1/chat/completions",
        500,
        "Server error",
        None,
        io.BytesIO(b'{"detail": "model overloaded"}'),
    )
    client = FHGenieClient(api_key="secret")

    with pytest.raises(ModelClientError, match="status 500"):
        client.get_response("Describe a tower.")


@patch("agent.clients.urlopen")
def test_fhgenie_client_reports_network_errors(mock_urlopen: MagicMock) -> None:
    mock_urlopen.side_effect = URLError("connection refused")
    client = FHGenieClient(api_key="secret")

    with pytest.raises(ModelClientError, match="connection refused"):
        client.get_response("Describe a tower.")


@patch("agent.clients.urlopen")
def test_fhgenie_client_rejects_empty_content(mock_urlopen: MagicMock) -> None:
    mock_urlopen.return_value = _response({"choices": [{"message": {"content": " "}}]})
    client = FHGenieClient(api_key="secret")

    with pytest.raises(ModelClientError, match="empty response"):
        client.get_response("Describe a tower.")
