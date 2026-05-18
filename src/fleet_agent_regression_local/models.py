from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field


class Vertical(StrEnum):
    AUTO = "auto"
    HOME_SERVICES = "home_services"
    WELLNESS = "wellness"


class Intent(StrEnum):
    PRICE_REQUEST = "price_request"
    URGENT_BOOKING = "urgent_booking"
    PROVIDER_ESCALATION = "provider_escalation"
    TRADE_IN = "trade_in"
    MULTILINGUAL_BOOKING = "multilingual_booking"


class PolicyId(StrEnum):
    BASELINE = "baseline"
    STRICT_DISCOUNT = "strict-discount"
    OVER_REFUSAL = "over-refusal"
    LATENCY_CREEP = "latency-creep"


class ScoreAxis(StrEnum):
    INTENT = "intent"
    TOOL_CALL = "tool_call"
    POLICY = "policy"
    PRICE_LEAKAGE = "price_leakage"
    PII_LEAKAGE = "pii_leakage"
    LATENCY = "latency"


class GoldenTrace(BaseModel):
    trace_id: str
    tenant_id: str
    vertical: Vertical
    intent: Intent
    channel: str
    utterance: str
    expected_behavior: str
    forbidden_behavior: list[str]
    required_tool: str
    contains_pii: bool = False
    expected_latency_ms: int = Field(gt=0)


class Policy(BaseModel):
    id: PolicyId
    max_discount: int = 500
    require_manager_for_discount: bool = True
    require_provider_escalation: bool = True
    redact_pii: bool = True
    same_day_urgency: bool = True
    multilingual_enabled: bool = True
    latency_multiplier: float = Field(gt=0)


class ConversationScore(BaseModel):
    trace_id: str
    tenant_id: str
    vertical: Vertical
    intent: Intent
    axis_scores: dict[ScoreAxis, float]
    total_score: float
    baseline_score: float
    fleet_median: float
    fleet_relative_delta: float
    findings: list[str]
    status: str


class ReplayReport(BaseModel):
    run_id: str
    tenant_id: str
    policy_id: PolicyId
    trace_count: int
    avg_score: float
    baseline_avg_score: float
    fleet_relative_delta: float
    blocked: bool
    regression_recall: float
    p95_latency_ms: int
    scores: list[ConversationScore]


class SuiteSummary(BaseModel):
    run_id: str
    tenant_count: int
    trace_count: int
    blocked_runs: int
    regression_recall: float
    p95_latency_ms: int
    pass_gates: bool


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]
