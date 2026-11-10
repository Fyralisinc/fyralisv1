# Learning from people — implemented candidate

Date: 2026-11-09. Branch: `codex/learning-from-people-20261109`.
Base: `ae2281306215f63fe6c274b6ef5c2bc850fd8264` on `codex/pilot-understand-ask-20261109`.
Worktree: `/Users/rachinkalakheti/.codex/worktrees/learning-from-people-20261109/fyralisv1`.
[Implementation plan](../plans/learning-from-people-implementation-20261109.md).

## Result and authority

Existing company records can now lead ordinary Learning to a grounded question for a named person,
without a CapabilityNeed or Goal. The employee can save a reply, correction or voluntary observation
without running a model. An explicitly authorized worker uses native identity/Assimilation and
targeted Learning to reconsider the original report, including when intake changes no State. The
current account and remaining need return to the contributor; another authorized colleague can read
a source-cited answer through Ask. Existing capability requests use the same service.

This is a provider-free implemented candidate. Authored transports prove the native interfaces and
persistence, not autonomous inquiry selection, valuable real employee answers or actual improvement.
No paid model call, employee contact, company-data migration, deployment, old allowance change or
paused Alpen continuation was performed. Work integration remains separately deferred.

## Requirement → affected paths → executed proof → remaining gaps

| Requirement | Active implementation | Native acceptance / limits |
| --- | --- | --- |
| Records anchor discovery beyond work requests | Ordinary Learning recipient preparation, shared question validation/wire; `HumanInquiryNeed` only for targeted reconsideration | Fresh synthetic digital record traverses ledger, native identity/Assimilation, State and ordinary discovery. No capability or Goal fabricated. |
| Ask the right person without widening access | Issued Person candidates, exact State quotes, full immutable-input disclosure authorization, scoped host reporting grant | Named employee reads/replies; another actor cannot use that question. Existing capability proof covers invalid recipient, source withdrawal/restoration, correction, versioned capability and historical replay. |
| Save before reasoning | `HumanInquiryService.submit_answer`, existing immutable human report writer, atomic interaction event; voluntary `/ask/feedback` writer | Save/replay/payload conflict; no Learning contact on HTTP submission; session + CSRF save while models are disabled; originals retained. |
| Reconsider a single contribution | `HumanInquiryWorker`, shared native intake, raw report source page, same canonical investigation | Both State-change and no-State-change replies and voluntary reports; follow-up need changes; correction remains linked to original. |
| Recover without duplicate reasoning | Existing native batch/attempt journals; stable per-report review command; tenant worker lease; pending delivery receipt | Restart after review commits but before delivery marker completes uses saved result with zero additional authored Learning calls. Unfinished intake/review is held for explicit recovery. |
| Respect attention and uncertainty | Small projection, revisioned snooze/decline, referral-as-report, one outstanding question/person and three admitted questions per rolling day | Retryable snooze, passive inbox suppression and retained historical questions. No external notification channel or work-hours scheduler added. |
| Return useful understanding | Authorized canonical `CurrentInquiry` read in report status/history; current account and next need in UI; existing Ask/source custody | Contributor sees updated attributed account/remaining need. Distinct colleague receives a cited report through native Ask and exact saved-answer replay. No manufactured verified causal rule or automatic action. |
| Better inquiry judgment | Active prompt v75, shared guidance delivered through discovery/current effect/standalone hypothesis renderers | Actual native provider prompt delivery checked; typed ordinary question decoded and submitted. Eight separated development/held-out quality cases prepared. Autonomous improvement remains unmeasured. |
| Preserve incoming consolidated behavior | Incoming patch inventory, 106 retained preservation guarantees and source rebindings | Existing source/authority/history fixes retained. Static preservation is accompanied by affected native checks; it does not establish scale or latency parity. |

## Architecture and replacement lifecycle

- **Added:** one optional targeted-need DTO; one small interaction store, one finite worker, one
  authenticated HTTP adapter and one employee panel. Migration `106_human_requests.sql` adds two
  interaction tables and their canonical-read invalidation triggers. Release manifest/hash lock
  and public contract snapshot include the additions.
- **Modified:** existing Learning discovery/preparation/material/schema/decoder/prompt, immutable
  report writer/signal mapping, composition, ordinary Learning completion callback, pilot cycle,
  explicit host grants, preview gateway and existing employee feedback submission.
- **Superseded:** the service implementation is named `HumanInquiryService`; the old
  `CapabilityInquiryService` name aliases that exact implementation. Both runtime attributes refer
  to one instance. Capability assessment/version checks remain specialized native behavior.
- **Retired/deleted now:** the capability-only restriction on human questions. No second inquiry
  store, independent semantic agent, separate report writer, broad permission grant or generic job
  framework was introduced. No historical migration, failed bundle, receipt or existing regression
  assertion was deleted.
- **Preserved deliberately:** old DTO/service names and immutable receipt readers. These are public
  compatibility names with no dual-write or alternative runtime. Semantic/backend owns retirement
  only after a separate caller/receipt compatibility inventory establishes they are unused; there
  is no temporary feature flag requiring cleanup. Existing source adapters, State, investigations,
  native budgets, version checks and pause/recovery rules remain authoritative.
- **Not added:** voice, OCR, offline media, industry connectors, messaging or deployment resources;
  the selected shared text workflow has no evidenced need for them. Real plant deployments still
  need their selected source/device/workflow qualification.

## Prompt and inquiry quality

`scientific-learning-prompt-v75` adds guidance at the current delivered owners. It asks Learning to
compare meaningful unknowns and successful practices, choose between records/people/observations,
ask one neutral answerable question, invite premise correction, adapt to the reply and identify a
supported next investigation, testable improvement hypothesis or justified stop. It avoids fixed
question quotas, guessed ROI and automatic action. Host checks enforce references and access, not
insight. Existing inquiry `working_state` and `next_needed` hold the account and remaining need.

[Quality cases](../../fyralis_evaluation/human_inquiry_quality_cases.json) separate inquiry-time
inputs from later replies and reviewer expectations. They cover an undocumented release prerequisite,
successful handoff, misleading delay premise, already documented answer, historical owner,
conflicting accounts, unknown/referral and a cement operating constraint. Matched baseline/candidate
runs and independent reviewer criteria are specified before results. No case expectation is put in
runtime model context. The cases have not been used to claim improved model judgment.

## Verification and receipts

The source-bound acceptance runner is:

```sh
PYTHONPATH=.:src .venv/bin/python scripts/qualify_human_inquiries.py \
  --output docs/reports/artifacts/learning-from-people-20261109/native-proof.json
```

Equivalently, use `make test-human-inquiries PILOT_PYTHON=.venv/bin/python`.
The runner records native ordinary/capability loops, contract snapshot, architecture, strict typing,
frontend interaction and preservation checks, and binds their result to the complete selected
source/test/migration inputs. Dispatch refuses absent, failed, stale or foreign proof. Passing proof
never grants processing authority or allowance. Exact proof and companion checks are recorded in
[the native bundle](artifacts/learning-from-people-20261109/native-proof.json) and
[check receipts](artifacts/learning-from-people-20261109/checks.json).

Additional affected checks cover the current Learning audit and its focused corrections, inherited simulated source-to-founder
journey/cold restore, source authorization, feedback/session reads and the production frontend build.
A build chunk-size warning is pre-existing and remains outside this behavior change. These native
checks use fictional company data and authored transports; they are separate from the older incoming
real-model report. No qualification claim is transferred from that older report.

## Operator handoff

The default host stays read-only. To permit employee contributions, supply the existing explicit
team roster with canonical Person actors and scoped `human_report_owner_object_ids`, and opt into
`--authorize-human-reports`. This permits only factual-report and question-reply/control POSTs in the
outer preview gateway. Ask/model capability stays separately controlled; a disabled model does not
prevent an authorized save. Session, CSRF, exact source reads and account-scoped drafts remain.

Processing is a separate authorized host/runtime choice: native identity and Learning models,
existing finite budget/settings, `--authorize-human-processing` and `--human-inquiry-proof` are all
required along with the existing automation, Ask and company grants. The worker processes at most
one human contribution per pilot cycle before ordinary Learning, so sparse input need not wait for
five ordinary batches. This implementation does not enable any of those flags or change saved
runtime settings. Startup and dispatch validate the installed source proof.

Reports remain saved while processing is unavailable. A native unfinished/indeterminate batch is
held; preserve its receipts and use existing explicit recovery instead of silently creating another
attempt. Rerunning a completed delivery reuses its stable native review result. Restore reporting
access through ordinary policy; source withdrawal continues to hide dependent history.

## Provenance, failed preparations and open qualification

[Baseline inventory](learning-from-people-baseline-20261109.json) pins the incoming 22 tracked dirty
files and their patch. Required untracked synthetic-source proof helpers were copied into the fork;
their model runner scripts were preserved but never executed. Original source worktrees were not
reset or edited by this implementation. The pilot continued independently after the fork: its
current/journey/decision/learning records and preservation manifest changed. Those later changes
remain in their source worktree; the fork retains the explicitly pinned incoming snapshot. [Preservation mapping](learning-from-people-preservation-map-20261109.json) records
reviewed witness/input rebindings; all prior assertion targets remain.

Focused failures closed during implementation: native tools require paginated material/current
issued choices; the outer read-only gateway must admit explicitly scoped writes as well as the
inner service; no-State-change human reports need raw-source targeted review; projection writes
must install all canonical-read invalidation triggers; separate synthetic imports need distinct
fixture belief topics. The first broad Learning audit passed 360 cases and exposed 14 failures: four intentional prompt
byte additions and ten schema/cold-flow regressions. The prompt checks now retain their original
phase hashes after explicitly checking the added guide. The native schema again retains legacy
capability questions, and only advertises ordinary questions when a recipient exists. The
original first-attempt/correction/cold-replay assertions pass unchanged in the focused recheck.
A contact regression also proved that suppressed, never-presented questions must remain eligible
for later reconsideration; only an actual prior answer/decline suppresses verbatim repetition.
One cold-process attempt overlapped a source edit and failed to parse the
transient file: final native/cold proof is run against frozen source. Strict typing/architecture
caught and corrected a missing protocol member and a private cross-package import.

Records updated: current position, dated journey, architectural decision and reusable learnings.
`todo.md` is unchanged because this task adds no agreement to postpone work; existing Work
deferral and separately required live qualification remain as recorded.

Synthetic PostgreSQL fixtures own and retire their temporary databases with exact identity/client
checks. No full company/continuation copy was made. Environment/dependency symlinks, build output,
caches and temporary logs are excluded from publication.

Remaining qualification: actual source credentials/delivery/revocation, model-generated inquiry and
answer value under matched budgets, independent company review, real employee effort/access/device
journeys, production migration/backup/HTTPS/hosting and operating volume/latency. No observed quality
comparison or production guarantee is inferred from authored mechanics. No live run is resumed or
paid call authorized by this handoff.
