# Fresh v130 native qualification — 2026-09-26

## Result and limits

One isolated **GPT-6 Sol/high** call processed 18 previously unseen frozen Alpen
records, using two actual Search rounds and seven unique retrieved Evidence
records. It published **31 State entry versions (27 ADD, four REVISE), five Goal
versions (four ADD, one REVISE), nine Objects and 52 current binding rows**.
Exact completed-run replay made zero additional model calls. Production Alpen
v114 remains paused and unchanged.

The source-first audit found no confirmed false claim or wrong owner in this
sample. Fourteen incoming records directly support the new State/Goals; the other
four are an empty section, a context-free PTO reply, a link-only message and a
fragmentary usability concern. Omitting the last is a retention judgment, not
proof of exhaustive materiality. Historical Hardcrash Recovery and the unpopulated
Testnet Launch Testing Plan retain plans in State; active pursuit ownership and
status remain review candidates. Do not claim every possible Goal was captured.
The older base's missing Bitcoin-mainnet Goal remains a separate recorded issue.
This is not full-corpus, production or source-discovery qualification.

## Semantic review

- Ledger, Unchained Capital and Fold receive reported/prospective integration
  Goals; signatures, responsible implementers, product scope and timelines remain
  unconfirmed. Their new Objects were already proposed in the first submission.
- Stefano's integration-readiness Goal retains his ambitious under-week target as
  a desired outcome, not a guaranteed turnaround or mainnet readiness.
- Turnkey's existing product Goal is revised to Earn then borrowing. Earlier
  AAVE/Morpho scope is retained without promising Alpen inclusion or dates.
- Search found later Pikachu closing evidence: zero pods/nodes supersedes the
  incoming intermediate 23-running-pod report. Retained storage/EIPs and the
  unresolved GitOps durability issue remain explicit. Issue Done does not imply
  deletion or that every follow-up was finished.
- Staging verification dates, draft testnet scope, historical wallet-library
  proposals, anonymous partner requirements and technical/article claims retain
  their qualifications; no adoption, public launch or completed integration is
  invented.
- Existing **Alpen (system)** and **Alpen Labs (organization)** are supported
  distinct referents: network deployments/contracts versus company distribution
  work. The model explicitly used that contextual distinction. Kochi and its
  former name Open Finance bind to one newly created project.

Audit is by the working agent against original text, persisted readback and
receipts; it is not independent blinded adjudication. Search did not establish
later Ledger/Unchained completion; absent retrieval is not partnership failure.

## Every detour and its root cause

1. **Setup fence, before model invocation.** An author-reference repair was still
   running when the first frozen snapshot was made. The correct registry fence
   rejected the stale setup. Preserve it; on the next target, finish preparation
   before freezing. No model call or semantic repair occurred.
2. **Stalled CLI input.** The second target waited 434.758 seconds in transport
   with no CLI/model events or usage report. OS sampling showed stdin `read_to_end`.
   Retrying timed `communicate` with input=None could stop sending a large prompt
   before EOF. A delayed-reader regression reproduced this. The existing transport
   now passes a private temporary file as stdin, preserving timeout, cancellation,
   polling and process-group cleanup. The unchanged live retry emitted events
   immediately and completed. No claim about billed tokens for the stalled attempt.
3. **One live validation repair: `goal_catalog_incomplete`.** Restoring a scoped
   lookup unconditionally set an otherwise complete catalog to incomplete. This
   forced three empty owner lookups after joint creation of Ledger, Unchained and
   Fold. The model changed only references/identity envelope when amending; all
   five Goal meanings were already in the rejected submission. `merge_goal_lookup`
   now preserves completeness for reads inside an already covered scope at the
   same watermark. Incomplete catalogs and outside-scope reads still do not gain
   completeness. Canonical Goal admission and publication fences are unchanged.

A separate clone replayed the **unchanged first submission** with its two Search
rounds, original identity lookup prefix and just the original one Goal lookup.
It settled, published and replayed without another model call or amendment.
Persisted parity checks confirm the same 31 State and five Goal versions by owner,
operation, wording and source support. This proves the host repair unnecessary;
it does not rewrite the historical live run into a zero-repair run.

## Observed cost and timing

| Measurement | Completed live invocation |
| --- | ---: |
| Reported input tokens | 664,115 |
| Cached input tokens | 573,696 (86.4%) |
| Uncached input tokens | 90,419 |
| Output tokens | 11,728 |
| Reasoning output tokens, included above | 3,717 |
| CLI seconds | 410.517 |
| Actual Search rounds | 2 |
| Goal lookups | 4 (three caused by the host defect) |
| Rejected stages / amendment | 1 / 1 |

There were two physical CLI attempts: one stalled and one completed. The first
setup failure invoked no CLI. Cached input measures repeated context across
internal model turns/tool actions; one physical process can contain many such
turns. The three redundant lookups contributed repetition, but aggregate usage
cannot isolate their share. Do not promise a measured post-fix token saving.
The record's inline_search_calls=0 undercounts the two actual tool receipts;
this report uses the receipts. Unpriced cost_microusd=0 is not evidence of free use.

## Engineering proof and lifecycle closeout

- 51 focused checks passed across Goal admission, PostgreSQL Goal lookup/runtime
  recovery and CLI diagnostics; scoped Ruff and mypy for the two runtime modules
  passed. The standalone transport diagnostics had already passed 21 checks.
- Added: delayed large UTF-8 stdin regression, covered/uncovered catalog negative
  controls, immutable live/audit/replay artifacts and this qualification report.
- Modified: CLI prompt delivery and Goal lookup completeness composition only.
- Removed: first-poll pipe delivery flag; unconditional catalog downgrade for
  already covered lookup reads. No feature flag or compatibility fallback remains.
- Preserved: prompts v119/v130, native wire v12, capabilities, all schemas,
  migrations and configuration; original failures, actual live repair, exact
  receipts, production pause and existing incomplete/access/identity gates.
- Consumer scan: all canonical Goal lookup, restoration and Search expansion use
  the same merge function. Provider callers retain the same transport signature.
  The shadow Learning script's single communicate(input=...,timeout=...) does not
  have the repeated input=None polling defect and was not changed.
- Remaining: broader unseen-batch quality/cost, the existing full Alpen qualification
  gate and production operation. No claim that finite tests eliminate all possible
  validator errors. No new implementation cleanup deferred.

Plan: [CLI delivery and lookup follow-through](../plans/fyralis-v1-cli-prompt-delivery-20260926.md).
Artifacts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-native-fresh-v130-03/`.
Failures remain in the sibling `qualification-20260926-native-fresh-v130/` and
`qualification-20260926-native-fresh-v130-02/` bundles.
