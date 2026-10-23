# Conversation admission repair — 2026-09-21

## Cause and smallest repair

The v106 failed canary used Jira Issue 47308 (`h_fd07b43af01c9e432eb7a1dc`) as a new State
owner. Search had issued this Object in the reference catalog, but not in the turn's State targets.
The first submission stopped earlier on an unsupported optional Goal link. After that link was
removed, parsing rejected the State owner as an "unissued opaque handle". It was not fabricated:
reference authority and State write authority differed, and the diagnostic hid that distinction.

The parser now identifies a known catalog-only owner and explains the write boundary. It does
not expand authority, infer a replacement owner, discard the answer, or alter admission policy.
Unissued handles still fail, and legacy exact-entry reference repair remains unchanged. An early
normalization check was tested and removed because legacy joint creation intentionally carries
source-local references before identity acceptance. The final check runs after that resolution.

## Provider-free proof

Reconstructed exact issued membership and the saved second submission reproduce the original
missing token through the frozen parser. Nonessential request metadata is synthetic in this probe;
it establishes the parser cause, not publication. The complete application replay uses a separate
clone of the failed database: `fyralis_alpen_scope_replay_20260921_01`.

That clone resumed accepted identities and persisted Search receipts, reproduced the scope rejection,
and accepted a scripted correction moving the new answer to the already-issued product owner. The
answer, citations, Goal and investigation were preserved. It published two State versions, one
inferred Goal and one investigation; exact batch replay made no additional provider call. This is
scripted repair/persistence evidence, not a claim that the live model repaired itself.

113 focused tests pass across source reviews, legacy joint identity, native staging, State readiness
and prompt compaction. Ruff and provider-module mypy pass. All18 previously failing legacy cases
now pass: initial candidates must be combined with subsequent lookup pages; host novelty checks
make "no explicit lookup" an invalid rejection fixture. Rejection tests now use an actual unissued
identity target. Broad overflow tests retain more candidates than fit after initial delivery.
Unrelated production behavior was not changed to satisfy these tests.

Private evidence:
- `~/fyralis-company-trial-alpen/conversation-optimization-live-20260921-01/scope-diagnostic-replay.json`
- `~/fyralis-company-trial-alpen/scope-admission-replay-20260921-01/`

## Matched live comparison

One fresh two-record invocation completed in `fyralis_alpen_conversation_20260921_02`, using frozen
runtime, v106, GPT-5.6-sol/medium and300-second timeout. Preflight SHA256:
`ae4311117298aaa6d7c3422f806132cc48ba967b3ea8f09051815f5f9fc5c13d`.
Original Alpen remains paused and unchanged at566 State versions and0 Goals. No automatic retry.
The run published two State versions and one inferred speaker-owned Goal, with no new investigation.
Manual review against the frozen expectations preserves: Done closure versus continuing testing;
optional ArgoCD follow-up; four operators including one internal as a proposal; five independent
operators as the earlier difficult target; and no claim of organizational acceptance. The ten-minute
closure interval matches the source timestamps. It acknowledged missing acceptance evidence after
two Searches and chose to preserve uncertainty without opening a separate inquiry. This is a bounded
trigger-meaning pass, not broad discovery or complete cross-document understanding.

Exact membership and published routes passed. Replay made zero model calls and preserved State,
Goal, investigation and call-budget fingerprints; every frozen runtime hash matched.

| Metric | Original successful full-delivery baseline | This run |
| --- | ---: | ---: |
| Provider process seconds | 178.687 | 219.276 |
| Input tokens | 259,259 | 391,739 |
| Cached input | 213,632 | 338,560 |
| Uncached input | 45,627 | 53,179 |
| Tool calls | 3 | 5 |

Efficiency gate failed: total input +51.10%, uncached +16.55%, elapsed +22.72%. Initial prompt was
102,244 characters versus113,608 in that original baseline. The model first copied an identity ID
with its final character missing, then corrected it using exact-candidate feedback. It used two
Searches rather than one, and staged once without rejection. Thus this is matched corpus/model/
reasoning, not identical tool execution or a controlled attribution of every timing difference.
The new scope diagnostic was proven offline; the live model did not encounter that error again.
No autonomous use of read_evidence continuation occurred. No automatic retry or bulk restart.

Proof summary: `../../artifacts/conversation-admission-repair-20260921/verification.json`.
Private live bundle: `~/fyralis-company-trial-alpen/conversation-optimization-live-20260921-02`.
Neither smaller initial prompts nor successful staging establishes lower cumulative conversation cost.

## Lifecycle

Modified reconciliation parser diagnostics and legacy test fixtures; added a scoped regression and
versioned proof artifacts. Removed the experimental early normalization check before closeout.
Preserved write authority, all failed bundles, frozen runtimes and databases, and the generic
unissued-handle behavior for genuinely unknown references. No schema, migration, configuration,
new abstraction, background job, or compatibility flag. Runtime consumers checked: native staging
validator, direct parser consumers and legacy reference-repair catcher; current tests cover both
joint-terminal creation and native staging. Bulk resumption and efficiency claims remain separate.

Records updated: current, journey, learnings, TODO and retrieval-passages plan. No decisions entry:
this repairs diagnostics without a new architecture or admission-policy choice.
