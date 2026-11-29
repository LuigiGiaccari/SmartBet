"""Bookmaker scrapers. Import a module here to register its scrapers."""

from smartbet.scrapers import betfair, demo, goldbet, sisal  # noqa: F401  (registers scrapers)
from smartbet.scrapers.base import REGISTRY, RawEventOdds, RawOdds, Scraper, register


def available_scrapers() -> list[str]:
    return sorted(REGISTRY)


def get_scraper(name: str) -> type[Scraper]:
    try:
        return REGISTRY[name]
    except KeyError:
        raise KeyError(f"unknown scraper {name!r}; available: {available_scrapers()}") from None


__all__ = [
    "REGISTRY",
    "RawEventOdds",
    "RawOdds",
    "Scraper",
    "available_scrapers",
    "get_scraper",
    "register",
]
