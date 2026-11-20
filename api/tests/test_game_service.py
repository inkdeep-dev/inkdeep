import pytest

from game.service import GameService, GameStateError


def test_game_service_completes_full_adventure(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")
    assert game.game_id
    assert len(game.scenario_options) == 3
    assert game.current_floor == 1

    game = game_service.select_scenario(
        game.game_id, 0, game_service.snapshot(game)["scenarioOptionSetId"]
    )
    assert game.scenario is not None
    assert game.scenario.scenario_description == "A silent monastery above the clouds."
    assert len(game.character_options) == 3

    game = game_service.select_character(
        game.game_id, 1, game_service.snapshot(game)["characterOptionSetId"]
    )
    assert game.player.player_character is not None
    assert game.current_event is not None
    assert game.current_event.event_type == "combat"
    assert game.current_event.event_outcome is None

    with pytest.raises(GameStateError, match="Resolve the current encounter"):
        game_service.next_floor(game.game_id)

    game = game_service.make_choice(game.game_id, "Cross carefully")
    assert game.current_event is not None
    assert game.current_event.roll is not None
    assert game.current_event.event_success is game.current_event.roll.success
    assert game.current_event.event_outcome is not None
    assert game.current_event in game.event_history

    with pytest.raises(GameStateError, match="already been resolved"):
        game_service.make_choice(game.game_id, "Cross again")

    game = game_service.next_floor(game.game_id)
    assert game.current_floor == 2
    assert game.current_event is not None
    assert game.current_event.event_outcome is None

    game = game_service.make_choice(game.game_id, "Call out")
    game = game_service.next_floor(game.game_id)
    assert game.is_game_complete is True
    assert game.epilogue == "The hero returns changed, and the road behind is quiet."
    assert game.current_event is None

    snapshot = game_service.snapshot(game)
    assert snapshot["uuid"] == str(game.game_id)
    assert snapshot["isGameComplete"] is True
    assert snapshot["adventureText"] == game.epilogue
    assert snapshot["encounterResolved"] is True


def test_game_service_enforces_reroll_limit(game_service: GameService) -> None:
    game = game_service.create_game("fun", "Bo")
    game = game_service.reroll_scenarios(game.game_id)
    assert game.current_rerolls == 1

    with pytest.raises(GameStateError, match="No rerolls remaining"):
        game_service.reroll_scenarios(game.game_id)


def test_game_service_rejects_invalid_indices(game_service: GameService) -> None:
    game = game_service.create_game("fantasy", "Mira")

    with pytest.raises(GameStateError, match="out of range"):
        game_service.select_scenario(
            game.game_id, 9, game_service.snapshot(game)["scenarioOptionSetId"]
        )
