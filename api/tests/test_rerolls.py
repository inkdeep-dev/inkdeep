import json
from unittest.mock import patch

import pytest

from db.snapshot import game_from_dict, game_to_dict
from game.core import Game, Item
from game.randomness import RollResult
from game.service import GameService, GameStateError


def _roll(*, die: int, success: bool, dc: int = 20) -> RollResult:
    return RollResult(
        die=die,
        modifier=0,
        total=die,
        dc=dc,
        success=success,
        critical=die in (1, 20),
    )


def _start(game_service: GameService) -> Game:
    game = game_service.create_game("fantasy", "Mira")
    game_service.select_character(
        game.game_id, 0, game_service.snapshot(game)["characterOptionSetId"]
    )
    return game


def _resolve_failure(
    game_service: GameService,
    game: Game,
    *,
    choice: str = "Cross carefully",
    use_flourish: bool = False,
) -> Game:
    with patch.object(game, "action_roll", return_value=_roll(die=2, success=False)):
        return game_service.make_choice(
            game.game_id, choice, use_flourish=use_flourish
        )


def test_failed_check_offers_one_reroll(game_service: GameService) -> None:
    game = _resolve_failure(game_service, _start(game_service))
    before = game_service.snapshot(game)
    assert before["canReroll"] is True
    assert before["currentRerolls"] == 0
    assert before["rerolledFrom"] is None

    with patch.object(game, "action_roll", return_value=_roll(die=17, success=True)):
        game = game_service.reroll_check(game.game_id)

    after = game_service.snapshot(game)
    assert after["canReroll"] is False
    assert after["currentRerolls"] == 1
    assert after["rerolledFrom"] == before["lastRoll"]
    assert after["lastRoll"]["die"] == 17
    assert after["lastOutcomeSuccess"] is True
    assert game.current_event is not None
    assert game.current_event.check_attempt == 1
    assert game.current_event.pending_check is None
    # The failed resolution was replaced, not stacked on top of.
    assert game.turn_count == 1
    assert len(game.event_history) == 1

    with pytest.raises(GameStateError, match="no failed check"):
        game_service.reroll_check(game.game_id)


def test_reroll_rejects_successful_check(game_service: GameService) -> None:
    game = _start(game_service)
    with patch.object(game, "action_roll", return_value=_roll(die=20, success=True)):
        game = game_service.make_choice(game.game_id, "Cross carefully")

    assert game_service.snapshot(game)["canReroll"] is False
    with pytest.raises(GameStateError, match="no failed check"):
        game_service.reroll_check(game.game_id)


def test_reroll_requires_budget(game_service: GameService) -> None:
    game = _resolve_failure(game_service, _start(game_service))
    game.current_rerolls = game.max_rerolls

    assert game_service.snapshot(game)["canReroll"] is False
    with pytest.raises(GameStateError, match="No rerolls remaining"):
        game_service.reroll_check(game.game_id)
    assert game_service.snapshot(game)["currentRerolls"] == game.max_rerolls


def test_purchase_closes_reroll_window(game_service: GameService) -> None:
    game = _resolve_failure(game_service, _start(game_service))
    game.player.add_coins(10)

    game = game_service.purchase_item(game.game_id, "travelers-cloak")

    assert game_service.snapshot(game)["canReroll"] is False
    with pytest.raises(GameStateError, match="no failed check"):
        game_service.reroll_check(game.game_id)


def test_reroll_can_lift_a_defeat(game_service: GameService) -> None:
    game = _start(game_service)
    game.player.health = 1
    game = _resolve_failure(game_service, game)
    assert game.is_game_over is True
    # A defeat is terminal for options, but the failed check stays rerollable.
    assert game_service.snapshot(game)["canReroll"] is True

    with patch.object(game, "action_roll", return_value=_roll(die=20, success=True)):
        game = game_service.reroll_check(game.game_id)

    assert game.is_game_over is False
    assert game.player.health == 1
    assert game.current_event is not None
    assert game.current_event.event_success is True
    assert game.current_event.damage == 0


def test_reroll_restores_flair_coins_and_flourish(
    game_service: GameService,
) -> None:
    game = _start(game_service)
    game.player.flourishes = 2
    game = _resolve_failure(
        game_service,
        game,
        choice="I inspect the rusted bridge and the bottomless chasm carefully",
        use_flourish=True,
    )
    # The attempt earned Flair and coins, and spent one of the two Flourishes.
    assert game.player.flair == 2
    assert game.player.coins == 2
    assert game.player.flourishes == 1
    assert game.player.health == game.max_health - 1

    with patch.object(game, "action_roll", return_value=_roll(die=20, success=True)):
        game = game_service.reroll_check(game.game_id)

    # The reroll earned the same attempt rewards, not a second helping.
    assert game.player.flair == 2
    assert game.player.coins == 2
    assert game.player.flourishes == 1
    assert game.player.health == game.max_health


def test_reroll_grants_loot_once(game_service: GameService) -> None:
    game = _start(game_service)
    game.current_event.reward = Item(name="Bridge Charm")
    game = _resolve_failure(game_service, game)

    # A failure forfeits the candidate but the pending check keeps it.
    assert game.player.inventory == []
    assert game.current_event.reward is None
    assert game.current_event.pending_check is not None
    assert game.current_event.pending_check.encounter.reward is not None

    charm = Item(name="Rerolled Charm")
    with patch.object(
        game, "action_roll", return_value=_roll(die=20, success=True)
    ), patch.object(game, "reward_item", return_value=charm):
        game = game_service.reroll_check(game.game_id)

    assert [item.name for item in game.player.inventory] == ["Rerolled Charm"]


def test_snapshot_round_trip_preserves_pending_check(
    game_service: GameService,
) -> None:
    game = _resolve_failure(game_service, _start(game_service))
    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))

    assert restored.current_rerolls == 0
    assert restored.current_event is not None
    assert restored.current_event.check_attempt == 0
    assert restored.current_event.rerolled_from is None
    pending = restored.current_event.pending_check
    original = game.current_event.pending_check
    assert pending is not None
    assert original is not None
    assert pending.choice == original.choice
    assert pending.stat == original.stat
    assert pending.improvisation == original.improvisation
    assert pending.note == original.note
    assert pending.use_flourish == original.use_flourish
    assert pending.health == original.health
    assert pending.coins == original.coins
    assert pending.flair == original.flair
    assert pending.flourishes == original.flourishes
    assert pending.inventory == original.inventory
    assert pending.history_length == original.history_length
    assert pending.turn_count == original.turn_count
    assert pending.roll == original.roll
    assert pending.encounter.event_id == original.encounter.event_id
    assert pending.encounter.reward == original.encounter.reward
    assert pending.encounter.options == original.encounter.options


def test_snapshot_round_trip_preserves_reroll_receipt(
    game_service: GameService,
) -> None:
    game = _resolve_failure(game_service, _start(game_service))
    with patch.object(game, "action_roll", return_value=_roll(die=20, success=True)):
        game = game_service.reroll_check(game.game_id)

    restored = game_from_dict(json.loads(json.dumps(game_to_dict(game))))
    assert restored.current_rerolls == 1
    assert restored.current_event is not None
    assert restored.current_event.check_attempt == 1
    assert restored.current_event.pending_check is None
    assert restored.current_event.rerolled_from == game.current_event.rerolled_from


def test_legacy_snapshot_refunds_hero_reroll_spend(
    game_service: GameService,
) -> None:
    payload = game_to_dict(_start(game_service))
    payload["game"].pop("reroll_scope")
    payload["game"]["current_rerolls"] = 2

    assert game_from_dict(payload).current_rerolls == 0


def test_adventure_snapshot_keeps_reroll_spend(game_service: GameService) -> None:
    payload = game_to_dict(_start(game_service))
    payload["game"]["current_rerolls"] = 2

    assert game_from_dict(payload).current_rerolls == 2
