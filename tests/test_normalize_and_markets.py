import pytest

from smartbet.markets import Market, market_key, parse_market_key
from smartbet.matching.normalize import normalize_team_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("FC Internazionale Milano", "internazionale milano"),
        ("A.C. Milan", "milan"),
        ("AC Milan", "milan"),
        ("SSC Napoli", "napoli"),
        ("Atlético Madrid", "atletico madrid"),
        ("Tottenham Hotspur", "tottenham"),
        ("Hellas Verona FC", "hellas verona"),
        ("Man Utd", "manchester united"),
        ("AC", "ac"),  # never empty
    ],
)
def test_normalize(raw, expected):
    assert normalize_team_name(raw) == expected


def test_market_keys_roundtrip():
    assert market_key(Market.M1X2) == "1X2"
    assert market_key(Market.OU, 2.5) == "OU_2.5"
    assert parse_market_key("OU_2.5") == (Market.OU, 2.5)
    assert parse_market_key("BTTS") == (Market.BTTS, None)
    with pytest.raises(ValueError):
        market_key(Market.OU)
    with pytest.raises(ValueError):
        market_key(Market.M1X2, 1.5)
