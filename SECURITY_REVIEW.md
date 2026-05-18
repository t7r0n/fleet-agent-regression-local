# Security Review

## Scope

Local CLI, deterministic synthetic agent traces, policy compiler, regression scorer, DuckDB run store, JSONL tool loop, static dashboard, and demo-pack export.

## Assessment

The application is offline and synthetic-only. It does not contact model APIs, messaging systems, customer data systems, identity providers, cloud services, or shell commands at runtime.

## Controls

- Synthetic traces contain no real customer data.
- Inputs and tool-loop payloads are parsed through Pydantic models.
- Policy IDs, verticals, and score axes are closed local enumerations.
- Fleet-relative scoring uses deterministic local medians, not generated narration.
- DuckDB writes use parameterized inserts and a local file lock.
- Dashboard rendering uses Jinja autoescaping.
- Generated runtime state, outputs, caches, and virtual environments are ignored by git.

## Focused Scan Status

Complete.

## Validation Evidence

- `ruff check` passed for the full project.
- `pytest -q` passed all workflow tests.
- CLI verification passed every suite gate, including replay outputs, dashboard, report, manifest, run store, blocked regressions, recall, latency, fleet-relative scores, and stored run lookup.
- A 100-iteration benchmark held 100% regression recall with passing gates.
- Browser validation confirmed the static dashboard rendered expected metrics, visual bars, theme control, no horizontal overflow, and no panel overlap.

## Findings

No reportable security findings were identified.

- Public hygiene scan found no credential material or private recruiting context. Matches were false positives from ordinary source identifiers and synthetic fixture text.
- Runtime surface scan found no application network clients, shell execution, dynamic code execution, unsafe deserialization, or credential handling.
- The only `subprocess` usage is in tests, where it invokes the local CLI through the project-managed `uv` environment.
