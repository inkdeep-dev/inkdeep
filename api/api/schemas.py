from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from game.core import (
    FLAIR_PER_FLOURISH,
    MAX_BOUNDARY_TEXT_LENGTH,
    MAX_FLAIR,
    MAX_FLOURISHES,
    ContentOptOut,
    ContentTone,
    ItemKind,
)
from game.input import (
    MAX_CHOICE_LENGTH,
    MAX_HERO_NAME_LENGTH,
    sanitize_player_text,
)
from game.randomness import Rarity
from game.shop import MAX_SHOP_ITEM_ID_LENGTH

StatName = Literal[
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
]


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(word.capitalize() for word in rest)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ProviderBudgetResponse(ApiModel):
    """Advisory quota from the last provider response, shared org-wide."""

    remaining_requests: int | None = None
    limit_requests: int | None = None
    reset_requests: str | None = None
    remaining_tokens: int | None = None
    # A rough, server-configured estimate; the limiter never uses it.
    estimated_runs: int | None = None


class TokenBudgetResponse(ApiModel):
    """Process-wide daily token backstop; the landing page never shows it."""

    enabled: bool
    limit: int
    used: int
    remaining: int | None


class ByokBudgetResponse(ApiModel):
    """Whether this installation needs a personal key, and accepts one."""

    required: bool
    accepted: bool


class BudgetResponse(ApiModel):
    """Process-wide daily model-call budget for the landing-page indicator."""

    enabled: bool
    # ``enabled`` stays for older clients. The fields below let the UI tell a
    # capped demo apart from an uncapped shared key, a local model, and a
    # server with no key configured.
    configured: bool = False
    capped: bool = False
    byok: ByokBudgetResponse = Field(
        default_factory=lambda: ByokBudgetResponse(required=False, accepted=True)
    )
    source: Literal["server", "provider", "both"]
    limit: int
    used: int
    remaining: int | None
    resets_at: int
    provider: ProviderBudgetResponse | None = None
    tokens: TokenBudgetResponse


class ContentBoundariesRequest(ApiModel):
    """Optional content boundaries chosen before the run starts."""

    tone: ContentTone = "standard"
    opt_outs: list[ContentOptOut] = Field(default_factory=list, max_length=3)
    custom: str = Field(default="", max_length=MAX_BOUNDARY_TEXT_LENGTH)

    @field_validator("custom")
    @classmethod
    def normalize_custom(cls, value: str) -> str:
        normalized = sanitize_player_text(value)
        if len(normalized) > MAX_BOUNDARY_TEXT_LENGTH:
            raise ValueError("Boundary note is too long")
        return normalized


class ContentBoundariesResponse(ApiModel):
    tone: ContentTone = "standard"
    opt_outs: list[ContentOptOut] = Field(default_factory=list)
    custom: str = ""


class CreateGameRequest(ApiModel):
    mode: Literal["fantasy", "fun"] = "fantasy"
    hero_name: str = Field(min_length=1, max_length=MAX_HERO_NAME_LENGTH)
    boundaries: ContentBoundariesRequest = Field(
        default_factory=ContentBoundariesRequest
    )

    @field_validator("hero_name")
    @classmethod
    def normalize_hero_name(cls, value: str) -> str:
        normalized = sanitize_player_text(value)
        if not normalized:
            raise ValueError("Hero name is required")
        if len(normalized) > MAX_HERO_NAME_LENGTH:
            raise ValueError("Hero name is too long")
        return normalized


class SelectIndexRequest(ApiModel):
    index: int = Field(ge=0)
    option_set_id: str = Field(min_length=1)


class ChoiceRequest(ApiModel):
    choice: str = Field(min_length=1, max_length=MAX_CHOICE_LENGTH)
    # Spend one held Flourish to roll 2d20 and keep the better die.
    use_flourish: bool = False

    @field_validator("choice")
    @classmethod
    def normalize_choice(cls, value: str) -> str:
        normalized = sanitize_player_text(value)
        if not normalized:
            raise ValueError("A choice is required")
        if len(normalized) > MAX_CHOICE_LENGTH:
            raise ValueError("Choice is too long")
        return normalized


class PurchaseRequest(ApiModel):
    """Buy one shop item by its catalog id."""

    item_id: str = Field(min_length=1, max_length=MAX_SHOP_ITEM_ID_LENGTH)


class UseItemRequest(ApiModel):
    """Use one inventory item by its instance id or name."""

    item_id: str = Field(min_length=1, max_length=MAX_SHOP_ITEM_ID_LENGTH)


class ItemEffectResponse(ApiModel):
    kind: Literal["heal"]
    amount: int


class ItemResponse(ApiModel):
    id: str
    name: str
    description: str = ""
    rarity: Rarity = "common"
    kind: ItemKind = "treasure"
    usable: bool = False
    effect: ItemEffectResponse | None = None


class ShopItemResponse(ApiModel):
    id: str
    name: str
    description: str = ""
    rarity: Rarity = "common"
    kind: ItemKind = "treasure"
    price: int
    unique: bool = True
    owned: bool = False


class RollResponse(ApiModel):
    die: int
    modifier: int
    total: int
    dc: int
    success: bool
    critical: bool
    # The receipt: which ability was tested, the part of the modifier the model
    # awarded for improvisation, every die rolled, and the model's short note.
    stat: str | None = None
    improvisation: int = 0
    rolls: list[int] = Field(default_factory=list)
    flourish: bool = False
    note: str = ""


class GameStateResponse(ApiModel):
    uuid: str
    mode: Literal["fantasy", "fun"]
    hero_name: str
    scenario_description: str = ""
    character_description: str = ""
    boundaries: ContentBoundariesResponse = Field(
        default_factory=ContentBoundariesResponse
    )
    items: list[ItemResponse] = Field(default_factory=list)
    coins: int = 0
    # Flair is the improvisation score the run has banked; Flourishes are the
    # advantage charges earned at each threshold.
    flair: int = 0
    max_flair: int = MAX_FLAIR
    flair_per_flourish: int = FLAIR_PER_FLOURISH
    flourishes: int = 0
    max_flourishes: int = MAX_FLOURISHES
    health: int = 0
    max_health: int = 0
    is_game_over: bool = False
    shop: list[ShopItemResponse] = Field(default_factory=list)
    max_rerolls: int
    current_rerolls: int
    # Server-authoritative: true only while a first failed check has budget left
    # and the second result has not been taken yet.
    can_reroll: bool = False
    character_option_set_id: str
    characters: list[str] = Field(default_factory=list)
    character_stats: list[dict[StatName, int]] = Field(default_factory=list)
    stats: dict[StatName, int] | None = None
    current_floor: int
    max_floors: int
    adventure_text: str | None = None
    epilogue_title: str | None = None
    encounter_type: Literal["text", "combat"] | None = None
    options: list[str] = Field(default_factory=list)
    option_stats: list[StatName | None] = Field(default_factory=list)
    is_game_complete: bool = False
    last_outcome: str | None = None
    last_choice: str | None = None
    last_outcome_success: bool | None = None
    last_damage: int | None = None
    last_roll: RollResponse | None = None
    # The discarded roll when the current check was rerolled, so the receipt can
    # show both dice; null otherwise.
    rerolled_from: RollResponse | None = None
    difficulty: int | None = None
    event_rarity: Rarity | None = None
    encounter_resolved: bool = False
    # Additive and nullable: clients that predate scene images ignore them, and
    # a miss leaves both empty so the gradient fallback keeps working.
    encounter_image_id: str | None = None
    encounter_image_alt: str | None = None
    encounter_image_url: str | None = None
    # A miss keeps the image fields empty but offers a prefilled GitHub form
    # so the player can request the missing scene art themselves.
    encounter_image_request_url: str | None = None
