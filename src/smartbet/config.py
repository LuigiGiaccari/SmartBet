"""Settings loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    db_path: Path = Path("data/smartbet.db")
    min_ev: float = 0.02
    bankroll: float = 1000.0
    kelly_fraction: float = 0.25
    max_stake_pct: float = 0.02
    max_odds_age_min: int = 5
    request_interval_s: float = 1.0


def _get(name: str, default: str) -> str:
    return os.environ.get(f"SMARTBET_{name}", default)


def load_settings(env_file: str | Path | None = ".env") -> Settings:
    """Read settings; values in the real environment win over the .env file."""
    if env_file is not None:
        load_dotenv(env_file, override=False)
    d = Settings()
    return Settings(
        db_path=Path(_get("DB_PATH", str(d.db_path))),
        min_ev=float(_get("MIN_EV", str(d.min_ev))),
        bankroll=float(_get("BANKROLL", str(d.bankroll))),
        kelly_fraction=float(_get("KELLY_FRACTION", str(d.kelly_fraction))),
        max_stake_pct=float(_get("MAX_STAKE_PCT", str(d.max_stake_pct))),
        max_odds_age_min=int(_get("MAX_ODDS_AGE_MIN", str(d.max_odds_age_min))),
        request_interval_s=float(_get("REQUEST_INTERVAL_S", str(d.request_interval_s))),
    )
