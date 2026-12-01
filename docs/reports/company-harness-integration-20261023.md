# Company harness integration and first implementation slice

2026-10-23. Work in progress; this report is not a full-system completion receipt.

## Requirement and selected source

Build the company harness on the latest consolidated product and Learning work, with formal
shared contracts and recoverable actions. The human authorized implementation in a new branch.
`codex/company-harness-20261023` starts from `78e10454` plus the actual working source preserved
in `b28a5203`; `9a4a2a04` additionally preserves three existing qualification scripts. No stash,
reset or company-data copy was used. Untracked original run artifacts remain in place.

`82b139f6` integrates main's history while retaining the newer consolidated implementations of
overlapping runtime, migration, tests and product paths. Main's old prompt family is v75/v79;
the preserved checkout uses v85/v123/v145 and the unified Ask/founder journey. Incoming standalone
assimilation handle/state-vector helpers are superseded by current native-wire and inline State
ranking implementations; older main-only fixture/operator paths were not reintroduced into the
active runtime. Their originals remain in main's Git history. This is source selection, not proof
that every historical experiment remains enabled.

The latest `codex/learning-first-class-capabilities` tip `2c141e75` also contains composition
repair `e859e2f8`. Its freeze commit `a8b07329` overlaps an older consolidated snapshot. Apply
only the incremental a8b→2c141 capability changes to current source, rather than replacing the
latest Ask/product tree. Resolve six actual intersections:

- Keep both ordinary user-message and capability context in semantic requests/runtime.
- Keep both unified human feedback and attributed capability-inquiry replies in original intake,
  with their distinct immutable source IDs and descriptions.
- Retain product-message migration094 and capability migrations094–096 under their original
  filenames; manifest entries, not a reused historical number, identify migrations.
- Recompute the public contract snapshot from the combined exported contracts.

The older Operating Program library branch was inspected. Its private Markdown publication/CAS
and artifact-recovery patterns are reusable evidence, but its parallel canonical program store
is not installed alongside the newer first-class capability lineage. L2 must extend that selected
lineage with execution bindings and reuse useful artifact mechanics, without two current ability
stores. This is an explicit replacement choice, not omission of an unexamined branch.

The active preview pointer names founder-journey runtime `1a5a81ef…`, pid37509 at initial inventory.
No serving process, host ledger, model allowance, company database or human pause is changed.
Source changes and frozen serving qualification remain separate.

## Formal specification and tasks

The [implementation specification](../plans/fyralis-company-harness-implementation-spec-20261023.md)
adds exact contract rules, an integration inventory, ordered work packages, action transitions,
concurrency/recovery requirements, generated-code isolation requirements and golden Alpen cases.
The [delivery plan](../plans/fyralis-company-harness-tools-execution-abilities-20261023.md) remains
the overall scope. Later packet schemas become exact at their preceding core gate.

## Implemented boundary

New `fyralis.tools` contracts and dispatcher reuse foundation.Contract, PrincipalContext,
AccessLabel and Clock. Registration is versioned and host-owned. Current grants/connections,
resource closure, input-to-destination compartment flow and output schemas are checked. Ordinary
reads cannot invoke writes. A withdrawn version cannot be silently replaced. Prior private tool
outputs carry labels into subsequent writes through trusted work-context input, not model claims.

The PostgreSQL action executor persists intent before dispatch, claims through compare-and-set,
records append-preserving transitions, and preserves uncertain effects. Replay does not resend
confirmed or uncertain writes. Corrections can link a previous known-failed action. A durable
acknowledgment hook preserves provider identity before readback; reconciliation is a separate
registered read callback. No general exactly-once guarantee is claimed.

Initial operational Jira issue-read/comment-create and Slack history/message-post adapters use
separate installed connections and a one-attempt HTTP transport. Writes require native readback;
provider errors cannot become generic write retries. These are four initial operations, not the
full required breadth. No live company connection or external message is created by this work.

## Proof and remaining gates

Source integration: complete capabilities suite (16 checks), native unified Ask interaction
(16 checks), capability core/signal catalog (18 checks) and source compilation pass. These are
controlled native/provider-free checks, not new model or business-operation evidence.

The tool suite covers schema correction, scope/destination correction, revocation/rotation,
withdrawal, duplicate JSON/nonfinite input, real PostgreSQL concurrent claim/replay, lost response
reconciliation and real loopback Jira/Slack HTTP writes/readback. Exact final checks and open
requirements are recorded at each packet closeout. Connected Alpen accounts and actual reviewer/
demonstrator participation remain open; do not substitute the controlled HTTP servers for them.

Observed failures retained as lessons for this slice:

- Stale September HEAD/index locks blocked branch creation. Verified no active writer and removed
  only empty stale locks; original source was then committed before integration.
- A full freeze merge mixed older snapshots with current source. Resolve using the selected
  consolidated baseline plus incremental capability changes, retaining both human source kinds.
- A reconcile callback signature mismatch passed rejection checks but failed the successful lost-
  response recovery. Correct the callback contract and verify actual recovery plus protocol typing.
- Replacing FORCE in the exercised default fixture exposed a transient connection-close race.
  Add the same bounded no-client wait used by the existing native fixture; never evict clients.

## Cleanup

The initial failed fixture teardown retained `fyralis_test_7eedd8c33d7c`, OID561946419. It is identified
by this slice's new tool schema plus the exact unified-Ask fixture request. It is an empty synthetic
fixture database, not a company-data copy. Preserve this failure receipt, recheck exact identity
and current clients, then retire without FORCE. Other currently running test fixture databases
must not be dropped by catalog pattern. Final absence/free-space receipt follows below.

No compatibility flag, duplicate executor, application scheduler or background recorder has been
enabled. Existing capture connectors and checkpoints remain. Pending C2 coverage, product work
integration, tool generation, demonstration learning, maintained outcomes and actual adoption
remain implementation/qualification work, not completed features.

## Provider contracts consulted

Operational request/readback design was checked against the official
[Jira issue-comment API](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/)
and [Slack chat.postMessage API](https://docs.slack.dev/reference/methods/chat.postMessage/).
Installed account scopes, provider behavior under response loss and connected qualification are
still operation-specific gates; the documentation does not grant an Alpen operation.

Cleanup receipt: `{"absent": true, "clients": 0, "force": false, "free_bytes": 36143792128, "retired_database": "fyralis_test_7eedd8c33d7c", "verified_oid": 561946419}`.

## First-slice final verification

- 30 tool tests pass, including the actual native Evidence reader, PostgreSQL CAS/replay,
  acknowledgment recovery for both HTTP adapters, post-ack revocation recovery, explicit linked
  corrections, cross-tool label flow and baseline upgrade/rollback/idempotent migration replay.
- The integrated capability suite (16), unified Ask suite (16), and issued-Goal scope/native recovery
  controls (5) pass. The >8 issued Object fix from main was ported into the current provider schema
  and canonical GoalLookupCall, retaining uniqueness, issued-handle checks and current cursor scope.
- Focused implementation typing and Ruff checks, exported-contract snapshot and new-component
  dependency checks pass. No unrelated application suite or live model is used as a substitute.
- A late dispatch-authority metadata addition initially mismatched SQL placeholders/parameters;
  actual PostgreSQL success/recovery checks caught it. The corrected prepared→submitted record
  preserves both preparation authority and the actual dispatch authority, and all 30 tests pass.

The initial DB receipt above is preserved; every subsequent owned synthetic test/upgrade database
is retired by exact-identity/no-client checks without FORCE. Current unrelated databases are not
selected for deletion. Concurrent founder-journey/preview source edits remain untouched and are
not claimed as harness changes or as verified frontend behavior. There is no new production
compatibility path to retire. No raw corpus, company snapshot or copied run bundle was deleted.
