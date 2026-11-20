import random

import pytest

from db.snapshot import game_from_dict, game_to_dict
from game.core import Game
from game.randomness import (
    RARITIES,
    RARITY_WEIGHTS,
    RandomEngine,
    clamp_dc,
    weighted_choice,
)
from game.service import GameService


class FixedRandom(random.Random):
    """Random source that always returns the same float."""

    def __init__(self, value: float) -> None:
        super().__init__(0)
        self._value = value

    def random(self) -> float:
        return self._value


class FixedDie(random.Random):
    """Random source that always returns the same d20 face."""

    def __init__(self, die: int) -> None:
        super().__init__(0)
        self._die = die

    def randint(self, a: int, b: int) -> int:
        assert (a, b) == (1, 20)
        return self._die


def test_same_seed_produces_same_sequence() -> None:
    first = RandomEngine(seed=42)
    second = RandomEngine(seed=42)

    first_rolls = [first.roll_d20(modifier=2, dc=12) for _ in range(10)]
    second_rolls = [second.roll_d20(modifier=2, dc=12) for _ in range(10)]

    assert first_rolls == second_rolls


def test_different_seeds_diverge() -> None:
    first = [RandomEngine(seed=1).roll_d20().die for _ in range(5)]
    second = [RandomEngine(seed=2).roll_d20().die for _ in range(5)]
    assert first != second


def test_rarity_weights_cover_every_rarity() -> None:
    assert set(RARITY_WEIGHTS) == set(RARITIES)
    assert sum(RARITY_WEIGHTS.values()) > 0
    assert all(weight >= 0 for weight in RARITY_WEIGHTS.values())


def test_weighted_choice_picks_first_key_at_zero() -> None:
    rng = FixedRandom(0.0)
    assert weighted_choice(rng, {"a": 1, "b": 1}) == "a"


def test_weighted_choice_picks_last_key_at_top_of_range() -> None:
    rng = FixedRandom(0.999999)
    assert weighted_choice(rng, {"a": 1, "b": 1}) == "b"


def test_weighted_choice_normalizes_uneven_weights() -> None:
    rng = FixedRandom(0.5)
    # 0.5 * 10 = 5 falls inside the second bucket (1 + 5).
    assert weighted_choice(rng, {"a": 1, "b": 9}) == "b"


@pytest.mark.parametrize(
    "weights",
    [
        {},
        {"a": 0},
        {"a": -1},
        {"a": True},
        {"a": float("nan")},
        {"a": float("inf")},
    ],
)
def test_weighted_choice_rejects_invalid_weights(weights: dict) -> None:
    with pytest.raises(ValueError):
        weighted_choice(random.Random(0), weights)


def test_natural_twenty_is_critical_success() -> None:
    engine = RandomEngine(seed=0, rng=FixedDie(20))
    result = engine.roll_d20(modifier=-5, dc=20)
    assert result.success is True
    assert result.critical is True
    assert result.total == 15


def test_natural_one_is_critical_failure() -> None:
    engine = RandomEngine(seed=0, rng=FixedDie(1))
    result = engine.roll_d20(modifier=10, dc=5)
    assert result.success is False
    assert result.critical is True
    assert result.total == 11


def test_modifier_and_dc_decide_regular_success() -> None:
    engine = RandomEngine(seed=0, rng=FixedDie(10))
    success = engine.roll_d20(modifier=3, dc=13)
    failure = engine.roll_d20(modifier=3, dc=14)
    assert success.success is True
    assert success.critical is False
    assert failure.success is False


def test_dc_is_clamped_to_supported_range() -> None:
    engine = RandomEngine(seed=0, rng=FixedDie(10))
    assert engine.roll_d20(dc=-3).dc == 5
    assert engine.roll_d20(dc=1).dc == 5
    assert engine.roll_d20(dc=40).dc == 20
    assert clamp_dc(12) == 12


def test_choose_rarity_returns_known_rarity_and_is_deterministic() -> None:
    first = RandomEngine(seed=7)
    second = RandomEngine(seed=7)
    picks = [first.choose_rarity(depth=1) for _ in range(20)]
    assert picks == [second.choose_rarity(depth=1) for _ in range(20)]
    assert all(pick in RARITIES for pick in picks)


def test_choose_rarity_accepts_custom_weights() -> None:
    engine = RandomEngine(seed=0, rng=FixedRandom(0.0))
    assert engine.choose_rarity(depth=1, weights={"legendary": 1}) == "legendary"


def test_depth_must_be_positive() -> None:
    with pytest.raises(ValueError):
        RandomEngine.rarity_weights(0)


def test_game_generates_seed_lazily_and_reuses_it() -> None:
    game = Game()
    assert game.rng_seed is None

    seed = game.ensure_rng_seed()

    assert isinstance(seed, int)
    assert game.rng_seed == seed
    assert game.ensure_rng_seed() == seed


def test_service_seeds_new_games(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")
    assert isinstance(game.rng_seed, int)
    assert "rngSeed" not in game_service.snapshot(game)


def test_snapshot_round_trip_preserves_seed() -> None:
    game = Game(rng_seed=1234)
    restored = game_from_dict(game_to_dict(game))
    assert restored.rng_seed == 1234


def test_snapshot_without_seed_restores_none() -> None:
    payload = game_to_dict(Game(rng_seed=None))
    del payload["game"]["rng_seed"]

    restored = game_from_dict(payload)

    assert restored.rng_seed is None
