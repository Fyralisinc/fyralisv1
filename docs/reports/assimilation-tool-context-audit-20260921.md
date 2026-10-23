# Assimilation tool-round context audit — 2026-09-21

## Result

Found and repaired an avoidable candidate-page round: shared-batch lookup remembered cards from
previous lookups but not cards already delivered in the initial prompt. The initial card producer
now seeds the existing source-scoped `lookup_seen` recovery ledger before persisting issuance.
No candidate is removed from the model's initial view or the trusted issued-ID set.

A real PostgreSQL regression failed against the old implementation because the first lookup
repeated initial candidates. After the fix,151 matching candidates with64 already delivered need
64+23 further cards instead of64+64+23. Without an initial page, lookup still delivers64+64+23.
The regression checks disjoint pages, complete coverage, persisted issuance, separate source
pagination, successful State publication and call-free batch replay. The shared-batch and compact
identity suites passed33 tests; the two enhanced source-scope cases passed again. Ruff passed.
This establishes an eliminated redundant page, not measured live latency or token savings.

## Saved conversation audit

The five successful sessions already used one native CLI conversation per batch. Context delivery
uses keyed deltas; Search strips Evidence and Object copies already supplied by those deltas.
The shared MCP surface already returns structured results without an additional JSON text copy.
These mechanisms were inspected and preserved; changing transports or adding another memory layer
would not address the defect found here.

| Case | Initial prompt characters | Tool calls | Search new records | Search context delta characters |
| --- | ---: | ---: | --- | --- |
| Available approval | 59,014 | 3 | 1 | 722 |
| Unanswered approval | 59,067 | 4 | 0 | 43 |
| Truncated answer | 59,064 | 4 | 1 | 692 |
| Conflicting gate | 59,049 | 5 | 1 | 712 |
| Identity expansion | 63,040 | 7 | 0, 0 | 43, 160 |

Delta character counts are serialized diagnostic measurements, not full tool-result sizes or
provider input tokens. Full saved Search debug receipts are not identical to model-facing output.
The identity prompt contains64 initial cards: Project Flux and63 Morgan projects. Its three
lookups were followed by two Searches, identity acceptance and staging. The first Search asked
which Morgan was associated with the migration; the second sought records connecting Project Flux
to the handoff. Neither found new material. They test different premises, so zero yield does not
establish that either was semantically unnecessary. The unanswered-approval Search likewise
justified preserving uncertainty and opening an investigation.

Known input across these sessions remains771,300, including635,264 cached. No per-provider-turn
usage exists in these receipts; tool-call count cannot be equated with provider-request count.
Repeated accounting does not prove repeated full computation. No new live calls were made.

Reproduce the saved audit with:

```sh
python3 artifacts/assimilation-tool-context-audit-20260921/audit.py \
  ~/fyralis-company-trial-alpen/sufficiency-live-20260921-01
```

The adjacent summary.json includes request hashes, ordered tool names and Search yield.
Historical receipts remain untouched. No production database or Alpen process was changed.

## Lifecycle and limits

Modified only shared-batch initial candidate issuance and its regression for runtime behavior.
Added the read-only audit, summary and report. Removed initial-page re-delivery from subsequent
source-scoped lookup. The ordinary prepared-identity lookup already excludes old candidates;
its behavior is preserved. All producers/consumers of lookup_seen and exclude_candidate_ids were
searched. No new APIs, tools, prompts, schemas, migrations, configuration or compatibility branches.
No changes to Search admission, missing-information judgment, staging validation or evidence access.

Updated plan/current/journey/decisions/learnings. TODO unchanged: no new agreed deferral.
Initial prompt size and longer-conversation compaction are not solved by this repair. Blindly
removing evidence, forcing fewer Searches, or replacing historical context with lossy summaries
would require separate semantic evidence. Live saving remains unqualified; Alpen remains paused.
