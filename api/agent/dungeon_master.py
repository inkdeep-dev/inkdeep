import logging
from collections.abc import Callable
from typing import TypeVar

from agent.clients import ModelClient, ModelClientError, ModelResponseError
from agent.parsing import (
    ParsedReward,
    parse_character_options,
    parse_event,
    parse_resolution_detail,
    parse_string_list,
)
from agent.prompts import (
    ACTION_RESOLUTION,
    CHARACTER_GENERATION,
    CHARACTER_OPTIONS_GENERATION,
    DETERMINE_EVENT_OUTCOME,
    DETERMINE_EVENT_SUCCESS,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
    EVENT_RARITY_GUIDANCE,
    EVENT_SCHEMA,
    FUNNY_MODE,
    INVENTORY_OWNERSHIP_RULES,
    MAX_INVENTORY_DESCRIPTION_LENGTH,
    MAX_INVENTORY_PROMPT_ITEMS,
    RESOLUTION_SCHEMA,
    SCENARIO_GENERATION,
    SCENARIO_OPTIONS_GENERATION,
    build_repair_prompt,
    character_options_schema,
    guard_prompt,
    option_list_schema,
    untrusted_block,
)
from agent.request_context import (
    GenerationBudget,
    check_generation_budget,
    generation_budget,
    request_id,
)
from agent.safety import (
    SAFE_EVENT_FALLBACK,
    SAFE_NARRATIVE_FALLBACK,
    SAFE_OPTION_FALLBACK,
    SAFE_OUTCOME_FALLBACK,
    is_meta_instruction,
)
from game.core import Character, Event, Item, Scenario, coerce_stat
from game.randomness import RARITY_DC_BONUS, Rarity, RollResult, clamp_dc, parse_rarity
from game.rate_limit import reserve_model_call

T = TypeVar("T")


class DungeonMaster:
    logger = logging.getLogger(__name__)

    def __init__(self, model: ModelClient):
        """
        Initializes the DungeonMaster with a model client.
        :param model: An instance of ModelClient to interact with the LLM.
        """
        self.model = model

    def _call_model(self, prompt: str, *, phase: str, attempt: int = 1) -> str:
        try:
            check_generation_budget()
            reserve_model_call()
            response = self.model.get_response(prompt)
            check_generation_budget()
            return response
        except ModelClientError as exc:
            self.logger.error(
                "Model request failed",
                extra={
                    "request_id": request_id.get(),
                    "phase": phase,
                    "attempt": attempt,
                    "error_class": type(exc).__name__,
                },
            )
            raise

    def _generate_parsed(
        self,
        prompt: str,
        *,
        phase: str,
        parser: Callable[[str], T],
        schema: str,
    ) -> T:
        token = generation_budget.set(generation_budget.get() or GenerationBudget())
        try:
            return self._generate_parsed_with_budget(
                prompt, phase=phase, parser=parser, schema=schema
            )
        finally:
            generation_budget.reset(token)

    def _generate_parsed_with_budget(
        self, prompt: str, *, phase: str, parser: Callable[[str], T], schema: str
    ) -> T:
        response = self._call_model(prompt, phase=phase)
        try:
            return parser(response)
        except ValueError as exc:
            self.logger.warning(
                "Model response failed validation",
                extra={
                    "request_id": request_id.get(),
                    "phase": phase,
                    "attempt": 1,
                    "error_class": type(exc).__name__,
                },
            )

        repaired = self._call_model(
            build_repair_prompt(response, schema),
            phase=phase,
            attempt=2,
        )
        try:
            return parser(repaired)
        except ValueError as exc:
            self.logger.error(
                "Model response failed validation after repair",
                extra={
                    "request_id": request_id.get(),
                    "phase": phase,
                    "attempt": 2,
                    "error_class": type(exc).__name__,
                },
            )
            raise ModelResponseError(
                f"Could not parse the model response for {phase} after repair: {exc}"
            ) from exc

    def _safe_text(self, text: str, *, phase: str, fallback: str) -> str:
        if not is_meta_instruction(text):
            return text
        self.logger.warning(
            "Rejected unsafe model output",
            extra={"phase": phase, "output_class": "meta_instruction"},
        )
        return fallback

    def _event_history_text(self, history: list[Event] | None) -> str:
        if not history:
            return ""
        recent = [event for event in history[-3:] if event.event_description]
        if not recent:
            return ""
        lines = []
        for event in recent:
            outcome = event.event_outcome or "unresolved"
            entry = (
                f"- {untrusted_block('event', event.event_description)} "
                f"Outcome: {untrusted_block('outcome', outcome)}"
            )
            # The player's own words carry forward, so a later scene can pay
            # off what the hero actually did.
            if event.player_input:
                entry += (
                    f" Player action: "
                    f"{untrusted_block('player_action', event.player_input)}"
                )
            lines.append(entry)
        return "\nRecent events:\n" + "\n".join(lines)

    def _scenario_from_description(
        self,
        description: str,
        funny_mode: bool,
    ) -> Scenario:
        scenario = Scenario(funny_mode=funny_mode)
        scenario.scenario_description = description
        return scenario

    def create_scenario(self, funny_mode: bool = False) -> Scenario:
        """
        Creates a scenario for the game.
        :param funny_mode: If True, the scenario will be humorous and absurd.
        :return: A Scenario object with the generated scenario description.
        """
        prompt = SCENARIO_GENERATION
        if funny_mode:
            prompt += " " + FUNNY_MODE
        response = self._call_model(prompt, phase="scenario")
        description = self._safe_text(
            response.strip(),
            phase="scenario",
            fallback=SAFE_NARRATIVE_FALLBACK,
        )
        return self._scenario_from_description(description, funny_mode)

    def create_scenario_options(
        self,
        funny_mode: bool = False,
        count: int = 3,
    ) -> list[Scenario]:
        prompt = SCENARIO_OPTIONS_GENERATION + f"\nReturn exactly {count} options."
        if funny_mode:
            prompt += " " + FUNNY_MODE
        descriptions = self._generate_parsed(
            prompt,
            phase="scenario options",
            parser=lambda text: parse_string_list(text, expected=count),
            schema=option_list_schema(count),
        )
        return [
            self._scenario_from_description(
                self._safe_text(
                    description,
                    phase="scenario options",
                    fallback=SAFE_OPTION_FALLBACK,
                ),
                funny_mode,
            )
            for description in descriptions
        ]

    def create_character(self, scenario: Scenario, character_name: str) -> Character:
        """
        Creates a character for the game based on the provided scenario.
        :param scenario: The scenario in which the character will exist.
        :param character_name: The name of the character.
        :return: A Character object with the generated character description.
        """
        prompt = guard_prompt(
            CHARACTER_GENERATION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nCharacter Name: {untrusted_block('hero_name', character_name)}"
        )
        response = self._call_model(prompt, phase="character")
        character = Character(character_name=character_name)
        character.character_description = self._safe_text(
            response.strip(),
            phase="character",
            fallback=SAFE_NARRATIVE_FALLBACK,
        )
        return character

    def create_character_options(
        self,
        scenario: Scenario,
        hero_name: str,
        count: int = 3,
    ) -> list[Character]:
        prompt = guard_prompt(
            CHARACTER_OPTIONS_GENERATION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero Name: {untrusted_block('hero_name', hero_name)}"
            + f"\nReturn exactly {count} options."
        )
        options = self._generate_parsed(
            prompt,
            phase="character options",
            parser=lambda text: parse_character_options(text, expected=count),
            schema=character_options_schema(count),
        )
        characters = []
        for option in options:
            character = Character(
                character_name=hero_name,
                stats=option.stats,
            )
            character.character_description = self._safe_text(
                option.description,
                phase="character options",
                fallback=SAFE_OPTION_FALLBACK,
            )
            characters.append(character)
        return characters

    def create_event(
        self,
        scenario: Scenario,
        character: Character,
        floor: int = 1,
        max_floors: int = 10,
        history: list[Event] | None = None,
        rarity: Rarity = "common",
    ) -> Event:
        """
        Creates an event for the game based on the current scenario and character.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param floor: The current floor number.
        :param max_floors: The total number of floors.
        :param history: Recent resolved events for continuity.
        :param rarity: The rarity the service drew for this floor.
        :return: An Event object with the generated event description.
        """
        event_rarity = parse_rarity(rarity) or "common"
        prompt = guard_prompt(
            EVENT_GENERATION_JSON
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nFloor: {floor} of {max_floors}"
            + f"\nEncounter rarity: {event_rarity} — "
            + EVENT_RARITY_GUIDANCE[event_rarity]
            + self._event_history_text(history)
        )
        payload = self._generate_parsed(
            prompt,
            phase="event",
            parser=parse_event,
            schema=EVENT_SCHEMA,
        )
        event = Event()
        event.rarity = event_rarity
        if is_meta_instruction(payload.description):
            self.logger.warning(
                "Rejected unsafe model output",
                extra={"phase": "event", "output_class": "meta_instruction"},
            )
            event.event_description = SAFE_EVENT_FALLBACK
            event.event_type = "text"
            event.options = []
            return event
        event.event_description = payload.description
        event.event_type = payload.event_type
        event.options = [
            self._safe_text(
                option,
                phase="event options",
                fallback=SAFE_OPTION_FALLBACK,
            )
            for option in payload.options
        ]
        # The model only hints at difficulty; the service keeps it in range.
        base_difficulty = clamp_dc(
            payload.difficulty if payload.difficulty is not None else 10
        )
        # Rarer encounters are harder; the bonus is applied by the service.
        event.difficulty = clamp_dc(base_difficulty + RARITY_DC_BONUS[event_rarity])
        event.primary_stat = coerce_stat(payload.stat)
        event.option_stats = list(payload.option_stats)
        event.reward = self._event_reward(payload.reward)
        return event

    def _event_reward(self, reward: ParsedReward | None) -> Item | None:
        """Turn a parsed proposal into the event's candidate loot."""
        if reward is None:
            return None
        if is_meta_instruction(reward.name) or is_meta_instruction(reward.description):
            self.logger.warning(
                "Rejected unsafe model output",
                extra={"phase": "event reward", "output_class": "meta_instruction"},
            )
            return None
        # The rarity is a model hint; the service draws the final one on success.
        return Item(
            name=reward.name,
            description=reward.description,
            kind=reward.kind,
            rarity=reward.rarity or "common",
        )

    def _inventory_text(self, items: list[Item] | None) -> str:
        """Render a bounded inventory block for the action-resolution prompt."""
        if not items:
            return f"\nInventory: the player carries nothing.\n{INVENTORY_OWNERSHIP_RULES}"
        lines = []
        for item in items[:MAX_INVENTORY_PROMPT_ITEMS]:
            description = item.description
            if len(description) > MAX_INVENTORY_DESCRIPTION_LENGTH:
                description = description[:MAX_INVENTORY_DESCRIPTION_LENGTH].rstrip() + "..."
            entry = f"- {untrusted_block('item', item.name)} ({item.rarity}"
            if description:
                entry += f", {untrusted_block('item_description', description)}"
            lines.append(entry + ")")
        if len(items) > MAX_INVENTORY_PROMPT_ITEMS:
            lines.append(f"- and {len(items) - MAX_INVENTORY_PROMPT_ITEMS} more items")
        return (
            f"\nInventory:\n{INVENTORY_OWNERSHIP_RULES}\n" + "\n".join(lines)
        )

    def resolve_action(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        player_prompt: str,
        roll: RollResult,
        items: list[Item] | None = None,
        history: list[Event] | None = None,
    ) -> Event:
        stat_note = f"\nPrimary ability: {event.primary_stat}" if event.primary_stat else ""
        prompt = guard_prompt(
            ACTION_RESOLUTION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nEncounter: {untrusted_block('encounter', event.event_description)}"
            + f"\nEncounter type: {event.event_type}"
            + stat_note
            + self._inventory_text(items)
            + self._event_history_text(history)
            + f"\nDice: {roll.describe()}"
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}"
        )
        parsed = self._generate_parsed(
            prompt,
            phase="action resolution",
            parser=parse_resolution_detail,
            schema=RESOLUTION_SCHEMA,
        )
        event.player_input = player_prompt
        event.roll = roll
        # The dice decide the result; the model only narrates it.
        event.event_success = roll.success
        event.event_outcome = self._safe_text(
            parsed.outcome,
            phase="action resolution",
            fallback=SAFE_OUTCOME_FALLBACK,
        )
        # Damage is only a proposal; the service clamps and applies it.
        event.damage = parsed.damage
        return event

    def create_epilogue(
        self,
        scenario: Scenario,
        character: Character,
        history: list[Event] | None = None,
    ) -> str:
        prompt = guard_prompt(
            EPILOGUE_GENERATION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + self._event_history_text(history)
        )
        response = self._call_model(prompt, phase="epilogue")
        return self._safe_text(
            response.strip(),
            phase="epilogue",
            fallback=SAFE_NARRATIVE_FALLBACK,
        )

    def conclude_event(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        event_success: bool,
    ) -> Event:
        """
        Concludes an event based on the scenario, character, and event success.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param event: The event that occurred.
        :param event_success: Boolean indicating if the event was successful.
        :return: An Event object with the outcome description.
        """
        prompt = guard_prompt(
            DETERMINE_EVENT_OUTCOME
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nCharacter: {untrusted_block('hero', character.character_description)}"
            + f"\nEvent: {untrusted_block('event', event.event_description)}"
            + f"\nEvent Success: {event_success}"
        )
        response = self._call_model(prompt, phase="event outcome")
        event.event_outcome = self._safe_text(
            response.strip(),
            phase="event outcome",
            fallback=SAFE_OUTCOME_FALLBACK,
        )
        return event

    def determine_event_outcome(
        self,
        scenario: Scenario,
        event: Event,
        character: Character,
        player_prompt: str,
    ) -> bool:
        """
        Determines the outcome of an event based on scenario, character, and player input.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param player_prompt: The player's input or action.
        :return: True if successful, False otherwise.
        """
        prompt = guard_prompt(
            DETERMINE_EVENT_SUCCESS
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nCharacter: {untrusted_block('hero', character.character_description)}"
            + f"\nEvent: {untrusted_block('event', event.event_description)}"
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}"
        )
        response = self._call_model(prompt, phase="event success").strip().lower()
        if response not in ["true", "false"]:
            self.logger.warning(
                "Unexpected model verdict",
                extra={"phase": "event success", "output_class": "invalid_verdict"},
            )
            return False
        return response == "true"
