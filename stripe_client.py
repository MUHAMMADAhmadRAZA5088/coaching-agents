"""
Stripe client — pulls charges, subscriptions, refunds for reconciliation.
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
import httpx

BASE_URL = "https://api.stripe.com/v1"


class StripeClient:
    def __init__(self, secret_key: str) -> None:
        self._auth = (secret_key, "")

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=BASE_URL,
            auth=self._auth,
            timeout=30.0,
        )

    async def _paginate(self, path: str, params: dict | None = None) -> list[dict]:
        """Auto-paginate a Stripe list endpoint (cursor-based)."""
        params = dict(params or {})
        params.setdefault("limit", 100)
        results: list[dict] = []

        async with self._client() as client:
            while True:
                resp = await client.get(path, params=params)
                resp.raise_for_status()
                page = resp.json()
                results.extend(page.get("data", []))
                if not page.get("has_more"):
                    break
                # Stripe cursor pagination
                params["starting_after"] = page["data"][-1]["id"]

        return results

    async def get_charges(
        self,
        created_gte: int | None = None,
        created_lte: int | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if created_gte:
            params["created[gte]"] = created_gte
        if created_lte:
            params["created[lte]"] = created_lte
        return await self._paginate("/charges", params)

    async def get_refunds(
        self,
        created_gte: int | None = None,
        created_lte: int | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if created_gte:
            params["created[gte]"] = created_gte
        if created_lte:
            params["created[lte]"] = created_lte
        return await self._paginate("/refunds", params)

    async def get_active_subscriptions(self) -> list[dict[str, Any]]:
        return await self._paginate("/subscriptions", {"status": "active"})

    async def get_mrr(self) -> float:
        """Calculate current MRR from active subscriptions."""
        subs = await self._get_active_subscriptions()
        mrr = 0.0
        for sub in subs:
            for item in sub.get("items", {}).get("data", []):
                plan = item.get("plan", {})
                amount = plan.get("amount", 0) / 100  # cents to dollars
                interval = plan.get("interval", "month")
                if interval == "year":
                    amount = amount / 12
                mrr += amount
        return round(mrr, 2)

    async def _get_active_subscriptions(self) -> list[dict]:
        return await self._paginate("/subscriptions", {"status": "active"})
