import pytest

from smartbet.analysis.staking import kelly_fraction, suggested_stake
from smartbet.analysis.value import expected_value, find_value_bets


def test_expected_value():
    assert expected_value(2.2, 0.5) == pytest.approx(0.10)
    assert expected_value(1.8, 0.5) == pytest.approx(-0.10)


def test_find_value_bets_flags_only_above_threshold_sorted():
    reference = {"1": 2.0, "X": 4.0, "2": 4.0}  # no margin: 0.5 / 0.25 / 0.25
    offers = {
        "book_a": {"1": 2.10, "X": 3.9},  # +5%, -2.5%
        "book_b": {"2": 4.50},  # +12.5%
        "book_c": {"1": 2.03},  # +1.5%, below threshold
    }
    bets = find_value_bets(reference, offers, min_ev=0.02)
    assert [(b.bookmaker, b.selection) for b in bets] == [("book_b", "2"), ("book_a", "1")]
    assert bets[0].ev == pytest.approx(0.125)
    assert bets[0].fair_price == pytest.approx(4.0)


def test_find_value_bets_rejects_unknown_selection():
    with pytest.raises(ValueError):
        find_value_bets({"1": 2.0, "2": 2.0}, {"b": {"X": 3.0}})


def test_kelly():
    assert kelly_fraction(0.5, 2.2) == pytest.approx(0.1 / 1.2)
    assert kelly_fraction(0.5, 1.8) == 0.0


def test_suggested_stake_fraction_and_cap():
    # full Kelly 8.33% -> quarter 2.08% -> capped at 2% of 1000
    assert suggested_stake(0.5, 2.2, 1000, fraction=0.25, cap_pct=0.02) == 20.0
    assert suggested_stake(0.5, 2.2, 1000, fraction=0.1, cap_pct=0.05) == pytest.approx(8.33)
    assert suggested_stake(0.4, 2.0, 1000) == 0.0
