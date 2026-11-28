import pytest

from smartbet.analysis.fair_odds import (
    fair_probs,
    fair_probs_multiplicative,
    fair_probs_power,
    implied_probs,
    overround,
    to_odds,
)


def test_overround():
    assert overround([2.0, 2.0]) == pytest.approx(0.0)
    assert overround([1.90, 1.90]) == pytest.approx(2 / 1.9 - 1)


def test_multiplicative_sums_to_one_and_keeps_ratios():
    prices = [2.10, 3.40, 3.75]
    probs = fair_probs_multiplicative(prices)
    assert sum(probs) == pytest.approx(1.0)
    imp = implied_probs(prices)
    assert probs[0] / probs[1] == pytest.approx(imp[0] / imp[1])


def test_power_sums_to_one_and_penalizes_longshot_more():
    prices = [1.30, 5.50, 10.0]
    mult = fair_probs_multiplicative(prices)
    power = fair_probs_power(prices)
    assert sum(power) == pytest.approx(1.0)
    # power method moves probability from the longshot to the favourite
    assert power[0] > mult[0]
    assert power[2] < mult[2]


def test_no_margin_is_identity():
    for method in ("multiplicative", "power"):
        assert fair_probs([2.0, 2.0], method) == pytest.approx([0.5, 0.5])


def test_invalid_inputs():
    with pytest.raises(ValueError):
        implied_probs([1.0, 2.0])
    with pytest.raises(ValueError):
        implied_probs([2.0])
    with pytest.raises(ValueError):
        fair_probs([2.0, 2.0], "nope")
    assert to_odds(0.25) == pytest.approx(4.0)
