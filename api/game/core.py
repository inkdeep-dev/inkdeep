import secrets
import uuid
from abc import ABC
from dataclasses import dataclass, field
from threading import Lock


@dataclass
class Scenario:
    """
    Class object holding basic scenario information.
    """

    funny_mode: bool = False
    scenario_description: str | None = None
    scenario_id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class Character:
    """
    Class object holding basic character information.
    """

    character_name: str = ""
    character_description: str | None = None
    character_id: uuid.UUID = field(default_factory=uuid.uuid4)


@dataclass
class Player:
    """
    Class object holding basic player information.
    """

    player_name: str
    player_character: Character | None = None
    player_id: uuid.UUID = field(default_factory=uuid.uuid4)


class Event(ABC):
    """
    Class object holding basic event information.
    """

    def __init__(self) -> None:
        self.event_id = uuid.uuid4()
        self.event_description: str | None = None
        self.event_type: str = "text"
        self.options: list[str] = []
        self.player_input: str | None = None
        self.event_success: bool | None = None
        self.event_outcome: str | None = None


@dataclass
class Game:
    """
    Class object holding basic game session information.
    """

    mode: str = "fantasy"
    player: Player = field(default_factory=lambda: Player(player_name="Hero"))
    scenario: Scenario | None = None
    max_rerolls: int = 3
    max_floors: int = 10
    current_rerolls: int = 0
    current_floor: int = 1
    turn_count: int = 0
    scenario_options: list[Scenario] = field(default_factory=list)
    character_options: list[Character] = field(default_factory=list)
    current_event: Event | None = None
    event_history: list[Event] = field(default_factory=list)
    is_game_complete: bool = False
    epilogue: str | None = None
    game_id: uuid.UUID = field(default_factory=uuid.uuid4)
    rng_seed: int | None = None
    mutation_lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

    def ensure_rng_seed(self) -> int:
        """Return the game's random seed, creating one for older sessions."""
        if self.rng_seed is None:
            self.rng_seed = secrets.randbits(63)
        return self.rng_seed

    @property
    def n_rerolls(self) -> int:
        return self.max_rerolls - self.current_rerolls

    @property
    def hero_name(self) -> str:
        return self.player.player_name

    @property
    def character(self) -> Character | None:
        return self.player.player_character
