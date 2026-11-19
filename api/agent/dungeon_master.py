import logging
from collections.abc import Callable
from typing import TypeVar

from agent.clients import ModelClient, ModelClientError, ModelResponseError
from agent.parsing import parse_event, parse_resolution, parse_string_list
from agent.prompts import (
    ACTION_RESOLUTION,
    CHARACTER_GENERATION,
    CHARACTER_OPTIONS_GENERATION,
    DETERMINE_EVENT_OUTCOME,
    DETERMINE_EVENT_SUCCESS,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
    EVENT_SCHEMA,
    FUNNY_MODE,
    RESOLUTION_SCHEMA,
    SCENARIO_GENERATION,
    SCENARIO_OPTIONS_GENERATION,
    build_repair_prompt,
    option_list_schema,
)
from agent.request_context import (
    GenerationBudget,
    check_generation_budget,
    generation_budget,
    request_id,
)
from game.core import Character, Event, Scenario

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

    def _event_history_text(self, history: list[Event] | None) -> str:
        if not history:
            return ""
        recent = [event for event in history[-3:] if event.event_description]
        if not recent:
            return ""
        lines = []
        for event in recent:
            outcome = event.event_outcome or "unresolved"
            lines.append(f"- {event.event_description} Outcome: {outcome}")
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
        return self._scenario_from_description(response.strip(), funny_mode)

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
            self._scenario_from_description(description, funny_mode)
            for description in descriptions
        ]

    def create_character(self, scenario: Scenario, character_name: str) -> Character:
        """
        Creates a character for the game based on the provided scenario.
        :param scenario: The scenario in which the character will exist.
        :param character_name: The name of the character.
        :return: A Character object with the generated character description.
        """
        prompt = (
            CHARACTER_GENERATION
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nCharacter Name: {character_name}"
        )
        response = self._call_model(prompt, phase="character")
        character = Character(character_name=character_name)
        character.character_description = response.strip()
        return character

    def create_character_options(
        self,
        scenario: Scenario,
        hero_name: str,
        count: int = 3,
    ) -> list[Character]:
        prompt = (
            CHARACTER_OPTIONS_GENERATION
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nHero Name: {hero_name}"
            + f"\nReturn exactly {count} options."
        )
        descriptions = self._generate_parsed(
            prompt,
            phase="character options",
            parser=lambda text: parse_string_list(
                text,
                expected=count,
                keys=("characters",),
            ),
            schema=option_list_schema(count),
        )
        characters = []
        for description in descriptions:
            character = Character(character_name=hero_name)
            character.character_description = description
            characters.append(character)
        return characters

    def create_event(
        self,
        scenario: Scenario,
        character: Character,
        floor: int = 1,
        max_floors: int = 10,
        history: list[Event] | None = None,
    ) -> Event:
        """
        Creates an event for the game based on the current scenario and character.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param floor: The current floor number.
        :param max_floors: The total number of floors.
        :param history: Recent resolved events for continuity.
        :return: An Event object with the generated event description.
        """
        prompt = (
            EVENT_GENERATION_JSON
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nHero: {character.character_description}"
            + f"\nFloor: {floor} of {max_floors}"
            + self._event_history_text(history)
        )
        description, event_type, options = self._generate_parsed(
            prompt,
            phase="event",
            parser=parse_event,
            schema=EVENT_SCHEMA,
        )
        event = Event()
        event.event_description = description
        event.event_type = event_type
        event.options = options
        return event

    def resolve_action(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        player_prompt: str,
    ) -> Event:
        prompt = (
            ACTION_RESOLUTION
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nHero: {character.character_description}"
            + f"\nEncounter: {event.event_description}"
            + f"\nEncounter type: {event.event_type}"
            + f"\nPlayer Action: {player_prompt}"
        )
        success, outcome = self._generate_parsed(
            prompt,
            phase="action resolution",
            parser=parse_resolution,
            schema=RESOLUTION_SCHEMA,
        )
        event.player_input = player_prompt
        event.event_success = success
        event.event_outcome = outcome
        return event

    def create_epilogue(
        self,
        scenario: Scenario,
        character: Character,
        history: list[Event] | None = None,
    ) -> str:
        prompt = (
            EPILOGUE_GENERATION
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nHero: {character.character_description}"
            + self._event_history_text(history)
        )
        response = self._call_model(prompt, phase="epilogue")
        return response.strip()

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
        prompt = (
            DETERMINE_EVENT_OUTCOME
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nCharacter: {character.character_description}"
            + f"\nEvent: {event.event_description}"
            + f"\nEvent Success: {event_success}"
        )
        response = self._call_model(prompt, phase="event outcome")
        event.event_outcome = response.strip()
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
        prompt = (
            DETERMINE_EVENT_SUCCESS
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nCharacter: {character.character_description}"
            + f"\nEvent: {event.event_description}"
            + f"\nPlayer Action: {player_prompt}"
        )
        response = self._call_model(prompt, phase="event success").strip().lower()
        if response not in ["true", "false"]:
            self.logger.error(
                'Unexpected response from model: expected "true" or "false"'
            )
            return False
        return response == "true"
