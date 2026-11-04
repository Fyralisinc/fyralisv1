# Dependency formation and evolution investigation — 2026-09-06

The original failure starts with an interpretation that remains ambiguous as the company changes:
State stores a dependency for a dated deployment, while later updates change related target entries.
The saved trace establishes this behavior. It does not establish that initial extraction alone is
wrong, or that evidence omission alone causes failure. A new two-source live integration successfully
made the supersession explicit in committed dependency State, but several context differences prevent
attributing that success solely to the revised prompt's formation policy.

## Original creation and subsequent evolution

Source `record-007` says:

> Approved delivery dependency: Project AAAAAA depends on Vendor Lyra's gateway for Customer Orbit's
> January 31 deployment. Customer Orbit accepted January 31 as the target, conditional on gateway
> recovery and completed acceptance tests.

The source establishes the approved dependency and conditional target. It neither explicitly fixes
the relationship forever to an immutable January31 episode nor establishes that the relationship
continues independently of changes to the deployment plan. The date-qualified source is not a
corrupted summary: initial Assimilation retained its wording closely.

The saved creation response adds two questions:

- Project: `Approved delivery dependency`, with the dated dependency statement.
- Orbit: `Acceptance of January 31 deployment target`, with the conditional acceptance statement.

At that point both are useful. The second label, however, embeds a potentially changeable answer
value in question identity. Whether it means the historical acceptance act or the currently accepted
target is not independently resolved. The Project label itself contains no date; a label-only remedy
cannot explain that failure.

Trace from `live-20260906T145108Z/model-calls.jsonl`:

| Stage / logical call | What happened |
| --- | --- |
| B1 / 1 | Created the dependency and acceptance entries above. |
| B2 / 8 | Revised approval outcomes; kept dependency and acceptance. Appropriate for those signals. |
| B3 / 12 | Kept both during the audit update; no deployment change established. |
| B4 / 15, corrected 16 | Added a separate `January 31 delivery target commitment status` entry describing a conditional forecast; retained acceptance and dependency. Incident testing inability received its own dated question. |
| B5 / 22 | Revised the commitment-status entry to the private February14 decision; kept acceptance as a historical act and the dependency as consistent with rescheduling. Added historical notification status and vendor recovery assessment. |
| B6 / 28 | Corrected approval duration; dependency appropriately unaffected by that correction. |
| B6 / 29 | Revised acceptance to public February14; dependency stayed unchanged with a KEEP reason saying the new Evidence did not change it. |

B1–B5 in that file are inherited saved-prefix responses, not new executions on the later runtime.
Creation provenance is the earlier `live-20260906T141701Z` call1, started14:17:02Z; prompt SHA256
`b1faa765815a8da541b9bea18501e86141196116affdb44b676e826cef876448`.
The extracted trace is preserved in this experiment's `historical-trace.json`.

B5 must be judged with access scope intact. A private leadership decision is not permission to expose
February14 in public State. This investigation does not classify keeping the public acceptance at B5
as an access-control bug. B6 provides the public evidence and is the decisive public update boundary.

## What the implementation makes difficult

Question identity is selected by the model at ADD time. The label and complete statement carry its
meaning; Object references identify participants, not the role played by the January31 qualifier.
Revision cannot change the label: `StateEntryRevision` has no dimension field, and the State store
rejects a changed dimension (`object_states.py`, predecessor-dimension validation). This preserves
lineage, but makes careless initial scoping consequential. It is not a hard barrier to rewriting the
statement or explicitly qualifying superseded applicability.

The revised prompt already instructs ADD to avoid embedding changeable answer values in question
identity (`prompts.py`, QUESTION IDENTITY AND OWNERSHIP). Another copy of that instruction is not a
new solution. The original failure also involves deciding which independently changing questions
remain useful, and which clauses in their answers must evolve together.

The repeated KEEP explanations focus on preservation of the dependency/approval and reinterpret its
dated wording as historical. This is the directly observed failure behavior. It does not mean the
model failed to read the new date. Several outputs correctly update Orbit while preserving the old
Project wording. The full accepted State is therefore insufficiently explicit about applicability.

## New live source-to-State sequence

User authorization: the proposed creation/evolution investigation and sequence test. Frozen cap:
five calls including any existing audit/repair/re-review; sol medium,180-second deadlines, no transport
retries, no protocol correction. Actual use: **two calls**,19:50:33Z–19:51:12Z. Both steps completed
with writes. Runtime source `e1006dff`; no prompt/runtime changes.

An empty disposable PostgreSQL database received the original `record-007` content, native Notion
signal type, authority description and source timestamps. Actual Evidence append, Object binding,
Retrieval bootstrap, SemanticLoop, trusted admission, journal and State store executed. The model
created its own entries, which committed. The exact public `record-103` notice then arrived, and the
runtime loaded the committed State. No entry label or statement was supplied or rewritten by the
harness. Post-run checks prove second-call prior statements, labels and version IDs match the first
committed State exactly; both resulting entries are version2 with correct predecessor lineage.

Initial generated labels:

- `delivery dependency for Customer Orbit deployment`
- `acceptance of deployment target`

The dependency statement still used the source's January31 wording. On the second call:

- Orbit's existing acceptance entry was revised to February14 with January31 explicitly superseded.
- Project's existing dependency entry was revised with EXTEND, preserving original support. It now
  explicitly describes the January31 dependency historically, states the target was superseded,
  and says the later notice does not establish whether the dependency applies to the revised plan.

Thus the unchanged stale wording was removed from committed current State. This was not merely a
plausible explanation or uncommitted proposal. It also does not prove that the system has fully
preserved an ongoing operational dependency: the new answer conservatively leaves applicability
uncertain. Whether stronger continuity is justified remains a separate semantic criterion.

The existing reviewer remained wired, but made **zero calls**. Both entries were revised, and
`coherence_candidates` excludes revised/closed entries from initial candidate selection. This run
provides no reviewer-convergence evidence and does not prove all revised proposals are coherent.

## Why this is not exclusive root-cause proof

The successful sequence differs materially from failed B6:

1. The second bootstrap retrieved `record-007` in the two-record corpus. Its reasons include lexical,
   source-local, recent-evidence and counterevidence-candidate. No optional Evidence hydrator was
   configured. The original source was absent in failed B6. Project is `affected_existing` here,
   which exposes its already-visible supporting handle; failed B6 treated Project as direct.
2. Initial State was newly model-generated with the revised prompt. Question labels differ, and
   there are only two entries rather than the accumulated incident/decision/history context.
3. This test omits B2–B5, private/public transitions, routine records, approval corrections and
   Learning. It uses single-source steps, not20-signal batches or production ingestion adapters.
4. The test Object helper registers all three participants as project kind; the saved story uses
   organization kind for Orbit/Lyra. Names and native source wording are preserved, but this is an
   additional fixture difference, not an exact production replay.
5. There is one live sample. There was no paired old-prompt formation control.

A preliminary adjudication incorrectly attributed Evidence retrieval to affected scope. It is kept
as `adjudication-v1.json`; `adjudication-v2.json` corrects this using the saved bootstrap. Scope controls
support-handle presentation; retrieval had already returned the original record.

The strongest conclusion is that the existing core can create and evolve this understanding without
manual State repair. The unresolved failure is maintaining that semantic clarity through richer
history and uneven evidence exposure. Neither initial formation alone nor source absence alone is
proven necessary or sufficient. Do not promote the prompt or rewrite the original failed rubric.

## Next discriminating test

Before another prompt edit, compare matched requests from the *same generated State*: retain versus
omit the original supporting source, leaving all other content fixed. Separately add the real public
incident and scoped private-decision sequence to identify when related questions fragment. Preserve
principal isolation. Treat these as separately bounded experiments; the completed five-call-cap
attempt is closed, with three unused slots, not permission for extra probes.

## Artifacts, validation and lifecycle

`artifacts/evaluation/dependency-formation-sequence-v1/` preserves the executable, original-source
extraction, frozen private expectations, zero-call preflight, actual requests/prompts/schemas/raw and
typed responses, both committed State snapshots, result receipts, database dumps, history trace and
versioned adjudications. All frozen runtime/source hashes verified unchanged. The successful live
DB is named in `live/database.json` and retained with its dump; preflight DB was dumped and removed.
A manifest seals the artifact files. Original failed databases/receipts and prior experiments remain
untouched. No live calls after completion.

Added experiment artifacts and this report; updated journey and reusable lesson. No runtime,
prompt version, contracts, schema/migration, configuration, registry, tests or compatibility path
changed, superseded or retired. No architectural decision was made; decisions.md remains unchanged.
Existing qualification/full-story deferrals remain open; TODO status is unchanged. No new runtime
tests were needed for an investigation-only change; artifact identity, lineage and diff checks were
used instead. Nothing was removed except the disposable preflight database.
