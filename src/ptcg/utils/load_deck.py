from __future__ import annotations

import re
from pathlib import Path
from typing import List, Union

from ptcg.core.card import Card
from ptcg.core.card_registry import registry
from ptcg.core.deck import Deck
from ptcg.utils.deck_validation import DECK_ALIASES

PACKAGE_ROOT = Path(__file__).parent.parent
PROJECT_ROOT = Path.cwd()
DECKS_DIR = PACKAGE_ROOT / "decks"

_HEADER_FOOTER_RE = re.compile(
    r"^(?:pok[eé]mon|trainers?|energy|total\s+cards)\b",
    re.IGNORECASE,
)


def _candidate_names(deck_source: Path) -> List[Path]:
    """Return candidate paths/names including backwards-compatible aliases."""
    candidates = [deck_source]
    stem = deck_source.stem
    if stem in DECK_ALIASES:
        aliased_stem = DECK_ALIASES[stem]
        aliased = deck_source.with_name(aliased_stem + deck_source.suffix)
        candidates.append(aliased)
    return candidates


def _resolve_deck_path(deck_source) -> Path:
    """
    Resolve deck file path with intelligent search.

    Search order:
    1. If absolute path exists, use it directly (also checking alias if in DECKS_DIR)
    2. Search in src/ptcg/decks/
    3. Search in project root

    For each location, try both with and without .txt extension, and resolve
    known backwards-compatible deck aliases (e.g. ``gardevori_ex`` -> ``gardevoir_ex``).

    Args:
        deck_source: Deck file name or path

    Returns:
        Path to the deck file

    Raises:
        FileNotFoundError: If deck file cannot be found
    """
    deck_path = Path(deck_source)

    # If it's already an absolute path, check exact path and alias
    if deck_path.is_absolute():
        for candidate in _candidate_names(deck_path):
            if candidate.exists():
                return candidate
        raise FileNotFoundError(f"Deck file not found: {deck_path}")

    # List of paths to search in order
    search_paths = [DECKS_DIR, PROJECT_ROOT]

    for candidate_rel in _candidate_names(deck_path):
        for search_dir in search_paths:
            candidate = search_dir / candidate_rel
            if candidate.exists():
                return candidate

            if not candidate_rel.suffix:
                candidate_with_txt = candidate.with_suffix(".txt")
                if candidate_with_txt.exists():
                    return candidate_with_txt

    raise FileNotFoundError(
        f"Deck file not found: '{deck_path}'. Searched in: {DECKS_DIR} and {PROJECT_ROOT}"
    )


def _is_ignorable_line(line: str) -> bool:
    """Return True if a decklist line is blank, a comment, or a PTCGL header/footer."""
    if not line or line.startswith("#"):
        return True
    if not line[0].isdigit():
        if ":" in line:
            return True
        if _HEADER_FOOTER_RE.match(line):
            return True
    return False


def load_deck(deck_source: Union[str, Path, List[str]]) -> Deck:
    """
    Load a deck from file or list of lines.

    Supports PTCGL decklist exports including section headers/footers
    (``Pokémon: ...``, ``Trainer: ...``, ``Energy: ...``, ``Total Cards: ...``),
    Basic Energy aliases (e.g. ``7 Basic {R} Energy Energy 10``), and
    same-name Trainer reprint fallbacks.

    All parse/resolution errors are collected and raised together in a single
    ``ValueError``.

    Args:
        deck_source: Either a file path/name, or a list of deck lines

    Returns:
        Deck object containing the loaded cards

    Raises:
        TypeError: If deck_source is not str, Path, or list
        ValueError: If any card lines are invalid or unresolved
        FileNotFoundError: If deck file cannot be found
    """
    cards: List[Card] = []
    errors: List[str] = []

    if isinstance(deck_source, (str, Path)):
        deck_path = _resolve_deck_path(str(deck_source))
        with open(deck_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    elif isinstance(deck_source, list):
        lines = deck_source
    else:
        raise TypeError("deck_source must be str, Path, or list")

    for line_num, raw_line in enumerate(lines, 1):
        line = raw_line.strip()

        if _is_ignorable_line(line):
            continue

        parts = line.split()
        if len(parts) < 4:
            errors.append(
                f"Line {line_num}: Invalid format. Expected: <count> <card_name> <set> <number>"
            )
            continue

        try:
            count = int(parts[0])
        except ValueError:
            errors.append(f"Line {line_num}: Invalid count '{parts[0]}'")
            continue

        if count <= 0:
            errors.append(f"Line {line_num}: Count must be positive (got {count})")
            continue

        card_name = " ".join(parts[1:-2])
        set_name = parts[-2]
        raw_number = parts[-1]
        number = raw_number.zfill(3) if raw_number.isdigit() else raw_number

        card_class, _alias_note = registry.resolve(set_name, number, card_name=card_name)
        if card_class is None:
            errors.append(
                f"Line {line_num}: Card not found: {card_name} ({set_name} {number})"
            )
            continue

        for _ in range(count):
            cards.append(card_class())

    if errors:
        if len(errors) == 1:
            raise ValueError(errors[0])
        header = f"Failed to load deck ({len(errors)} error(s)):\n"
        raise ValueError(header + "\n".join(f"  - {err}" for err in errors))

    return Deck(cards)
