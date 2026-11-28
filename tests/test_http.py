import asyncio

import httpx
import pytest

from smartbet.scrapers.http import BlockedError, PoliteClient


def _client(handler, **kw):
    return PoliteClient(
        min_interval=0, jitter=0, backoff=0, transport=httpx.MockTransport(handler), **kw
    )


def test_retries_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json={"ok": True})

    async def go():
        async with _client(handler) as c:
            return await c.get_json("https://example.test/odds")

    assert asyncio.run(go()) == {"ok": True}
    assert len(calls) == 3


def test_gives_up_after_max_retries():
    async def go():
        async with _client(lambda r: httpx.Response(429), max_retries=2) as c:
            await c.get("https://example.test/")

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(go())


def test_403_raises_blocked():
    async def go():
        async with _client(lambda r: httpx.Response(403)) as c:
            await c.get("https://example.test/")

    with pytest.raises(BlockedError):
        asyncio.run(go())


def test_sends_italian_headers():
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, json={})

    async def go():
        async with _client(handler) as c:
            await c.get_json("https://example.test/")

    asyncio.run(go())
    assert seen["accept-language"].startswith("it-IT")
