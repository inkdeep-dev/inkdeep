"""Grow the scene library with generated backgrounds.

Each run asks the configured model for new encounters, rewrites each one into
the empty place where it happens, embeds those place descriptions, clusters
near-duplicates, and generates one 16:9 WebP per genuinely new place.  Matching
still uses the specific encounter line, so one generic backdrop can serve many
events without painting the wrong monster.  The committed library is the source
of truth, so a rerun resumes where the last one stopped.

Run this offline, never from a request path. It spends real model and image
credits unless ``--fake`` (sampling only) or ``--dry-run`` is used, or the
Cloudflare provider is selected, which fits in its free daily Neuron allowance
for libraries of this size.

Usage (from ``api/``):

    uv run --extra image-bootstrap python scripts/bootstrap_images.py --runs 40
    uv run --extra image-bootstrap python scripts/bootstrap_images.py --fake --dry-run
    uv run --extra image-bootstrap python scripts/bootstrap_images.py \
        --provider cloudflare --runs 40 --max-images 60

To migrate an older encounter-specific library, repaint every entry in place
(same ids, same match descriptions) from a freshly derived scene:

    uv run --extra image-bootstrap python scripts/bootstrap_images.py \
        --provider cloudflare --refresh-existing --max-images 40

Generated files land in ``web/public/images/scenes`` and their manifest entries
in ``game/data/image_library.json``; the embedding index is rebuilt after every
new image.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import random
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from agent.clients import ModelClientError  # noqa: E402
from agent.dungeon_master import DungeonMaster  # noqa: E402
from agent.factory import create_model_client  # noqa: E402
from agent.settings import (  # noqa: E402
    DEFAULT_CLOUDFLARE_IMAGE_MODEL,
    DEFAULT_IMAGE_EMBEDDING_DIMENSIONS,
    DEFAULT_IMAGE_EMBEDDING_MODEL,
    DEFAULT_IMAGE_EMBEDDINGS_PATH,
    DEFAULT_IMAGE_LIBRARY_PATH,
    get_settings,
)
from game.archetypes import ARCHETYPES  # noqa: E402
from game.images import (  # noqa: E402
    FastEmbedEmbedder,
    ImageAsset,
    ImageLibrary,
    cosine_similarity,
    embed_library,
    normalize_description,
    normalize_vector,
    save_library,
    sha256_file,
    write_embeddings,
)
from game.premise import build_scenario  # noqa: E402

logger = logging.getLogger("bootstrap_images")

REPO_ROOT = API_DIR.parent
DEFAULT_IMAGES_ROOT = REPO_ROOT / "web" / "public" / "images"
DEFAULT_SCENES_SUBDIR = "scenes"
STYLE_PREFIX = (
    "Atmospheric concept art of an empty place for a text adventure, painterly, "
    "muted palette, wide establishing shot. No people, no creatures, no loose "
    "props, no text, no UI. The place: "
)
DEFAULT_GEMINI_IMAGE_MODEL = "gemini-2.5-flash-image"
DEFAULT_OPENAI_IMAGE_MODEL = "gpt-image-1"
CLOUDFLARE_AI_BASE_URL = "https://api.cloudflare.com/client/v4"
DEFAULT_CLOUDFLARE_STEPS = 4
DEFAULT_CLUSTER_SCORE = 0.92
DEFAULT_COVERED_SCORE = 0.60
MAX_ALT_LENGTH = 160
MAX_NAME_LENGTH = 80
SCENE_ATTEMPTS = 3
SCENE_RETRY_DELAY = 20

# Old libraries were sampled from encounters without recording the tone.  The
# encounter text itself carries the mode strongly enough for a one-off repaint;
# new samples pass the real flag through.
FUNNY_MARKERS = frozenset(
    {
        "appointment",
        "breakroom",
        "bureaucratic",
        "clerk",
        "clipboard",
        "complaint",
        "filing cabinet",
        "form",
        "gargoyle",
        "kiosk",
        "lanyard",
        "lost & found",
        "lost-and-found",
        "manager",
        "municipal",
        "permit",
        "scheduled",
        "security vest",
        "staff-only",
        "turnstile",
        "union",
        "vending",
        "welcome mats",
        "workplace",
    }
)


@dataclass(frozen=True)
class Sample:
    """One encounter, its empty place, and the tone it was sampled in."""

    description: str
    scene: str
    funny: bool


@dataclass
class Cluster:
    scene: str
    description: str
    vector: list[float]
    mode: str = "fantasy"
    count: int = 1
    generated: bool = False


@dataclass
class Stats:
    sampled: int = 0
    covered: int = 0
    generated: int = 0
    refreshed: int = 0
    tagged: int = 0
    skipped: int = 0
    scene_failures: int = 0
    failed: int = 0
    skipped_runs: int = 0
    added_ids: list[str] = field(default_factory=list)


def look_mode(funny: bool) -> str:
    """Map the sampled tone flag to the manifest's mode value."""
    return "fun" if funny else "fantasy"


def looks_funny(description: str) -> bool:
    """Best-effort tone guess for entries that predate the ``scene`` field."""
    lowered = description.casefold()
    return any(marker in lowered for marker in FUNNY_MARKERS)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=40, help="Sampling runs.")
    parser.add_argument(
        "--samples-per-run",
        type=int,
        default=2,
        help="Encounter descriptions drawn per run.",
    )
    parser.add_argument(
        "--max-images", type=int, default=60, help="Hard cap for this run."
    )
    parser.add_argument(
        "--refresh-existing",
        action="store_true",
        help=(
            "Derive a scene for every existing encounter and repaint its image "
            "in place (same ids, same match descriptions). Never samples."
        ),
    )
    parser.add_argument(
        "--min-cluster",
        type=int,
        default=1,
        help="Times a scene must appear before it is worth generating.",
    )
    parser.add_argument(
        "--patience",
        type=int,
        default=3,
        help="Stop after this many consecutive runs that add nothing.",
    )
    parser.add_argument("--cluster-score", type=float, default=DEFAULT_CLUSTER_SCORE)
    parser.add_argument("--covered-score", type=float, default=DEFAULT_COVERED_SCORE)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--library", default=DEFAULT_IMAGE_LIBRARY_PATH)
    parser.add_argument("--embeddings", default=DEFAULT_IMAGE_EMBEDDINGS_PATH)
    parser.add_argument("--images-root", default=str(DEFAULT_IMAGES_ROOT))
    parser.add_argument("--model", default=DEFAULT_IMAGE_EMBEDDING_MODEL)
    parser.add_argument(
        "--dimensions", type=int, default=DEFAULT_IMAGE_EMBEDDING_DIMENSIONS
    )
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument(
        "--allow-embedding-download",
        action="store_true",
        help="Fetch the embedding model if it is not cached.",
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "cloudflare", "gemini", "openai"],
        default="auto",
    )
    parser.add_argument("--image-model", default=None)
    parser.add_argument(
        "--fake",
        action="store_true",
        help="Use the deterministic fake model for sampling (no LLM cost).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Sample and cluster but never call the image model or write files.",
    )
    return parser.parse_args(argv)


def slugify(text: str, *, max_length: int = 32) -> str:
    words = re.findall(r"[a-z0-9]+", text.casefold())
    slug = "-".join(words[:5])[:max_length].strip("-")
    return slug or "scene"


def make_asset_id(description: str, existing: set[str]) -> str:
    base = slugify(description)
    digest = hashlib.sha256(description.encode("utf-8")).hexdigest()[:8]
    candidate = f"{base}-{digest}"
    counter = 1
    while candidate in existing:
        counter += 1
        candidate = f"{base}-{digest}-{counter}"
    return candidate


def _to_webp(data: bytes, target: Path) -> None:
    """Center-crop to 16:9 and write a compact WebP."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise SystemExit(
            "Pillow is required for image writes; run "
            "`uv sync --extra image-bootstrap`."
        ) from exc

    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    ratio = 16 / 9
    if width / height > ratio:
        crop_width = int(height * ratio)
        left = (width - crop_width) // 2
        image = image.crop((left, 0, left + crop_width, height))
    else:
        crop_height = int(width / ratio)
        top = (height - crop_height) // 2
        image = image.crop((0, top, width, top + crop_height))
    image = image.resize((1280, 720), Image.LANCZOS)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, format="WEBP", quality=82, method=6)


class GeminiImageGenerator:
    def __init__(self, api_key: str, model: str) -> None:
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover - depends on the extra
            raise SystemExit(
                "google-genai is required for Gemini image generation; run "
                "`uv sync --extra image-bootstrap`."
            ) from exc
        self._genai = genai
        self._client = genai.Client(api_key=api_key)
        self.model = model

    def generate(self, prompt: str) -> bytes:
        from google.genai import types

        try:
            config = types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio="16:9"),
            )
        except (AttributeError, TypeError):  # Older google-genai builds.
            config = None
        response = self._client.models.generate_content(
            model=self.model,
            contents=[prompt],
            config=config,
        )
        parts = getattr(response, "parts", None)
        if not parts and response.candidates:
            candidate = response.candidates[0]
            parts = candidate.content.parts if candidate.content else None
        for part in parts or []:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                return bytes(inline.data)
        raise RuntimeError("Gemini returned no image data")


class OpenAIImageGenerator:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(self, prompt: str) -> bytes:
        import base64

        payload = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "size": "1536x1024",
                "n": 1,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/images/generations",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"image request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"image request failed: {exc.reason}") from exc
        data = body.get("data") or []
        if not data or not data[0].get("b64_json"):
            raise RuntimeError("image response contained no data")
        return base64.b64decode(data[0]["b64_json"])


def _post_json(
    url: str, payload: dict, headers: dict[str, str], *, timeout: int = 180
) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"image request failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"image request failed: {exc.reason}") from exc


def _cloudflare_error(body: dict) -> str:
    errors = body.get("errors") or body.get("messages") or []
    parts: list[str] = []
    for item in errors:
        if isinstance(item, dict):
            parts.append(str(item.get("message") or item))
        else:
            parts.append(str(item))
    return "; ".join(parts)[:300] or "unknown error"


class CloudflareImageGenerator:
    """Cloudflare Workers AI image generation (free daily Neuron allowance).

    The REST API returns a base64 JPEG in ``result.image``. ``flux-1-schnell``
    renders a square image, which ``_to_webp`` center-crops to 16:9.
    """

    license = "generated (flux-1-schnell)"

    def __init__(
        self,
        account_id: str,
        api_token: str,
        model: str = DEFAULT_CLOUDFLARE_IMAGE_MODEL,
        *,
        base_url: str = CLOUDFLARE_AI_BASE_URL,
        steps: int = DEFAULT_CLOUDFLARE_STEPS,
    ) -> None:
        self.account_id = account_id
        self.api_token = api_token
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.steps = steps

    def generate(self, prompt: str) -> bytes:
        import base64

        url = f"{self.base_url}/accounts/{self.account_id}/ai/run/{self.model}"
        body = _post_json(
            url,
            # The model caps prompts at 2048 characters.
            {"prompt": prompt[:2048], "steps": self.steps},
            {"Authorization": f"Bearer {self.api_token}"},
        )
        if body.get("success") is False:
            raise RuntimeError(
                f"Cloudflare image request failed: {_cloudflare_error(body)}"
            )
        image = (body.get("result") or {}).get("image")
        if not image:
            raise RuntimeError("Cloudflare image response contained no data")
        return base64.b64decode(image)


def build_generator(args: argparse.Namespace):
    settings = get_settings()
    provider = args.provider
    if provider == "auto":
        if settings.cloudflare_account_id and settings.cloudflare_api_token:
            provider = "cloudflare"
        elif settings.google_api_key:
            provider = "gemini"
        elif settings.openai_api_key:
            provider = "openai"
        else:
            raise SystemExit(
                "No image provider configured; set CLOUDFLARE_ACCOUNT_ID and "
                "CLOUDFLARE_API_TOKEN, GOOGLE_API_KEY, or OPENAI_API_KEY."
            )
    if provider == "cloudflare":
        if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
            raise SystemExit(
                "CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required for "
                "--provider cloudflare."
            )
        model = args.image_model or settings.cloudflare_image_model
        return CloudflareImageGenerator(
            settings.cloudflare_account_id, settings.cloudflare_api_token, model
        )
    if provider == "gemini":
        if not settings.google_api_key:
            raise SystemExit("GOOGLE_API_KEY is required for --provider gemini.")
        model = args.image_model or DEFAULT_GEMINI_IMAGE_MODEL
        return GeminiImageGenerator(settings.google_api_key, model)
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is required for --provider openai.")
    model = args.image_model or DEFAULT_OPENAI_IMAGE_MODEL
    return OpenAIImageGenerator(
        settings.openai_api_key, settings.openai_base_url, model
    )


def sample_scene(
    dungeon_master: DungeonMaster, rng: random.Random
) -> Sample | None:
    """Sample one encounter and rewrite it into the empty place around it."""
    funny = rng.random() < 0.35
    scenario = build_scenario(funny_mode=funny)
    character = rng.choice(ARCHETYPES).to_character("The adventurer")
    event = dungeon_master.create_event(
        scenario=scenario,
        character=character,
        floor=rng.randint(1, 12),
        max_floors=15,
        history=[],
    )
    description = normalize_description(event.event_description)
    if not description:
        return None
    scene = normalize_description(
        dungeon_master.describe_scene(description, funny_mode=funny)
    )
    if not scene:
        return None
    return Sample(description=description, scene=scene, funny=funny)


def _rebuild_embeddings(args: argparse.Namespace, embedder) -> None:
    rebuilt = ImageLibrary.load(args.library, images_root=args.images_root)
    write_embeddings(args.embeddings, embed_library(rebuilt, embedder))


def _save_library(args: argparse.Namespace, entries: list[ImageAsset]) -> None:
    save_library(
        args.library,
        entries,
        version=f"generated-{datetime.now(timezone.utc).date().isoformat()}",
    )


def derive_scene(dungeon_master: DungeonMaster, description: str) -> str:
    """Derive the empty place for an old entry, retrying through rate limits.

    The sampling provider occasionally answers ``429`` during a long repaint, and
    a scene is cheap to retry.  A failed entry keeps its old image, so the run
    can simply be repeated later.
    """
    delay = SCENE_RETRY_DELAY
    for attempt in range(1, SCENE_ATTEMPTS + 1):
        try:
            return normalize_description(
                dungeon_master.describe_scene(
                    description,
                    funny_mode=looks_funny(description),
                )
            )
        except ModelClientError:
            if attempt == SCENE_ATTEMPTS:
                raise
            logger.info(
                "Scene derivation failed (attempt %s/%s); retrying in %ss",
                attempt,
                SCENE_ATTEMPTS,
                delay,
            )
            time.sleep(delay)
            delay *= 2
    return ""


def refresh_existing(
    args: argparse.Namespace,
    *,
    dungeon_master: DungeonMaster,
    generator,
    embedder,
    entries: list[ImageAsset],
    stats: Stats,
) -> None:
    """Repaint every encounter entry in place from a freshly derived scene.

    Ids, files, and match descriptions stay unchanged, so the committed
    embedding index keeps its keys.  A failure leaves the old entry and image
    untouched, and entries that already carry a scene are skipped, which makes
    an interrupted run resumable.  Delete an entry's ``scene`` to repaint it
    again.  Entries from older manifests also get a ``mode`` tag inferred from
    their tone, so tone-aware matching can keep dungeon and office art apart.
    """
    if not args.dry_run:
        tagged = 0
        for index, entry in enumerate(entries):
            if entry.kind != "encounter" or entry.mode is not None:
                continue
            entries[index] = replace(
                entry, mode=look_mode(looks_funny(entry.description))
            )
            tagged += 1
        if tagged:
            stats.tagged += tagged
            logger.info("Tagged %s entries with a mode", tagged)
            _save_library(args, entries)
            _rebuild_embeddings(args, embedder)

    targets = [entry for entry in entries if entry.kind == "encounter"]
    for position, entry in enumerate(targets, start=1):
        if stats.refreshed >= args.max_images:
            logger.info("Reached --max-images; stopping.")
            break
        if entry.scene:
            stats.skipped += 1
            continue
        scene = entry.scene_text
        if not entry.scene:
            try:
                scene = derive_scene(dungeon_master, entry.description)
            except ModelClientError as exc:
                stats.scene_failures += 1
                logger.warning("Could not derive a scene for %s: %s", entry.id, exc)
                continue
        if not scene:
            stats.scene_failures += 1
            logger.warning("Empty scene for %s; keeping the old image", entry.id)
            continue

        logger.info("[%s/%s] %s -> %s", position, len(targets), entry.description, scene)
        if args.dry_run:
            stats.refreshed += 1
            continue

        destination = Path(args.images_root) / entry.file
        if generator is None:
            generator = build_generator(args)
        try:
            _to_webp(generator.generate(STYLE_PREFIX + scene), destination)
        except Exception as exc:  # noqa: BLE001 - one bad image must not stop the run
            stats.failed += 1
            logger.warning("Image refresh failed for %s: %s", entry.id, exc)
            continue

        updated = replace(
            entry,
            name=scene[:MAX_NAME_LENGTH],
            scene=scene,
            alt=scene[:MAX_ALT_LENGTH],
            checksum=sha256_file(destination),
        )
        for index, current in enumerate(entries):
            if current.id == entry.id:
                entries[index] = updated
                break
        _save_library(args, entries)
        _rebuild_embeddings(args, embedder)
        stats.refreshed += 1
        stats.added_ids.append(entry.id)

    if args.dry_run:
        return
    if not stats.failed:
        _save_library(args, entries)
        _rebuild_embeddings(args, embedder)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    rng = random.Random(args.seed)

    settings = get_settings()
    if args.fake:
        from agent.fake import FakeModel

        model = FakeModel()
    else:
        model = create_model_client(settings)
    dungeon_master = DungeonMaster(model)

    embedder = FastEmbedEmbedder(
        args.model,
        dimensions=args.dimensions,
        cache_dir=args.cache_dir,
        local_files_only=not args.allow_embedding_download,
    )
    library = ImageLibrary.load(args.library)
    entries = list(library.entries)
    existing_ids = {entry.id for entry in entries}
    existing_vectors = [
        (
            entry.mode,
            normalize_vector(embedder.embed([entry.scene_text])[0]),
        )
        for entry in library.by_kind("encounter")
    ]

    generator = None
    if not args.dry_run and not args.refresh_existing:
        generator = build_generator(args)

    stats = Stats()
    if args.refresh_existing:
        refresh_existing(
            args,
            dungeon_master=dungeon_master,
            generator=generator,
            embedder=embedder,
            entries=entries,
            stats=stats,
        )
        print(
            json.dumps(
                {
                    "refreshed": stats.refreshed,
                    "tagged": stats.tagged,
                    "skipped": stats.skipped,
                    "scene_failures": stats.scene_failures,
                    "failed": stats.failed,
                    "refreshed_ids": stats.added_ids,
                    "dry_run": args.dry_run,
                },
                indent=2,
            )
        )
        return 0

    clusters: list[Cluster] = []

    for run_index in range(1, args.runs + 1):
        added_this_run = 0
        for _ in range(max(1, args.samples_per_run)):
            if stats.generated >= args.max_images:
                break
            try:
                sample = sample_scene(dungeon_master, rng)
            except ModelClientError as exc:
                logger.warning("Sampling failed: %s", exc)
                continue
            if sample is None:
                continue
            stats.sampled += 1
            vector = normalize_vector(embedder.embed([sample.scene])[0])
            mode = look_mode(sample.funny)

            covered = any(
                cosine_similarity(vector, known) >= args.covered_score
                for known_mode, known in existing_vectors
                if known_mode in (None, mode)
            )
            if covered:
                stats.covered += 1
                continue
            best = max(
                ((cosine_similarity(vector, cluster.vector), cluster) for cluster in clusters),
                key=lambda item: item[0],
                default=(0.0, None),
            )
            if best[1] is not None and best[0] >= args.cluster_score:
                best[1].count += 1
                continue
            clusters.append(
                Cluster(
                    scene=sample.scene,
                    description=sample.description,
                    vector=vector,
                    mode=mode,
                )
            )

        ready = [
            cluster
            for cluster in clusters
            if not cluster.generated and cluster.count >= max(1, args.min_cluster)
        ]
        for cluster in ready:
            if stats.generated >= args.max_images:
                break
            cluster.generated = True
            if args.dry_run:
                logger.info(
                    "[dry-run] would generate: %s (from %s)",
                    cluster.scene,
                    cluster.description,
                )
                stats.generated += 1
                added_this_run += 1
                continue
            asset_id = make_asset_id(cluster.scene, existing_ids)
            relative = f"{DEFAULT_SCENES_SUBDIR}/{asset_id}.webp"
            destination = Path(args.images_root) / relative
            try:
                data = generator.generate(STYLE_PREFIX + cluster.scene)
                _to_webp(data, destination)
            except Exception as exc:  # noqa: BLE001 - one bad image must not stop the run
                stats.failed += 1
                logger.warning("Image generation failed for %r: %s", asset_id, exc)
                if destination.exists():
                    destination.unlink()
                continue

            alt = cluster.scene[:MAX_ALT_LENGTH]
            entries.append(
                ImageAsset(
                    id=asset_id,
                    file=relative,
                    name=cluster.scene[:MAX_NAME_LENGTH],
                    description=cluster.description,
                    kind="encounter",
                    license=getattr(generator, "license", "generated"),
                    author="inkdeep",
                    checksum=sha256_file(destination),
                    tags=(),
                    alt=alt,
                    scene=cluster.scene,
                    mode=cluster.mode,
                )
            )
            existing_ids.add(asset_id)
            existing_vectors.append((cluster.mode, cluster.vector))
            _save_library(args, entries)
            _rebuild_embeddings(args, embedder)
            stats.generated += 1
            stats.added_ids.append(asset_id)
            added_this_run += 1
            logger.info("Added %s (%s)", asset_id, cluster.scene)

        if stats.generated >= args.max_images:
            logger.info("Reached --max-images; stopping.")
            break
        if added_this_run:
            stats.skipped_runs = 0
        else:
            stats.skipped_runs += 1
            if stats.skipped_runs >= args.patience:
                logger.info("No new scenes for %s runs; stopping.", args.patience)
                break
        logger.info(
            "run %s/%s: sampled=%s covered=%s added=%s failed=%s",
            run_index,
            args.runs,
            stats.sampled,
            stats.covered,
            stats.generated,
            stats.failed,
        )

    print(
        json.dumps(
            {
                "sampled": stats.sampled,
                "skipped_covered": stats.covered,
                "generated": stats.generated,
                "failed": stats.failed,
                "added_ids": stats.added_ids,
                "dry_run": args.dry_run,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
