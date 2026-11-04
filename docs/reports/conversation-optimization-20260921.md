# Conversation optimization — 2026-09-21

Implemented a smaller native shared prompt and direct Search passages. The live qualification
failed at300 seconds after two rejected staging attempts. No completed token-usage receipt exists;
do not claim cached-token, total-token, latency or end-to-end improvement.

## Changes and measured size

Actual saved initial prompt fell from115,089 to102,243 characters (11.16%). Native v106 replaces
v105, which remains historically readable. This is a character measurement, not a token estimate.

- Native State guidance is a concise rendering of the same intended meaning policy. Authority,
  source strength, plural perspectives, time/applicability, whole-update meanings, partial ambiguity,
  question scope/ownership and complete revision are explicitly retained. Non-batch providers keep
  the full canonical text. Semantic equivalence cannot be proved by string/structural tests alone.
- Consolidated repeated wire guidance for claim strength, question reuse and revision/support.
- Shared identity cards use declared columns and source-specific ordered references. The first
  dictionary-only attempt increased size: only4 of128 candidate occurrences overlapped. Column rows
  reduced the saved identity payload from17,209 to15,148 characters, retaining IDs, names, kinds and
  source membership. No candidate limit or expansion behavior was reduced.
- Inline staging schema retained: the tool has a generic submission argument, so deleting it would
  hide required structure. Only presentation titles are stripped; validation constraints,
  descriptions and properties named title remain. Literal const/enum/default/example data stays intact.
- Search deltas carry exact complete source passages around the strongest lexical match, initially
  including500 characters before and1,000 after, expanded to stored blocks. These are selection
  defaults, not source storage truncation. Additional read_evidence remains available with range
  reuse/access checks and audit receipts. Preview-only identity deltas still require reading.

No history compaction mechanism was added: its benefit and semantic retention are not yet proven
necessary. No new model stage, provider, agent, ingestion/ranking change, DB schema/migration,
background task or feature flag. Canonical Evidence and record-level citation contracts stay intact.

## Verification and failed live gate

109 focused provider/MCP/recovery/Goal tests passed, plus4 PostgreSQL State-readiness tests. Ruff
and focused mypy passed. Candidate reconstruction, property-named-title preservation, direct source
slicing/support and existing opaque-handle/staging/recovery mechanics are exercised. These do not
establish broad semantic equivalence of the shorter instructions.

The broader legacy joint-identity suite had18 failures. Two representative failures reproduced with
the frozen pre-change v105 runtime: unchecked-creation expectation and lookup expecting an already
issued candidate to be returned again. The other16 were not individually baseline-qualified; do not
report a clean broader suite. Test consumers of identity_sources and the native guidance were updated.
Baseline test harness initially needed its repository paths corrected; logs are preserved separately.

Private bundle: `~/fyralis-company-trial-alpen/conversation-optimization-live-20260921-01`.
Fresh clone `fyralis_alpen_conversation_20260921_01`; same two records and original566-State/zero-Goal
baseline. GPT-5.6-sol/medium, one invocation,300-second timeout. Preflight SHA256:
`a634a1e2453341c7d31609ba50208dc794f9b78981c653c1c1cfc28418397fca`.

Seven tool calls: Object lookup, identity application, Search, batched Evidence expansion,
investigation lookup and two staging attempts. Search directly delivered passages from3 records.
Expansion returned4,049 new characters across3 ranges, not previously delivered text. The draft
identified tension between later operator additions and a draft plan's pre-activation roster
constraint. Its proposed Goal retained four operators including one internal without adding the
previous unsupported independence qualifier. These are draft observations, not accepted system State.

First staging failed goal_object_not_grounded for an optional link. The second removed that link
but was rejected for an unissued opaque handle. Every h_* string in the submission appeared somewhere
in issued context/tool output; that does not prove each was authorized for every operation. The exact
scope failure remains unresolved; do not assume a fabricated identifier or relax admission checks.
The provider timed out at300 seconds, with no final success receipt or reported aggregate usage.
Original failed drafts, feedback, event trace, exception and retryable clone are preserved.

No new State/Goal versions published in the clone (still566/0); there is no completed batch to replay.
Original Alpen also remains566/0 with no active connections. No paid restart or bulk resume.

## Lifecycle

Added compact native guidance, candidate serialization, focused tests and proof artifacts. Modified
CLI prompt rendering, Evidence projection, native version/historical reader and test adapters.
Superseded repeated card field names, verbose native rendering and preview-only Search delivery.
Preserved ordinary-provider full delivery, canonical policy/Evidence, all historical versions and
failed-run evidence. Consumer scan included runtime, tests and scripts. No dual-write path or cleanup
flag was introduced. Current/journey/decisions/learnings/TODO/plan updated.

Next work must diagnose the preserved handle-admission failure and the cumulative context costs,
not infer optimization success from11% fewer prompt characters. Broad legacy failures also remain
explicit qualification debt. No further live run should be presented as a clean comparison without
accounting for variable searches, lookups and repair rounds.
