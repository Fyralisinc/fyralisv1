# Ask in the Alpen preview — 2026-10-14

## Result and proof boundary

Ask now runs through the existing Question service on the Alpen preview at
`http://127.0.0.1:5176/`. The actual browser question about completing the human audit returned
a grounded answer, and a cited Slack original opened through the normal authorized source reader.
This is one real Alpen question, not broad question-quality or production qualification.

The user authorized at most six fresh physical calls, with the existing 20 MB input and
2 million reported input-token guards. The live check used three physical calls, 273,324 reported
input tokens and 2,398 output tokens. Three calls remain shared by subsequent Ask use in the
running host. Search/answer calls and correction all consume that same allowance. Measured prompt
plus schema bytes were 864,766. Reported token admission checks occur before the next call;
an in-flight call can exceed the remaining token threshold, as in the existing runner.

## Requirement -> paths -> executed proof -> remaining gaps

| Requirement | Affected paths | Executed proof | Limit |
| --- | --- | --- | --- |
| An authenticated founder can ask about saved company evidence | Preview `/api/ask` admission -> browser session/Origin/CSRF -> ProductAsk -> Question service -> Search/Answer -> journal/release | Real browser audit question completed; source opened. Provider-free host/real-service integration also releases canonical citations. | One live question; incomplete processing and bounded retrieval remain. |
| Correct ordinary mistakes without weakening admission | Preview host -> existing browser session -> native Ask route | Missing session rejects; missing CSRF rejects; corrected authenticated navigation succeeds. | Component/native ASGI proof, not multi-user production. |
| Company commands remain blocked | Preview write admission and unchanged Question Search/Answer capabilities | Goal creation, pin write, decision commit and wrong Ask verb reject. Live Question's eight tracked company-table row counts remain unchanged. | Row counts are not an exhaustive content checksum. |
| Paid answering has a finite allowance | Explicit CLI authorization -> fresh receipts -> ConversationBudget -> Codex process runner | Reservation persisted before simulated success/timeout; failed call remains spent; exhaustion prevents a second dispatch; existing directory cannot reset allowance. Live usage retains all three calls. | Default directory reuse refuses; explicit locked restart restores the same settled ledger and unchanged settings/limits. No unlimited service is claimed. |
| Repeated Enter does not submit duplicate questions | Ask form pending guard and disabled shortcuts | Actual browser repeated Enter while pending; exactly one new `product-ask:` run exists. | Not a general cross-client concurrency qualification. |
| Answers are readable and sources inspectable | Existing released segments/citations -> paragraph renderer -> original-source drawer | Exact real answer re-released with provider dispatch forbidden, then replayed in the full current App. Three paragraphs, three unique source cards, hidden participant metadata, visible uncertainty, original-source open and full coverage expansion verified. | Final presentation proof is recorded-data replay, not a second live-model call. |

## Root cause and smallest repair

The frontend and ordinary product Ask endpoint already existed. The special company preview
denied every non-read request except session exchange, supplied `NoModel`, and forced every
transaction read-only. Ask therefore never reached the answering service; simply allowing POST
would still leave the provider disabled and its operational journal unwritable.

Extract the existing preview host for direct checks and admit only POST Ask alongside the
existing reads/session flow. Explicitly authorized Ask selects the existing Codex provider and
allows operational journal/snapshot writes in this existing preview database. Question retains
only Search and Answer capabilities; the preview still denies company-changing commands.
The default no-provider preview remains available. No worker is started.

The first successful real answer exposed the UI's use of `rendered_text`: its inline citation
metadata included meeting participant emails and repeated Evidence identifiers. Render the
already released structured segments as paragraphs with nearby source buttons. Deduplicate the
supporting-source list; retain the full original rendering, including every coverage limitation,
under “Full answer and coverage limits.” Preserve the authored fixture's counterpoint in its
structured text. Add a visible submit button, pending admission and the existing 4,000-character
backend limit to the input. No browser-side company interpretation is added.

## Live interaction and correction

Question: “What does the available evidence say about completing the human audit? Summarize the
remaining work, who is involved, and what is still uncertain.” Selected existing audit Goal:
`goal:10f757cdd29afa38401af81fa36e5282`.

1. First model call requests one Search round with three questions.
2. Second call drafts an answer with additional State-derived details. Native admission rejects
   it with `answer_evidence_detail_not_visible` and supplies semantic correction feedback.
3. Third call returns a narrower source-supported answer. Native release succeeds. The journal
   reports `answered`, three semantic calls, one Search and one semantic repair. Time from journal
   creation to completion is 76.373 seconds; this excludes earlier bootstrap time.
4. The answer describes Robin's reported draft backlog, the 62% unknown-fix-status report,
   responsible-epic follow-up and unresolved scope/review/publication. It does not claim the work
   was completed. Open its Slack citation and compare the 62%, epic, fix/PR and accepted-risk
   statements against the recorded original.
5. Reproduce the same trusted release with its frozen snapshot and provider dispatch forbidden.
   `replayed=true`, three released segments and three distinct cited Evidence IDs. A first
   diagnostic replay attempt used strict Python validation on a serialized datetime and stopped
   before execution; JSON validation corrected that diagnostic input. No additional call.

The final answer is narrower than the first rejected draft and than the saved goal assessment.
It is not proof that Ask finds all later progress or provides the best founder intervention.
The retained coverage statement explicitly reports incomplete canonical processing, truncated
Search, bounded source selection and an ambiguous Object. Those remain material product limits.

## Artifacts and runtime

Bundle: `artifacts/company-preview-ask-20261014-01/`.

- Original frozen 258-file backend resource closure/manifest and `server.json`; corrected
  closure/manifest in `runtime-02` and running PID/usage in `server-restart.json`, database `fyralis_goal_brief_live_20261013_02`, OID `517453042`.
- `live/`: immutable call requests/responses, progress, host settings, allowance and usage.
- `before.json`/`after.json`: Evidence, Objects, Memory, Goal versions/entries, assessments,
  State entry versions/effects counts unchanged.
- `released-question.json`: native answer plus trusted release receipt; `released-response.json`
  is its product-shaped projection for presentation replay.
- `browser-read-snapshot.json` and `browser-replay/`: actual authorized reads and the isolated
  current-App replay; the latter labels its incomplete recorded company page and never calls a model.
- `before-readable-answer.jpg` and `readable-answer-replay.jpg`: original wall of metadata and
  the readable replay. Final live assets are in `/tmp/fyralis-ask-handoff-build-20261014` and copied
  to the existing served static root.

Focused backend checks pass (preview host, real Question service and existing Ask HTTP cases).
Ruff, strict TypeScript, Prettier and production build pass. No Vitest claim: the earlier repeated
startup stalls remain outside this change, and the scoped browser replay supplies presentation
proof. No assessment generation, company messages, paused-run continuation, database copy,
schema/migration, production entitlement or deployment qualification occurred.

## Lifecycle and cleanup

Added: testable host, bounded fresh Ask ledger, focused regressions, frozen live/replay receipts,
plan/report. Modified: preview provider/database wiring, Ask submission/answer/source rendering
and authored fixture completeness. Superseded: blanket Ask POST denial and default expanded raw
metadata rendering. Retired: duplicate source cards in the primary answer presentation. Preserved:
normal API rendering for other consumers, full coverage text, no-provider preview mode, original
databases, all prior receipts, spending guards, authority and held runs. No temporary runtime
compatibility contract or postponed cleanup was added. Close the replay tab/server after checks;
keep the live host and its partially used allowance available to the user.

## Final interaction follow-up: saved navigation and interrupted Goal reads

The actual “Focus this Goal” shortcut stalls in its default full Goal focus read. Its consumer
needs the authorized Goal and assessment, so omit the full State trajectory through the existing
`include_state=False` contract. Native integration forbids that trajectory and still completes
navigation and a pin proposal. Actual loopback navigation on the repaired host returns in 12.77s
with zero additional model calls. This remains slow; no instant-navigation qualification is
claimed. Keep pending text neutral for model-free product intents.

Preserve selected Goal ID and placeholder while its focus data is loading. A controlled held-read
full-App check only accepts Ask with the actual selected Goal ID, then returns the exact released
Alpen answer. This succeeds before the focus read resolves; no authored answer or paid call.

Deploy the correction through explicit locked Ask-ledger recovery: exact allowance and
same database/principal/provider settings, every prior dispatch settled, restored usage, one host
per ledger. It never increases or resets the six-call grant. Stop only this preview host and keep
its first runtime/receipts. Launch the second frozen closure with `--resume-ask`; only the preview
script and product Ask Goal-reader wiring differ. Question/provider/prompt files are unchanged.
The prior slow model-free request is abandoned; no provider call was in flight.

New scoped checks prove successful remaining-call execution after scripted restart, cumulative
reported usage, and competing-host/increased-cap/unsettled-dispatch/exhaustion refusal. The added
native product navigation/proposal check also passes. Retain `native-navigation.json`, both
runtime manifests and `server-restart.json`; actual usage stays three of six. No extra live model
call or new company mutation is used for this correction.

Final browser navigation also completes through Open Goal back to the actual goal view, with
usage still three of six. Keep the shortcut query concise instead of copying the full desired
state into its heading. Publish the final assets, reload the real tab and close the recorded-data
replay tab/server; the live host remains available. Current/journey, the Ask decision and reusable
lesson, plan/report and the existing preview-retention TODO were updated. No new cleanup or
semantic qualification deferral was agreed.
