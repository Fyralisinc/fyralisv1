# Goal layer implementation — 2026-09-16

User authorized the preceding twelve-step plan with “Go for it.” Work starts from local main
17783168 in isolated branch codex/goal-layer. Existing company databases, main, historical SQL
and qualification receipts are preserved. The attached design is reference material; the accepted
conversation's boundary/correction refinements govern this implementation.

## Contract and gates

Goal owns a named owner's continuing pursuit. State owns independent forecasts, commitments,
constraints, attributed positions and outcomes. Changing a target does not change a customer promise.
Goal is derived intent, never independent Evidence or permission to execute company actions.
One existing semantic conversation produces independent State and Goal proposals.

G0: explicitly invoked, evaluation-only declared-Goal context uses actual authorized State/Evidence
readers and answers target/forecast/commitment, conflicting-owner and incomplete-evidence cases.
Demonstrate the core's semantic value before persistence or normal runtime wiring.
G1: compact versioned PostgreSQL Goal storage, full support, access, correction, concurrent changes
and exact replay. G2: native/ordinary compilation, scoped admission, journaled rejection and crash
recovery preserve existing State atomicity. G3: frozen paired bounded live semantics and State
nonregression, with prompt/runtime/schema provenance and all call/latency/usage receipts.
An integrated source/identity/Search pilot is a separate final proof from guided Goal examples.

Operations: ADD, REVISE, CLOSE, REOPEN; unchanged Goals require no KEEP. Close reasons: achieved,
abandoned, superseded, invalidated, unmet. Corrections append history. Late achievement does not
erase the original target. Maintenance goals require period-wide evidence before achievement.
Declared Goals are the initial gate; inferred Goals require separate semantic proof.

## Lifecycle inventory before implementation

- Add: evaluation core/cases and immutable gate receipts first; after G0 add Goal contracts,
  admission, bounded context, immutable versions and one forward migration with manifest update.
- Modify after gates: semantic requests/output/compiler/runtime/journal, native provider drafts,
  answer context/release, composition, current operational entry point and relevant tests/snapshots.
- Preserve: Evidence and Object identity, State's atomicity/history/provenance, independent
  commitments/forecasts, source adapters, Search authority, five-batch independent Learning,
  original databases, migrations and historical receipts.
- Supersede: only redundant current-target State for explicitly promoted pursuits, after Goal
  admission succeeds, using bounded adoption cleanup. No wholesale State backfill.
- Retire/delete: evaluation-only runtime wiring after promotion; no second permanent assimilation
  path, generic semantic-entity framework, contribution graph, repeated extraction worker or KEEP.
- Configuration: version prompt/protocol and issue a Goal write capability only after qualification;
  no separate deployed service or permanent experimental feature flag.
- Tests/proof: meaningful lifecycle, provenance, access, retrieval omission, rejected-group and
  crash/replay tests plus frozen semantic cases; historical evidence is never rewritten.
- Documentation: current/journey record actual position, decisions record material choices,
  learnings record demonstrated lessons, todo records agreed later work.

Temporary experiment owner: Goal implementation. Removal gate: G3 adoption or explicit rejection.
Normal writes remain unchanged before core proof; build later layers only after their named gates.
Broader ranking, Learning orientation, dependencies, caches and execution remain outside this release.

## Execution record

2026-09-16: isolated clean worktree created; inspected current code and supersession records.
The verified baseline is 17783168. The execution gates and preserved failed attempts are now
recorded in docs/reports/goal-layer-20260916.md. G0 paired compatibility plus a separate actual
discovery screen preceded persistence. PostgreSQL admission/recovery and bounded live lifecycle
followed. The final normalized-source pilot passed; later history, paging and adoption additions
receive provider-free qualification, not retroactive live proof.

## Integration contracts agreed after current-code inspection

The implementation uses semantic_loop/goals.py for compact immutable contracts/admission and
semantic_loop/goal_store.py for PostgreSQL. Provider transport uses a small goal_wire helper and
sibling goal_updates inside response.finalize; State-review draft/amendment keeps the entire sibling
frozen. The same compiler handles native, ordinary and shared-identity outputs. Malformed whole JSON
remains a protocol failure; a separable malformed Goal branch yields an explicit host rejection.

GoalSnapshot is journaled separately beside Object State: publication watermark, current requesting
access digest, exact versions, selected scopes and completeness. No generic RetrievalSnapshot field
is needed. Initial discovery uses authorized trigger Objects; omitted catalogs cannot authorize ADD
by absence. Host read lookup must journal any expansion within the same frozen publication window.

Goal operations carry canonical IDs only after binding issued handles, complete resulting support,
operation-local Evidence, expected predecessor version, grounded Objects and reason. Extend support
means predecessor support union operation Evidence; replace means operation Evidence establishes the
complete new meaning. Close and reopen retain prior support unless a supported replacement is
explicit. Each resulting version stores its complete support for bounded visibility checks.

Goal admission disposition is frozen before sibling writes. Only accepted-to-rejected is allowed
when transactional Goal admission observes later binding/access/version drift; rejection can never
be retried into acceptance in the same run. Generic database faults leave the saved accepted proposal
recoverable. State and Goal writers remain idempotent; no model call is required to replay a saved
completed attempt. Read release rechecks current support access even for a historical receipt.

Goal store reads rank latest versions before access filtering, avoiding false fallback to an older
public version of a now-private Goal. Access scope belongs to the reader, not permanently to the
principal who first established the Goal. Exact native personal authorship may support a personal
Goal only under semantic first-person declaration judgment; it never grants company intent authority.


## Final accepted-plan coverage

The initial release implements source-derived declared pursuits, all four lifecycle operations,
versioned complete-support storage, shared interpretation with independent rejection, exact recovery,
bounded catalog/history lookup and selected-Goal answering. Owner-scoped paging can find a pursuit
omitted from the 32-head bootstrap without claiming an incomplete catalog proves absence. Lookup
receipts freeze pages and current-access checks across native, ordinary and shared-source recovery.
Selected answering compares authorized target history with State discovery and original-source Search.

An explicit reviewed adoption API retires only selected redundant current-target State entries after
an exact Goal is admitted. The reviewer identifies the entries; no lexical classifier or bulk data
migration is introduced. History and independent forecasts/promises survive. No original database
was cleaned up. The G0 wrapper remains evaluation-only reproducibility code, never installed runtime.

The source-derived path does not add an interactive user-created Goal endpoint. A future endpoint
must first record an authenticated declaration as Evidence and enforce authority to declare for the
owner; merely being able to read a company does not grant that authority. Inferred admission and
broader ranking/Learning/execution remain outside this declared core. G3 results are bounded to the
actual qualified cases; no blanket authority/extraction quality or production claim is made.

## 2026-09-16 — Explicit external declarations

The user now requires UI-independent external Goal creation. Add a callable application service and
thin authenticated POST /goals adapter. Input supplies the exact desired outcome, selected existing
owner/grounded Objects and an idempotency command ID. The backend supplies the authenticated
principal and an owner-specific declaration grant; request JSON cannot select its author or grant.
The authorized declaration becomes original Evidence, then an explicitly created declared Goal.
No model interpretation is required to decide whether the user's explicit intent exists.

Lifecycle inventory: add declaration service/request/receipt, narrow injected authorization policy,
HTTP adapter and database/HTTP boundary tests. Modify composition, public exports/contracts and
operational documentation. Reuse existing Evidence, Object binding, semantic journal, Goal admission
and writer in one borrowed-connection transaction so crash recovery requires no new command table,
scheduler or migration. Preserve source-derived assimilation, State, existing SQL, databases and
proof receipts. Nothing is superseded or retired; this is a second input surface to the same Goal
store, not a second Goal subsystem. No UI, organizational permission engine, inferred intent,
external edit/delete endpoint or deployment is added. No temporary compatibility path is needed.

Gate: authenticated creation with exact wording and author/source provenance; deny by default and
reject unauthorized owner/actor/tenant; exact retries yield one Evidence and one Goal; changed-body
reuse conflicts; faults roll back all effects and leave no stray outbox work. Explicit new pursuits
must work with an overfull existing owner catalog without pretending that no prior Goal exists.
