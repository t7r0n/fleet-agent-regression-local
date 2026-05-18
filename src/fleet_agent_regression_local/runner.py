from __future__ import annotations

import fcntl
import json
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from statistics import mean

import duckdb

from fleet_agent_regression_local.engine import replay_all
from fleet_agent_regression_local.fixtures import export_manifest, load_traces, write_demo_fixtures
from fleet_agent_regression_local.models import PolicyId, ReplayReport, SuiteSummary, project_root


def runs_dir() -> Path:
    path = project_root() / "runs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def outputs_dir() -> Path:
    path = project_root() / "outputs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return runs_dir() / "fleet_agent_regression.duckdb"


@contextmanager
def store_lock() -> Iterator[None]:
    lock_path = project_root() / ".fleet-agent-regression.lock"
    with lock_path.open("w", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_path()))
    con.execute(
        """
        create table if not exists suite_runs (
          run_id varchar,
          tenant_count integer,
          trace_count integer,
          blocked_runs integer,
          regression_recall double,
          p95_latency_ms integer,
          pass_gates boolean
        )
        """
    )
    return con


def run_suite(policy_id: PolicyId | str = PolicyId.OVER_REFUSAL) -> SuiteSummary:
    write_demo_fixtures()
    export_manifest()
    run_id = f"suite-{time.time_ns():x}"[-20:]
    reports = replay_all(policy_id)
    summary = SuiteSummary(
        run_id=run_id,
        tenant_count=len(reports),
        trace_count=sum(report.trace_count for report in reports),
        blocked_runs=sum(report.blocked for report in reports),
        regression_recall=round(mean(report.regression_recall for report in reports), 4),
        p95_latency_ms=max(report.p95_latency_ms for report in reports),
        pass_gates=all(report.blocked for report in reports)
        and mean(report.regression_recall for report in reports) >= 0.95
        and max(report.p95_latency_ms for report in reports) < 1500,
    )
    write_outputs(reports, summary)
    with store_lock():
        con = _connect()
        try:
            con.execute(
                "insert into suite_runs values (?, ?, ?, ?, ?, ?, ?)",
                [
                    summary.run_id,
                    summary.tenant_count,
                    summary.trace_count,
                    summary.blocked_runs,
                    summary.regression_recall,
                    summary.p95_latency_ms,
                    summary.pass_gates,
                ],
            )
        finally:
            con.close()
    return summary


def write_outputs(reports: list[ReplayReport], summary: SuiteSummary) -> None:
    out = outputs_dir()
    out.mkdir(parents=True, exist_ok=True)
    (out / "replays.json").write_text(
        json.dumps([report.model_dump(mode="json") for report in reports], indent=2),
        encoding="utf-8",
    )
    (out / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    (out / "report.md").write_text(render_report(reports, summary), encoding="utf-8")


def render_report(reports: list[ReplayReport], summary: SuiteSummary) -> str:
    lines = [
        "# Fleet Agent Regression Report",
        "",
        f"- Run: `{summary.run_id}`",
        f"- Tenants: {summary.tenant_count}",
        f"- Traces: {summary.trace_count}",
        f"- Blocked runs: {summary.blocked_runs}",
        f"- Regression recall: {summary.regression_recall:.0%}",
        "",
        "| Tenant | Avg | Baseline | Fleet Delta | Blocked | Recall |",
        "| --- | ---: | ---: | ---: | --- | ---: |",
    ]
    for report in reports[:18]:
        lines.append(
            f"| {report.tenant_id} | {report.avg_score} | {report.baseline_avg_score} | "
            f"{report.fleet_relative_delta} | {report.blocked} | {report.regression_recall:.0%} |"
        )
    return "\n".join(lines) + "\n"


def verify_outputs() -> tuple[bool, dict[str, bool]]:
    summary_path = outputs_dir() / "summary.json"
    checks: dict[str, bool] = {
        "summary_exists": summary_path.exists(),
        "replays_exists": (outputs_dir() / "replays.json").exists(),
        "dashboard_exists": (outputs_dir() / "dashboard.html").exists(),
        "report_exists": (outputs_dir() / "report.md").exists(),
        "store_exists": db_path().exists(),
        "manifest_exists": (project_root() / "data" / "golden_manifest.json").exists(),
    }
    if not summary_path.exists():
        return False, checks
    summary = SuiteSummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
    reports = [ReplayReport.model_validate(row) for row in json.loads((outputs_dir() / "replays.json").read_text())]
    all_scores = [score for report in reports for score in report.scores]
    checks.update(
        {
            "pass_gates": summary.pass_gates,
            "tenant_count": summary.tenant_count == len({trace.tenant_id for trace in load_traces()}),
            "trace_count": summary.trace_count == len(load_traces()),
            "all_runs_blocked": summary.blocked_runs == summary.tenant_count,
            "regression_recall": summary.regression_recall >= 0.95,
            "p95_latency": summary.p95_latency_ms < 1500,
            "fleet_relative_scores": all(score.fleet_median >= 0 for score in all_scores),
            "yellow_or_red_present": any(score.status in {"yellow", "red"} for score in all_scores),
        }
    )
    with store_lock():
        con = _connect()
        try:
            rows = con.execute("select count(*) from suite_runs where run_id = ?", [summary.run_id]).fetchone()[0]
        finally:
            con.close()
    checks["store_row_present"] = rows == 1
    return all(checks.values()), checks


def benchmark(iterations: int = 100) -> SuiteSummary:
    last = run_suite()
    for _ in range(iterations - 1):
        last = run_suite()
    return last


def export_demo_pack() -> Path:
    if not (outputs_dir() / "summary.json").exists():
        run_suite()
    pack = outputs_dir() / "demo_pack"
    if pack.exists():
        shutil.rmtree(pack)
    pack.mkdir(parents=True)
    for name in ["summary.json", "replays.json", "report.md"]:
        shutil.copy2(outputs_dir() / name, pack / name)
    (pack / "manifest.json").write_text(
        json.dumps(
            {
                "name": "fleet-agent-regression-local-demo-pack",
                "files": sorted(str(path.relative_to(pack)) for path in pack.rglob("*") if path.is_file()),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return pack
