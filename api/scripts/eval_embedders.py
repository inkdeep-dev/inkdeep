"""Calibrate the image-match threshold and margin with labelled scene pairs.

The runtime matcher accepts a scene only when the best cosine score clears
``threshold`` *and* beats the runner-up by ``margin``.  Those numbers are easy
to set badly: too low and unrelated floors share art, too high and the library
never matches.  This script measures them against a small hand-written set of
paraphrase groups, so a change to the embedder or the prompts can be re-checked
offline.

Each group is one scene written several ways.  Pairs inside a group are
positives (they should match); pairs across groups are negatives (they must
not).  With a non-empty library the script also reports what the runtime would
pick for every description.

This is a development tool.  It never touches the API, the miss log, or the
committed index.

Usage (from ``api/``):

    uv run --extra images python scripts/eval_embedders.py
    uv run --extra images python scripts/eval_embedders.py --allow-download
    uv run python scripts/eval_embedders.py --hash
    uv run python scripts/eval_embedders.py --json

``--hash`` uses the deterministic bag-of-words embedder, so it needs no model
and downloads nothing; its numbers only prove the wiring, not real quality.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from agent.settings import (  # noqa: E402
    DEFAULT_IMAGE_EMBEDDING_DIMENSIONS,
    DEFAULT_IMAGE_EMBEDDING_MODEL,
    DEFAULT_IMAGE_EMBEDDINGS_PATH,
    DEFAULT_IMAGE_LIBRARY_PATH,
    DEFAULT_IMAGE_MATCH_MARGIN,
    DEFAULT_IMAGE_MATCH_THRESHOLD,
)
from game.images import (  # noqa: E402
    Embedder,
    FastEmbedEmbedder,
    HashEmbedder,
    ImageEmbeddings,
    ImageLibrary,
    ImageLibraryError,
    cosine_similarity,
    normalize_vector,
)

# Each group is one scene described several ways.  Keep the wording close to
# what the dungeon master actually emits: one or two sentences, concrete
# nouns, no names or numbers that only fit a single run.
SCENE_GROUPS: dict[str, tuple[str, ...]] = {
    "flooded-stair": (
        "Drowned bells begin to toll beneath the flooded stair.",
        "A staircase disappears into black water as bells ring far below.",
        "Flooded stone steps descend under the slow clang of sunken bells.",
    ),
    "rusted-bridge": (
        "A rusted bridge groans above a bottomless chasm.",
        "An old iron bridge spans a chasm with no visible bottom.",
        "Rusted cables and planks shake over a dark, endless drop.",
    ),
    "stone-sentinel": (
        "A stone sentinel wakes and blocks the only archway.",
        "A carved guardian of grey rock rises to bar the arch.",
        "An ancient statue steps off its plinth and guards the door.",
    ),
    "ash-wyrm": (
        "An ash wyrm uncoils from the chimney of a burnt lighthouse.",
        "A pale dragon of cinders slides out of a ruined lighthouse tower.",
        "Smoke and scales pour from the chimney of a charred beacon.",
    ),
    "mirror-market": (
        "A market of mirrors sells back the memories it borrows.",
        "Stalls lined with mirrors trade in stolen recollections.",
        "Glass vendors hawk reflections and the memories trapped inside.",
    ),
    "blind-ferryman": (
        "A blind ferryman waits in a boat that has no oars.",
        "An eyeless boatman sits in an oarless skiff on still water.",
        "A sightless figure waits to row a boat with no oars.",
    ),
    "frozen-throne": (
        "A frozen throne room cracks under the weight of an unseen king.",
        "Ice splits across a throne hall where no ruler sits.",
        "A cold, empty throne strains under frost and invisible footsteps.",
    ),
    "spider-library": (
        "Webbed shelves sag in a library where spiders keep the books.",
        "Spiders tend the shelves of a collapsed, dust-choked archive.",
        "Silk binds the books of an abandoned library crawling with spiders.",
    ),
    "lava-forge": (
        "A forge hangs above a lava channel, its anvil still warm.",
        "Molten rock lights a blacksmith's anvil suspended over a lava flow.",
        "Heat rises from a lava river beneath an abandoned forge.",
    ),
    "moon-graveyard": (
        "Gravestones lean under a moon that never sets.",
        "A cemetery of crooked stones sits beneath a hanging full moon.",
        "Moonlight falls on rows of tilted graves in a silent yard.",
    ),
}


@dataclass(frozen=True)
class PairStats:
    count: int
    minimum: float
    p10: float
    median: float
    p90: float
    maximum: float
    mean: float


@dataclass(frozen=True)
class ThresholdSweep:
    threshold: float
    precision: float
    recall: float
    f1: float
    accuracy: float


@dataclass(frozen=True)
class LibraryPick:
    description: str
    best_id: str | None
    best_score: float
    runner_up_score: float
    margin: float
    accepted: bool


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_IMAGE_EMBEDDING_MODEL)
    parser.add_argument(
        "--dimensions", type=int, default=DEFAULT_IMAGE_EMBEDDING_DIMENSIONS
    )
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Fetch the embedding model if it is not cached.",
    )
    parser.add_argument(
        "--hash",
        action="store_true",
        help="Use the deterministic hash embedder (no model, no download).",
    )
    parser.add_argument("--library", default=DEFAULT_IMAGE_LIBRARY_PATH)
    parser.add_argument("--embeddings", default=DEFAULT_IMAGE_EMBEDDINGS_PATH)
    parser.add_argument("--threshold", type=float, default=DEFAULT_IMAGE_MATCH_THRESHOLD)
    parser.add_argument("--margin", type=float, default=DEFAULT_IMAGE_MATCH_MARGIN)
    parser.add_argument("--json", action="store_true", help="Print a JSON report.")
    return parser.parse_args(argv)


def build_embedder(args: argparse.Namespace) -> Embedder:
    if args.hash:
        return HashEmbedder(dimensions=256)
    return FastEmbedEmbedder(
        args.model,
        dimensions=args.dimensions,
        cache_dir=args.cache_dir,
        local_files_only=not args.allow_download,
    )


def percentile(values: list[float], fraction: float) -> float:
    """Linear-interpolated percentile; small lists make this exact enough."""
    if not values:
        return 0.0
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def summarize(values: list[float]) -> PairStats:
    return PairStats(
        count=len(values),
        minimum=min(values) if values else 0.0,
        p10=percentile(values, 0.10),
        median=percentile(values, 0.5),
        p90=percentile(values, 0.90),
        maximum=max(values) if values else 0.0,
        mean=sum(values) / len(values) if values else 0.0,
    )


def score_pairs(vectors: dict[str, list[float]]) -> tuple[list[float], list[float]]:
    """Return (positive, negative) cosine scores for every cross pair."""
    keys = list(vectors)
    group_of = {text: group for group, texts in SCENE_GROUPS.items() for text in texts}
    positives: list[float] = []
    negatives: list[float] = []
    for index, left in enumerate(keys):
        for right in keys[index + 1 :]:
            score = cosine_similarity(vectors[left], vectors[right])
            if group_of[left] == group_of[right]:
                positives.append(score)
            else:
                negatives.append(score)
    return positives, negatives


def suggest_threshold(positive: PairStats, negative: PairStats) -> float | None:
    """Midpoint between the worst positive and the best negative, if they split."""
    if positive.minimum <= negative.maximum:
        return None
    return round((positive.minimum + negative.maximum) / 2.0, 3)


def sweep_thresholds(
    positives: list[float],
    negatives: list[float],
    *,
    low: float = 0.30,
    high: float = 0.85,
    step: float = 0.01,
) -> list[ThresholdSweep]:
    """Score every candidate threshold on the labelled pairs.

    This ignores the margin on purpose: it answers "is this score a match at
    all", which is what the threshold decides once the runner-up is far away.
    """
    sweeps: list[ThresholdSweep] = []
    candidate = low
    while candidate <= high + 1e-9:
        true_positive = sum(1 for score in positives if score >= candidate)
        false_positive = sum(1 for score in negatives if score >= candidate)
        true_negative = len(negatives) - false_positive
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = true_positive / len(positives) if positives else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        total = len(positives) + len(negatives)
        accuracy = (true_positive + true_negative) / total if total else 0.0
        sweeps.append(
            ThresholdSweep(
                threshold=round(candidate, 2),
                precision=round(precision, 4),
                recall=round(recall, 4),
                f1=round(f1, 4),
                accuracy=round(accuracy, 4),
            )
        )
        candidate += step
    return sweeps


def evaluate_library(
    vectors: dict[str, list[float]],
    library: ImageLibrary,
    embeddings: ImageEmbeddings,
    *,
    threshold: float,
    margin: float,
) -> list[LibraryPick]:
    if not library.entries:
        return []
    embeddings.validate_against(library)
    asset_vectors = {
        asset_id: normalize_vector(vector)
        for asset_id, vector in embeddings.vectors.items()
    }
    picks: list[LibraryPick] = []
    for text, vector in vectors.items():
        scored = sorted(
            (
                (cosine_similarity(vector, asset_vector), asset_id)
                for asset_id, asset_vector in asset_vectors.items()
            ),
            key=lambda item: (-item[0], item[1]),
        )
        best_score, best_id = scored[0]
        runner_up = scored[1][0] if len(scored) > 1 else 0.0
        gap = best_score - runner_up
        picks.append(
            LibraryPick(
                description=text,
                best_id=best_id,
                best_score=round(best_score, 4),
                runner_up_score=round(runner_up, 4),
                margin=round(gap, 4),
                accepted=best_score >= threshold and gap >= margin,
            )
        )
    return picks


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    embedder = build_embedder(args)
    descriptions = [text for texts in SCENE_GROUPS.values() for text in texts]
    vectors = {
        text: normalize_vector(vector)
        for text, vector in zip(descriptions, embedder.embed(descriptions))
    }

    positives, negatives = score_pairs(vectors)
    positive_stats = summarize(positives)
    negative_stats = summarize(negatives)
    suggested = suggest_threshold(positive_stats, negative_stats)
    sweeps = sweep_thresholds(positives, negatives)
    best_f1 = max(sweeps, key=lambda sweep: (sweep.f1, sweep.threshold))
    at_active = min(
        sweeps, key=lambda sweep: abs(sweep.threshold - args.threshold)
    )

    library = ImageLibrary.load(Path(args.library))
    embeddings = ImageEmbeddings.load(Path(args.embeddings))
    picks = evaluate_library(
        vectors,
        library,
        embeddings,
        threshold=args.threshold,
        margin=args.margin,
    )

    report = {
        "embedder": embedder.name,
        "dimensions": embedder.dimensions,
        "groups": len(SCENE_GROUPS),
        "descriptions": len(descriptions),
        "positive": asdict(positive_stats),
        "negative": asdict(negative_stats),
        "separation": round(positive_stats.minimum - negative_stats.maximum, 4),
        "suggested_threshold": suggested,
        "best_f1_threshold": asdict(best_f1),
        "active_threshold": asdict(at_active),
        "threshold": args.threshold,
        "margin": args.margin,
        "library_entries": len(library.entries),
        "library_picks": [asdict(pick) for pick in picks],
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print(f"embedder   {embedder.name} ({embedder.dimensions} dims)")
    print(f"corpus     {len(SCENE_GROUPS)} scenes, {len(descriptions)} descriptions")
    print()
    print(f"same-scene pairs   n={positive_stats.count:<4} "
          f"min={positive_stats.minimum:.3f} median={positive_stats.median:.3f} "
          f"max={positive_stats.maximum:.3f}")
    print(f"other-scene pairs  n={negative_stats.count:<4} "
          f"min={negative_stats.minimum:.3f} median={negative_stats.median:.3f} "
          f"max={negative_stats.maximum:.3f}")
    if suggested is None:
        print(
            "overlap            worst same-scene pair is not above the best "
            "other-scene pair; no single threshold separates them"
        )
    else:
        print(
            f"separation         {positive_stats.minimum - negative_stats.maximum:+.3f}"
            f"  -> suggested threshold {suggested:.3f}"
        )
    print(f"active settings    threshold={args.threshold} margin={args.margin}")
    print(
        f"at threshold {at_active.threshold:.2f}   "
        f"precision={at_active.precision:.3f} recall={at_active.recall:.3f} "
        f"f1={at_active.f1:.3f} accuracy={at_active.accuracy:.3f}"
    )
    print(
        f"best f1 threshold {best_f1.threshold:.2f}   "
        f"precision={best_f1.precision:.3f} recall={best_f1.recall:.3f} "
        f"f1={best_f1.f1:.3f} accuracy={best_f1.accuracy:.3f}"
    )

    if not library.entries:
        print()
        print(
            "library is empty, so no runtime picks to check. Run "
            "scripts/bootstrap_images.py first."
        )
        return 0

    accepted = [pick for pick in picks if pick.accepted]
    print()
    print(f"library            {len(library.entries)} entries")
    print(f"eval hits          {len(accepted)}/{len(picks)} descriptions accepted")
    for pick in picks:
        mark = "+" if pick.accepted else "-"
        print(
            f"  {mark} {pick.best_score:.3f} (margin {pick.margin:+.3f}) "
            f"{pick.best_id or '-'}  {pick.description}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ImageLibraryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
