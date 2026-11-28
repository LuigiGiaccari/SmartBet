"""Scraper interface shared by every bookmaker.

A scraper has two halves:

* ``fetch()``  - network I/O, returns parsed events. Hard to test.
* ``parse()``  - a PURE function from the bookmaker's raw payload (usually the
  JSON returned by its hidden API) to ``RawEventOdds``. Tested against real
  responses saved in ``tests/fixtures/<bookmaker>/``.

Keep all bookmaker-specific knowledge (URLs, market codes, quirks) inside the
bookmaker's own module.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from smartbet.config import Settings
from smartbet.markets import MARKETS_WITH_LINE, Market, validate_selection


@dataclass(frozen=True)
class RawOdds:
    market: Market
    selection: str
    price: float
    line: float | None = None

    def __post_init__(self) -> None:
        validate_selection(self.market, self.selection)
        if self.price <= 1.0:
            raise ValueError(f"decimal odds must be > 1.0, got {self.price}")
        if (self.market in MARKETS_WITH_LINE) != (self.line is not None):
            raise ValueError(f"line mismatch for market {self.market}: {self.line}")


@dataclass
class RawEventOdds:
    """One event as seen by one bookmaker, with names exactly as the site writes them."""

    bookmaker: str
    external_id: str
    competition: str
    home: str
    away: str
    kickoff_utc: datetime
    odds: list[RawOdds] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.kickoff_utc.tzinfo is None:
            raise ValueError("kickoff_utc must be timezone-aware")


class Scraper(ABC):
    name: ClassVar[str]
    is_reference: ClassVar[bool] = False  # True for sharp books used as "fair price"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()

    @abstractmethod
    async def fetch(self) -> list[RawEventOdds]:
        """Download and parse all supported events."""

    @abstractmethod
    def parse(self, payload: Any) -> list[RawEventOdds]:
        """Convert a raw payload into events. Must not do any I/O."""


REGISTRY: dict[str, type[Scraper]] = {}


def register(cls: type[Scraper]) -> type[Scraper]:
    """Class decorator: make a scraper available by name to the CLI/dashboard."""
    if cls.name in REGISTRY:
        raise ValueError(f"duplicate scraper name {cls.name!r}")
    REGISTRY[cls.name] = cls
    return cls
