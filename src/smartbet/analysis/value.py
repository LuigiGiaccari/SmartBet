"""Value bets: a bookmaker's price is higher than the fair price."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from smartbet.analysis.fair_odds import fair_probs


@dataclass(frozen=True)
class ValueBet:
    selection: str
    bookmaker: str
    price: float
    fair_prob: float
    ev: float  # expected profit per 1 unit staked, 0.03 = +3%

    @property
    def fair_price(self) -> float:
        return 1 / self.fair_prob


def expected_value(price: float, fair_prob: float) -> float:
    return fair_prob * price - 1


def find_value_bets(
    reference: Mapping[str, float],
    offers: Mapping[str, Mapping[str, float]],
    min_ev: float = 0.02,
    method: str = "multiplicative",
) -> list[ValueBet]:
    """Compare each bookmaker's prices with the reference's fair probabilities.

    reference: selection -> price at the sharp book, for ALL selections of a
               complete market (e.g. {"1": 2.1, "X": 3.4, "2": 3.8}).
    offers:    bookmaker -> {selection -> price}; may be partial.
    Returns value bets sorted by EV, best first.
    """
    sels = list(reference)
    probs = dict(zip(sels, fair_probs([reference[s] for s in sels], method), strict=True))
    found = []
    for book, prices in offers.items():
        for sel, price in prices.items():
            if sel not in probs:
                raise ValueError(f"selection {sel!r} not in reference market {sels}")
            ev = expected_value(price, probs[sel])
            if ev >= min_ev:
                found.append(ValueBet(sel, book, price, probs[sel], ev))
    return sorted(found, key=lambda v: v.ev, reverse=True)
