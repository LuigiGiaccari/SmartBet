"""Polite async HTTP client shared by scrapers: rate limit, retries, sane headers."""

from __future__ import annotations

import asyncio
import random
import time
from typing import Any

import httpx

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}

RETRY_STATUSES = {429, 500, 502, 503, 504}


class BlockedError(RuntimeError):
    """The site refused us (403). Don't hammer it: stop and investigate."""


class PoliteClient:
    def __init__(
        self,
        min_interval: float = 1.0,
        jitter: float = 0.5,
        max_retries: int = 3,
        backoff: float = 2.0,
        timeout: float = 15.0,
        headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.min_interval = min_interval
        self.jitter = jitter
        self.max_retries = max_retries
        self.backoff = backoff
        self._client = httpx.AsyncClient(
            headers={**DEFAULT_HEADERS, **(headers or {})},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def __aenter__(self) -> PoliteClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _wait_turn(self) -> None:
        async with self._lock:
            delay = self.min_interval + random.uniform(0, self.jitter) if self.min_interval else 0
            wait = self._last + delay - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.monotonic()

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            last = attempt == self.max_retries
            await self._wait_turn()
            try:
                resp = await self._client.get(url, **kwargs)
            except httpx.TransportError:
                if last:
                    raise
                await asyncio.sleep(self.backoff * 2**attempt)
                continue
            if resp.status_code == 403:
                raise BlockedError(f"403 Forbidden from {url}")
            if resp.status_code in RETRY_STATUSES and not last:
                retry_after = resp.headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else self.backoff * 2**attempt
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        raise AssertionError("unreachable")

    async def get_json(self, url: str, **kwargs: Any) -> Any:
        return (await self.get(url, **kwargs)).json()
