# Company-understanding system audit

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`, baseline `d54ff9e2`.
Audit and planning only. No runtime/prompt/schema change, model contact, source connection,
company-data write, deployment, pause change or allowance activation.

## Intended product

Fyralis should build a useful, faithful and correctable understanding of a company from its records
and people. It should connect events, decisions, practices, constraints and mechanisms across time;
notice worthwhile things to understand; obtain missing firsthand knowledge with little employee
effort; and return supported explanations and testable improvement directions. Later evidence and
outcomes should improve that account. This applies to digital companies, steel and cement.

A saved record, published State entry, open inquiry or completed worker is supporting machinery.
The product result is what the company can now understand, explain or decide that it could not
before. Good behavior includes using an existing answer, retaining attributed uncertainty, discovering
a successful practice, correcting a premise, or deciding that no action or human contact is useful.

## Overall assessment

**The core architecture already exists. The main work is closing specific composition and reading
gaps and qualifying actual understanding through the complete lifecycle.** Replacing ingestion,
State, Learning, inquiries or media with another semantic system is not justified by this audit.

The original field example exposed a recurring family, not an entirely new diagnosis. Current
prompts already require material source coverage, chronology, supported identity, useful questions,
and revision after replies. Current code already enforces question-value fields and attention
limits. Some earlier fixes are mechanically complete and have successful bounded model cases;
that does not establish dependable autonomous company understanding across real conversations.

The next most useful change is an explicit bounded conversation read, qualified using a corrected
native continuation. The separate product-composition gap is that the team launch profile processes
reports and media but deliberately does not run ordinary autonomous discovery. Evidence uptake and
question value need content-level qualification, with a narrow semantic remedy only where the
corrected evaluation demonstrates its need.

## Scope and evidence strength

This audit traced main owners and adjacent consumers for capture, governed ingestion, media,
identity/Assimilation, State, retrieval, Learning, inquiry publication, human interaction, background
processing, current understanding, cited Ask and outcomes. It inspected the relevant existing plans,
failed/successful reports, current prompts and regression bodies. The source map pins 23 core owner
files; a separate inventory pins 15 existing regression files. This is not a line-by-line review of
every file, a fresh production audit or a browser/device walkthrough.

The existing eight-section human-inquiry proof and Learning audit were revalidated against the
current **2,925-file source closure**. Both match; the saved audit exit code is zero. These are
reused mechanical results, not suites rerun here and not a semantic-quality pass.
[Owner/source inventory](artifacts/company-understanding-audit-20261112/source-inventory.json),
[existing regression map](artifacts/company-understanding-audit-20261112/existing-regression-map.json).

The prior read-only Alpen diagnostic is reused: actual native exact-message reads, frozen snapshot,
CLI-decoded source delivery, preserved files and unchanged named DB tables are recorded in
[the root-cause report](alpen-inquiry-root-cause-20261112.md). No fresh company database operation
or copy was needed for this broader audit. Raw original/model payloads remain private.

## Actual architecture and active composition

```mermaid
flowchart LR
    R[Company records and contributions] --> C[Original custody and governed Evidence]
    C --> M[Media reading when needed]
    C --> A[Identity and native Assimilation]
    M --> A
    A --> S[Observed State and inquiry updates]
    S --> L[Learning and cross-time search]
    L --> K[Qualified knowledge and evolving inquiries]
    L --> Q[Optional worthwhile question]
    Q --> H[Attributed reply or correction]
    H --> C
    S --> U[Current understanding and cited Ask]
    K --> U
    U --> D[Decision or testable improvement direction]
    D --> O[Later report or measured outcome]
    O --> C
```

These are existing owners. Not every deployment composes all arrows into an enabled autonomous
loop. Save-only capture is deliberately distinct from model processing. Human contributions take
targeted review after native intake. Ordinary records rely on ingestion/intake and background
Learning configuration; the finite team reports-only launcher is a narrower product slice.

| Boundary | Existing owner and behavior | Assessment |
| --- | --- | --- |
| Source acquisition and custody | Governed acquisition runner, raw normalizer, Evidence coordinator, document routing, installation/channel authority | Reuse. Native adapters and revision/access controls exist; this audit does not qualify live customer connectors. |
| Text and media capture | `ProductHumanInquiryHttpApp`, `ProductMediaHttpApp`, `MediaContributionService`; save-first originals and exact command identity | Implemented. Capture does not imply understanding or authorize model work. |
| Voice/photo/PDF reading | `CliMediaReader`, `LocalSpeechTransport`, `MediaContributionWorker`; preserved originals, page/unit coverage, finite shared allowance | Implemented with bounded synthetic live evidence. Names/numbers can be confidently wrong; production source/language/device fidelity remains unqualified. |
| Identity and observed meaning | `SharedIdentityBatchRunner`, reconciliation staging/support checks, canonical State publication | Strong transactional/correction foundations. Same-author source assessment does not establish entailment or retention of omitted new meaning. |
| Conversation context | Retrieval bootstrap adds bounded preceding Slack context; Search can add a parent; exact-source reading retains exact message scope | A complete selectable thread read is missing in the inspected Learning source-reader path. |
| Broader discovery | `BackgroundLearningWorker`, native discovery frontier, cross-time Search, synthesized-belief challenges and resumable inquiries | Present. Discovery is industry-neutral and not limited to failures or Goals. Fresh autonomous depth under the current company composition is not established. |
| Question selection/value | Shared guidance, `HumanQuestionValue`, native decoder/validation and `HumanRequestStore.issue` | Implemented. Value fields are the author's reasoning, not an independent quality judgment. |
| Attention and interaction | One outstanding contact, daily limit, exact-repeat suppression, snooze/decline/referral, contact windows | Reuse. Semantic paraphrase repetition and source-driven obsolescence still need complete-path evaluation; time windows affect highlighting rather than reply permission. |
| Answer/report processing | `HumanInquiryWorker` → native intake → `process_answer`/`review_report` → same inquiry | Implemented, including sparse reports, explicit context holds, corrections and no-State-delta reconsideration. Do not reconstruct historical State in its place. |
| Team installation | `company_human_processing.install_processing` creates `PilotAutomationLoop(... human_reports_only=True)` | Deliberately excludes ordinary background Learning and Work. A reports-only pass cannot qualify company-wide autonomous discovery. |
| Reading and direction | `read_understanding`, authorized operating knowledge, inquiry views, cited Ask, existing Goal/Next/outcome services | Reuse. Projections expose current data; useful synthesis, transfer and directions require semantic assessment of actual results. |
| Recovery and authority | Frozen inputs, source/recipient reauthorization, atomic effects, native journals, source-bound dispatch gates, shared finite ledgers | Preserve. Replay proves preservation of an accepted result, including any accepted semantic mistake. |

## Findings, ranked by impact

### F1 — The qualification input can recreate the failure

**Confirmed in current reusable runner.** `scripts/run_alpen_human_inquiry.py` restores selected
historical State, and `Archive.original_ids` selects originals from State support closures. That
does not include all relevant replies. The subsequent private complete-thread runners corrected
that particular study input; they did not replace this shared runner's default selection contract.

The focused private extension also began again from nine historical entries and three prior
programs, rather than carrying forward its parent's new direction and inquiry. Its 549 originals
remained pending with zero native Assimilation batches. This limits claims about the actual current
company loop. Historical restoration remains useful for explicitly controlled fixtures; it is not
an adequate default for complete-context/current-company qualification.

**Action:** establish a shared source/time membership manifest and native continuation gate in the
existing runner. Keep retrospective fixtures as clearly labelled historical tests. Verify import,
actual model delivery, processing and current understanding separately.

### F2 — A known Slack message can be read completely while its conversation is not

**Confirmed native behavior and capability gap.** `read_source_page` resolves one exact Slack
locator. Available thread sizes 4, 4 and 17 returned scopes of one message, without another page.
That agrees with the current explicit regression; it is not a truncation bug in the message contract.
Parent metadata survives. Search and preceding context do not fetch all later replies automatically.

**Consequence:** an existing decision can appear missing, and keyword Search may miss a later answer
that does not repeat the original vocabulary. Raising the global Search budget is not a thread read.

**Action:** add an explicit conversation scope to existing source reading and its typed receipts,
continuation identity and reauthorization. Preserve exact-message behavior and current access.

### F3 — Delivered meaning can still disappear from the durable account

**Confirmed narrow semantic failure.** The focused model received the branch-ready report but kept
the earlier delay and omitted reported readiness. It also under-used the limiter discussion. Other
later replies were never delivered. Both reading and uptake matter; neither explains the other away.

Current `native_joint_policy` already says to compare proposals with material source relationships.
Learning already allows raw Evidence to revise the working account and requires later-update/event
reconciliation. Adding another generic instruction or a nonempty field does not demonstrate a fix.
`learning_explanation_current` intentionally checks for an account, not ritual rewriting after each
tool read; restoring an activity counter would not catch this omission.

**Action:** evaluate source → proposed/persisted meaning on the saved failure and transfer controls.
If corrected context still fails, compare a small bounded source-to-draft semantic review/amendment
with baseline before promoting it. Do not build another truth store or universal critic first.

### F4 — A value rationale can inherit an incomplete account

**Confirmed enforcement boundary, unqualified general outcome.** `validate_human_question` checks
issued routing quotes, eligible recipient, unresolved condition and required authored value.
`HumanRequestStore.issue` enforces interaction policy. These cannot establish whether a proposed
answer would add enough understanding to justify interruption.

The remaining hotfix-identity question is not proven already answered or worthless. Its account
was incomplete, and its claimed consequence did not consider all available later context. The
evaluation must judge both needless contact and missed valuable discovery, not reward silence alone.

**Action:** reuse the existing value fields. Test concrete alternative answers against what is already
known, including an effective-practice case with no failure/Goal. Align any demonstrated prompt
conflict narrowly; preserve exploratory value and calibrated uncertainty.

### F5 — Autonomous learning is available but absent from the team reports-only profile

**Confirmed configuration boundary.** `PilotAutomationLoop` returns after the human worker when
`human_reports_only` is true. The team installer hardcodes that mode, and its regression deliberately
proves that ordinary Learning and Work do not start. The wider pilot loop and background worker
already exist. The pilot loop itself does not perform ordinary source intake.

**Consequence:** this installed slice can process employee contributions yet never autonomously
investigate normal text-record changes. Merely clearing the reports-only flag would not connect the
independent acquisition/intake roles or grant them processing authority.

**Action:** compose an explicit finite company-learning profile from existing source/intake/Learning
owners. Preserve the reports-only profile, default-off behavior and the human-deferred Work boundary.
Prove source-driven discovery without an operator prescribing a question or person.

### F6 — Source-driven question obsolescence needs its own lifecycle proof

**Concrete unqualified interaction, not a reproduced defect.** Native Assimilation can activate and
update inquiries. Completed Learning can issue contact or retire it through `capture_pass`; targeted
answer review preserves continuity. The inbox checks accessible issued input and whether the inquiry
is open. Those facts alone do not prove that a question already answered by an ordinary new Slack
reply disappears promptly while the broader inquiry remains open.

**Action:** first exercise that exact native source → inquiry → pending-contact path. Patch only if
it fails, reusing canonical inquiry effects, current-writer withdrawal and existing processing events.
Do not add unconditional model work to GETs or withdraw contact for every irrelevant State change.

### F7 — Multimodal capture is ahead of customer-specific fidelity proof

**Known qualification limit.** Voice is locally transcribed with a pinned offline runtime; all
readings remain machine-derived and attributed. Whole-clip positions are explicit, not verified word
alignment. Images/PDFs have unit coverage and source return. Actual noise, terminology, handwriting,
mixed languages and physical phone capture for a selected customer have not been qualified here.

**Action:** test the selected customer's actual formats and language, preserve original playback and
one-message corrections, and clarify only consequential ambiguity. No forced transcript approval,
guessed names, automatic downloads or provider/API fallback.

### F8 — Improvement and reuse need a product-value gate

**Existing foundations, prospective value.** Operating knowledge can retain steps, handoffs,
conditions and unknowns. Goal outcomes can retain expectations and later observations; ordinary
reports can remain linked to an inquiry without creating a Goal. Those capabilities do not establish
that an insight transfers to a new situation or an improvement works.

**Action:** qualify one cross-time/cross-subject explanation, one reusable effective practice and one
later outcome that changes the earlier account. Keep a proposed direction, reported execution and
measured effect distinct. Reuse current services; automatic company actions remain out of scope.

### F9 — Slack source capture is not a Slack inquiry conversation

**Confirmed product-surface boundary.** `SlackMediaSubmission` is a source contribution and explicitly
has `question_id=None`. The inspected human-question delivery/reply API is the authenticated web
surface. Native Slack operation primitives exist, but the media integration does not bind an
employee's Slack reply to a Fyralis-issued question or deliver that question in Slack.

**Action:** choose the pilot's question surface explicitly. Web can use the implemented loop. If
employees must ask/answer entirely in Slack, add a thin authorized delivery/reply adapter to the
same inquiry/request/media services, with exact question identity, sender mapping, attention and
delivery accounting. Do not interpret arbitrary nearby messages as answers or enable general Work.
This optional surface is not justified merely because Slack is an input source; the pilot workflow
must require it. Current Slack source/attachment proof must not be reported as bot-conversation proof.

## What is already fixed and should stay fixed

- General human inquiry outside a CapabilityNeed/Goal; sparse/voluntary reports and a typed context hold.
- Explicit subject/event-time/correction metadata; answered-question continuity and whole media groups.
- Required marginal-value reasoning and withdrawal after current-author abstention.
- General interpretation of standard terminology without treating it as company evidence.
- Source-scope/procedure precision guidance and source-support correction mechanisms.
- Save-only authenticated capture; finite authorized background processing; original-source reading.
- Single-host upload/Slack media path, local speech, document publication and current-access revocation.
- Attributed operating knowledge, shared current-understanding reads, cited Ask and cold replay.

The prior saved live studies demonstrate useful bounded cases as well as failures. They do not
justify deleting these foundations or presenting all remaining issues as missing instructions.

## Recommended execution order

The [detailed action plan](../plans/company-understanding-reliability-20261112.md) defines eight
bounded packets and explicit gates: correct qualification → conversation reading → continuity and
obsolescence → evidence/value qualification → autonomous composition → semantic transfer/media
coverage → product/outcome readback → selected customer pilot. Semantic experimentation is conditional
on the actual remaining failure; it must precede any permanent reviewer subsystem.

No implementation was performed by this audit. Application suites were not rerun, and no new live
behavior or production readiness is claimed. Current/journey and the diagnostic learning record are
updated. No new runtime architectural decision or human-agreed deferral changes decisions/TODO;
the existing failed-proof database retention, old ledgers, pauses and deferred Work remain intact.
