import pytest

from agent.settings import _env_bool, get_settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1", True),
        ("true", True),
        ("YES", True),
        ("on", True),
        ("0", False),
        ("false", False),
        ("No", False),
        ("off", False),
    ],
)
def test_env_bool_accepts_common_spellings(monkeypatch, raw: str, expected: bool) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", raw)

    assert _env_bool("RATE_LIMIT_ENABLED", not expected) is expected


def test_env_bool_uses_default_when_unset_or_blank(monkeypatch) -> None:
    monkeypatch.delenv("RATE_LIMIT_ENABLED", raising=False)
    assert _env_bool("RATE_LIMIT_ENABLED", True) is True

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "  ")
    assert _env_bool("RATE_LIMIT_ENABLED", False) is False


def test_env_bool_rejects_invalid_values(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "sometimes")

    with pytest.raises(ValueError, match="RATE_LIMIT_ENABLED must be a boolean"):
        _env_bool("RATE_LIMIT_ENABLED", True)


def test_settings_load_rate_limit_and_turn_limits(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "off")
    monkeypatch.setenv("RATE_LIMIT_CALLS_PER_MINUTE", "3")
    monkeypatch.setenv("RATE_LIMIT_CALLS_PER_GAME", "4")
    monkeypatch.setenv("RATE_LIMIT_DAILY_CALLS", "5")
    monkeypatch.setenv("MAX_TURNS", "7")
    monkeypatch.setenv("MAX_ACTION_LENGTH", "42")
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.rate_limit_enabled is False
    assert settings.rate_limit_calls_per_minute == 3
    assert settings.rate_limit_calls_per_game == 4
    assert settings.rate_limit_daily_calls == 5
    assert settings.max_turns == 7
    assert settings.max_action_length == 42
