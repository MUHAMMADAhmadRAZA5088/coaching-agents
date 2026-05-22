"""
Slack client — posts formatted block kit messages.
"""
from __future__ import annotations
import httpx

SLACK_API = "https://slack.com/api"


class SlackClient:
    def __init__(self, bot_token: str) -> None:
        self._token = bot_token

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    async def _post(self, payload: dict) -> None:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{SLACK_API}/chat.postMessage",
                json=payload,
                headers=self._headers(),
                timeout=10.0,
            )
            resp.raise_for_status()
            data = resp.json()
            if not data.get("ok"):
                raise RuntimeError(f"Slack error: {data.get('error')}")

    async def post_call_score(
        self,
        channel: str,
        rep_name: str,
        score: int,
        outcome: str,
        coaching_notes: str,
        strengths: list[str],
        objections: list[str],
    ) -> None:
        color = "#2ecc71" if score >= 7 else "#e67e22" if score >= 5 else "#e74c3c"
        emoji = "🟢" if score >= 7 else "🟡" if score >= 5 else "🔴"

        strengths_text = "\n".join(f"• {s}" for s in strengths)
        objections_text = "\n".join(f"• {o}" for o in objections)

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"{emoji} Call Score: {score}/10 — {rep_name}"},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Outcome:*\n{outcome.replace('_', ' ').title()}"},
                    {"type": "mrkdwn", "text": f"*Score:*\n{score}/10"},
                ],
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Coaching Notes:*\n{coaching_notes}"},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Strengths:*\n{strengths_text}"},
                    {"type": "mrkdwn", "text": f"*Objections Faced:*\n{objections_text}"},
                ],
            },
        ]

        await self._post({"channel": channel, "blocks": blocks, "attachments": [{"color": color}]})

    async def post_reconciliation(
        self,
        channel: str,
        expected_mrr: float,
        actual_mrr: float,
        variance_pct: float,
        anomaly_count: int,
        summary: str,
    ) -> None:
        emoji = "✅" if abs(variance_pct) < 2 else "⚠️" if abs(variance_pct) < 10 else "🚨"
        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"{emoji} Financial Reconciliation"},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Expected MRR:*\n${expected_mrr:,.2f}"},
                    {"type": "mrkdwn", "text": f"*Actual MRR:*\n${actual_mrr:,.2f}"},
                    {"type": "mrkdwn", "text": f"*Variance:*\n{variance_pct:+.1f}%"},
                    {"type": "mrkdwn", "text": f"*Anomalies Found:*\n{anomaly_count}"},
                ],
            },
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Summary:*\n{summary}"}},
        ]
        await self._post({"channel": channel, "blocks": blocks})

    async def post_error(
        self,
        channel: str,
        agent_name: str,
        tenant_id: str,
        error: str,
        traceback: str,
    ) -> None:
        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"🔥 Agent Error: {agent_name}"},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Tenant:*\n{tenant_id}"},
                    {"type": "mrkdwn", "text": f"*Error:*\n{error}"},
                ],
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"```{traceback[-800:]}```"},
            },
        ]
        await self._post({"channel": channel, "blocks": blocks})
