"""Stake sizing for value bets."""

from __future__ import annotations


def kelly_fraction(prob: float, price: float) -> float:
    """Full-Kelly share of bankroll: (p*o - 1) / (o - 1); 0 if no edge."""
    if price <= 1.0:
        raise ValueError(f"decimal odds must be > 1.0: {price}")
    if not 0 <= prob <= 1:
        raise ValueError(f"probability must be in [0, 1]: {prob}")
    return max(0.0, (prob * price - 1) / (price - 1))


def suggested_stake(
    prob: float,
    price: float,
    bankroll: float,
    fraction: float = 0.25,
    cap_pct: float = 0.02,
) -> float:
    """Fractional Kelly stake, capped at `cap_pct` of bankroll, rounded to cents."""
    stake = bankroll * kelly_fraction(prob, price) * fraction
    return round(min(stake, bankroll * cap_pct), 2)
