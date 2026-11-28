import pytest

from smartbet.analysis.surebet import best_prices, find_surebet, rounded_stakes, surebet_stakes


def test_best_prices():
    best = best_prices({"a": {"1": 2.0, "2": 1.8}, "b": {"1": 1.9, "2": 2.1}})
    assert (best["1"].bookmaker, best["1"].price) == ("a", 2.0)
    assert (best["2"].bookmaker, best["2"].price) == ("b", 2.1)


def test_find_surebet_two_way():
    sb = find_surebet(
        {"a": {"OVER": 2.10, "UNDER": 1.80}, "b": {"OVER": 1.85, "UNDER": 2.05}}, ["OVER", "UNDER"]
    )
    assert sb is not None
    assert sb.inverse_sum == pytest.approx(1 / 2.10 + 1 / 2.05)
    assert sb.profit_pct == pytest.approx(1 / sb.inverse_sum - 1)
    assert sb.legs["OVER"].bookmaker == "a" and sb.legs["UNDER"].bookmaker == "b"


def test_no_surebet_when_market_efficient_or_incomplete():
    assert find_surebet({"a": {"1": 2.0, "X": 3.2, "2": 3.5}}, ["1", "X", "2"]) is None
    assert find_surebet({"a": {"1": 5.0, "2": 5.0}}, ["1", "X", "2"]) is None


def test_single_book_negative_margin_is_not_a_surebet():
    # 1/2.1 + 1/2.1 < 1, but both legs on one book means bad data, not arbitrage
    assert find_surebet({"a": {"OVER": 2.1, "UNDER": 2.1}}, ["OVER", "UNDER"]) is None
    offers = {"a": {"OVER": 2.1, "UNDER": 2.1}, "b": {"OVER": 1.9, "UNDER": 1.9}}
    assert find_surebet(offers, ["OVER", "UNDER"]) is None


def test_stakes_equalize_returns():
    prices = {"1": 2.5, "X": 3.6, "2": 3.4}
    stakes = surebet_stakes(prices, 100)
    assert sum(stakes.values()) == pytest.approx(100)
    returns = {s: stakes[s] * prices[s] for s in prices}
    assert max(returns.values()) == pytest.approx(min(returns.values()))


def test_rounded_stakes():
    prices = {"OVER": 2.10, "UNDER": 2.05}
    rs = rounded_stakes(prices, 100, step=1, min_stake=2)
    assert all(v == int(v) for v in rs.stakes.values())
    assert rs.total == sum(rs.stakes.values())
    assert rs.min_return == min(rs.stakes[s] * prices[s] for s in prices)
    assert rs.min_profit > 0
