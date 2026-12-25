import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from api.dependencies import get_game_service
from api.main import app
from db.repository import InMemoryRepository
from db.snapshot import game_from_dict, game_to_dict
from game.images import (
    ExactImageMatcher,
    HashEmbedder,
    ImageAsset,
    ImageEmbeddings,
    ImageLibrary,
    ImageLibraryError,
    ImageMatcher,
    StaticEmbedder,
    build_image_matcher,
    description_key,
    embed_library,
    issue_request_body,
    library_checksum,
    prefilled_issue_url,
    save_library,
    sha256_file,
)
from game.service import GameService

BRIDGE = "A rusted bridge groans above a bottomless chasm."


def _asset(tmp_path: Path, **overrides) -> ImageAsset:
    values = {
        "id": "bridge",
        "name": "Rusted bridge",
        "description": BRIDGE,
        "kind": "encounter",
        "license": "CC0-1.0",
        "author": "inkdeep",
        "alt": "A rusted bridge over a dark chasm.",
    }
    values.update(overrides)
    asset_id = values["id"]
    relative = f"scenes/{asset_id}.webp"
    target = tmp_path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(f"image-{asset_id}".encode())
    values.setdefault("file", relative)
    values.setdefault("checksum", sha256_file(target))
    values.setdefault("tags", ())
    return ImageAsset(**values)


def _library(*assets: ImageAsset) -> ImageLibrary:
    return ImageLibrary(
        entries=tuple(assets),
        version="test",
        checksum=library_checksum(assets),
    )


def _matcher(
    library: ImageLibrary,
    embedder,
    **kwargs,
) -> ImageMatcher:
    return ImageMatcher(
        library,
        embed_library(library, embedder),
        embedder,
        **kwargs,
    )


def test_empty_library_is_valid_and_disables_the_feature(tmp_path: Path) -> None:
    path = tmp_path / "library.json"
    save_library(path, [], version="empty")
    assert ImageLibrary.load(path).entries == ()
    assert build_image_matcher(enabled=True, library_path=path) is None


def test_build_image_matcher_falls_back_to_exact_descriptions(tmp_path: Path) -> None:
    asset = _asset(tmp_path, mode="fantasy")
    path = tmp_path / "library.json"
    save_library(path, [asset], version="v1")

    matcher = build_image_matcher(
        enabled=True,
        library_path=path,
        embeddings_path=tmp_path / "missing-embeddings.json",
    )

    assert isinstance(matcher, ExactImageMatcher)
    # Whitespace and case are normalized, so a curated line still matches.
    result = matcher.match("  a RUSTED   bridge groans above a bottomless chasm. ")
    assert result.asset == asset and result.reason == "exact_match"
    # The tone filter still applies without an embedder.
    crossed = matcher.match(BRIDGE, mode="fun")
    assert not crossed.matched and crossed.reason == "no_mode_candidates"
    # Paraphrases and unknown lines miss instead of guessing, and a static
    # miss cannot offer an embedding-derived request URL.
    miss = matcher.match("A different bridge groans.")
    assert not miss.matched and miss.reason == "no_exact_match"
    assert miss.request_url is None


def test_committed_library_and_embeddings_stay_in_sync() -> None:
    library = ImageLibrary.load()
    embeddings = ImageEmbeddings.load(
        expected_library_checksum=library.checksum,
    )
    assert {entry.id for entry in library.entries} == set(embeddings.vectors)
    assert all(
        len(vector) == embeddings.dimensions for vector in embeddings.vectors.values()
    )


def test_committed_embeddings_match_the_locked_fastembed_version() -> None:
    # A dependency bump changes the recorded embedder version, which makes the
    # runtime reject the index and silently fall back to exact matching.
    lock_path = Path(__file__).resolve().parents[1] / "uv.lock"
    lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    locked_version = next(
        package["version"]
        for package in lock["package"]
        if package["name"] == "fastembed"
    )
    embeddings = ImageEmbeddings.load()
    assert embeddings.model_version == locked_version


def test_library_round_trip_and_file_verification(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    path = tmp_path / "library.json"
    saved = save_library(path, [asset], version="v1")
    assert saved.entries == (asset,)
    assert saved.checksum == library_checksum([asset])
    # The offline script verifies the bytes; the API only checks the schema.
    saved.verify_files(tmp_path)
    (tmp_path / asset.file).write_bytes(b"tampered")
    with pytest.raises(ImageLibraryError, match="checksum changed"):
        ImageLibrary.load(path, images_root=tmp_path)


def test_scene_is_optional_and_falls_back_to_the_match_text(tmp_path: Path) -> None:
    with_scene = _asset(tmp_path, id="bridge-scene", scene="An empty stone bridge.")
    without_scene = _asset(tmp_path, id="bridge-old")

    assert with_scene.scene_text == "An empty stone bridge."
    assert without_scene.scene is None
    assert without_scene.scene_text == without_scene.description
    assert "scene" in with_scene.to_dict()
    assert "scene" not in without_scene.to_dict()

    path = tmp_path / "library.json"
    save_library(path, [with_scene, without_scene], version="v1")
    reloaded = ImageLibrary.load(path)
    assert reloaded.find("bridge-scene").scene_text == "An empty stone bridge."
    assert reloaded.find("bridge-old").scene_text == BRIDGE


def test_embedding_still_uses_the_encounter_description(tmp_path: Path) -> None:
    asset = _asset(tmp_path, scene="An empty stone bridge above a dark chasm.")
    library = _library(asset)
    # Seeding only the description proves the scene text never reaches the
    # embedder; matching must keep its specific encounter prototype.
    embedder = StaticEmbedder({BRIDGE: [1.0, 0.0]})

    embeddings = embed_library(library, embedder)

    assert embedder.calls == [[BRIDGE]]
    assert embeddings.vectors == {"bridge": (1.0, 0.0)}


def test_mode_is_optional_serialized_and_validated(tmp_path: Path) -> None:
    tagged = _asset(tmp_path, id="office", mode="fun")
    plain = _asset(tmp_path, id="bridge-plain")
    assert tagged.to_dict()["mode"] == "fun"
    assert "mode" not in plain.to_dict()

    path = tmp_path / "library.json"
    save_library(path, [tagged], version="v1")
    assert ImageLibrary.load(path).find("office").mode == "fun"

    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["entries"][0]["mode"] = "gothic"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ImageLibraryError, match="mode must be one of"):
        ImageLibrary.load(path)


def test_matching_filters_on_the_game_mode(tmp_path: Path) -> None:
    office = _asset(
        tmp_path,
        id="office",
        name="Office corridor",
        description="A turnstile demands the complaint in triplicate.",
        scene="An empty office corridor.",
        mode="fun",
    )
    chapel = _asset(
        tmp_path,
        id="chapel",
        name="Flooded chapel",
        description="A flooded chapel breathes cold air.",
        scene="An empty flooded chapel.",
        mode="fantasy",
    )
    library = _library(office, chapel)
    embedder = StaticEmbedder(
        {office.description: [1.0, 0.0], chapel.description: [0.0, 1.0]}
    )
    matcher = _matcher(library, embedder)

    assert matcher.match(office.description, mode="fun").asset == office
    assert matcher.match(chapel.description, mode="fantasy").asset == chapel
    # The same query in the wrong tone is refused rather than mispainted.
    crossed = matcher.match(chapel.description, mode="fun")
    assert not crossed.matched and crossed.reason == "below_threshold"
    # Omitting the mode keeps old callers on the whole library.
    assert matcher.match(chapel.description).asset == chapel


def test_matching_reports_an_empty_mode(tmp_path: Path) -> None:
    chapel = _asset(tmp_path, id="chapel", mode="fantasy")
    matcher = _matcher(_library(chapel), StaticEmbedder({BRIDGE: [1.0, 0.0]}))

    result = matcher.match(BRIDGE, mode="fun")

    assert not result.matched
    assert result.reason == "no_mode_candidates"


def test_library_rejects_duplicate_ids(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    path = tmp_path / "library.json"
    save_library(path, [asset], version="v1")
    payload = json.loads(path.read_text())
    payload["entries"].append(payload["entries"][0])
    path.write_text(json.dumps(payload))
    with pytest.raises(ImageLibraryError, match="duplicate image id"):
        ImageLibrary.load(path)


def test_embeddings_must_match_the_library(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)
    embeddings = embed_library(library, StaticEmbedder({BRIDGE: [1.0, 0.0]}))
    with pytest.raises(ImageLibraryError, match="do not match the library"):
        ImageEmbeddings(
            model=embeddings.model,
            dimensions=embeddings.dimensions,
            model_version=None,
            library_checksum=embeddings.library_checksum,
            vectors={},
        ).validate_against(library)


def test_matcher_accepts_a_confident_match(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)
    embedder = StaticEmbedder({BRIDGE: [1.0, 0.0, 0.0]})
    result = _matcher(library, embedder).match(BRIDGE)
    assert result.matched
    assert result.asset is not None and result.asset.id == "bridge"
    assert result.reason == "matched"
    assert result.request_url is None


def test_matcher_rejects_an_ambiguous_pair(tmp_path: Path) -> None:
    first = _asset(tmp_path, id="bridge-a")
    second = _asset(tmp_path, id="bridge-b", name="Other bridge")
    library = _library(first, second)
    embedder = StaticEmbedder(
        {BRIDGE: [1.0, 0.0], first.description: [1.0, 0.0], second.description: [1.0, 0.0]}
    )
    result = _matcher(library, embedder).match(BRIDGE)
    assert not result.matched
    assert result.reason == "ambiguous"
    # Ascending id is the deterministic tie-break before the margin check.
    assert result.score == pytest.approx(1.0)


def test_matcher_rejects_a_low_score_and_logs_a_private_miss(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)
    embedder = StaticEmbedder(
        {
            BRIDGE: [1.0, 0.0],
            "A quiet library of unreadable books": [0.0, 1.0],
        }
    )
    miss_log = tmp_path / "misses.jsonl"
    matcher = _matcher(library, embedder, miss_log_path=miss_log)

    result = matcher.match("A quiet library of unreadable books")
    assert not result.matched
    assert result.reason == "below_threshold"
    assert result.nearest_id == "bridge"
    assert result.request_url is not None
    assert result.request_url.startswith(
        "https://github.com/inkdeep-dev/assets/issues/new?"
    )
    assert "inkdeep-asset-request%3A" in result.request_url

    record = json.loads(miss_log.read_text().splitlines()[0])
    assert record["description"] == "A quiet library of unreadable books"
    assert record["nearest_id"] == "bridge"
    assert record["kind"] == "encounter"
    # Nothing that identifies the player or the game may be logged.
    assert not {"hero", "hero_name", "game_id", "player_input"} & set(record)


def test_matcher_cache_avoids_reembedding(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)
    embedder = StaticEmbedder({BRIDGE: [1.0, 0.0]})
    matcher = _matcher(library, embedder)
    calls_before = len(embedder.calls)
    matcher.match(BRIDGE)
    matcher.match(BRIDGE)
    assert len(embedder.calls) == calls_before + 1


def test_hash_embedder_is_deterministic() -> None:
    embedder = HashEmbedder(dimensions=32)
    assert embedder.embed(["a rusted bridge"]) == embedder.embed(["a rusted bridge"])


def test_matcher_falls_back_when_the_embedder_raises(tmp_path: Path) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)

    class BrokenEmbedder:
        name = "broken"
        dimensions = 2

        def embed(self, texts):
            raise RuntimeError("no model")

    embeddings = ImageEmbeddings(
        model="broken",
        dimensions=2,
        model_version=None,
        library_checksum=library.checksum,
        vectors={"bridge": (1.0, 0.0)},
    )
    matcher = ImageMatcher(library, embeddings, BrokenEmbedder())
    result = matcher.match(BRIDGE)
    assert not result.matched
    assert result.reason == "embedder_error"


def test_prefilled_issue_url_carries_no_player_text() -> None:
    key = description_key("A rusted bridge")
    url = prefilled_issue_url(
        {
            "description": "A rusted bridge",
            "description_hash": key,
            "mode": "fun",
            "kind": "encounter",
            "best_score": 0.42,
            "nearest_id": "bridge",
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        }
    )
    assert url.startswith("https://github.com/inkdeep-dev/assets/issues/new?")
    assert f"inkdeep-asset-request%3A{key}" in url
    assert "A+rusted+bridge" in url
    assert "mode%3A+fun" in url
    assert "labels=asset" in url


def test_issue_request_falls_back_to_a_computed_key() -> None:
    body = issue_request_body({"description": "A rusted bridge"})
    assert f"inkdeep-asset-request:{description_key('A rusted bridge')}" in body


def test_service_attaches_a_matched_scene_and_survives_a_round_trip(
    tmp_path: Path,
) -> None:
    asset = _asset(tmp_path)
    library = _library(asset)
    embedder = StaticEmbedder({BRIDGE: [1.0, 0.0]})
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
        image_matcher=_matcher(library, embedder),
    )
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )

    snapshot = service.snapshot(game)
    assert snapshot["encounterImageId"] == "bridge"
    assert snapshot["encounterImageUrl"] == "/images/scenes/bridge.webp"
    assert snapshot["encounterImageAlt"] == "A rusted bridge over a dark chasm."

    restored = game_from_dict(game_to_dict(game))
    restored_snapshot = service.snapshot(restored)
    assert restored_snapshot["encounterImageId"] == "bridge"
    assert restored_snapshot["encounterImageUrl"] == "/images/scenes/bridge.webp"


def test_service_offers_a_request_url_when_no_scene_matches(tmp_path: Path) -> None:
    asset = _asset(tmp_path, description="A quiet library of unreadable books")
    library = _library(asset)
    embedder = StaticEmbedder(
        {
            "A quiet library of unreadable books": [1.0, 0.0],
            BRIDGE: [0.0, 1.0],
        }
    )
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
        image_matcher=_matcher(library, embedder),
    )
    game = service.create_game("fantasy", "Mira")
    service.select_character(
        game.game_id, 0, service.snapshot(game)["characterOptionSetId"]
    )

    snapshot = service.snapshot(game)
    assert snapshot["encounterImageUrl"] is None
    request_url = snapshot["encounterImageRequestUrl"]
    assert request_url.startswith(
        "https://github.com/inkdeep-dev/assets/issues/new?"
    )
    assert "inkdeep-asset-request%3A" in request_url
    assert "no+player+text" in request_url

    restored_snapshot = service.snapshot(game_from_dict(game_to_dict(game)))
    assert restored_snapshot["encounterImageRequestUrl"] == request_url


def test_api_response_exposes_nullable_camel_case_image_fields() -> None:
    service = GameService(
        repository=InMemoryRepository(),
        dungeon_master=DungeonMaster(FakeModel()),
        max_floors=2,
        max_rerolls=1,
        rng_seed=160,
    )
    app.dependency_overrides[get_game_service] = lambda: service
    try:
        with TestClient(app) as client:
            body = client.post(
                "/api/games", json={"mode": "fun", "heroName": "Bo"}
            ).json()
            assert body["encounterImageId"] is None
            assert body["encounterImageAlt"] is None
            assert body["encounterImageUrl"] is None
            assert body["encounterImageRequestUrl"] is None
    finally:
        app.dependency_overrides.clear()
