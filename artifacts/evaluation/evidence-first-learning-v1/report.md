# Evidence-first Learning repair and proof

Implemented on `codex/evidence-first-learning`, September 9, 2026. Prompt v22 starts discovery with
concrete observations and answerable relationships, tests the scope and exceptions of the resulting
claim, and resumes inquiries only when their missing observations change. Empirical admission,
source references, access, ownership, schemas, Search budgets and worker cadence are unchanged.

A failed background job no longer reserves an inquiry forever through an unfinished seed when it
has neither an inflight model attempt nor a journaled State transition. Original failed rows remain
untouched; the question can be issued on a fresh discovery. Running jobs and unfinished effects
continue to reserve it. This is eligibility recovery, not an automatic retry of old jobs.

## Verification

- 65 focused PostgreSQL/runtime/admission/replay/worker regressions passed. Four new cases cover a
  settled failed reservation, a running job, an inflight attempt and a journaled transition.
- Scoped Ruff, mypy, public contract snapshot and git diff whitespace checks passed.
- Read-only execution of old and repaired selectors against the actual Rook database confirms the
  stranded cross-project inquiry becomes eligible. Its historical seed remains testing; it was not
  rewritten or replayed. See rook-recovery-selection.json.
- Six physical live model calls, using gpt-5.6-sol / medium, completed. Original and new discovery
  prompts received identical frozen current public State. The first two automatically proposed
  candidate questions were tested without selecting desired answers.
- Both returned learned-belief proposals and passed the unchanged pure grounding assessment: five
  assessed cases for acceptance reviewability and two for research versus operational adoption.
- The original single-drill text-versus-color question, including its recorded Search context,
  stayed an Investigation. It did not turn one drill into comparative reliability evidence.
- On an identical historical discovery packet, the original response resumed four investigations;
  the new response resumed none and proposed four fresh bounded questions. That is a single-packet
  result, not a measured general resumption error rate.

## Learned proposals

1. Across the assessed Relay, Lens, and Quarry cases, missing or incorrect execution inputs coincided with a result that did not test the patch or was unreviewable, whereas pinned execution inputs plus an agreed receiving reviewer accompanied reviewable or accepted handling. Those handoff conditions were not sufficient for the bounded trial to pass: QRY-38 failed from object-store quota exhaustion despite having them. Pass or final acceptance still depended on case-specific gates, including the correct tested version, bounded query and workload exclusions with customer acknowledgment, storage-design review, and quota, billing-unit, retry-budget, and approval constraints. This is a bounded descriptive relationship, not evidence that the handoff conditions cause success or are necessary in every review.

2. In the bounded Loom and Cedar decision episodes, unresolved workload-specific limitations coexisted with permission to continue a research-output milestone—Loom experimentation and Cedar workshop submission—while those milestones did not constitute operational adoption: Loom remained unenabled for Juniper Fleet and Cedar production integration remained uncompleted or unestablished.

## Interpretation and limits

The strongest positive result is useful bounded cross-project understanding with the existing
admission rules intact. The baseline also proposed promising questions when supplied the full
current State. Thus candidate framing improved in this comparison, but richer context and recovery
also matter; this does not establish that wording alone caused every earlier failure or quantify a
full-loop improvement. Baseline hypothesis testing was not rerun, so this is not a paired learned-
belief success-rate comparison.

These are semantic packet tests using production renderers and provider schemas. Current observed
State was enumerated for discovery; testing used bounded, source-linked current-State containers
selected by the generated seed references and then deterministic coverage. No evaluator answers or
raw fixture gold were provided. Production Search and database publication were not exercised.
The learned proposals have not been persisted into the original company database. No fresh full
company run or assimilation test was launched. Existing grounding/admission regressions separately
verify the mechanical writer path; they are not live persistence proof for these two proposals.

The packet harness initially omitted existing production discovery normalization, then encountered
entry-order and Object-column setup errors. Those local failures are preserved in live-attempt1-3.log.
Saved provider responses were reused; no extra discovery calls or weakened runtime rules were used
for these harness corrections.

## Lifecycle accounting

Modified one runtime module (discovery/testing prompts and resumption selection), added one focused
regression file, and updated the plan and implementation records. Superseded the hypothesis-first
prompt guidance and unconditional failed-job reservation behavior. No new schemas, migrations,
configuration, API fields, provider transport, admission bypasses, alternative runtime architecture
or compatibility flags. Historical failures and the prior dirty-worktree patch are preserved.
No runtime paths were deleted; no temporary compatibility cleanup remains. Public API snapshot
needed no new update. Existing old prompt packets remain immutable historical evidence.
