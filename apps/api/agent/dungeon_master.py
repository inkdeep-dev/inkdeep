import logging
from .prompts import (
    DETERMINE_EVENT_SUCCESS,
    FUNNY_MODE,
    SCENARIO_GENERATION,
    CHARACTER_GENERATION,
    EVENT_GENERATION,
    DETERMINE_EVENT_OUTCOME
)
from game.core import Scenario, Character, Event
from .clients import ModelClient

class DungeonMaster:

    logger = logging.getLogger(__name__)

    def __init__(self, model: ModelClient):
        """
        Initializes the DungeonMaster with a model client.
        :param model: An instance of ModelClient to interact with the LLM.
        """
        self.model = model

    def create_scenario(self, funny_mode: bool = False) -> Scenario:
        """
        Creates a scenario for the game.
        :param funny_mode: If True, the scenario will be humorous and absurd.
        :return: A Scenario object with the generated scenario description.
        """
        prompt = SCENARIO_GENERATION
        if funny_mode:
            prompt += " " + FUNNY_MODE
        self.logger.debug(f"Creating scenario with prompt: {prompt}")
        response = self.model.get_response(prompt)
        scenario = Scenario(funny_mode=funny_mode)
        scenario.scenario_description = response.strip()
        self.logger.debug(f"Scenario created: {scenario.scenario_description}")
        return scenario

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
        logging.debug(f"Creating character with prompt: {prompt}")
        response = self.model.get_response(prompt)
        logging.debug(f"Character creation response: {response}")
        character = Character(character_name=character_name)
        character.character_description = response.strip()
        return character
 
    def create_event(self, scenario: Scenario, character: Character) -> Event:
        """
        Creates an event for the game based on the current scenario and character.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :return: An Event object with the generated event description.
        """
        prompt = (
            EVENT_GENERATION
            + f"\nScenario: {scenario.scenario_description}"
            + f"\nCharacter: {character.character_description}"
        )
        logging.debug(f"Creating event with prompt: {prompt}")
        response = self.model.get_response(prompt)
        logging.debug(f"Event creation response: {response}")
        event = Event()
        event.event_description = response.strip()
        return event

    def conclude_event(self, scenario: Scenario, character: Character, event: Event, event_success: bool) -> Event:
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
        logging.debug(f"Concluding event with prompt: {prompt}")
        response = self.model.get_response(prompt)
        event.event_outcome = response.strip()
        logging.debug(f"Event outcome: {event.event_outcome}")
        return event
        
        
    def determine_event_outcome(self, scenario: Scenario, event: Event, character: Character, player_prompt: str) -> bool:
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
            self.logger.error(f'Unexpected response from model (Expected "True" or "False"): {response}')
            return False
        # parse boolean from response
        outcome = response.strip().lower() == "true"
        return outcome
