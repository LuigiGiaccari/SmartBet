"""Team-name normalization: the first step of matching events across books.

"FC Internazionale Milano" -> "internazionale milano"
"A.C. Milan"               -> "milan"
"Atlético Madrid"          -> "atletico madrid"
"Man Utd"                  -> "manchester united"
"""

from __future__ import annotations

import re
import unicodedata

# Tokens that carry no identity. Keep this list conservative: removing a token
# that actually distinguishes two teams creates false matches.
NOISE_TOKENS = frozenset(
    {
        "fc", "ac", "as", "ss", "ssc", "us", "acf", "afc", "cf", "sc", "bc", "cfc",
        "calcio", "club", "football", "futbol", "hotspur",
        "1846", "1898", "1899", "1900", "1904", "1907", "1908", "1909", "1913", "1919",
    }
)  # fmt: skip

# Common abbreviations, expanded so "Man Utd" == "Manchester United".
ABBREVIATIONS = {"utd": "united", "man": "manchester", "st": "saint", "atl": "atletico"}

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalize_team_name(name: str) -> str:
    # Drop dots first so "A.C." becomes "ac" (a noise token) instead of "a c".
    cleaned = _NON_ALNUM.sub(" ", strip_accents(name).lower().replace(".", "")).split()
    cleaned = [ABBREVIATIONS.get(t, t) for t in cleaned]
    kept = [t for t in cleaned if t not in NOISE_TOKENS]
    # Never return an empty name (e.g. a team literally called "AC").
    return " ".join(kept or cleaned)
