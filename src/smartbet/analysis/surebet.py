"""Surebets (arbitrage): best prices across books whose inverse sum is < 1."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Leg:
    bookmaker: str
    price: float


@dataclass(frozen=True)
class Surebet:
    legs: dict[str, Leg]  # selection -> best leg
    inverse_sum: float

    @property
    def profit_pct(self) -> float:
        """Guaranteed return on total stake, 0.02 = +2%."""
        return 1 / self.inverse_sum - 1


def best_prices(offers: Mapping[str, Mapping[str, float]]) -> dict[str, Leg]:
    """bookmaker -> {selection -> price}  ==>  selection -> best Leg."""
    best: dict[str, Leg] = {}
    for book, prices in offers.items():
        for sel, price in prices.items():
            if sel not in best or price > best[sel].price:
                best[sel] = Leg(book, price)
    return best


def find_surebet(
    offers: Mapping[str, Mapping[str, float]],
    selections: Sequence[str],
    min_profit: float = 0.0,
) -> Surebet | None:
    """Return a surebet if the best prices for ALL selections beat the market.

    Legs must come from at least two bookmakers: a single book with a negative
    margin is not a real opportunity but almost always a parsing error.
    """
    best = best_prices(offers)
    if any(s not in best for s in selections):
        return None
    legs = {s: best[s] for s in selections}
    if len({leg.bookmaker for leg in legs.values()}) < 2:
        return None
    inv = sum(1 / leg.price for leg in legs.values())
    sb = Surebet(legs, inv)
    return sb if inv < 1 and sb.profit_pct > min_profit else None


def surebet_stakes(prices: Mapping[str, float], total: float) -> dict[str, float]:
    """Split `total` so every outcome returns the same amount."""
    inv = sum(1 / p for p in prices.values())
    return {s: total * (1 / p) / inv for s, p in prices.items()}


@dataclass(frozen=True)
class RoundedStakes:
    stakes: dict[str, float]
    total: float
    min_return: float

    @property
    def min_profit(self) -> float:
        return self.min_return - self.total


def rounded_stakes(
    prices: Mapping[str, float],
    total: float,
    step: float = 1.0,
    min_stake: float = 2.0,
) -> RoundedStakes:
    """Stakes rounded to `step` (books often want whole euros, min ~2 EUR).

    Rounding breaks the perfect balance, so the worst-case profit is recomputed.
    """
    exact = surebet_stakes(prices, total)
    stakes = {s: max(min_stake, round(v / step) * step) for s, v in exact.items()}
    returns = [stakes[s] * prices[s] for s in prices]
    return RoundedStakes(stakes, math.fsum(stakes.values()), min(returns))
