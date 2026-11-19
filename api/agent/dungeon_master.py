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
    guard_prompt,
    untrusted_block,
)
from agent.safety import (
    SAFE_EVENT_FALLBACK,
    SAFE_NARRATIVE_FALLBACK,
    SAFE_OPTION_FALLBACK,
    SAFE_OUTCOME_FALLBACK,
    is_meta_instruction,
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
            lines.append(
                f"- {untrusted_block('event', event.event_description)} "
                f"Outcome: {untrusted_block('outcome', outcome)}"
            )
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
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt)
        descriptions = parse_string_list(response, expected=count)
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
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt)
        descriptions = parse_string_list(
            response,
            expected=count,
            keys=("characters",),
        )
        characters = []
        for description in descriptions:
            character = Character(character_name=hero_name)
            character.character_description = self._safe_text(
                description,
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
        prompt = guard_prompt(
            EVENT_GENERATION_JSON
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nFloor: {floor} of {max_floors}"
            + self._event_history_text(history)
        )
        response = self.model.get_response(prompt)
        description, event_type, options = parse_event(response)
        event = Event()
        if is_meta_instruction(description):
            self.logger.warning(
                "Rejected unsafe model output",
                extra={"phase": "event", "output_class": "meta_instruction"},
            )
            event.event_description = SAFE_EVENT_FALLBACK
            event.event_type = "text"
            event.options = []
            return event
        event.event_description = description
        event.event_type = event_type
        event.options = [
            self._safe_text(
                option,
                phase="event options",
                fallback=SAFE_OPTION_FALLBACK,
            )
            for option in options
        ]
        return event

    def resolve_action(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        player_prompt: str,
    ) -> Event:
        prompt = guard_prompt(
            ACTION_RESOLUTION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nEncounter: {untrusted_block('encounter', event.event_description)}"
            + f"\nEncounter type: {event.event_type}"
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}"
        )
        response = self.model.get_response(prompt)
        success, outcome = parse_resolution(response)
        event.player_input = player_prompt
        event.event_success = success
        event.event_outcome = self._safe_text(
            outcome,
            phase="action resolution",
            fallback=SAFE_OUTCOME_FALLBACK,
        )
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
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt)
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
        response = self.model.get_response(prompt).strip().lower()
        if response not in ["true", "false"]:
            self.logger.warning(
                "Unexpected model verdict",
                extra={"phase": "event success", "output_class": "invalid_verdict"},
            )
            return False
        return response == "true"
