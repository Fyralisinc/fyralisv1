# Prevent avoidable identity and assimilation repairs

Status: authorized 2026-09-14; implemented on `codex/repair-prevention`; bounded live qualification is partial. See `artifacts/repair-prevention-20260915/report.md`.
Baseline: `codex/compact-shared-identity` in `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity`.
Evidence: [repair audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/artifacts/repair-frequency-audit-20260915/report.md).

## Objective and success criteria

Make the first valid interpretation survive from identity through State publication. Remove
machine-contract failures that masquerade as semantic mistakes. Legitimate uncertainty and unsupported
attributions must remain visible. Reducing repair counts by silently dropping identity decisions,
weakening answers or admitting unsupported claims is failure.

The audited baseline contains 46 invocations across 17 development runs: seven explicit semantic
repairs, nine observed identity-tool rejections and seven timeouts. The seven repairs consumed
243,066 uncached input tokens. This is a historical development cohort, not a production error rate.

Success on the captured cases requires:

- Rejected identity work cannot disappear through null/empty finalization or restart.
- An existing candidate shown in one batch source can be considered for another without a redundant
  model lookup; source-specific match evidence and access remain mandatory.
- An unanchored proposed match is reported as unanchored, not silently presented as applied.
- Quotation-position ambiguity is distinguishable from identity ambiguity.
- Source-backed uncertainty remains uncertainty; candidate alternatives do not become factual edges.
- Grammar alone creates neither an Object identity nor an identity-publication failure.
- Remaining repairs receive the invalid operation's material, not the full company packet.
- Every failed submission is counted, and repaired output is checked for semantic loss.

Do not add an identity verifier model, global first-name matching, another normal-path LLM call,
blanket mention/State review obligations, higher repair limits or a new memory architecture.

## 0. Freeze the baseline and executable failure cases

Create proposed branch `codex/repair-prevention` from the actual current working state. Preserve
inherited dirty changes with a recoverable source snapshot and scoped diff; a HEAD hash alone does
not identify this implementation. Do not reset/stash away unrelated work or merge an older checkout.
Verify latest local-main policy, the intentionally newer authorized shared policy, runtime hashes
and actual rendered requests. Record any deviation explicitly.

Promote minimal captured fixtures into tests, preserving the original artifacts:

| Case | Failure to reproduce before the change | Required result after the change |
|---|---|---|
| Sofia S108 | Tool rejection, then null finalization, then unbound canonical person | Explicit identity correction or explicit uncertainty; no silent no-op |
| Experiment 12 across S1/S3 | Valid ID visible in S3 rejected as unavailable in S1 | Trusted source preparation recognizes the already-issued candidate |
| July allocation / Evan | Two occurrences in locator quote remove the proposed match | Precise span feedback; corrected anchor retains Evan's assignments |
| Morgan | Known alternatives expanded into two apparently resolved people | Preserve source-local ambiguity and its alternatives without factual participant edges |
| Alex / his | Period vs semicolon changes identity rejection | Punctuation does not change identity authority |
| Standup excerpts / they | Pronoun for excerpts treated as an unresolved Object | Source meaning retained; no new Object or actor identity inferred |
| Farah approval | Person/approval attribution not established by cited basis | Correct citation/identity support if actually available, otherwise remove unsupported attribution |
| Sara / Done | Correct existing entry found but previously left stale | Same entry revised; research/customer exclusions retained |

Tests must enter through actual shared tool/terminal parsing, context refresh, admission and
persistence as appropriate. Keep helper tests, but do not claim they prove the entire transition.
Build positive, negative and interruption cases before runtime edits.

## 1. One owner for unfinished identity work

Primary files: `src/fyralis/app/shared_identity_batch.py`, `src/fyralis/app/shared_identity.py`,
`src/fyralis/providers/codex_cli.py`, `src/fyralis/providers/identity_batch.py`.

### 1A. Prove the smallest session-local correction

Move authoritative unfinished-source tracking into the shared batch session. MCP and terminal
submissions already reach `session.apply`; both must get the same disposition there. The provider
retains only presentation and its existing bounded terminal-call budget, not a second independent
list of unresolved identity work.

When application rejects a source, retain the rejected material proposals and the supplied-but-not-yet
accepted material proposals behind it. Accepted prefix effects remain immutable. Return the exact
source, proposal position where available, issue code, and legal next actions. Null finalization or
an omitted source must not clear these obligations.

Keep implicit no-ops for sources that have never had pending material decisions. For a pending source,
permit either corrected decisions, source-faithful unresolved decisions, or an explicit withdrawal.
Use a single nullable `withdrawal_reason` on the existing source-decision envelope for empty withdrawal;
require it only when withdrawing pending material. Record withdrawal distinctly from a resolved match.
Do not introduce an obligation to explain every ordinary no-op or every noun. Withdrawal grants no
binding and cannot authorize a canonical-person assertion in State.

Run one provider-free gateway test sequence:

```text
S1 accepted → S2 rejected → null finalization refused
→ S2 explicitly corrected → State admitted → replay writes nothing
```

Also cover tool and terminal routes, explicit withdrawal, untouched irrelevant sources, repeated
rejection and preservation of accepted source-local creation references. This is gate G1. Do not add
recovery persistence before G1 demonstrates the behavior.

### 1B. Preserve that behavior across process restart

After G1, add one forward-only migration with `recovery_json jsonb NOT NULL DEFAULT '{}'` on
`workflow_assimilation.shared_identity_sessions`. This small private workflow payload contains pending
source obligations, disposition reasons and actually-issued candidate IDs needed for continuation.
It is not a new entity-resolution ledger or a copy of State/Evidence.

Persist a rejection before acknowledging it to the caller. On resume, use authoritative identity
receipts to reconstruct the accepted prefix, reconcile pending obligations against those exact
receipts, and restore the remaining work. Accepted identity/source receipts remain the authority;
the recovery payload cannot invent a commit or override an accepted interpretation.

Test interruption immediately after rejection is recorded, after an accepted identity commit but
before recovery metadata is updated, and after State commit before acknowledgement. The last case
must replay without another provider call or duplicate write. An uncertain commit must be inspected,
not blindly repeated. Reconstruct historical accepted unanchored results as partial diagnostics;
do not rewrite those old identity receipts.

The empty default applies to historical sessions; do not infer that missing historical diagnostic
data proves a clean identity pass. Existing terminal semantic-attempt recovery issues remain a
separate, explicitly named boundary rather than being silently claimed fixed by this change.

## 2. Candidate availability across sources, with source-specific matching

Primary files: `shared_identity_batch.py`, `shared_identity.py`,
`src/fyralis/objects/identity_service.py`, `src/fyralis/providers/identity_wire.py`.

Track only identity candidates actually delivered through initial source cards, lookup, accepted
creations and identity-enabled Search. Reuse saved preparation/lookup/Search receipts and the compact
issued-ID field from phase 1B for restart. Do not enumerate or hydrate the full registry.

Before validating a match, if its target is already in this conversation's issued set but absent
from this source's preparation, extend that preparation with the exact Object ID in trusted code.
Recheck tenant/access, frozen registry generation and candidate visibility. Reuse existing prepared
context authorization; add the smallest exact-ID preparation method only if name lookup cannot
preserve this identity exactly. This is an internal database operation, not another model lookup.

The extension grants candidate availability only. It does not add an Evidence binding, certify a
match, grant write access, or mark novelty checks complete. The existing source quote/support and
identity validator still decide whether the proposed match is admissible.

Reject IDs never delivered, inaccessible candidates, incompatible registry generations, and stale
or unaccepted local creation references. Preserve namesake ambiguity. Include the S1/S3 regression,
another-source candidate introduced by Search, and a same-display-name negative control. Verify no
extra provider call, no full-registry work and no duplicate candidate delivery. Gate G2.

## 3. Resolve anchor failures before closing identity interpretation

Primary files: `src/fyralis/objects/discovery.py`, `shared_identity.py`, `shared_identity_batch.py`.

The current single-source adapter already returns `unanchored_mentions`; the batch aggregator drops
that detail. Preserve those outcomes through the batch response. Do not build another parallel result
format when the existing fields can be reused.

For fresh shared submissions, inspect `anchor_identity_output` before calling `apply_prepared`.
If a proposed material binding lacks a unique anchor, leave the current source uncommitted and
return its precise anchoring problem, matching source spans and source-faithful shorter quote choices.
Already accepted earlier sources are preserved. A retry changes the rejected source; it does not
regenerate the batch or modify committed siblings.

Require a unique quote, a properly supported unresolved decision, or explicit withdrawal. Never pick
the first match automatically and never bind every occurrence just because the text matches. Use
the host-computed positions; the model selects source text rather than doing character arithmetic.

Keep deliberate semantic ambiguity distinct from an inability to locate a span. A source saying
“Morgan” can remain unresolved; a quote containing Evan twice should request a better locator.
Return source-level applied bindings and unresolved/withdrawn dispositions so the subsequent State
writer sees what actually happened. Fresh acceptance means submitted bindings were applied as
reported, not merely that the command finished.

For old partially accepted receipts, return their recorded unanchored status on replay. Do not mutate
old acceptance or add speculative historical bindings. Test repeated names, two different namesakes,
Unicode, whitespace, unsupported quotations, two proposals in one source, and repeated delivery.
The Evan test must retain both responsibilities after a valid match; completion with “unidentified
Evan” does not satisfy that semantic target. Gate G3.

## 4. Align identity meaning with State language

Primary files: `src/fyralis/objects/resolution.py`, `src/fyralis/semantic_loop/admission.py`,
`src/fyralis/semantic_loop/prompts.py`, `identity_wire.py` and reconciliation rendering.

### 4A. Preserve ambiguity in its existing structured representation

Use `ContextReference` as the authoritative description of a source occurrence: source span,
resolution kind and candidate handles. Keep the resolved binding list separate from alternatives.
Carry those fields consistently through initial material, identity results, Search and repair.

For uncertain State prose, prefer the original source label, e.g. “Morgan, whose identity remains
unresolved.” Keep Morgan Bell and Alex Morgan in the existing structured source reference, available
for explanation and subsequent resolution; do not turn them into asserted participants. Use the
same rule for supported uncertainty on a project/person-owned State entry, not only company fallback.
The uncertainty must come from that operation's authorized cited basis.

Do not add a regex exemption for “either/or,” or allow every candidate name appearing near an
uncertainty phrase. Do not treat a record's possible participants as an authorization list for
assertions. No new persisted State format or generic prose parser is planned. This first change
fixes the representation used to express ambiguity; it does not promise acceptance of arbitrary
legacy prose that enumerates candidates as full names.

Prove source-local uncertainty is retained, neither alternative gains a binding/relationship, explicit
unsupported resolved claims still fail, and later supported clarification can resolve the occurrence.
Measure first-pass live rendering; another model omission is a failure, not evidence that a prompt
paragraph alone fixed this category. Gate G4A.

### 4B. Stop using grammatical pronouns as automatic Object identities

Separate exact registered-name matching from grammatical-reference diagnostics. For observed State
admission, an ordinary pronoun alone must not create an unresolved Object or a publication-blocking
identity error. This covers both “Alex Chen … his work” across sentence boundaries and “standup
excerpts … they omit routine turns,” where the antecedent need not be an Object at all.

Continue grounding and authorizing explicit registered names. Do not automatically resolve a pronoun,
add an identity edge, substitute the nearest person, or grant author/group identity. Preserve actual
source-local ambiguity through typed references. Self-contained meaning remains a semantic output
requirement and evaluation criterion; punctuation is not a proof of that requirement.

This is an explicit observed-State policy change. Inventory all consumers of the common grounding
helper before implementation so other contracts are not relaxed accidentally. Prefer separating
name matches from reference diagnostics over adding a broad configurable grammar framework.
Keep the treatment of explicit unauthorized names and genuine ambiguous name matches intact.

Tests: period/semicolon/newline variants; excerpt/document pronouns; multiple named people; pronoun-only
unsupported attribution; cross-source ambiguity; authorized author narration. Assert no fabricated
identity edges. Evaluate ambiguous actor prose as semantic quality rather than claim the deterministic
validator now understands general coreference. If meaningful attribution becomes less clear in the
live control, this gate has not passed. Gate G4B.

## 5. Make necessary repairs small and actionable

Primary files: `src/fyralis/semantic_loop/runtime.py`, `prompts.py`,
`src/fyralis/providers/codex_cli.py`; retain the existing constrained-repair and sibling machinery.

Keep source/identity corrections within the current shared conversation when they arise there.
For later admission repair, extend the existing projection rather than redesigning all semantic
publication around a new tool or another conversation architecture.

The repair packet should contain the rejected operation and these operation-specific dependencies:

- State revision: exact predecessor entry/version, retained support needed for preserved meaning,
  current citations, relevant identities/authors and required review within the frozen scope.
- State addition: proposed question, relevant existing owner questions needed to avoid duplicates,
  cited sources and exact identity/reference status.
- Investigation: rejected question/materiality/resolution need, cited seeds, relevant focus identities,
  and the existing inquiry only if it is actually being changed.

An unrelated activated investigation must not force a State repair to receive the complete company
packet. An investigation-only repair must not receive unrelated State owners. Include material
already issued that could legitimately resolve the specific diagnostic; filtering must not force
the model to drop a name just because its available supporting evidence was hidden.

Use short repair-specific instructions plus shared invariant text, rather than the entire ordinary
assimilation instructions. Preserve the canonical original request, accepted sibling calls and full
authority in the host. Validate repaired output against that authority before recombination. Keep
snapshot/access limits, exact citations, required review and replay behavior unchanged. Do not expand
Search or repair budgets, and do not truncate source text to meet an arbitrary packet cap.

Feedback should distinguish: missing source binding, unanchored mention, known semantic ambiguity,
unissued candidate, unsupported attribution, and invalid quotation. Return the relevant source and
legal correction actions; avoid a generic “person not authorized” message when the narrower cause is
known. Scope any new diagnostic metadata to the existing repair/error envelope.

Gate G5: replay all seven captured repairs with the projected material. Check meaning and frozen
siblings, not only schema validity. Target at least 50% lower serialized prompt size for the two
large Sofia/Farah repair fixtures, with all required dependencies retained. This is an offline size
target; report actual provider token savings separately if a live repair occurs. No manufactured
invalid claim solely to spend a paid repair call.

## 6. Count every failure and qualify the complete boundary

Use existing progress/tool and workflow receipts. Normalize SDK/transport failure, structured tool
rejection, terminal parsing rejection, semantic repair, timeout and operator/code-change rerun as
separate events. A completed tool call with `structured_content.status == "rejected"` is still a
rejected submission. Add the missing source/call correlation; avoid recording private reasoning or
duplicating entire Evidence packets in diagnostics.

Report first-submission acceptance separately for identity and State, and distinguish an accepted
uncertain/no-op disposition from a dropped proposed match. Track repairs that preserve meaning,
correct a false claim, weaken attribution, or omit material. Report input/cached/uncached/output,
elapsed time and unknown timeout usage. Preserve original raw receipts; write versioned adjudications.

Run focused suites for anchoring/preparation, both shared provider routes, actual MCP schema/transport,
State admission, repair projection and database replay. Add regression coverage for the previously
fixed late-issued State, optional KEEP and cross-owner write paths. Validate current schemas against
raw captured/model-shaped payloads, not only serialized Python objects. Run targeted lint/type checks,
migration checks and public API snapshot validation once the final code is stable. Known missing
historical test artifacts remain explicit limitations, not fabricated green results.

### Small live gate after provider-free gates pass

Use three frozen microbatches in isolated databases:

1. July allocation, including Evan's repeated occurrence and independent responsibilities.
2. T008/S108, including Sofia's reviewer request and existing attribution context.
3. S020/S021/J008/S123, covering cross-source Experiment 12 identity, Sara's existing Done question,
   Loom's research/customer exclusions and the open customer-wording question.

Use real identity tools and Search where required. Do not inject expected answers or pre-bind the
target identities. Reconstruct the pre-batch State and source/identity checkpoint, not just a database
that already contains the desired result. Keep evaluator gold separate from model input.

Initial total budget: three normal invocations, at most five physical invocations including all
repairs and at most one timeout retry. A terminal fallback repair uses this same budget. Do not
expand to 48 or 238 records. Historical failed receipts provide regression comparison, not a causal
latency A/B benchmark; a fresh paired cost experiment is a separately scoped follow-up if needed.

Pass requires no recurrence of the known mechanical rejection/no-op failures, retained intended
identity and scope, no unsupported resolutions, and call-free replay. A valid unresolved answer is
acceptable only where evidence is genuinely insufficient; turning a fixable anchor failure into an
unknown person does not pass. Unexpected failure must be diagnosed from saved artifacts before any
additional blind live rerun. Do not claim general production repair rates from these three cases.

## Lifecycle and consumer inventory

| Area | Add/modify | Remove/supersede | Preserve |
|---|---|---|---|
| Runtime | Coordinator-owned pending work; exact-ID candidate preparation; anchor outcome delivery; local repair projection | Terminal-only authority for unfinished work; automatic no-op clearing of rejected material; dropped batch anchoring details | Accepted prefix, source order, normal identity and State admission |
| Contracts | Source withdrawal reason; compact per-source outcomes; bounded recovery JSON; precise error metadata | Inconsistent tool/final disposition semantics | Historical source/output receipts and ordinary no-op defaults |
| Database | One forward-only workflow recovery column after G1 | No historical schema deletion | All old migrations, identity/State/Evidence data |
| Semantic policy | Source-local ambiguity; grammar distinct from identity assertions | State punctuation/pronoun-based identity rejection | Canonical name/source authorization, evidence scope, quotation validity |
| Configuration | None planned; use existing budgets and model selectors | No higher retries or new feature flags | Current timeout, Learning cadence, embedding configuration |
| Tests/proof | Captured transition fixtures, interruption cases, three small live receipts | Tests asserting obsolete accidental behavior | Historical failing outputs and negative controls |
| Documentation | This plan, journey closeout, resolved decisions and meaningful learnings/TODO updates | Superseded present-tense claims, via dated notes | Historical reports and decisions |

Before closeout, search producers/consumers of `IdentitySourceDecisions`, `IdentityBatchDecisions`,
`SharedIdentitySource.apply`, `unanchored_mentions`, shared session load/save, the grounding helpers,
repair projection and all changed diagnostics. Cover single-source shared identity, batched identity,
joint finalization, native Search, ordinary State/Investigation admission, provider schemas, workflow
classification, evaluation scripts and public snapshots. Learning's existing submission contract is
not redesigned; shared helper changes must retain its established behavior.

No temporary runtime flag or dual writer is planned. The shared workflow/provider layer owns the
recovery payload and compatibility decoding. Cleanup gate: all current callers use the single
disposition/issuance path, exact transition and replay tests pass, and obsolete active helper branches
are removed. Historical receipt readers may keep default decoding; they are not alternate writers.

Explicitly outside this implementation: full-demo continuation, general natural-language coreference,
complete semantic entailment validation, terminal semantic-attempt generation recovery beyond the
named new cases, full Learning redesign and production error-rate qualification. Record any newly
agreed deferral when implementation is authorized; do not silently mark these broader gates complete.

## Delivery sequence

Use reviewable commits in dependency order: failure fixtures; common identity disposition core;
durable recovery; conversation-issued candidates; anchor handoff; ambiguity/grammar policy;
repair projection; diagnostics and final qualification. Each phase should carry its relevant tests
and lifecycle record. Do not merge or push merely because local tests pass; keep repository operations
within the user's subsequent instruction. Update journey, decisions/learnings where meaningful, and
TODO only for actually resumed/completed or explicitly postponed work.


## 2026-09-14 implementation refinements from the bounded gate

The Sofia live trace demonstrated a nonempty subset could discard earlier proposed mentions.
The same nullable withdrawal_reason now records partial as well as whole-source withdrawal. A
retry accounts only for previously declared occurrence labels/counts, not every source noun.
Corrected quotes retaining the label need no withdrawal; dropped/changed labels do. No new field,
verifier model or blanket State review was added. Exact unissued-target diagnostics identify the
proposal and repeat issued matching-label cards without assigning identity.

The Sara trace demonstrated initial identity-context Evidence was missing from support issuance.
Track those exact delivered IDs in the same recovery JSON alongside issued Object IDs. The exact
saved identity/State output now publishes and replays offline, preserving all101 prior State versions.
Five physical live calls were spent, including one interrupted invalid clone; no fresh paid check
of these last fixes was run. Qualification remains partial, not a silent deferral or green claim.


## 2026-09-14 follow-up: existing-entry routing inside source reviews

Fresh confirmation showed that existing entries were delivered but skipped: the mandatory review
could only nominate a new question or choose Evidence-only. Implemented a direct existing belief ID
and predecessor-retention flag in the same private candidate. New/changed answers now have one
source-review route; shared response.objects retains only unchanged support/review and removals.
No all-entry KEEP requirement, new model stage, migration or automatic semantic matching. The base
output-shape text is replaced in shared prompts. Provider-free same-ID transition gates pass; fresh
live behavior remains unqualified. See artifacts/source-review-reconciliation-fix-20260915/report.md.


## 2026-09-14 follow-up: compare existing answers before proposing State

The prior optional existing target remained unused in fresh tests. Source rows now explicitly list
changed existing answers or explain why none change, before candidate generation. Only declared
updates require corresponding cited proposals, not every visible entry. Harmless State reason
strings are accepted and omitted from compiled State; conditional private schemas reflect local
validation.158 provider-free tests pass; fresh semantic behavior remains unqualified. No extra model
call, migration, automatic target inference or blanket KEEP policy. See
artifacts/source-comparison-repair-20260915/report.md.


## 2026-09-15 closeout — one executable representation of State changes

The source-comparison live failure was caused by duplicate target-list equality, not missing
proposals. Replaced existing_answer_updates/existing_answers_unchanged_reason with required prose
existing_answer_comparison before candidates. Removed the duplicate list, its schema branches and
fatal normalization check; candidates remain the only executable work. No legacy runtime contract,
extra repair stage, migration or configuration. Source/identity/target/admission safeguards remain.
137 scoped provider-free tests pass; broad architecture check has10 unchanged prior violations.
Historical receipts remain preserved. Live quality and fresh48 continuation remain unproven under
the simplified wire. Inventory, test receipts and report: artifacts/source-comparison-single-authority-20260915/.


## 2026-09-15 — Close the terminal context-readiness bypass

The first48 postmortem demonstrated finalization before identity-driven State exposure. Shared
prompt sequencing now requires reading existing State even before deciding no change or writing a
new owner. A terminal delta containing existing answers blocks publication and uses the existing
bounded correction with exact diagnostics and the same compact State fields, preserving accepted
identity. Safe joint creation and the normal one-conversation path remain. Empty-delta text explains
retention; no duplicate State body, mandatory KEEP list, public contract, migration or new retry
budget was added. Old write-conditioned readiness permission is retired.

Provider-free qualification:148 distinct checks, including a regression that fails on the old
method, true no-change/tool-first controls, existing new-Object/replay checks and exact captured
Evan/Sara object-delta transport/merge sequences. Cross-owner comparison policy is preserved;
no speculative semantic oracle or replacement retrieval subsystem was added. Live model exposure
and semantic selection still require the existing bounded live gate. Lifecycle and receipts:
artifacts/state-context-readiness-20260915/.
