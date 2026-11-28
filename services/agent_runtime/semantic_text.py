"""Small, bounded text helpers for contract-grounded semantic normalization."""

from __future__ import annotations

import re
from typing import Any


def registered_entity_span(spec: dict[str, Any], customer_text: str) -> str | None:
    """Extract one literal entity span using patterns declared by OCCF."""
    patterns = spec.get("patterns", [])
    maximum = spec.get("max_length", 80)
    if not isinstance(patterns, list) or not isinstance(maximum, int):
        return None
    for pattern in patterns:
        try:
            match = re.search(str(pattern), customer_text, re.IGNORECASE)
        except re.error:
            continue
        if not match or not match.lastindex:
            continue
        candidate = match.group(1).strip(" \t\r\n.,;:!?\"'")
        candidate = re.sub(r"^(?:my|the|a|an)\s+", "", candidate, flags=re.IGNORECASE).strip()
        if not candidate or len(candidate) > maximum:
            continue
        if candidate.casefold() in {"it", "that", "them", "everything", "all"}:
            continue
        return candidate
    return None


def _levenshtein_distance(left: str, right: str) -> int:
    """Return edit distance for two short normalized words."""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for row, left_char in enumerate(left, start=1):
        current = [row]
        for column, right_char in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def is_single_typo_variant(proposed: str, literal_customer_text: str) -> bool:
    """Accept only a one-edit spelling correction of one extracted customer token.

    This is not fuzzy merchant search. The proposed normalized value must be one
    token, the registered extractor must provide the exact customer token, and
    at most one insertion/deletion/substitution is accepted.
    """
    proposed_tokens = re.findall(r"[a-z0-9]+", str(proposed or "").casefold())
    literal_tokens = re.findall(r"[a-z0-9]+", str(literal_customer_text or "").casefold())
    if len(proposed_tokens) != 1 or len(literal_tokens) != 1:
        return False
    proposed_word, literal_word = proposed_tokens[0], literal_tokens[0]
    if not proposed_word or not literal_word or proposed_word == literal_word:
        return proposed_word == literal_word and bool(proposed_word)
    if min(len(proposed_word), len(literal_word)) < 4:
        return False
    return _levenshtein_distance(proposed_word, literal_word) == 1
