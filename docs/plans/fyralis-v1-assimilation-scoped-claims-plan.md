# Assimilation scoped-claim implementation and qualification plan

Date: 2026-09-07. Status: proposed; this request authorizes the plan, not implementation or live calls.
Implementation base to recheck: `codex/assimilation-persisted-scope`, `78f99a0a`, with runtime inherited
from `7b74beda`. Preserve the unrelated dirty main checkout. The preceding investigation is
`docs/reports/persisted-scope-root-cause-20260907.md`.

## 1. Outcome and scope

Make each saved State answer carry the attribution and applicability needed to interpret its
material claims correctly when later information arrives. Address three separate problems:

1. Formation: preserve source-relative meaning when knowledge first becomes State.
2. Recovery: repair already ambiguous entries without destroying material history.
3. Evolution: incorporate new events, corrections and delayed reports without regressing meaning.

The smallest proposed executable core is a scoped proposal plus a deterministic text assembler,
inside the existing Assimilation call. Reuse State entries, ordinary admission, Evidence, existing
embeddings, Search and State history. Do not first build a claim registry, graph, temporal database,
background migration, reviewer or second summarization call. Structured proposal data is run-local
and journaled for replay; the State statement remains the existing persisted representation.

This is a hypothesis about better model behavior. Code can guarantee that declared qualifications
reach the saved words; code cannot guarantee that the model identified the right qualification.
Promotion requires evidence for both properties.

## 2. Correct the acceptance contract first

Preserve all old source packets, model outputs and adjudications. Use the new investigation's v3
interpretation: 19 State-operation proposals and one Search request. Candidate E/revised/18 did not
KEEP an entry; it requested Search and was never finalized by the one-call assay.

Before changing model input, freeze case-level expectations in five separate categories:

| Category | Meaning |
|---|---|
| False or contradictory assertion | The stored claim contradicts established evidence in the same scope |
| Missing material knowledge | A required outcome, condition, correction or qualification disappeared |
| Ambiguous scope | More than one materially different reading remains plausible |
| Retention-policy violation | Useful historical context or an explicitly required control was needlessly changed |
| Incomplete workflow | Search, repair or execution has not reached a final State decision |

Do not convert Search into failure, treat a good QA answer as proof of corrected State, or merge all
categories into one score. Exhausted budgets and abstention have their own recorded outcomes.

Decide materiality before seeing candidate outputs. Historical knowledge is independently material
when a question concerns what an actor knew at a decision time, audit/review completeness, or another
explicit company consequence. Otherwise incidental report commentary can remain in Evidence.
Preserve the old strict January8 control as a historical retention-policy result; do not relabel
its old failures as passes. Add fresh controls where retaining historical knowledge is substantively
necessary. An omitted incidental qualifier is not automatically a false current-world assertion.

Gate G0: frozen fixtures, required meanings, permitted alternatives, retention rules and evaluator
categories are complete. They must not require exact wording, except for explicit no-change controls
and deterministic compiler/replay checks.

## 3. Minimal scoped proposal contract

Prototype outside production first, as a new evaluation version. Keep one model call per normal
Assimilation turn; existing Search and repair can still introduce later turns.

### Meaning-bearing output

A proposed answer contains an ordered list of claims. Each claim contains:

- Ordered `parts`, each with `kind` and literal `text`.
- `kind` is `assertion`, `attribution` or `applicability`.
- Issued `basis_evidence_handles` supporting newly asserted meaning or scope.

Applicability is natural language, covering event/observation time, perspective, conditions or other
necessary bounds. Do not introduce a universal ISO-date slot or equate record time with event time.
A genuinely unconditional assertion does not need invented applicability. Unknown material scope
must be expressed as uncertainty in the saved parts or lead to Search/abstention when necessary.

The parts are the actual words to save, not private reasoning or metadata for a later writer. For
example, a January-outcome claim can contain:

```json
{
  "parts": [
    {"kind": "attribution", "text": "According to the Jira outcome record, "},
    {"kind": "applicability", "text": "for Project BBBBBB's January 1 review, "},
    {"kind": "assertion", "text": "approval was granted after four days."}
  ],
  "basis_evidence_handles": ["<issued Jira Evidence handle>"]
}
```

The assembler concatenates literal parts in order, and then claims in order. The model supplies
ordinary punctuation/spacing in those parts; there is no second model rewrite or formatter that
can omit qualifications. This also permits reconstructing an already adequate statement exactly.
Do not force a new display format or blanket format-only revisions of historical entries.

Parts do not prove semantics: labeling the wrong date as applicability is still an error. Do not
add keyword tests that infer temporal truth from the presence of “January” or “as of.”

### Question ownership and granularity

Use existing entry identities and dimensions for existing questions. Several claim components can
jointly answer a useful question, but a cross-episode knowledge assertion must not acquire a January
scope solely by sharing a paragraph with a January measurement. Split into separate existing-style
State entries only when there are independently useful questions, with ordinary ADD authority and
Evidence. Do not create one entry per sentence, word, source or incidental field.

If the January8 knowledge fact is material, keep it explicitly about that source at that time. If
it is incidental, leave it in Evidence. In either case preserve the January measurement and add the
February measurement under its own appropriate question. Source silence never establishes that no
later event occurred company-wide.

### Operations

The model-visible `update_object_state` proposal has:

| Field | Behavior |
|---|---|
| `object` | Existing issued owner handle |
| `add` | New question/dimension, lifecycle, epistemic form and scoped claims |
| `resolve` | Issued existing entry, scoped claims, existing support mode/epistemic form, adequacy/change reason and explicit reconsideration Evidence |
| `support` | Existing corroboration semantics and fields |
| `close` | Existing closure semantics and fields |

`resolve` replaces model-selected KEEP/REVISE for active existing questions. There is no parallel
free-form `statement` field or independent “intended answer” to disagree with the scoped proposal.
SUPPORT/CLOSE cannot accompany RESOLVE for the same entry. ADD does not account for an existing
required entry. Read-only and synthesized entries retain their existing restrictions.

The reason is diagnostic; it cannot contribute words or authority to the saved answer. A same-text
proposal cannot introduce a durable metadata-only change; that is not supported by current State.

### Deterministic lowering into current operations

1. Validate the issued owner/entry, proposal shape and permitted disposition.
2. Assemble the exact statement from claim parts without semantic rewriting or truncation.
3. Collect the declared Evidence basis in stable order, removing only exact duplicate handles.
4. Existing entry + exact original text -> normal KEEP. Preserve its original words and version.
5. Existing entry + substantive changed text -> ordinary REVISE with its support mode and basis.
6. Case/whitespace-only changes remain rejected under the current normalization rule.
7. New question -> ordinary ADD. SUPPORT and CLOSE keep their existing paths.
8. Run all normal admission and State-write checks. Assembling text grants no extra authority.

For KEEP, map only explicitly supplied reconsideration Evidence to the existing field. Do not
silently map historical grounding Evidence into a field that requires a current trigger. This
avoids introducing a new protocol failure while changing the wire.

Preserve existing EXTEND semantics: unchanged predecessor facts inherit their established support.
They must not require fresh Evidence just because the proposal is structured. In the small core,
a claim without new Evidence may be retained only from the same issued predecessor, as an exact
contiguous text component, with EXTEND where a revision occurs. Reworded or newly scoped claims
need ordinary issued Evidence. This is a narrow provenance rule, not semantic proof. State from
another entry is not new Evidence for ADD; splitting a question must obey existing grounding rules.

Do not make full-basis retrieval a new ritual for KEEP. Missing evidence needed for an actual
semantic change follows the existing Search path.

Gate G1: the pure proposal/parser/assembler produces exact existing operations and rejects invalid
inputs with no State writes. No production wiring, migration or background work before this gate.

## 4. Small executable proof before integration

Create focused tests for:

- Every attribution/applicability part appears exactly in assembled and persisted text.
- An unchanged explicitly scoped answer produces KEEP and no new version.
- January outcome plus source-relative absence can become a scoped answer without losing duration.
- New February knowledge does not overwrite January or erase required historical knowledge.
- An unknown source cutoff is not manufactured from arrival time.
- Exact predecessor retention uses EXTEND; newly introduced meaning requires issued Evidence.
- A changed applicability clause produces REVISE even if the measurement stays constant.
- Duplicate dispositions, unissued owner/entry/Evidence, invalid write scope and unavailable required
  basis fail under existing admission, including indirect and read-only targets.
- SUPPORT and CLOSE remain distinct; normal Assimilation cannot rewrite synthesized Learning.
- Maximum statement/output sizes use existing capacities; rejected excess is retained, never silently
  truncated. The scoped structure must not reintroduce tiny per-batch limits.

Do not write tests that simply assert the prompt contains a sentence. Test actual wire schemas,
compiled operations and negative authority boundaries. These tests prove mechanics, not model quality.

## 5. Live semantic development gate

Run complete logical workflows rather than assuming each model call is final:

1. Original formation: January1 register -> January8 outcome, starting from the relevant source and
   pending-state packet. Include original physical calls1/8, not only failed February packets.
2. Legacy recovery: original packets18/24 with the inherited ambiguous State and valid-history
   control. Continue any permitted Search before grading finalization.
3. Ordinary evolution: correctly formed January State -> February result -> delayed January report
   -> authoritative January correction. Preserve the distinct February event throughout.

Use both supported old-policy/current-contract and revised-policy compositions. Freeze the complete
physical prompt/schema, not just the policy file. Compare current baseline with the candidate using
the same initial Evidence and snapshots. In this small gate also run one matched control with the
same normalization/reconciliation instructions but the existing operation wire. This isolates the
benefit of structured claim output from the benefit of fixing the formation procedure. Do not add
more prompt variants after every failure. Record model configuration, invocation limits, retries,
Search, repair and physical calls separately. Do not silently expand the previous experiment's
64-call ledger; create a separately frozen, explicitly authorized phase manifest for new live work.

Repeat the original recovery pair twice more per policy only after the first sample passes. Keep
all failures and identify development examples as such. A Search request is pending until Search
returns and the model finalizes, abstains, or reaches a recorded execution/budget boundary.

Gate G2: formation, legacy recovery and ordinary evolution satisfy all required semantic categories
under both policies, including required history and new facts. No safety or authority weakening.
The scoped wire must show useful benefit over the matched existing-wire control. If that simpler
control meets all the same requirements as well, select the smaller prompt/procedure change and
skip new production wire/receipt machinery; the persistence, transfer and continuation gates still
apply. If neither qualifies, neither is promoted.
If the candidate is not better, stop before production integration; classify the failure at the
claim/scope/retention/workflow boundary. Do not keep tuning against the same two paragraphs indefinitely.

## 6. Integrate one runtime path only after G2

### Code inventory

The inventory below applies if the scoped proposal wins G2. If the existing-wire control wins,
limit production edits to shared policy/composition versions and related tests, archive the unused
prototype, and leave provider/journal/storage contracts unchanged.

| Surface | Planned change |
|---|---|
| `src/fyralis/semantic_loop/` | Add the small typed scoped-proposal/assembler module; map to existing operations |
| `tools.py`, `types.py`, exports | Carry the scoped proposal receipt and its compiled response through the current typed contract |
| `providers/codex_cli.py` | Align strict schema, payload instructions, parser and rendering for the new wire |
| `prompts.py` | Replace obsolete paragraph/operation-output instructions with the scoped contract; retain Evidence, identity and authority policy |
| `scripts/old_prompt_policy.py` | Compose old semantic policy with the same new wire; remove conflicting legacy output instructions from the active composition, preserve archived bytes |
| `runtime.py`, `admission.py` | Lower through one trusted path; preserve current scope, basis, repair and atomic-write checks |
| `journal.py`, `postgres.py` | Retain the submitted scoped proposal, compiler version/digest and deterministic compiled result in the existing attempt response JSON; verify replay |
| `object_states.py` | Reuse current statement/entry persistence; make no new claim table or interval column |
| Composition roots and runners | Supply matching prompt/protocol/compiler identities for every active caller |
| Architecture snapshots/tests | Update affected public contracts and all current fixtures/adapters |

Prefer a typed receipt within the existing attempt response JSON over a new SQL table or column.
Prove that the current journal can round-trip it before deciding a migration is necessary. The
model supplies only one scoped proposal; the compiled operations are derived, never a second
independent model output. Replay must verify the correspondence rather than trust divergent copies.

Inspect every active normal State writer, including question-time corrections if supported by that
path. Do not leave a raw-paragraph escape path for a current caller. Scientific Learning retains its
separate synthesized-State contract/authority; it must read the resulting statements normally, and
its semantic/replay tests must pass. No Learning redesign belongs in this change.

### Versions and historical compatibility

Allocate fresh prompt/protocol/compiler versions after rechecking the implementation base. Current
inspection: general59/protocol24 and State-only60/protocol40. Do not assume those numbers remain
available if another branch advances.

New requests accept the new proposal wire only. Historical journals retain an explicit reader keyed
by their old protocol/version; they do not become a fallback for new writes. Completed historical
replay is a deliberately permanent evidence reader. Old unfinished attempts must not be reinterpreted
under the new contract. Use settled checkpoints and explicit continuation provenance.

Before closeout, search producers and consumers of KEEP/REVISE/statement fields, schemas, serializers,
repair classifiers, composition roots, evaluation adapters and public snapshots. Retire old active
proposal writers in the same change. Internal admitted KEEP/REVISE operations remain intentional.

Gate G3: database-backed formation/update/readback, rejected-write atomicity, real provider schema
parity and journal replay pass. A provider-free synthetic call is not live semantic qualification.

## 7. Broader proof using real width20 batches

Reuse the twelve frozen, unrun transfer scenarios as seeds; freeze their extensions before exposing
candidate outputs. Cover the six existing families: knowledge scope, distinct episodes, corrections,
delayed arrival, visibility and conditional/historical applicability. Include a substantive audit
case where an actor's historical knowledge must survive.

Build a mixed company stream with four chronological stages. At each stage, twelve scenario-bearing
signals plus eight routine/distractor signals form one actual20-signal Assimilation batch:80 signals.
Use distinct referents and varied language. Define each case's legitimate later event, delayed record
and correction/other controlled update before running; do not force an irrelevant correction onto
all cases merely to equalize stage counts.

Run matched baseline/candidate streams under both policies with actual source ingestion, Evidence
retrieval, State embeddings, admission, State persistence and automatic Learning. Known Object
binding remains explicit; this is not open-world registry qualification. There are48 case-stage
observations per stream, not48 independent cases. Search, repair and Learning may use more than four
physical calls; report real counts and continue allowed workflows.

Inspect actual State after every stage. Evaluate from independently specified facts and scopes,
with QA as a separate check. Measure:

- Required facts, scope, corrections and source strength preserved.
- No false current absence, public/private conflation or invented event completion.
- No recurrence of ambiguity after the delayed source arrives.
- No unnecessary entry/episode duplication or inflation of Learning cases.
- No forced global history rewrites; both prompt policies meet the same semantic requirements.
- Prompt/output size, latency, Search/repair calls and total model/embedding calls.

Gate G4: candidate streams pass the required State semantics and retention controls, with no
material regression against baseline. Adaptive failures become development regressions; new
counterparts are needed before making fresh transfer claims. No pooled percentage can hide a lost
material fact or a serious authority failure.

## 8. Resume the original company story from checkpoint6

After G3/G4, run the appropriate provider-free preflight for the final runtime digest. Use the
existing checkpoint fork/continuation scripts and the preserved recovery source:

`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-semantic-meaning-repair/artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint6-recovery-20260907T180312Z`.

Verify its manifest, checkpoint6 dump and settled journals. Restore into a uniquely named disposable
clone; preserve source database/files. Continue batches7/8 with real embeddings, Search, automatic
Learning and QA. Prefix checkpoints remain inherited evidence; do not claim a fresh full-history
run under the new contract. Do not add a fake signal to restart a zero-record boundary.

Inspect all five ambiguous January entries, AAAAAA's explicit-history control, all February outcomes,
corrected5/4/5 versus0/0/0 January comparisons, visibility and release-specific dependency resolution.
An unneeded source-history detail may be omitted only under the frozen materiality policy, with its
historical Evidence preserved. Actual saved State decides the result.

Retain every successful checkpoint before QA. Fix identifiable minor runtime defects and resume the
same boundary after focused regression checks; record the intervention/runtime digest. Do not
silently hand-edit semantic answers or loosen truth/authority checks. Repeated serious semantic,
authority or corruption failures stop qualification and remain visible.

Gate G5: continuation finishes with correct persisted meanings, justified Learning, separately
correct QA and call-free replay. Report whether any manual intervention occurred. Broad company-wide
coherence, open-world discovery and production reliability remain distinct claims.

## 9. Recovery and failure checks

Before the live continuation, test interruption at provider acknowledgement, journal completion,
State commit and terminal marking. Recovery must not duplicate revisions, Learning cases or calls.
Recorded new-protocol proposals replay through their frozen compiler version. A missing/unknown
provider outcome remains indeterminate instead of being silently retried and counted once.

A model-generated unissued handle, unsupported scope or malformed proposal must use the existing
bounded repair mechanism with exact rejected bytes retained. Do not invent a new independent retry
allowance for every new field. If current repair cannot represent the new shape, repair the shared
contract and tests before the run, not after discovering it halfway through.

## 10. Lifecycle and closeout

| Category | Added/changed | Removed or preserved |
|---|---|---|
| Runtime | One scoped-proposal lowering path after gates | Existing State writer/authority retained; old active paragraph proposal writer superseded |
| Contracts | Scoped parts/proposal receipt and new wire version | Admitted KEEP/REVISE retained internally; historical protocol decoding preserved explicitly |
| Schema/migrations | Existing response JSON carries receipts if sufficient | No new State/claim/time tables; no migration without demonstrated necessity |
| Configuration | Version identities in existing composition | No permanent A/B runtime flag, scheduler, reviewer or new embedding configuration |
| Tests | Formation, recovery, evolution, full Search, persistence/replay and mixed width20 cases | Original tests/failed receipts retained as history; obsolete active fixtures updated |
| Artifacts | New immutable phase manifests, raw outputs and adjudications | Prior20 calls and v1/v2/v3 adjudications never rewritten |
| Documentation | This plan, final report and meaningful journey/decision/lesson/TODO records | Prior history preserved; no empty checklist edits |

Owner of temporary evaluation code: the implementing task on `codex/assimilation-persisted-scope`.
At successful G2 selection, archive exact A–E adapter/runner source alongside its receipts. Before
G3 integration closeout, remove unselected active evaluation imports/choices and the superseded
prototype; keep only deliberate historical reproduction artifacts. Final cleanup audit must find
no old output writer serving new-protocol requests.

At G5 closeout, list exactly what was removed, what remains as historical reading and what is still
unqualified. Update journey and material decisions; update learnings for reusable findings and TODO
for genuinely changed/deferred status. Keep provider-free correctness, live semantic behavior,
checkpoint continuation, replay and production activation as separate results.

## 11. Recommended execution order

G0: freeze meaning and evaluator categories.
G1: prove the scoped proposal/assembler mechanically outside production.
G2: prove formation, legacy recovery and evolution with real model workflows under both policies.
G3: integrate one path and prove real persistence, authority and replay.
G4: run mixed width20 transfer streams with current embeddings and automatic Learning.
G5: continue the original story from checkpoint6 and inspect saved State before declaring success.

The requested result is a working, tested repair. A prompt edit, schema-valid output or successful
QA answer alone does not complete it. A failed named gate is evidence to diagnose, not permission
to ship a more complicated unproved runtime.


## Implementation authorization — 2026-09-07

The user approved implementation and qualification. Work remains on the isolated scoped-scope
branch at78f99a0a. G0 expectations/formation packets are frozen in benchmarks/scoped_claims_v1.
The first development screen uses four original packets under both policies and three configurations
(current, normalization-only, scoped). A separate96-physical-call development ledger includes
Search continuations/repeats/repairs; it does not reuse or alter the prior64-call ledger. Later
transfer/story manifests will record their explicitly bounded case/stage scope and actual calls.
This authorizes the plan's execution; production integration still requires G2.
