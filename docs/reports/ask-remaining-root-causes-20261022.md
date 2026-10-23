# Remaining Ask accuracy and latency: investigation of the serving build

Date: 2026-10-22. Analysis and read-only probes; implementation is unchanged.

The central problem is that **the system transports relevant records reliably, but does not
consistently preserve the information needed to answer the particular question**. It can drop a
known qualification before generation, or omit a conflicting condition during generation, and
still pass its reference checks. Separately, nested readers repeatedly authorize overlapping
inputs, and the model-worker queue also blocks answers that need no model.

The smallest useful repair is to carry a small, complete, question-specific answer basis through
the existing preparation, synthesis and release paths, and make completed reads authorize their
unique dependencies once per boundary. This strengthens existing State/Question machinery. It
does not require another knowledge store, planner, permanent fact schema or mandatory judge call.
Semantic sufficiency remains a judgment to evaluate; a structural checklist cannot prove it.

## Scope, provenance and preservation

The serving process is PID97810, original Alpen on5176, runtime11, digest
`7445b23c8e0bfac7b7dce57ad80d805aaae352d638b6c92032312a645bacffc2`. Fourteen inspected
runtime files and two relevant test files match the working checkout byte for byte. The source is the current original
database `fyralis_goal_brief_live_20261013_02`; no retired qualification database was restored.

The investigation examines retained final11 requests, responses, source opens, provider usage,
and the protected changed-row delta. Current probes enforce PostgreSQL read-only mode and install
a model that raises if invoked. A separate queue probe uses no database or provider. No application
code, model/effort, policy, schema, source data, ledger, host or human pause changes; no paid
inference/embedding call, new Ask, database copy or broad suite run occurs.

New private analysis receipts:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-ask-remaining-analysis-20261022-01`.
Prior observations remain under `fyralis-ask-core-repair-20261022-01`. Model behavior described below
is retained live evidence, not newly generated output. This is an investigation of the remaining
accuracy/performance boundaries, not another claim that every Fyralis workflow is qualified.

## The same problem at different levels

| Level | Actual requirement | Present gap |
| --- | --- | --- |
| Product usefulness | Answer the intended question, retaining facts that change the conclusion | A readable, cited summary can leave out an economic constraint or conflicting host condition |
| Meaning | Preserve subject, time, speaker, proposal/decision/implementation/verification and conditions | These are mostly represented in prose; free synthesis can flatten them |
| Company knowledge | Reuse qualified learned understanding and expose unresolved questions | The missing finance relationship already exists in State; this incident is not evidence of failed Learning |
| Retrieval | Supply sufficient evidence for each material part | Vector relevance, date balance and vocabulary novelty select related records; none certifies sufficiency |
| Representation | Preserve useful information within fixed delivery caps | Whole transcript sections consume space; unread State statements are silently cut at400 characters |
| Model task | Reconcile supported facts and express remaining uncertainty | Discovery, adequacy assessment, conflict reconciliation and concise writing compete in one task |
| Admission | Verify authorized inputs and correct supported output | Current guards validate identities, declared support and exact quotes; general entailment and material coverage are not mechanically proved |
| Execution | Spend time on unique necessary work | Saved Next reads repeatedly traverse shared Gap/Learning dependencies; no-model lookup sits behind the generation limit |
| Evaluation | Distinguish completion, source access, correctness and completeness | The retained qualification script defaults non-temporal rows to a passed-review label; source opens are mechanical checks, not independent semantic judgments |

These are interacting boundaries, not one universal bug. A retrieval fix cannot repair a fact
omitted despite being visible. A faster model cannot recover a qualification removed from its
input. A second model judge cannot establish company-wide absence from a bounded search.

## 1. A complete causal trace for the missing finance constraint

Question: compare September10 and17 mainnet partner-onboarding/operational planning, changes,
proposers and unconfirmed decisions.

1. Original `ev_3201f9a3f57e964ca8280e2d68095e89`, roadmap section
   `sec_65132e3eed34f42502c7a6cf`, describes avoiding early recurring infrastructure cost while
   having vendors ready for distribution partners, with partner timing/liquidity constraints.
2. State version `olstev_50d119d230f038d8674d6b4ffa0eec7b` already preserves the relationship:
   finance and distribution readiness are competing pressures. Its statement is1189 characters;
   that clause starts at zero-based offset549. The captured vector ranking nominates it at20.
3. Both actual initial comparison packets contain its State question and all five unread source
   pointers, but **none of those originals is visible**. Each initial packet delivers ten other
   originals totalling35,643 characters, within the36k allowance.
4. `source_leads` cuts an entirely unread State statement to its first400 characters. The key
   economic qualification is absent. This particular cut has no truncation flag. The later
   head/tail compactor cannot restore text already lost here.
5. Each model spends its one allowed Search reading the September17 loadout/prototype passage.
   The final packets still lack the finance original and still show the400-character lead.
6. Both answers omit the finance tension. At this point an instruction to include economic
   objections cannot recover it from the supplied text; the model only has a pointer to unread
   evidence and must respect its remaining allowance.

Confirmed failure location: **known State -> original selection -> lead projection**, before
synthesis. The source and learned answer are present. More embedding recall is not the primary
repair for this case. The budget is real, but the selected information within it is inadequate.

Relevant code: [lead projection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/question_quotes.py:23),
[bounded hydration/priority](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/runtime.py:2907),
[additional prompt compaction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/ask_responses.py:185).
Receipts: `failed-packet-trace.json`, `source-state-trace.json`, prior `rankings-06.json`, and
actual final11 provider calls6/9 and13/14. Packet assertions verify this trace for both repeats.

Merely restoring all missing text is not budget neutral. Restoring just this State's missing
789 characters would put the first final packet over100k by roughly294 characters; retaining
the initial8k read plus4096-character correction reserve would also exceed the initial target.
These are packet-size calculations, not a new preflight execution. A useful repair must replace
less useful material or select fewer complete units, not turn off caps or append every source.

### Why the preceding checks missed it, and the second active consumer

The outer compaction test replaces `source_leads` with a stub containing a long excerpt, so it
tests labelled head/tail compaction while bypassing the real producer's400-character prefix cut.
The helper test uses a short statement and checks pointer retention. Neither covers the actual
producer -> renderer -> whole-packet path with a qualification in the middle of a long unread
answer. Tests of adjacent components therefore passed while the composition lost meaning.

There are two active `source_leads` consumers. Product Responses retains unread leads after
Search, but the native Goal renderer still passes `include_unread=not turn.search_results`,
dropping entirely unread leads once a Search exists. This is confirmed serving code, not a newly
reproduced incorrect native Goal answer. Both must share the same eventual coverage behavior.
The helper's default-argument test cannot prove the native consumer retains unread leads.
See [the native consumer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_cli.py:2704),
[outer compaction test](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/tests/providers/test_ask_responses.py:198),
and [lead helper test](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/tests/providers/test_source_lead_coverage.py:6).

### Correction to an earlier evaluation claim

The prior report also names a missing “Monika prototype-validation request.” That expectation
was repeated without an exact original/quotation in the qualification script. This investigation
does not establish it as a separate defect: September10 original text contains no `prototyp`
substring, while the visible September17 prototype is explicitly Stefano's private Notion
loadout. Complete retained September10 roadmap/alignment records are now captured for review.
The absence of a keyword alone cannot rule out a semantically equivalent validation request, so
the earlier label is **unverified**, pending an exact supporting passage. Do not turn it into a
prompt requirement or demand that an answer invent it. The finance omission remains confirmed.

## 2. A separate failure when all necessary records are visible

The final browser STR-3768 question asks for prerequisites before bridge-node reduction and
whether actual savings are verified. Provider call17 contains both complete originals:

| Record | Material condition |
| --- | --- |
| Jira description,2284 characters | Keep quorum and at least three hosts/operator; make footprint reductions live before rolling nodes; verify health and cost reduction |
| Jira comment,1147 characters | Reports A/C cutting to two hosts/operator, nine to about six nodes; one host/operator is a separate pending staging-only anti-affinity/chart change |

The answer retains the description's three-host condition and the pending one-host proposal,
but omits the comment's reported two-host change. Both originals are cited and open correctly.
An explicit description-versus-comment paraphrase, call21, does preserve the two-host report.

This is **question-sensitive synthesis**, not unavailable context, source access failure or
an intrinsically too-small context window. The prompt already explicitly instructs preservation
of conflicting conditions and distinctions among proposal, implementation and verification.
Another example-specific reminder is a mitigation, not the underlying contract repair.

The records' chronology also needs care: the comment is datedJune9; the issue is updatedJuly21.
Calling the comment “later” because it is a comment does not establish temporal or decision
authority. Preserve both attributed statements and uncertainty about which governs current
operation. The record's “already cut” wording and its apply-gated PR wording also require
qualification. Neither Done nor reported node counts establish measured savings.

The native Answer branch verifies issued/read references, complete declared State support and
exact recognized quotation text. It does not generally verify that every ordinary sentence is
entailed or that every material conflict is represented. That is why this answer can release.
See [admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/runtime.py:2668),
[current guidance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/ask_responses.py:50), and prior browser/variant receipts.

## 3. Where the time actually goes

Completed-answer latency is queue + preparation + provider intervals + native tools/release +
delivery. API intervals include network, provider scheduling and inference. Existing telemetry
does not separate those internal components. Native CLI duration includes host tool time; it
must not be added to tool time again or called pure model inference.

The two paths also use different effort settings: Product Responses is GPT-6 Luna/medium;
native CLI reasoning is GPT-6 Luna/xhigh. The current host command and composition establish
this; they must not be described as the same model configuration. The earlier request for
extra-high QA does not describe the current Product configuration. This analysis changes neither
setting and does not assume higher effort reduces latency.

### Product: queueing was being included with application work

The last core test submits six questions concurrently; the HTTP app admits four workers.
The saved worker timer starts after semaphore admission and the initial lock/status work.
Retained row timestamps therefore separate time before that timer from actual worker elapsed.
The pre-worker figure below also includes small status/commit work; it is not a direct queue span.

| Final11 example | Client total | Before worker timer | Provider intervals | Worker outside provider |
| --- | ---: | ---: | ---: | ---: |
| Exact quote, round2 |15.144s|8.685s|4.858s|1.588s|
| First-person, round2 |21.759s|10.551s|9.683s|1.433s|
| Temporal, round1 |39.146s|10.447s|23.367s|5.292s|
| Temporal, round2 |20.894s|0.006s|17.651s|3.224s|

Client time outside the saved journal is7–92ms across the twelve samples. Median worker time
outside provider intervals is2.558s; individual samples reach7.453s. Thus the former10–15s
residuals cannot all be attributed to application computation. Nor does this explain away the
remaining2–7s of worker work. Exact pool-wait/Search/publication spans under that same load are
not recorded, so their shares remain unassigned.

Stored answers were observed at124–154ms without generation when capacity was free. However,
`stored_answer` is executed inside the same four-worker gate as inference. A new provider-free
probe occupies four workers and proves a fifth no-model lookup cannot start until a slot is
released. **The fast path is fast only after being admitted to the slow path's queue.**

Each generated request also retains one session-lock connection throughout the API wait, from
a shared pool of eight. That is a concrete resource coupling; pool starvation is a hypothesis,
not a measured cause in these receipts. Preserve the lock/recovery guarantee unless a replacement
is proved. Increasing concurrency indiscriminately could worsen pool/provider contention.

See [worker admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/ask.py:431),
[durable execution/timer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/product_requests.py:102),
[connection pool](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/scripts/serve_company_preview.py:365), and `timing-decomposition.json` /
`queue_probe.json` in the new evidence root.

### Saved Goal reads: repeated work is now positively profiled

On frozen11, a preserved original Next with a590,240-byte released record reads successfully as
current in PostgreSQL read-only mode, without any model. This is a different Goal from the
retired SDET qualification, so it does not retrospectively attribute that exact replay.

| Operation | Profiled time | SQL execute calls | Answering reauthorizations |
| --- | ---: | ---: | ---: |
| Read completed Next |4.094s|437|3|
| Resolve same completed command |4.336s|597|4|

Inclusive frames overlap: they must not be summed. In the read, Answering reauthorization
accounts for3.006s inclusive; shared Learning-input checks repeat twice. The resolver repeats
historical reauthorization before the current reader. Current Next authorization checks its
Gap receipt, then `gaps.get` checks that same assessment again; Next's own receipt is checked
separately. Those checks transitively traverse Learning, inquiry, source and Object dependencies.

This is a dependency graph being traversed repeatedly as nested calls. The root cost is
repeated round trips and checks, not simply the number of cited originals or JSON size. It
explains why removing two unused graph reads did not materially improve the prior nine-second
replay. It does not authorize removing input access/currentness checks.

See [resolve/read](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_next.py:128),
[Next authorization](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_next.py:809),
[Gap current reader](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/goal_gaps.py:625),
[Learning-input authorization](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:2279).
Exact profiles and function counts are preserved as `saved-next-read.*` and `saved-next-resolve.*`.

### Native Learning/Goals: one CLI invocation still contains several reasoning stages

The retained SDET cycle takes371.44s:358.60s in the CLI, including83.09s of host tools.
Three searches consume57.55s; two submit callbacks consume24.18s. About275.52s inside the CLI
is outside measured host tools; its inference/queue/network/CLI subdivisions are unknown.
Outside the CLI is12.84s. The first submission publishes Gap and advances/prepares Next; the
second publishes Next. One physical CLI invocation does not mean one inference step.

Prepare useful State and known originals before asking the model to rediscover them, and share
validated inputs across these stages. Consolidating the reasoning proposal may be a later
experiment, but current assessment identities, publication fences and correction/recovery must
remain native. A wholesale transport/model migration is not the smallest evidenced repair.

## 4. The smallest powerful repair

Use the existing path with a stronger invariant: **a selected answer unit keeps its qualifications
and provenance until it is either answered or explicitly left unresolved**.

1. **Keep the zero-generation reader.** Exact/selected or conservatively equivalent current State
   answers already work. Run this bounded authorized lookup before waiting for scarce generation
   capacity, using the existing durable request ownership. Only a miss enters the generated path.
   Do not lower equivalence thresholds to manufacture a higher hit rate. Preserve processing
   coverage and source dates: a current stored head does not prove every newer source was learned.
   Representative free-form hit rate still needs measurement.
2. **Prepare once from complete State answers.** Keep the useful nominated Q+A units, their
   subject/time/qualifications and full support IDs. Choose fewer complete relevant entries
   rather than silently chopping every unread answer at400 characters. Preserve known omitted
   units explicitly. Embeddings nominate; authorization and equivalence remain separate.
3. **For original-source questions, select by the parts being answered.** Use those State units
   to identify the necessary originals across requested periods and material conditions, within
   the current allowance. Keep conflicting descriptions/comments adjacent. Include original
   passages that support constraints, not just a related section of the same meeting. Whole
   support of a State answer is not equivalent to any one supporting section. If the budget
   cannot cover a material part, state that gap or use the existing bounded read.
4. **Synthesize directly into answer parts.** Use the existing structured segments to express
   supported conclusions, attributed conflicts and unresolved parts. For the ticket, preserve
   three-host description, two-host report and pending one-host proposal as distinct conditions.
   For the comparison, preserve the economic tension alongside progress/remit/decisions. Avoid
   compressing qualifications just to hit a150–250-word preference. Compile citations/quotes
   using existing native references/selectors; keep original text available to the source reader.
   One model response is the target when supplied evidence suffices; genuine missing evidence
   can still require the existing bounded Search and another response.
   If segments cannot express which selected part they address, add only an ephemeral issued
   part-to-segment/explicit-gap association to the existing Question contract. This lets native
   release detect a selected part disappearing, without another planner call. It does not prove
   the selection was sufficient or the prose semantically correct; source-reviewed gates remain
   necessary. Do not require answering every retrieved candidate merely because it was retrieved.
5. **Read completed results as one authorized bundle.** At each stable read/release boundary,
   collect the existing Gap/Next/Learning dependencies, batch shared Evidence/Object reads and
   avoid rechecking an identical receipt under identical principal/snapshot/currentness conditions.
   Scope reuse to that boundary. Recheck after model waits and before writes; keep different
   snapshots, historical/current modes and publication fences distinct. Do not introduce a
   global authorization cache or rely on old allow decisions.
6. **Measure queue and work separately.** Add a few monotonic stage spans to existing receipts:
   admitted, worker started, preparation, each provider/tool interval, release, delivered. Prove
   the no-model lane under generated load. Optimize the largest measured worker span next;
   pool sizing and new concurrency are not substitutes for that measurement.

Start with complete State delivery, known-source selection, conflict-preserving answer parts,
no-model admission and deduplicated saved reads. An exact source-span projection is an optional
next step only if full-record selection still cannot supply the material basis within caps.
The current source-page contract delivers complete records; silently replacing them with clipped
text would violate it. Any span view needs explicit boundaries, provenance and native exactness
checks. It should not become a new permanent fact store.

Goals remain intent; assessments remain qualified inference; inquiries remain unknowns, not
evidence that an event did not happen. Learning continues to maintain reusable understanding and
Goal reasoning; Assimilation remains separate. No backfill or new learning campaign is justified
by the confirmed finance incident, because the required State already exists.

## 5. Why simpler-looking alternatives do not close the causes

| Alternative | Why it is insufficient here |
| --- | --- |
| More prompt reminders | They are already present; one raw-visible conflict is still omitted |
| Better embeddings alone | The finance State is already nominated; the failure occurs later |
| More context/tokens | Can carry more records without preserving material meaning; does not repair queueing or duplicate authorization |
| Higher reasoning effort | Cannot recover removed text; no controlled evidence that extra effort fixes these cases faster |
| Mandatory planner + judge | Adds sequential requests; a judge with the same incomplete evidence can miss the same omission |
| Always one model call | Fails genuine missing-original questions; many current cases already use one call |
| Cache every generated answer | Repeats an incomplete answer and risks stale scope; existing current State/replay checks are safer reuse points |
| Stream unfinished factual prose | Improves perceived progress but exposes content before current native release; it does not reduce total completion work |
| Replace all Goal/Question machinery | Discards working recovery/authority boundaries and greatly expands risk |

The recommendation is consistent with official OpenAI guidance to avoid unnecessary LLM use and
combine sequential requests where possible. That guide also cautions that reducing input alone
usually gives smaller gains than reducing output or requests; **no proportional latency reduction
is inferred from our packet-size change**. [OpenAI latency optimization](https://developers.openai.com/api/docs/guides/latency-optimization).

Research supports testing correctness and citation quality separately, and testing evidence
placement rather than assuming long-context capacity guarantees use. These2023 results are
design/evaluation context, not evidence about current Luna internals or a measured Fyralis speedup.
[ALCE](https://arxiv.org/abs/2305.14627), [Lost in the Middle](https://arxiv.org/abs/2307.03172).

## 6. Proof before claiming the proposed repair works

| Requirement -> affected paths | Smallest meaningful gate |
| --- | --- |
| Preserve known qualifications -> State nomination, hydration, lead projection, both provider renderers, final packet | Replay both captured finance packets; the full qualification and required original are visible, or the missing part is explicit; unread leads remain visible after Search in both consumers; unchanged caps/access |
| Reconcile raw-visible conditions -> Responses segments, decoder, admission, source reader | Source-anchored3/2/1-host case across natural and explicit-comparison paraphrases; retain attribution, non-supersession uncertainty and no measured-savings claim |
| Generalize beyond the examples -> same preparation/synthesis | Held-out multi-part/time/negative-premise cases; move a material qualification within a State statement and reorder sources without changing its meaning |
| Keep exact sources -> quotation compiler, original reader | Existing literal quote checks; every claim/source pair reviewed, not merely every link opened |
| Keep the fast path fast -> durable request and worker/provider admission | Occupy four generated workers; a current stored answer still completes without generation; duplicate request/cancel/restart semantics preserved |
| Remove repeated reads -> Gap/Next/Question/Learning input authorization | Same positive current/historical read, same output/dependency scope, fewer unique SQL reads; revoke/change between boundaries and require denial/staleness |
| Attribute latency honestly -> existing receipts | Same frozen build/questions/caps, isolated and matched-load samples, separate queue/tool/provider/release time; no sum of overlapping spans |

Freeze source-anchored expectations before generation. A semantic review must identify the claim,
original and materiality; the prior script's default passed-review label is not an oracle. The
unanchored Monika expectation cannot be used as a failed or passed quality gate. Repairs should
first pass captured/provider-free boundaries, then a bounded same-build live comparison with
independent source review. No finite set proves universal accuracy or production operation.

## Replacement lifecycle and records

Proposed additions: ephemeral question-basis/coverage information only where existing State and
segments cannot express it, scoped regression fixtures and a few stage spans. Proposed changes:
existing preparation/source selection, output organization, fast lookup admission and saved
authorization traversal. Proposed retirements: silent unread-prefix clipping, redundant same-
boundary input reads and case-specific prompt reminders once generic gates supersede them.
Preserve original sources, State/Goal/inquiry identities, native source/reference guards, all
publication/recovery fences, historical wire decoding, journals, ledgers and failed proof bundles.

No new schema, migration, permanent compatibility writer, service, vector index, model policy,
scheduler or frontend contract is currently justified. No runtime item is added or removed in
this analysis. Exact implementation lifecycle must be checked again against the chosen repair.

Records changed: this report; current context and journey; one reusable lesson; a dated
qualification correction appended to the prior repair report. `decisions.md` is unchanged because
the proposed architecture has not been adopted. `todo.md` is unchanged because no new deferral or
implementation completion was agreed. Runtime failures and performance limits remain open.
