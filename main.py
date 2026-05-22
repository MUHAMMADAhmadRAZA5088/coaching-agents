"""
FastAPI app — webhook receivers for Stripe + Close CRM.
Also exposes manual trigger endpoints for testing.
"""
from __future__ import annotations
import hashlib
import hmac
import os
import json

from fastapi import FastAPI, HTTPException, Header, Request, BackgroundTasks
from pydantic import BaseModel

from agents.sales_call_scorer import SalesCallScorerAgent
from agents.financial_reconciler import FinancialReconciliationAgent

app = FastAPI(title="Coaching Ops Agents", version="1.0.0")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


class TriggerRequest(BaseModel):
    tenant_id: str


@app.post("/trigger/call-scorer")
async def trigger_call_scorer(req: TriggerRequest, bg: BackgroundTasks) -> dict:
    agent = SalesCallScorerAgent(tenant_id=req.tenant_id)
    bg.add_task(agent.run)
    return {"status": "triggered", "agent": "sales_call_scorer", "tenant": req.tenant_id}


@app.post("/trigger/financial-reconciler")
async def trigger_financial(req: TriggerRequest, bg: BackgroundTasks) -> dict:
    agent = FinancialReconciliationAgent(tenant_id=req.tenant_id)
    bg.add_task(agent.run)
    return {"status": "triggered", "agent": "financial_reconciler", "tenant": req.tenant_id}


@app.post("/webhooks/stripe/{tenant_id}")
async def stripe_webhook(
    tenant_id: str,
    request: Request,
    bg: BackgroundTasks,
    stripe_signature: str = Header(None, alias="stripe-signature"),
) -> dict:
    payload = await request.body()
    event = json.loads(payload)
    event_type = event.get("type", "")
    if event_type in ("invoice.payment_failed", "customer.subscription.deleted", "charge.refunded"):
        agent = FinancialReconciliationAgent(tenant_id=tenant_id)
        bg.add_task(agent.run)
    return {"received": True, "event_type": event_type}


@app.post("/webhooks/close/{tenant_id}")
async def close_webhook(tenant_id: str, request: Request, bg: BackgroundTasks) -> dict:
    payload = await request.json()
    event = payload.get("event", {})
    if event.get("object_type") == "activity.call" and event.get("action") == "created":
        agent = SalesCallScorerAgent(tenant_id=tenant_id)
        bg.add_task(agent.run)
    return {"received": True}
