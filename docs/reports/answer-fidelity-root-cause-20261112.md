# Recurring meaning loss: answer fidelity and qualification scope

2026-11-12. Branch `codex/multimodal-ingestion-20261111`, investigated HEAD `c1682b28` and
the immutable live study of runtime `97830ebc`. Investigation only. No runtime/prompt change,
new model contact, database connection, source write or resumed allowance.

## Finding

The deepest confirmed weakness is a mismatch between the desired outcome and the proof:
**a correctly referenced answer is not necessarily a faithful explanation.** Material meaning
can be lost at each model-authored transformation. The current answer boundary validates the
references and authority of submitted prose, but does not independently establish that it
preserves the relevant decisions, conditions and uncertainty in its supplied account.

There is also a concrete qualification mistake. **The latest study did not exercise product
Ask.** It constructed default `QuestionRequest`s, leaving the Alpen reader on the older generic
question protocol despite instantiating `ProductAskCliProvider`. The product route already has
different preparation, instructions and answer support compilation. My earlier description of
the saved reader as an Alpen Ask regression was too broad. This run proves a generic reader's
meaning loss; it does not prove the current product Ask exhibits the same live failure.

The implication is to correct the experiment and enforce the intended meaning at the actual
affected boundary before prescribing another prompt, reviewer or subsystem.

**Subsequent qualification:** a fresh, user-authorized actual product Ask run now completes
mechanically but still omits delivered/cited recovery conditions and explicit dependency pinning.
A later release direction is lost before delivery. This closes the old path-selection uncertainty
for that new run, not the fidelity requirement. [Real-model outcome and exact scope](product-ask-alpen-20261112.md).

## Trace from memory to the released answer

The private saved request, raw CLI output, durable answer, current State and original archive
were inspected together. The executable diagnostic hashes these inputs and confirms:

| Boundary | Evidence | Conclusion |
| --- | --- | --- |
| Saved company account | The actual reader prompt contains ten State entries, including the tag-pinning account and September 4 limiter/recovery conditions. | These facts were not lost from memory. |
| Model input | The saved call-4 prompt contains those statements in full; it also contains six raw originals. | Failure to deliver those State statements is excluded for this contact. This does not mean all originals in the archive were read. |
| Model draft | Its five paragraphs omit the bulk-reset/limiter dependency and small-batch alternative, and describe dependency pinning/tagging cadence as unsettled. | The compression already occurred inside the reader's authored answer. |
| Support selection | Paragraph one selects no State version. It cites two June 23 excerpts and an August 4 case-specific proposal. | Valid older/source-local support can coexist with failure to reconcile a concrete decision in the supplied State. The State-support closure check has no selected State to repair in this paragraph. |
| Release | All five raw paragraph texts are exactly equal to the released paragraph texts. | Citation decoration or release rendering did not remove the missing meaning. |
| Review/replay | The later independent review flags the omissions; cold replay preserves the accepted result. | Detection after release and faithful replay do not amend an incomplete answer. |

The tag history is inherited/restored State, not proof that this latest intake freshly discovered
every historical decision. Its use here establishes what the reader was given.

The stronger pinning finding is **overgeneralized uncertainty**, not proof of one permanently
settled company-wide policy. The supplied State says an earlier tag-pinning decision was reported
and later automation/control details remained disputed. A saved July 7 original independently
says dependencies are pinned by tags on main and the release branch; a July 14 original also
describes tag use. The diagnostic does not independently revalidate the State's precise June 29
event date, or prove that no later reversal exists outside these selected records.

A faithful short account could retain: teams reported tag-pinned dependencies while automation,
tagging cadence and broader release policy remained disputed. Similarly, the relevant recovery
constraint is that bulk recovery required the concurrency fix, with a small-batch alternative.
It is not necessary to list every script, count or command in a broad release overview. The
independent review's full operational checklist is therefore not an unquestionable acceptance
oracle. The actual question did explicitly request relevant constraints, making the dependency
more consequential than an incidental implementation detail.

## Why existing safeguards did not catch it

The active path is:

`QuestionRequest → answering service → SemanticTurnRequest → provider → AnswerCall → native
admission → release → stored answer/replay`.

`semantic_loop/types.py:404,555` requires well-formed text, factual citation declarations and
typed State references. `providers/answer_wire.py` compiles selected State versions to their
complete supporting citations. `semantic_loop/runtime.py:3679–3898` checks issued/visible
references, declared State support, access closure, special Goal contracts and applicable exact
quotation/report controls. `_answer_support_repairs` at `:4978` computes missing citation handles
for **declared** State entries. It does not compare paragraph meaning with those entries or ask
which other supplied decision changes the answer.

The investigation reproduces that distinction through the actual product parser: a synthetic
State says a dependency choice was agreed and automation remains undecided; deliberately wrong
prose says the dependency choice remains undecided. With the correct issued State basis,
`parse_product_response` accepts it and `_answer_support_repairs` requests no repair. This is a
component demonstration of the contract's scope, not full native publication or a live product
model result. Requiring a State ID alone would not solve meaning loss.

`answering/service.py:1295` releases the accepted narrative after fresh source access checks;
`:1453` constructs trusted **retrieval/processing coverage**. It deliberately replaces model-written
coverage rather than trusting it. That coverage concerns snapshot availability, processing and
Search limitations. It is not a certification that the prose is semantically complete or correct.

Both the actual generic instructions and current product guidance already tell the model to
preserve material decisions, attribution, conditions and uncertainty. Product guidance also says
to use qualified State first and avoid treating an evidence gap as a blocker. The omission is
therefore not explained by a missing instruction to preserve meaning. More generic instruction
text is not yet an evidenced remedy.

The State history mixes a concrete pinning decision with many later discussions and an overall
absence of an adopted general policy. Selectively compressing that history into one uncertainty
statement can erase the distinction between a settled subdecision and an unsettled larger
process. This is the observed semantic error. Prompt ordering, competing salience, narrative
length, reasoning effort and model variability are possible contributors; no authorized matched
ablation identifies an exclusive cognitive cause. The presence of a long prompt alone does not
prove context overload.

## The qualification mistake, reproduced

The inherited private study constructs the Alpen request at
`.fyralis-local/company-quality-20261112/study.py:195` without `config`. The new saved-record
reader does the same at `.fyralis-local/source-read-live-20261112/study.py:166`.

1. `QuestionRequest` supplies `SemanticExecutionConfig` defaults: `product_question=False`, no
   native input budget, generic prompt v90 and protocol v38. The answering service passes that
   request config through; the provider's class name does not replace it.
2. `semantic_loop/runtime.py:2684` leaves an ordinary non-product, non-bounded-Goal question's
   `max_input_characters=None`.
3. `ProductAskCliProvider.render_prompt` and `_deliberate` (`:179,:615`) delegate such a turn to
   the generic parent. The saved actual prompt contains `SEMANTIC_TURN_REQUEST_JSON_BEGIN`,
   not `QUESTION_RECORDS_JSON`; its schema uses separate State/citation arrays, not current
   compiled `basis`. `answer_wire.current` explicitly treats these unbounded older requests as
   historical qualification inputs.
4. Actual product construction at `product/ask.py:533–581` sets `product_question=True` and
   `product-ask-v34-saved-goal-context`, supplies conversation/actor/selected-State context and
   reaches bounded preparation. It has not been live-tested by this saved contact.

The current provider renderer reproduces both branches with process execution forbidden. An
unbounded question renders the generic marker; the same fixture with a 200,000-character budget
renders the product marker. This proves dispatch selection, not that changing the budget alone
would reproduce the complete product lifecycle.

The receipt's default `provider_id=scripted` and `model_version=scripted-v1` are another symptom
of unpropagated request configuration. They do **not** mean the eight CLI contacts were fake or
uncharged; the immutable transport and usage receipts establish actual model execution.

The source-bound preflight correctly protected runtime fingerprints, authority and native intake/
replay mechanics. It did not assert the study reader's expected product route, rendered prompt
family or wire schema. A code-current proof can therefore pass for an experiment composed through
the wrong path. Existing provider fixtures explicitly set the bounded field before proving the
product path; class-name/producer classification does not prove a particular call used it.

## Why the problem appears to return after fixes

These failures share an observable symptom—Fyralis underuses available understanding—but not
one identical exception or one unpatched line:

| Earlier evidenced failure | What the repair/proof addresses | What it does not establish |
| --- | --- | --- |
| Relevant later replies were not delivered; a focused study restored older State | Explicit complete conversation reads, selected membership and current continuation | Faithful use of delivered facts in every subsequent model-authored output |
| A Learning account omitted delivered branch progress and justified a weak contact | Source-grounded reconsideration, current inquiry/contact continuity and bounded value evidence | A downstream reader's complete, calibrated explanation |
| Invalid labels escaped the source-error translator | Shared schema/parser/error contract and explicit bounded correction across readers | Narrative fidelity after a successful read |
| Latest generic reader drops/blurs State meaning | This investigation locates the loss and corrects qualification scope | A fixed or live-qualified product answer |

The prior repairs remain meaningful at their proven boundaries. The systemic mistake is letting
local mechanical success stand in for the next semantic transformation, or assuming two runners
exercise the same current product because they use the same provider class. A receipt saying
delivered, supported, published or replayed answers a different question from whether the person
received the important meaning. The earlier omission investigation already recorded this lesson
at the source-to-State boundary; this case demonstrates it again at State-to-answer.

## Smallest justified next action

1. **Fix qualification composition first.** Use the actual product Ask request/preparation path,
   preserve the current learned account and selected source scope, and fail before dispatch if
   the route, config, prompt marker or schema is wrong. Include actual model/runtime provenance
   rather than relying on constructor defaults or a provider name. Preserve older replay inputs.
2. **Make the quality criterion narrow and semantic.** For this saved question, require the
   decision/open-detail distinction and the recovery precondition that changes readiness, while
   allowing concise omission of incidental commands. Add a control in which a later explicit
   reversal really does supersede an earlier decision, and one where the detail is irrelevant
   to the question. This prevents exhaustive copying or blindly preserving obsolete facts from
   masquerading as better understanding.
3. **Qualify the existing answer owner before adding machinery.** The current product prompt,
   State-first preparation and basis compiler already contain relevant foundations. First see
   whether the corrected product case still fails. If it does, change that preparation/authoring
   boundary minimally; compare before/after meaning. Do not assume a mandatory reviewer, new
   fact store, larger context or company-specific rule is necessary. A further instruction without
   a matched result is not a demonstrated fix.
4. **Keep learning and reading acceptance separate, then compose them.** Prove a new record or
   permitted correction changes the account, the actual reader reflects it, and cold replay
   preserves that answer without changing authorization. A separately authorized bounded model
   run must assess usefulness and fidelity, not only successful transport and citations.

These are recommendations, not implemented fixes or new spending authority. They refine the
existing plan's faithful-meaning and downstream-reader gates rather than create another system.

## Executed evidence and limits

Run the saved diagnostic from this checkout:

```sh
PYTHONPATH=.:src .venv/bin/python .fyralis-local/answer-fidelity-root-cause-20261112/audit.py
```

[Source-pinned diagnostic receipt](artifacts/answer-fidelity-root-cause-20261112/receipt.json)
and [exact diagnostic source](artifacts/answer-fidelity-root-cause-20261112/audit.py.json).
The source snapshot can be restored from the latter's `source` field if needed; it requires the
original private study files, intentionally not copied into public artifacts.

Requirement: preserve consequential meaning into the requested explanation. Affected paths:
generic readers and current product Ask converge at typed answer/support admission and release;
product preparation is distinct. Goal Next/Gap/Outcome also construct question requests but have
special typed contracts; they are not proved to exhibit this live failure. The Goal feedback
constructor inspected here is an authorization-only use, not another reader contact.

Executed proof: immutable raw/input/released text comparison; actual current prompt rendering
on both dispatch branches; deliberate meaning-loss acceptance through product parsing and the
support checker; saved original tag-use corroboration; protected closure/ledger/event hashes.
No application suite was needed for this documentation/investigation change. No process contact
or database connection occurred, and no fresh database-preservation measurement is implied.

Remaining gaps: live product Ask on this account, an exclusive model-level cause, a demonstrated
remedy, unseen-company reliability, useful prospective person questions and production operation.
The preceding study remains closed at eight contacts; unused numeric allowance does not authorize
resumption. Historical failed bundles, sources, receipts, human pauses and budgets remain intact.
Only this report, its compact diagnostics and meaningful current/journey/lesson records change;
no schema, migration, configuration, runtime or prompt is added, replaced or retired. No new
architectural adoption or agreed postponement requires decisions/TODO changes.
