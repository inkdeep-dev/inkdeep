"""Fixed scene-image library, embedding index, and encounter matcher.

Images are generated offline and committed with the library, so a game turn
only ever embeds a short description and scans a handful of vectors.  No
runtime path may create images, and a miss must fall back to the existing CSS
gradient instead of failing the turn.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, Sequence
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
DEFAULT_LIBRARY_PATH = Path(__file__).resolve().parent / "data" / "image_library.json"
DEFAULT_EMBEDDINGS_PATH = (
    Path(__file__).resolve().parent / "data" / "image_embeddings.json"
)
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_EMBEDDING_DIMENSIONS = 384
DEFAULT_MATCH_THRESHOLD = 0.45
DEFAULT_MATCH_MARGIN = 0.05
DEFAULT_MISS_LOG_PATH = Path(__file__).resolve().parents[1] / "asset_misses.jsonl"
ASSET_ISSUE_REPO = "inkdeep-dev/assets"

# ``item`` and ``premise`` are reserved so the file format does not need a
# migration when those slices land; only encounters are wired to matching now.
SUPPORTED_KINDS = frozenset({"encounter", "item", "premise"})
# Game modes whose tone an asset suits.  Matching filters on this so a dungeon
# backdrop never appears behind an office joke (or the other way around).
SUPPORTED_MODES = frozenset({"fantasy", "fun"})

_REQUIRED_TEXT_FIELDS = (
    "id",
    "file",
    "name",
    "description",
    "kind",
    "license",
    "author",
    "checksum",
)
_CHECKSUM_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MAX_LOGGED_DESCRIPTION = 500


class ImageLibraryError(ValueError):
    """Raised when the committed library or its vectors are unusable."""


def normalize_description(value: str | None) -> str:
    """Trim and collapse whitespace.  Case is preserved for embedding."""
    return _WHITESPACE_RE.sub(" ", value or "").strip()


def description_key(value: str | None) -> str:
    """Stable cache key for an already-normalized description."""
    return hashlib.sha256(normalize_description(value).casefold().encode("utf-8")).hexdigest()


def _canonical_entries(entries: Sequence["ImageAsset"]) -> str:
    payload = [entry.to_dict() for entry in entries]
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def library_checksum(entries: Sequence["ImageAsset"]) -> str:
    digest = hashlib.sha256(_canonical_entries(entries).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ImageLibraryError(f"image library file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ImageLibraryError(f"could not read {path}: {exc}") from exc


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


@dataclass(frozen=True)
class ImageAsset:
    """One committed image and the text used to match and to draw it.

    ``description`` is the encounter line the runtime embeds, so matching keeps
    working against specific event text.  ``scene`` is the generic place the
    image actually depicts, used for the image prompt and alt text.  Older
    manifests omit ``scene``; it then falls back to ``description``.  ``mode``
    is the game tone the place suits; ``None`` keeps an asset eligible for any
    mode.
    """

    id: str
    file: str
    name: str
    description: str
    kind: str
    license: str
    author: str
    checksum: str
    tags: tuple[str, ...] = ()
    alt: str | None = None
    scene: str | None = None
    mode: str | None = None

    @property
    def url(self) -> str:
        """Site-relative URL served by the web app."""
        file = self.file.strip().lstrip("/")
        if file.startswith("images/"):
            return f"/{file}"
        return f"/images/{file}"

    @property
    def scene_text(self) -> str:
        """Generic place text, falling back to the encounter description."""
        return self.scene or self.description

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "file": self.file,
            "name": self.name,
            "description": self.description,
            "kind": self.kind,
            "license": self.license,
            "author": self.author,
            "checksum": self.checksum,
            "tags": list(self.tags),
        }
        if self.scene:
            payload["scene"] = self.scene
        if self.mode:
            payload["mode"] = self.mode
        if self.alt:
            payload["alt"] = self.alt
        return payload


@dataclass(frozen=True)
class ImageLibrary:
    entries: tuple[ImageAsset, ...]
    version: str
    checksum: str

    @classmethod
    def load(
        cls,
        path: Path | str = DEFAULT_LIBRARY_PATH,
        *,
        images_root: Path | str | None = None,
    ) -> "ImageLibrary":
        """Load and validate the manifest.

        ``images_root`` is only supplied by offline scripts; the API container
        does not ship the image files and therefore validates the schema only.
        """
        data = _read_json(Path(path))
        if not isinstance(data, dict):
            raise ImageLibraryError("image library must be a JSON object")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ImageLibraryError(
                f"unsupported image library schema_version: {data.get('schema_version')!r}"
            )
        raw_entries = data.get("entries")
        if not isinstance(raw_entries, list):
            raise ImageLibraryError("image library entries must be a list")

        entries: list[ImageAsset] = []
        seen: set[str] = set()
        for index, raw in enumerate(raw_entries):
            entry = _parse_asset(raw, index)
            if entry.id in seen:
                raise ImageLibraryError(f"duplicate image id: {entry.id!r}")
            seen.add(entry.id)
            entries.append(entry)

        library = cls(
            entries=tuple(entries),
            version=str(data.get("library_version") or "unversioned"),
            checksum=library_checksum(entries),
        )
        if images_root is not None:
            library.verify_files(images_root)
        return library

    def by_kind(self, kind: str) -> tuple[ImageAsset, ...]:
        return tuple(entry for entry in self.entries if entry.kind == kind)

    def find(self, asset_id: str) -> ImageAsset | None:
        return next((entry for entry in self.entries if entry.id == asset_id), None)

    def verify_files(self, images_root: Path | str) -> None:
        """Fail when an asset file is missing, escapes the root, or changed."""
        root = Path(images_root).resolve()
        for entry in self.entries:
            relative = Path(entry.file)
            if relative.is_absolute() or ".." in relative.parts:
                raise ImageLibraryError(
                    f"image {entry.id!r} has an unsafe file path: {entry.file!r}"
                )
            target = (root / relative).resolve()
            if root not in target.parents and target != root:
                raise ImageLibraryError(
                    f"image {entry.id!r} escapes the image root: {entry.file!r}"
                )
            if not target.is_file():
                raise ImageLibraryError(
                    f"image {entry.id!r} file is missing: {target}"
                )
            actual = sha256_file(target)
            if actual != entry.checksum:
                raise ImageLibraryError(
                    f"image {entry.id!r} checksum changed: expected "
                    f"{entry.checksum}, found {actual}"
                )


def _parse_asset(raw: Any, index: int) -> ImageAsset:
    if not isinstance(raw, dict):
        raise ImageLibraryError(f"image entry {index} must be a JSON object")
    for field in _REQUIRED_TEXT_FIELDS:
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ImageLibraryError(f"image entry {index} is missing {field!r}")
    kind = str(raw["kind"]).strip().lower()
    if kind not in SUPPORTED_KINDS:
        raise ImageLibraryError(
            f"image {raw['id']!r} has unsupported kind {kind!r}"
        )
    checksum = str(raw["checksum"]).strip()
    if not _CHECKSUM_RE.match(checksum):
        raise ImageLibraryError(
            f"image {raw['id']!r} checksum must look like sha256:<64 hex chars>"
        )
    raw_tags = raw.get("tags", [])
    if not isinstance(raw_tags, list) or not all(isinstance(tag, str) for tag in raw_tags):
        raise ImageLibraryError(f"image {raw['id']!r} tags must be a list of strings")
    alt = raw.get("alt")
    if alt is not None and not isinstance(alt, str):
        raise ImageLibraryError(f"image {raw['id']!r} alt must be a string")
    scene = raw.get("scene")
    if scene is not None and not isinstance(scene, str):
        raise ImageLibraryError(f"image {raw['id']!r} scene must be a string")
    mode = raw.get("mode")
    if mode is not None:
        if not isinstance(mode, str) or mode.strip().lower() not in SUPPORTED_MODES:
            raise ImageLibraryError(
                f"image {raw['id']!r} mode must be one of {sorted(SUPPORTED_MODES)}"
            )
        mode = mode.strip().lower()
    return ImageAsset(
        id=str(raw["id"]).strip(),
        file=str(raw["file"]).strip(),
        name=str(raw["name"]).strip(),
        description=normalize_description(str(raw["description"])),
        kind=kind,
        license=str(raw["license"]).strip(),
        author=str(raw["author"]).strip(),
        checksum=checksum,
        tags=tuple(tag.strip() for tag in raw_tags if tag.strip()),
        alt=alt.strip() if alt else None,
        scene=normalize_description(scene) if scene else None,
        mode=mode,
    )


@dataclass(frozen=True)
class ImageEmbeddings:
    model: str
    dimensions: int
    model_version: str | None
    library_checksum: str
    vectors: dict[str, tuple[float, ...]]

    @classmethod
    def load(
        cls,
        path: Path | str = DEFAULT_EMBEDDINGS_PATH,
        *,
        expected_model: str | None = None,
        expected_dimensions: int | None = None,
        expected_library_checksum: str | None = None,
        model_version: str | None = None,
    ) -> "ImageEmbeddings":
        data = _read_json(Path(path))
        if not isinstance(data, dict):
            raise ImageLibraryError("image embeddings must be a JSON object")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ImageLibraryError(
                "unsupported image embeddings schema_version: "
                f"{data.get('schema_version')!r}"
            )
        embedder = data.get("embedder")
        if not isinstance(embedder, dict):
            raise ImageLibraryError("image embeddings are missing the embedder block")
        model = embedder.get("name")
        dimensions = embedder.get("dimensions")
        if not isinstance(model, str) or not model:
            raise ImageLibraryError("image embeddings are missing the model name")
        if not isinstance(dimensions, int) or dimensions <= 0:
            raise ImageLibraryError("image embeddings are missing a valid dimension")
        if expected_model is not None and model != expected_model:
            raise ImageLibraryError(
                f"image embeddings were built with {model!r}, expected {expected_model!r}"
            )
        if expected_dimensions is not None and dimensions != expected_dimensions:
            raise ImageLibraryError(
                f"image embeddings have {dimensions} dimensions, expected {expected_dimensions}"
            )
        recorded_version = embedder.get("version")
        if (
            model_version
            and recorded_version
            and str(recorded_version) != str(model_version)
        ):
            raise ImageLibraryError(
                "image embeddings were built with a different embedder version: "
                f"{recorded_version!r} != {model_version!r}"
            )

        recorded_library_checksum = str(data.get("library_checksum") or "")
        if expected_library_checksum is not None and (
            recorded_library_checksum != expected_library_checksum
        ):
            raise ImageLibraryError(
                "image embeddings are stale: rebuild them after changing the library"
            )

        raw_vectors = data.get("entries")
        if not isinstance(raw_vectors, dict):
            raise ImageLibraryError("image embeddings entries must be an object")
        vectors: dict[str, tuple[float, ...]] = {}
        for asset_id, raw_vector in raw_vectors.items():
            if not isinstance(raw_vector, list) or len(raw_vector) != dimensions:
                raise ImageLibraryError(
                    f"embedding for {asset_id!r} does not have {dimensions} dimensions"
                )
            values: list[float] = []
            for value in raw_vector:
                if not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ImageLibraryError(
                        f"embedding for {asset_id!r} contains a non-finite value"
                    )
                values.append(float(value))
            vectors[str(asset_id)] = tuple(values)
        return cls(
            model=model,
            dimensions=dimensions,
            model_version=str(recorded_version) if recorded_version else None,
            library_checksum=recorded_library_checksum,
            vectors=vectors,
        )

    def validate_against(self, library: ImageLibrary) -> None:
        expected = {entry.id for entry in library.entries}
        actual = set(self.vectors)
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        if missing or extra:
            raise ImageLibraryError(
                "image embeddings do not match the library: "
                f"missing={missing}, extra={extra}"
            )


class Embedder(Protocol):
    """Minimal text embedder shared by the runtime and the offline scripts."""

    name: str
    dimensions: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic bag-of-words embedder for tests and dry runs.

    It is deliberately simple: every token is hashed into one dimension and the
    vector is L2-normalized.  Shared words therefore raise cosine similarity,
    which is enough to exercise matching without downloading a model.
    """

    def __init__(self, dimensions: int = 256, name: str = "hash") -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self.dimensions = dimensions
        self.name = name

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for token in _TOKEN_RE.findall(text.casefold()):
                bucket = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
                vector[bucket % self.dimensions] += 1.0
            vectors.append(normalize_vector(vector))
        return vectors


class FastEmbedEmbedder:
    """Local ONNX embedder.

    The model is loaded with ``local_files_only=True`` by default: a request
    path must never start a download.  Fetch the model once with
    ``scripts/build_image_embeddings.py`` or by running the bootstrap script.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        *,
        dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
        cache_dir: str | None = None,
        local_files_only: bool = True,
    ) -> None:
        try:
            import fastembed
            from fastembed import TextEmbedding
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise ImageLibraryError(
                "fastembed is not installed; run `uv sync --extra images`"
            ) from exc
        self.name = model_name
        self.dimensions = dimensions
        self.version = getattr(fastembed, "__version__", None)
        try:
            self._model = TextEmbedding(
                model_name=model_name,
                cache_dir=cache_dir,
                local_files_only=local_files_only,
            )
        except Exception as exc:  # pragma: no cover - depends on the cache
            raise ImageLibraryError(
                f"could not load embedding model {model_name!r}: {exc}"
            ) from exc

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            return [
                [float(value) for value in vector]
                for vector in self._model.embed(list(texts))
            ]
        except Exception as exc:  # pragma: no cover - depends on the runtime
            raise ImageLibraryError(f"embedding failed: {exc}") from exc


class StaticEmbedder:
    """Test double that returns pre-seeded vectors by exact text."""

    def __init__(self, vectors: dict[str, list[float]], *, name: str = "static") -> None:
        self._vectors = {key: normalize_vector(value) for key, value in vectors.items()}
        self.dimensions = len(next(iter(self._vectors.values()), []))
        self.name = name
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        missing = [text for text in texts if text not in self._vectors]
        if missing:
            raise ImageLibraryError(f"static embedder has no vector for {missing[0]!r}")
        return [list(self._vectors[text]) for text in texts]


def normalize_vector(values: Sequence[float]) -> list[float]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    if norm == 0.0:
        return [0.0 for _ in values]
    return [value / norm for value in values]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return math.fsum(a * b for a, b in zip(left, right))


@dataclass(frozen=True)
class MatchResult:
    asset: ImageAsset | None = None
    score: float = 0.0
    runner_up: float = 0.0
    margin: float = 0.0
    reason: str = "no_match"
    nearest_id: str | None = None
    # Prefilled GitHub issue form for a miss.  It is a plain link: the API
    # never files anything, and the player submits the form themselves.
    request_url: str | None = None

    @property
    def matched(self) -> bool:
        return self.asset is not None


class SceneMatcher(Protocol):
    """Anything that can pick a committed scene for an encounter line."""

    def match(
        self,
        description: str | None,
        *,
        kind: str = "encounter",
        mode: str | None = None,
    ) -> MatchResult: ...


class ImageMatcher:
    """Embed one description and pick the closest asset above the bar."""

    def __init__(
        self,
        library: ImageLibrary,
        embeddings: ImageEmbeddings,
        embedder: Embedder,
        *,
        threshold: float = DEFAULT_MATCH_THRESHOLD,
        margin: float = DEFAULT_MATCH_MARGIN,
        miss_log_path: Path | str | None = None,
        cache_size: int = 512,
    ) -> None:
        if not 0.0 <= threshold <= 1.0:
            raise ImageLibraryError("image match threshold must be between 0 and 1")
        if not 0.0 <= margin <= 1.0:
            raise ImageLibraryError("image match margin must be between 0 and 1")
        embeddings.validate_against(library)
        if embeddings.dimensions != embedder.dimensions:
            raise ImageLibraryError(
                "embedder dimensions do not match the committed embeddings"
            )
        self.library = library
        self.embeddings = embeddings
        self.embedder = embedder
        self.threshold = threshold
        self.margin = margin
        self._miss_log_path = Path(miss_log_path) if miss_log_path else None
        self._cache_size = max(1, cache_size)
        self._cache: dict[str, tuple[float, ...]] = {}
        self._cache_lock = threading.Lock()
        self._miss_lock = threading.Lock()
        self._logged_misses: set[str] = set()
        self._embedder_failed = False
        self._vectors = {
            asset_id: tuple(normalize_vector(vector))
            for asset_id, vector in embeddings.vectors.items()
        }
        self._assets_by_kind: dict[str, tuple[ImageAsset, ...]] = {
            kind: library.by_kind(kind) for kind in SUPPORTED_KINDS
        }

    def _query_vector(self, text: str) -> tuple[float, ...] | None:
        key = description_key(text)
        with self._cache_lock:
            cached = self._cache.get(key)
        if cached is not None:
            return cached
        try:
            vector = self.embedder.embed([text])[0]
        except Exception:
            self._embedder_failed = True
            logger.exception("Encounter image embedding failed; using the fallback")
            return None
        normalized = tuple(normalize_vector(vector))
        with self._cache_lock:
            if len(self._cache) >= self._cache_size:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = normalized
        return normalized

    @staticmethod
    def _tag_bonus(asset: ImageAsset, text: str) -> float:
        if not asset.tags:
            return 0.0
        haystack = text.casefold()
        matches = sum(1 for tag in asset.tags if tag.casefold() in haystack)
        # A small nudge only.  The margin check keeps it from turning an
        # ambiguous result into an accepted one by itself.
        return min(0.03, 0.01 * matches)

    def match(
        self,
        description: str | None,
        *,
        kind: str = "encounter",
        mode: str | None = None,
    ) -> MatchResult:
        candidates = self._assets_by_kind.get(kind, ())
        if mode:
            candidates = tuple(
                asset for asset in candidates if asset.mode in (None, mode)
            )
            if not candidates:
                return MatchResult(reason="no_mode_candidates")
        text = normalize_description(description)
        if not candidates:
            return MatchResult(reason="empty_library")
        if not text:
            return MatchResult(reason="empty_description")
        if self._embedder_failed:
            return MatchResult(reason="embedder_error")

        query = self._query_vector(text)
        if query is None:
            return MatchResult(reason="embedder_error")

        scored: list[tuple[float, ImageAsset]] = []
        for asset in candidates:
            vector = self._vectors.get(asset.id)
            if vector is None:
                continue
            scored.append(
                (cosine_similarity(query, vector) + self._tag_bonus(asset, text), asset)
            )
        if not scored:
            return MatchResult(reason="empty_library")
        # Ascending id is the deterministic tie-break for identical scores.
        scored.sort(key=lambda item: (-item[0], item[1].id))

        best_score, best_asset = scored[0]
        runner_up = scored[1][0] if len(scored) > 1 else 0.0
        margin = best_score - runner_up
        if best_score >= self.threshold and (len(scored) == 1 or margin >= self.margin):
            logger.debug(
                "Encounter image matched",
                extra={"image_id": best_asset.id, "image_score": round(best_score, 4)},
            )
            return MatchResult(
                asset=best_asset,
                score=best_score,
                runner_up=runner_up,
                margin=margin,
                reason="matched",
            )

        reason = "below_threshold" if best_score < self.threshold else "ambiguous"
        logger.debug(
            "Encounter image missed",
            extra={
                "image_score": round(best_score, 4),
                "nearest_image_id": best_asset.id,
                "image_margin": round(margin, 4),
                "reason": reason,
            },
        )
        record = self._miss_record(
            text=text,
            kind=kind,
            mode=mode,
            best_score=best_score,
            runner_up=runner_up,
            margin=margin,
            nearest_id=best_asset.id,
        )
        self._record_miss(record)
        return MatchResult(
            asset=None,
            score=best_score,
            runner_up=runner_up,
            margin=margin,
            reason=reason,
            nearest_id=best_asset.id,
            request_url=prefilled_issue_url(record),
        )

    def _miss_record(
        self,
        *,
        text: str,
        kind: str,
        mode: str | None,
        best_score: float,
        runner_up: float,
        margin: float,
        nearest_id: str,
    ) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "kind": kind,
            "mode": mode,
            "description_hash": description_key(text),
            "description": text[:_MAX_LOGGED_DESCRIPTION],
            "best_score": round(best_score, 4),
            "runner_up_score": round(runner_up, 4),
            "margin": round(margin, 4),
            "nearest_id": nearest_id,
            "embedding_model": self.embeddings.model,
            "library_version": self.library.version,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def _record_miss(self, record: dict[str, Any]) -> None:
        if self._miss_log_path is None:
            return
        key = str(record["description_hash"])
        with self._miss_lock:
            if key in self._logged_misses:
                return
            self._logged_misses.add(key)
            try:
                self._miss_log_path.parent.mkdir(parents=True, exist_ok=True)
                with self._miss_log_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            except OSError:
                # A read-only container must not break matching.
                logger.warning("Could not append to the image miss log", exc_info=True)
                self._miss_log_path = None


class ExactImageMatcher:
    """Match curated encounter lines without loading the embedding model.

    The committed library already lists every scene, and the fake model reuses
    its description lines verbatim.  When the ``images`` extra or the model
    cache is unavailable, this keeps those known scenes working instead of
    dropping to the gradient on every floor.  It deliberately does not guess:
    a paraphrase misses, exactly like an embedding score below the threshold.
    """

    def __init__(self, library: ImageLibrary) -> None:
        self.library = library
        self._index: dict[str, tuple[tuple[str, ImageAsset], ...]] = {
            kind: tuple(
                (normalize_description(asset.description).casefold(), asset)
                for asset in library.by_kind(kind)
            )
            for kind in SUPPORTED_KINDS
        }

    def match(
        self,
        description: str | None,
        *,
        kind: str = "encounter",
        mode: str | None = None,
    ) -> MatchResult:
        text = normalize_description(description)
        if not text:
            return MatchResult(reason="empty_description")
        entries = self._index.get(kind, ())
        if mode:
            entries = tuple(item for item in entries if item[1].mode in (None, mode))
            if not entries:
                return MatchResult(reason="no_mode_candidates")
        key = text.casefold()
        for candidate_key, asset in entries:
            if candidate_key == key:
                return MatchResult(asset=asset, score=1.0, reason="exact_match")
        return MatchResult(reason="no_exact_match")


def build_image_matcher(
    *,
    enabled: bool,
    library_path: Path | str = DEFAULT_LIBRARY_PATH,
    embeddings_path: Path | str = DEFAULT_EMBEDDINGS_PATH,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    model_cache_dir: str | None = None,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
    margin: float = DEFAULT_MATCH_MARGIN,
    miss_log_path: Path | str | None = None,
) -> SceneMatcher | None:
    """Build a matcher, or return ``None`` when the feature is off/unusable.

    An unusable library disables images, because there is nothing safe to
    serve.  An unusable embedding index or model still serves exact matches
    from the curated descriptions, so the fake model's known scenes keep their
    art without the ``images`` extra.  Every failure is logged and each turn
    still succeeds.
    """
    if not enabled:
        return None
    try:
        library = ImageLibrary.load(library_path)
    except ImageLibraryError as exc:
        logger.warning("Encounter images disabled: %s", exc)
        return None
    except Exception:
        logger.exception("Encounter images disabled after an unexpected error")
        return None
    if not library.entries:
        logger.info("Image library is empty; encounter images stay off")
        return None
    try:
        embeddings = ImageEmbeddings.load(
            embeddings_path,
            expected_model=model_name,
            expected_dimensions=dimensions,
            expected_library_checksum=library.checksum,
        )
        embedder = FastEmbedEmbedder(
            model_name,
            dimensions=dimensions,
            cache_dir=model_cache_dir,
            local_files_only=True,
        )
        embeddings = ImageEmbeddings.load(
            embeddings_path,
            expected_model=model_name,
            expected_dimensions=dimensions,
            expected_library_checksum=library.checksum,
            model_version=getattr(embedder, "version", None),
        )
        return ImageMatcher(
            library,
            embeddings,
            embedder,
            threshold=threshold,
            margin=margin,
            miss_log_path=miss_log_path,
        )
    except ImageLibraryError as exc:
        logger.warning(
            "Encounter image embeddings unavailable (%s); "
            "matching curated descriptions exactly",
            exc,
        )
        return ExactImageMatcher(library)
    except Exception:
        logger.exception(
            "Encounter image embeddings failed; matching curated descriptions exactly"
        )
        return ExactImageMatcher(library)


def embed_library(
    library: ImageLibrary,
    embedder: Embedder,
) -> ImageEmbeddings:
    """Embed every description in one batch and return a persistable index."""
    if not library.entries:
        return ImageEmbeddings(
            model=embedder.name,
            dimensions=embedder.dimensions,
            model_version=getattr(embedder, "version", None),
            library_checksum=library.checksum,
            vectors={},
        )
    vectors = embedder.embed([entry.description for entry in library.entries])
    if len(vectors) != len(library.entries):
        raise ImageLibraryError("embedder returned the wrong number of vectors")
    indexed: dict[str, tuple[float, ...]] = {}
    for entry, vector in zip(library.entries, vectors):
        if len(vector) != embedder.dimensions:
            raise ImageLibraryError(
                f"embedding for {entry.id!r} has {len(vector)} dimensions, "
                f"expected {embedder.dimensions}"
            )
        indexed[entry.id] = tuple(float(value) for value in vector)
    return ImageEmbeddings(
        model=embedder.name,
        dimensions=embedder.dimensions,
        model_version=getattr(embedder, "version", None),
        library_checksum=library.checksum,
        vectors=indexed,
    )


def embeddings_payload(embeddings: ImageEmbeddings) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "embedder": {
            "name": embeddings.model,
            "dimensions": embeddings.dimensions,
            "version": embeddings.model_version,
        },
        "library_checksum": embeddings.library_checksum,
        "entries": {
            asset_id: list(vector)
            for asset_id, vector in sorted(embeddings.vectors.items())
        },
    }


def write_embeddings(
    path: Path | str,
    embeddings: ImageEmbeddings,
) -> None:
    """Write a deterministic index so reruns produce identical bytes."""
    text = json.dumps(embeddings_payload(embeddings), indent=2, sort_keys=True)
    _atomic_write(Path(path), text + "\n")


def save_library(
    path: Path | str,
    entries: Sequence[ImageAsset],
    *,
    version: str,
) -> ImageLibrary:
    """Validate and atomically write the manifest, then return it."""
    library = ImageLibrary(
        entries=tuple(entries),
        version=version,
        checksum=library_checksum(entries),
    )
    payload = {
        "schema_version": SCHEMA_VERSION,
        "library_version": library.version,
        "entries": [entry.to_dict() for entry in library.entries],
    }
    _atomic_write(
        Path(path),
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
    )
    # Reload so the writer catches a malformed entry before the run continues.
    return ImageLibrary.load(path)


ASSET_ISSUE_LABELS = ("asset", "asset:scene", "status:needs-art", "source:runtime")
# (colour, description) for the labels the filing script may create.  Creating
# labels is an explicit maintainer action; the runtime never touches GitHub.
ASSET_ISSUE_LABEL_SPECS: dict[str, tuple[str, str]] = {
    "asset": ("1d76db", "Request for a visual asset"),
    "asset:scene": ("5319e7", "Scene background artwork"),
    "status:needs-art": ("fbca04", "Ready for an artist to pick up"),
    "source:runtime": ("0e8a16", "Reported from a game runtime miss"),
}


def record_key(record: dict[str, Any]) -> str:
    """Stable dedupe key for one miss-log record.

    Log records normally carry ``description_hash``.  Old or hand-written
    records without a valid hash fall back to the description itself so a
    filed issue is still recognised on the next run.
    """
    stored = str(record.get("description_hash") or "").strip().casefold()
    if re.fullmatch(r"[0-9a-f]{64}", stored):
        return stored
    return description_key(str(record.get("description") or ""))


def issue_request_marker(record: dict[str, Any]) -> str:
    """Hidden body marker used to deduplicate filed asset requests."""
    return f"<!-- inkdeep-asset-request:{record_key(record)} -->"


def issue_request_title(record: dict[str, Any]) -> str:
    description = normalize_description(str(record.get("description") or ""))
    short = description[:60] or "unmatched encounter"
    return f"[asset] Encounter scene: {short}"


def issue_request_body(record: dict[str, Any]) -> str:
    """Render one miss-log record as an asset-request issue body.

    Only model-generated scene text is included; the miss log never stores
    player input.
    """
    description = normalize_description(str(record.get("description") or ""))
    description = description.replace("```", "` ` `")
    return "\n".join(
        [
            issue_request_marker(record),
            "## Requested scene",
            "",
            "```",
            description or "(no description)",
            "```",
            "",
            f"- kind: {record.get('kind', 'encounter')}",
            f"- mode: {record.get('mode') or 'any'}",
            f"- best score: {record.get('best_score', 'unknown')}",
            f"- nearest asset: {record.get('nearest_id') or 'none'}",
            f"- embedder: {record.get('embedding_model', 'unknown')}",
            "",
            "Generated from model output; no player text is included.",
        ]
    )


def prefilled_issue_url(
    record: dict[str, Any],
    *,
    repo: str = ASSET_ISSUE_REPO,
) -> str:
    """Build a human-clickable request from one miss-log record.

    Only model-generated scene text is included.  The hidden marker lets a
    maintainer deduplicate repeated requests later.
    """
    query = urlencode(
        {
            "title": issue_request_title(record),
            "body": issue_request_body(record),
            "labels": ",".join(ASSET_ISSUE_LABELS),
        }
    )
    return f"https://github.com/{repo}/issues/new?{query}"
