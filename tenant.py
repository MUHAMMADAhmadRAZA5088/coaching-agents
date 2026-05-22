"""
Multi-tenant config loader.
Each coaching client has their own row in Supabase `tenants` table
with their API keys, Slack channels, scoring rubrics, etc.
"""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from functools import lru_cache
import httpx


@dataclass
class TenantConfig:
    tenant_id: str
    name: str

    # CRM
    close_api_key: str = ""
    ghl_api_key: str = ""

    # Finance
    stripe_secret_key: str = ""
    expected_mrr: float = 0.0

    # Comms
    slack_bot_token: str = ""
    slack_ops_channel: str = "#ops-alerts"
    slack_finance_channel: str = "#finance"
    slack_coaching_channel: str = "#coaching-insights"

    # Storage
    supabase_url: str = ""
    supabase_key: str = ""

    # Agent customisation
    call_scoring_rubric: str = "Standard coaching call rubric"
    competitor_domains: list[str] = field(default_factory=list)


class TenantLoader:
    """
    Loads tenant config from Supabase.
    Falls back to environment variables for local dev / single-tenant use.
    """

    def __init__(self) -> None:
        self._supabase_url = os.getenv("SUPABASE_URL", "")
        self._supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "")

    async def load(self, tenant_id: str) -> TenantConfig:
        """Load config for one tenant. Raises if not found."""
        if not self._supabase_url:
            # Local dev: load from env
            return self._from_env(tenant_id)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self._supabase_url}/rest/v1/tenants",
                params={"tenant_id": f"eq.{tenant_id}", "select": "*"},
                headers={
                    "apikey": self._supabase_key,
                    "Authorization": f"Bearer {self._supabase_key}",
                },
            )
            resp.raise_for_status()
            rows = resp.json()

        if not rows:
            raise ValueError(f"Tenant '{tenant_id}' not found in Supabase")

        row = rows[0]
        return TenantConfig(
            tenant_id=tenant_id,
            name=row["name"],
            close_api_key=row.get("close_api_key", ""),
            ghl_api_key=row.get("ghl_api_key", ""),
            stripe_secret_key=row.get("stripe_secret_key", ""),
            expected_mrr=row.get("expected_mrr", 0.0),
            slack_bot_token=row.get("slack_bot_token", ""),
            slack_ops_channel=row.get("slack_ops_channel", "#ops-alerts"),
            slack_finance_channel=row.get("slack_finance_channel", "#finance"),
            slack_coaching_channel=row.get("slack_coaching_channel", "#coaching-insights"),
            supabase_url=row.get("supabase_url", self._supabase_url),
            supabase_key=row.get("supabase_key", self._supabase_key),
            call_scoring_rubric=row.get("call_scoring_rubric", "Standard rubric"),
            competitor_domains=row.get("competitor_domains", []),
        )

    @staticmethod
    def _from_env(tenant_id: str) -> TenantConfig:
        return TenantConfig(
            tenant_id=tenant_id,
            name=os.getenv("TENANT_NAME", tenant_id),
            close_api_key=os.getenv("CLOSE_API_KEY", ""),
            stripe_secret_key=os.getenv("STRIPE_SECRET_KEY", ""),
            expected_mrr=float(os.getenv("EXPECTED_MRR", "0")),
            slack_bot_token=os.getenv("SLACK_BOT_TOKEN", ""),
            supabase_url=os.getenv("SUPABASE_URL", ""),
            supabase_key=os.getenv("SUPABASE_SERVICE_KEY", ""),
            competitor_domains=os.getenv("COMPETITOR_DOMAINS", "").split(","),
        )
