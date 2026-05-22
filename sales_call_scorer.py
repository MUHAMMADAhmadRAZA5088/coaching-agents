"""
SalesCallScorerAgent
====================
Runs on a schedule. For each tenant:
1. Pulls recent unscored calls from Close CRM
2. Fetches transcript for each call
3. Sends transcript to Claude with structured output → CallScore
4. Writes score back to Close CRM custom field
5. Posts digest to Slack coaching channel

Demonstrates:
- Structured output (CallScore Pydantic model)
- Tool use loop (Claude decides which calls to dig into)
- Close CRM integration (read + write)
- Slack block kit posting
- Multi-tenant: same agent, different config per client
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

from core.base_agent import BaseAgent
from core.claude_client import structured_completion, tool_use_loop
from core.tenant import TenantConfig
from integrations.close_crm import CloseCRMClient
from integrations.slack_client import SlackClient
from schemas.outputs import CallScore


# ── Claude tool definitions ───────────────────────────────────────────────────

CLOSE_SEARCH_TOOL = {
    "name": "search_calls",
    "description": "Search Close CRM for call activities. Returns call metadata including IDs.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "date_from": {"type": "string", "description": "ISO date string, e.g. 2025-05-01"},
            "date_to": {"type": "string", "description": "ISO date string"},
            "limit": {"type": "integer", "default": 20},
        },
        "required": [],
    },
}

CLOSE_GET_TRANSCRIPT_TOOL = {
    "name": "get_call_transcript",
    "description": "Fetch the transcript text for a specific call ID from Close CRM.",
    "input_schema": {
        "type": "object",
        "properties": {
            "call_id": {"type": "string", "description": "Close CRM call activity ID"},
        },
        "required": ["call_id"],
    },
}


class SalesCallScorerAgent(BaseAgent):
    name = "sales_call_scorer"

    async def _run(self, config: TenantConfig) -> dict[str, Any]:
        close = CloseCRMClient(config.close_api_key)
        slack = SlackClient(config.slack_bot_token)

        # Step 1: Pull recent calls
        calls = await close.get_recent_calls(limit=20)
        unscored = [c for c in calls if not c.get("custom", {}).get("ai_score")]

        if not unscored:
            return {"scored": 0, "message": "No unscored calls found"}

        scored_results: list[dict] = []

        for call in unscored[:10]:  # cap at 10 per run
            call_id = call["id"]
            transcript = await close.get_call_transcript(call_id)

            if not transcript or len(transcript.strip()) < 100:
                continue  # Skip calls with no/short transcript

            # Step 2: Score with Claude structured output
            score: CallScore = await structured_completion(
                prompt=self._build_scoring_prompt(transcript, config.call_scoring_rubric),
                output_schema=CallScore,
                system=(
                    "You are an expert sales coach. Score this call honestly and specifically. "
                    "Your feedback will be used to coach the rep."
                ),
            )

            # Step 3: Write score back to Close CRM
            await close.update_lead_custom_field(
                lead_id=call.get("lead_id", ""),
                field_name="ai_score",
                value=score.overall_score,
            )
            await close.update_lead_custom_field(
                lead_id=call.get("lead_id", ""),
                field_name="ai_coaching_notes",
                value=score.coaching_notes,
            )

            # Step 4: Post individual score to Slack
            rep_name = call.get("user_name", "Unknown Rep")
            await slack.post_call_score(
                channel=config.slack_coaching_channel,
                rep_name=rep_name,
                score=score.overall_score,
                outcome=score.outcome,
                coaching_notes=score.coaching_notes,
                strengths=score.top_strengths,
                objections=score.top_objections,
            )

            scored_results.append({
                "call_id": call_id,
                "rep": rep_name,
                "score": score.overall_score,
                "outcome": score.outcome,
            })

        return {
            "scored": len(scored_results),
            "calls": scored_results,
            "avg_score": round(
                sum(r["score"] for r in scored_results) / len(scored_results), 1
            ) if scored_results else 0,
        }

    # ── Tool-use variant: Claude decides which calls to investigate ───────────

    async def run_with_tool_use(self, config: TenantConfig, question: str) -> str:
        """
        Alternative entrypoint: user asks a natural-language question,
        Claude uses tools to pull the relevant calls and answer it.

        Example question:
            "What objections came up most in calls this week, and which rep handled them best?"
        """
        close = CloseCRMClient(config.close_api_key)

        result = await tool_use_loop(
            prompt=question,
            tools=[CLOSE_SEARCH_TOOL, CLOSE_GET_TRANSCRIPT_TOOL],
            tool_handler={
                "search_calls": close.search_calls,
                "get_call_transcript": close.get_call_transcript,
            },
            system=(
                "You are a sales performance analyst with access to Close CRM. "
                "Use the tools to fetch the data you need, then answer the question thoroughly."
            ),
        )
        return result

    @staticmethod
    def _build_scoring_prompt(transcript: str, rubric: str) -> str:
        return f"""Score the following sales call transcript.

Rubric: {rubric}

Transcript:
{transcript[:8000]}  # Truncate to stay within context

Provide a detailed, honest assessment. Be specific — reference actual moments from the call."""
