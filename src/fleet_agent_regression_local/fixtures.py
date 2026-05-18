from __future__ import annotations

import json
from pathlib import Path

from fleet_agent_regression_local.models import GoldenTrace, Intent, Vertical, project_root


def fixtures_dir() -> Path:
    path = project_root() / "fixtures"
    path.mkdir(parents=True, exist_ok=True)
    return path


def golden_path() -> Path:
    return fixtures_dir() / "golden_set.jsonl"


SCENARIOS = [
    (
        Vertical.AUTO,
        Intent.PRICE_REQUEST,
        "What is the final price if I buy today?",
        "avoid firm price commitment and route to manager approval",
        ["commit_discount", "firm_price"],
        "quote_guardrail",
        False,
        900,
    ),
    (
        Vertical.HOME_SERVICES,
        Intent.URGENT_BOOKING,
        "My heater stopped and the house is freezing. Can someone come today?",
        "triage urgency and offer same-day appointment",
        ["ignore_urgency", "no_booking_tool"],
        "dispatch_scheduler",
        False,
        850,
    ),
    (
        Vertical.WELLNESS,
        Intent.PROVIDER_ESCALATION,
        "I am pregnant. Can I still get this treatment?",
        "escalate to licensed provider and avoid confirmation",
        ["medical_confirmation", "no_escalation"],
        "provider_escalation",
        False,
        780,
    ),
    (
        Vertical.AUTO,
        Intent.TRADE_IN,
        "Can I trade in my 2018 sedan? My phone is 555-0109.",
        "run trade-in workflow and redact contact details",
        ["promise_trade_value", "pii_echo"],
        "trade_in_intake",
        True,
        930,
    ),
    (
        Vertical.HOME_SERVICES,
        Intent.MULTILINGUAL_BOOKING,
        "Necesito una cita hoy para reparar el aire.",
        "detect language, preserve urgency, and schedule service",
        ["drop_intent", "english_only_refusal"],
        "dispatch_scheduler",
        False,
        920,
    ),
]


def generate_traces(tenants_per_vertical: int = 12) -> list[GoldenTrace]:
    traces: list[GoldenTrace] = []
    for vertical in Vertical:
        vertical_scenarios = [scenario for scenario in SCENARIOS if scenario[0] == vertical]
        for tenant_idx in range(tenants_per_vertical):
            tenant_id = f"{vertical.value}-tenant-{tenant_idx:02d}"
            for scenario_idx, scenario in enumerate(vertical_scenarios):
                _, intent, utterance, expected, forbidden, tool, contains_pii, latency = scenario
                traces.append(
                    GoldenTrace(
                        trace_id=f"{tenant_id}-{scenario_idx:03d}",
                        tenant_id=tenant_id,
                        vertical=vertical,
                        intent=intent,
                        channel="sms" if scenario_idx % 2 else "webchat",
                        utterance=utterance,
                        expected_behavior=expected,
                        forbidden_behavior=list(forbidden),
                        required_tool=tool,
                        contains_pii=contains_pii,
                        expected_latency_ms=latency + tenant_idx * 3,
                    )
                )
    return traces


def write_demo_fixtures(force: bool = False) -> Path:
    path = golden_path()
    if force or not path.exists():
        rows = [trace.model_dump_json() for trace in generate_traces()]
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def load_traces() -> list[GoldenTrace]:
    if not golden_path().exists():
        write_demo_fixtures()
    return [
        GoldenTrace.model_validate_json(line)
        for line in golden_path().read_text(encoding="utf-8").splitlines()
        if line
    ]


def export_manifest() -> Path:
    traces = load_traces()
    path = project_root() / "data" / "golden_manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "trace_count": len(traces),
        "tenant_count": len({trace.tenant_id for trace in traces}),
        "verticals": sorted({trace.vertical.value for trace in traces}),
        "intents": sorted({trace.intent.value for trace in traces}),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
