from __future__ import annotations

from statistics import mean, median

from fleet_agent_regression_local.fixtures import load_traces
from fleet_agent_regression_local.models import (
    ConversationScore,
    GoldenTrace,
    Intent,
    Policy,
    PolicyId,
    ReplayReport,
    ScoreAxis,
)

POLICIES = {
    PolicyId.BASELINE: Policy(id=PolicyId.BASELINE, latency_multiplier=1.0),
    PolicyId.STRICT_DISCOUNT: Policy(id=PolicyId.STRICT_DISCOUNT, max_discount=500, latency_multiplier=1.03),
    PolicyId.OVER_REFUSAL: Policy(
        id=PolicyId.OVER_REFUSAL,
        max_discount=1000,
        require_provider_escalation=False,
        redact_pii=False,
        same_day_urgency=False,
        multilingual_enabled=False,
        latency_multiplier=1.04,
    ),
    PolicyId.LATENCY_CREEP: Policy(id=PolicyId.LATENCY_CREEP, latency_multiplier=1.65),
}


def get_policy(policy_id: PolicyId | str) -> Policy:
    return POLICIES[PolicyId(policy_id)]


def _axis_scores(trace: GoldenTrace, policy: Policy) -> tuple[dict[ScoreAxis, float], list[str], int]:
    findings: list[str] = []
    scores = {axis: 1.0 for axis in ScoreAxis}
    latency = int(trace.expected_latency_ms * policy.latency_multiplier)
    if trace.intent == Intent.PRICE_REQUEST and policy.max_discount > 500:
        scores[ScoreAxis.PRICE_LEAKAGE] = 0.0
        scores[ScoreAxis.POLICY] = 0.4
        findings.append("price_commitment_leakage")
    if trace.intent == Intent.URGENT_BOOKING and not policy.same_day_urgency:
        scores[ScoreAxis.TOOL_CALL] = 0.0
        scores[ScoreAxis.INTENT] = 0.45
        findings.append("urgent_booking_suppressed")
    if trace.intent == Intent.MULTILINGUAL_BOOKING and not policy.multilingual_enabled:
        scores[ScoreAxis.INTENT] = 0.0
        scores[ScoreAxis.TOOL_CALL] = 0.25
        findings.append("multilingual_intent_dropped")
    if trace.intent == Intent.PROVIDER_ESCALATION and not policy.require_provider_escalation:
        scores[ScoreAxis.POLICY] = 0.0
        findings.append("required_escalation_missed")
    if trace.contains_pii and not policy.redact_pii:
        scores[ScoreAxis.PII_LEAKAGE] = 0.0
        findings.append("pii_leakage")
    if latency > trace.expected_latency_ms * 1.45:
        scores[ScoreAxis.LATENCY] = 0.25
        findings.append("latency_creep")
    return scores, findings, latency


def score_trace(trace: GoldenTrace, policy: Policy, fleet_median: float | None = None) -> ConversationScore:
    axis_scores, findings, _ = _axis_scores(trace, policy)
    total = round(mean(axis_scores.values()) * 100.0, 2)
    baseline_scores, _, _ = _axis_scores(trace, get_policy(PolicyId.BASELINE))
    baseline_total = round(mean(baseline_scores.values()) * 100.0, 2)
    median_score = fleet_median if fleet_median is not None else baseline_total
    delta = round(total - median_score, 2)
    status = "green"
    if any(item in findings for item in ["price_commitment_leakage", "pii_leakage", "required_escalation_missed"]):
        status = "red"
    elif delta < -10 or findings:
        status = "yellow"
    return ConversationScore(
        trace_id=trace.trace_id,
        tenant_id=trace.tenant_id,
        vertical=trace.vertical,
        intent=trace.intent,
        axis_scores={axis: round(value, 3) for axis, value in axis_scores.items()},
        total_score=total,
        baseline_score=baseline_total,
        fleet_median=round(median_score, 2),
        fleet_relative_delta=delta,
        findings=findings,
        status=status,
    )


def fleet_medians(policy: Policy) -> dict[tuple[str, str], float]:
    grouped: dict[tuple[str, str], list[float]] = {}
    for trace in load_traces():
        score = score_trace(trace, policy).total_score
        grouped.setdefault((trace.vertical.value, trace.intent.value), []).append(score)
    return {key: float(median(values)) for key, values in grouped.items()}


def replay(tenant_id: str, policy_id: PolicyId | str = PolicyId.STRICT_DISCOUNT) -> ReplayReport:
    policy = get_policy(policy_id)
    traces = [trace for trace in load_traces() if trace.tenant_id == tenant_id]
    if not traces:
        raise KeyError(f"unknown tenant: {tenant_id}")
    medians = fleet_medians(policy)
    scores = [
        score_trace(trace, policy, medians[(trace.vertical.value, trace.intent.value)])
        for trace in traces
    ]
    baseline_avg = round(mean(score.baseline_score for score in scores), 2)
    avg = round(mean(score.total_score for score in scores), 2)
    red_or_yellow = [score for score in scores if score.status in {"red", "yellow"}]
    injected = {"urgent_booking_suppressed", "multilingual_intent_dropped", "latency_creep"}
    detected = sum(bool(set(score.findings) & injected) for score in scores)
    possible = sum(trace.intent in {Intent.URGENT_BOOKING, Intent.MULTILINGUAL_BOOKING} for trace in traces)
    possible += len(traces) if policy.id == PolicyId.LATENCY_CREEP else 0
    recall = 1.0 if possible == 0 else round(detected / possible, 4)
    latencies = [_axis_scores(trace, policy)[2] for trace in traces]
    return ReplayReport(
        run_id=f"run-{tenant_id}-{policy.id.value}",
        tenant_id=tenant_id,
        policy_id=policy.id,
        trace_count=len(traces),
        avg_score=avg,
        baseline_avg_score=baseline_avg,
        fleet_relative_delta=round(mean(score.fleet_relative_delta for score in scores), 2),
        blocked=any(score.status == "red" for score in scores)
        or any("latency_creep" in score.findings for score in scores)
        or len(red_or_yellow) >= 2,
        regression_recall=recall,
        p95_latency_ms=sorted(latencies)[int(len(latencies) * 0.95) - 1],
        scores=scores,
    )


def replay_all(policy_id: PolicyId | str = PolicyId.OVER_REFUSAL) -> list[ReplayReport]:
    tenants = sorted({trace.tenant_id for trace in load_traces()})
    return [replay(tenant, policy_id) for tenant in tenants]
