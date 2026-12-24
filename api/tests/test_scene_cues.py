"""The service rotates encounter cues from the run seed.

The cues are the part of variety the service owns: every trouble kind and
opening shape appears before any repeats, and the same game always asks for
the same cue on a floor.
"""

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from db.repository import InMemoryRepository
from game.core import Game
from game.randomness import OPENING_SHAPE_CUES, TROUBLE_CUES, scene_cues
from game.service import GameService


def test_scene_cues_cycle_every_trouble_and_shape_before_repeating() -> None:
    for seed in (1, 4242):
        troubles = [
            scene_cues(seed, floor)[0]
            for floor in range(1, len(TROUBLE_CUES) + 1)
        ]
        shapes = [
            scene_cues(seed, floor)[1]
            for floor in range(1, len(OPENING_SHAPE_CUES) + 1)
        ]
        assert sorted(troubles) == sorted(TROUBLE_CUES)
        assert sorted(shapes) == sorted(OPENING_SHAPE_CUES)


def test_scene_cues_repeat_after_the_cycle() -> None:
    assert scene_cues(7, 1) == scene_cues(7, len(TROUBLE_CUES) + 1)


def test_scene_cue_is_stable_for_a_seed_and_floor() -> None:
    assert scene_cues(99, 3) == scene_cues(99, 3)
    assert scene_cues(0, 0) == scene_cues(0, 1)


def test_scene_cue_order_varies_across_seeds() -> None:
    orders = {
        tuple(
            scene_cues(seed, floor)[0]
            for floor in range(1, len(TROUBLE_CUES) + 1)
        )
        for seed in range(20)
    }
    assert len(orders) > 1


def test_game_scene_cue_is_derived_from_seed_and_floor() -> None:
    game = Game(rng_seed=1234)

    assert game.event_scene_cue(2) == scene_cues(1234, 2)
    assert game.event_scene_cue(2) == game.event_scene_cue(2)


def test_service_passes_the_seeded_scene_cue_to_each_encounter() -> None:
    model = FakeModel()
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(model),
        max_floors=3,
        max_rerolls=1,
        rng_seed=777,
    )
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )
    trouble, shape = scene_cues(777, 1)
    assert f"Kind of trouble: {trouble}." in model.calls[0]
    assert f"Opening shape: {shape}." in model.calls[0]

    service.make_choice(game.game_id, "Cross carefully")
    service.next_floor(game.game_id)
    trouble, shape = scene_cues(777, 2)
    assert f"Kind of trouble: {trouble}." in model.calls[-1]
    assert f"Opening shape: {shape}." in model.calls[-1]
