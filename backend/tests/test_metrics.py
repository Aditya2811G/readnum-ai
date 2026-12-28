import pytest

from evaluation.metrics import (
    bootstrap_ci,
    first_relevant_rank,
    mrr,
    percentile,
    recall_at_k,
)


def test_first_relevant_rank():
    assert first_relevant_rank([True, False]) == 1
    assert first_relevant_rank([False, False, True, True]) == 3
    assert first_relevant_rank([False, False]) is None
    assert first_relevant_rank([]) is None


def test_recall_at_k_counts_only_the_top_k():
    ranks = [1, 3, 5, None]
    assert recall_at_k(ranks, 1) == 0.25
    assert recall_at_k(ranks, 3) == 0.5
    assert recall_at_k(ranks, 5) == 0.75


def test_mrr_averages_reciprocal_ranks_and_counts_misses_as_zero():
    assert mrr([1, 2, None, 4]) == pytest.approx((1 + 0.5 + 0 + 0.25) / 4)
    assert mrr([None, None]) == 0


def test_percentile_interpolates():
    assert percentile([4, 1, 3, 2], 50) == 2.5
    assert percentile([10, 20], 95) == pytest.approx(19.5)
    assert percentile([7], 95) == 7


def test_bootstrap_ci_is_reproducible_and_contains_the_mean():
    values = [1.0] * 30 + [0.0] * 30
    low, high = bootstrap_ci(values, samples=2000, seed=1)
    assert (low, high) == bootstrap_ci(values, samples=2000, seed=1)
    assert 0.3 < low < 0.5 < high < 0.7


def test_bootstrap_ci_has_no_width_when_all_values_match():
    assert bootstrap_ci([0.0] * 10, samples=100) == (0.0, 0.0)


@pytest.mark.parametrize(
    "call",
    [
        lambda: recall_at_k([], 5),
        lambda: recall_at_k([1], 0),
        lambda: mrr([]),
        lambda: percentile([], 50),
        lambda: percentile([1], 101),
        lambda: bootstrap_ci([]),
    ],
)
def test_invalid_input_is_rejected(call):
    with pytest.raises(ValueError):
        call()
