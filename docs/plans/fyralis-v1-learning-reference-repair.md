# Journaled Learning reference repair

Authorized 2026-09-07. Implement on the existing isolated semantic-meaning-repair branch.

Core: one repair per Scientific Learning seed, independent of its Search allowance. Only a
schema-valid response with unissued reference fields is eligible. The repair returns replacements
for those exact fields; all other output is frozen. No approximate-ID substitution, new Evidence,
semantic reviewer, or repair of unsupported factual meaning. Normal reference, quote, owner,
snapshot and admission checks remain mandatory.

Lifecycle: add a pure reference-patch contract and one nullable repair_journal JSON column on
existing attempts (forward migration032); advance Scientific v17/promptv20. Modify single-call
provider rendering/schema, current runtime attempt transitions, physical call accounting and
restart handling. Preserve historical completed v15/v16 replay, old receipts/migrations and failed
bundles. Existing batch transport remains explicit legacy compatibility and does not carry repair
requests. No new tables, feature flags, scheduler, Search policy or State representation changes.
No old active repair path is superseded: this replaces manual test-only recovery for new eligible
failures. Artifact recovery scripts remain historical evidence, never runtime dependencies.

Journal rejected bytes, original request identity, repair request/digest, pending/inflight/completed
or failed status, and final response. Restart from pending may call once; restart after acknowledged
response replays without another call. An unacknowledged inflight model call is indeterminate and
must not be blindly repeated. Completion uses the existing idempotent State transition journal.

Verification: actual saved malformed-ID fixture; valid-content mutation rejection; wrong/unissued
replacement rejection; one-repair budget, including Search; permanent schema/meaning failure does
not trigger repair; crashes before repair and after acknowledgement; exact call accounting and
no duplicate writes on replay. Provider-free gates first, then a bounded live repair of the saved
packet through production provider rendering/schema. No full-story rerun or promotion is required.
