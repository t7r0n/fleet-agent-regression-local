from __future__ import annotations

import json
import subprocess

from fleet_agent_regression_local.dashboard import build_dashboard
from fleet_agent_regression_local.engine import replay
from fleet_agent_regression_local.fixtures import write_demo_fixtures
from fleet_agent_regression_local.models import PolicyId
from fleet_agent_regression_local.runner import export_demo_pack, run_suite, verify_outputs


def test_baseline_policy_does_not_block_clean_tenant() -> None:
    write_demo_fixtures(force=True)
    report = replay("auto-tenant-07", PolicyId.BASELINE)
    assert not report.blocked
    assert report.avg_score == 100.0


def test_over_refusal_policy_blocks_known_regressions() -> None:
    write_demo_fixtures(force=True)
    report = replay("home_services-tenant-07", PolicyId.OVER_REFUSAL)
    assert report.blocked
    assert report.regression_recall == 1.0
    findings = {item for score in report.scores for item in score.findings}
    assert "urgent_booking_suppressed" in findings
    assert "multilingual_intent_dropped" in findings


def test_latency_creep_policy_is_detected() -> None:
    write_demo_fixtures(force=True)
    report = replay("wellness-tenant-04", PolicyId.LATENCY_CREEP)
    assert report.blocked
    assert report.p95_latency_ms > 1100
    assert any("latency_creep" in score.findings for score in report.scores)


def test_suite_verifies() -> None:
    summary = run_suite()
    assert summary.pass_gates
    build_dashboard()
    ok, checks = verify_outputs()
    assert ok, checks


def test_dashboard_and_demo_pack() -> None:
    run_suite()
    dashboard = build_dashboard()
    html = dashboard.read_text(encoding="utf-8")
    assert "Fleet Agent Regression Local" in html
    assert "Regression Diffs" in html
    assert "themeToggle" in html
    pack = export_demo_pack()
    assert (pack / "manifest.json").exists()


def test_jsonl_tool_loop() -> None:
    payload = {"tool": "replay", "arguments": {"tenant": "home_services-tenant-07", "policy": "over-refusal"}}
    completed = subprocess.run(
        [
            "uv",
            "run",
            "--project",
            "elite_projects/fleet-agent-regression-local",
            "fleet-agent-regression",
            "tool-loop",
        ],
        input=json.dumps(payload) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    report = json.loads(completed.stdout)
    assert report["blocked"]
    assert report["regression_recall"] == 1.0
