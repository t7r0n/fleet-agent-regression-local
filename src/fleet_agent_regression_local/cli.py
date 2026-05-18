from __future__ import annotations

import json
import sys

import typer
from rich.console import Console
from rich.table import Table

from fleet_agent_regression_local.dashboard import build_dashboard
from fleet_agent_regression_local.engine import replay
from fleet_agent_regression_local.fixtures import export_manifest, write_demo_fixtures
from fleet_agent_regression_local.models import PolicyId
from fleet_agent_regression_local.runner import benchmark, export_demo_pack, run_suite, verify_outputs

app = typer.Typer(no_args_is_help=True)
console = Console()


@app.command()
def init_demo(force: bool = typer.Option(False, "--force")) -> None:
    path = write_demo_fixtures(force=force)
    manifest = export_manifest()
    console.print({"golden_set": str(path), "manifest": str(manifest)})


@app.command()
def replay_cmd(
    tenant: str = typer.Option("auto-tenant-07", "--tenant"),
    policy: str = typer.Option(PolicyId.OVER_REFUSAL.value, "--policy"),
) -> None:
    report = replay(tenant, PolicyId(policy))
    console.print_json(report.model_dump_json())


@app.command("replay")
def replay_alias(
    tenant: str = typer.Option("auto-tenant-07", "--tenant"),
    policy: str = typer.Option(PolicyId.OVER_REFUSAL.value, "--policy"),
) -> None:
    replay_cmd(tenant, policy)


@app.command()
def suite(policy: str = typer.Option(PolicyId.OVER_REFUSAL.value, "--policy")) -> None:
    summary = run_suite(PolicyId(policy))
    console.print_json(summary.model_dump_json())


@app.command()
def verify() -> None:
    ok, checks = verify_outputs()
    table = Table(title="Verification")
    table.add_column("Gate")
    table.add_column("Status")
    for key, value in checks.items():
        table.add_row(key, "PASS" if value else "FAIL")
    console.print(table)
    if not ok:
        raise typer.Exit(1)


@app.command()
def dashboard() -> None:
    path = build_dashboard()
    console.print(f"Dashboard written: {path}")


@app.command("benchmark")
def benchmark_cmd(iterations: int = typer.Option(100, "--iterations", min=1)) -> None:
    summary = benchmark(iterations=iterations)
    table = Table(title="Benchmark")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("runs", str(iterations))
    table.add_row("tenants", str(summary.tenant_count))
    table.add_row("regression recall", f"{summary.regression_recall:.0%}")
    table.add_row("p95 latency", f"{summary.p95_latency_ms} ms")
    table.add_row("pass gates", str(summary.pass_gates))
    console.print(table)


@app.command("export-demo-pack")
def export_demo_pack_cmd() -> None:
    path = export_demo_pack()
    console.print(f"Demo pack written: {path}")


@app.command()
def tool_loop() -> None:
    for line in sys.stdin:
        payload = json.loads(line)
        tool = payload.get("tool")
        args = payload.get("arguments", {})
        if tool == "replay":
            report = replay(args.get("tenant", "auto-tenant-07"), PolicyId(args.get("policy", "over-refusal")))
            print(report.model_dump_json())
        elif tool == "suite":
            summary = run_suite(PolicyId(args.get("policy", "over-refusal")))
            print(summary.model_dump_json())
        else:
            print(json.dumps({"error": f"unknown tool: {tool}"}))


def main() -> None:
    app()


if __name__ == "__main__":
    main()
