"""Rebuild the committed embedding index for the scene library.

Run this after editing ``game/data/image_library.json``. The index records the
embedder name, dimensions, and a checksum of the library, so a stale or
mismatched index is rejected at startup instead of producing bad matches.

Usage (from ``api/``):

    uv run --extra images python scripts/build_image_embeddings.py
    uv run --extra images python scripts/build_image_embeddings.py --allow-download

``--allow-download`` fetches the model once. Without it the script only uses a
cached model, which is what CI and the Docker build need.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow ``uv run python scripts/...`` from the api directory.
API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from agent.settings import (  # noqa: E402
    DEFAULT_IMAGE_EMBEDDING_DIMENSIONS,
    DEFAULT_IMAGE_EMBEDDING_MODEL,
    DEFAULT_IMAGE_EMBEDDINGS_PATH,
    DEFAULT_IMAGE_LIBRARY_PATH,
)
from game.images import (  # noqa: E402
    FastEmbedEmbedder,
    ImageLibrary,
    embed_library,
    write_embeddings,
)

REPO_ROOT = API_DIR.parent
DEFAULT_IMAGES_ROOT = REPO_ROOT / "web" / "public" / "images"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", default=DEFAULT_IMAGE_LIBRARY_PATH)
    parser.add_argument("--embeddings", default=DEFAULT_IMAGE_EMBEDDINGS_PATH)
    parser.add_argument("--model", default=DEFAULT_IMAGE_EMBEDDING_MODEL)
    parser.add_argument(
        "--dimensions", type=int, default=DEFAULT_IMAGE_EMBEDDING_DIMENSIONS
    )
    parser.add_argument(
        "--images-root",
        default=str(DEFAULT_IMAGES_ROOT),
        help="Verify asset files and checksums under this root.",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="Model cache directory; defaults to the fastembed cache.",
    )
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Allow fetching the model if it is not cached. Off by default.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    library = ImageLibrary.load(args.library, images_root=args.images_root)
    if not library.entries:
        print("The library is empty; writing an empty index.")

    embedder = FastEmbedEmbedder(
        args.model,
        dimensions=args.dimensions,
        cache_dir=args.cache_dir,
        local_files_only=not args.allow_download,
    )
    embeddings = embed_library(library, embedder)
    write_embeddings(args.embeddings, embeddings)
    print(
        f"Wrote {len(embeddings.vectors)} vectors "
        f"({embeddings.model}, {embeddings.dimensions} dims) to {args.embeddings}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
