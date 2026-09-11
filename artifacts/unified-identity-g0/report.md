# Shared identity, assimilation and Search: G0 core result

2026-09-11. User authorized the plan in a new branch. Preserved the complete tested MCP worktree
as local commit9133cd02 on codex/mcp-search-current-main, then created
codex/unified-identity-assimilation in fyralis-unified-identity. Main and existing company databases
remain unchanged. No GitHub push or default activation.

## Result and scope

G0 mechanism passes: a real Codex session uses native Search and an identity-decision tool, receives
new trusted fixture Object handles, then returns beliefs that parse and compile against the refreshed
context. Source quote anchoring/identity validation and belief parsing/compilation are the existing
production implementations. The core uses a disposable in-memory registry and synthetic Search
executor; there are no actual combined-path database commits, production retrieval or worker routes.
This is NOT a full end-to-end identity-to-State ingestion qualification.

One corrected paired sample shows semantic value: with a truthfully incomplete initial catalog,
the combined session searches, matches Lantern to existing candidateC1 and retains the milestone
update on h_lantern. The separate pipeline leaves the identity unresolved, subsequently searches,
and returns no_change, dropping that useful update. This supports proceeding to durable integration;
it is not general superiority, production readiness or a reliable performance conclusion.

The new-project control creates one project and retains the August7 checkpoint milestone in both
arms. The unresolved-reference control creates no Object in either arm; both retain the deadline and
unidentified project/owner under company State and open an Investigation. Company ownership does
not bind the company as the ambiguous referent. The combined Investigation asks about checkpoint
completion; the separate one asks which project it belongs to. Neither sample proves optimal inquiry
choice, eventual resolution, or complete coverage of employee understanding.

## Implementation

CodexCliProvider.reconcile_with_identity is an explicit experimental core entry point. It combines
the current material-uncertainty/reconciliation prompt and conservative identity prompt. The gateway
conditionally exposes apply_identity_decisions alongside search_memory. It uses a narrow trusted
callback and invokes no second identity LLM. The existing standalone/native Search APIs and application
defaults are preserved; no generic tool registry, new Object ontology, migration or worker was added.

The combined method requires an accepted identity result before finalization. It allows a temporary
identity_pending projection with zero Objects, but ordinary reconciliation still requires accepted
Object targets and the compiler rejects pending projections. Dynamic Object and State-entry references
are structurally permitted for the candidate only; exact final membership and owner checks remain.
State-entry tokens do not use the h_ namespace; the dynamic schema preserves their real format rather
than accidentally requiring Evidence/Object handle syntax.

Identity wire proposals pass through JSON-mode validation before strict tuple-based domain validation.
This resolves the MCP SDK's decoded-list boundary without relaxing the domain contract. Identity
rejections return explicit non-acceptance and the trusted validation reason. Tool authority fields
remain server-owned; extra caller-supplied tenant/snapshot arguments are rejected.

## Verification

223 targeted regressions pass, including 8 focused core tests. These cover a real loopback MCP call,
extra tool-argument rejection, one new identity with repeat delivery, fabricated final Object rejection,
missing identity acceptance, Search-supplied identity support, unresolved company ownership without
identity binding, pending-context admission rejection, and late State-entry handles/forgery. Existing
provider, reconciliation, runtime, ingestion and identity tests cover compatibility. These legacy
PostgreSQL tests do not imply the new shared path has durable integration.

Strict mypy passes the3 changed source files. Ruff, architecture and generated public contract checks
pass. The contract snapshot changes only the transient pending field and conditional nonempty Object
shape; ordinary nonempty behavior is enforced by validation. Initial unsuccessful checks and live
receipts remain preserved.

## Live comparison

Model gpt-5.6-sol, medium reasoning,240-second per-process timeout. One sample per arm and case;
no scripted Search queries or expected answers in the model inputs. Both arms use the same scenario
sources. The retriever is deliberately synthetic, so successful queries do not prove production
ranking or multi-hop discovery. The model chooses when/what to search; the fixture supplies the
available frozen source response. Input totals come from provider turn.completed usage, not character
estimates; cached input is included in input. Output already includes reasoning accounting as reported,
so do not add reasoning a second time.

| Case/arm | CLI sessions | End-to-end core seconds | Input tokens | Cached input | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| create-combined | 1 | 55.4 | 72,179 | 33,664 | 1,977 |
| create-separate | 2 | 63.4 | 58,838 | 30,080 | 2,349 |
| match-combined | 1 | 50.7 | 76,066 | 61,568 | 1,668 |
| match-separate | 2 | 36.4 | 58,979 | 29,824 | 1,182 |
| uncertain-combined | 1 | 56.3 | 71,702 | 59,776 | 1,958 |
| uncertain-separate | 2 | 41.6 | 57,590 | 29,440 | 1,539 |

The shared session is faster only in the new-project sample and slower in the corrected match and
unresolved samples. Total input tokens are higher in each retained combined sample. Cached fractions
vary substantially, and the arms sometimes produce different useful work. Do not claim a speed,
cost, token-efficiency or statistical reliability win. The three retained pairs are a screen, not
the planned 8-scenario repeated G2 qualification. Provider sessions also are not internal inference counts.

## Failures and comparison corrections

- Initial provider-free checks exposed the old requirement for at least one Object before identity
  and the SDK's Python-list/strict-tuple mismatch. Both were repaired at the boundary.
- The initial live combined creation call finished but failed projection because the test fixture
  left Search allowed after exhausting its budget. The screen was interrupted during the following
  separate case, and its provider child was terminated by the existing cancellation path. Original
  prompts/output/progress and fixture bytes remain. This was a fixture failure, not a semantic pass.
- The next six-unit screen compiled all cases. Review caught the missing-candidate case's incorrect
  candidate_coverage_complete=true. That comparison is excluded. A new corrected pair uses false
  initially and true after the bounded candidate is retrieved. Both original receipts remain.
- A late-State-reference control exposed a test response's non-null stable question on an existing
  belief. The fixture now honors the existing contract; the real State token namespace is tested.

## Lifecycle and next gate

Added one explicit provider core, one conditional identity MCP tool, dynamic trusted-reference schema
handling, 8 tests and a disposable qualification coordinator/scripts. Modified the current reconciliation
projection to represent pending identity without authorizing State writes. No production identity writer,
route hold, durable journal contract, configuration default or database schema was changed. No historical
code/data/receipt was deleted. The successful creation fixture uses in-memory idempotence only; it does
not prove crash recovery or distributed exactly-once effects.

The candidate remains owned by application/provider integration. G1 must connect the existing durable
identity and State writers, refresh frozen Object/binding context with an explicit checkpoint, preserve
Search receipts across that checkpoint, and prevent the normal worker from also consuming the source.
The current semantic loop journals one immutable starting context and fixed State snapshot; silently
rebinding that request or overwriting its saved context would break replay. This requires an explicit
continuation boundary, not calling private commit methods or feeding a fake provider into the pipeline.

Next: implement and prove that narrow durable boundary, then the 8-scenario paired suite and real small
Rook pilot. Retire the extra standalone identify launch only on the adopted native path after those gates.
Standalone identity, historical protocols, native Search compatibility and correction/reconsideration
remain supported. Default adoption, G1/G2, full demo, production operation and broad latency qualification
are still outstanding; no claim that the full approved plan is finished.
