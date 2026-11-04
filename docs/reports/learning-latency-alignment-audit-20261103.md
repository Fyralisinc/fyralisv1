# Learning latency: product outcome to database work

Audit date: 2026-11-03. Consolidated branch; existing pilot OID608569204 only.
Application source, frozen runtimes, policy and held ledgers remain unchanged. No model call,
reviewer, recovery write, new company copy or later Alpen batch. This is an investigation and a
read-only diagnostic prototype, not an implemented latency fix.

## Outcome and required work

Fyralis should turn new company information into supported, qualified understanding and reusable
capabilities, then make those results useful to Ask and Goals with current authorization. Learning
should investigate meaningful uncertainty, retain contrary evidence and publish only what the
sources support. Its saved work should survive interruption. Those are the product outcomes.

Required work includes faithful observed State, useful question selection, relevant evidence/history
reads, complete current authorization of original inputs (including uncited inputs), receipt
integrity, atomic publication, honest unresolved outcomes and durable replay. Data acquisition and
integrity must be distinguished from reasoning; a fast cursor advance alone proves neither useful
understanding nor a successful Goal/Ask consequence.

The user has explicitly chosen ordered completion of the historical backlog. Current acknowledgement
is1280of10393; at most64transitions/window implies at least143more windows. That queue policy stays
as authorized. This audit targets avoidable work inside each operation, not skipped history or a
new scheduler.

## Trace from product requirement to implementation

| Product requirement | Current boundary | Finding |
| --- | --- | --- |
| Discover and investigate useful company changes | Worker→frontier→question preparation | Ordered windows and saved questions are intentional. Timeout/resume can repeat preparation and model context; do not confuse a progress receipt with useful new understanding. |
| Let the author inspect relevant material | material_context / LearningMaterialDelivery / MCP pages | Pure projection took8ms. Three pages instead trigger three complete native authorization traversals. |
| Keep every original input authorized | CapabilityStore→Learning input contexts→Retrieval/State/inquiry readers | Fresh checks are essential. Their batches are fragmented across recursive historical contexts, creating hundreds of sequential SQL calls. |
| Publish supported knowledge and preserve recovery | Native capability publication, readback, final effect, journals | Fresh fences before/after canonical changes are required. They repeatedly enter the same expensive verifier; do not merge the fences to hide cost. |
| Use learned results in Ask/Goals | compose_runtime learning_input_authorizer and shared capability reader | These consumers reach the same verifier. The code dependency is confirmed; no new end-to-end Goal/Ask timing was measured here. |

## 1. Bounded pages still redo the entire historical verification

Actual authenticated MCP, current delivery code, retained1088context, real native PostgreSQL
authorization on every page, scripted material producer and no model:

| Page | Complete client response characters | Native authorization seconds | SQL |
| --- | ---: | ---: | ---: |
| Initial |99,931|7.236|746|
| Continuation |99,390|6.910|746|
| Final tail |3,347|6.435|746|

Total wall21.208s;2,238SQL statements. All original material reconstructs exactly; existing
source-progress pages/continuation fields are normal renderer additions. The final3.3k-character
tail takes the same verification path as the complete198,660-character projection.

The delivery repair prevents oversized packets. It does not bound the work required to prepare or
authorize a packet and does not reduce total input if the model reads every page. Compared with one
fresh verification, continuations add13.35s in this diagnostic. This is not an end-to-end regression
claim against a live model that previously repeated full restores. Source withdrawal must remain
freshly checked after every model wait; reusing old permission decisions is not the proposed fix.

Paths: codex_search_mcp.py::_read_material_page → codex_cli.py::authorize_material_page →
NativeLearningQuestion.authorize_view → scientific_learning.py::_authorize_resumed_learning_context.
Evidence: current-profile.json, profile_current.py.

## 2. Batching stops inside recursive contexts instead of owning the full operation

A current held1280question check visits99contexts (55distinct seed contexts), including saved
capability provenance. Existing authorization memoization removes some exact repeats, but different
contexts still separately load State support and separately expose source namespaces. The historical
1088fixture enters34recursive batches/80context visits/43distinct contexts; its profile contains
29historical exposure operations and32State checks. There is a union helper, but its scope is the
current recursive call rather than the complete dependency graph.

Current held question, same frozen snapshot/principal/full input, unchanged versus diagnostic
collection followed by the existing readers, then an unchanged control:

| Probe | Seconds | SQL | Connections |
| --- | ---: | ---: | ---: |
| Unchanged before |9.423|963|284|
| Source/State unions |5.698|306|173|
| Unchanged control after |8.668|963|284|

The diagnostic still visits all99contexts, retains55distinct contexts, checks2,637State IDs and
checks83source contexts in two separate historical/current groups. Existing readers complete all
accumulated fresh checks before the read-only operation returns. A separate earlier pair measured
10.365→6.074s with963→306SQL, consistent with the later control. Timing varies; query reductions
are deterministic for these inputs. This is strong evidence for a smaller implementation, not a
production speed or semantic qualification.

The older retained fixture isolates source batching (746→326SQL,4.902s) and source+State batching
(746→233SQL,4.155s); normal warm checks took6.435–7.236s. Do not compare the instrumented/cProfile
12.788s baseline as an unqualified speedup percentage.

Paths: scientific_learning.py::_authorize_learning_contexts, _authorize_source_contexts,
_authorize_learning_state_versions and _check_learning_state_versions; capability_store.py::get_many,
_get; retrieval/postgres.py::_expose_many. These shared functions match frozen09 exactly.
Evidence: current-checkpoint-profile-aba.json, current-checkpoint-profile.json,
batch-readonly-probe.json, current-authorization.txt.

## 3. A small read inherits a large provenance graph

A capability record's receipt contains its full research context plus the prior conversation's
questions/discovery. _get loads p.*, recomputes the basis digest, parses the saved context/prefix,
and recursively authorizes earlier capabilities. This is how a bounded catalog of eight records or
a small page can depend on dozens of older contexts. Integrity/provenance is required; fetching and
reconstructing the whole graph separately for each small read is the expensive implementation.

Stored metadata inventory:54publications/83published records,36.35MB of context JSON text and
62.23MB of prefix JSON text. Median context0.68MB and median prefix1.14MB; maximum prefix3.49MB.
These are aggregate serialized text sizes, not on-disk storage or a measured98MB transfer on every
read. They document the graph's breadth. Do not delete historical receipts to reduce these numbers.

A retained catalog call emitted a reuse marker and only1,199characters after already delivering
the exact records, yet its native callback still took5.745s. The output cache reduced wire bytes
while the complete input verifier still ran. Other catalog pages returned different records;
the audit does not call those reads semantically redundant.

Paths: capability_store.py::_get/_basis_digest, scientific_learning.py::_authorize_capability_basis,
providers/learning_material.py::capability_page, scientific_learning.py::read_capabilities.
Evidence: retained-inventory.json, current-authorization.txt, existing006events.

## 4. Several apparent optimizations do not target the measured cost

Pure material projection/handle issuance took0.008s for this198kview. Fresh authorization database
execution took4.2–4.8s in warm historical runs, while connection creation took0.43–0.53s. The held
question used6.44s in SQL execution and0.65s opening connections. JSON/schema micro-optimization or
pooling alone cannot explain away this measured database fan-out.

Retained006publication and final submission callbacks took13.725s and10.360s; catalog reads took
about6s each. Those are frozen live observations, not current patched full-operation timings.
They are the next important consumers of the shared verifier. Receipt saving already suppresses
unchanged large context rewrites, and exact repeated Search has an existing reuse check. Those
controls should be preserved rather than replaced by another general cache.

The57.1s measured callbacks in an older250.2s native contact do not explain the whole session.
Initial setup, transport, model processing, serialization and scheduling were not fully separated.
Machine sleep independently affected other wall gaps. This audit makes no pure-model-time claim.

## Core cause and smallest proposed change

The current implementation uses a large research/provenance object as the input to both knowledge
reasoning and frequent access checks. Shared authorization is batched locally, but recursively
follows accumulated historical contexts. Thus a small delivery operation pays for reconstructing a
large historical graph. Output-size limits do not bound that work. Source-only repairs also do not
change frozen/running runtimes until explicitly promoted.

First make the existing fresh operation own one complete authorization union across its dependency
graph. Reuse the existing source/State/retrieval readers; preserve separate principal, snapshot and
historical/current groups. Verify every original input, including uncited ones. Keep permission
results operation-local, mark success only after every required check succeeds, and discard all
tentative state after failure. Publication and post-publication remain separate fresh boundaries.
The read-only experiment identifies this as the strongest small first change.

Then profile the actual native prepare/Search/publication/submission/page flow again. If immutable
receipt parsing or graph acquisition still dominates, simplify that specifically while retaining
receipt-integrity/tamper detection and fresh visibility checks. No new graph/cache framework or
blanket limit/deadline increase is justified by this audit. Restore can remain available for actual
context loss, with ordinary deltas for continued research.

## Implementation proof required before promotion

1. Focused failing work-count regression through the actual recursive native caller. Repeated or
   overlapping historical contexts must not multiply source/State database batches.
2. Exact successful result and receipt parity; full input membership unchanged. Separate principal,
   snapshot and historical/current purpose remain isolated.
3. Withdrawal of cited or uncited source/input still denies; restoration and explicit correction
   complete native publication. Failure/rollback must clear tentative success.
4. Same held1280data, actual MCP page/preparation/Search and successful publication/submission;
   fresh post-save checks and provider-forbidden cold replay. No replay of committed/ambiguous effects.
5. Matched full-operation measurements after mechanical gates; distinguish host savings from model
   time and perform only authorized bounded live qualification. The read-only prototype does not
   qualify its reordered checks for publication, exception ordering, fault recovery or production.

## Remaining boundaries

No latency patch, runtime promotion or live-model trial was performed. The pilot remains held at1280,
unknown007and earlier unknown ledgers are unchanged;1255+stays paused. Old10393completion and the fresh
111observed versions through10504→Learning→Goal/Ask still need proof. All five apps remain alive.
Ask/Goals share affected readers by code wiring, but their current full-host latency was not measured.
Meaningful company understanding, source attribution and useful decisions remain semantic gates;
this audit and its query reductions do not prove them or eliminate unrelated factual errors.
