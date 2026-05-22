# Coaching Ops AI Agents

Production-grade autonomous Python agents for coaching businesses — built with Claude API, FastAPI, Supabase, Stripe, Slack, and Close CRM.

## What This Does

This repo demonstrates three production-ready autonomous agents:

| Agent | What it does |
|-------|-------------|
| `SalesCallScorerAgent` | Pulls transcripts from Close CRM, scores them with Claude (tool use + structured output), posts results to Slack |
| `FinancialReconciliationAgent` | Pulls Stripe charges + refunds, reconciles against expected MRR, flags anomalies, posts summary to Slack |
| `CompetitorAdScraperAgent` | Scrapes competitor ad data, runs Claude analysis, stores insights in Supabase |

## Architecture

```
scheduler (APScheduler)
    └── runs agents on cron
         └── each agent:
              1. pulls data from source API (Close / Stripe / web)
              2. runs Claude API (tool use OR structured output)
              3. writes results to Supabase
              4. posts digest to Slack
```

## Multi-Tenant Design

Every agent is tenant-aware. A single deployed instance serves multiple coaching clients — each with their own API keys, Slack channels, CRM accounts, and agent configs stored in Supabase.

```python
agent = SalesCallScorerAgent(tenant_id="client_abc")
# Automatically loads that tenant's Close CRM key, Slack channel, scoring rubric
```

## Stack

- **Python 3.11+** — async/await throughout, full type hints
- **Claude API** — tool use for data fetching decisions, structured outputs for scoring
- **FastAPI** — webhook receivers (Stripe, Close CRM)
- **Supabase** — multi-tenant config + results storage
- **APScheduler** — cron jobs (Railway / Windows Task Scheduler compatible)
- **Slack SDK** — formatted digest posting

## Project Structure

```
coaching-agents/
├── agents/
│   ├── sales_call_scorer.py       # Claude scores calls, posts to Slack
│   ├── financial_reconciler.py    # Stripe MRR reconciliation agent
│   └── competitor_ad_scraper.py   # Ad intelligence agent
├── core/
│   ├── base_agent.py              # Abstract base all agents inherit
│   ├── claude_client.py           # Tool use + structured output helpers
│   └── tenant.py                  # Multi-tenant config loader
├── integrations/
│   ├── close_crm.py               # Close CRM REST client
│   ├── stripe_client.py           # Stripe charges + subscriptions
│   └── slack_client.py            # Slack block kit messages
├── schemas/
│   └── outputs.py                 # Pydantic models for structured outputs
├── schedulers/
│   └── runner.py                  # APScheduler cron definitions
└── main.py                        # FastAPI app + webhook endpoints
```

## Setup

```bash
git clone https://github.com/yourname/coaching-agents
cd coaching-agents
pip install -r requirements.txt
cp .env.example .env   # fill in your keys
python -m schedulers.runner   # starts scheduled agents
uvicorn main:app --reload     # starts webhook receiver
```

## Screening Q answers (for job applications)

**Tool call vs structured output:**
A tool call lets Claude decide to *invoke an external function* mid-reasoning (e.g. "fetch this contact from Close CRM"). A structured output forces Claude's final response into a typed Pydantic schema (e.g. a `CallScore` with fields `score`, `strengths`, `objections`). I use tool calls when the agent needs to fetch/act during reasoning, and structured outputs when I need a reliable, parseable result at the end.
