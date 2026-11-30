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
    monkeypatch.setenv("RATE_LIMIT_DAILY_CALLS_PER_IP", "6")
    monkeypatch.setenv("RATE_LIMIT_GAMES_PER_HOUR", "9")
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
    assert settings.rate_limit_daily_calls_per_ip == 6
    assert settings.rate_limit_games_per_hour == 9
    assert settings.max_turns == 7
    assert settings.max_action_length == 42


def test_settings_load_fake_model_options(monkeypatch) -> None:
    monkeypatch.setenv("INK_DEEP_MODEL", "fake")
    monkeypatch.setenv("INK_DEEP_FAKE_DELAY_MS", "250")
    monkeypatch.setenv("INK_DEEP_FAKE_FAIL_MODE", "http-502")
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.model == "fake"
    assert settings.fake_delay_ms == 250
    assert settings.fake_fail_mode == "http-502"


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("INK_DEEP_MODEL", "mystery", "INK_DEEP_MODEL must be one of"),
        ("INK_DEEP_FAKE_DELAY_MS", "-1", "must be a non-negative integer"),
        ("INK_DEEP_FAKE_DELAY_MS", "soon", "must be a non-negative integer"),
        ("INK_DEEP_FAKE_FAIL_MODE", "explode", "INK_DEEP_FAKE_FAIL_MODE must be one of"),
        ("INK_DEEP_RNG_SEED", "-3", "INK_DEEP_RNG_SEED must be a non-negative integer"),
        ("INK_DEEP_RNG_SEED", "soon", "INK_DEEP_RNG_SEED must be a non-negative integer"),
    ],
)
def test_settings_reject_invalid_model_options(monkeypatch, name, value, message) -> None:
    monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match=message):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_settings_load_a_fixed_seed(monkeypatch) -> None:
    monkeypatch.setenv("INK_DEEP_RNG_SEED", "160")
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.rng_seed == 160


def test_settings_leave_the_seed_random_by_default(monkeypatch) -> None:
    monkeypatch.delenv("INK_DEEP_RNG_SEED", raising=False)
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()

    assert settings.rng_seed is None
