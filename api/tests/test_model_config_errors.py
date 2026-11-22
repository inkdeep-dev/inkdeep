import pytest
from fastapi.testclient import TestClient

from agent.clients import (
    ModelAuthenticationError,
    ModelClient,
    ModelConfigurationError,
    ModelProviderError,
)
from agent.dungeon_master import DungeonMaster
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from game.service import (
    MODEL_CONFIG_HINT,
    GameGenerationError,
    GameService,
)


class FailingModel(ModelClient):
    """Model client that raises a prepared error for every request."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.calls = 0

    def get_response(self, prompt: str) -> str:
        self.calls += 1
        raise self.error


def make_service(error: Exception) -> GameService:
    return GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FailingModel(error)),
        max_floors=2,
        max_rerolls=1,
    )


def generate_error(service: GameService) -> GameGenerationError:
    # Creation is model-free now; the first generated content is the encounter.
    game = service.create_game("fantasy", "Mira")
    with pytest.raises(GameGenerationError) as raised:
        service.select_character(
            game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
        )
    return raised.value


@pytest.mark.parametrize(
    "error",
    [
        ModelAuthenticationError("OpenAI request failed with status 401"),
        ModelAuthenticationError("OpenAI request failed with status 403"),
        ModelConfigurationError("OpenAI API key is not configured"),
    ],
)
def test_configuration_errors_name_the_settings_to_check(error: Exception) -> None:
    message = str(generate_error(make_service(error)))

    assert message.startswith("Could not generate the first encounter:")
    assert str(error) in message
    assert MODEL_CONFIG_HINT in message
    assert "OPENAI_API_KEY" in message
    assert "INK_DEEP_MODEL=fake" in message


def test_provider_errors_keep_their_message_without_a_hint() -> None:
    message = str(generate_error(make_service(ModelProviderError("Model provider request failed"))))

    assert message == "Could not generate the first encounter: Model provider request failed"
    assert "OPENAI_API_KEY" not in message


def test_configuration_hint_never_includes_secret_values(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-test-should-never-leak"
    monkeypatch.setenv("OPENAI_API_KEY", secret)

    message = str(
        generate_error(
            make_service(ModelAuthenticationError("OpenAI request failed with status 401"))
        )
    )

    assert secret not in message


def test_api_returns_the_actionable_detail() -> None:
    service = make_service(ModelAuthenticationError("OpenAI request failed with status 401"))
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/games",
                json={"mode": "fantasy", "heroName": "Mira"},
            ).json()
            response = client.post(
                f"/api/games/{created['uuid']}/select-character",
                json={"index": 0, "optionSetId": created["characterOptionSetId"]},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "OpenAI request failed with status 401" in detail
    assert MODEL_CONFIG_HINT in detail
