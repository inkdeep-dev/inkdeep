import re
import unicodedata

MAX_HERO_NAME_LENGTH = 80
MAX_CHOICE_LENGTH = 500


def sanitize_player_text(value: str) -> str:
    """Remove control characters while preserving punctuation and scripts."""
    without_controls = "".join(
        " " if unicodedata.category(character) == "Cc" else character
        for character in value
    )
    return re.sub(r"\s+", " ", without_controls).strip()
