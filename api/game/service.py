import hashlib
import json
import logging
import uuid
from copy import deepcopy
from functools import wraps
from typing import Callable, TypeVar
from uuid import UUID

from agent.clients import ModelClientError, ModelConfigurationError
from agent.dungeon_master import DungeonMaster
from agent.request_context import check_generation_budget
from agent.settings import get_settings
from db.repository import GameNotFoundError, GameRepository
from game.core import (
    STATS,
    Character,
    Event,
    Game,
    Item,
    Player,
    Scenario,
)
from game.input import MAX_CHOICE_LENGTH, MAX_HERO_NAME_LENGTH, sanitize_player_text
from game.rate_limit import current_game_id
from game.shop import SHOP_CATALOG, find_shop_item

T = TypeVar("T")


class GameServiceError(Exception):
    pass


class GameNotFound(GameServiceError):
    pass


class GameStateError(GameServiceError):
    pass


class GameGenerationError(GameServiceError):
    pass


# Appended to configuration and authentication failures so the player knows
# where the fix lives. It names settings, never secret values.
MODEL_CONFIG_HINT = (
    "Check the model settings in api/.env: set OPENAI_API_KEY (and OPENAI_BASE_URL) "
    "or GOOGLE_API_KEY, or set INK_DEEP_MODEL=fake to play without a provider."
)


def _generation_message(label: str, error: Exception) -> str:
    message = f"Could not generate {label}: {error}"
    if isinstance(error, ModelConfigurationError):
        return f"{message}. {MODEL_CONFIG_HINT}"
    return message


class ShopItemNotFound(GameServiceError):
    pass


def _option_set_id(options: list[Scenario] | list[Character]) -> str:
    identities = [
        str(option.scenario_id if isinstance(option, Scenario) else option.character_id)
        for option in options
    ]
    return hashlib.sha256(json.dumps(identities).encode()).hexdigest()


def _item_payload(item: Item) -> dict:
    return {
        "id": str(item.item_id),
        "name": item.name,
        "description": item.description,
        "rarity": item.rarity,
        "kind": item.kind,
    }


def _serialize_mutation(operation):
    @wraps(operation)
    def guarded(self, game_id, *args, **kwargs):
        game = self._find(game_id)
        if not game.mutation_lock.acquire(blocking=False):
            raise GameStateError("Another action is in progress for this game")
        game_token = current_game_id.set(str(game_id))
        try:
            # Copy the entire domain state together to preserve nested aliases.
            previous = deepcopy({
                key: value for key, value in vars(game).items() if key != "mutation_lock"
            })
            try:
                return operation(self, game_id, *args, **kwargs)
            except Exception:
                # Keep the lock attribute available to readers waiting to snapshot.
                vars(game).update(previous)
                raise
        finally:
            current_game_id.reset(game_token)
            game.mutation_lock.release()

    return guarded


class GameService:
    logger = logging.getLogger(__name__)

    def __init__(
        self,
        repository: GameRepository,
        dungeon_master: DungeonMaster,
        max_floors: int = 10,
        max_rerolls: int = 3,
        max_turns: int = 40,
        max_action_length: int = MAX_CHOICE_LENGTH,
        rng_seed: int | None = None,
    ) -> None:
        self.repository = repository
        self.dungeon_master = dungeon_master
        self.max_floors = max_floors
        self.max_rerolls = max_rerolls
        self.max_turns = max_turns
        self.max_action_length = max_action_length
        # A fixed seed makes a whole run reproducible; ``None`` keeps the
        # per-game random seed production uses.
        self.rng_seed = rng_seed

    @classmethod
    def build(
        cls,
        repository: GameRepository,
        dungeon_master: DungeonMaster,
    ) -> "GameService":
        settings = get_settings()
        return cls(
            repository=repository,
            dungeon_master=dungeon_master,
            max_floors=settings.max_floors,
            max_rerolls=settings.max_rerolls,
            max_turns=settings.max_turns,
            max_action_length=settings.max_action_length,
            rng_seed=settings.rng_seed,
        )

    def _generate(self, operation: Callable[[], T], label: str) -> T:
        try:
            return operation()
        except (ModelClientError, ValueError) as exc:
            self.logger.exception("Generation failed during %s", label)
            raise GameGenerationError(_generation_message(label, exc)) from exc

    def _find(self, game_id: UUID) -> Game:
        try:
            return self.repository.find_game(game_id)
        except GameNotFoundError as exc:
            raise GameNotFound(str(exc)) from exc

    def _save(self, game: Game) -> Game:
        try:
            check_generation_budget()
        except ModelClientError as exc:
            raise GameGenerationError(str(exc)) from exc
        self.repository.save_game(game)
        return game

    def _require_scenario(self, game: Game) -> Scenario:
        scenario = game.scenario
        if scenario is None or not scenario.scenario_description:
            raise GameStateError("Select a scenario before continuing")
        return scenario

    def _require_character(self, game: Game) -> Character:
        character = game.player.player_character
        if character is None or not character.character_description:
            raise GameStateError("Select a character before continuing")
        return character

    def _reroll_allowed(self, game: Game) -> None:
        if game.current_rerolls >= game.max_rerolls:
            raise GameStateError("No rerolls remaining")

    def _generate_event(self, game: Game, floor: int | None = None) -> Event:
        scenario = self._require_scenario(game)
        character = self._require_character(game)
        target_floor = game.current_floor if floor is None else floor
        event = self._generate(
            lambda: self.dungeon_master.create_event(
                scenario=scenario,
                character=character,
                floor=target_floor,
                max_floors=game.max_floors,
                history=game.event_history,
                rarity=game.event_rarity(target_floor),
            ),
            "the next encounter",
        )
        self._pin_event_id(game, event, target_floor)
        return event

    def _pin_event_id(self, game: Game, event: Event, floor: int) -> None:
        """Derive a stable event id when the service runs on a fixed seed.

        Rolls and loot draw their sub-seed from the event id, so a random uuid
        would keep a seeded run from being reproducible. Production keeps the
        uuid; seeded runs derive it from the state that produced the encounter.
        """
        if self.rng_seed is None:
            return
        material = ":".join(
            [
                str(game.ensure_rng_seed()),
                "event",
                str(floor),
                str(len(game.event_history)),
                str(game.turn_count),
                event.event_description or "",
            ]
        )
        event.event_id = uuid.uuid5(uuid.NAMESPACE_OID, material)

    def create_game(self, mode: str, hero_name: str) -> Game:
        if mode not in {"fantasy", "fun"}:
            raise GameStateError("Mode must be either 'fantasy' or 'fun'")
        hero_name = sanitize_player_text(hero_name)
        if not hero_name:
            raise GameStateError("Hero name is required")
        if len(hero_name) > MAX_HERO_NAME_LENGTH:
            raise GameStateError("Hero name is too long")

        scenarios = self._generate(
            lambda: self.dungeon_master.create_scenario_options(
                funny_mode=mode == "fun",
            ),
            "scenario options",
        )
        game = Game(
            mode=mode,
            player=Player(player_name=hero_name),
            max_floors=self.max_floors,
            max_rerolls=self.max_rerolls,
            scenario_options=scenarios,
        )
        if self.rng_seed is not None:
            game.rng_seed = self.rng_seed
        else:
            game.ensure_rng_seed()
        return self._save(game)

    def get_game(self, game_id: UUID) -> Game:
        game = self._find(game_id)
        with game.mutation_lock:
            return game

    @_serialize_mutation
    def reroll_scenarios(self, game_id: UUID) -> Game:
        game = self._find(game_id)
        self._reroll_allowed(game)
        if game.current_event is not None or game.current_floor > 1:
            raise GameStateError("Scenarios can no longer be rerolled")

        scenarios = self._generate(
            lambda: self.dungeon_master.create_scenario_options(
                funny_mode=game.mode == "fun",
            ),
            "scenario options",
        )
        game.scenario_options = scenarios
        game.scenario = None
        game.player.player_character = None
        game.character_options = []
        game.current_rerolls += 1
        return self._save(game)

    @_serialize_mutation
    def select_scenario(self, game_id: UUID, index: int, option_set_id: str) -> Game:
        game = self._find(game_id)
        if option_set_id != _option_set_id(game.scenario_options):
            raise GameStateError("Scenario options have changed; reload before selecting")
        if index < 0 or index >= len(game.scenario_options):
            raise GameStateError("Scenario index is out of range")

        scenario = game.scenario_options[index]
        characters = self._generate(
            lambda: self.dungeon_master.create_character_options(
                scenario=scenario,
                hero_name=game.player.player_name,
            ),
            "character options",
        )
        game.scenario = scenario
        game.scenario_options = []
        game.player.player_character = None
        game.player.health = None
        game.character_options = characters
        game.current_floor = 1
        game.current_event = None
        game.event_history = []
        game.is_game_complete = False
        game.is_game_over = False
        game.epilogue = None
        game.turn_count = 0
        return self._save(game)

    @_serialize_mutation
    def reroll_characters(self, game_id: UUID) -> Game:
        game = self._find(game_id)
        self._reroll_allowed(game)
        if game.current_event is not None or game.player.player_character is not None:
            raise GameStateError("Characters can no longer be rerolled")

        scenario = self._require_scenario(game)
        characters = self._generate(
            lambda: self.dungeon_master.create_character_options(
                scenario=scenario,
                hero_name=game.player.player_name,
            ),
            "character options",
        )
        game.character_options = characters
        game.current_rerolls += 1
        return self._save(game)

    @_serialize_mutation
    def select_character(self, game_id: UUID, index: int, option_set_id: str) -> Game:
        game = self._find(game_id)
        if option_set_id != _option_set_id(game.character_options):
            raise GameStateError("Character options have changed; reload before selecting")
        if index < 0 or index >= len(game.character_options):
            raise GameStateError("Character index is out of range")

        scenario = self._require_scenario(game)
        character = game.character_options[index]
        event = self._generate(
            lambda: self.dungeon_master.create_event(
                scenario=scenario,
                character=character,
                floor=1,
                max_floors=game.max_floors,
                history=[],
                rarity=game.event_rarity(1),
            ),
            "the first encounter",
        )
        game.player.player_character = character
        game.player.reset_health()
        game.character_options = []
        game.current_floor = 1
        game.current_event = event
        game.event_history = []
        game.is_game_complete = False
        game.is_game_over = False
        game.epilogue = None
        game.turn_count = 0
        self._pin_event_id(game, event, 1)
        return self._save(game)

    @_serialize_mutation
    def make_choice(self, game_id: UUID, choice: str) -> Game:
        game = self._find(game_id)
        if game.is_game_complete:
            raise GameStateError("The adventure is already complete")
        if game.is_game_over:
            raise GameStateError("The adventure is over")
        if game.turn_count >= self.max_turns:
            raise GameStateError(
                "This adventure has reached its turn limit. Start a new adventure."
            )
        if game.current_event is None:
            raise GameStateError("There is no active encounter")
        if game.current_event.event_outcome is not None:
            raise GameStateError("This encounter has already been resolved")

        player_choice = sanitize_player_text(choice)
        if not player_choice:
            raise GameStateError("A choice is required")
        if len(player_choice) > min(self.max_action_length, MAX_CHOICE_LENGTH):
            raise GameStateError("Choice is too long")

        scenario = self._require_scenario(game)
        character = self._require_character(game)
        # A suggested option names the ability it tests; free text stays neutral.
        stat = game.current_event.stat_for_option(player_choice)
        modifier = character.modifier(stat) if stat is not None else 0
        roll = game.action_roll(game.current_event, modifier=modifier)
        event = self._generate(
            lambda: self.dungeon_master.resolve_action(
                scenario=scenario,
                character=character,
                event=game.current_event,
                player_prompt=player_choice,
                roll=roll,
                items=list(game.player.inventory),
                history=game.event_history,
            ),
            "the action outcome",
        )
        game.current_event = event
        game.event_history.append(event)
        game.turn_count += 1
        # Loot is resolved before the outcome can end the run, so a fatal event
        # still honours the reward it proposed.
        self._grant_reward(game, event)
        game.apply_event_damage(event)
        return self._save(game)

    @staticmethod
    def _grant_reward(game: Game, event: Event) -> None:
        """Grant the event's loot on a success, then retire the candidate.

        The dice decide success. A failed encounter forfeits the reward, and
        clearing it keeps a resolved event from paying out twice.
        """
        if event.reward is not None:
            if event.event_success:
                item = game.reward_item(event)
                if item is not None:
                    game.player.add_item(item)
            event.reward = None

    @_serialize_mutation
    def claim_reward(self, game_id: UUID, token: str, coins: int) -> Game:
        """Credit coins won in a wait-time minigame.

        Rewards are not model calls, so they skip the generation budget. The
        game itself clamps the amount and ignores a reused token.
        """
        game = self._find(game_id)
        game.claim_reward(token, coins)
        self.repository.save_game(game)
        return game

    @_serialize_mutation
    def purchase_item(self, game_id: UUID, item_id: str) -> Game:
        """Buy one catalog item, deducting coins and granting it together.

        The mutation decorator holds the game lock and rolls the whole state
        back on failure, so a rejected purchase cannot charge the player or add
        the item. A second concurrent purchase therefore either sees the new
        balance or is turned away as already in progress.
        """
        game = self._find(game_id)
        if game.is_game_over:
            raise GameStateError("The adventure is over")
        shop_item = find_shop_item(item_id)
        if shop_item is None:
            raise ShopItemNotFound("That item is not in the shop")
        if shop_item.unique and game.player.has_item(shop_item.name):
            raise GameStateError(f"{shop_item.name} is already in your inventory")
        if not game.player.spend_coins(shop_item.price):
            raise GameStateError(
                f"{shop_item.name} costs {shop_item.price} coins; "
                f"you have {game.player.coins}"
            )
        game.player.add_item(shop_item.to_item())
        # Purchases are not model calls, so they skip the generation budget.
        self.repository.save_game(game)
        return game

    @_serialize_mutation
    def next_floor(self, game_id: UUID) -> Game:
        game = self._find(game_id)
        if game.is_game_complete:
            raise GameStateError("The adventure is already complete")
        if game.is_game_over:
            raise GameStateError("The adventure is over")
        if game.current_event is None:
            raise GameStateError("There is no active encounter")
        if game.current_event.event_outcome is None:
            raise GameStateError("Resolve the current encounter before continuing")

        if game.current_floor >= game.max_floors:
            scenario = self._require_scenario(game)
            character = self._require_character(game)
            game.epilogue = self._generate(
                lambda: self.dungeon_master.create_epilogue(
                    scenario=scenario,
                    character=character,
                    history=game.event_history,
                ),
                "the epilogue",
            )
            game.is_game_complete = True
            game.current_event = None
            return self._save(game)

        next_floor = game.current_floor + 1
        event = self._generate_event(game, floor=next_floor)
        game.current_floor = next_floor
        game.current_event = event
        return self._save(game)

    @staticmethod
    def snapshot(game: Game) -> dict:
        with game.mutation_lock:
            scenario_options = game.scenario_options
            character_options = game.character_options
            event = game.current_event
            is_complete = game.is_game_complete
            # A defeat is terminal too: the encounter shows no further options.
            is_terminal = is_complete or game.is_game_over
            max_health = game.player.max_health
            health = (
                game.player.health
                if game.player.health is not None
                else max_health
            )
            return {
                "uuid": str(game.game_id),
                "mode": game.mode,
                "heroName": game.player.player_name,
                "scenarioDescription": (
                    game.scenario.scenario_description if game.scenario else ""
                ),
                "characterDescription": (
                    game.player.player_character.character_description
                    if game.player.player_character
                    else ""
                ),
                "maxRerolls": game.max_rerolls,
                "currentRerolls": game.current_rerolls,
                "scenarioOptionSetId": _option_set_id(scenario_options),
                "characterOptionSetId": _option_set_id(character_options),
                "scenarios": [
                    scenario.scenario_description or ""
                    for scenario in scenario_options
                ],
                "characters": [
                    character.character_description or ""
                    for character in character_options
                ],
                # Ability scores per option, index-aligned with "characters", so
                # the player can compare builds before choosing a hero.
                "characterStats": [
                    {stat: character.stats[stat] for stat in STATS}
                    for character in character_options
                ],
                "items": [
                    _item_payload(item) for item in game.player.inventory
                ],
                "coins": game.player.coins,
                "health": health,
                "maxHealth": max_health,
                "isGameOver": game.is_game_over,
                "shop": [
                    shop_item.as_dict(owned=game.player.has_item(shop_item.name))
                    for shop_item in SHOP_CATALOG
                ],
                "stats": (
                    {
                        stat: game.player.player_character.stats[stat]
                        for stat in STATS
                    }
                    if game.player.player_character
                    else None
                ),
                "currentFloor": game.current_floor,
                "maxFloors": game.max_floors,
                "adventureText": game.epilogue
                if is_complete
                else (event.event_description if event else None),
                "encounterType": None if is_terminal else (event.event_type if event else None),
                "options": [] if is_terminal else (list(event.options) if event else []),
                "optionStats": (
                    [] if is_terminal else (list(event.option_stats) if event else [])
                ),
                "isGameComplete": is_complete,
                "lastOutcome": None if is_complete else (event.event_outcome if event else None),
                "lastChoice": None if is_complete else (event.player_input if event else None),
                "lastOutcomeSuccess": None
                if is_complete
                else (event.event_success if event else None),
                "lastDamage": (
                    event.damage
                    if not is_complete and event and event.event_outcome
                    else None
                ),
                "lastRoll": (
                    event.roll.as_dict()
                    if not is_complete and event and event.roll is not None
                    else None
                ),
                "difficulty": None if is_complete else (event.difficulty if event else None),
                "eventRarity": None
                if is_complete
                else (event.rarity if event else None),
                "encounterResolved": bool(is_complete or (event and event.event_outcome)),
            }
