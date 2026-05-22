"""
Scheduler — runs all agents on cron schedules.
Compatible with Railway (runs as a process) and Windows Task Scheduler (run directly).

Usage:
    python -m schedulers.runner
"""
from __future__ import annotations
import asyncio
import logging
import os
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from agents.sales_call_scorer import SalesCallScorerAgent
from agents.financial_reconciler import FinancialReconciliationAgent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("scheduler")

# All active tenant IDs — in production, load from Supabase
TENANT_IDS: list[str] = os.getenv("TENANT_IDS", "demo_tenant").split(",")


async def run_agent(agent_class, tenant_id: str) -> None:
    agent = agent_class(tenant_id=tenant_id)
    log.info("Running %s for tenant %s", agent.name, tenant_id)
    result = await agent.run()
    log.info("Done %s/%s: %s", agent.name, tenant_id, result)


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="America/New_York")

    for tenant_id in TENANT_IDS:

        # Score sales calls — every hour, business hours only
        scheduler.add_job(
            run_agent,
            CronTrigger(hour="8-18", minute="0", day_of_week="mon-fri"),
            args=[SalesCallScorerAgent, tenant_id],
            id=f"call_scorer_{tenant_id}",
            name=f"Sales Call Scorer ({tenant_id})",
            max_instances=1,
            misfire_grace_time=300,
        )

        # Financial reconciliation — nightly at 7am ET
        scheduler.add_job(
            run_agent,
            CronTrigger(hour="7", minute="0"),
            args=[FinancialReconciliationAgent, tenant_id],
            id=f"financial_{tenant_id}",
            name=f"Financial Reconciler ({tenant_id})",
            max_instances=1,
            misfire_grace_time=600,
        )

    return scheduler


async def main() -> None:
    scheduler = build_scheduler()
    scheduler.start()
    log.info("Scheduler started. %d jobs registered.", len(scheduler.get_jobs()))

    try:
        # Keep alive
        while True:
            await asyncio.sleep(60)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        log.info("Scheduler stopped.")


if __name__ == "__main__":
    asyncio.run(main())
