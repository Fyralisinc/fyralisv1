# Ask clarity: implementation and answer review — 2026-10-23

Implemented on `codex/company-harness-20261023`, alongside the existing interface work. The
requirement is to reduce the person's effort to understand and decide, while retaining material
conditions, uncertainty and source access. Shorter text alone is not the success criterion.

## What changed

- Product conversation follows the current message. The exact server-appended Goal audit
  instruction is removed from the Product model projection; the native assessment instruction,
  authorized Goal orientation, original request and evidence boundaries remain intact.
- The existing answer operation leads with the conclusion, distinguishes proposals from agreed
  or completed work, treats explanation preferences as conversational context, and acknowledges
  update-only messages without a new investigation. Earlier assistant wording is not authority;
  a follow-up should correct an earlier simplification against the records.
- Both global and inline conversations now use readable segment prose for their last two turns.
  Source serialization and coverage diagnostics cannot consume the 2,200-character context budget.
  User messages and the end of long answers survive; omissions are labelled. Displayed answers
  are never truncated by this context function.
- Source groups larger than two are expandable. Existing paragraph/list structure is rendered;
  dense prose is reflowed at sentence boundaries without removing or rewriting words. Citation
  groups, every original-source link and the underlying answer remain intact.
- Saved Goal answers can lead with an already-supported assessment brief, with the full saved
  assessment underneath. A brief is exposed only when all its references are present in the
  released answer. Missing, revoked or unsupported briefs do not create a synthetic summary.
  Coverage details no longer repeat the full answer. Historical State remains verbatim.
- Fresh qualification exposed an additional retrieval defect: naming Alpen caused general Alpen
  records to outrank correctly nominated insurance records. Nominations now precede other records
  about the same explicit subject; the subsequent subject-priority and authorization checks still
  protect newly learned named subjects. No company-name special case or entity-kind exception
  remains in the implementation.

## Requirement → affected paths → executed proof

| Requirement | Existing paths changed | Executed proof |
|---|---|---|
| Answer the current message, preserve material meaning | `providers/ask_responses.py`, `providers/message_wire.py`, Product prompt v24 | Real Alpen answers and follow-ups; rendered Product/native instruction separation |
| Retrieve the requested topic | `semantic_loop/object_states.py` candidate ordering | Same original DB: before, 0 insurance entries among 5; after, 8 among 10. Cached embeddings only, zero model calls for this comparison. Cold ERPC discovery, same-owner facets, frozen membership and private support remain tested |
| Preserve readable conversational meaning | `answerContext.ts`, `App.tsx`, `GoalConversation.tsx` | Actual mounted three-turn submissions; actual live follow-ups composed with the same compiled helper; bounded context, no serialized citation noise, preferences and concluding qualification retained |
| Keep evidence and full meaning available | `CitedAnswer.tsx`, `model.ts`, saved Goal projection, CSS | Source disclosure/opening, unchanged reflowed text, brief/full detail, native saved read, source revocation/restoration and zero-call replay |
| Complete updates/corrections safely | Existing native conversation/report path | Successful attributed save, invalid passage correction, retry/recovery, same-report replay and denial on synthetic native fixtures; no new report was published to Alpen |

The final assembled release passes 39 scoped native cases, 21 conversation/rendering cases,
TypeScript and production build. Local-session checks cover the separate, concurrently repaired
cross-port cookie issue. The initial workspace Vitest run could not start workers; the checks were
rerun using the established local dependency runtime. Later unrelated harness imports required
`wasmtime`, so qualification used a frozen release containing the exact changed paths, without
activating the in-progress harness. These are scoped proofs, not a green claim for the entire dirty
checkout.

## What the actual answers showed

The finite qualification used **24 physical model calls for 21 completed question turns**, including
failed candidates and subsequent refinements, all on Luna/xhigh with existing per-call limits.
Every delivered citation was opened through the native original-source endpoint. Released-answer
replay returned the same segments without another call. Generation took 17.5–81.7 seconds; clarity
work has not solved generation latency.

The table below spans successive prompt candidates. The two final follow-ups used the final prompt;
the entire question matrix was not rerun after its last refinement. Earlier examples are evidence
for the named improvements, not a claim that every case passed on the final prompt.

| Case | Observed result | Meaning checked |
|---|---|---|
| Insurance overview | 129 words, versus the earlier 374-word sample | Latest offer/discussions first; no accepted terms or active policy; earlier proposed cover is not silently treated as the later term sheet |
| Insurance follow-up: can we tell partners the bridge is insured? | 36 words, two sentences | Says no on these records; distinguishes ongoing discussions from active insurance |
| ERPC report-only update | 15 words, versus the earlier 272-word audit | Acknowledges the specific report, no Search or unrequested Goal audit. The test host had no company-write scope, so its separate receipt truthfully said not saved |
| Personal responsibility | 138 words, versus 220 | Does not turn Simanta's proposal into an assignment to him; preserves functional signoff and Monika's authority limits |
| Complex September comparison | 363 words with subject labels, versus 528 | Earlier planning versus draft loadouts, tentative operator roster, Chainflow objection, entry/exit deposit-liveness risk, proposed coordinating remit and unresolved readiness |
| ERPC follow-up: is stopping retries enough, and is it live? | 36 words, two sentences | Separates wasted waiting from oversized duplicate logs; does not infer live deployment from a draft ticket |

The last ERPC follow-up said:

> No—stopping retries would remove the wasted wait, but wouldn’t by itself stop the oversized duplicate error logs behind the log flood. The ticket is still a draft, and the records don’t show the fix is live.

The last insurance follow-up said:

> No—not based on the latest records: Alpen was discussing insurance, but no committed provider, agreed coverage, or active policy was confirmed. You can tell partners insurance discussions were underway, but not that the bridge is insured.

These are actual generated outputs, not proposed replacement copy. The native source for the ERPC
check explicitly distinguishes slow failure from repeated multi-KB logging; insurance sources
include the September 14 offer and September 17 discussions. The report-only result was generated
against current authorized records without company-report persistence authority; successful native
report persistence and correction were verified separately using synthetic fixtures.

## Failures retained and limits

- Two early insurance candidates failed because relevant records were displaced. The first repair
  attempted an organization-kind distinction; the real account also has an Alpen system identity,
  so that attempt did not solve it. It was replaced with the tested nomination/subject ordering
  above. Both failed answers and the zero-call before/after receipt are preserved.
- Early simplified ERPC replies collapsed slow failure and repeated logging into one causal story.
  The final follow-up corrected that distinction from the source. This does **not** establish that
  every future first paraphrase will preserve every mechanism.
- Complex comparisons still vary in completeness and wording. In different candidates, shared-cost
  accounting, precise release sequencing or ownership exclusions were abbreviated. The engineering
  completion sample omitted a conflicting host-count condition even while correctly withholding
  completion/savings verification. These are semantic limits, not passing completeness gates.
- Explicit sentence/bullet instructions alone were not reliable; long paragraphs still occurred.
  The display now reflows dense text without pretending to summarize it. Some simple replies still
  retained unnecessary insurance vocabulary. No universal comprehension or production-quality claim
  is made, and no human-user study was performed.
- Existing saved prose without a supported brief remains intact. A display formatter cannot repair
  an old factual account. A request for clarification uses the existing grounded answer path.

The implementation improves immediate usefulness and fixes demonstrated retrieval/context defects.
The finite live evidence supports those named improvements and successful final follow-ups; it does
not qualify all questions, eliminate latency, or establish broad semantic reliability.

## Lifecycle, preservation and receipts

Added: one small conversation-context helper, two scoped frontend test files and this plan/report.
Modified: existing prompt/projection, candidate ranking, saved-read presentation and two conversation
consumers. Superseded: implicit conversational Goal audits, metadata-heavy context slicing, inline
citation walls and duplicate full-answer coverage text. Retired: the failed organization-kind ranking
attempt and temporary browser diagnostic instrumentation. Preserved: full answers/State, originals,
source authority, native correction, models, schemas, migrations, historical ledgers and pauses.
No second model stage, new knowledge store, feature flag, worker, migration or compatibility reader.

Proof root:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-ask-clarity-20261023-01`.
Key receipts are `answers/`, `live-ledger/`, `relevance-before.json`, `relevance-final.json`,
`delivery-native.xml`, `delivery-ui.json`, `delivery-session.xml` and `delivery-manifest.json`.
Historical answer/model receipts and failed attempts remain available. No full company DB copy was
created. Native test databases use the repository's exact-OID/no-client cleanup and absence checks.
The existing Alpen evidence, Goals and State are fingerprinted before and after. Original Ask and
embedding ledgers are reused at delivery without reset or allowance increase; the separate 24-call
qualification ledger is exhausted and closed to further spending.

Current/journey, decisions and reusable lessons are updated. No TODO is changed: remaining quality
limits are documented here, not represented as a user-agreed deferral.

## Delivered local build

The matched build is live at `http://127.0.0.1:5176/` on the same branch. It incorporates the other
chat's final continuous-conversation, local-session and Company Updates scope fixes. Its full
source manifest is `delivery-manifest.json`, digest `6a84ecfff347d193b0a81771c000c60d3adab861d4fc701687f65c28a8ea465f`.
The exact release passes 39 scoped native checks, 21 conversation/rendering checks, 12 local-session
checks, TypeScript and production build. This does not claim qualification of unrelated harness work.

Handoff preserved exact fingerprints of 26,352 evidence records, 1,529 Goal entries, 1,778 Goal
versions and 7,922 State versions. The original Ask ledger remains at 20 of 24 calls, its embedding
ledger is unchanged, and the inherited pending request remains pending. The new 24-call verification
ledger is exhausted and preserved; its separate port 5182 host is stopped. No database copy remains
from this task. The existing company-write authority and per-call limits were preserved at delivery.

`delivery-before.json`, `delivery-host.json` and `delivery-native-flow.json` record the handoff and
zero-call saved summary/full answer/source verification. Browser proof opens the cited STR-4366
original, expands all four saved segments, and returns to the summary with a follow-up composer.
That saved browser check is replay, distinct from the fresh model-answer evidence above.
