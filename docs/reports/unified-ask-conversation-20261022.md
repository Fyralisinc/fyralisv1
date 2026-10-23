# Unified Ask Fyralis conversation

Started 2026-10-22; qualification and delivery continued on 2026-10-23.

## Requirement and delivered behavior

A single conversation accepts questions, reports, corrections, suggestions and mixed messages.
The exact current user message is separate from selected passages and quoted conversation.
Explain more remains inside the Goal view. Global, Goal and contextual reading entry points use
one request path and one receipt/action renderer. There is no Ask/update mode selector.

The existing Answer operation interprets the message while answering. Interpretation grants no
write permission. Trusted code delegates a factual contribution to the existing attributed human
feedback service, and prepares supported existing actions for confirmation. A saved report is
Evidence awaiting processing, not a verified fact, completed Goal or approved Decision. Style
feedback adapts the explanation; hypotheticals and quoted context are not company reports.

Existing supported commands remain bounded: saved Goal/assessment/Next/inquiry reads,
navigation, pin/unpin and Next refresh. This change does not implement arbitrary business action
execution. Specific admitted inquiry and outcome forms remain useful contextual input surfaces.
Assimilation remains separate from Learning and Goal reasoning.

## Core repairs and affected paths

| Requirement | Producer and consumer repair | Executed proof |
| --- | --- | --- |
| One message can ask and contribute | Optional current-message/interpretation fields across Question, semantic Answer, provider wire, release, product HTTP and both composers | Native mixed report/correction/suggestion flows; real Alpen cases; final browser answer and report-source traversal |
| Context is not an authored assertion | Separate raw message and quoted reading context; verbatim report spans; existing bounded native repair feedback | Wrong-span rejection then successful corrected report; style, hypothetical, ambiguous correction and no-save live cases |
| A retry must not regenerate or duplicate a report | Stage the authorized answer before side effects in the existing request journal; stable native command; persist an explicitly corrected report scope before its separate transaction | Host loss after source commit; lost acknowledgement; stale Goal correction; crash after rescope and later-version retry all recover the same source without inference |
| Concurrent new reports must not cancel an as-of answer | Conversational coverage excludes later intake beyond the frozen Evidence cutoff; changes to processing of existing inputs still invalidate release | Positive later-report case and negative changed-existing-processing case; concurrent live repeat |
| Learned State must be discoverable immediately | Embedding nominations are soft hints, unioned with existing native named/seeded/lexical discovery; named subjects rank first | Current ERPC publication was initially omitted despite existing State. After repair the same question cites the new report and STR-4366 in one call; private/frozen, multi-entry and temporal composition gates pass |
| A State-only worker must not be offered Goal lookup | Pass the existing optional Goal callback only when the native GOAL capability is admitted | Both capability envelopes publish through native controlled integration; real exact-source recovery completes with the same State-only permissions |
| Shutdown must finish while background reads drain | Close future pool borrows during lifespan shutdown, before executor joining; in-use transactions finish normally | Native held-connection check; original host stops cooperatively in 10.67s; qualification host stops in 0.33s, with zero clients before retirement |
| Fast paths must survive contextual chat | Existing exact shortcuts inspect the current message, rather than appended quotation/history | Contextual saved assessment and pin proposal on original Alpen return in 0.64s and 0.65s with zero new model calls |

All existing source visibility, author/owner grants, Goal-version checks, citation compilation,
current input authorization and native action confirmation remain in force. Historical
conversational answers display an as-of date and reauthorize their original complete input
closure. Explicit legacy read-only Question clients retain their existing current-coverage gate.

## One final artifact and real qualification

The frozen release digest is
`b6dfede2097f213234a13eb13220a2f56a61b59c9205dc42c06a9632068d387c`.
The delivery runtime is outside iCloud at:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-unified-ask-20261022-01/runtime-final`.
Its file hashes match the final qualification runtime. Original Alpen continues on port5176,
database `fyralis_goal_brief_live_20261013_02`, OID517453042. Code only was promoted.

On that final source closure, eleven fresh cases completed: learned ERPC progress, simplified
explanation, GRANDVISION hypothetical, suggestion plus question, ambiguous correction,
non-approval correction plus question, personal responsibility, exact quotation with conflicting
chart versions, explicit no-save hypothetical, natural pin proposal and report-only message.
All factual segments have compiled citations and all returned supporting originals opened.
The actual browser additionally completed a contextual correction plus question, its native
saved-report link and STR-4366 original, with one composer throughout.

A simulated test report on the isolated Alpen copy traversed the native source route, atomic
State publication and a fresh cited Ask answer. The first source-provider call timed out after
being offered an unavailable Goal lookup. The same owned batch recovered after the callback
repair, preserving its prior Search prefix and failed-call ledger. It published ERPC State14,
entry `olstev_cfbe8a62a2565e558636a1648f9ac13c`, supported by both the attributed report
`ev_0a6795fc6ce20fa2b9965c6ffce506f5` and original
`ev_389119e0516b7706102f9ffbf7f677d0`.

The initial post-publication Ask canary missed that entry. Its historical question vector existed,
but its updated full-answer vector was not prepared, and its version was outside the eight
approximate nominations. The hard SQL filter excluded it even though native named/lexical State
discovery matched it. Removing that filter and prioritizing the named subject fixed the actual
fresh-learning path without embedding the corpus on an interactive request. The final repeated
canary delivered the updated, attributed staging report and pending promotion in17.3s, without
Search. Neither a founder report nor a Draft issue was promoted to independent deployment proof.

Eleven settled native replays plus saved-report retries returned the same answers and source IDs
in0.12–0.73s, with zero further model calls. Controlled native checks cover recovery, currentness,
permission denial, successful correction, private support, frozen membership and temporal State
composition. The same final UI sources pass22 affected UI/client checks, TypeScript and production
build. A delayed synthetic-DB disconnect caused one immediate teardown refusal; its five native
assertions passed, the harness exited, and the exact owned DB was rechecked and retired with no
clients forced off. The original failed receipt is preserved alongside the resolution.

## Latency and qualification limits

Final fresh generated responses took12.5–115.1s, median21.94s, under Luna/xhigh. Eleven cases used
12 physical calls; the extra call was an unnecessary Search for the report-only message. The final
browser mixed case used one further call. There is no added classifier/planner/judge inference.
Stored explanation reveal remains immediate and model-free; the native original-Alpen saved read
and contextual pin preparation both took less than0.7s after a settled restart.

Generation is still too slow for an instant conversational experience, especially report-only
messages. Provider wall time includes scheduling, network and inference, not pure model compute.
Bulk company/personal projections can contend with interactive reads: an original-build saved
request exceeded30s during a read backlog. Cooperative shutdown cleared the retained readers;
subsequent original native checks passed. This change does not certify bulk-portfolio throughput
or remove every existing expensive read traversal.

These are finite workflow and source checks, not universal semantic reliability. Very short
simplifications can abbreviate qualifications; relative dates need source-timezone care. The
current dataset's processing-coverage warnings remain visible. No fresh all-Goal assessment,
authentic business decision/outcome or production operation claim follows from this campaign.
The continuous external ingestion assumption remains the user's; no paused campaign or
unattended scheduler was started. The report-to-State handoff was explicitly qualified for one
new test report; ongoing processing and Goal maintenance retain their existing worker policy.

## Preservation and lifecycle

Added: one passive interpretation wire helper, one native conversation finalizer and one shared
receipt renderer. Modified: existing request journal, Answer protocol propagation, provider
prompt/schema/decoder, native State discovery, source-tool wiring, preview shutdown and both
existing composers. Migration094 adds one nullable operation receipt to the existing product
request table and permits a staged authorized answer before completion. No company-domain schema,
new truth store, background classifier, scheduler, dependency or runtime permission expansion.

Removed now: `AskFeedback.tsx`, Ask/update selectors and mode CSS, the generic duplicate freeform
Goal feedback fallback, and duplicate global action rendering. Deliberately retained: the native
human-feedback endpoint used by specific admitted forms, old optional-field decoding, explicit
read-only Question requests, historical migrations, previous builds and every failed-run ledger.
These are supported boundaries, not temporary dual-write architectures.

Original Evidence, Goal heads/versions and State-entry versions were hash-equal across the
schema/code handoffs. Original model and embedding ledgers were reused with the same allowances;
new user-driven calls append to them rather than resetting them. Their preexisting immutable
files and event prefixes are preserved. Inherited pending request361d8ac4 and all campaign pauses
remain untouched. Test statements never entered original Alpen.

Owned copy `fyralis_unified_ask_20261022_01`, OID561155550, was retired after preserving242
new/changed rows in an8.2MiB compressed delta plus complete model/tool/source/quality receipts.
Exact OID and zero clients were rechecked immediately before ordinary DROP; final absence passed.
All owned synthetic test DBs were likewise retired. Free space after retirement was
37,192,392,704 bytes. Other preexisting databases were not changed.

Proof root:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-unified-ask-20261022-01`.
Key receipts: `manifest.json`, `live-current-qualification.json`, `settled-replay.json`,
`new-report-state-publication.json`, `source-processing-recovery-live/result.json`,
`state-discovery-provenance.json`, `state-discovery-retirement-resolution.json`,
`original-native-verification.json`, `host-handoff.json`, `final-preservation.json`,
`copy-retirement.json`, and the
`browser-current-*` source/answer captures. Historical earlier qualification attempts remain
separate; their failures and slower timings are not overwritten.

Final delivery check: the temporary diagnostic entry was retired and the normal preview entry
restored. The final static build is served on5176. Original canonical hashes, prior immutable
ledger files and event prefixes match; all eleven isolated test-report IDs are absent from
original Alpen, the inherited pending request is untouched, and owned copy/test DBs are absent.
The original serving ledger has19 physical calls, including user app activity; no allowance reset.
