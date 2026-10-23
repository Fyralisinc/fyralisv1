# Ask accuracy and latency: causal investigation — 2026-10-22

## Conclusion

The deepest confirmed design gap is **the difference between relevant records and sufficient
evidence for the particular question**. Ask has strong controls over access, issued references,
stored versions, quotation exactness on recognized requests, and durable release. It has a weaker
contract for which pursuit/source the user means, which parts must be answered, and which of those
parts the bounded evidence packet actually covers. The model still makes those judgments while
choosing reads and writing prose. That permits wrong-subject answers, material omissions and
variable extra model turns even when every citation opens correctly.

Latency has two distinct causes. Recorded Product answers spend roughly 85–90% of their elapsed
time in API request intervals. A separate recorded 254.641-second native Goal cycle spends
157.520 seconds inside host tools, including 132.236 seconds in submission callbacks. Those
callbacks perform release, publication, next-question preparation and saved readback; their whole
duration is not model time. A better application can remove redundant preparation and unnecessary
requests and serve stored answers without generation. It cannot eliminate hosted queue, inference
or output time, and no evidenced single change guarantees universally accurate, instantaneous
generated answers.

The smallest supported direction is to strengthen the **existing question preparation path**:
resolve the subject, select evidence by required coverage, then either return an existing answer,
request clarification, or perform one synthesis. Reuse the current State index, Goal/inquiry
readers, hydrator, quotation selectors, decoder and native admission. This is a proposed repair,
not an implemented or live-qualified speedup.

## Scope and preservation

The user explicitly reopened accuracy/latency investigation after the earlier deferral. This turn
is analysis only. No application code, schema, model settings, source data, ledger or paused job is
changed. No inference or embedding calls are made; no test database is created. Documentation and
new private analysis receipts are the only writes.

The active runtime is the preceding Goal-correction release, digest
`27ffaeab5f391e15a4ef0d8fc63c895a70e028135871d716ac0ae8c9c8d9ce46`.
Ten inspected current source files match that serving runtime. Direct-read probes use the original
Alpen database, the same principal/policy, PostgreSQL-enforced read-only connections and a model
that raises if called. Historical inference measurements remain labelled with their own builds;
they are not fresh performance measurements of the active host.

Evidence root: `/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-ask-core-analysis-20261022-01`.

## What the active system actually does

| Boundary | Existing behavior | Consequence |
| --- | --- | --- |
| Product request | Carries question text, selected Goal/State, authenticated actor and typed saved-record/navigation actions. It has no explicit source selection or resolved question-intent field. | Clear selections are usable; a phrase such as “the completed cost-reduction ticket” can remain unbound. Actor orientation is correctly separate from subject filtering. |
| Direct answer | Exact/selected State lookup, or conservative embedding equivalence, followed by native currentness, scope and full-support authorization. | This path already works quickly. It preserves the stored statement rather than inventing new reasoning. |
| Candidate nomination | Prepared question/answer embeddings nominate State IDs. Direct equivalence uses question-only similarity, threshold 0.94, margin 0.04 and lexical scope checks. | Similarity is discovery, not probability of correctness or proof of equivalence. These safeguards are intentionally conservative; representative traffic hit rate/calibration is not established. |
| Source preparation | Explicit locators/keys use native source reads. Source questions hydrate nominated State support into the existing 36k initial allowance; Product retains one 8k Search and the 100k packet guard. | Known source pointers are useful, but the bounded selection can cover dates and many related State entries without covering the actual question's material dimensions. |
| Synthesis | Persistent Responses transport with Luna/medium for Product. The model answers or requests a native Search; a Search requires another model response afterward. | Normal synthesis is already one API call in many cases. Another blanket “use one call” change would repeat existing work. |
| Admission/release | Checks allowed tools, issued/read references, declared State support, exact recognized quotations, scope, snapshots and current authorization of all inputs. | A valid source link does not establish that the answer chose the right ticket, resolved a source revision correctly, or included every material fact. |
| Delivery | Protected durable requests, cancellation/recovery and final admitted-answer events. | Completion polling and per-question CLI launches are already removed from Product. Final-only events do not reduce inference time. |

Relevant current code: [request contract](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/ask.py:36),
[direct reader](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/stored_answers.py:17),
[question preparation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/service.py:124),
[equivalence](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/question_index.py:288),
[source hydration](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/runtime.py:2899),
[answer admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/runtime.py:2651).

## Accuracy: established failures and limits

### 1. Ambiguity is currently a prose instruction, not a binding decision

The preserved question “Does staging-v2's completed cost-reduction ticket prove a measured spending
reduction?” produced an answer about STR-3885 in one candidate 15 run and STR-4422 in its repeat.
Both had usable citations. Without an identifier/selection, the question does not uniquely specify
either record, so neither a stronger model nor a better similarity score can recover the user's
unspoken intention reliably.

The candidate 16 prompt already says to begin such a ticket answer with “If you mean <ticket key>”
or ask which ticket is intended. Its first repeat instead starts “The record is STR-4422”; another
uses the conditional correctly. This demonstrates why adding a sentence to the prompt is weaker
than resolving or explicitly leaving the subject unresolved at the product boundary.

Candidate 16's first and repeated initial packets contain the same seven State version IDs in the
same order. The first takes Search -> Answer, 28.591 s; the repeat answers directly, 10.281 s.
This supports variable model decisions from the same nominated State set. It is not a controlled
inference-performance comparison: scoped handles, timing and provider conditions differ.

### 2. Bounded context selection is not a material-coverage plan

One real candidate 16 comparison receives ten originals, **35,917 characters**, and 25 source leads
before generation. A known September 10 roadmap passage, **3,989 characters**, is absent even though
its exact pointer and the relevant learned question are present in the leads. The model spends
5.154 s requesting it, then another 20.950 s on the answer; native retrieval/release add further time.

The source was genuinely missing, not an unnecessary reread. The initial allowance was nearly full,
so simply appending the passage would exceed the 36k budget. Better preparation must choose a better
subset or use a qualified existing range-reading path; it cannot silently truncate originals or
increase caps. The existing hydration heuristic balances dates, represented entries and lexical
terms over whole records. Those criteria do not prove coverage of each topic across each period.

After that Search, the delivered lead list contracts from 25 to 17 because unread leads cease to be
included after the final round. This is not proof that all eight omitted leads were material to
this question. It does establish a mechanism by which known unread facets disappear from the final
coverage view instead of remaining explicit unknowns. Historical comparison failures show both
retrieval omissions and synthesis omissions; they must be diagnosed separately, not pooled.

### 3. Meaningful intent depends on particular words

Current read-only executions show:

| Question | Original-source path required | Exact-quotation guard |
| --- | --- | --- |
| “Quote the STR-3768 acceptance criterion.” | yes | yes |
| “Repeat the STR-3768 acceptance criterion word for word.” | no | no |
| “How did the initial description differ from the later comment?” | no | no |
| “Compare the original ticket description with the later comment.” | yes | no |

The explicit STR key can independently preload originals, but it does not activate the missing
quotation guard in the second case. These are reproduced routing/contract differences, not newly
generated incorrect answers. Expanding a phrase list fixes individual examples without providing
a complete natural-language intent classifier.

### 4. Citation correctness is narrower than factual correctness

The active admission code verifies source identity/access, declared State basis and exact text for
recognized quotations. It does not generally verify semantic entailment, completeness, causal
attribution or whether an amended comment supersedes the original ticket criterion. Those are
currently model judgments. A later source should not automatically override another solely because
it is later; its scope, author and explicit correction/decision matter.

Similarly, generic citation placeholders in prose are generated formatting, distinct from the
server's structured source links. The restricted footer formatter is appropriately conservative.
Broadly deleting brackets could corrupt source quotations or substantive language. Mechanical
reference rendering belongs in the existing compiler/decoder, while factual interpretation needs
source-grounded evaluation.

I checked an apparent numeric contradiction rather than counting it as another defect: the source's
85% uses 8.46/hour of on-demand-equivalent coverage against a 9.92/hour floor, after converting the
6.50/hour discounted commitment. That is not a simple 6.50/9.92 arithmetic hallucination.

### 5. Existing tests and a current State head are not semantic oracles

The earlier 12/12 sample was reviewed against frozen material expectations, not a universal or fully
independent claim audit. The later functional audit explicitly excluded the present accuracy work;
several matrix summaries still say material review pending. Functional qualification must not be
relabelled as semantic reliability.

State can be an excellent existing answer, but it remains learned interpretation. Its current
head and valid support do not themselves prove every newer related source has been incorporated.
Use relevant processing/currentness evidence and preserve uncertainty; a global warning or the
legacy semantic watermark 0 does not establish that all State is absent or stale. I did not reproduce
a new stale-State false answer in this investigation.

## Latency: measured attribution

The old approximately 13 seconds outside CLI was real, but it is historical: duplicate broad
bootstraps, a cold prepared-vector load and repeated service/authorization work were already
repaired. Product now uses a persistent Responses client and startup index warming.

| Evidence set | Mean complete answer | Mean API interval | Mean outside API |
| --- | ---: | ---: | ---: |
| Earlier unchanged single-pass runtime 12, 12 answers/two concurrent questions | 24.018 s | 21.541 s | 2.478 s |
| Later candidate 16, 9 sequential canaries | 17.370 s | 14.811 s | 2.559 s |

Do not pool these into a causal speedup: builds, questions and load differ. API interval includes
network/provider wait, inference/output transfer and response-receipt persistence. Existing
receipts do not separate provider queue, prefill, reasoning, output generation or first-token time.
The latter sample places 85.3% of elapsed time inside that interval; the earlier sample places 89.7%.

The candidate 16 ledger has 20 Product API calls with 4,932–27,938 input tokens, median 13,079;
126–2,051 output tokens, median 886, including median 478.5 reported reasoning tokens. None reports
cached input tokens. This makes prefix reuse a possible secondary experiment, not an established
root-cause repair or guaranteed speedup.

Fresh probes on the **current** runtime and original database return the selected stored answer in
307.8 ms, 128.0 ms and 116.1 ms, with identical text and two citations, zero generation and read-only
database enforcement. These are direct-reader component timings, not HTTP or generated-answer
benchmarks. The model-free core is already fast.

The critical path is:

`resolve/read/authorize + sum(API request + dependent tool/read + validation/correction) + release/delivery`.

A synthesis cannot run concurrently with the retrieval result it needs. Removing that round trip
requires acquiring sufficient evidence before synthesis or returning an existing answer. App-only
optimization would remove at most the measured outside-API portion under those observations;
it cannot remove the remaining provider interval. Shortening a prompt is not equivalent to reducing
reasoning/output work or eliminating a dependent request.

OpenAI's [latency guidance](https://developers.openai.com/api/docs/guides/latency-optimization) prioritizes
fewer requests, fewer generated tokens and classical methods where applicable. It cautions that
ordinary input-token reductions often produce much smaller latency gains. This supports the
priorities below, but does not measure a Fyralis improvement. The earlier low-effort experiment
failed material-quality repeats, so a blanket effort reduction is not justified.

### Native Goal processing: substantial work after the model submits

Goal/Outcome and unified Learning use a distinct native CLI conversation path. Inspecting the
preserved `candidate-23-outcome-followup-01` trace gives the following attribution for its
254.641-second Gap -> Next cycle:

| Host tool | Calls | Total host wall time |
| --- | ---: | ---: |
| Read reasoning context | 3 | 0.094 s |
| Read original sources | 12 | 0.995 s |
| Search | 2 | 24.195 s |
| Submit reasoning | 2 | **132.236 s** |
| All tool intervals | 19 | **157.520 s** |
| Remaining process, provider and surrounding service time | — | 97.121 s |

The remaining interval is not pure inference either. One physical CLI dispatch contains a
conversation with several dependent model/tool turns. This run reports 749,686 input tokens,
683,008 cached input tokens, 3,664 output tokens and 914,125 MCP response bytes. Caching already
works in this lane; Product's zero cached tokens cannot be generalized to it. Two initial full
context reads return the same 135,906 wire bytes each. Wire encoding can contain both text and
structured representations, so those bytes are not a count of unique model-visible content.

The first submission takes 78.781 seconds and the final submission 53.456 seconds. The callbacks
do more than accept JSON: `GoalReasoningSession.accept` advances through the existing service
generator, releasing and publishing Gap, preparing and authorizing Next, or finishing and reading
the saved result. Archived native journal/publication timestamps bound the expensive intervals
without restoring the retired audit database:

| Consecutive saved landmarks within submission callbacks | Interval |
| --- | ---: |
| Gap semantic completion -> assessment timestamp | 15.313 s |
| Assessment timestamp -> Next application-run creation | 20.460 s |
| Next application-run creation -> Next semantic-run creation | 34.294 s |
| Next semantic-run creation -> next attempt issuance | 8.544 s |
| Final Next semantic completion -> application-run completion | 30.731 s |
| Application-run completion -> final submit callback return | 22.638 s |

These are intervals between recorded landmarks, not per-function or per-SQL spans; publication
timestamps also do not identify exact commit time. They locate delay in service preparation,
publication and readback phases. They do not support assigning every second to one query, lock or
authorization check.

Current code confirms avoidable repeated work in those phases:

- `GoalNextService.prepare` performs broad retrieval but uses the result only for its snapshot.
  `QuestionAnsweringService.answer_steps` then bootstraps again, and the selected-Goal branch
  bootstraps once more with Goal orientation and a reduced source budget. Product already avoids
  much of this through its State-first route. Where only a snapshot is used, freeze a snapshot;
  build the actual final context once rather than discovering and discarding it.
- Internal Next preparation/computation uses `gaps.get` with its default product connection
  projection although it consumes only Goal/Gap. Both Gap reads and Next wrappers also repeat
  full saved-input authorization. Some checks fence real intervening changes and must remain;
  adjacent identical checks within a valid boundary can share batched reads.
- Goal source preparation calls the existing batch hydrator once per original before budget
  selection. Batch those supplied IDs while preserving the existing provenance, order and caps.

The four service files for this path are byte-identical between candidate 23 and the current
serving runtime; this establishes that these code patterns remain, not that today's latency is
identical. A fresh current-runtime negative control successfully reauthorizes an existing saved
assessment with **3,970 input Evidence IDs in 894 ms**, under PostgreSQL-enforced read-only access.
That historical-reader operation deliberately uses `require_current_coverage=False` and emits no
answer; it is not a currentness qualification. A second probe uses the actual host's native
read-policy implementation and reads the same original Goal as current in 983 ms without
connections and 929 ms with them. It has no saved connections, so it cannot measure projection cost
for a connected Goal. The initial probe lacked that reader policy and was denied; that receipt is
preserved and excluded from successful-read timing.

These controls disprove a blanket diagnosis that one ordinary authorization or every product
projection costs tens of seconds. The historical slow callbacks still need inner stage/query spans
to divide their costs exactly. The simplest justified changes target proven repeated preparation,
not removal of access/freshness barriers or a speculative database rewrite. No paid native cycle,
paused continuation or database restoration was run for this investigation.

## Smallest proposed fix, in implementation order

1. **Make resolved subject explicit in the existing preparation/request path.** Keep embeddings as
   candidate discovery. Reuse explicit Goal/State/key/locator selections. An unresolved singular
   ticket request should offer distinct candidate records or ask a concise clarification, rather
   than let synthesis silently choose one. Carry a selected original/source through the product
   request when the user has actually selected it. This deliberately trades some immediate prose
   answers for correctness; calibrate clarification frequency with held-out real questions.

2. **Select by the question's required coverage before calling the model.** Use existing State
   questions, exact original pointers and source/event dates to identify relevant facets and their
   missing counterparts. For a two-period comparison, check each material topic in both periods;
   for conflicting ticket content, present the relevant description and amendment together. Read
   through existing authorization/hydration, retaining all caps and source versions. Preserve known
   unread facets as explicit gaps after Search is exhausted. A facet list is bounded coverage of
   identified needs, not proof that no unknown relevant evidence exists.

3. **Return existing answers or perform one synthesis over that prepared packet.** Keep the working
   direct State/typed saved-record routes. Improve their recall only behind measured equivalence
   precision. Use a further bounded Search when evidence is genuinely missing; do not remove the
   investigative capability or make every request pay for another planner/judge model. This is a
   refinement of the current cascade, not its replacement by a new agent system.

4. **Compile exactness and references instead of asking the model to reconstruct them.** Reuse
   quotation selectors and current structured citation support. Activate exact source selection
   by the answer/source operation where possible, not only particular question wording. Use the
   shared structured reference issue in Product correction as well: its current generic
   `response:invalid_shape` wrapper can discard decoder facts. State support completion already
   exists after parsing; if simplifying model citation output, perform safe known-State expansion
   before the factual-segment parser requires a citation, retaining native admission. These are
   bounded mechanical improvements; they do not certify that model-authored prose follows logically
   from a cited source.

5. **Remove native preparation that is performed only to obtain a snapshot.** Reuse
   `freeze_snapshot` and existing context construction; do final discovery once with the selected
   Goal and source requirements already known. Use the existing `include_connections=False` for
   internal callers that do not consume connections. Batch supplied original IDs. Consolidate
   duplicate validation reads only within the same validated snapshot/transaction/version boundary;
   preserve checks across model waits, mutable permissions and publication. First add spans around
   release, Gap publish, Next prepare, semantic setup, finish and saved readback so any reduction is
   attributed to the changed work. Keep Assimilation and native publication authorities separate.

6. **Measure semantic quality and the actual critical path together.** Add stage spans to existing
   receipts, distinguish requests for missing evidence from format/semantic repair, and separate
   completed-answer latency from first-visible progress. Test output concision and cache-friendly
   prefixes only on held-fixed evidence/model/effort with a material-quality gate. No forecast of
   sub-five-second generation is supported by current evidence.

Do not add a general handwritten natural-language planner, another mandatory planner/judge model,
a new vector store, cache service or background subsystem. Free-form intent and completeness still
need semantic judgment. Prefer exact selected operations where available; for uncertain free text,
clarify or state bounded coverage rather than treating a similarity threshold as proof. The same
known-original selection should be shared by Product and native preparation; their different
release/publication contracts should remain intact.

The first executable gate should be ambiguous question -> explicit selection -> corrected cited
answer -> original, plus the exact comparison packet's required-source inclusion under unchanged
budgets. Then qualify the original six kinds and held-out variants on one frozen build: source
amendments/contradictions, negation, roles, time, quotation paraphrases, private/revoked inputs,
multiple identifiers, partial coverage, durable correction/restart and repeated output. Judge
material claims/omissions against originals rather than HTTP success or keyword counts. Keep that
evaluation outside the latency-critical production request path.

## Requirement -> affected paths -> executed proof -> remaining gap

| Requirement | Affected producers/consumers | Executed evidence | Remaining gate |
| --- | --- | --- | --- |
| Answer the intended subject | Product selection -> question nomination -> prepared context -> generated answer | Preserved different-ticket repeats, identical nominated State list, current request/prompt inspection | Explicit selection/correction and held-out ambiguity precision; not implemented |
| Cover material requested parts | State/source leads -> bounded hydration -> Search -> synthesis | Exact missing-original pointer/length, initial packet and subsequent read, historical material reviews | Better source subset under identical caps and independently reviewed repeated answers |
| Preserve exact original text and citations | Intent -> quote selectors -> decoder -> native admission -> source reader | Current intent paraphrase probes and full producer/consumer inspection | Positive quote variants and reference correction through actual Product release |
| Keep existing answers fast and authorized | Stored reader -> current heads/support -> release | Three current original-Alpen read-only successes, identical text/two citations, no model | HTTP/source-open and representative free-text matching p95 on a frozen repaired build |
| Reduce generated-answer critical path | Product prepare -> Responses -> Search/repair -> release | Historical per-call usage/timing, current code provenance | Matched quality/latency experiment; provider queue breakdown is unavailable |
| Remove avoidable native service work | Gap release/publish -> Next prepare -> semantic setup -> finish/read | Historical tool spans plus archived journal landmarks; four current service files byte-identical; current positive read/authorization controls | Inner spans and a matched native cycle before attributing or claiming the savings |

This analysis adds a report and private receipts and updates current-position/history records.
It adds, modifies, supersedes or retires no runtime path, public contract, schema, migration,
configuration or test. No compatibility mode, alternate provider, dual writer or background work
is introduced. Any later implementation should replace the redundant preparation at its existing
call sites; historical journals, ledgers and failed bundles must remain readable and preserved.
No `decisions.md` change is warranted before the recommendation is adopted or implemented.

## What is established, proposed and still unknown

- Established: ambiguity can survive valid citations; equivalent intent wording reaches different
  native guards; a near-full prepared packet can omit a known needed original; model read/answer
  choices can differ across repeats; provider intervals dominate recorded Product samples, while
  native submission/preparation/publication can itself dominate a Goal cycle.
- Proposed: shared subject/coverage preparation and small decoder/compiler changes should remove
  those structural opportunities and some avoidable requests. Their quality and speed gains are
  unimplemented and need matched qualification.
- Unknown: representative human-query direct-hit/clarification rates, independent broad semantic
  failure incidence, hosted queue versus inference timing, current generated p95 under real load,
  the performance/quality effect of changing model effort or caching, exact function/query costs
  inside historical native callbacks, and a universal accuracy fix.
- Preserved: active code/host, original data, model/access/correction policy, all old receipts,
  existing zero-use host ledgers and every historical human pause. No paused test campaign resumes.

Private receipts: `active-paths.json`, `historical-latency.json`, `packet-findings.json`,
`read-only-probe.json`, `deep-goal-latency.json`, `archived-deep-goal-timeline.json`,
`archived-deep-goal-tool-spans.json`, `saved-goal-profile.json`, `goal-read-profile-qualified.json`
and their reproduction scripts; `final-preservation-check.json` records source matches, live PID
and unchanged zero-use host allowances. Historical cases and original-source files
remain in their original audit/single-pass bundles. No broad application test suite is rerun for
this read-only diagnosis.
