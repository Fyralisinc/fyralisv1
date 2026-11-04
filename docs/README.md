# Fyralis documentation

- [`architecture/fyralis-v1-ingestion-and-model-architecture.md`](architecture/fyralis-v1-ingestion-and-model-architecture.md)
  is the target-state-first guide to the complete V1 product: onboarding, parallel ingestion,
  Evidence, Objects, code indexing, Retrieval, Think, State, serving, deployment, capacity, current
  status, and the remaining path to completion.
- [`plans/`](plans/) contains the intended architecture and implementation sequence.
- [`plans/fyralis-v1-product-completion-execution-plan.md`](plans/fyralis-v1-product-completion-execution-plan.md)
  is the current post-GitHub execution sequence for completing the shared Kafka/S3 backbone,
  grounding/access, index workers, four V1 source families, and production qualification.
- [`plans/fyralis-v1-jira-expedited-trial-integration-plan.md`](plans/fyralis-v1-jira-expedited-trial-integration-plan.md)
  specifies the proposed fast Jira Cloud path into the sealed trial ingestion and existing Think
  workflow without weakening the production-readiness gates.
- [`plans/fyralis-v1-github-ingestion-and-code-graph-plan.md`](plans/fyralis-v1-github-ingestion-and-code-graph-plan.md)
  specifies the accepted direct-local GitHub work-Evidence path, versioned code-graph maintenance,
  retrieval boundary, staged implementation gates, and later S3/Kafka replacement lifecycle.
- [`plans/fyralis-v1-mcp-source-migration-plan.md`](plans/fyralis-v1-mcp-source-migration-plan.md)
  proposes the source-by-source MCP migration: provider-owned MCP for connection and qualified
  reads, native APIs/webhooks wherever complete custody or lifecycle facts still require them, and
  no change to canonical Evidence or Think semantics.
- [`runbooks/live-source-qualification-handoff-v1.md`](runbooks/live-source-qualification-handoff-v1.md)
  is the external tester entry point for every currently implemented source. It separates
  credentialed capture/replay from canonical import, lifecycle, source-specific retrieval,
  scripted Think and separately authorized live-model gates.
- [`runbooks/jira-cloud-trial-handoff-v1.md`](runbooks/jira-cloud-trial-handoff-v1.md) is the
  operator entry point for the complete local Jira trial flow. It distinguishes provider-free
  capture/import/Think and scale proof from the still-gated live-provider and model-egress steps.
- [`runbooks/jira-owner-sandbox-population-v1.md`](runbooks/jira-owner-sandbox-population-v1.md)
  generates staged sanitized canary/load CSVs for the fixed disposable `ATL` and `OPS` owner
  sandbox without credentials or provider calls.
- [`reports/jira-owner-sandbox-canary-v1-20260908.md`](reports/jira-owner-sandbox-canary-v1-20260908.md)
  records the first content-free live Jira canary and provider-free Think result, including the
  null-author provider finding and remaining qualification limits.
- [`reports/jira-owner-sandbox-live-scale-v1-20260909.md`](reports/jira-owner-sandbox-live-scale-v1-20260909.md)
  records the 11,301-observation owner-sandbox capture, canonical import, exact cost preflight and
  one provider-free Think batch without exposing payloads or credentials.
- [`reports/github-ingestion-strategy-v1-20260910.md`](reports/github-ingestion-strategy-v1-20260910.md)
  evaluates GitHub as a future production source, compares code-search, enterprise-search,
  engineering-intelligence and catalog approaches, and proposes a two-lane Evidence/code strategy.
- [`learnings/journey.md`](learnings/journey.md) is the current implementation position and
  chronological engineering record.
- [`learnings/decisions.md`](learnings/decisions.md) records material choices and rationale.
- [`learnings/learnings.md`](learnings/learnings.md) contains distilled reusable lessons.
- [`learnings/todo.md`](learnings/todo.md) is the ledger of explicitly deferred work.

Code, migrations, tests and current proof output take precedence over plans when describing what is
implemented. The records under `learnings/` are maintained as part of implementation closeout under
the root `AGENTS.md` instructions.
