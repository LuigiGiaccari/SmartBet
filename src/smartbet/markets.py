"""Canonical markets and selections.

Every scraper maps the bookmaker's own market codes to these, so that odds
from different sources can be compared.

Market keys stored in the DB include the line when there is one:
``"1X2"``, ``"BTTS"``, ``"OU_2.5"``.
"""

from __future__ import annotations

from enum import StrEnum


class Market(StrEnum):
    M1X2 = "1X2"  # Esito finale
    OU = "OU"  # Under/Over (needs a line, e.g. 2.5)
    BTTS = "BTTS"  # Goal/NoGoal (GG/NG)
    DC = "DC"  # Doppia chance


SELECTIONS: dict[Market, tuple[str, ...]] = {
    Market.M1X2: ("1", "X", "2"),
    Market.OU: ("UNDER", "OVER"),
    Market.BTTS: ("YES", "NO"),
    Market.DC: ("1X", "12", "X2"),
}

# Markets whose selections are mutually exclusive and exhaustive, i.e. their
# true probabilities sum to 1. Only these can be used for margin removal and
# surebets. Double chance overlaps (1X and 12 both win on a home win).
COMPLETE_MARKETS = frozenset({Market.M1X2, Market.OU, Market.BTTS})

MARKETS_WITH_LINE = frozenset({Market.OU})


def market_key(market: Market, line: float | None = None) -> str:
    if market in MARKETS_WITH_LINE:
        if line is None:
            raise ValueError(f"market {market} needs a line")
        return f"{market}_{line:g}"
    if line is not None:
        raise ValueError(f"market {market} does not take a line")
    return str(market)


def parse_market_key(key: str) -> tuple[Market, float | None]:
    if "_" in key:
        name, line = key.split("_", 1)
        return Market(name), float(line)
    return Market(key), None


def validate_selection(market: Market, selection: str) -> None:
    if selection not in SELECTIONS[market]:
        raise ValueError(f"invalid selection {selection!r} for market {market}")
