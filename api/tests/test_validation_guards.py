import json

from agent.clients import ModelClient
from agent.dungeon_master import DungeonMaster
from game.core import Character, Event, Item, Scenario
from game.randomness import RollResult


class ScriptedModel(ModelClient):
    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[str] = []

    def get_response(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.responses.pop(0)


def _actors():
    return (
        Scenario(scenario_description="A stone hall."),
        Character(character_name="Mira", character_description="A scout."),
    )


def _event_payload(**overrides):
    payload = {
        "description": "A quiet corridor opens ahead.",
        "type": "text",
        "options": [],
        "optionStats": [],
        "difficulty": 10,
        "stat": None,
        "reward": None,
        "answer": None,
    }
    payload.update(overrides)
    return json.dumps(payload)


def _roll(success: bool = True) -> RollResult:
    return RollResult(
        die=18 if success else 2,
        modifier=0,
        total=18 if success else 2,
        dc=10,
        success=success,
        critical=False,
    )


def _resolve(model: ModelClient, *, reward: Item | None = None) -> Event:
    scenario, character = _actors()
    event = Event()
    event.event_description = "A locked door blocks the way."
    event.event_type = "text"
    event.reward = reward
    DungeonMaster(model).resolve_action(
        scenario,
        character,
        event,
        "Try the door",
        _roll(),
    )
    return event


def test_event_semicolon_is_normalized_without_a_repair_call() -> None:
    scenario, character = _actors()
    payload = _event_payload(description="A hall; a door groans.")
    model = ScriptedModel(payload)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.event_description == "A hall. A door groans."
    assert len(model.calls) == 1


def test_quoted_semicolon_is_preserved_without_a_repair_call() -> None:
    scenario, character = _actors()
    quoted = 'The plaque reads: "One; two; three." The hall is quiet.'
    model = ScriptedModel(_event_payload(description=quoted))
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.event_description == quoted
    assert len(model.calls) == 1


def test_long_description_is_split_without_a_repair_call() -> None:
    scenario, character = _actors()
    description = (
        "The vaulted hallway is lined with slick black stone and the air smells "
        "of sour mold and you hear the frantic chitter of a massive centipede "
        "crawling over a broken copper lantern toward the only door."
    )
    model = ScriptedModel(_event_payload(description=description))
    event = DungeonMaster(model).create_event(scenario, character)

    assert len(model.calls) == 1
    assert event.event_description is not None
    assert len(event.event_description.split(". ")) >= 2
    for sentence in event.event_description.split(". "):
        assert len(sentence.split()) <= 30


def test_event_repeated_opening_is_repaired() -> None:
    scenario, character = _actors()
    history = []
    previous = Event()
    previous.event_description = "You step into a cold stone hall."
    history.append(previous)
    bad = _event_payload(description="You step into a warm stone room.")
    good = _event_payload(description="A warm stone room waits beyond the arch.")
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character, history=history)

    assert event.event_description == "A warm stone room waits beyond the arch."
    assert "opening repeats" in model.calls[1]


def test_event_repeated_opening_frame_is_repaired() -> None:
    scenario, character = _actors()
    history = []
    previous = Event()
    previous.event_description = "You step into the cold stone hall."
    history.append(previous)
    bad = _event_payload(description="You step into a warm stone room.")
    good = _event_payload(description="A warm stone room waits beyond the arch.")
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character, history=history)

    assert event.event_description == "A warm stone room waits beyond the arch."
    assert "opening repeats" in model.calls[1]


def test_event_classic_riddle_is_repaired() -> None:
    scenario, character = _actors()
    bad = _event_payload(
        description='A plaque asks: "I have cities, but no houses. What am I?"',
        answer="map",
    )
    good = _event_payload(
        description='A plaque asks: "I show roads and rivers on paper. What am I?"',
        answer="map",
    )
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.riddle_answer == "map"
    assert "classic" in model.calls[1]


def test_persistent_quality_problem_is_accepted_after_repair() -> None:
    scenario, character = _actors()
    bad = _event_payload(
        description='A plaque asks: "I have cities, but no houses. What am I?"',
        answer="map",
    )
    model = ScriptedModel(bad, bad)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.riddle_answer in {"fire", "footsteps"}
    assert "cities" not in (event.event_description or "").casefold()
    assert len(model.calls) == 2


def test_event_ungrounded_reward_is_repaired() -> None:
    scenario, character = _actors()
    bad = _event_payload(reward={"name": "Golden Crown", "kind": "treasure"})
    good = _event_payload(
        description="A quiet corridor opens ahead, and a golden crown rests on a step.",
        reward={"name": "Golden Crown", "kind": "treasure"},
    )
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.reward is not None
    assert event.reward.name == "Golden Crown"
    assert "reward.name" in model.calls[1]


def test_event_option_for_unowned_weapon_is_repaired() -> None:
    scenario, character = _actors()
    bad = _event_payload(
        description="A goblin snarls in the corridor.",
        type="combat",
        options=["Swing axe at goblin", "Dodge", "Call for help"],
    )
    good = _event_payload(
        description="A goblin snarls in the corridor.",
        type="combat",
        options=["Punch the goblin", "Dodge", "Call for help"],
    )
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.options[0] == "Punch the goblin"
    assert "option references axe" in model.calls[1]


def test_event_option_for_unowned_crossbow_is_repaired() -> None:
    scenario, character = _actors()
    bad = _event_payload(
        description="A goblin snarls in the corridor.",
        type="combat",
        options=["Shoot the crossbow", "Dodge", "Call for help"],
    )
    good = _event_payload(
        description="A goblin snarls in the corridor.",
        type="combat",
        options=["Punch the goblin", "Dodge", "Call for help"],
    )
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character)

    assert event.options[0] == "Punch the goblin"
    assert "option references crossbow" in model.calls[1]


def test_place_name_and_type_repetition_are_repaired() -> None:
    scenario, character = _actors()
    previous = Event()
    previous.event_description = "Inside the Echoing Grotto, water drips from the roof."
    history = [previous]
    bad = _event_payload(
        description="Inside the Silent Grotto, a bell rings once.",
    )
    good = _event_payload(
        description="Inside the Cobalt Library, a bell rings once.",
    )
    model = ScriptedModel(bad, good)
    event = DungeonMaster(model).create_event(scenario, character, history=history)

    assert event.event_description == "Inside the Cobalt Library, a bell rings once."
    assert "place type repeats" in model.calls[1]


def test_recent_riddles_and_places_are_carried_across_runs() -> None:
    scenario, character = _actors()
    first = _event_payload(
        description=(
            'Inside the Echoing Grotto, a tablet asks: "I show your face but keep '
            'no memory. What am I?"'
        ),
        answer="mirror",
    )
    second = _event_payload(description="A quiet amber corridor waits ahead.")
    first_model = ScriptedModel(first)
    second_model = ScriptedModel(second)

    DungeonMaster(first_model).create_event(scenario, character)
    DungeonMaster(second_model).create_event(scenario, character)

    prompt = second_model.calls[0]
    assert "Recent across runs:" in prompt
    assert "Echoing Grotto" in prompt
    assert "mirror" in prompt
    assert "I show your face" in prompt


def test_reward_offer_is_capped_after_floor_one() -> None:
    from game.randomness import derive_seed

    scenario, character = _actors()
    payload = json.dumps(
        {
            "description": "A quiet corridor opens ahead, and a golden crown rests on a step.",
            "type": "text",
            "options": [],
            "optionStats": [],
            "reward": {"name": "Golden Crown", "kind": "treasure"},
        }
    )
    kept = None
    dropped = None
    for index in range(40):
        description = f"Floor {index} corridor, and a golden crown rests on a step."
        data = json.loads(payload)
        data["description"] = description
        if derive_seed(2, "reward-offer", description) % 4 == 0:
            kept = data
        else:
            dropped = data
        if kept is not None and dropped is not None:
            break
    assert kept is not None and dropped is not None
    kept_event = DungeonMaster(ScriptedModel(json.dumps(kept))).create_event(
        scenario, character, floor=2
    )
    assert kept_event.reward is not None
    dropped_event = DungeonMaster(ScriptedModel(json.dumps(dropped))).create_event(
        scenario, character, floor=2
    )
    assert dropped_event.reward is None


def test_resolution_success_cannot_describe_a_closed_way() -> None:
    model = ScriptedModel(
        json.dumps(
            {
                "success": True,
                "outcome": "Your answer is wrong. The door stays closed.",
            }
        ),
        json.dumps({"success": True, "outcome": "The door opens."}),
    )
    event = _resolve(model)

    assert event.event_outcome == "The door opens."
    assert len(model.calls) == 2
    assert "successful outcome" in model.calls[1]


def test_resolution_unearned_loot_is_repaired() -> None:
    model = ScriptedModel(
        json.dumps({"success": True, "outcome": "You take the coin from the floor."}),
        json.dumps({"success": True, "outcome": "The door opens."}),
    )
    event = _resolve(model)

    assert event.event_outcome == "The door opens."
    assert len(model.calls) == 2
    assert "no reward" in model.calls[1]


def test_resolution_coin_claim_is_repaired_even_with_an_item_reward() -> None:
    model = ScriptedModel(
        json.dumps(
            {
                "success": True,
                "outcome": "Inside you find a small sack of gold coins.",
            }
        ),
        json.dumps({"success": True, "outcome": "The door opens."}),
    )
    event = _resolve(model, reward=Item(name="Golden Crown"))

    assert event.event_outcome == "The door opens."
    assert len(model.calls) == 2
    assert "coins are not an encounter reward" in model.calls[1]


def test_resolution_damage_number_is_repaired() -> None:
    model = ScriptedModel(
        json.dumps({"success": True, "outcome": "The door opens. You take 1 damage."}),
        json.dumps({"success": True, "outcome": "The door opens."}),
    )
    event = _resolve(model)

    assert event.event_outcome == "The door opens."
    assert len(model.calls) == 2
    assert "damage number" in model.calls[1]


def test_resolution_semicolon_is_normalized_without_a_repair_call() -> None:
    model = ScriptedModel(
        json.dumps({"success": True, "outcome": "The door opens; light spills in."})
    )
    event = _resolve(model)

    assert event.event_outcome == "The door opens. Light spills in."
    assert len(model.calls) == 1
