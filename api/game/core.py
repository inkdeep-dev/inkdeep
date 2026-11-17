from abc import ABC
import uuid

class Game:
    """
    Class object holding basic game session information.
    """

    def __init__(self, scenario: "Scenario", player: "Player"):
        self.game_id = uuid.uuid4()  
        self.n_rerolls = 3
        self.scenario = scenario
        self.player = player
        self.current_event = None
        self.event_history: list["Event"] = []


class Scenario:
    """
    Class object holding basic scenario information.
    """

    def __init__(self, funny_mode: bool = False):
        self.scenario_id = uuid.uuid4()
        self.funny_mode = funny_mode
        self.scenario_description = None

class Player:
    """
    Class object holding basic player information.
    """

    def __init__(self, player_name: str):
        self.player_id = uuid.uuid4()
        self.player_name = player_name
        self.player_character = None


class Character:
    """
    Class object holding basic character information.
    """

    def __init__(self, character_name: str):
        self.character_id = uuid.uuid4()
        self.character_name = character_name
        self.character_description = None


class Event(ABC):
    """
    Class object holding basic event information.
    """

    def __init__(self):
        self.event_id = uuid.uuid4()
        self.event_description = None
        self.player_input = None
        self.event_outcome = None
