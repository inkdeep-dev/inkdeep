import logging
import re
from collections.abc import Callable
from typing import TypeVar

from agent.clients import (
    ModelClient,
    ModelClientError,
    ModelEmptyResponseError,
    ModelResponseError,
)
from agent.parsing import (
    ParsedAssessment,
    ParsedReward,
    parse_action_assessment,
    parse_event,
    parse_resolution_detail,
)
from agent.prompts import (
    ACTION_ASSESSMENT,
    ACTION_RESOLUTION,
    DETERMINE_EVENT_OUTCOME,
    DETERMINE_EVENT_SUCCESS,
    ENCOUNTER_NOVELTY_RULE,
    EPILOGUE_GENERATION,
    EVENT_GENERATION_JSON,
    EVENT_INVENTORY_RULES,
    EVENT_RARITY_GUIDANCE,
    EVENT_SCHEMA,
    FUNNY_MODE,
    INVENTORY_OWNERSHIP_RULES,
    MAX_INVENTORY_DESCRIPTION_LENGTH,
    MAX_INVENTORY_PROMPT_ITEMS,
    RESOLUTION_SCHEMA,
    SCENE_DESCRIPTION,
    SCENE_FUNNY_MODE,
    build_repair_prompt,
    guard_prompt,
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
from game.randomness import (
    RARITY_DC_BONUS,
    Rarity,
    RollResult,
    clamp_dc,
    floor_dc_bonus,
    parse_rarity,
)
from game.rate_limit import reserve_model_call

T = TypeVar("T")

_WHITESPACE_RE = re.compile(r"\s+")
_QUOTED_TEXT_RE = re.compile(r'["“][^"”]{8,}["”]')
_RIDDLE_CUE_RE = re.compile(r"\b(?:riddle|inscription|plaque|puzzle|question)\b", re.IGNORECASE)
MAX_SCENE_LENGTH = 400

# The next-encounter prompt keeps the last few floors with their outcomes and
# the player's words for continuity. Older floors are listed by description
# only, as creatures and motifs that must not come back, which keeps the
# prompt short even on the deepest floor.
RECENT_HISTORY_LIMIT = 3
MAX_USED_ENCOUNTERS = 12


def _riddle_layout_problem(payload) -> str | None:
    """Return why a text encounter's riddle layout is unusable, if it is."""
    if payload.event_type != "text":
        return None
    description = payload.description or ""
    has_question = "?" in description
    has_quote = bool(_QUOTED_TEXT_RE.search(description))
    if payload.riddle_answer and not has_question:
        return (
            "an encounter with a hidden answer must quote a question ending with "
            "a question mark"
        )
    if _RIDDLE_CUE_RE.search(description) and not has_question and not has_quote:
        return (
            "the description mentions a riddle or inscription without quoting the "
            "question"
        )
    if description.rstrip().endswith(":"):
        return "the description ends with a colon and omits the question it introduces"
    return None


class DungeonMaster:
    logger = logging.getLogger(__name__)

    def __init__(self, model: ModelClient):
        """
        Initializes the DungeonMaster with a model client.
        :param model: An instance of ModelClient to interact with the LLM.
        """
        self.model = model

    def _call_model(self, prompt: str, *, phase: str, attempt: int = 1) -> str:
        # Providers can return an empty completion when reasoning or output
        # hits the token budget. Retry once before failing the whole turn.
        retried = False
        while True:
            try:
                check_generation_budget()
                reserve_model_call()
                response = self.model.get_response(prompt)
                check_generation_budget()
                return response
            except ModelEmptyResponseError as exc:
                details = {
                    "request_id": request_id.get(),
                    "phase": phase,
                    "attempt": attempt,
                    "retried": retried,
                    "error_class": type(exc).__name__,
                }
                if retried:
                    self.logger.error(
                        "Model returned an empty response", extra=details
                    )
                    raise
                retried = True
                self.logger.warning(
                    "Model returned an empty response; retrying once",
                    extra=details,
                )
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
        error_message = ""
        try:
            return parser(response)
        except ValueError as exc:
            error_message = str(exc)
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
            build_repair_prompt(response, schema, error=error_message),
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
        described = [event for event in history if event.event_description]
        if not described:
            return ""
        recent = described[-RECENT_HISTORY_LIMIT:]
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

    def _used_encounter_text(self, history: list[Event] | None) -> str:
        """List earlier floors as a compact do-not-repeat block.

        The recent floors above already carry their outcomes and the player's
        words. Older floors only need their descriptions, because the next
        encounter uses them solely to avoid repeating a creature, object, or
        motif.
        """
        if not history:
            return ""
        described = [event for event in history if event.event_description]
        if not described:
            return ""
        earlier = [
            event.event_description for event in described[:-RECENT_HISTORY_LIMIT]
        ]
        block = ""
        if earlier:
            entries = "\n".join(
                f"- {untrusted_block('event', description)}"
                for description in earlier[-MAX_USED_ENCOUNTERS:]
            )
            block = f"\nEncounters already used:\n{entries}"
        return f"{block}\n{ENCOUNTER_NOVELTY_RULE}"

    def _parse_event_payload(self, text: str):
        payload = parse_event(text)
        problem = _riddle_layout_problem(payload)
        if problem:
            raise ValueError(f"Invalid encounter: {problem}")
        return payload

    def _history_variety_text(self, history: list[Event] | None) -> str:
        """List openings, riddles, and answers already used in this run."""
        if not history:
            return ""
        openings: list[str] = []
        answers: list[str] = []
        quotes: list[str] = []
        for event in history:
            description = (event.event_description or "").strip()
            if description:
                opening = " ".join(description.split()[:6])
                if opening and opening not in openings:
                    openings.append(opening)
                for quote in _QUOTED_TEXT_RE.findall(description):
                    quote = _WHITESPACE_RE.sub(" ", quote).strip()
                    if quote and quote not in quotes:
                        quotes.append(quote)
            answer = (event.riddle_answer or "").strip()
            if answer and answer not in answers:
                answers.append(answer)
        lines: list[str] = []
        if openings:
            lines.append(
                "Used openings (do not repeat): "
                + ", ".join(
                    untrusted_block("opening", opening)
                    for opening in openings[-6:]
                )
            )
        if answers:
            lines.append(
                "Used riddle answers (never reuse): "
                + ", ".join(untrusted_block("answer", answer) for answer in answers[-10:])
            )
        if quotes:
            lines.append(
                "Used riddles or questions (never reuse): "
                + " | ".join(
                    untrusted_block("riddle", quote[:180]) for quote in quotes[-8:]
                )
            )
        return "\nVariety restrictions:\n" + "\n".join(lines) if lines else ""

    def _event_inventory_text(self, items: list[Item] | None) -> str:
        if not items:
            return f"\nInventory: the player carries nothing.\n{EVENT_INVENTORY_RULES}"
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
            f"\nInventory:\n{EVENT_INVENTORY_RULES}\n" + "\n".join(lines)
        )

    def create_event(
        self,
        scenario: Scenario,
        character: Character,
        floor: int = 1,
        max_floors: int = 15,
        history: list[Event] | None = None,
        rarity: Rarity = "common",
        items: list[Item] | None = None,
        coins: int = 0,
    ) -> Event:
        """
        Creates an event for the game based on the current scenario and character.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param floor: The current floor number.
        :param max_floors: The total number of floors.
        :param history: Recent resolved events for continuity.
        :param rarity: The rarity the service drew for this floor.
        :param items: The hero's current inventory.
        :param coins: The hero's current coin balance.
        :return: An Event object with the generated event description.
        """
        event_rarity = parse_rarity(rarity) or "common"
        tone = f"\nTone: {FUNNY_MODE}" if scenario.funny_mode else ""
        prompt = guard_prompt(
            EVENT_GENERATION_JSON
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nFloor: {floor} of {max_floors}"
            + f"\nCoins: {coins}"
            + tone
            + f"\nEncounter rarity: {event_rarity} — "
            + EVENT_RARITY_GUIDANCE[event_rarity]
            + self._event_inventory_text(items)
            + self._event_history_text(history)
            + self._used_encounter_text(history)
            + self._history_variety_text(history)
        )
        payload = self._generate_parsed(
            prompt,
            phase="event",
            parser=self._parse_event_payload,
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
        event.options = (
            []
            if payload.event_type == "text"
            else [
                self._safe_text(
                    option,
                    phase="event options",
                    fallback=SAFE_OPTION_FALLBACK,
                )
                for option in payload.options
            ]
        )
        # The model only hints at difficulty; the service keeps it in range.
        base_difficulty = clamp_dc(
            payload.difficulty if payload.difficulty is not None else 10
        )
        # Rarer encounters are harder, and the dungeon itself gets deeper; both
        # bonuses are applied here so the service and the prompt agree.
        event.difficulty = clamp_dc(
            base_difficulty + RARITY_DC_BONUS[event_rarity] + floor_dc_bonus(floor)
        )
        event.primary_stat = coerce_stat(payload.stat)
        event.option_stats = (
            [] if payload.event_type == "text" else list(payload.option_stats)
        )
        event.reward = self._event_reward(payload.reward)
        if (
            payload.riddle_answer
            and event.event_type == "text"
            and not is_meta_instruction(payload.riddle_answer)
        ):
            event.riddle_answer = payload.riddle_answer
        elif payload.riddle_answer and is_meta_instruction(payload.riddle_answer):
            self.logger.warning(
                "Rejected unsafe model output",
                extra={"phase": "event answer", "output_class": "meta_instruction"},
            )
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

    def assess_improvisation(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        player_prompt: str,
        items: list[Item] | None = None,
        history: list[Event] | None = None,
    ) -> ParsedAssessment:
        """Judge how well a free-text action fits, before the dice are rolled.

        The result is advisory and bounded: a small modifier at most, never a
        verdict. There is no repair call for this phase; a malformed reply rolls
        neutral so an unparseable note cannot cost the player their turn.
        """
        stat_note = (
            f"\nPrimary ability: {event.primary_stat}" if event.primary_stat else ""
        )
        riddle_note = (
            f"\nExpected answer: {untrusted_block('riddle_answer', event.riddle_answer)}"
            if event.riddle_answer
            else ""
        )
        prompt = guard_prompt(
            ACTION_ASSESSMENT
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nEncounter: {untrusted_block('encounter', event.event_description)}"
            + f"\nEncounter type: {event.event_type}"
            + stat_note
            + riddle_note
            + self._inventory_text(items)
            + self._event_history_text(history)
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}"
        )
        response = self._call_model(prompt, phase="action assessment")
        try:
            return parse_action_assessment(response)
        except ValueError as exc:
            self.logger.warning(
                "Assessment failed validation; rolling neutral",
                extra={
                    "request_id": request_id.get(),
                    "phase": "action assessment",
                    "error_class": type(exc).__name__,
                },
            )
            return ParsedAssessment(stat=None, improvisation=0)

    def resolve_action(
        self,
        scenario: Scenario,
        character: Character,
        event: Event,
        player_prompt: str,
        roll: RollResult | None = None,
        items: list[Item] | None = None,
        history: list[Event] | None = None,
        *,
        automatic_success: bool = False,
        floor: int = 1,
        coins: int = 0,
    ) -> Event:
        if roll is None and not automatic_success:
            raise ValueError("An action resolution needs a roll or automatic_success")
        stat_note = f"\nPrimary ability: {event.primary_stat}" if event.primary_stat else ""
        riddle_note = (
            f"\nExpected answer: {untrusted_block('riddle_answer', event.riddle_answer)}"
            if event.riddle_answer
            else ""
        )
        floor_minimum = 2 if floor >= 8 else 1
        floor_note = (
            f"\nFloor: {floor}\nDamage minimum on an ordinary failure: {floor_minimum}"
        )
        coins_note = f"\nCoins: {coins}"
        reward_note = (
            f"\nEncounter reward: {untrusted_block('reward', event.reward.name)} "
            "(only granted on success; no other item can be acquired)"
            if event.reward is not None
            else "\nEncounter reward: none (the hero cannot acquire any item or coins "
            "from this action)"
        )
        dice_note = (
            f"\nDice: {roll.describe()}"
            if roll is not None
            else "\nDice: no roll was needed; the player answered the riddle correctly: success."
        )
        prompt = guard_prompt(
            ACTION_RESOLUTION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nEncounter: {untrusted_block('encounter', event.event_description)}"
            + f"\nEncounter type: {event.event_type}"
            + stat_note
            + riddle_note
            + floor_note
            + coins_note
            + reward_note
            + self._inventory_text(items)
            + self._event_history_text(history)
            + dice_note
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}"
        )

        def parse_for_roll(text: str):
            parsed = parse_resolution_detail(text)
            if roll is not None and parsed.success != roll.success:
                raise ValueError("Resolution success must match the supplied roll")
            if roll is None and parsed.success is not True:
                raise ValueError("Resolution for a solved riddle must report success")
            return parsed

        parsed = self._generate_parsed(
            prompt,
            phase="action resolution",
            parser=parse_for_roll,
            schema=RESOLUTION_SCHEMA,
        )
        event.player_input = player_prompt
        event.roll = roll
        # The dice decide the result; the model only narrates it. A solved
        # riddle is the one automatic success, with no die on record.
        if automatic_success:
            event.event_success = True
        else:
            assert roll is not None
            event.event_success = roll.success
        event.event_outcome = self._safe_text(
            parsed.outcome,
            phase="action resolution",
            fallback=SAFE_OUTCOME_FALLBACK,
        )
        # Damage is only a proposal; the service clamps and applies it.
        event.damage = parsed.damage
        return event

    def _epilogue_inventory_text(self, items: list[Item] | None) -> str:
        if not items:
            return "\nFinal inventory: empty."
        lines = []
        for item in items[:MAX_INVENTORY_PROMPT_ITEMS]:
            lines.append(
                f"- {untrusted_block('item', item.name)} ({item.rarity}, {item.kind})"
            )
        if len(items) > MAX_INVENTORY_PROMPT_ITEMS:
            lines.append(f"- and {len(items) - MAX_INVENTORY_PROMPT_ITEMS} more items")
        return "\nFinal inventory:\n" + "\n".join(lines)

    def _epilogue_history_text(self, history: list[Event] | None) -> str:
        if not history:
            return ""
        lines = []
        for index, event in enumerate(history, start=1):
            description = (event.event_description or "")[:240]
            outcome = (event.event_outcome or "unresolved")[:320]
            if event.event_success is True:
                result = "success"
            elif event.event_success is False:
                result = "failure"
            else:
                result = "unresolved"
            lines.append(
                f"- Floor {index} ({result}): "
                f"{untrusted_block('event', description)} "
                f"Outcome: {untrusted_block('outcome', outcome)}"
            )
        return "\nRun summary:\n" + "\n".join(lines)

    def create_epilogue(
        self,
        scenario: Scenario,
        character: Character,
        history: list[Event] | None = None,
        items: list[Item] | None = None,
        coins: int = 0,
    ) -> str:
        prompt = guard_prompt(
            EPILOGUE_GENERATION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + self._epilogue_inventory_text(items)
            + f"\nCoins: {coins}"
            + self._epilogue_history_text(history)
        )
        response = self._call_model(prompt, phase="epilogue")
        return self._safe_text(
            response.strip(),
            phase="epilogue",
            fallback=SAFE_NARRATIVE_FALLBACK,
        )

    def describe_scene(self, description: str, *, funny_mode: bool = False) -> str:
        """Rewrite an encounter into an empty place for the offline image library.

        This is only called by ``scripts/bootstrap_images.py``; it never runs on
        a request path.  The result must stay generic so one backdrop can serve
        many encounters.
        """
        tone = f"\nPlace style: {SCENE_FUNNY_MODE}" if funny_mode else ""
        prompt = guard_prompt(
            SCENE_DESCRIPTION
            + tone
            + f"\nEncounter: {untrusted_block('encounter', description)}"
        )
        response = self._call_model(prompt, phase="scene description")
        scene = _WHITESPACE_RE.sub(" ", response).strip().strip("\"'").strip()
        if not scene or is_meta_instruction(scene):
            raise ModelResponseError("Model returned an unusable scene description")
        return scene[:MAX_SCENE_LENGTH]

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
