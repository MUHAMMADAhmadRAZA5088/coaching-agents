from pydantic import BaseModel, Field
from typing import Literal
from datetime import datetime


class CallScore(BaseModel):
    """Structured output from Claude for a scored sales call."""
    overall_score: int = Field(..., ge=1, le=10, description="Overall call quality 1-10")
    energy_score: int = Field(..., ge=1, le=10)
    discovery_score: int = Field(..., ge=1, le=10)
    close_attempt_score: int = Field(..., ge=1, le=10)
    outcome: Literal["booked", "follow_up", "lost", "no_show"]
    top_strengths: list[str] = Field(..., max_length=3)
    top_objections: list[str] = Field(..., max_length=3)
    coaching_notes: str = Field(..., description="2-3 sentence coaching feedback")
    recommended_action: str


class FinancialAnomaly(BaseModel):
    """A single anomaly flagged by the reconciliation agent."""
    anomaly_type: Literal["missing_charge", "unexpected_refund", "mrr_drop", "duplicate"]
    severity: Literal["low", "medium", "high"]
    amount_usd: float
    description: str
    stripe_id: str | None = None


class ReconciliationReport(BaseModel):
    """Full output of one reconciliation run."""
    period_start: datetime
    period_end: datetime
    expected_mrr: float
    actual_mrr: float
    variance_pct: float
    anomalies: list[FinancialAnomaly]
    summary: str


class CompetitorAd(BaseModel):
    """Single scraped + analyzed competitor ad."""
    competitor_name: str
    ad_copy: str
    hook_type: Literal["pain_point", "aspiration", "social_proof", "offer", "curiosity"]
    target_audience: str
    estimated_spend_level: Literal["low", "medium", "high"]
    threat_level: Literal["low", "medium", "high"]
    key_insight: str


class AdIntelligenceReport(BaseModel):
    """Full output of one competitor ad scrape run."""
    scraped_at: datetime
    ads_analyzed: int
    top_threats: list[CompetitorAd]
    summary_for_client: str
    recommended_response: str
