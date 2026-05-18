# Fleet Agent Regression Local

Fleet Agent Regression Local is an offline regression harness for coached, multi-tenant agents. It turns a policy edit into a deterministic re-bench across tenant golden sets, scores six guardrail axes, and reports fleet-relative drift before a change would reach production.

The project uses synthetic traces only and does not call model APIs, messaging systems, customer systems, or hosted evaluators.

## Capabilities

- Synthetic golden sets across automotive, home-services, and wellness-style verticals.
- Closed local policy variants for replaying guardrail changes.
- Six-axis deterministic scoring: intent, tool call, policy adherence, price leakage, PII leakage, and latency.
- Fleet-relative scoring by vertical median so tenant drift is separated from global model drift.
- Injected regression detection for discount leakage, PII exposure, escalation miss, over-refusal, and latency creep.
- DuckDB run store with a local file lock, JSONL tool loop, static light/dark dashboard, Markdown reports, and demo pack export.

## Quickstart

```bash
uv sync
uv run fleet-agent-regression init-demo
uv run fleet-agent-regression replay --tenant auto-tenant-07 --policy strict-discount
uv run fleet-agent-regression verify
uv run fleet-agent-regression dashboard
uv run fleet-agent-regression benchmark --iterations 100
```

## Release Gate

```bash
uv run ruff check .
uv run pytest -q
uv run fleet-agent-regression verify
uv run fleet-agent-regression benchmark --iterations 100
```

Generated data, outputs, local databases, caches, and virtual environments are ignored by git.
