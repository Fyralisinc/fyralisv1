# Coherent company loop — implementation and qualification, 2026-09-06

The coherent-loop repairs are implemented in the isolated `codex/changing-company-story` worktree.
The full live semantic gate has **not passed**. A newly authorized requalification is recorded below; it passed the Learning handoff but failed Q2 context completeness. The following original closeout describes the earlier authorization. The single development run stopped after forty
records/twelve physical calls. Its failures were diagnosed and repaired with provider-free tests;
no second live or transfer run was made. Object registry and original main remain unchanged.

## What changed

1. **Connected existing-entry authority.** Revision, closure and support can use current Evidence
   through the exact predecessor relationship in either direct or affected scope. New ADD still
   needs direct grounding. Unrelated triggers cannot borrow authority from old owner Evidence.
2. **Complete bounded context.** Assimilation selects up to 64 relevant entries within the existing
   12,000-character text budget and uses inquiry questions/needs in routing. Scientific Learning
   bounds Object cases first, then selects latest dimensions before history: twelve cases, sixteen
   candidate lineages per case, eight exposed versions. Truncation is explicit; frozen reads enforce
   the Evidence sequence cutoff as well as timestamps and Object versions.
3. **Search updates the real case map.** Independent needs execute separately; new versions merge
   into known cases, with immutable-byte, case-identity and access-scope checks. Final admission
   uses the merged map, not a stale pre-Search map plus an informational transcript.
4. **Scientific follow-through.** Discovery receives the original question, population, resolution
   need and notes of relevant Learning-origin inquiries. A fresh seed revisits new State. It can
   follow through after Assimilation has resolved the local question, preserving that settlement.
   Completed linked attempts suppress repeated resolved-inquiry follow-through. An already settled
   question cannot be silently reopened as the same scientific inquiry.
5. **Recoverable write and settlement.** The admitted transition is journaled before writing State.
   Recovery reuses those exact bytes and completes the inquiry receipt without another model call,
   duplicate belief or duplicate settlement. Completed discovery responses also resume without a
   second discovery call.
6. **Whole-answer guidance.** Assimilation instructions address stale time/absence clauses and
   preservation of prior acceptance when a forecast is merely restated. These are semantic repairs
   to be qualified; they are not a deterministic guarantee that every combined picture is correct.
7. **Exact case choices.** The compact provider schema now enumerates issued case IDs, while trusted
   validation still rejects every unissued reference. This narrowly replaces the prior static-ID
   experiment after an observed copy error; there is no fuzzy repair or broader authorization.

Scientific v13/prompt v15 and Assimilation prompt v51 are the current development contracts.
Migration 026 admits v12 and adds the seed transition/digest journal. Migration 027 admits v13,
without changing columns. Earlier migrations, receipts and failed seeds are preserved.

## What the live run proved and failed

Frozen run: `artifacts/evaluation/changing-company-story-v2/live-20260906T043955Z`.
Code: `4f438a0f08f2c845064ac6fbb52365daa946f48c`.
Runtime digest: `b017e0846a38cd8423be0abe1af3d57800ab46a509a66970c90995aac44807af`.
Corpus digest: `611bc729e2735142d37a8e8e1e594db81c7fdd9effd0a8c7c935fc8c49b5dd7c`.
Model: gpt-5.6-sol, medium; 180-second call timeout; zero transport retries; 128-call ceiling.

- Twelve physical calls; eleven valid model responses. No unused budget was spent after failure.
- Two complete native width-20 batches, forty ingested records, twenty observed State versions,
  zero synthesized versions. One inquiry resolved locally; one remained open.
- The initial pending comparison correctly remained unresolved. By hypothesis call 11, all six
  January Project cases contained both ownership and completed duration facts. The complete-case
  repair therefore has partial live evidence, not just a scripted fixture.
- Assimilation correctly resolved the six-project ownership comparison as a local answer. But
  open-only discovery then omitted the original question and proposed new future-duration cluster
  and project-persistence hypotheses. This is the demonstrated cross-loop handoff defect.
- Physical call 12 omitted three characters from an opaque case ID in a falsification reference.
  The issued ID was `case:obj_812a97a27702760ec1370cc487668355`; the returned ID was
  `case:obj_812a97a27760ec1370cc487668355`. Trusted validation rejected it before any effect. The
  provider schema previously allowed arbitrary nonempty strings, so it did not constrain that copy.
- One source-person grounding repair occurred in Assimilation: a name drawn from Jira author
  metadata was not an authorized identity basis. The repaired response omitted the name. That
  guard remains strict.

The failed seed and queued sibling remain in retained database
`fyralis_changing_story_a722eec30432`. Its verified dump is 345,695 bytes, SHA-256
`bef0d73586a35334694f1635d3005f00ecd4d920967117ab4192a4cdc232619d`.
Read `receipt.json`, `physical-012/learning-hypothesis-response.json`, the corresponding schema,
`post-stop-readonly-diagnosis-v1.json`, and `semantic-adjudication-v2.json`. The v2 adjudication
corrects a text-based case-labeling error in v1 by checking actual owner identities; both are kept.
`artifact-manifest-v2.json` hashes every preceding file and excludes itself.

The run did **not** reach customer acceptance preservation, cross-Object public target updates,
source correction/delayed messages, February qualifier changes, learned-belief revision, complete
question/Search checks or final replay. None of those live semantic gates is claimed passed.

## Verification and evidence boundaries

- 283 focused tests cover admission, provider constraints, State selection, Scientific Learning,
  inquiry storage, migrations, normal runtime and recovery. Scoped Ruff, strict mypy over five
  affected core/provider files, public contract snapshot and diff checks pass.
- The six-case test explicitly asserts six Projects and eighteen current observed Project lineages. It exercises
  both open and locally resolved inquiries, original-seed replay, exactly-once follow-through,
  private exclusion, and interrupted discovery/write/settlement. An early fixture requested six
  but silently returned three; the fixture was corrected and the earlier logs remain preserved.
- The exact-4f438a0f provider-free native rehearsal passed all 161 records, eight width-20 batches
  plus the source revision, thirteen questions, real Search follow-ups and call-free replay in
  44 scripted calls. Receipt:
  `artifacts/evaluation/changing-company-story-v2/provider-free-20260906T043917Z/receipt.json`.
  The dump was SHA/catalog-verified and its disposable database removed; `cleanup-v1.json` records it.
- The post-stop exact-`d18eb6148e40c8be0193787d9dc46d3f46e97f45` native rehearsal also passed all
  161 records, all thirteen questions, Search follow-ups and call-free replay in 44 scripted calls.
  Receipt: `artifacts/evaluation/changing-company-story-v2/provider-free-20260906T050618Z/receipt.json`.
  Runtime digest: `dcaea4c17c345092e9cfd7d228238ca8af59a893f0dc960c3465f8697b3eb0d6`.
  Its 509,842-byte dump has SHA-256
  `11aa2810ac50ac79b1b3f27687129fc6e7b35b5278b8730367b31fbbd8eb3965`; it was SHA/catalog-verified
  before removing its inactive disposable database. `cleanup-v1.json` preserves that accounting.
  No live call followed the earlier stop. A scripted rehearsal proves composed plumbing, not that
  a live model maintains the complete company story. Later documentation-only closeout does not
  change these qualified runtime bytes.
- Architecture checking still reports the same two pre-existing cross-component private imports:
  `semantic_loop/state_entry_routing.py` to `retrieval.fusion`, and
  `evaluation/scientific_learning_world_model.py` to `semantic_loop.learning`. They were not expanded
  or relabeled as a passing global architecture check.

## Lifecycle and remaining gate

Removed/replaced: inconsistent direct-only existing-entry admission, the ignore-known-case Search
branch, population-wide twelve-lineage truncation, open-only scientific follow-through, recomputation
of an already admitted partial write, and unconstrained case-ID choices in active provider schemas.
The single story runner now uses immutable v2 data; v1 data and historical builder commit remain.

Preserved: registry/onboarding, raw Evidence, access and freshness checks, State lineage, original
main, old contract versions/migrations, v1 and failed v2 artifacts, normal width-20 scheduling, and
the existing synchronous Learning composition. No new background worker, episode entity, feature
flag, generic semantic judge, production promotion or external company action was introduced.

Records updated: journey, decisions 277/278, reusable lessons, explicit TODO, lifecycle plan, public
contract snapshot and this report. Temporary test databases are fixture-cleaned; retained live
failure databases remain evidence. The native rehearsal database has a separate verified cleanup.

The remaining product gate is a newly bounded live run of the complete story on corrected bytes,
followed by transfer only if every semantic checkpoint passes. This authorization's development
live attempt has ended; no automatic retry, failed-database replay, transfer or scale run follows.


## Fresh authorization and live requalification — 2026-09-06 05:14 UTC

The user explicitly requested “go for the run,” authorizing one fresh development run after the
previous closeout. No runtime, schema, prompt, test, registry or selector changes were made.
The exact-24b0e766 provider-free rehearsal passed all 161 records, eight width-20 batches,
thirteen questions, actual Search and call-free replay. Its receipt is
`artifacts/evaluation/changing-company-story-v2/provider-free-20260906T051416Z/receipt.json`.
Its inactive disposable database was removed after dump hash and pg_restore catalog verification;
`cleanup-v1.json` records cleanup without rewriting the receipt.

Live run: `artifacts/evaluation/changing-company-story-v2/live-20260906T051441Z`.
Runtime digest remained `dcaea4c17c345092e9cfd7d228238ca8af59a893f0dc960c3465f8697b3eb0d6`.
Same native v2 corpus, sol medium, 180 seconds, zero transport retries, 128-call ceiling.

**Learning handoff passed this checkpoint.** Discovery call 9 resumed the original six-Project
ownership comparison; hypothesis call 10 persisted a narrow January association with explicit
causal/generalization limits. State contains one synthesized version; the original inquiry is
resolved. All issued case references were valid in the completed Learning responses.

**Q2 failed.** The five-day CCCCCC duration is persisted in checkpoint 2 as
`olstev_63ce9da46a17bb2ee933260d1756a6e4`. Requests 11 and 12 include its ownership and approval
status but omit that duration. Search call 11 requests only AAAAAA and BBBBBB. Answer 12 therefore
reports CCCCCC's duration unavailable and cannot give the complete requested comparison. This is
an evidenced question-context/Search coverage failure; it does not show Learning missing the case.
The exact selection/ranking cause needs further investigation before changing code.

The frozen rubric stops on a decisive semantic failure. Operational stopping was imperfect:
terminating the in-flight call 13 produced an operator-induced protocol error, but the harness
continued Q3 calls 14/15 and started call 16. Interrupting the runner then stopped execution with
exit 130; its finally block saved the database dump/export. KeyboardInterrupt bypassed normal
receipt creation. `operator-stop-receipt-v1.json` explicitly records this intervention instead of
misrepresenting it as a spontaneous runtime failure. No further run was attempted.

Accounting: sixteen physical calls started, fourteen valid completed responses, two complete
width-20 assimilation batches, 38 observed State versions and one synthesized version. Runner
progress recorded sixty ingested records/next ordinal 61, but the third assimilation batch remained
running. Ingestion progress is not semantic completion. Later correction/dependency changes,
February learning revision, complete replay and transfer remain unqualified.

Database `fyralis_changing_story_a4ff12aace47` remains preserved. Its catalog-verified dump SHA-256:
`6b2d9c3c8677c10f0bebc463326294c6be05a7441466472324676023ed7fe7b6`.
Separate semantic adjudication, post-stop database snapshot, runner output and a self-excluding
artifact manifest preserve the evidence. All previous failed receipts/databases remain untouched.

Records changed: journey current position and dated entry; plan and TODO qualification status;
this report; reusable lesson about stop semantics. No design decision was made, so decisions.md
requires no new entry. No implementation was added, retired or deleted during this qualification.
