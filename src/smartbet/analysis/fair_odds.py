"""Turning a bookmaker's odds into "fair" probabilities by removing its margin.

Input is always the full set of decimal odds of a *complete* market
(e.g. 1, X, 2), in a consistent order.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence


def _check(prices: Sequence[float]) -> None:
    if len(prices) < 2:
        raise ValueError("need at least two outcomes")
    if any(p <= 1.0 for p in prices):
        raise ValueError(f"decimal odds must be > 1.0: {prices}")


def implied_probs(prices: Sequence[float]) -> list[float]:
    _check(prices)
    return [1 / p for p in prices]


def overround(prices: Sequence[float]) -> float:
    """Bookmaker margin: 0.05 means the implied probabilities sum to 105%."""
    return sum(implied_probs(prices)) - 1


def fair_probs_multiplicative(prices: Sequence[float]) -> list[float]:
    """Scale implied probabilities so they sum to 1 (simple, standard)."""
    imp = implied_probs(prices)
    total = sum(imp)
    return [p / total for p in imp]


def fair_probs_power(prices: Sequence[float], tol: float = 1e-12) -> list[float]:
    """Find k so that sum((1/o_i)^k) == 1.

    Puts more of the margin on longshots than the multiplicative method,
    which usually matches reality better (favourite-longshot bias).
    """
    imp = implied_probs(prices)

    def f(k: float) -> float:
        return sum(p**k for p in imp) - 1

    # f is strictly decreasing in k since every p < 1.
    lo, hi = 0.01, 1.0
    while f(hi) > 0:
        hi *= 2
    while f(lo) < 0:
        lo /= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    k = (lo + hi) / 2
    probs = [p**k for p in imp]
    total = sum(probs)
    return [p / total for p in probs]


METHODS: dict[str, Callable[[Sequence[float]], list[float]]] = {
    "multiplicative": fair_probs_multiplicative,
    "power": fair_probs_power,
}


def fair_probs(prices: Sequence[float], method: str = "multiplicative") -> list[float]:
    try:
        return METHODS[method](prices)
    except KeyError:
        raise ValueError(f"unknown method {method!r}; use one of {sorted(METHODS)}") from None


def to_odds(prob: float) -> float:
    if not 0 < prob <= 1:
        raise ValueError(f"probability must be in (0, 1]: {prob}")
    return 1 / prob
