import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "recon", Path(__file__).parents[1] / "scripts" / "recon.py"
)
recon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recon)


def test_odds_score():
    assert recon.odds_score('{"1": 2.1, "X": 3.40, "2": 12.5}') == 3
    # not odds: versions, ids, big numbers, timestamps
    assert recon.odds_score('{"v": "1.2.3", "id": 123456, "t": 1700000000.123}') == 0


def test_redact():
    headers = {"Cookie": "a=b", "X-Auth-Token": "t", "Authorization": "x", "Accept": "json"}
    assert recon.redact(headers) == {
        "Cookie": "<redacted>",
        "X-Auth-Token": "<redacted>",
        "Authorization": "<redacted>",
        "Accept": "json",
    }


def test_index(tmp_path):
    out = tmp_path / "book"
    out.mkdir()
    recs = [
        {"file": "001.json", "url": "u1", "method": "GET", "bytes": 2048, "odds_like_numbers": 1},
        {"file": None, "url": "u2", "method": "POST", "bytes": 9_000_000, "odds_like_numbers": 50},
    ]
    recon.write_index(out, recs)
    md = (out / "index.md").read_text()
    assert md.index("u2") < md.index("u1")  # ranked by odds-like values
    assert "(too big)" in md
