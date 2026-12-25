from typing import Any
from uuid import UUID, uuid4

from game.core import (
    MAX_IMPROVISATION,
    MAX_RIDDLE_ANSWER_LENGTH,
    MIN_IMPROVISATION,
    Character,
    ContentBoundaries,
    Event,
    Game,
    Item,
    PendingCheck,
    Player,
    Scenario,
    coerce_item_effect,
    coerce_stat,
    normalize_stats,
)
from game.randomness import RollResult, parse_rarity

SNAPSHOT_VERSION = 1


class SnapshotVersionError(ValueError):
    pass


def _scenario_to_dict(scenario: Scenario) -> dict[str, Any]:
    return {
        "funny_mode": scenario.funny_mode,
        "scenario_description": scenario.scenario_description,
        "scenario_id": str(scenario.scenario_id),
    }


def _scenario_from_dict(data: dict[str, Any]) -> Scenario:
    return Scenario(
        funny_mode=bool(data.get("funny_mode", False)),
        scenario_description=data.get("scenario_description"),
        scenario_id=UUID(data["scenario_id"]),
    )


def _character_to_dict(character: Character) -> dict[str, Any]:
    return {
        "character_name": character.character_name,
        "character_description": character.character_description,
        "character_id": str(character.character_id),
        "stats": dict(character.stats),
        "archetype": character.archetype,
    }


def _character_from_dict(data: dict[str, Any]) -> Character:
    return Character(
        character_name=data.get("character_name", ""),
        character_description=data.get("character_description"),
        character_id=UUID(data["character_id"]),
        # Older snapshots have no stats; the default block fills the gap.
        stats=normalize_stats(data.get("stats")),
        archetype=str(data.get("archetype") or ""),
    )


def _item_to_dict(item: Item) -> dict[str, Any]:
    return {
        "id": str(item.item_id),
        "name": item.name,
        "description": item.description,
        "rarity": item.rarity,
        "kind": item.kind,
        "effect": (
            {"kind": item.effect.kind, "amount": item.effect.amount}
            if item.effect is not None
            else None
        ),
    }


def _item_from_dict(data: dict[str, Any]) -> Item:
    raw_id = data.get("id") or data.get("item_id")
    return Item(
        name=data.get("name", ""),
        description=data.get("description", ""),
        rarity=data.get("rarity", "common"),
        kind=data.get("kind", "treasure"),
        item_id=UUID(str(raw_id)) if raw_id else uuid4(),
        effect=coerce_item_effect(data.get("effect")),
    )


def _player_to_dict(player: Player) -> dict[str, Any]:
    return {
        "player_name": player.player_name,
        "player_id": str(player.player_id),
        "player_character": (
            _character_to_dict(player.player_character)
            if player.player_character is not None
            else None
        ),
        "inventory": [_item_to_dict(item) for item in player.inventory],
        "coins": player.coins,
        "health": player.health,
        "flair": player.flair,
        "flourishes": player.flourishes,
    }


def _player_from_dict(data: dict[str, Any]) -> Player:
    character_data = data.get("player_character")
    return Player(
        player_name=data.get("player_name", "Hero"),
        player_character=(
            _character_from_dict(character_data) if character_data is not None else None
        ),
        player_id=UUID(data["player_id"]),
        inventory=[
            _item_from_dict(item) for item in data.get("inventory", []) or []
        ],
        # Older snapshots predate coins; a fresh hero starts with none.
        coins=max(0, int(data.get("coins", 0) or 0)),
        # Older snapshots predate health; ``None`` means "derive from stats".
        health=(
            max(0, int(data["health"]))
            if data.get("health") is not None
            else None
        ),
        # Flair and Flourishes are newer still; a legacy hero starts at zero.
        flair=max(0, int(data.get("flair", 0) or 0)),
        flourishes=max(0, int(data.get("flourishes", 0) or 0)),
    )


def _event_to_dict(event: Event) -> dict[str, Any]:
    return {
        "event_id": str(event.event_id),
        "event_description": event.event_description,
        "event_type": event.event_type,
        "options": list(event.options),
        "player_input": event.player_input,
        "event_success": event.event_success,
        "event_outcome": event.event_outcome,
        "difficulty": event.difficulty,
        "primary_stat": event.primary_stat,
        "riddle_answer": event.riddle_answer,
        "option_stats": list(event.option_stats),
        "rarity": event.rarity,
        "roll": event.roll.as_dict() if event.roll is not None else None,
        "reward": _item_to_dict(event.reward) if event.reward is not None else None,
        "damage": event.damage,
        "image_id": event.image_id,
        "image_alt": event.image_alt,
        "image_url": event.image_url,
        "image_request_url": event.image_request_url,
        # Added with adventure rerolls; older snapshots load without them.
        "check_attempt": event.check_attempt,
        "rerolled_from": (
            event.rerolled_from.as_dict()
            if event.rerolled_from is not None
            else None
        ),
        "pending_check": (
            _pending_check_to_dict(event.pending_check)
            if event.pending_check is not None
            else None
        ),
    }


def _event_from_dict(data: dict[str, Any]) -> Event:
    event = Event()
    event.event_id = UUID(data["event_id"])
    event.event_description = data.get("event_description")
    event.event_type = data.get("event_type", "text")
    event.options = list(data.get("options", []))
    event.player_input = data.get("player_input")
    event.event_success = data.get("event_success")
    event.event_outcome = data.get("event_outcome")
    event.difficulty = int(data.get("difficulty", 10))
    event.primary_stat = coerce_stat(data.get("primary_stat"))
    raw_riddle_answer = data.get("riddle_answer")
    event.riddle_answer = (
        str(raw_riddle_answer)[:MAX_RIDDLE_ANSWER_LENGTH]
        if raw_riddle_answer
        else None
    )
    raw_option_stats = data.get("option_stats")
    event.option_stats = (
        [coerce_stat(value) for value in raw_option_stats]
        if isinstance(raw_option_stats, list)
        else []
    )
    event.rarity = parse_rarity(data.get("rarity")) or "common"
    event.roll = _roll_from_dict(data.get("roll"))
    reward_data = data.get("reward")
    event.reward = _item_from_dict(reward_data) if isinstance(reward_data, dict) else None
    # Older snapshots have no damage field; unresolved events carry none.
    event.damage = max(0, int(data.get("damage", 0) or 0))
    # Older snapshots also predate encounter images.
    image_id = data.get("image_id")
    event.image_id = str(image_id) if image_id else None
    image_alt = data.get("image_alt")
    event.image_alt = str(image_alt) if image_alt else None
    image_url = data.get("image_url")
    event.image_url = str(image_url) if image_url else None
    image_request_url = data.get("image_request_url")
    event.image_request_url = str(image_request_url) if image_request_url else None
    # Older snapshots predate adventure rerolls; they simply have no pending
    # check and start at attempt zero.
    event.check_attempt = max(0, int(data.get("check_attempt", 0) or 0))
    event.rerolled_from = _roll_from_dict(data.get("rerolled_from"))
    event.pending_check = _pending_check_from_dict(data.get("pending_check"))
    return event


def _roll_from_dict(data: dict[str, Any] | None) -> RollResult | None:
    if not data:
        return None
    return RollResult(
        die=int(data["die"]),
        modifier=int(data.get("modifier", 0)),
        total=int(data["total"]),
        dc=int(data["dc"]),
        success=bool(data["success"]),
        critical=bool(data.get("critical", False)),
        # Added with the improvisation receipt; legacy rolls load without them.
        stat=coerce_stat(data.get("stat")),
        improvisation=max(
            MIN_IMPROVISATION,
            min(MAX_IMPROVISATION, int(data.get("improvisation", 0) or 0)),
        ),
        rolls=tuple(
            int(value) for value in (data.get("rolls") or [])
        ),
        flourish=bool(data.get("flourish", False)),
        note=str(data.get("note") or "")[:80],
    )


def _pending_check_to_dict(pending: PendingCheck) -> dict[str, Any]:
    return {
        "choice": pending.choice,
        "stat": pending.stat,
        "improvisation": pending.improvisation,
        "note": pending.note,
        "use_flourish": pending.use_flourish,
        "encounter": _event_to_dict(pending.encounter),
        "health": pending.health,
        "coins": pending.coins,
        "flair": pending.flair,
        "flourishes": pending.flourishes,
        "inventory": [_item_to_dict(item) for item in pending.inventory],
        "history_length": pending.history_length,
        "turn_count": pending.turn_count,
        "roll": pending.roll.as_dict() if pending.roll is not None else None,
    }


def _pending_check_from_dict(
    data: dict[str, Any] | None,
) -> PendingCheck | None:
    if not isinstance(data, dict):
        return None
    encounter_data = data.get("encounter")
    if not isinstance(encounter_data, dict):
        return None
    return PendingCheck(
        choice=str(data.get("choice") or ""),
        stat=coerce_stat(data.get("stat")),
        improvisation=max(
            MIN_IMPROVISATION,
            min(MAX_IMPROVISATION, int(data.get("improvisation", 0) or 0)),
        ),
        note=str(data.get("note") or "")[:80],
        use_flourish=bool(data.get("use_flourish", False)),
        encounter=_event_from_dict(encounter_data),
        health=max(0, int(data.get("health", 0) or 0)),
        coins=max(0, int(data.get("coins", 0) or 0)),
        flair=max(0, int(data.get("flair", 0) or 0)),
        flourishes=max(0, int(data.get("flourishes", 0) or 0)),
        inventory=[
            _item_from_dict(item) for item in data.get("inventory", []) or []
        ],
        history_length=max(0, int(data.get("history_length", 0) or 0)),
        turn_count=max(0, int(data.get("turn_count", 0) or 0)),
        roll=_roll_from_dict(data.get("roll")),
    )


def game_to_dict(game: Game) -> dict[str, Any]:
    return {
        "version": SNAPSHOT_VERSION,
        "game": {
            "mode": game.mode,
            "player": _player_to_dict(game.player),
            "scenario": (
                _scenario_to_dict(game.scenario) if game.scenario is not None else None
            ),
            "boundaries": {
                "tone": game.boundaries.tone,
                "opt_outs": list(game.boundaries.opt_outs),
                "custom": game.boundaries.custom,
            },
            "max_rerolls": game.max_rerolls,
            "max_floors": game.max_floors,
            # Marks that ``current_rerolls`` is adventure spend. Snapshots
            # without this key refunded hero-reroll spend on load.
            "reroll_scope": "adventure",
            "current_rerolls": game.current_rerolls,
            "current_floor": game.current_floor,
            "turn_count": game.turn_count,
            "character_options": [
                _character_to_dict(character) for character in game.character_options
            ],
            "current_event": (
                _event_to_dict(game.current_event)
                if game.current_event is not None
                else None
            ),
            "event_history": [
                _event_to_dict(event) for event in game.event_history
            ],
            "is_game_complete": game.is_game_complete,
            "is_game_over": game.is_game_over,
            "epilogue": game.epilogue,
            "epilogue_title": game.epilogue_title,
            "game_id": str(game.game_id),
            "rng_seed": game.rng_seed,
        },
    }


def game_from_dict(payload: dict[str, Any]) -> Game:
    version = payload.get("version")
    if version != SNAPSHOT_VERSION:
        raise SnapshotVersionError(
            f"Unsupported game snapshot version: {version!r}"
        )

    data = payload["game"]
    scenario_data = data.get("scenario")
    boundary_data = data.get("boundaries")
    boundaries = (
        ContentBoundaries(
            tone=boundary_data.get("tone", "standard"),
            opt_outs=boundary_data.get("opt_outs", []),
            custom=boundary_data.get("custom", ""),
        )
        if isinstance(boundary_data, dict)
        else ContentBoundaries()
    )
    current_event_data = data.get("current_event")
    # Legacy snapshots may have spent the budget rerolling heroes, which no
    # longer exists. Load them with a full adventure budget; new snapshots mark
    # their reroll scope so real adventure spend survives.
    legacy_scope = data.get("reroll_scope") != "adventure"
    current_rerolls = (
        0 if legacy_scope else int(data.get("current_rerolls", 0))
    )
    game = Game(
        mode=data.get("mode", "fantasy"),
        player=_player_from_dict(data["player"]),
        scenario=(
            _scenario_from_dict(scenario_data) if scenario_data is not None else None
        ),
        boundaries=boundaries,
        max_rerolls=int(data.get("max_rerolls", 3)),
        max_floors=int(data.get("max_floors", 15)),
        current_rerolls=current_rerolls,
        current_floor=int(data.get("current_floor", 1)),
        turn_count=int(data.get("turn_count", 0)),
        character_options=[
            _character_from_dict(character)
            for character in data.get("character_options", [])
        ],
        current_event=(
            _event_from_dict(current_event_data)
            if current_event_data is not None
            else None
        ),
        event_history=[
            _event_from_dict(event) for event in data.get("event_history", [])
        ],
        is_game_complete=bool(data.get("is_game_complete", False)),
        is_game_over=bool(data.get("is_game_over", False)),
        epilogue=data.get("epilogue"),
        epilogue_title=data.get("epilogue_title"),
        game_id=UUID(data["game_id"]),
        rng_seed=(
            int(data["rng_seed"]) if data.get("rng_seed") is not None else None
        ),
    )
    return game
