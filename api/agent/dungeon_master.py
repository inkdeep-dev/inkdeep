import logging

from agent.clients import ModelClient
from agent.parsing import parse_event, parse_resolution, parse_string_list
from agent.prompts import (
    ACTION_RESOLUTION,
    CHARACTER_GENERATION,
    CHARACTER_OPTIONS_GENERATION,
    DETERMINE_EVENT_OUTCOME,
    DETERMINE_EVENT_SUCCESS,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
    FUNNY_MODE,
    SCENARIO_GENERATION,
    SCENARIO_OPTIONS_GENERATION,
)
from game.core import Character, Event, Scenario


class DungeonMaster:
    logger = logging.getLogger(__name__)

    def __init__(self, model: ModelClient):
        """
        Initializes the DungeonMaster with a model client.
        :param model: An instance of ModelClient to interact with the LLM.
        """
        self.model = model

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
        self.logger.debug("Creating scenario with prompt: %s", prompt)
        response = self.model.get_response(prompt)
        scenario = self._scenario_from_description(response.strip(), funny_mode)
        self.logger.debug("Scenario created: %s", scenario.scenario_description)
        return scenario

    def create_scenario_options(
        self,
        funny_mode: bool = False,
        count: int = 3,
    ) -> list[Scenario]:
        prompt = SCENARIO_OPTIONS_GENERATION + f"\nReturn exactly {count} options."
        if funny_mode:
            prompt += " " + FUNNY_MODE
        response = self.model.get_response(prompt)
        descriptions = parse_string_list(response, expected=count)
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
        self.logger.debug("Creating character with prompt: %s", prompt)
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt)
        descriptions = parse_string_list(
            response,
            expected=count,
            keys=("characters",),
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
        self.logger.debug("Creating event with prompt: %s", prompt)
        response = self.model.get_response(prompt)
        description, event_type, options = parse_event(response)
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
        self.logger.debug("Resolving action with prompt: %s", prompt)
        response = self.model.get_response(prompt)
        success, outcome = parse_resolution(response)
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
        response = self.model.get_response(prompt)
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
        self.logger.debug("Concluding event with prompt: %s", prompt)
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt).strip().lower()
        if response not in ["true", "false"]:
            self.logger.error(
                'Unexpected response from model (Expected "True" or "False"): %s',
                response,
            )
            return False
        return response == "true"
