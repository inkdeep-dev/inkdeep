import base64
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.dungeon_master import DungeonMaster
from agent.fake import FakeModel
from game.images import (
    HashEmbedder,
    ImageAsset,
    ImageEmbeddings,
    ImageLibrary,
    save_library,
    sha256_file,
)

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bootstrap_images.py"
_spec = importlib.util.spec_from_file_location("bootstrap_images", _SCRIPT)
assert _spec and _spec.loader
bootstrap_images = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = bootstrap_images
_spec.loader.exec_module(bootstrap_images)

MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _settings(**overrides) -> SimpleNamespace:
    values = {
        "google_api_key": None,
        "openai_api_key": None,
        "openai_base_url": "https://api.openai.com/v1",
        "cloudflare_account_id": None,
        "cloudflare_api_token": None,
        "cloudflare_image_model": MODEL,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _generator() -> bootstrap_images.CloudflareImageGenerator:
    return bootstrap_images.CloudflareImageGenerator("account-id", "token")


def test_cloudflare_generator_posts_prompt_and_decodes_image(monkeypatch):
    captured = {}

    def fake_post(url, payload, headers, *, timeout=180):
        captured.update(
            url=url, payload=payload, headers=headers, timeout=timeout
        )
        return {
            "success": True,
            "result": {"image": base64.b64encode(b"jpeg-bytes").decode("ascii")},
        }

    monkeypatch.setattr(bootstrap_images, "_post_json", fake_post)

    assert _generator().generate("a rusted bridge") == b"jpeg-bytes"
    assert captured["url"] == (
        "https://api.cloudflare.com/client/v4/accounts/account-id/ai/run/" + MODEL
    )
    assert captured["payload"] == {"prompt": "a rusted bridge", "steps": 4}
    assert captured["headers"]["Authorization"] == "Bearer token"


def test_cloudflare_generator_reports_api_errors(monkeypatch):
    monkeypatch.setattr(
        bootstrap_images,
        "_post_json",
        lambda *args, **kwargs: {
            "success": False,
            "errors": [{"code": 10000, "message": "daily neuron limit reached"}],
        },
    )

    with pytest.raises(RuntimeError, match="daily neuron limit reached"):
        _generator().generate("a rusted bridge")


def test_cloudflare_generator_rejects_missing_image(monkeypatch):
    monkeypatch.setattr(
        bootstrap_images,
        "_post_json",
        lambda *args, **kwargs: {"success": True, "result": {}},
    )

    with pytest.raises(RuntimeError, match="contained no data"):
        _generator().generate("a rusted bridge")


def test_build_generator_prefers_cloudflare_when_configured(monkeypatch):
    monkeypatch.setattr(
        bootstrap_images,
        "get_settings",
        lambda: _settings(
            cloudflare_account_id="account-id",
            cloudflare_api_token="token",
            google_api_key="google-key",
            openai_api_key="openai-key",
        ),
    )

    generator = bootstrap_images.build_generator(
        bootstrap_images.parse_args([])
    )

    assert isinstance(generator, bootstrap_images.CloudflareImageGenerator)
    assert generator.model == MODEL


def test_build_generator_requires_cloudflare_credentials(monkeypatch):
    monkeypatch.setattr(
        bootstrap_images,
        "get_settings",
        lambda: _settings(cloudflare_account_id="account-id"),
    )

    with pytest.raises(SystemExit, match="CLOUDFLARE_API_TOKEN"):
        bootstrap_images.build_generator(
            bootstrap_images.parse_args(["--provider", "cloudflare"])
        )


def test_parse_args_accepts_cloudflare_provider():
    args = bootstrap_images.parse_args(["--provider", "cloudflare"])

    assert args.provider == "cloudflare"


def test_style_prefix_demands_an_empty_place():
    prefix = bootstrap_images.STYLE_PREFIX

    assert "empty place" in prefix
    assert "No people" in prefix
    assert "no creatures" in prefix
    assert "no loose props" in prefix


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("A vending golem blocks the corridor.", True),
        ("A municipal permit golem blocks the stairwell.", True),
        ("A flooded stone stair descends into dark water.", False),
        ("A rusted bridge groans above a bottomless chasm.", False),
    ],
)
def test_looks_funny_guesses_the_tone_of_old_entries(description, expected):
    assert bootstrap_images.looks_funny(description) is expected


def test_look_mode_maps_the_sampled_tone():
    assert bootstrap_images.look_mode(False) == "fantasy"
    assert bootstrap_images.look_mode(True) == "fun"


def test_refresh_existing_repaints_in_place_and_keeps_the_match_text(
    tmp_path: Path, monkeypatch
):
    description = "A rusted bridge groans above a bottomless chasm."
    images_root = tmp_path / "images"
    relative = "scenes/bridge.webp"
    first_image = images_root / relative
    first_image.parent.mkdir(parents=True)
    first_image.write_bytes(b"old-image")

    asset = ImageAsset(
        id="bridge",
        file=relative,
        name="Rusted bridge",
        description=description,
        kind="encounter",
        license="CC0-1.0",
        author="inkdeep",
        checksum=sha256_file(first_image),
        tags=(),
        alt=description,
    )
    library_path = tmp_path / "library.json"
    embeddings_path = tmp_path / "embeddings.json"
    save_library(library_path, [asset], version="v1")
    library = ImageLibrary.load(library_path, images_root=images_root)

    def fake_webp(data: bytes, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    class Generator:
        license = "test"

        def __init__(self) -> None:
            self.prompts: list[str] = []

        def generate(self, prompt: str) -> bytes:
            self.prompts.append(prompt)
            return b"new-image"

    monkeypatch.setattr(bootstrap_images, "_to_webp", fake_webp)
    generator = Generator()
    args = bootstrap_images.parse_args(
        [
            "--library",
            str(library_path),
            "--embeddings",
            str(embeddings_path),
            "--images-root",
            str(images_root),
            "--refresh-existing",
        ]
    )
    stats = bootstrap_images.Stats()

    bootstrap_images.refresh_existing(
        args,
        dungeon_master=DungeonMaster(FakeModel()),
        generator=generator,
        embedder=HashEmbedder(dimensions=32),
        entries=list(library.entries),
        stats=stats,
    )

    refreshed = ImageLibrary.load(library_path, images_root=images_root).find("bridge")
    assert stats.refreshed == 1 and stats.failed == 0
    assert stats.tagged == 1
    assert refreshed is not None
    assert refreshed.id == asset.id
    assert refreshed.file == asset.file
    assert refreshed.description == description
    assert refreshed.scene == "An empty stone bridge spans a mist-filled chasm."
    assert refreshed.alt == refreshed.scene
    assert refreshed.name == refreshed.scene
    assert refreshed.mode == "fantasy"
    assert refreshed.checksum == sha256_file(first_image)
    assert first_image.read_bytes() == b"new-image"
    assert generator.prompts == [
        bootstrap_images.STYLE_PREFIX + refreshed.scene_text
    ]

    saved_library = ImageLibrary.load(library_path, images_root=images_root)
    embeddings = ImageEmbeddings.load(
        embeddings_path, expected_library_checksum=saved_library.checksum
    )
    assert set(embeddings.vectors) == {"bridge"}


def test_refresh_existing_skips_entries_that_already_have_a_scene(
    tmp_path: Path, monkeypatch
):
    image = tmp_path / "scenes" / "bridge.webp"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"old-image")
    asset = ImageAsset(
        id="bridge",
        file="scenes/bridge.webp",
        name="Rusted bridge",
        description="A rusted bridge groans above a bottomless chasm.",
        kind="encounter",
        license="CC0-1.0",
        author="inkdeep",
        checksum=sha256_file(image),
        tags=(),
        alt="An empty stone bridge.",
        scene="An empty stone bridge.",
    )
    library_path = tmp_path / "library.json"
    save_library(library_path, [asset], version="v1")

    class FailingMaster:
        def describe_scene(self, *_args, **_kwargs):
            raise AssertionError("an entry with a scene must not call the model")

    args = bootstrap_images.parse_args(
        [
            "--library",
            str(library_path),
            "--embeddings",
            str(tmp_path / "embeddings.json"),
            "--images-root",
            str(tmp_path),
            "--refresh-existing",
        ]
    )
    stats = bootstrap_images.Stats()

    bootstrap_images.refresh_existing(
        args,
        dungeon_master=FailingMaster(),
        generator=None,
        embedder=HashEmbedder(dimensions=8),
        entries=list(ImageLibrary.load(library_path).entries),
        stats=stats,
    )

    assert stats.skipped == 1 and stats.refreshed == 0
    assert image.read_bytes() == b"old-image"


def test_derive_scene_retries_a_transient_failure(monkeypatch):
    calls = []

    class FlakyMaster:
        def describe_scene(self, description, *, funny_mode=False):
            calls.append(funny_mode)
            if len(calls) < 3:
                from agent.clients import ModelProviderError

                raise ModelProviderError("OpenAI request failed with status 429")
            return "  An empty stone corridor.  "

    monkeypatch.setattr(bootstrap_images.time, "sleep", lambda _seconds: None)

    scene = bootstrap_images.derive_scene(
        FlakyMaster(), "A rusted bridge groans above a bottomless chasm."
    )

    assert scene == "An empty stone corridor."
    assert len(calls) == 3

