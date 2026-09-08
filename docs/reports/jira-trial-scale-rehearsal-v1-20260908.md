# Jira trial scale rehearsal v1 — 2026-09-08

## Result

The JIRA-T5 local/provider-free gate passed on one deterministic generated Jira-shaped corpus. The
run used a loopback HTTP server, a disposable PostgreSQL/pgvector database, synthetic credentials,
sanitized generated content and a scripted `NoChange` model. It contacted no Jira site and made no
external model call.

This is component and local integration evidence. It is not live Jira compatibility, production
throughput, deployed recovery, customer-data authorization, model quality or production readiness.

## Frozen profile and accounting

| Measure | Result |
| --- | ---: |
| Projects | 2 |
| Issues | 1,000 |
| Comments | 10,000 |
| Canonical Evidence before revision probe | 11,000 |
| Exact source-scoped Objects | 1,010 |
| Evidence–Object bindings before revision probe | 34,000 |
| Pending ASSIMILATE routes | 11,000 |
| Planned fixed-count batches | 550 |
| Full physical-call ceiling | 2,750 |
| Largest mandatory batch | 26,464 characters |
| Raw custody | 5,710,101 bytes |
| Normalized spool | 45,256,353 bytes |
| Peak Python traced memory | 287,775,566 bytes |
| Loopback HTTP requests | 1,015 |
| Requests per source record | 0.092273 |

The receipt schema was `jira-trial-scale-rehearsal-v1`; its corpus digest was
`181a56abc11f5b7afd1e79797055e3b890b3758247f9b6682a2912b6650cfaf2`. The private receipt was
mode `0600`, 1,203 bytes, and had SHA-256
`2253b3f06522a27dceb2ac8a2562acc24b8a9ada11a1dc8b4cad089b02c43684` before disposable cleanup.
The receipt contained counts, timings and digests only; tests reject the synthetic token and source
text in it.

After the revision probe, PostgreSQL contained 11,001 Evidence and 34,004 bindings. Object count
remained 1,010. The revision route was scheduled but correctly waited for its predecessor because
the deliberately executed single Think batch did not include that issue. JIRA-T4 separately proves
completion after predecessor publication.

## Fault and shape coverage

- capture stopped after the third durable checkpoint and resumed;
- the loopback server returned one `429`, one `503`, and one nonterminal empty issue page;
- eight exact duplicate issue overlaps converged;
- both spools sealed to the same manifest despite reverse staging order;
- replay after server shutdown required no credential or provider;
- mixed paragraph/list/table/emoji ADF and a 20,000-character issue body were admitted;
- eight repeated account IDs included two distinct IDs with the same display name;
- canonical replay produced byte-identical content-free import receipts;
- one provider-free Think batch completed with zero State effects and zero external calls.

## Timings

| Named stage | Seconds |
| --- | ---: |
| Capture including interruption/restart | 12.793398 |
| Normalize | 90.785150 |
| Canonical import and grounding | 1,399.572200 |
| Reverse-order import replay | 499.024712 |
| Revision import | 0.595791 |
| Exact Think preflight | 2.418339 |
| One scripted Think batch | 7.038092 |
| Revision reconciliation fence | 0.262189 |
| Sum of recorded named stages | 2,012.489871 |

The named-stage sum excludes generated-corpus construction, reverse-spool staging/sealing and small
harness transitions, so it is not total wall time. Canonical import and exact Object grounding were
the dominant local cost. These timings describe this machine and disposable setup only.

## Findings and corrections

Three non-passing attempts were preserved in the engineering record but are not qualification:

1. Combining append and binding in worker threads improved apparent throughput but made tenant
   Evidence sequence dependent on scheduling. The implementation now appends serially in stable
   native-item/revision order and parallelizes only exact Object binding.
2. The initial executor bounded active workers but eagerly queued the whole corpus. Grounding now
   submits one worker-width at a time, bounding pending work.
3. The first otherwise complete full run failed closed at Think preflight: 26,464 mandatory
   characters exceeded the 20,000 default. The scale harness now explicitly selects the existing
   typed 100,000-character maximum. Normal defaults were not changed.

## Lifecycle and remaining gates

Validation after the successful assay passed 143 focused Jira T0–T5 and shared Slack/Notion trial
tests plus 129 Evidence/workflow regressions. Architecture and donor-import checks, the public
contract snapshot, Ruff lint, strict mypy over 185 source files, strict harness mypy and changed-file
format checks passed.

The complete 1,793-test repository collection remains explicitly non-green with 155 failures, all
outside the changed JIRA-T5 paths. They are concentrated in historical evaluation/script families
whose generated artifacts are absent or stale in this worktree, plus the known disposable
pgvector-version doctor mismatch. The repository-wide Ruff format check also remains non-green on
77 pre-existing files; all four changed Python files are formatted. Neither broad baseline is
reported as a pass.

- Added: deterministic scale corpus/server/receipt harness, focused scale tests and this report.
- Modified: temporary Jira trial import to keep append order serial while grounding independently
  in bounded parallel work; Jira plan/runbook/index and required learning records.
- Superseded: unmeasured claims that the Jira trial path handles this scale. No production
  throughput claim replaces them.
- Retired or deleted: no runtime contract, migration, historical fixture, receipt or failed-run
  evidence.
- Preserved: Slack/Notion behavior, production Jira PR 0B–2D contracts, downstream fixed-count
  batching, route/readiness fences, migrations and all external gates.
- Still required: JIRA-T6 real-site account/scope/provider qualification and any separately
  authorized model egress; production Kafka/S3, access overlays, deployment, recovery and Phase
  3–5 readiness/authorization remain unimplemented or unqualified.
