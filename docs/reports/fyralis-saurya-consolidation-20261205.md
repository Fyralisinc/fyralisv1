# Five-branch Fyralis consolidation — 2026-12-05

## Requirement and source custody

Bring the five requested branch tips into `codex/fyralis-saurya`, retaining independent code,
regression assertions, migrations, proof records and active wiring without replaying shared commits.
The pinned source revisions and per-file dispositions are in
[the inventory](artifacts/fyralis-saurya-20261205/integration-inventory.json).

The ancestry-maximal inputs are WhatsApp integration `29748e7c` and Shaurya preflight `7ddbc0b2`.
The former already contains voice questions `4b1855e9` and consolidated `3ae54d25`; the latter
already contains workspace `d204c929`. Start from the WhatsApp tip and make one ordinary merge of
preflight. No cherry-picking, squash, history rewrite, branch deletion or blanket side resolution.

## Lifecycle and conflict decisions

Added: one forward, idempotent WhatsApp constraint convergence migration, compact preservation
receipts, the integration report, and CI push selection for the requested destination branch.
Modified: shared runtime composition, source/lease fences, package manifests/privilege inventory,
Ask/Work/Goal integrations, existing regression fixtures and learning records where branches overlap.
Preserved: every source-tip path, original SQL bytes, both ERP/SAP and export-based workflows,
ordinary WhatsApp bot/self-chat voice/media plus packaged intake-only delivery, all original
109 consolidation guarantee IDs, historical receipts and human pauses. No source feature was retired.
The legacy unused WorkUnderstanding component and its tests are retained rather than silently deleted.

Python and TypeScript base/ours/theirs were formatted before three-way textual resolution to remove
format-only conflicts. This resolved most conflicts without discarding either side's edits. Remaining
semantic decisions are recorded in [the review](artifacts/fyralis-saurya-20261205/preservation-review.json):

- Evidence route mutation requires both fresh SAP/ERP native authority and an unexpired lease.
- WhatsApp ordinary replies keep no-prefix voice/media, paired self-chat, durable receive ACK workers,
  provider-failure containment and terminal delivery receipts. Intake-only remains separately fenced
  and never runs Ask or publishes outbound replies. Replay compares immutable input and mode, not
  mutable question-routing fields.
- Historical WhatsApp intake, voice and terminal-receipt migrations remain unchanged. New migration
  063 reconciles their constraints so both valid mode families work on a fresh integrated database.
- Shared Ask routing, private/workspace-scoped conversation recovery, native saved Goal checks,
  current source permissions, public contracts and typed hydration are combined.
- Retain background Learning's pending receipts AND ERP/SAP resource-read privileges. Sort the
  combined closed-world object/function inventory and bind its actual digest in the package.
- Restore the independent checkpoint-recovery witness. Current provider startup now explicitly
  delivers/revalidates the retained draft. Check unissued-terminal denial, exact saved payload,
  read/amend recovery, final normalized result and source-support custody for all 12 original cases.
- Preserve exact work-count assertions: the inquiry fixture now requires four checks rather than
  the inherited unbounded `>=3`; both withdrawal and changed-input correction are executed.
- Migration-upgrade fixtures select the actual component prefix, rather than removing a historical
  migration from the middle of a newer bundle and weakening the production prefix guard.

No model call, live SAP access, WhatsApp pairing/outbound delivery, company-data copy, paused-run
resumption, database-policy expansion beyond the two inputs, or production deployment is part of
this integration.

## Verification

Executed results are recorded in [verification.json](artifacts/fyralis-saurya-20261205/verification.json).

| Focused check | Result |
| --- | --- |
| Shaurya signed API/workspace/Collections |36 passed |
| Frontend pilot screens, inbox, brief and state |76 passed |
| Atomic author/corrector recovery |39 passed |
| Migration/policy/review/Goal boundaries |26 passed |
| Source participation/revocation/restart |7 passed |
| ERP/SAP forward/body-preserving migrations |3 passed |
| WhatsApp media and intake schema |22 passed, 1 optional skip |
| WhatsApp gateway and native receive ACK |46 passed, 1 optional skip |
| Production web build, public contracts, static preservation |Passed |

The full native consolidation gate stopped after 91 passes at an older zero-correction fixture
expectation for a newly delivered Goal. Restoring the incoming exact expectation passed all 7
participation variants. The user then explicitly requested skipping CI checks; the full frontend
run was stopped and the full native gate was not repeated. Neither is reported as a complete pass.
The larger ERP/SAP runs retained their executed positive cases; their historical-prefix fixture
failures were corrected and all three exact forward-migration witnesses passed separately.

A further producer/consumer review caught native `voice_note=true` reaching spoken-question
routing inside intake-only mode. The native intake fixture reproduced the constraint failure;
the mode fence now preserves that recording as source Evidence without Ask or outbound delivery.
The final focused regression passed both cases: native voice intake without outbound delivery,
and ordinary spoken Ask. Temporary test databases were retired and the isolated server stopped.
Generated synthetic fixture outputs remain under `/tmp/fyralis-saurya-generated-fixtures`, outside Git.
The ordinary preservation gate must run before the native consolidation behavior gate. Test
PostgreSQL is an independent local PG17/pgvector cluster with disposable fabricated databases.
Original local PostgreSQL and other running services are untouched.

Architecture was also measured on clean source-only archives of both exact input tips. The merged
129 unbaselined occurrences are inherited from their union (WhatsApp 47, Shaurya 83), with no new
path/diagnostic multiplicity beyond that union. The raw architecture gate remains failing; its
baseline was not expanded. [Comparison](artifacts/fyralis-saurya-20261205/architecture-comparison.json).

## Limits

A merge, complete ancestry, present files and passing component tests do not prove every semantic
behavior or production operation. Real SAP, ERP core latency, customer qualification and deployment
remain at their original documented boundaries. Existing databases from divergent source histories
have not been upgraded: the exact checksum/prefix guards remain enabled, and a source-specific
upgrade requires a separately reviewed plan. No automatic ledger bypass was added.

Full frontend and native gate outcomes are recorded separately from focused pilot checks. No
inherited failure baseline is widened or hidden to make this branch appear qualified.

## Git closeout

Branch: `codex/fyralis-saurya`, base `origin/codex/whatsapp-gateway-integration` at `29748e7c`.
Merge: `7b2b60f2`, with every requested source tip retained as ancestry. The final focused correction
and verification records are committed on the same branch. No source branch or `main` changed.
Not pushed; no PR opened. Four learning records were updated meaningfully; existing TODOs and
qualification deferrals remain preserved. No owner action is required for local consolidation.
Full CI remains skipped at the user's explicit request; architecture debt is inherited and visible.
