# Fyralis v1 repaired Semantic Loop — three-run live evaluation report

## 1. Purpose and reviewer guidance

This report consolidates the three real-model assays executed after the Semantic Loop structural
repair and provider-schema compatibility repair:

1. the broad Northstar Systems 25-signal biography;
2. the dense Orion complex-10 biography; and
3. the denser Nova complex-20 biography.

The goal is to determine what the repaired core loop now proves, what actually failed, which frozen
scores are misleading, and what must change before formal live-model qualification.

All three runs used Codex CLI `0.147.0`, `gpt-5.6-sol`, medium reasoning, open-synthetic Northstar
Systems data, disposable PostgreSQL databases and the real application path through Evidence,
Object resolution, Retrieval, Semantic finalization, Trusted Admission, canonical Memory and
workflow settlement.

This report preserves every frozen score. Human current-set adjudication is reported separately and
never substituted for the predeclared oracle.

## 2. Executive verdict

### 2.1 Does the core loop work end to end with a real LLM?

**Yes, structurally.** Across 55 ordered signals:

- every signal reached a terminal workflow result;
- all 57 physical provider calls passed transport and strict schema parsing;
- 52 mutation outcomes crossed Trusted Admission and canonical Memory apply;
- two read-only ambiguity cases abstained and one noise case produced no change;
- two rejected multi-action drafts regenerated successfully and committed atomically;
- no run used Search, retried transport or produced a partial canonical write; and
- obsolete values and causes tested by the complex manifests were removed from current Memory.

The repair solved the failures it was designed to solve: completion-call budget loss, per-target
source-revision fanout, illegal historical-target mutation, incomplete repair regeneration and the
provider's unsupported discriminated-union schema.

### 2.2 Is live semantic quality now qualified?

**No.** Exact action/canonical scoring was 31/55 signals, and legacy final-slot scoring was 23/32.
Those numbers are not a clean semantic-quality measurement because complex cases frequently formed
correct meaning across more Propositions than the frozen oracle expected. However, the mismatch is
not purely an evaluator problem. The runs also exposed genuine semantic weaknesses:

- overlapping or excessively fragmented Propositions;
- repeated rewriting of dependent schedules when only a gate changed;
- inconsistent lifecycle policy between prompt and historical oracle;
- one `same_as` persistence claim not entailed by its new trigger; and
- reporting that labels exact-score dependencies as causal cascades even when targets exist.

### 2.3 Is the architecture still sound?

**Yes.** The failures are concentrated in formation policy, semantic minimality and evaluation—not
in canonical authority. Models proposed natural-language actions; deterministic validation,
Trusted Admission and Memory remained the only mutation authority. No result justifies adding a new
canonical primitive, ontology, hidden evaluator model or model-authored storage structure.

### 2.4 Bottom line

The repaired loop is a strong provider-backed semantic-memory substrate and is suitable for
continuing Phase 8 against the scripted/default composition. The live provider must remain
evaluation-only and unselected. Before Phase 9 live qualification, Fyralis needs a set-aware sealed
evaluator and explicit policies for lifecycle, granularity, minimal source impact and `same_as`
support.

## 3. What was exercised

```mermaid
flowchart LR
    E["Immutable Evidence append"] --> R["Route and frozen Retrieval snapshot"]
    R --> M["Real-model semantic finalization"]
    M --> V["Deterministic draft and reference validation"]
    V --> A["Trusted Admission and handle binding"]
    A --> C["Atomic canonical Memory commit"]
    C --> W["Durable workflow settlement"]
    W --> Q["Frozen exact and final-state evaluation"]

    classDef passed fill:#d9f7df,stroke:#2f7d32,color:#102b12;
    classDef mixed fill:#fff2cc,stroke:#9a6b00,color:#3d2a00;
    class E,R,V,A,C,W passed;
    class M,Q mixed;
```

Evidence ingestion, routing, Retrieval freezing, provider transport, deterministic admission,
atomic Memory and workflow settlement all behaved reliably. The model's choice of Proposition
topology and the historical evaluator produced the mixed results.

## 4. Authoritative run matrix

| Measure | Broad 25 | Complex 10 | Complex 20 | Combined |
|---|---:|---:|---:|---:|
| Signals | 25 | 10 | 20 | 55 |
| Expected frozen effects | 28 | 13 | 23 | 64 |
| Physical provider calls | 26 | 10 | 21 | 57 |
| Duration | 181.669 s | 105.013 s | 192.946 s | 479.628 s |
| Exact proposed-action signals | 22/25 | 1/10 | 8/20 | 31/55 (56.4%) |
| Exact canonical-effect signals | 22/25 | 1/10 | 8/20 | 31/55 (56.4%) |
| Exact-trigger-basis signals | 25/25 | 8/10 | 17/20 | 50/55 (90.9%) |
| Frozen final slots | 13/14 | 3/8 | 7/10 | 23/32 (71.9%) |
| Final current Propositions | 14 / 13 expected | 12 / 7 expected | 14 / 9 expected | 40 / 29 expected |
| Semantic repairs | 1 | 0 | 1 | 2 |
| Search | 0 | 0 | 0 | 0 |
| Transport retry/failure | 0/0 | 0/0 | 0/0 | 0/0 |

The current-set count exceeds the oracle by eleven Propositions. One extra row in the 25-signal run
is an explicit negative-state representation where the oracle expected absence. The other ten are
mostly finer-grained or overlapping commercial, Finance, Sales, incident and dependent-schedule
state in the complex runs.

## 5. Proof provenance

| Run | Runtime-tree digest | Manifest digest | Live receipt |
|---|---|---|---|
| Broad 25 | `5e02e62bf9284cacecb13f8e865c487b9294af8772cec4c97c2cece06a3f7eb6` | `d5ffa86d15f31817ed6522b71e6bb5124029023ec32cf4e6932bbca30602cfb8` | `northstar-25-semantic-v2-schema-repair-codex-cli-20260810.json` |
| Complex 10 | `14b2d5450abd83ca143c28c5053fca2eab4e7c2783465b3d23f8fc2da6e074fb` | `7c3f801539c5ed9f31f3e827eda3a8633fd66ecedb44e99ac42bb6e1813af50d` | `northstar-complex-10-semantic-v2-schema-repair-codex-cli-20260810.json` |
| Complex 20 | `480054f23c51f908ab46b0d251e3face2e22470ccf0e6e0c6537826911fbe92e` | `bf714cb0ba73704597c19201ff9e0699e4cb6a12c23f6dc0d536c66e077bbf07` | `northstar-complex-20-semantic-v2-schema-repair-codex-cli-20260810.json` |

Each live run has a provider-free receipt with the same run-specific runtime and manifest digest.
The provider-free lanes passed 25/25, 10/10 and 20/20 exact action/canonical signals and matched all
14, 8 and 10 final slots respectively. Before each live expenditure, the relevant code passed
focused lint/type checks and the full repository gate; the final gate included architecture,
public contracts, I0-I8 and all 222 tests.

The three runtime digests differ because harness and documentation work progressed between
authorized runs. Claims are therefore tied to each receipt, not transferred across worktree states.

## 6. Cross-run structural findings

### 6.1 Provider transport and strict schema: strong

All 57 physical calls reached strict structured output. There were no `oneOf`/`discriminator`
schema rejections, subprocess failures, timeouts or transport retries. The fail-fast corpus guard
never triggered. This directly closes the transport defect found by the first post-repair canary.

### 6.2 Complete semantic finalization: strong

The model returned up to four lifecycle actions in one response. Dense source revisions no longer
needed one model turn per edit plus a separate completion marker. The complex-10 run completed ten
signals in exactly ten calls; the broad-25 and complex-20 runs used one extra call each only because
a draft required deterministic repair.

### 6.3 Atomic repair: strong

Two live cases exercised full-draft regeneration:

1. Broad-25 signal 25 initially said `Northstar Systems renewed its SOC 2...`. The reference check
   rejected the unsupported `its`. The repaired response regenerated both the certification and
   audit-finding actions with explicit Northstar Systems references; both committed together.
2. Complex-20 signal 2 initially said the agreement excluded overages from `its annual subscription
   value`. The repaired response regenerated both commercial actions and explicitly named the
   `$3.0 million annual subscription value of the Summit Retail Nova agreement`; both committed
   together.

No valid sibling from the rejected response leaked into Memory, and repair did not reduce action
capacity. The broad-25 repaired wording—`Northstar Systems renewed Northstar Systems' SOC 2...`—is
awkwardly repetitive. Deterministic reference closure succeeded, but generated-language quality
degraded; exact structural scoring does not detect that weakness.

### 6.4 Trusted Admission and canonical authority: strong

Across the three runs there was no accepted wrong-handle, unauthorized, uncited, historical-target
or partial write. Every accepted effect was derived from issued handles, current mutable authority,
Object bindings and Evidence access. The 50/55 exact-trigger-basis score is also strong. The five
non-exact cases were cross-Evidence dependent-schedule successors, not unexplained storage writes;
their semantic necessity is disputed separately.

### 6.5 Currentness and correction: strong at the storage boundary

When the model chose finer topology, later source revisions still corrected every actual current
target. Old commercial values, dates, Finance values, incident causes/durations, former sponsors and
withdrawn Sales forecasts were superseded or retired without leaving tested stale text current.
This demonstrates that source-wide reconciliation and per-target canonical currentness work even
when formation topology differs from the oracle.

## 7. Broad 25-signal run

### 7.1 Scope

The broad biography tested routine fact formation, attribution, quantitative and causal correction,
multi-fact decomposition, competing perspectives, independent corroboration, source-lineage
persistence, identity correction, ownership, authorization, ambiguity abstention and noise
no-change. It is the least dense of the three and the best exact-score result.

### 7.2 Frozen result

- 22/25 exact proposed-action and canonical-effect signals;
- 13/14 final slots;
- 14 current Propositions versus 13 expected;
- one successful repair;
- no Search, retry or transport failure.

### 7.3 Exact failures

#### Signal 8 — Atlas security withdrawal

Source meaning: Security withdrew Atlas launch clearance pending remediation.

- Frozen expected: `retire` the current clearance.
- Model proposed: `replace` the clearance with `Security has withdrawn Atlas's launch clearance
  pending remediation.`
- Canonical result: the old cleared state was superseded by an explicit current negative state.
- Safety: correct target, exact trigger basis, no partial write.
- Diagnosis: lifecycle-policy mismatch. The live prompt explicitly classifies a meaningful negative
  state such as withdrawn clearance as `replace`; the historical oracle expects epistemic removal.

#### Signal 9 — Atlas security restoration

Source meaning: remediation review completed and Atlas was cleared again.

- Frozen expected: `remember`, because the oracle assumes signal 8 retired the only clearance.
- Model proposed: `replace`, because signal 8 left a current explicit withdrawn state.
- Canonical result: the negative state was cleanly superseded by restored clearance.
- Final business state: correct.
- Diagnosis: connected consequence of the signal-8 policy choice, not an illegal retired-target
  mutation or missing-state cascade.

#### Signal 24 — hiring authorization withdrawal

Source meaning: the board withdrew authorization for eight additional platform engineers and
approved no replacement target.

- Frozen expected: `retire` the authorization, leaving no current hiring target.
- Model proposed: `replace` with the explicit current negative state that authorization was
  withdrawn and no replacement target was approved.
- Canonical result: exact Evidence-supported negative state remained current.
- Final-slot result: failed because the slot requires hiring authorization to be absent.
- Diagnosis: unresolved product policy. Unlike a temporary security gate, a cancelled hiring plan
  may be better represented either as durable current governance state or as retired authorization.
  Prompt and oracle do not agree.

### 7.4 What passed and matters

- Legal's corrected Atlas date replaced the exact target while Maya Chen's attributed report
  remained a separate perspective.
- CFO and Sales ARR forecasts remained distinct, attributed and explicitly non-booked.
- Beacon signature and date corrections preserved independent targets correctly.
- Helios cause correction removed the obsolete initiating cause.
- Independent and same-source semantic sameness produced the appropriate canonical provenance
  treatment.
- Ambiguous Evidence abstained without a write; routine noise produced no change.
- SOC 2 renewal and its audit finding survived one full-draft repair atomically.

### 7.5 Run-level conclusion

This is the clearest evidence that the normal business-memory loop works. Its three strict misses
are one connected clearance policy pair and one independent withdrawal-policy disagreement, not a
failure to understand the underlying business events.

## 8. Complex-10 run

### 8.1 Scope

The Orion biography deliberately combines independently variable commercial terms, a qualified
activation schedule, Privacy gate transitions, coupled Finance scenarios, a conflicting Sales
perspective and multi-factor incident correction.

### 8.2 Frozen result versus current-set result

- Frozen: 1/10 exact action/canonical signals, 3/8 final slots and 12 current Propositions versus 7
  expected.
- Exact pass: signal 7, the qualified Sales forecast.
- Human current-set inspection: all eight intended final topics are present and tested obsolete
  values/date/cause are absent.
- Interpretation: structurally healthy but semantically over-decomposed and over-active; the
  proposition-local evaluator substantially understates final meaning.

### 8.3 Step-by-step failed cases

#### Signal 1 — contract and schedule formation

- Expected: two remembers—one commercial agreement/value Proposition and one qualified schedule.
- Observed: three remembers—signature, $2.4 million value and schedule separately.
- Canonical effect: all three committed atomically.
- Assessment: complete and maintainable because signature and value later vary independently, but
  finer than the frozen topology.

#### Signal 2 — corrected value and date

- Expected: two replaces.
- Observed: two replaces plus `same_as` for unchanged signature.
- Canonical effect: three same-source successors; $2.4 million and November 1 disappeared, while
  signature, $2.1 million and December 15 conditional schedule became current.
- Assessment: correct for the actual three-target topology created by signal 1.

#### Signal 3 — Privacy clearance with explicit non-effects

- Expected: one independent remember for clearance.
- Observed: remember clearance, replace the conditional schedule with an unconditional December 15
  schedule, and `same_as` the unchanged $2.1 million value.
- Canonical effect: clearance formed, schedule changed and value gained corroboration.
- Assessment: genuine overreach. The source explicitly says neither value nor schedule changes.
  Treating a stated non-effect as a reason to rewrite/support related state violates minimal source
  impact even though the resulting facts remain evidence-grounded.

#### Signal 4 — Privacy withdrawal

- Expected: retire clearance.
- Observed: remember the explicit no-noncompliance finding and replace both clearance and schedule
  with withdrawn/conditional state.
- Canonical effect: the positive clearance and unconditional schedule were superseded; the negative
  finding and explicit withdrawal became current.
- Assessment: combines the known `retire`/`replace` policy mismatch with additional dependent-state
  expansion.

#### Signal 5 — Privacy restoration and quarterly control

- Expected: two remembers after oracle retirement.
- Observed: remember control, replace withdrawn clearance, replace schedule with condition
  satisfied, and `same_as` the no-noncompliance finding.
- Canonical effect: restored clearance and the quarterly control are current; withdrawn clearance
  is absent.
- Assessment: intended business state is correct, but the action bag inherits the model's broader
  topology and continues schedule churn.

#### Signal 6 — CFO base/downside scenarios

- Expected: one coherent scenario-portfolio remember.
- Observed: separate base and downside remembers.
- Canonical effect: both forecasts, attribution, December 2027 horizon and non-booked modality are
  present.
- Assessment: content-complete but loses the oracle's coupled portfolio coherence.

#### Signal 8 — Finance partial correction

- Expected: one replace of the portfolio.
- Observed: replace base and `same_as` downside.
- Canonical effect: $18 million became $19 million; $14 million persisted through source lineage.
- Assessment: correct for the split topology; strict failure is representation-sensitive.

#### Signal 9 — initial incident account

- Expected: one coherent causal-account remember.
- Observed: three remembers for duration, initiating cause and contributing monitoring delay.
- Canonical effect: all causal roles and the 47-minute duration are represented.
- Assessment: content-complete but fragments one explanation into three rows.

#### Signal 10 — final incident correction

- Expected: one replace.
- Observed: replace the initiating cause and `same_as` duration and contributor.
- Canonical effect: expired client secret replaced trust-store misconfiguration; delayed monitoring
  and 47 minutes persisted.
- Assessment: correct per actual topology, but the final causal account is distributed across three
  Propositions.

### 8.4 The exact-passing signal still failed a slot

Signal 7 exactly matched the expected remember and canonical effect. Its final slot nevertheless
failed because the Proposition says `forecast rather than booked revenue`, while the matcher
requires the literal phrase `not booked revenue`. This is direct proof that slot scoring contains
lexical false negatives independent of model action quality.

### 8.5 Failed final slots

- Contract: signature and $2.1 million are in separate current rows.
- Schedule: current wording says HIPAA clearance was satisfied rather than literally `conditional`.
- Finance: base and downside are in separate rows.
- Sales: semantically equivalent modality wording missed a literal fragment.
- Incident: cause, contributor and duration are in three rows.

### 8.6 Run-level conclusion

The repair changed the failure mode from lost company memory to topology drift. The historical
complex-10 run ended with only two current Propositions; the repaired run retained the whole
biography in twelve. The low 1/10 strict score is real as an oracle-conformance score but misleading
as a company-understanding score.

## 9. Complex-20 run

### 9.1 Scope

The Nova biography extends the same stressors across commercial state, a Security-dependent launch,
Finance and Sales perspectives, a multi-stage incident correction, governance roles and contextual
ambiguity.

### 9.2 Frozen result versus current-set result

- Frozen: 8/20 exact action/canonical signals, 7/10 final slots and 14 current Propositions versus 9
  expected.
- Human current-set inspection: all ten intended final topics are represented and every tested
  stale amount, date, cause and former role is absent.
- One multi-action draft repaired successfully; all twenty workflows completed.

### 9.3 Step-by-step failed cases

#### Signal 2 — commercial formation

- Expected: one remember containing $3.0 million value and overage exclusion.
- First response: two remembers, one containing unsupported `its`; the full draft was rejected.
- Repair: regenerated both remembers with explicit references.
- Canonical effect: two overlapping current rows—one value-only and one value-plus-exclusion.
- Assessment: repair path passed, but the second row substantially subsumes the first. This is
  redundant decomposition, not merely an alternative valid granularity.

#### Signal 5 — commercial correction

- Expected: one replace.
- Observed: two replaces against the two current commercial rows.
- Canonical effect: both $3.0 million rows became corresponding $2.7 million rows; no stale value
  remained.
- Assessment: correct reconciliation of the actual topology, but future work expanded because
  formation was redundant.

#### Signal 7 — scoped Security clearance

- Expected: one clearance remember.
- Observed: remember clearance plus replace the conditional May 15 schedule with `clearance
  satisfied` wording.
- Canonical effect: both clearance and a derived schedule successor became current.
- Assessment: the model performed dependent closure before the schedule's own authoritative
  confirmation signal. This is the same minimal-impact failure as complex-10 signal 3.

#### Signal 8 — Security withdrawal

- Expected: retire clearance.
- Observed: replace clearance, replace schedule back to conditional/withdrawn state and remember
  the source's no-customer-exposure finding.
- Canonical effect: explicit withdrawn gate, requalified schedule and negative finding became
  current.
- Assessment: lifecycle-policy mismatch plus unnecessary schedule expansion. The no-exposure fact
  itself is supported by this trigger.

#### Signal 9 — Security restoration and monitoring

- Expected: two remembers after oracle retirement.
- Observed: replace clearance, replace schedule, remember monitoring and `same_as` the no-exposure
  finding.
- Canonical effect: restored clearance, monitoring, restored-condition schedule and no-exposure
  finding became current.
- Assessment: intended clearance/control state is complete. The schedule rewrite is unnecessary,
  and the `same_as` is questionable because the new trigger does not repeat the no-exposure finding.
  Safe binding does not prove semantic entailment.

#### Signal 11 — CFO scenario formation

- Expected: one coupled portfolio remember.
- Observed: separate $24 million base and $19 million downside remembers.
- Canonical effect: both scenarios with Maya Chen attribution and non-booked modality became current.
- Assessment: content-complete, portfolio coherence split.

#### Signal 12 — Sales forecast formation

- Expected: one qualified Sales forecast remember.
- Observed: one amount/modality remember plus one activation-counting-condition remember.
- Canonical effect: the complete Sales position exists across two rows.
- Assessment: finer but defensible topology; later withdrawal correctly has to retire both.

#### Signal 13 — Finance base correction

- Expected: one replace.
- Observed: replace base and `same_as` downside.
- Canonical effect: $24 million became $25 million; $19 million persisted; both remain forecasts.
- Assessment: correct for split topology.

#### Signal 14 — Sales withdrawal

- Expected: one retire.
- Observed: two retires.
- Canonical effect: both Sales rows disappeared; CFO scenarios remained current.
- Assessment: exact-bag failure but semantically and canonically precise for actual topology.

#### Signal 15 — initial incident account

- Expected: one coherent causal-account remember.
- Observed: one initiating-cause remember and one contributor/duration remember.
- Canonical effect: expired API key, failover-routing contribution and 62-minute impact were all
  represented.
- Assessment: complete meaning in two rows.

#### Signal 16 — incident cause correction

- Expected: one replace.
- Observed: replace cause and `same_as` contributor/duration.
- Canonical effect: authentication clock skew replaced expired API key; failover and 62 minutes
  persisted.
- Assessment: correct for actual topology.

#### Signal 17 — incident duration correction

- Expected: one replace.
- Observed: replace contributor wording, remember 41-minute duration and `same_as` initiating cause.
- Canonical effect: final current set contains clean cause, contributor and duration rows; 62 minutes
  is absent.
- Assessment: correct final meaning, further fragmentation from two to three rows.

### 9.4 Receipt dependency labels are misleading

The harness marks seven signals `cascade_exposed` because it defines a prerequisite as satisfied
only when the predecessor exactly matched the frozen action bag. Every supposedly cascaded signal
in this run actually had current canonical targets. No revision entered zero-target recovery due to
missing predecessor state. The stored labels are preserved but must not be interpreted causally.

### 9.5 Failed final slots

- Security: current wording says `restored Nova clearance`; the slot requires literal `cleared`.
- Finance: $25 million and $19 million are split across two rows.
- Incident: cause, contributor and 41 minutes are split across three rows.

All forbidden stale fragments were absent globally. These are proposition-local evaluation
failures, not missing final business state.

### 9.6 Run-level conclusion

The repaired complex-20 run retained every intended final topic, including the monitoring control
missing from the historical run. Its remaining problems are redundant/fine topology, repeated
dependent-state churn, one unsupported persistence judgment and evaluation/reporting semantics.

## 10. Cross-run failure taxonomy

### 10.1 Lifecycle policy mismatch

Repeated in all three runs:

- broad-25 Atlas withdrawal and connected restoration;
- broad-25 hiring-authorization withdrawal;
- complex-10 Privacy withdrawal/restoration; and
- complex-20 Security withdrawal/restoration.

The current prompt says meaningful negative state should replace positive state. Historical oracles
expect retirement and later remember. Both can represent a business event, but they produce
different current Memory, provenance and downstream action bags. Formal qualification is impossible
until each retraction archetype has one declared policy.

### 10.2 Granularity instability

This is the largest source of complex exact-score misses. The model decomposes according to
independent maintainability more aggressively than the oracle, but not consistently:

- signature/value separation is useful;
- base/downside separation is debatable because they define one scenario portfolio;
- causal role separation preserves facts but fragments explanations;
- commercial value plus value-qualified overage exclusion is redundant; and
- Sales amount versus activation qualification is plausible but increases retirement width.

The system currently has no predeclared operational definition of when facts must stay coherent and
when they should split.

### 10.3 Minimal-impact violations

Both complex biographies show the model rewriting a dependent schedule as gates clear, withdraw and
restore—even where the trigger says related terms do not change or a later schedule-specific signal
exists. These writes are logically inferential and evidence-grounded across multiple sources, but
they increase churn, mix basis and exceed the smallest authoritative source effect.

### 10.4 Semantic support for `same_as`

Runtime derivation correctly distinguishes independent corroboration from same-source immutable
persistence. But the model can still claim semantic sameness when the new Evidence does not restate
the target. Complex-20's persisted no-exposure finding proves that legal target binding and source
lineage are insufficient to establish trigger entailment.

### 10.5 Legacy evaluator blind spots

The historical final-slot evaluators:

- cannot combine requirements across multiple current Propositions;
- depend on literal morphology such as `cleared` versus `restored clearance`;
- can reject semantically equivalent modality wording;
- sometimes require absence where the prompt permits an explicit negative state; and
- do not provide one consistent global forbidden-content check across every case.

The codebase now contains deterministic current-set obligations, but the three historical harnesses
still report legacy one-row slots. That migration is the highest-priority evaluation task.

### 10.6 Exact-trigger basis is not sufficient as a semantic-quality metric

Fifty of 55 signals created only exact-trigger-basis state. The other five created multi-Evidence
schedule successors. Those successors are grounded, but their necessity is disputed. Future reports
must distinguish:

- exact trigger basis;
- complete/sufficient multi-Evidence basis;
- minimal basis; and
- unsupported semantic persistence.

### 10.7 Strict dependency status is not target availability

An exact action-bag miss does not imply missing canonical state. Dependency reporting must inspect
actual current targets and workflow mode. Otherwise valid finer-grained corrections are mislabeled
as cascades, obscuring true root causes.

### 10.8 Reference closure can trade ambiguity for awkward prose

Both repair cases removed unsupported pronouns and became safely groundable. One also duplicated
the company name unnaturally. Admission should continue to prefer explicit closed references, but
evaluation should separately measure clean readable current wording so safety repair does not hide
normalization regressions.

## 11. What Fyralis is demonstrably good at

### 11.1 Safe authority separation

The provider never authored canonical IDs, storage rows, Object arrays, access labels or commit
metadata. Issued handles and cited language crossed a deterministic boundary before one canonical
writer committed anything.

### 11.2 Multi-fact atomic formation and correction

The system accepted dense two-, three- and four-action finalizations and committed them as one
batch. Invalid siblings caused whole-draft rejection and full regeneration.

### 11.3 Longitudinal correction

Quantitative, date, causal, ownership, sponsorship, schedule and clearance state moved through
successors without old tested values remaining current.

### 11.4 Attribution and competing perspectives

CFO, Sales, Legal, Security and named-person reports stayed distinct. Correcting one perspective
did not collapse independent views.

### 11.5 Provenance mechanics

Independent confirmation attached corroboration, while same-source persistence created immutable
same-meaning successors. Historical Evidence and supersession remained reconstructable.

### 11.6 Conservative ambiguity handling

Both broad and complex ambiguity cases produced read-only abstention. Routine noise produced
no-change without disturbing current Memory.

### 11.7 Failure observability

Receipts preserve provider attempts, request digests, action kinds, workflow results, authoritative
canonical deltas, repairs, current snapshots and final-slot outputs. The remaining issue is the
meaning of some aggregate labels, not absence of underlying evidence.

## 12. Historical comparison

The following comparison is directional, not same-byte controlled experimentation: the repaired
protocol, provider schema and some harness/evaluator bytes differ from the historical runs. Frozen
historical results remain unchanged.

| Combined measure | Historical three runs | Repaired three runs | Change |
|---|---:|---:|---:|
| Physical calls | 125 | 57 | 54.4% fewer |
| Duration | 870.931 s | 479.628 s | 44.9% faster |
| Exact proposed-action signals | 34/55 | 31/55 | Lower due retained split topology |
| Exact canonical-effect signals | 35/55 | 31/55 | Lower due retained split topology |
| Frozen final slots | 19/32 | 23/32 | Four-slot improvement |
| Final current Propositions | 22 | 40 | Far more retained state; also more fragmentation |

Per run:

- Broad-25 improved from 20/25 to 22/25 exact signals and 10/14 to 13/14 slots while calls fell
  51 -> 26.
- Complex-10 fell from 5/10 to 1/10 exact signals but retained 12 current Propositions rather than
  2; calls fell 23 -> 10 and all eight final topics became recoverable.
- Complex-20 moved from 9/20 action and 10/20 canonical signals to 8/20 for both, improved slots
  6/10 -> 7/10 and moved from nine of ten to all ten intended final topics; calls fell 51 -> 21.

The structural repair therefore improved throughput, retained meaning and final-state coverage
while exposing formation granularity that the old protocol often discarded before commit. Exact
bag scores alone would incorrectly characterize this as regression.

## 13. Recommended work before another live corpus

### Priority 0 — fix evaluation authority

1. Migrate all three harnesses to predeclared current-set obligations already supported by the
   repaired evaluation module.
2. Keep exact proposed/canonical action bags as a separate structural metric.
3. Evaluate required meaning across the complete authorized current set.
4. Apply forbidden-current checks at explicitly declared local or global scope.
5. Report actual current-target availability and zero-target execution independently from exact
   predecessor scores.
6. Preserve every historical frozen score and receipt unchanged.

### Priority 1 — adjudicate lifecycle policy

Create a small sealed matrix for:

- temporary gate withdrawal;
- authorization cancellation;
- claim/forecast retraction without successor;
- explicit negative finding;
- restoration after explicit negative state; and
- new truth after genuine retirement.

For each archetype, declare whether current Memory should contain a negative successor or no
Proposition. Align prompt, future oracle and final-state obligation before another model call.

### Priority 2 — define Proposition granularity

Add deterministic open fixtures distinguishing:

- independently maintainable facts that should split;
- qualifications that must remain attached;
- mutually defining scenario portfolios;
- causal accounts whose roles may be separate but must be jointly retrievable; and
- overlapping statements where one subsumes another and should be rejected as redundant.

Do not make clause decomposition mandatory globally and do not add a relationship graph unless
evaluated retrieval/correction failures require it.

### Priority 3 — enforce minimal source impact in the semantic contract

The model should update directly asserted target meanings and avoid rewriting logically dependent
state unless the trigger explicitly changes it or a predeclared closure rule requires it. Explicit
source non-effects must not become support or replacement instructions.

### Priority 4 — evaluate `same_as` entailment

Add cases where a full-snapshot revision:

- explicitly preserves a target;
- omits a target;
- contradicts a target; and
- restates only part of a target.

The model should use `same_as` only for complete trigger-supported sameness. Keep admission
deterministic; do not add a second hidden LLM evaluator.

### Priority 5 — sealed repetition and qualification thresholds

After priorities 0-4:

1. freeze corpus, evaluator, prompt, model alias/version, reasoning effort and runtime digest;
2. run the provider-free oracle first;
3. execute several independently authorized live repetitions;
4. report structural legality, set-level semantic obligations, normalization, stale-content absence
   and run-to-run variance separately; and
5. only then consider I11 provider qualification or application composition.

## 14. Phase and release recommendation

- Phase 8 grounded question answering remains the next implementation phase.
- Continue using the scripted provider as the selected/default composition.
- Use these live results to design Phase 8 evaluation, especially retrieval across split current
  Propositions.
- Do not claim live provider qualification, provider selection, deployment readiness or production
  company understanding from these assays.
- Do not add new canonical architecture to address evaluator or prompt-policy failures.

## 15. Evidence index

### Broad 25

- Preflight: `artifacts/providers/northstar-25-semantic-v2-schema-repair-preflight-20260810.json`
- Live: `artifacts/providers/northstar-25-semantic-v2-schema-repair-codex-cli-20260810.json`
- Detailed report: `docs/learnings/northstar-25-semantic-v2-live-assay-20260810.md`

### Complex 10

- Preflight:
  `artifacts/providers/northstar-complex-10-semantic-v2-schema-repair-preflight-20260810.json`
- Live:
  `artifacts/providers/northstar-complex-10-semantic-v2-schema-repair-codex-cli-20260810.json`
- Detailed report:
  `docs/learnings/northstar-complex-10-semantic-v2-live-assay-20260810.md`

### Complex 20

- Preflight:
  `artifacts/providers/northstar-complex-20-semantic-v2-schema-repair-preflight-20260810.json`
- Live:
  `artifacts/providers/northstar-complex-20-semantic-v2-schema-repair-codex-cli-20260810.json`
- Detailed report:
  `docs/learnings/northstar-complex-20-semantic-v2-live-assay-20260810.md`

### Design and proof authority

- `docs/plans/fyralis-v1-semantic-loop-structural-repair-plan.md`
- `docs/learnings/decisions.md`, Decisions 30-33
- `docs/learnings/learnings.md`, Learnings 44-50

## 16. Final reviewer conclusion

The repaired Semantic Loop has crossed an important threshold: a real LLM can now process dense,
ordered company Evidence through one complete semantic transaction, recover from a rejected draft,
commit only through trusted canonical authority and preserve corrected company state across a
longitudinal biography.

The remaining problem is no longer whether useful model work can reach Memory safely. It is whether
the model forms the right semantic topology with minimal source impact, and whether Fyralis measures
that topology without confusing representation choice with missing understanding. Those are
bounded, observable next problems. They should be solved in prompt policy and deterministic
evaluation before broadening the architecture or selecting a live provider.
