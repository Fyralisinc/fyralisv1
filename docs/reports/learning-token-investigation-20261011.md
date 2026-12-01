# Learning token investigation and optimization proposal — 2026-10-11

The main cost mechanism is a growing research conversation carried through many tool
rounds. The model receives substantial new context on each Search, while instructions,
Goal orientation and administrative work also repeat. High cache reuse masks this
growth in the uncached count; it does not make the conversation small.

The simplest supported intervention is to keep the research depth and make its delivery
incremental: deliver stable orientation and publication rules once, return a small
explanation acknowledgement, and let the model decide whether more inquiry pages are
useful. The next larger intervention is focused, explicitly expandable Learning Search,
using the pattern already present in Assimilation. Do not replace the research core,
truncate evidence, lower the model, add another semantic judge or shorten explanations
to an arbitrary quota.

This is an investigation and an offline delivery experiment. Current runtime remains
v41/prompt53. No optimization is deployed and no additional model call is made.

## Evidence and accounting

The audit reads the three exact continuation requests, ordered domain-tool arguments
and results, CLI diagnostic events, and directly observed MCP response sizes from the
v40-03, v41-04 and v41-05 bundles. It counts each top-level `turn.completed` usage once;
the same usage in a process-completion tail is not counted again. All input receipt
hashes remain exact after analysis.

Executed [audit](artifacts/learning-token-investigation-20261011/audit.py),
[machine-readable measurements](artifacts/learning-token-investigation-20261011/analysis.json)
and [host-core proof](artifacts/learning-token-investigation-20261011/host-core-proof.log)
are retained separately from the original failed and completed bundles.

| Session | Reported input | Cached input | Fresh input | Output | Seconds | Recorded tool replies |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v40, transitions 129–192 | 5,608,078 | 5,426,688 | 181,390 | 17,034 | 731.6 | 54 |
| v41, transitions 193–256 | 8,980,684 | 8,791,040 | 189,644 | 26,230 | 1,136.9 | 65 |
| v41, transitions 257–320 | 11,207,561 | 10,958,976 | 248,585 | 25,360 | 932.2 | 67 |
| **Total** | **25,796,323** | **25,176,704** | **619,619** | **68,624** | **2,800.8** | **186** |

There are 155 recorded research-tool requests and 32 inquiry lookup replies: 187
domain invocations. One publication call throws before producing a domain reply.
These are tool operations inside three CLI sessions, not 187 proved backend inference
requests. Batching and exact per-inference usage were not retained. The sessions yield
ten provisional accounts, seven new inquiries, two updates and one identity reuse;
they add no learned State. Fresh input averages 61,962 tokens per research account.

Reasoning output is 14,609 tokens, a subset of the 68,624 output total. It must not be
added again. Output also includes generated tool arguments and ordinary messages.
The final `{"status":"completed"}` response is only 80 bytes per session; it is not
representative of the generated work. Recorded research-tool arguments alone total
164,558 compact UTF-8 bytes; lookup arguments were not captured in that sink, so their
exact repair choices cannot be reconstructed from it.

OpenAI's [usage documentation](https://developers.openai.com/api/docs/guides/agents-api/observability)
explains that instructions, tools, history and tool results contribute to input, and
that output includes tool arguments and reasoning. Its
[caching documentation](https://developers.openai.com/api/docs/guides/prompt-caching)
describes reuse of an unchanged prefix. Those principles explain the mechanism;
the exact counts above come from our saved receipts. No model-specific dollar charge
is inferred from the 97.6% cache rate or from an unavailable billing receipt.

### What was introduced into the conversations

Initial prompts total 392,048 bytes; direct HTTP response-body observations total
4,564,215 bytes. The latter includes MCP envelopes, schemas and protocol traffic.
The normalized substantive domain replies independently total 4,291,370 compact
UTF-8 bytes. These measurements are not interchangeable and must not be added together
as if they were separate evidence deliveries.

| Substantive reply producer | Bytes | Share | Operations |
| --- | ---: | ---: | ---: |
| State + original-source Search | 2,235,935 | 52.1% | 24 |
| Complete original-source pages | 679,887 | 15.8% | 50, including five unavailable-source responses |
| Exact State/history reads | 439,961 | 10.3% | 43 |
| Explanation saved + publication rules/schema | 399,057 | 9.3% | 12 |
| Inquiry existence lookup | 269,568 | 6.3% | 32 |
| Selection and later preparation | 263,328 | 6.1% | 12 |
| Submission feedback/acknowledgement | 3,634 | 0.1% | 13 replies |

This is an emitted-payload decomposition, not field-level billed-token attribution.
A record introduced early remains in the conversation during later reasoning and
tool rounds. A small rejection can therefore carry a large accumulated context again.
Conversely, a large useful source read may be essential even when it increases usage.

The initial frontier JSON is 99–104 KB per session, plus approximately 29 KB of
instructions. Its complete 64 State observations occupy 54–57 KB. Open question titles
occupy 15–17 KB, and the 16 resumable inquiry contexts occupy 15–20 KB. Goal orientation
is 9,308 bytes. The title list grows from 103 to 109 open cases; capacity is now 1,000.
All complete initial requests pass the existing transport limit. Neither these logs
nor the absent compaction marker establishes the provider's internal context behavior.

## The intended system and the actual path

The product objective is autonomous company understanding: connect facts across time,
find constraints and mechanisms, challenge an earlier account, preserve useful latent
patterns, and retain the next evidence that could change our understanding. Opening
questions, consuming a frontier or passing references are means to that objective.

Learning is a separate worker from Assimilation. Assimilation admits source-grounded
observations; Learning investigates what their relationships establish. The ordinary
worker freezes access and a cutoff, takes a bounded frontier, and uses one native
conversation to choose and investigate up to four questions. The model owns relevance,
meaning, novelty, competing accounts and when further investigation is worthwhile.
Trusted code owns identity, access, exact support, write admission and durable recovery.

```mermaid
flowchart LR
    A[Assimilated observed State] --> B[Freeze frontier, Goals and inquiry orientation]
    B --> C[Model chooses consequential questions]
    C --> D[Search, exact State reads and original sources]
    D --> E[Model develops and revises explanation]
    E --> F[Mechanical checks and publication]
    F --> G[Learned State or evolving inquiry]
    G --> C
```

| Component / integration | Current behavior and purpose | Efficiency implication |
| --- | --- | --- |
| Background worker | Runs independently after qualifying completed Assimilation units; freezes the job and loops over frontier passes. | No extra semantic reviewer is hidden here. Three recorded sessions do not mean three inference requests. |
| Frontier and durable work | At most 64 observations, support-maintenance obligations and subject opportunities; relevant inquiry shortlist rotates across 16 cases. | Broad discovery is intentional. Do not cut complete observations or turn a fair subject review into a mandatory research paper. |
| Goal orientation | Existing desired state and supported Gap/Next/Outcome releases guide consequence; they are not factual support or authority. | The same 9.3 KB orientation is repeated in prepared/Search replies even though it is already in discovery. |
| Question selection | Model may leave slots empty; required belief maintenance takes priority; useful inquiry resumption is explicit. | Four slots are a scheduling boundary, not a quota. Reducing slots without preserving pending work is not a safe token fix. |
| Preparation | Loads issued State histories, eligible owners, target/inquiry and the index; first question is prepared with selection. | This handoff is already compact and source-free until retrieval. Repeated preparation is not the main observed cause. |
| State Search | Finds matches, then loads owner/grounded-neighbor trajectories and merges them into the question. | Later rounds automatically widen both retrieval and history expansion. Many new index rows enter the long conversation. |
| Source Search | The same call searches authorized original Evidence under the frozen snapshot and retains coverage and anchors. | Valuable blind-spot protection, but delivery carries the full general Retrieval bundle, request/plan metadata and sources. |
| Exact reads | Complete statements and provenance; source/history paging selects whole records, up to six and approximately 24 KB, with an intact oversized single record. | Paging is necessary for large scopes. Started pages must finish; no obligation to read every possible scope. |
| Material reuse | One conversation-wide index catalogue, explicit question eligibility and source-search append deltas. | Existing index reuse works: 2,018 distinct versions, **zero index redeliveries** across the three sessions. Another index cache is not the repair. |
| Working explanation | Full, qualified account is saved before publication; new evidence requires refreshing it. | Preserve this semantic work. The reply echoes the account and resends all publication instructions/schema each time. |
| Inquiry lookup | Fuzzy lexical candidates, exact issued IDs, scope-safe reuse and model novelty explanation. | Host permits partial delivered review; two model instructions still demand every matching page. |
| Meaning/admission | Model supplies cases and exact observed quotes; host checks references, support, owner/target and the declared publication policy. | Necessary containment, not proof of insight. No extra judging model is called. |
| Publication / recovery | Acknowledged research precedes mutation; accepted siblings persist; journal recovery and completed replay require no model. | Arithmetic publication failure was recovered with zero calls. Storage recovery is not a reason to redo research. |
| Future use | Learned State enters ordinary State; inquiry working_state feeds later inquiry orientation and intake. Full research also remains in journals. | These ten accounts did not add learned State. Their value is provisional; spending must be judged by retained understanding and future usefulness. |

Sources: `app/learning_worker.py`, `semantic_loop/scientific_learning.py`,
`providers/codex_cli.py`, `providers/codex_search_mcp.py`, `providers/learning_material.py`,
`app/learning_goals.py`, `semantic_loop/learning_assessment.py`,
`semantic_loop/inquiry_lookup.py`, `semantic_loop/investigations.py`, and shared Retrieval.

## Causes, ranked by leverage and confidence

### 1. Accumulated context multiplies every avoidable round — observed mechanism

The three sessions contain 54, 65 and 67 tool replies. Earlier question material remains
while the model investigates later questions. This explains why 130 KB initial requests
can accompany millions of cumulative input tokens. It does not establish how many
individual inferences occurred or exactly how many tokens a particular packet caused.

Long continuity has semantic value: the model can retain its initial hypothesis and
revise it after a source contradicts it. Unchained is an example. Splitting each question
into a new session would discard unrelated context, but adds handoffs and can lose
cross-question connections. The receipts justify improving this existing conversation
before changing the worker into a multi-session or multi-agent architecture.

### 2. Search depth automatically becomes breadth — confirmed code, quality tradeoff untested

`_execute_search` computes `breadth = 2 ** min(search_ordinal - 1, 2)`.
The first, second and third/later searches therefore use factors 1, 2 and 4 regardless
of whether the model asks a broader question. Per State query, the maximum grows from
8 to 32 Objects and 16 to 64 entries; source results grow from 8 to 32. The trajectory
loader may examine 24 to 96 Objects and project 8 to 32 versions per Object.

Across 24 Search calls, the native delivery introduces 2,018 State index definitions,
unique within their respective sessions, occupying 1,155,877 bytes across
preparation/Search contexts. Exact-read tools fetch
200 distinct State versions within their respective sessions, plus the already-complete
discovery observations. This disparity identifies substantial navigation volume; it
does **not** prove the unread previews were irrelevant. Previews help the model find
connections and contrary cases. Broad source retrieval also supplied real useful evidence.

The core distinction is depth versus breadth: following a narrow dependency should not
automatically expand every neighboring history. Preserve expansion, but let the model
request it. Assimilation already has focused/expanded Search with a small default,
unchanged broader access and context deltas. Reuse that approach for Learning rather
than adding another retrieval system or imposing a new hard depth cap.

### 3. Exhaustive fuzzy inquiry review contradicts the repaired host — confirmed

The native prompt says "Read all returned pages"; publication guidance says "review
every page." The native correction feedback instead says "Read further candidates
when useful." Current `review_inquiry_opening` accepts an actually delivered,
available same-scope candidate and a novelty explanation; it does not require perfect
review of every fuzzy match. Exact duplicate handling and authorized reuse remain
separate host controls.

Eight successful novelty lookups return 27–78 possible matches each. The model reads
26 successful pages: eight first pages and **18 continuation pages**, carrying 170,636
additional bytes. This is primarily an unnecessary-work opportunity, because each
pagination round also carries the accumulated conversation. It will scale poorly as
the pool approaches 1,000. A lexical overlap of two non-stop terms is candidate selection,
not evidence that all returned questions deserve a semantic comparison.

The actual Mosaic reused inquiry is the **first ranked result on the first page**.
The extra pages do not explain that successful reuse. This one case does not prove
that every later page can always be skipped: pagination must remain model-directed.

There are also six lookup focus rejections, including five in one session. The saved
sink retains these errors, but not their lookup arguments; the precise choices cannot
be diagnosed. Focus is a ranking hint, already optional in the callback. Native prose
unnecessarily requires `focus_objects`. Make that optional in guidance, and, when a
supplied focus is invalid, return the question's actual eligible owner handles as
actionable feedback. Preserve the validation and never grant access from guessed IDs.

### 4. Repeated orientation and publication delivery — directly removable

Goal orientation is unchanged within each pass's prepared/Search contexts.
After its first tool delivery per session, another 297,856 value-bytes repeat.
Twelve explanation acknowledgements return 313,752 bytes of publication instructions,
38,568 bytes of schema, and 42,129 bytes of the explanation the model just supplied.
These copies add no new evidence or semantic judgment. They remain in conversation
history and the canonical explanation is already durably saved.

An offline projection delivers Goal orientation once per session, publication
instructions/schema once when first needed, and a small saved-explanation acknowledgement.
It reconstructs every original tool reply exactly using those delivered values and the
original explanation argument. It retains all evidence bodies, statements, quotes,
IDs, per-question eligibility, coverage and source/page progress.

The minimal experiment reduces 4,291,370 to **3,687,183 bytes: 14.08% less substantive
reply data**, saving 604,187 bytes. A more generic field-delta prototype saves 14.66%.
The extra complexity buys only 0.58 percentage points, so do not adopt a generic
context-diff framework. These are serialized-byte savings, not measured token,
latency or dollar savings. The offline representation is not yet a valid replacement
for the current typed MCP schemas; its explicit retention semantics need implementation
and native delivery checks before a model sees it.

### 5. Repairs and detailed publication add work, but are not the main payload cause

Five unavailable-source reads, one quote correction, selected-read continuation
feedback, the cross-owner selection veto and a publication overflow are real events.
The host defects were fixed and the acknowledged overflow result recovered without
another model. Rejection bodies are small relative to Search; their extra rounds can
still be expensive because the conversation is already large. Do not attribute all
25.8 million input tokens to reference failures.

Working explanations and assessments are substantive generated output. All ten results
are provisional inquiry accounts. No learned-belief publication was attempted here,
so zero learned State cannot be causally assigned to the two-case rule or raw-source
publication boundary. Those boundaries constrain expressivity and deserve separate
semantic evaluation; relaxing them to reduce tokens would conflate optimization with
changing what the system claims to know.

## Smallest implementation sequence

1. **Remove exhaustive administrative work.** Align both Learning prompt producers
   with the existing host: review the strongest delivered possibilities, reuse an
   equivalent inquiry, explain a distinct need, and read further pages when they
   could change that judgment. Make the already-optional lookup focus optional in
   native guidance. Keep exact IDs, access, novelty feedback and capacity unchanged.
2. **Thin the existing delivery.** Reuse Goal orientation already in discovery;
   issue publication guidance/schema once at the first explanation; acknowledge
   the saved explanation without echoing it. A new/resumed conversation must receive
   its needed definitions again. Change the existing delivery helper and typed view,
   not the canonical research request or stored receipts. Do not add a generic cache.
3. **Make Search widening explicit.** Default native Learning Search to focused
   breadth and let the model request expanded breadth using the existing maximum.
   Keep exact source/history reads, original-source coverage and unlimited useful
   Search depth inside the current aggregate resource budget. Preserve historical
   calls' original meaning and journal the selected breadth. This step needs an
   evidence-acquisition and semantic gate; it is not a proved saving yet.

Steps 1–2 are the first executable core. The requirement is the same useful reasoning,
same canonical results and mechanical protections with less repeated protocol material
and no exhaustive fuzzy-scan mandate. Step 3 is the strongest structural opportunity,
but it must follow that core proof rather than being hidden in a lossless-delivery patch.

### Lifecycle and affected paths for that proposal

| Category | Proposed change | Preserved / cleanup |
| --- | --- | --- |
| Runtime | Native pass guidance, explanation delivery, material-view reuse and optional actionable lookup diagnostics. Later: Search breadth selection. | Existing worker, discovery, context issuance, canonical writers, source access and recovery. No second architecture. |
| Producers / consumers | `scientific_learning.py` shared/native guidance and callbacks; `codex_cli.py` whole-pass and explicit native question wrappers; `learning_material.py`; typed MCP registration in `codex_search_mcp.py`; handle decoding; standalone/evaluation consumers. | Explicit standalone output remains complete. Search and read reply scopes stay distinct. |
| Contracts / history | Version changed prompt/delivery according to the existing frozen-contract practice; update model-facing schemas and allowlists where required. | Wire/public API shapes change only if the named delivery core requires them. Every historical receipt remains interpretable. |
| Schema / migrations | No new tables or columns. Only a forward contract allowlist migration if the prompt/contract version requires it. | All old migrations and failed freezes remain permanent evidence. |
| Configuration | No capacity, cadence, timeout, model, reasoning or allowance change; no feature flag. | Existing 1,000-case capacity and 128-tool backstop. |
| Tests / proof | Exact packet reconstruction, stable eligibility, native SDK/schema roundtrip, partial inquiry review + successful publication/replay, source/read freshness and resumption. | Negative controls for unissued IDs, forged reuse, access revocation, incomplete selected reads, stale context and publication failures. |
| Artifacts / records | New versioned qualification artifacts and architecture/lifecycle updates after implementation. | Preserve original bundles and all failures. No new continuation database is needed merely to prove delivery. |
| Removed / remaining | Retire exhaustive fuzzy-page instructions and repeated guidance/Goal/explanation echoes from new native work. | No temporary dual writer or fallback. Research continuity and exact records remain. Broader retrieval changes stay outside the first core. |

### Proof and semantic gate

The four focused existing checks pass: permitted partial novelty review, forged/scope
reuse refusal, actual PostgreSQL sibling publication followed by fresh-store replay,
and session-local material reuse with changed metadata and reset. These show that the
intended host boundary already supports the proposal. They do not prove model behavior
under new wording or an optimized MCP schema.

Before live qualification, prove the minimal delivery through actual MCP: every record,
reference, source page and eligibility set is reconstructible; a fresh/resumed session
gets needed guidance; a changed Goal/owner/target cannot be hidden as an unchanged
value; expected mistakes receive actionable feedback and complete within the existing
correction allowance. Reuse the current native integration tests rather than adding
tests that merely assert a new sentence exists.

For a separately authorized frozen paired model screen, preserve the same frontier,
source membership, model/effort and access. Keep expected answers out of the model's
task. Assess autonomous question quality and retained explanations separately from
mechanical completion. Named semantic anchors from the recorded evidence include:

- Unchained: direct customer priorities and Alpen-risk/integration concerns must remain
  distinguishable from speculative SDK/provider or capital causation.
- Mosaic: the completed 19h42 run weakens a setup-time concern but does not establish
  restart recovery or intended external-operator operation.
- Operator independence: operator count must remain distinct from key custody,
  infrastructure/fault independence and accepted external-funds scope.
- A local answer / false premise / useful latent gap must still allow resolution,
  rejection or justified continued inquiry without manufacturing a learned belief.
- The existing inquiry must be reusable without invented references or unauthorized
  mutation; contrary evidence and necessary complete-source reads must remain accessible.

Compare total/cached/fresh input, output, tool operations, all errors/retries, latency
and useful outcomes. A focused Search that misses the decisive source fails acquisition;
it cannot be credited for low tokens. A smaller packet with more calls is not automatically
a win. Do not claim a percentage token saving from this offline byte experiment.

The three-call continuation ledger remains exhausted. This audit adds zero model calls,
connects to no company database, and launches no worker. The PostgreSQL proof uses the
existing disposable test fixture. Runtime, source databases, budgets and pauses are
unchanged. Current/journey and one reusable lesson are updated for this investigation;
decisions and TODO receive no status change because no runtime optimization or new
deferral has been adopted.
