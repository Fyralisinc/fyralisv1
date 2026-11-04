# Native Learning selection/preparation handoff

Follow-up qualification: one autonomous12-version pass completed with two retained-belief revisions
and no Search. A redundant same-version maintenance trigger was then repaired and passes154 tests;
the handoff itself worked. Search-dependent autonomous publication remains unproven. See
`artifacts/learning-autonomous-small/report.md` for the separate live and provider-free boundaries.

Status: implemented and bounded-tested, 2026-09-13, on `codex/learning-token-efficiency`.
120 provider-free tests pass. One fixed-question live session used the returned preparation directly,
with 8 versus 10 model responses and 13.1% less input than the saved compact baseline. Uncached input
was essentially unchanged. A future re-entry qualification was omitted from the generated proposal
despite remaining in exact cited observations; semantic equivalence is not established. No full run
or production-default change. See `artifacts/learning-selection-preparation/report.md`.

The user authorized the next optimization while retaining the earlier small-run cost constraint.
The executable core removes the predictable first preparation tool call: successful selection
returns its existing seed IDs plus one `prepared_question` containing the existing material view.
It does not change question discovery, shorten source material, or impose a new investigation order.
Later questions remain prepared on demand after earlier publication so their context can include
accepted findings. Context compaction and investigation-trigger changes are separate hypotheses,
not part of this mechanical handoff repair.

Selection and preparation have distinct effects. A preparation `ValueError` must retain acknowledged
seed IDs and report `preparation_error`; it must not spend selection's correction budget or imply
selection failed. Repeated selection returns IDs only, without repeating preparation or full material.
The existing prepare tool remains the explicit path for later questions, rereading and recovery.
Other exceptions retain existing durable failure/recovery semantics. Empty selection prepares nothing.

## Lifecycle inventory

| Area | Added/modified | Superseded/removed | Preserved |
|---|---|---|---|
| Native provider | Selection result includes first material; wrapper describes direct reads/Search | Required first prepare handoff | Shared host prepare, scoped handles, Search and submission |
| MCP contract | Selection tool description identifies the returned material | ID-only initial response documentation | Existing tools and strict argument/output wrapping |
| Runtime/storage/schema/migrations/configuration | None | None | Canonical selection receipts, question claims, admission, replay, budgets, worker and production default |
| Tests/proof | Real SDK first-question read/Search without prepare; empty/repeated/failed selection boundaries; saved-packet sizing; bounded live check if core passes | Active fixture assumption that all questions need separate preparation | Historical runs and original dirty worktree snapshot |
| Documentation | This plan, meaningful journey/decision/lesson/deferral records, closeout report | Current wrapper guidance requiring first prepare | Dated design history |

No new feature flag, persisted view, migration or compatibility decoder is introduced. Native Learning
runtime/provider integration owns the existing standalone-default adoption gate; this optimization
does not change it. The existing prepare tool is a necessary active operation, not deprecated machinery.

## Proof gates

1. Preserve working code and receipts. Verify shared semantic instructions against latest local main.
2. Test actual MCP selection -> read -> Search -> submit with canonical publication and call-free replay.
   Later preparation must see earlier learned State. Exact observations, owner fallback, targets,
   truncation flags, Search limits and correction behavior remain unchanged.
3. Cover empty selection, invalid selection, repeated selection, partial preparation failure and
   infrastructure failure. A successful selection cannot be replaced after any preparation failure.
4. Size the retained compact trace with just the first handoff removed, disclosing whether its two
   tools occupied separate model responses. Do not equate fewer tool calls with fewer model responses.
5. At most one small live session initially; preserve failures and stop before any large campaign.
   Report actual handoffs, semantic qualifications, input/output and runtime independently.

Close with a producer/consumer scan and explicit proof limits. This change alone does not establish
optimal autonomous question selection, universal token savings or native production readiness.
