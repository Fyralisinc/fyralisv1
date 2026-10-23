# Incremental tool context qualification — 2026-10-01

## Changes and boundary

The native session now carries a prepared context before **and** after identity
resolution. Each operation checks the current access/snapshot and canonical row
versions in a short repeatable-read transaction. A matching cache advances only
append-only Search/document inputs. A changed root, identity result, principal,
configuration, canonical row, snapshot, or incompatible request rebuilds normally.
Nothing persists an authorization cache across process recovery.

Search applies each new saved result and its question-scoped State discovery once.
It does not rerun initial State discovery or every prior Search. Document additions
preserve prior discovered State/support, coverage limitations and Goal catalog scope,
merge authorized records, expand the requested Goal scope when needed, and rerender
with the new Evidence. Initial State roots must remain equal for this shortcut.
Repeating the same tentative identity plan can advance its existing preparation after
reapplying and checking its private writes; a genuine identity change still refreshes.

Goal-only reads shallow-copy the execution container and replace Goal snapshot/receipt
tuples. They reuse the immutable State selection and vectors. The normal turn projector
still updates Goal pages, capability/budget information and Investigation authorization.
Bad batches and unknown cursors fail before preparing context. Receipt-save failure
cannot advance the cache. Freshness and incremental work have separate timing phases.

## Measured saved-data results

All probes used the stopped V45 database through SQL read-only connections. Model and
embedding calls were forbidden; only existing cached vectors were usable. Discovery
cache INSERTs were suppressed. Source databases and historical bundles were preserved.
No model answers were reviewed.

| Preparation work, same saved progression | Fresh rebuild | Incremental |
| --- | ---: | ---: |
| Two Search additions | 12.834 s | 2.339 s |
| Three document additions | 20.239 s | 1.567 s |
| Three Goal history reads | 21.424 s | 0.164 s |
| **Total of these eight operations** | **54.497 s** | **4.070 s** |
| SQL statements | 6,885 | 584 |

Every step produced an identical turn and request, including Goal receipts. This is a
saved membership progression at a fixed transaction, **not** a replay of the entire
model session. Actual Search execution, tentative identity writes, MCP transport,
publication and provider reasoning/output are outside these numbers. Initial preparation
(5.247 s in this probe) is also outside the eight-operation total.

A separate session-level probe ran three Goal calls **before identity resolution**.
They took 0.368, 0.640 and 0.630 seconds including the registry fence, request authorization
and canonical stamp, with exact page/turn/receipt parity and 37 SQL statements per call.
Receipt persistence was suppressed for read-only protection; transport and publication
were not measured. Fresh baseline oracles used 1,060–1,082 queries and 10.389–16.637 s;
wall times varied with local load, so query elimination and exact parity are the stronger
mechanical evidence. The earlier same-transaction Goal microprobe was 6.504→0.107 s.

These results demonstrate removal of repeated computation. They do **not** establish
that V42's 111.853 seconds of total tool time is now below 20 seconds. Actual backend
Search and necessary identity-context preparation remain. Canonical Search programs
already run with four workers; adding threads around mutable sessions/private writes
would not remove those dependencies. No extra backend parallelism was added without a
measured need on the active backend.

## Cheap failures caught and corrected

The saved-data gate caught two mistakes in the first candidate before live spending:

1. Document updates reset existing Search coverage limitations. Preserve computed
   context metadata while updating records; test inherited coverage explicitly.
2. Document updates accidentally expanded Goal scope using final Search-support
   Objects. The displayed Goals happened to match but history receipts differed.
   Merge new document Objects into the previously requested catalog scope instead.
   Compare exact requests/receipts as well as visible turns.

The expanded assimilation gate also exposed a preexisting native schema mismatch:
reference enums used short R IDs, while dynamic Evidence/Investigation patterns still
required canonical h_/ih_ IDs. The shared boundary now maps those patterns as well;
exact decoder membership remains mandatory. The real MCP demand-lookup/revision case
that found it and nested schema regressions pass. No source text or persisted IDs change.

Record ordering after support hydration is retained explicitly. These are regression
cases, not reasons to weaken the parity gate.

## Verification and lifecycle

The expanded assimilation gate includes native MCP, document continuation, unresolved
and resolved Search/Goal interleavings, canonical same-count edits, ACL revocation,
receipt-save failure, preview rollback, final publication and interrupted recovery.
The separate runtime/Goal gate covers ordinary/staged consumers (74 passing tests).
The final core gate passed40tests; the schema/reference/MCP gate passed69tests.
These suites overlap with the assimilation gate and must not be added blindly. Static typing,
architecture, public contract snapshots and changed-file lint checks passed.
Final combined gate: 507 passed, zero failures/skips.
Across the final gates there are 582 distinct passing tests (deduplicated by test ID).
After integrating the independently committed schema fix (`65f51372`), all 34 focused
reference/MCP/context tests passed again, along with typing, architecture and contracts.
`verification-summary.json` records counts, static checks and hashes of the changed runtime files.

Added: internal transient preparation stamp, incremental advancement, early Goal-input
validation, timing phases and regression gates. Modified: native session turn/resolve/
Goal paths and the shared projector. Removed: deep copying State/vectors for Goal reads,
Goal-only reranking, discarding every unresolved prepared context, and unconditional
broad reconstruction on compatible append-only tool changes.

Preserved: full preparation on genuine dependency changes or cache misses; ordinary/
staged APIs; canonical identity/publication and current authorization; all old receipts
and databases. No persistent schema, migration, configuration, model, worker or feature
flag change; native dynamic regexes now enforce the already-advertised short-reference wire. No temporary compatibility branch and no agreed deferred cleanup; todo.md
therefore remains unchanged. Current/journey, decisions and learnings record this change.
The broad Alpen run and its heartbeat remain paused; zero live model calls in this work.
The other task's isolated V46 qualification used `65f51372` and excludes these context
latency changes; its timings cannot qualify this candidate.
The existing full refresh on genuinely changed identity inputs was deliberately retained:
source attribution and newly relevant State can change even when some root IDs overlap.
This work removes redundant refreshes, not the discovery needed for those changes.

## Proof files

External immutable source bundles remain under `/Users/rachinkalakheti/fyralis-company-trial-alpen/`.
New evidence is in `incremental-tool-context-20261001/` there:

- `profile_sequence.py`, `sequence-profile.json`: fresh versus incremental progression.
- `profile_reads.py`, `read-profile-unprofiled.json`: Goal core microbenchmark.
- `profile_session.py`, `session-profile.json`: session freshness/Goal probe.
- `audit-findings.json`: candidate failures and corrections, provider-free boundary.
- `assimilation-gate.xml`: preserved first gate with the dynamic-ID schema failure.
- `assimilation-gate-final.xml`, `runtime-gate.xml`, `final-core-gate.xml`,
  `reference-gate.xml`, `post-integration-gate.xml`: corrected integration results.
- `sequence-final-parity.json`: final ordering/metadata parity confirmation.

The probes import the candidate checkout through `PYTHONPATH=src:.` and use the existing
retrieval-latency virtualenv. They fail rather than request missing embeddings.
