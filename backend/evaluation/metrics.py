"""Retrieval metrics. Pure functions, no I/O, covered by tests/test_metrics.py."""

import random
from typing import List, Optional, Sequence, Tuple


def first_relevant_rank(relevance: Sequence[bool]) -> Optional[int]:
    """1-based position of the first correct result, or None if there is none."""
    for rank, is_relevant in enumerate(relevance, start=1):
        if is_relevant:
            return rank
    return None


def recall_at_k(ranks: Sequence[Optional[int]], k: int) -> float:
    """
    Share of questions whose correct passage appears in the top k results.

    Each question has one answer passage, so this equals the hit rate.
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    if not ranks:
        raise ValueError("ranks must not be empty")
    return sum(1 for r in ranks if r is not None and r <= k) / len(ranks)


def mrr(ranks: Sequence[Optional[int]]) -> float:
    """Mean Reciprocal Rank: average of 1/rank, counting a miss as 0."""
    if not ranks:
        raise ValueError("ranks must not be empty")
    return sum(1.0 / r for r in ranks if r is not None) / len(ranks)


def percentile(values: Sequence[float], q: float) -> float:
    """q-th percentile (0-100) with linear interpolation, like numpy's default."""
    if not values:
        raise ValueError("values must not be empty")
    if not 0 <= q <= 100:
        raise ValueError("q must be between 0 and 100")
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def bootstrap_ci(
    values: Sequence[float], samples: int = 10_000, seed: int = 42
) -> Tuple[float, float]:
    """
    95% confidence interval for the mean of per-question values.

    Questions are resampled with replacement. Passing per-question differences
    between two systems gives a paired comparison: if the interval contains 0,
    the test set cannot tell the two systems apart.
    """
    if not values:
        raise ValueError("values must not be empty")
    rng = random.Random(seed)
    n = len(values)
    means: List[float] = [sum(rng.choices(values, k=n)) / n for _ in range(samples)]
    return percentile(means, 2.5), percentile(means, 97.5)
