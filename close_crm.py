"""
Close CRM REST client.
Handles auth, pagination, and rate limiting automatically.
"""
from __future__ import annotations
import asyncio
from typing import Any, AsyncIterator
import httpx

BASE_URL = "https://api.close.com/api/v1"
_RATE_LIMIT_SLEEP = 1.0  # seconds to wait on 429


class CloseCRMClient:
    def __init__(self, api_key: str) -> None:
        self._auth = (api_key, "")  # Close uses HTTP Basic with API key as user

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=BASE_URL,
            auth=self._auth,
            timeout=30.0,
            headers={"Content-Type": "application/json"},
        )

    async def _get(self, path: str, params: dict | None = None) -> dict[str, Any]:
        """Single GET with retry on 429."""
        async with self._client() as client:
            for attempt in range(3):
                resp = await client.get(path, params=params)
                if resp.status_code == 429:
                    await asyncio.sleep(_RATE_LIMIT_SLEEP * (attempt + 1))
                    continue
                resp.raise_for_status()
                return resp.json()
        raise RuntimeError(f"Close CRM GET {path} failed after retries")

    async def paginate(
        self, path: str, params: dict | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        """Auto-paginate a Close list endpoint, yielding one item at a time."""
        params = dict(params or {})
        params.setdefault("_limit", 100)
        skip = 0

        while True:
            params["_skip"] = skip
            data = await self._get(path, params)
            items = data.get("data", [])
            for item in items:
                yield item
            if not data.get("has_more"):
                break
            skip += len(items)

    # ── Domain methods ────────────────────────────────────────────────────

    async def get_recent_calls(self, limit: int = 25) -> list[dict]:
        """Fetch the most recent call activities."""
        data = await self._get(
            "/activity/call/",
            params={"_limit": limit, "_order_by": "-date_created"},
        )
        return data.get("data", [])

    async def get_call_transcript(self, call_id: str) -> str | None:
        """Return transcript text for a call, or None if unavailable."""
        data = await self._get(f"/activity/call/{call_id}/")
        return data.get("transcription", {}).get("text")

    async def get_lead(self, lead_id: str) -> dict:
        data = await self._get(f"/lead/{lead_id}/")
        return data

    async def update_lead_custom_field(
        self, lead_id: str, field_name: str, value: Any
    ) -> None:
        """Write a scored result back to a custom field on a Close lead."""
        async with self._client() as client:
            resp = await client.put(
                f"/lead/{lead_id}/",
                json={"custom": {field_name: value}},
            )
            resp.raise_for_status()

    async def search_calls(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """Search calls — exposed as a Claude tool."""
        params: dict[str, Any] = {"_limit": limit}
        if query:
            params["_search"] = query
        if date_from:
            params["date_created__gte"] = date_from
        if date_to:
            params["date_created__lte"] = date_to
        data = await self._get("/activity/call/", params)
        return data.get("data", [])
