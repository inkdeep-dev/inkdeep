import hashlib
import json
import logging
import random
import re
import uuid
from copy import deepcopy
from functools import wraps
from typing import Callable, TypeVar
from uuid import UUID

from agent.clients import (
    BYOKAuthenticationError,
    ModelAuthenticationError,
    ModelClientError,
    ModelConfigurationError,
    ModelRateLimitError,
)
from agent.dungeon_master import DungeonMaster
from agent.request_context import check_generation_budget
from agent.settings import get_settings
from db.repository import GameNotFoundError, GameRepository
from game.archetypes import draw_archetypes
from game.core import (
    FLAIR_PER_FLOURISH,
    MAX_FLAIR,
    MAX_FLOURISHES,
    MAX_IMPROVISATION,
    MIN_IMPROVISATION,
    STATS,
    Character,
    Event,
    Game,
    Item,
    PendingCheck,
    Player,
    Scenario,
    flair_title,
    riddle_answer_matches,
)
from game.images import SceneMatcher
from game.input import MAX_CHOICE_LENGTH, MAX_HERO_NAME_LENGTH, sanitize_player_text
from game.premise import build_scenario
from game.randomness import derive_seed
from game.rate_limit import current_game_id, rate_limit_byok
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


class ItemNotFound(GameServiceError):
    pass


def _option_set_id(options: list[Scenario] | list[Character]) -> str:
    identities = [
        str(option.scenario_id if isinstance(option, Scenario) else option.character_id)
        for option in options
    ]
    return hashlib.sha256(json.dumps(identities).encode()).hexdigest()


def _item_payload(item: Item) -> dict:
    effect = item.effect
    return {
        "id": str(item.item_id),
        "name": item.name,
        "description": item.description,
        "rarity": item.rarity,
        "kind": item.kind,
        "usable": effect is not None,
        "effect": {"kind": effect.kind, "amount": effect.amount} if effect else None,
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
        max_floors: int = 15,
        max_rerolls: int = 3,
        max_turns: int = 40,
        max_action_length: int = MAX_CHOICE_LENGTH,
        rng_seed: int | None = None,
        image_matcher: SceneMatcher | None = None,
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
        # ``None`` disables encounter images entirely, which is the default
        # until a validated library and embedder are available.
        self.image_matcher = image_matcher

    @classmethod
    def build(
        cls,
        repository: GameRepository,
        dungeon_master: DungeonMaster,
        image_matcher: SceneMatcher | None = None,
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
            image_matcher=image_matcher,
        )

    def _generate(self, operation: Callable[[], T], label: str) -> T:
        try:
            return operation()
        except ModelRateLimitError:
            # Preserve the provider's retry hint so the route can answer 429.
            raise
        except ModelAuthenticationError as exc:
            # A BYOK secret belongs to the caller, so it gets a clean 401
            # instead of the shared-key 502 with a remediation hint. The flag is
            # reset before exception handlers run, so mark the exception itself.
            if rate_limit_byok.get():
                raise BYOKAuthenticationError(str(exc)) from exc
            self.logger.exception("Generation failed during %s", label)
            raise GameGenerationError(_generation_message(label, exc)) from exc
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
                items=list(game.player.inventory),
                coins=game.player.coins,
                scene_cue=game.event_scene_cue(target_floor),
            ),
            "the next encounter",
        )
        self._pin_event_id(game, event, target_floor)
        self._attach_image(event, game)
        return event

    def _attach_image(self, event: Event, game: Game) -> None:
        """Attach a committed scene image, never failing the turn.

        A missing library, a below-threshold score, or a broken embedder all
        leave the event without an image; the UI then keeps its gradient.
        Matching is limited to the game's tone, so office jokes never get a
        dungeon backdrop.
        """
        if self.image_matcher is None:
            return
        try:
            result = self.image_matcher.match(
                event.event_description, kind="encounter", mode=game.mode
            )
        except Exception:
            self.logger.exception(
                "Encounter image matching failed; using the fallback"
            )
            return
        if result.asset is None:
            event.image_request_url = result.request_url
            return
        event.image_id = result.asset.id
        event.image_alt = result.asset.alt or result.asset.name
        event.image_url = result.asset.url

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

    def _draw_character_options(self, game: Game) -> list[Character]:
        """Offer three classic archetypes for the run.

        The draw is seeded from the game seed alone, so a fixed seed run always
        shows the same hand. Hero rerolls are gone; the adventure budget now
        buys a reroll on a failed check instead.
        """
        rng = random.Random(
            derive_seed(game.ensure_rng_seed(), "character-options")
        )
        return [
            archetype.to_character(game.player.player_name)
            for archetype in draw_archetypes(rng, count=3)
        ]

    def create_game(self, mode: str, hero_name: str) -> Game:
        if mode not in {"fantasy", "fun"}:
            raise GameStateError("Mode must be either 'fantasy' or 'fun'")
        hero_name = sanitize_player_text(hero_name)
        if not hero_name:
            raise GameStateError("Hero name is required")
        if len(hero_name) > MAX_HERO_NAME_LENGTH:
            raise GameStateError("Hero name is too long")

        game = Game(
            mode=mode,
            player=Player(player_name=hero_name),
            max_floors=self.max_floors,
            max_rerolls=self.max_rerolls,
            scenario=build_scenario(mode == "fun"),
        )
        if self.rng_seed is not None:
            game.rng_seed = self.rng_seed
        else:
            game.ensure_rng_seed()
        game.character_options = self._draw_character_options(game)
        return self._save(game)

    def get_game(self, game_id: UUID) -> Game:
        game = self._find(game_id)
        with game.mutation_lock:
            return game

    @_serialize_mutation
    def reroll_scenarios(self, game_id: UUID) -> Game:
        # The premise is the same dungeon for every run now, so there is nothing
        # to reroll. The route stays for older clients and answers 409.
        self._find(game_id)
        raise GameStateError("The dungeon is fixed; there are no scenarios to reroll")

    @_serialize_mutation
    def select_scenario(self, game_id: UUID, index: int, option_set_id: str) -> Game:
        # Kept only so a stale client gets a clear conflict instead of a 404.
        self._find(game_id)
        raise GameStateError(
            "The dungeon is fixed; choose a hero instead of a scenario"
        )

    @_serialize_mutation
    def reroll_characters(self, game_id: UUID) -> Game:
        # Kept for one release so older clients get a clear conflict instead of
        # a 404. The reroll budget now belongs to failed adventure checks.
        self._find(game_id)
        raise GameStateError(
            "Rerolling heroes is no longer available; "
            "reroll a failed check instead"
        )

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
                items=list(game.player.inventory),
                coins=game.player.coins,
                scene_cue=game.event_scene_cue(1),
            ),
            "the first encounter",
        )
        game.player.player_character = character
        game.reset_health()
        game.character_options = []
        game.current_floor = 1
        game.current_event = event
        game.event_history = []
        game.is_game_complete = False
        game.is_game_over = False
        game.epilogue = None
        game.turn_count = 0
        self._pin_event_id(game, event, 1)
        self._attach_image(event, game)
        return self._save(game)

    @_serialize_mutation
    def make_choice(
        self, game_id: UUID, choice: str, use_flourish: bool = False
    ) -> Game:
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
        if use_flourish and game.player.flourishes <= 0:
            raise GameStateError("No Flourishes available")

        player_choice = sanitize_player_text(choice)
        if not player_choice:
            raise GameStateError("A choice is required")
        if len(player_choice) > min(self.max_action_length, MAX_CHOICE_LENGTH):
            raise GameStateError("Choice is too long")

        scenario = self._require_scenario(game)
        character = self._require_character(game)
        event = game.current_event
        solved_by_answer = (
            event.event_type == "text"
            and riddle_answer_matches(player_choice, event.riddle_answer)
        )
        if event.is_suggested_option(player_choice):
            # A suggested option names the ability it tests.
            stat = event.stat_for_option(player_choice)
            improvisation = 0
            note = ""
            solves_riddle = solved_by_answer
        elif solved_by_answer:
            # A typed riddle answer that matches the hidden answer skips both
            # the assessment and the die, so a short answer cannot be penalized
            # into a setback.
            stat = event.primary_stat
            improvisation = 0
            note = ""
            solves_riddle = True
        else:
            # Free text gets one bounded, advisory assessment before the roll.
            # The dice still decide success; Flair only shifts the odds a little.
            assessment = self._generate(
                lambda: self.dungeon_master.assess_improvisation(
                    scenario=scenario,
                    character=character,
                    event=event,
                    player_prompt=player_choice,
                    items=list(game.player.inventory),
                    history=game.event_history,
                ),
                "the action assessment",
            )
            stat = assessment.stat or event.primary_stat
            improvisation = max(
                MIN_IMPROVISATION,
                min(MAX_IMPROVISATION, int(assessment.improvisation)),
            )
            note = assessment.note
            solves_riddle = event.event_type == "text" and assessment.solves_riddle

        modifier = character.modifier(stat) if stat is not None else 0
        modifier += improvisation
        # A failed check can be rerolled from exactly this point, so capture the
        # prior state before resolving anything.
        prior_health = game.player.health
        prior_coins = game.player.coins
        prior_flair = game.player.flair
        prior_flourishes = game.player.flourishes
        prior_inventory = deepcopy(list(game.player.inventory))
        prior_history_length = len(game.event_history)
        prior_turn_count = game.turn_count
        encounter = deepcopy(event)
        roll = None
        if not solves_riddle:
            if use_flourish:
                # A failed generation rolls the whole mutation back, including this.
                game.spend_flourish()
            roll = game.action_roll(
                event,
                modifier=modifier,
                stat=stat,
                improvisation=improvisation,
                flourish=use_flourish,
                note=note,
            )
        resolved = self._generate(
            lambda: self.dungeon_master.resolve_action(
                scenario=scenario,
                character=character,
                event=event,
                player_prompt=player_choice,
                roll=roll,
                items=list(game.player.inventory),
                history=game.event_history,
                automatic_success=solves_riddle,
                floor=game.current_floor,
                coins=game.player.coins,
            ),
            "the action outcome",
        )
        self._reveal_riddle_answer(resolved, player_choice)
        game.current_event = resolved
        game.event_history.append(resolved)
        game.turn_count += 1
        # Improvisation pays off even when the dice turn on the hero: the player
        # is rewarded for the attempt, not only for the outcome.
        flair_gained = game.award_improvisation(improvisation)
        if flair_gained:
            game.player.add_coins(flair_gained)
        # Loot is resolved before the outcome can end the run, so a fatal event
        # still honours the reward it proposed.
        self._grant_reward(game, resolved)
        game.apply_event_damage(resolved)
        if resolved.event_success is False:
            resolved.pending_check = PendingCheck(
                choice=player_choice,
                stat=stat,
                improvisation=improvisation,
                note=note,
                use_flourish=use_flourish,
                encounter=encounter,
                health=prior_health if prior_health is not None else 0,
                coins=prior_coins,
                flair=prior_flair,
                flourishes=prior_flourishes,
                inventory=prior_inventory,
                history_length=prior_history_length,
                turn_count=prior_turn_count,
                roll=roll,
            )
        return self._save(game)

    _NON_ANSWER_VERBS = frozenset(
        "take takes steal steals grab grabs attack attacks hit hits slash slashes "
        "swing swings use uses open opens pull pulls push pushes climb climbs jump "
        "jumps dodge dodges run runs hide hides search searches look looks inspect "
        "inspects touch touches pick picks".split()
    )

    @classmethod
    def _reveal_riddle_answer(cls, event: Event, choice: str | None = None) -> None:
        """Guarantee a failed riddle reply names its hidden answer.

        The resolution prompt asks the model to reveal the answer after a wrong
        guess. If the narrative omits it, the service appends the answer so a
        failed riddle never leaves the player without the solution. Unrelated
        physical actions such as stealing an object do not count as an answer
        attempt and do not trigger the reveal.
        """
        if event.event_success is not False or not event.riddle_answer:
            return
        words = re.findall(r"[a-z']+", (choice or "").casefold())
        if words and words[0] in cls._NON_ANSWER_VERBS:
            return
        outcome = event.event_outcome or ""
        if riddle_answer_matches(
            outcome, event.riddle_answer, reject_negation=False
        ):
            return
        sentence = f"The correct answer was {event.riddle_answer}."
        event.event_outcome = f"{outcome} {sentence}".strip()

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
    def reroll_check(self, game_id: UUID) -> Game:
        """Reroll the d20 on a failed check and keep the second result.

        The failed resolution is undone first, including damage, loot, Flair,
        coins, and the history entry, then the same action is resolved once more
        with a new attempt seed. A success lifts the defeat that ended the run.
        The second result always stands, so a check can be rerolled only once.
        """
        game = self._find(game_id)
        if game.is_game_complete:
            raise GameStateError("The adventure is already complete")
        event = game.current_event
        if (
            event is None
            or event.pending_check is None
            or event.check_attempt != 0
            or event.event_success is not False
        ):
            raise GameStateError("There is no failed check to reroll")
        self._reroll_allowed(game)

        pending = event.pending_check
        scenario = self._require_scenario(game)
        character = self._require_character(game)

        # Undo the failed resolution before resolving the same action again.
        game.player.health = pending.health
        game.player.coins = pending.coins
        game.player.flair = pending.flair
        game.player.flourishes = pending.flourishes
        game.player.inventory = deepcopy(pending.inventory)
        game.event_history = game.event_history[: pending.history_length]
        game.turn_count = pending.turn_count
        game.is_game_over = False

        encounter = pending.encounter
        stat = pending.stat
        modifier = character.modifier(stat) if stat is not None else 0
        modifier += pending.improvisation
        if pending.use_flourish and not game.spend_flourish():
            raise GameStateError("No Flourishes available")
        attempt = event.check_attempt + 1
        roll = game.action_roll(
            encounter,
            modifier=modifier,
            stat=stat,
            improvisation=pending.improvisation,
            flourish=pending.use_flourish,
            note=pending.note,
            attempt=attempt,
        )
        resolved = self._generate(
            lambda: self.dungeon_master.resolve_action(
                scenario=scenario,
                character=character,
                event=encounter,
                player_prompt=pending.choice,
                roll=roll,
                items=list(game.player.inventory),
                history=game.event_history,
                floor=game.current_floor,
                coins=game.player.coins,
            ),
            "the action outcome",
        )
        self._reveal_riddle_answer(resolved, pending.choice)
        game.current_event = resolved
        game.event_history.append(resolved)
        game.turn_count += 1
        flair_gained = game.award_improvisation(pending.improvisation)
        if flair_gained:
            game.player.add_coins(flair_gained)
        self._grant_reward(game, resolved)
        game.apply_event_damage(resolved)
        resolved.rerolled_from = pending.roll
        resolved.check_attempt = attempt
        game.current_rerolls += 1
        return self._save(game)

    @_serialize_mutation
    def purchase_item(self, game_id: UUID, item_id: str) -> Game:
        """Buy one catalog item, deducting coins and granting it together.

        The mutation decorator holds the game lock and rolls the whole state
        back on failure, so a rejected purchase cannot charge the player or add
        the item. A second concurrent purchase therefore either sees the new
        balance or is turned away as already in progress.
        """
        game = self._find(game_id)
        if game.is_game_complete:
            raise GameStateError("The adventure is already complete")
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
        # Shopping is a decision to move on: the failed check's reroll window
        # closes so a later reroll cannot undo the purchase.
        if (
            game.current_event is not None
            and game.current_event.pending_check is not None
        ):
            game.current_event.pending_check = None
        # Purchases are not model calls, so they skip the generation budget.
        self.repository.save_game(game)
        return game

    @_serialize_mutation
    def use_item(self, game_id: UUID, item_id: str) -> Game:
        """Consume one usable inventory item, freeing the turn from a reroll."""
        game = self._find(game_id)
        if game.is_game_complete:
            raise GameStateError("The adventure is already complete")
        if game.is_game_over:
            raise GameStateError("The adventure is over")
        item = game.player.find_item(item_id)
        if item is None:
            if find_shop_item(item_id) is not None:
                raise GameStateError("You do not own that item")
            raise ItemNotFound("That item is not in your inventory")
        if item.effect is None:
            raise GameStateError(f"{item.name} cannot be used")
        if game.player.health is None or game.player.health >= game.max_health:
            raise GameStateError("Your health is already full")
        if item.effect.kind == "heal":
            healed = game.player.heal(item.effect.amount, game.max_health)
            if healed <= 0:
                raise GameStateError("Your health is already full")
        game.player.inventory.remove(item)
        # Using an item is a decision to move on, so a failed check's reroll
        # window closes just as it does for a purchase.
        if (
            game.current_event is not None
            and game.current_event.pending_check is not None
        ):
            game.current_event.pending_check = None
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
                    items=list(game.player.inventory),
                    coins=game.player.coins,
                ),
                "the epilogue",
            )
            game.epilogue_title = flair_title(game.player.flair)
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
            max_health = game.max_health
            health = (
                game.player.health
                if game.player.health is not None
                else max_health
            )
            # The server owns this decision: only a first failed check with
            # budget left may be rerolled, and the second result stands.
            can_reroll = bool(
                not is_complete
                and event is not None
                and event.pending_check is not None
                and event.event_success is False
                and event.check_attempt == 0
                and game.current_rerolls < game.max_rerolls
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
                "canReroll": can_reroll,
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
                "flair": game.player.flair,
                "maxFlair": MAX_FLAIR,
                "flairPerFlourish": FLAIR_PER_FLOURISH,
                "flourishes": game.player.flourishes,
                "maxFlourishes": MAX_FLOURISHES,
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
                "epilogueTitle": game.epilogue_title,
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
                "rerolledFrom": (
                    event.rerolled_from.as_dict()
                    if not is_complete
                    and event
                    and event.rerolled_from is not None
                    else None
                ),
                "difficulty": None if is_complete else (event.difficulty if event else None),
                "eventRarity": None
                if is_complete
                else (event.rarity if event else None),
                "encounterResolved": bool(is_complete or (event and event.event_outcome)),
                "encounterImageId": (
                    None if is_complete or event is None else event.image_id
                ),
                "encounterImageAlt": (
                    None if is_complete or event is None else event.image_alt
                ),
                "encounterImageUrl": (
                    None if is_complete or event is None else event.image_url
                ),
                "encounterImageRequestUrl": (
                    None if is_complete or event is None else event.image_request_url
                ),
            }
