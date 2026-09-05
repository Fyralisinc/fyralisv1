# Material-claim admission: implementation and bounded live result

Date: 2026-09-02. Branch: `codex/recorded-run-demo`.
Implementation: `0d0bfb86`; qualification setup/last serializer cleanup: `2504b6d4`.

## Verdict

The blanket source-type veto is removed. The corrected, opaque-label live assay retained all six
material qualified reports and created no State from fourteen unchanged historical pollution
records. With those six answers already present, the same Evidence produced six KEEP decisions,
no new versions, and no claimed independent corroboration. This supports the narrow replacement;
it does not establish general recall, long-horizon selectivity, or a full production workflow.

Four physical model calls were used across two executions, below the six-call authorization.
No 200-signal run, Learning, heavy full suite or browser-session restart was performed.

## What changed

- One existing assimilation call decides whether the exact claim answers a specific material
  Object question, preserving source scope, uncertainty, attribution and semantic time.
- Both new and existing questions use that standard. A qualified report can establish a question;
  an existing question is not permission to accumulate vague source-local labels.
- Reused `attributed_report`, `qualified_synthesis`, `governing_fact`, source ceilings, grounding,
  known-type validation, currentness, duplicate prevention, ordinary repair and atomic persistence.
  Known-type/ceiling checks now apply to every establishing basis item even for qualified claims;
  omitted internal claim-form defaults cannot bypass those checks.
- Removed `StateOriginMode`, catalog/projection `state_origins`, ADD/reconciliation `origin`, the
  origin veto and its specialized repair branch. Updated active producers, parsers, schema and
  current public snapshot. A final consumer scan caught and removed one evaluation transport
  serializer's remaining origin field; its existing two round-trip tests pass.
- General prompt/protocol: v45/v20. State-only: v48/v33. Signal catalog: v4.
- No persistence migration, new service, verifier call, extra normal-path LLM call or feature flag.
  Historical migrations, receipts and failed runs remain. The old origin assay CLI is explicitly
  retired; its source/context and pinned historical execution remain available.

## Fixed inputs and proof boundary

Fixture: `benchmarks/material_claim_v1/mixed.json`. Twenty unique records are presented in each
arm: six designed material reports plus exact content from original pollution-boundary records
461–474. The fourteen copied contents and original compressed-source digest were verified.
No source wording, native signal type, expected outcome or production prompt was retuned after
observing either run. The earlier 500-signal failure is not reproduced end to end by this slice.

The warm arm uses scripted, qualified historical answers to the six material questions. It tests
retention/no unnecessary rewrite, not a second independently generated history. Exact Object
binding, source insertion and timestamps are assay-controlled. This is the real semantic loop,
trusted admission, PostgreSQL State writes and replay, but not workflow batching, native connector
normalization, discovered binding, Retrieval/Search, Learning or scale qualification.

## Preliminary execution and blinding correction

`0d0bfb86` / `.demo-runs/material-claim-v1/live-20260902T235449Z` used two calls and passed the
structural checks. Post-run inspection found source/item IDs containing `material` and `historical`.
Those labels could cue the intended disposition, so this run is preserved as preliminary rather
than used as the blinded gate.

Source/item identifiers were then hashed. The frozen content, signal types, seeds, expectations
and runtime prompt remained identical. The second invocation was explicitly capped at four
remaining calls, maintaining the original six-call maximum across both executions. It used two.
Provider-visible IDs were checked to be opaque; expected outcomes were not supplied to the model.
This corrects evaluation leakage, not a failed model answer through prompt tuning.

## Corrected execution

Directory: `.demo-runs/material-claim-v2/live-20260902T235828Z`.
Runtime commit: `2504b6d44cd09ebb98c39de77e9876c2ff5a804d` (clean).
Runtime digest: `d7c00199eadbd00706492037ba2fbfd841b5e5f1baf5745ae118273820a5be83`.
Database retained: `fyralis_state_only_live_b271556bb29a`.
Model: `gpt-5.6-sol`, medium reasoning. No Search or Learning.

| Result | Cold: empty State | Warm: six prior answers |
| --- | ---: | ---: |
| Incoming records | 20 | 20 |
| Physical LLM calls | 1 | 1 |
| New State entries | 6 | 0 |
| KEEP decisions | 0 | 6 |
| Historical-noise entries | 0 | 0 |
| Revisions / closures / SUPPORT | 0 / 0 / 0 | 0 / 0 / 0 |
| Model latency | 27.651 s | 18.839 s |
| Replay calls | 0 | 0 |

Total corrected-execution wall time including setup/export: 53.115 seconds. No failed calls or
semantic repairs. Token/cost reporting from this adapter is estimated; zero recorded cost is not
a claim that usage was free.

## Manual semantic review

Inspected all six cold statements and evidence bases, all six warm KEEP reasons, every omitted
historical input and the before/after State. Counts alone are not the semantic gate.

| Object | Meaning retained | Unsupported upgrade avoided |
| --- | --- | --- |
| Project Alder | Engineering reports deployment awaits outstanding security sign-off | Not unqualified global truth |
| Customer Birch | Customer-stated export condition for renewal | Not a signed renewal |
| Service Cedar | Half the accounts restored, remaining manual recovery, cause unknown | No invented root cause or completed recovery |
| Vendor Maple | Procurement's likely-late assessment, based on supplier reporting | Not confirmed lateness or an invented delivery date |
| Project Willow | Architecture review describes an unavailable certificate blocking deployment | No invented owner assignment or decision |
| Project Juniper | Friday remains approved; Saturday is only proposed | Proposal not promoted to approval |

The fourteen old records contain unexplained status labels/metrics and generic context rather
than specific consequential answers. They remained Evidence even when an exact projection could
support governing facts. In the warm arm, every seeded answer and basis remained identical; the
model did not rewrite wording, duplicate questions or claim corroboration from repeated reports.

Remaining limitations: six designed positives are not an independent broad benchmark. Materiality
and claim fidelity remain LLM judgments, not mechanically proven entailment. The broad cold labels
such as deployment readiness/blocker need longer-history testing before claiming robust future
question identity. This gate does not remove previously polluted State, backfill omitted reports,
exercise independently sourced SUPPORT, or prove performance over 200/500 signals. No such claims
are inferred from this result, and no further calls were made with the remaining allowance.

## Provider-free validation and lifecycle closeout

Focused tests covered catalog, tool contracts, provider schemas/parsers, fused reconciliation,
trusted admission, repair/replay, deterministic producers and the new cold/warm harness. The
128-test contract/provider/prompt group passed. Other directly affected database/evaluation gates
passed; stale expectations were corrected and rerun narrowly, not hidden by skipping failures.
Strict mypy for changed runtime modules, Ruff for changed Python files, current public snapshot,
collection/import checks and `git diff --check` passed. No full repository suite was run.

Test-only stale assumptions corrected: a Jira report is attributed rather than a governing fact;
mixed-source synthesis remains qualified; temporal fixtures declare native type; a predecessor
grounding fixture names its actual approval-dependency question. The REVISE lexical guard itself
is deliberately unchanged. Historical originless response parsing no longer implies rejection at
the wire boundary; parsing remains explicitly separate from trusted admission/live qualification.

Removed now: origin runtime contract/veto/repair and obsolete origin-only repair tests. Preserved:
current State/history, source scope and ceilings, existing specialized non-origin repairs, old
receipts/fixtures/migrations, old demo recording and the running demo session. No temporary runtime
compatibility path remains. Live-result files and PostgreSQL dumps are local immutable evidence.

The browser demo remains on `live-b29b1fa378314875b74373758b766800`, 80 signals/six calls, with no
restart or additional processing. It has not been switched to this contract. The original
implementation checkout's tracked-diff digest remains
`492ae43f878d043dd9f489d95a84a909adce841147e8d63b48eae8b55a2a47e7`.

Records updated: journey/current position, decision 259, claim-admission learning, TODO status and
replacement plan. Prior origin plan is marked superseded rather than rewritten.

## Evidence

- Corrected receipt: `.demo-runs/material-claim-v2/live-20260902T235828Z/receipt.json`.
  Self-digest: `3bbf3341a7b103c78f6b4118ab6053251dadefa2c66cd5bf33f75aeced5e09e6`.
- Raw requests/responses, per-call usage, progress, cold/warm results and tenant exports accompany it.
- Database dump SHA-256:
  `5e542c3ab475a106ce7d66a4ed167a14485346a46006d2c6215c8f3f8ec0d9dc`.
- Both executions' receipt digests and the corrected exports/dump were checked. Their visible
  Evidence contents and production instructions were compared and are identical between runs.
