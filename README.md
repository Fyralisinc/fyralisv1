# Fyralis

Fyralis turns company source material into grounded understanding: people and projects, changing
State questions, independent Learning, and answers linked to original Evidence. Evidence remains
the source authority; derived State carries its provenance and history.

Start with the [current context](docs/learnings/current.md) and
[operating guide](docs/runbooks/current-system.md). For Slack, Jira and Notion snapshots, use the
[company-source workflow](docs/runbooks/company-sources-local-v1.md). The
[Rook workspace](demo/rook/README.md) presents connected company understanding and cited questions.

The governed ingestion runtime is source-neutral at its durable boundary: connectors acquire and
custody provider bytes, `fyralis.ingestion` validates normalized envelopes and trusted authority,
and the shared Evidence coordinator remains the only canonical writer. MCP capabilities are
admitted per source and exact tool-profile proof; provider-free qualifications remain shadow-only
and do not retire native paths. See the
[MCP history/near-live investigation guide](docs/plans/fyralis-v1-mcp-history-near-live-runtime-investigation.md)
for the implemented boundary and its live-production gaps. Controlled Slack/Notion and Jira trial
procedures remain documented in
[company-slack-notion-handoff-v1.md](docs/runbooks/company-slack-notion-handoff-v1.md) and
[jira-cloud-trial-handoff-v1.md](docs/runbooks/jira-cloud-trial-handoff-v1.md).

```sh
uv sync --frozen --all-groups
PYTHONPATH=.:src uv run python scripts/run_current.py inspect
make check             # current runtime, DB integration, static boundaries and installed wheel
make test-unit         # checks without the PostgreSQL fixture
make test-demo         # portable recorded/live-question HTTP behavior
make test-historical   # optional research; requires its original fixture bundles
```

The integration gate requires PostgreSQL with pgvector and permission to create disposable test
databases. Set `FYRALIS_TEST_ADMIN_DSN` when the local default is unsuitable. A developer can
explicitly allow missing PostgreSQL with `pytest --allow-missing-postgres`; CI never does.
No model calls or original company-database writes are part of the current gate.

The installed product lives in `src/fyralis`. Research, CompanyYear execution and benchmark
reporting live in `fyralis_evaluation`, outside the wheel. Providers own transport and call budgets;
semantic code owns State review, admission and writing. Scientific Learning is the supported engine.

[Cleanup checklist](docs/plans/cleanup-checklist-20260916.md) tracks all original audit items and
remaining work. [Historical phase explanations](docs/reports/historical-phase-gates.md), dated
learning records, migration SQL and receipts remain evidence, not compatibility obligations.
