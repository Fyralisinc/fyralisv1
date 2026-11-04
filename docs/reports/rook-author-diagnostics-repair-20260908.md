# Supplied author and repair diagnostics — 2026-09-08

Implemented the two evidenced repairs without live calls.

Active supplied fixture is now rook_known_identity_v3:238 unchanged source records,52 unchanged
Objects,989 bindings. Added only S104's reviewed unquoted first-person I span for native author
U05/Priya. v2, v1, original sources and failed receipts remain intact. This is explicit fixture
identity authority, not automatic identity resolution or a rule interpreting arbitrary pronouns.
Runner and authoring defaults select v3; internal v2 source-reference namespace is intentionally
preserved because its per-span reference format has not changed (not an active old-fixture selector).

Admission checks each ADD's language grounding before returning grounding failures, collecting
independent failures across additions. Owner-only diagnostics and single-failure codes remain
compatible. Mixed failures use object_state_entry_grounding_failed with one-based add indexes and
reason codes. Repair guidance and scope reconstruction recognize that format. All listed additions
can be corrected/withdrawn, while unlisted additions and other operations stay frozen. This does
not exhaustively report every possible error inside one addition: it exposes the first grounding
failure from each independently checked ADD. Non-grounding failures retain their existing behavior.
No broader validator redesign, extra model stage, increased repair allowance or partial commits.

Verification:95 selected State runtime, fixture/driver and recorded-proposal controls passed; two
additional mixed-scope restart controls passed. Old v2 input reports owner and person failures in
the first repair request. Unchanged recorded State repair still fails on old bindings; v3 succeeds
with11 entries and retains Priya attribution. Authorless counterfactual remains a control only.
Scope tests permit correcting both bad additions and reject changes to a valid third neighbor,
both directly and after pending-repair reconstruction. Targeted mypy and final lint pass. New
July8/36-record preflight generated, no live execution. Receipts in
artifacts/evaluation/rook-author-diagnostics-v1; initial collection/lint issues retained separately.

Lifecycle: modified admission, runtime repair parser, prompt guidance, active fixture authoring and
runner selector; added v3 and expanded tests. No schema/migration/configuration flag/public API
shape change. Superseded active v2 selector; retained historical versions and unchanged source-
reference format. No compatibility cleanup required. Remaining company/other-author binding gaps,
frozen-clock recovery and first-week live qualification are not claimed solved. No live retry.
