import logging
import re
from collections import deque
from collections.abc import Callable
from threading import Lock
from time import monotonic
from typing import TypeVar

from agent.clients import (
    ModelClient,
    ModelClientError,
    ModelConfigurationError,
    ModelEmptyResponseError,
    ModelRateLimitError,
    ModelResponseError,
)
from agent.parsing import (
    ParsedAssessment,
    ParsedEvent,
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
    ENCOUNTER_SCENE_CUE_RULES,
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
    boundary_instructions,
    build_repair_prompt,
    guard_prompt,
    untrusted_block,
)
from agent.request_context import (
    GenerationBudget,
    check_generation_budget,
    generation_budget,
    request_id,
    wait_for_retry,
)
from agent.safety import (
    SAFE_EVENT_FALLBACK,
    SAFE_NARRATIVE_FALLBACK,
    SAFE_OPTION_FALLBACK,
    SAFE_OUTCOME_FALLBACK,
    boundary_violation,
    is_meta_instruction,
)
from game.core import (
    Character,
    ContentBoundaries,
    Event,
    Item,
    Scenario,
    coerce_stat,
)
from game.randomness import (
    RARITY_DC_BONUS,
    RIDDLE_TROUBLE_CUE,
    Rarity,
    RollResult,
    clamp_dc,
    derive_seed,
    floor_dc_bonus,
    parse_rarity,
)
from game.rate_limit import reserve_model_call

T = TypeVar("T")

_WHITESPACE_RE = re.compile(r"\s+")
_QUOTED_TEXT_RE = re.compile(r'["“][^"”]{8,}["”]')
_QUOTED_QUESTION_RE = re.compile(r'["“][^"”]*\?["”]')
_RIDDLE_CUE_RE = re.compile(r"\b(?:riddle|inscription|plaque|puzzle|question)\b", re.IGNORECASE)
_RIDDLE_LOOKALIKE_RE = re.compile(
    r"\b(?:riddle|puzzle|inscription|enigma|conundrum)\b"
    r"|\b(?:etched|carved|written|painted|scratched)\b[^.]{0,80}"
    r"\b(?:phrase|message|question|riddle|puzzle|code|words?|symbols?|runes?|writing)\b"
    r"|\b(?:phrase|message|words?|writing|symbols?|runes?|tablet|plaque)\b[^.]{0,60}"
    r"\b(?:solve|answer|decipher|unravel|read aloud)\b"
    r"|\b(?:solve|answer|decipher|unravel)\b[^.]{0,30}"
    r"\b(?:it|this|the (?:phrase|message|riddle|puzzle|inscription|code|tablet))\b",
    re.IGNORECASE,
)
_CLASSIC_RIDDLE_RE = re.compile(
    r"\bspeak without a mouth\b|\bhear without ears\b|\bI have cities\b|"
    r"\bcities,? but no houses\b|\bkeys? (?:but|and) (?:no locks|open no doors)\b|"
    r"\bcannot open(?: locks| doors)\b|"
    r"\btravel(?:s)? (?:the|around the) world while staying in a corner\b",
    re.IGNORECASE,
)
_PLACE_NAME_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+"
    r"(Grotto|Library|Hall|Chamber|Breakroom|Arcade|Vault|Tunnel|Corridor|"
    r"Cavern|Cellar|Gallery|Sanctum|Shrine|Tower|Keep|Bastion|Crypt|Wing|Quarter)\b"
)
_FALLBACK_RIDDLES: tuple[tuple[str, str], ...] = (
    (
        'A slate tablet stands beside a narrow door, its frame warm to the touch. '
        'The tablet reads: "Feed me and I grow, pour water on me and I die. What '
        'am I?" A small iron striker hangs on a chain below the tablet.',
        "fire",
    ),
    (
        'A brass dial waits under a glass dome on a basalt pillar. Scratched into '
        'the base is the question: "The more of me you take, the more you leave '
        'behind. What am I?" A small brass pin lies beside the dial.',
        "footsteps",
    ),
)
_OPTION_EQUIPMENT_RE = re.compile(
    r"\b(?:warhammer|hammer|axe|sword|longsword|shortsword|greatsword|dagger|"
    r"knife|blade|mace|staff|wand|bow|longbow|shortbow|crossbow|arrow|spear|"
    r"halberd|pike|club|sickle|pickaxe|shovel|wrench|pistol|rifle|revolver|"
    r"gun|katana|cutlass|rapier)\b",
    re.IGNORECASE,
)
_GENERIC_REWARD_WORDS = frozenset(
    "iron steel bronze golden gold silver small large ancient wooden stone metal "
    "simple worn rusty polished cracked dusty strange heavy light etched ornate "
    "glowing flame charred silvered brass copper crystal obsidian leather glass".split()
)
_LOOT_CLAIM_RE = re.compile(
    r"\byou\s+(?:find|finds|found|take|takes|took|pocket|pockets|pocketed|keep|"
    r"keeps|kept|collect|collects|collected|grab|grabs|grabbed|snatch|snatches|"
    r"snatched|pick up|picks up|picked up|receive|receives|received|gain|gains|"
    r"gained)\b[^.]{0,80}\b(?P<item>coins?|gold|key|keys|amulet|ring|dagger|blade|"
    r"sword|potion|scroll|treasure|loot|gem|jewel|token|chalice|sack|bottle|shard|"
    r"lantern|mace|axe|staff|wand|rope|map|book|letter)\b",
    re.IGNORECASE,
)
_DAMAGE_NUMBER_RE = re.compile(
    r"\b(?:take|takes|took|suffer|suffers|suffered|lose|loses|lost)\s+\d+\s+"
    r"(?:point|points)?\s*(?:of\s+)?damage\b",
    re.IGNORECASE,
)
_SUCCESS_CONTRADICTION_RE = re.compile(
    r"\b(?:your|the)\s+(?:answer|guess|response|code)\s+(?:is|was)\s+"
    r"(?:wrong|incorrect)\b"
    r"|\b(?:you\s+(?:are|were)|that\s+is)\s+wrong\b"
    r"|\b(?:door|gate|way|path|lid|chest|lock|hatch)\s+"
    r"(?:stays?|remains?)\s+(?:closed|shut|locked|sealed)\b"
    r"|\bdoes\s+not\s+(?:open|move|budge|work|ring|unlock)\b"
    r"|\bnothing\s+happens\b",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-z0-9']+")
MAX_SCENE_LENGTH = 400


def _place_mentions(description: str) -> list[tuple[str, str]]:
    """Return proper place names and their place-type nouns from a scene."""
    return [
        (
            f"{match.group(1).strip()} {match.group(2).strip()}",
            match.group(2).strip(),
        )
        for match in _PLACE_NAME_RE.finditer(description or "")
    ]


def _remember_unique(items: deque[str], value: str) -> None:
    if not value:
        return
    if value in items:
        items.remove(value)
    items.append(value)


class _RecentContent:
    """Bounded cross-run memory of recent riddles, answers, and place names."""

    def __init__(self, limit: int = 12) -> None:
        self._limit = limit
        self._lock = Lock()
        self._riddles: deque[str] = deque(maxlen=limit)
        self._answers: deque[str] = deque(maxlen=limit)
        self._places: deque[str] = deque(maxlen=limit)

    def record(self, description: str, answer: str | None) -> None:
        quotes = [
            _WHITESPACE_RE.sub(" ", quote.strip()).strip()
            for quote in _QUOTED_TEXT_RE.findall(description or "")
        ]
        places = [name for name, _ in _place_mentions(description or "")]
        answer_text = (answer or "").strip()
        with self._lock:
            for quote in quotes:
                _remember_unique(self._riddles, quote[:180])
            if answer_text:
                _remember_unique(self._answers, answer_text)
            for place in places:
                _remember_unique(self._places, place)

    def block(self) -> str:
        with self._lock:
            riddles = list(self._riddles)
            answers = list(self._answers)
            places = list(self._places)
        lines: list[str] = []
        if riddles:
            lines.append(
                "Recently used riddles in other runs (never reuse): "
                + " | ".join(untrusted_block("riddle", value) for value in riddles[-6:])
            )
        if answers:
            lines.append(
                "Recent riddle answers in other runs (vary): "
                + ", ".join(untrusted_block("answer", value) for value in answers[-8:])
            )
        if places:
            lines.append(
                "Recent place names in other runs (invent fresh ones): "
                + ", ".join(untrusted_block("place", value) for value in places[-8:])
            )
        return "\nRecent across runs:\n" + "\n".join(lines) if lines else ""

    def clear(self) -> None:
        with self._lock:
            self._riddles.clear()
            self._answers.clear()
            self._places.clear()


_RECENT_CONTENT = _RecentContent()


def reset_recent_content() -> None:
    """Clear the process-wide recent-content memory between tests."""
    _RECENT_CONTENT.clear()

# The next-encounter prompt keeps the last few floors with their outcomes and
# the player's words for continuity. Older floors are listed by description
# only, as creatures and motifs that must not come back, which keeps the
# prompt short even on the deepest floor.
RECENT_HISTORY_LIMIT = 3
MAX_USED_ENCOUNTERS = 12
# A shared provider key can briefly rate-limit a burst while its per-minute
# token window refills. Absorb short cooldowns without locking the player out;
# long or exhausted quotas still surface as 429.
MAX_RATE_LIMIT_RETRIES = 2
MAX_RATE_LIMIT_RETRY_WAIT_SECONDS = 30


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
    if (
        _RIDDLE_CUE_RE.search(description)
        or _RIDDLE_LOOKALIKE_RE.search(description)
    ) and not has_question and not has_quote:
        return (
            "the description mentions a riddle or inscription without quoting the "
            "question"
        )
    if description.rstrip().endswith(":"):
        return "the description ends with a colon and omits the question it introduces"
    return None


def _scene_cue_problem(payload, scene_cue) -> str | None:
    """Keep each floor's encounter tied to the trouble its cue requested."""
    if not scene_cue:
        return None
    trouble = scene_cue[0]
    description = payload.description or ""
    if trouble == RIDDLE_TROUBLE_CUE:
        if (
            payload.event_type != "text"
            or not payload.riddle_answer
            or not _QUOTED_QUESTION_RE.search(description)
        ):
            return (
                "this floor's kind of trouble is a riddle, puzzle, or inscription; "
                "use a text encounter whose description includes the riddle in "
                "double quotes ending with a question mark (like \"... What am "
                "I?\") and set answer"
            )
        return None
    if (
        payload.riddle_answer
        or _QUOTED_QUESTION_RE.search(description)
        or _RIDDLE_LOOKALIKE_RE.search(description)
    ):
        return (
            f"this floor's kind of trouble is {trouble}, not a riddle; "
            "do not ask a riddle or set answer"
        )
    return None


def _event_validation_problem(payload, history, items) -> str | None:
    """Return a deterministic validation problem for an encounter payload."""
    description = payload.description or ""
    if _CLASSIC_RIDDLE_RE.search(description):
        return "do not reuse a classic echo, map, or keys riddle"
    description_lower = description.casefold()
    if payload.reward is not None and not (
        is_meta_instruction(payload.reward.name)
        or is_meta_instruction(payload.reward.description)
    ):
        reward_words = []
        for word in _WORD_RE.findall(payload.reward.name.casefold()):
            word = word.removesuffix("'s")
            if len(word) >= 3 and word not in _GENERIC_REWARD_WORDS:
                reward_words.append(word)
        if reward_words and not any(word in description_lower for word in reward_words):
            return "reward.name must use an object named in the description"
    if payload.event_type == "combat":
        allowed_words = set(_WORD_RE.findall(description_lower))
        for item in items or []:
            allowed_words.update(_WORD_RE.findall((item.name or "").casefold()))
        for option in payload.options:
            for match in _OPTION_EQUIPMENT_RE.finditer(option):
                word = match.group(0).casefold()
                if word not in allowed_words:
                    return (
                        f"option references {word} which is not in the description "
                        "or the hero's inventory"
                    )
    if history:
        opening_words = _WORD_RE.findall(description.casefold())
        opening = tuple(opening_words[:4])
        opening_after_you = (
            tuple(opening_words[1:3]) if opening_words[:1] == ["you"] else ()
        )
        if opening:
            for event in history:
                previous_words = _WORD_RE.findall(
                    (event.event_description or "").casefold()
                )
                previous = tuple(previous_words[:4])
                previous_after_you = (
                    tuple(previous_words[1:3])
                    if previous_words[:1] == ["you"]
                    else ()
                )
                if previous and previous == opening:
                    return "the opening repeats an earlier floor"
                if (
                    opening_after_you
                    and previous_after_you
                    and opening_after_you == previous_after_you
                ):
                    return "the opening repeats an earlier floor"
        answer = (payload.riddle_answer or "").strip().casefold()
        if answer:
            for event in history:
                previous_answer = (event.riddle_answer or "").strip().casefold()
                if previous_answer and previous_answer == answer:
                    return "the riddle answer repeats an earlier floor"
        places = _place_mentions(description)
        if places:
            previous_places = [
                mention
                for event in history
                for mention in _place_mentions(event.event_description or "")
            ]
            previous_names = {name.casefold() for name, _ in previous_places}
            previous_types = {kind.casefold() for _, kind in previous_places}
            for name, kind in places:
                if name.casefold() in previous_names:
                    return "the place name repeats an earlier floor"
                if kind.casefold() in previous_types:
                    return "the place type repeats an earlier floor"
    return None


def _reward_offer_allowed(floor: int, description: str) -> bool:
    """Allow loot on floor 1 and about one in four later floors."""
    if floor <= 1:
        return True
    return derive_seed(floor, "reward-offer", description) % 4 == 0


def _unearned_loot_problem(outcome: str, event: Event, success: bool) -> str | None:
    """Reject successful outcomes that claim items or coins the state cannot grant."""
    if not success:
        return None
    claims = [match.group("item").casefold() for match in _LOOT_CLAIM_RE.finditer(outcome)]
    if not claims:
        return None
    if event.reward is None:
        return (
            "the encounter has no reward; do not say the hero acquires an item or coins"
        )
    allowed = set(_WORD_RE.findall(event.reward.name.casefold()))
    for claimed in claims:
        if claimed in {"coin", "coins", "gold"}:
            return "coins are not an encounter reward; do not say the hero acquires coins"
        stem = claimed.rstrip("s")
        if claimed in allowed or stem in allowed or any(
            len(word) >= 3 and (word.startswith(stem) or stem.startswith(word))
            for word in allowed
        ):
            continue
        return (
            f"only the encounter reward ({event.reward.name}) can be acquired; do not "
            f"mention {claimed}"
        )
    return None


class DungeonMaster:
    logger = logging.getLogger(__name__)

    def __init__(self, model: ModelClient):
        """
        Initializes the DungeonMaster with a model client.
        :param model: An instance of ModelClient to interact with the LLM.
        """
        self.model = model

    def _model_name(self) -> str:
        model = self.model
        return str(
            getattr(model, "model", None)
            or getattr(model, "model_name", None)
            or type(model).__name__
        )

    def _log_phase(
        self,
        phase: str,
        started: float,
        outcome: str,
        *,
        attempt: int = 1,
        repair_attempted: bool = False,
        error_class: str | None = None,
    ) -> None:
        duration_ms = round((monotonic() - started) * 1000, 1)
        extra = {
            "request_id": request_id.get(),
            "phase": phase,
            "duration_ms": duration_ms,
            "outcome": outcome,
            "model": self._model_name(),
            "repair_attempted": repair_attempted,
            "attempt": attempt,
        }
        if error_class:
            extra["error_class"] = error_class
        self.logger.info(
            "Model phase phase=%s duration_ms=%s outcome=%s model=%s repair=%s",
            phase,
            duration_ms,
            outcome,
            extra["model"],
            repair_attempted,
            extra=extra,
        )

    def _call_model(
        self,
        prompt: str,
        *,
        phase: str,
        attempt: int = 1,
        log_timing: bool = True,
    ) -> str:
        # Providers can return an empty completion when reasoning or output
        # hits the token budget. Retry once before failing the whole turn.
        started = monotonic()
        retried = False
        rate_limit_retries = 0
        while True:
            try:
                check_generation_budget()
                reserve_model_call()
                response = self.model.get_response(prompt)
                check_generation_budget()
                if log_timing:
                    self._log_phase(
                        phase,
                        started,
                        "ok",
                        attempt=attempt,
                        repair_attempted=attempt > 1,
                    )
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
                    self._log_phase(
                        phase,
                        started,
                        "transport_error",
                        attempt=attempt,
                        repair_attempted=attempt > 1,
                        error_class=type(exc).__name__,
                    )
                    self.logger.error(
                        "Model returned an empty response", extra=details
                    )
                    raise
                retried = True
                self.logger.warning(
                    "Model returned an empty response; retrying once",
                    extra=details,
                )
            except ModelRateLimitError as exc:
                can_retry = (
                    exc.scope == "provider"
                    and rate_limit_retries < MAX_RATE_LIMIT_RETRIES
                    and exc.retry_after <= MAX_RATE_LIMIT_RETRY_WAIT_SECONDS
                )
                if can_retry and wait_for_retry(exc.retry_after):
                    rate_limit_retries += 1
                    self.logger.warning(
                        "Provider rate limited; retrying after a short wait",
                        extra={
                            "request_id": request_id.get(),
                            "phase": phase,
                            "attempt": attempt,
                            "retry_attempt": rate_limit_retries,
                            "retry_after": exc.retry_after,
                            "error_class": type(exc).__name__,
                        },
                    )
                    continue
                self._log_phase(
                    phase,
                    started,
                    "transport_error",
                    attempt=attempt,
                    repair_attempted=attempt > 1,
                    error_class=type(exc).__name__,
                )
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
            except ModelClientError as exc:
                outcome = (
                    "config_error"
                    if isinstance(exc, ModelConfigurationError)
                    else "transport_error"
                )
                self._log_phase(
                    phase,
                    started,
                    outcome,
                    attempt=attempt,
                    repair_attempted=attempt > 1,
                    error_class=type(exc).__name__,
                )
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
        started = monotonic()
        response = self._call_model(prompt, phase=phase, log_timing=False)
        error_message = ""
        try:
            parsed = parser(response)
        except ValueError as exc:
            error_message = str(exc)
            self._log_phase(
                phase,
                started,
                "parse_error",
                attempt=1,
                repair_attempted=True,
                error_class=type(exc).__name__,
            )
            self.logger.warning(
                "Model response failed validation",
                extra={
                    "request_id": request_id.get(),
                    "phase": phase,
                    "attempt": 1,
                    "error_class": type(exc).__name__,
                },
            )
        else:
            self._log_phase(phase, started, "ok", attempt=1)
            return parsed

        repair_started = monotonic()
        repaired = self._call_model(
            build_repair_prompt(response, schema, error=error_message),
            phase="repair",
            attempt=2,
            log_timing=False,
        )
        try:
            parsed = parser(repaired)
        except ValueError as exc:
            self._log_phase(
                "repair",
                repair_started,
                "parse_error",
                attempt=2,
                repair_attempted=True,
                error_class=type(exc).__name__,
            )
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
        self._log_phase(
            "repair", repair_started, "repaired", attempt=2, repair_attempted=True
        )
        return parsed

    def _guarded_prompt(
        self, prompt: str, boundaries: ContentBoundaries | None = None
    ) -> str:
        active = boundaries or ContentBoundaries()
        rules = boundary_instructions(
            active.tone, active.opt_outs, active.custom
        )
        if rules:
            prompt = f"{rules}\n\n{prompt}"
        return guard_prompt(prompt)

    def _boundary_rejection(
        self, text: str, boundaries: ContentBoundaries | None, *, phase: str
    ) -> str | None:
        active = boundaries or ContentBoundaries()
        category = boundary_violation(
            text, tone=active.tone, opt_outs=active.opt_outs
        )
        if category is None:
            return None
        self.logger.warning(
            "Rejected boundary-violating model output",
            extra={
                "phase": phase,
                "output_class": "boundary_violation",
                "boundary": category,
            },
        )
        return category

    def _safe_text(self, text: str, *, phase: str, fallback: str) -> str:
        if not is_meta_instruction(text):
            return text
        self.logger.warning(
            "Rejected unsafe model output",
            extra={"phase": phase, "output_class": "meta_instruction"},
        )
        return fallback

    def _safe_text_with_boundaries(
        self,
        text: str,
        *,
        phase: str,
        fallback: str,
        boundaries: ContentBoundaries | None,
    ) -> str:
        safe = self._safe_text(text, phase=phase, fallback=fallback)
        if safe != fallback and self._boundary_rejection(
            safe, boundaries, phase=phase
        ):
            return fallback
        return safe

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

    def _scene_cue_text(self, scene_cue: tuple[str, str] | None) -> str:
        if not scene_cue:
            return ""
        trouble, shape = scene_cue
        return (
            f"\n{ENCOUNTER_SCENE_CUE_RULES}"
            f"\nKind of trouble: {trouble}."
            f"\nOpening shape: {shape}."
        )

    def _event_parser(self, *, history=None, items=None, scene_cue=None):
        """Parse strictly first, then accept quality leftovers after one repair."""
        attempts = 0

        def parse(text: str):
            nonlocal attempts
            attempts += 1
            return self._parse_event_payload(
                text,
                history=history,
                items=items,
                scene_cue=scene_cue,
                skip_quality_checks=attempts > 1,
            )

        return parse

    def _parse_event_payload(
        self,
        text: str,
        *,
        history=None,
        items=None,
        scene_cue=None,
        skip_quality_checks: bool = False,
    ):
        payload = parse_event(text)
        riddle_problem = _riddle_layout_problem(payload)
        cue_problem = None
        if skip_quality_checks:
            problem = riddle_problem
        else:
            cue_problem = _scene_cue_problem(payload, scene_cue)
            problem = (
                cue_problem
                or riddle_problem
                or _event_validation_problem(payload, history, items)
            )
        if problem:
            if (
                not cue_problem
                and scene_cue
                and scene_cue[0] == RIDDLE_TROUBLE_CUE
            ):
                problem += (
                    "; this floor needs a fresh riddle with the question in double "
                    "quotes ending with a question mark and an answer"
                )
            raise ValueError(f"Invalid encounter: {problem}")
        if skip_quality_checks and _CLASSIC_RIDDLE_RE.search(
            payload.description or ""
        ):
            # A small model can repeat the classic riddle through the repair
            # call; use a fresh fallback rather than showing the stock riddle.
            used_answers = {
                (event.riddle_answer or "").strip().casefold()
                for event in history or []
            }
            choices = [
                (description, answer)
                for description, answer in _FALLBACK_RIDDLES
                if answer.casefold() not in used_answers
            ] or list(_FALLBACK_RIDDLES)
            description, answer = choices[0]
            return ParsedEvent(
                description=description,
                event_type="text",
                options=[],
                difficulty=payload.difficulty,
                stat=payload.stat,
                rarity=payload.rarity,
                riddle_answer=answer,
            )
        return payload

    def _history_variety_text(self, history: list[Event] | None) -> str:
        """List openings, riddles, and answers already used in this run."""
        if not history:
            return ""
        openings: list[str] = []
        answers: list[str] = []
        quotes: list[str] = []
        places: list[str] = []
        place_types: list[str] = []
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
                for name, kind in _place_mentions(description):
                    if name not in places:
                        places.append(name)
                    if kind.casefold() not in place_types:
                        place_types.append(kind.casefold())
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
        if places:
            lines.append(
                "Used place names (never reuse): "
                + ", ".join(untrusted_block("place", place) for place in places[-8:])
            )
        if place_types:
            lines.append(
                "Used place types (vary the kind of room): "
                + ", ".join(untrusted_block("place_type", kind) for kind in place_types[-8:])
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
        scene_cue: tuple[str, str] | None = None,
        boundaries: ContentBoundaries | None = None,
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
        :param scene_cue: The service's trouble cue and opening shape for this floor.
        :return: An Event object with the generated event description.
        """
        event_rarity = parse_rarity(rarity) or "common"
        tone = f"\nTone: {FUNNY_MODE}" if scenario.funny_mode else ""
        prompt = self._guarded_prompt(
            EVENT_GENERATION_JSON
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nFloor: {floor} of {max_floors}"
            + f"\nCoins: {coins}"
            + tone
            + f"\nEncounter rarity: {event_rarity} — "
            + EVENT_RARITY_GUIDANCE[event_rarity]
            + self._scene_cue_text(scene_cue)
            + self._event_inventory_text(items)
            + self._event_history_text(history)
            + self._used_encounter_text(history)
            + self._history_variety_text(history)
            + _RECENT_CONTENT.block(),
            boundaries,
        )
        payload = self._generate_parsed(
            prompt,
            phase="event",
            parser=self._event_parser(
                history=history, items=items, scene_cue=scene_cue
            ),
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
        if self._boundary_rejection(payload.description, boundaries, phase="event"):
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
                self._safe_text_with_boundaries(
                    option,
                    phase="event options",
                    fallback=SAFE_OPTION_FALLBACK,
                    boundaries=boundaries,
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
        if event.reward is not None and not _reward_offer_allowed(
            floor, event.event_description or ""
        ):
            event.reward = None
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
        _RECENT_CONTENT.record(event.event_description or "", event.riddle_answer)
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
        boundaries: ContentBoundaries | None = None,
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
        prompt = self._guarded_prompt(
            ACTION_ASSESSMENT
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + f"\nEncounter: {untrusted_block('encounter', event.event_description)}"
            + f"\nEncounter type: {event.event_type}"
            + stat_note
            + riddle_note
            + self._inventory_text(items)
            + self._event_history_text(history)
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}",
            boundaries,
        )
        started = monotonic()
        response = self._call_model(
            prompt, phase="action assessment", log_timing=False
        )
        try:
            parsed = parse_action_assessment(response)
        except ValueError as exc:
            self._log_phase(
                "action assessment",
                started,
                "parse_error",
                error_class=type(exc).__name__,
            )
            self.logger.warning(
                "Assessment failed validation; rolling neutral",
                extra={
                    "request_id": request_id.get(),
                    "phase": "action assessment",
                    "error_class": type(exc).__name__,
                },
            )
            return ParsedAssessment(stat=None, improvisation=0)
        if parsed.note and self._boundary_rejection(
            parsed.note, boundaries, phase="action assessment"
        ):
            parsed = ParsedAssessment(
                stat=parsed.stat,
                improvisation=parsed.improvisation,
                solves_riddle=parsed.solves_riddle,
            )
        self._log_phase("action assessment", started, "ok")
        return parsed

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
        boundaries: ContentBoundaries | None = None,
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
        prompt = self._guarded_prompt(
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
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}",
            boundaries,
        )

        def parse_for_roll(text: str):
            parsed = parse_resolution_detail(text)
            if roll is not None and parsed.success != roll.success:
                raise ValueError("Resolution success must match the supplied roll")
            if roll is None and parsed.success is not True:
                raise ValueError("Resolution for a solved riddle must report success")
            success = automatic_success or (roll is not None and roll.success)
            if success and _SUCCESS_CONTRADICTION_RE.search(parsed.outcome):
                raise ValueError(
                    "A successful outcome must not describe the action failing or "
                    "the way staying closed"
                )
            loot_problem = _unearned_loot_problem(parsed.outcome, event, success)
            if loot_problem:
                raise ValueError(loot_problem)
            if _DAMAGE_NUMBER_RE.search(parsed.outcome):
                raise ValueError("Do not write a damage number in the outcome")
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
        event.event_outcome = self._safe_text_with_boundaries(
            parsed.outcome,
            phase="action resolution",
            fallback=SAFE_OUTCOME_FALLBACK,
            boundaries=boundaries,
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
        boundaries: ContentBoundaries | None = None,
    ) -> str:
        prompt = self._guarded_prompt(
            EPILOGUE_GENERATION
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nHero: {untrusted_block('hero', character.character_description)}"
            + self._epilogue_inventory_text(items)
            + f"\nCoins: {coins}"
            + self._epilogue_history_text(history),
            boundaries,
        )
        response = self._call_model(prompt, phase="epilogue")
        return self._safe_text_with_boundaries(
            response.strip(),
            phase="epilogue",
            fallback=SAFE_NARRATIVE_FALLBACK,
            boundaries=boundaries,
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
        boundaries: ContentBoundaries | None = None,
    ) -> Event:
        """
        Concludes an event based on the scenario, character, and event success.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param event: The event that occurred.
        :param event_success: Boolean indicating if the event was successful.
        :return: An Event object with the outcome description.
        """
        prompt = self._guarded_prompt(
            DETERMINE_EVENT_OUTCOME
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nCharacter: {untrusted_block('hero', character.character_description)}"
            + f"\nEvent: {untrusted_block('event', event.event_description)}"
            + f"\nEvent Success: {event_success}",
            boundaries,
        )
        response = self._call_model(prompt, phase="event outcome")
        event.event_outcome = self._safe_text_with_boundaries(
            response.strip(),
            phase="event outcome",
            fallback=SAFE_OUTCOME_FALLBACK,
            boundaries=boundaries,
        )
        return event

    def determine_event_outcome(
        self,
        scenario: Scenario,
        event: Event,
        character: Character,
        player_prompt: str,
        boundaries: ContentBoundaries | None = None,
    ) -> bool:
        """
        Determines the outcome of an event based on scenario, character, and player input.
        :param scenario: The current scenario of the game.
        :param character: The character involved in the event.
        :param player_prompt: The player's input or action.
        :return: True if successful, False otherwise.
        """
        prompt = self._guarded_prompt(
            DETERMINE_EVENT_SUCCESS
            + f"\nScenario: {untrusted_block('scenario', scenario.scenario_description)}"
            + f"\nCharacter: {untrusted_block('hero', character.character_description)}"
            + f"\nEvent: {untrusted_block('event', event.event_description)}"
            + f"\nPlayer Action: {untrusted_block('player_action', player_prompt)}",
            boundaries,
        )
        response = self._call_model(prompt, phase="event success").strip().lower()
        if response not in ["true", "false"]:
            self.logger.warning(
                "Unexpected model verdict",
                extra={"phase": "event success", "output_class": "invalid_verdict"},
            )
            return False
        return response == "true"
