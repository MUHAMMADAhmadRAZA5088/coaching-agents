"""
BaseAgent — all agents inherit from this.

Handles:
- tenant config loading
- run logging to Supabase
- error handling + Slack alerts on failure
"""
from __future__ import annotations
import asyncio
import traceback
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any
import httpx
from core.tenant import TenantConfig, TenantLoader
from integrations.slack_client import SlackClient


class BaseAgent(ABC):
    name: str = "base_agent"

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self._config: TenantConfig | None = None

    # ── Public interface ──────────────────────────────────────────────────

    async def run(self) -> dict[str, Any]:
        """
        Entry point. Loads tenant config, runs the agent, logs result.
        Safe to call from scheduler — never raises, always returns a status dict.
        """
        config = await self._get_config()
        started_at = datetime.now(timezone.utc)

        try:
            result = await self._run(config)
            await self._log_run(config, "success", result, started_at)
            return {"status": "success", "agent": self.name, "result": result}

        except Exception as exc:
            tb = traceback.format_exc()
            await self._alert_failure(config, exc, tb)
            await self._log_run(config, "error", {"error": str(exc), "traceback": tb}, started_at)
            return {"status": "error", "agent": self.name, "error": str(exc)}

    # ── Subclasses implement this ─────────────────────────────────────────

    @abstractmethod
    async def _run(self, config: TenantConfig) -> dict[str, Any]:
        """Core agent logic. Receives loaded tenant config. May raise."""
        ...

    # ── Helpers ───────────────────────────────────────────────────────────

    async def _get_config(self) -> TenantConfig:
        if self._config is None:
            loader = TenantLoader()
            self._config = await loader.load(self.tenant_id)
        return self._config

    async def _log_run(
        self,
        config: TenantConfig,
        status: str,
        payload: dict,
        started_at: datetime,
    ) -> None:
        if not config.supabase_url:
            return
        finished_at = datetime.now(timezone.utc)
        duration_ms = int((finished_at - started_at).total_seconds() * 1000)
        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{config.supabase_url}/rest/v1/agent_runs",
                    json={
                        "tenant_id": self.tenant_id,
                        "agent_name": self.name,
                        "status": status,
                        "payload": payload,
                        "started_at": started_at.isoformat(),
                        "finished_at": finished_at.isoformat(),
                        "duration_ms": duration_ms,
                    },
                    headers={
                        "apikey": config.supabase_key,
                        "Authorization": f"Bearer {config.supabase_key}",
                        "Content-Type": "application/json",
                    },
                    timeout=5.0,
                )
        except Exception:
            pass  # Log failure is non-fatal

    async def _alert_failure(
        self, config: TenantConfig, exc: Exception, tb: str
    ) -> None:
        if not config.slack_bot_token:
            return
        slack = SlackClient(config.slack_bot_token)
        await slack.post_error(
            channel=config.slack_ops_channel,
            agent_name=self.name,
            tenant_id=self.tenant_id,
            error=str(exc),
            traceback=tb,
        )
