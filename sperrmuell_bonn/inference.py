"""Conservative inference for 2027 segments without a registered portal address.

Only exact 2026 Sperrmüll date triples shared by many independently resolved
2027 segments are eligible. Conflicting 2027 results are never inferred.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable


def infer_missing_dates(
    jobs: Iterable[tuple[str, dict, dict]],
    cache: dict[str, list[str] | None],
    *,
    min_peers: int = 20,
) -> dict[str, list[str]]:
    """Map unresolved segment keys to 2027 dates when their 2026 signature is unambiguous.

    Jobs entries are (cache_key, street, segment). Successful portal results
    are grouped by the exact sorted 2026 Sperrmüll date triple. A missing
    segment is inferred only if every successful peer in that group agrees on
    one 2027 date list and at least min_peers independent segments support it.
    """
    if min_peers < 1:
        raise ValueError("min_peers must be positive")

    evidence: dict[tuple[str, ...], Counter[tuple[str, ...]]] = {}
    for key, _street, segment in jobs:
        dates = cache.get(key)
        if not dates:
            continue
        signature = tuple(sorted(segment.get("dates", [])))
        if not signature:
            continue
        evidence.setdefault(signature, Counter())[tuple(sorted(dates))] += 1

    inferred: dict[str, list[str]] = {}
    for key, _street, segment in jobs:
        if cache.get(key):
            continue
        signature = tuple(sorted(segment.get("dates", [])))
        variants = evidence.get(signature)
        if not variants or len(variants) != 1:
            continue
        dates, peers = next(iter(variants.items()))
        if peers >= min_peers:
            inferred[key] = list(dates)
    return inferred
