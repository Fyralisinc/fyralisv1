# Contextual company learning

Date: 2026-11-10. Branch: `codex/learning-from-people-20261109`.
Implementation: `382d47bc`, from baseline `8467cca9`. Native qualification and the bounded
real-model value review pass for this synthetic episode. Model-blocked saved reading passes.
The reviewer identified two precision findings; actual employee usefulness and production
operation remain prospective gates.

## Result and requirement

An employee can explain real work without an artifact or Goal, choose the reporting scope and
subject, correct an earlier report, and see the native inquiry and company account evolve.
Another permitted reader can read that account, open its original and explicitly ask about it.
The implementation applies to digital companies, steel and cement; plant-specific facts are inputs.

## Changes and retained owners

| Requirement | Affected paths | Implementation |
| --- | --- | --- |
| Explicit report context and correction | `goal_clarifications.py`, feedback HTTP, contribution UI | Optional owner, subjects, event time, related originals, inquiry association and exact correction target. Reauthorize before save/replay. One atomic Evidence/event writer; originals stay attributed. |
| Sparse explanation becomes an inquiry | `capability_inquiries.py`, `human_inquiry_worker.py` | Real native intake first; use report-derived observed State before other selected-subject anchors. Resume an explicitly linked open inquiry; settled inquiries stay settled. |
| Missing context is actionable | Same native worker and existing event result/state | Typed `needs_context` hold in the existing blocked state. No fabricated anchor or repeated completed intake. Explicit author-owned reconsideration checks the current grant; blocked items do not starve other reports. |
| Work-centered reading and Ask | `understanding.py`, product adapters, existing Ask request/receipt | Typed projection of current visible State, descriptive practices/steps/handoffs/episodes and native inquiry views. Period means update time, not event time. Explicit Ask keeps its selected owner in the native receipt and rechecks it before queued dispatch and saved delivery. |
| Source return and drafts | `HumanReportComposer`, `HumanQuestions`, `WorkUnderstanding`, existing source drawer/draft owner | Context before save, exact retry identity, saved versus reviewed status, correction preserving the original, and source return without losing writing. Reporting-only profiles receive Evidence-reader admission without gaining Goal/action permissions. |
| Respect agreed contact windows | Trusted `GoalHostPolicy`, `human_contact.py`, attention endpoint | IANA timezone and local weekly windows constrain highlighting only. Transition refresh changes attention, never native snooze/decline state. Explicit inbox/replies/reports remain available outside the window. |
| Record later results | Existing Goal outcome path; contextual report `investigation_id` | Goal/Next retains expectation/observation/evaluation. An ordinary inquiry accepts an attributed later report without creating a Goal or labelling reported benefit as verified causation. |
| One bounded team runtime | Existing launcher/profile/router, `company_human_processing.py`, existing finite automation loop | NoModel employee default; one explicit processing identity and configured owner/source cohort; named optional Ask grants share one finite ledger. Report-only polling starts neither ordinary background Learning nor Work. Stop/lifetime/proof are checked before physical reservation. |
| Exact installation qualification | Native qualifier, dispatch gate, release verifier | Full checkout proof binds tests/evaluation as well as runtime. The installed proof binds exactly the existing release source inventory, including resources, without shipping company-bearing test fixtures. Both come from the same passing native/audit candidate; neither grants spend. |

The active inquiry guide remains `scientific-learning-prompt-v75`: neutral, grounded, useful questions,
no forced inquiry, current participation as routing evidence and replies that can correct the account.
The bounded canary evaluates this delivered guide before adding more prompting or another model owner.

## Lifecycle and compatibility

Added: optional context, typed hold/current-reading contracts, three small product components,
contact configuration, finite team composition and source-bound qualification cases.
Modified: existing report admission/review/worker, Ask preparation/recovery, session availability,
original-source admission, launcher/release inventory and preservation witnesses.
Removed now: the old text-only contribution composer implementation; contextual reports no longer
rely solely on single-owner fallback or unrelated owner-wide State anchors.
Preserved: that fallback for legacy callers, exact legacy digest projection, historical completed
review decoding, native question/answer journals, all migrations, original reports and old receipts,
all incoming preservation assertions, existing allowances and human pauses. The capability-named
service alias still points at the same general inquiry service.

No new migration, interview/SOP store, semantic agent, calendar/notification channel or generic job
framework. No dual-write path. Newer founder Work integration remains explicitly human-deferred.
Optional media/source adapters and actual plant deployment are selected P7 work, not hidden switches.

## Executed proof and failure lessons

- Focused native regressions cover two reporting owners, exact correction/retry, no initial State
  or Goal, intake-derived anchors, needs-context correction, same-inquiry reply/reconsideration,
  a colleague's cited Ask, withdrawal/restoration and model-disabled replay.
- Native two-person composition proves save with models off, separate processing ownership,
  scoped report and reply processing, shared authorized reading, contributor isolation and restart
  without duplicate effects. The source gate rejects failed/stale proof before allowance creation
  or reservation. Finite-loop/provider failure and shutdown stop further contact.
- Existing Goal/Next source-to-outcome correction/recovery remains its separate native gate.
- Browser interaction over an owned synthetic DB saved an explanation, recovered it after a host
  restart, opened the original from the new read view, preserved correction writing across source
  return, and saved/read both attributed reports. A 390×844 viewport had 390 px document width.
- The browser found reporting-only source-reader admission still depended on Goal owners. A focused
  native regression first failed with HTTP 403; the source-reader-only admission fix now passes
  native and browser success. Goal commands remain denied without their existing grants.
- A cheap provider-stage smoke found the existing structured helper returns a dictionary. The new
  canary now decodes it into its declared contract before any live contact.
- The initial final gate also reproduced two historical POST-delivery mock failures on baseline
  `8467cca9`: the stub lacks `body_digest` and never reaches delivery. Those tests remain unchanged.
  The final gate names their working SSE/disconnect nodes and the actual native contextual HTTP
  POST/permission/replay tests; it does not claim those old mock cases pass. The first final audit
  was interrupted before any paid contact so a fresh gate/audit can bind the corrected test selection.
- Earlier native qualification failures and stale/interrupted proof are preserved in `core-01`,
  `core-02`, `core-03`; they do not qualify the final source. Whole-file witness changes are mapped
  in [the preservation review](artifacts/work-context-20261110/preservation-review.json). Existing
  assertion/setup/target contents were retained, not deleted to make the gate pass.

[Scoped browser receipt](artifacts/work-context-20261110/browser/saved-correction.jpg).
The reporting-only synthetic profile still shows the existing unavailable Goal/Home panel when no
Goal-read scope is configured; the new read/report/source flow itself does not require that scope.
This scoped walkthrough is not a whole-application UX or production qualification.

Final-02 passed all six native checks and the full 374-case Learning audit on unchanged source.
The first approved model run then completed native intake and inquiry selection in two settled
contacts (333,954 reported input tokens; zero unknown/in flight). It chose Maya and a neutral request
for a concrete counterexample, what remained and who decided readiness. The application then
confused the process focus with company reporting authority and denied delivery. No employee
simulation, before/after Ask or independent evaluation had run.

The scope correction keeps explicit reporting owner separate from semantic focus, carries it into
new reply reviews and reads the exact original owner for pre-extension frozen report requests.
A restricted-grant native regression now traverses the separate company/process path. The exact
saved model inquiry and review replay with models disabled; frozen requests were not rewritten.
The original allowance is closed at two contacts with six unused retired. At that checkpoint the synthetic
DB was retained for the missing answer/read/cold proof; it is now retired after final qualification.
The approved continuation used five contacts and 488,476 reported input tokens, reusing that
exact episode and question. The reply added the meaning of the completion mark and a conditional
quality prerequisite; the same inquiry retained missing run-level/approval evidence and a concrete
next direction. The colleague’s cited account improved. Its cold harness mistakenly restarted the
old research request instead of authorizing the saved account, so that ledger closed with one
unused contact retired. Both ledgers remain unchanged; seven contacts / 822,430 input tokens are
settled, zero unknown or in flight.
[Saved inquiry and zero-model scope recovery](artifacts/work-context-20261110/recipient-scope-replay.json).

## Team activation contract

Keep the verified provider-disabled release as the default. To install processing, use an explicit
`--team-processing-config` plus `--authorize-human-reports`, `--authorize-human-processing`, matching
`--human-inquiry-proof` and `--human-inquiry-audit-proof`, positive `--max-calls` and a fresh private
`--receipts` directory. The existing roster/release flags are still required. Do not use broad
company/Work authorization to enable this path. Optional team Ask principals are named in that
config; no employee receives an automatic allowance.

The configuration uses the existing typed `AutomationSettings` and `ProviderSettings`, with
`run_work=false`, enabled finite report polling, one separate `principal`, `owner_object_ids` and
optional `ask_principal_ids`. All selected employees and the processor must share the same source
compartments/policy version for this first composition. The original per-person attribution and
complete-input recipient disclosure checks still apply. Runtime defaults, model/effort, roster,
source/release identity, database and allowance are recorded; restart cannot silently change them.
This is a setup contract, not authorization to activate a company run here.

## Remaining gates

One synthetic model episode cannot establish employee response burden, current responsibility or
sustained usefulness. A plant pilot still requires a selected area/source/roster, actual language,
equipment IDs, event times/units, source permissions, installed environment/restore/support checks
and reviewed practitioner outcomes against the current baseline. Voice/photo/translation/offline
adapters are added only when that selected workflow requires them. No invitations, company-data
migration, plant action, external message, deployment or old-run resumption was performed.


## Final native and saved-reading boundary

[Final-04 native proof](artifacts/work-context-20261110/final-04/native-proof.json) passes all six
checks. [Its Learning audit](artifacts/work-context-20261110/final-04/learning-audit.json) passes all
374 cases with unchanged full/installed source closures. Frontend typecheck/build and the scoped
browser flow pass separately. This is not a clean-repository-wide test or typing claim: two old POST
mock cases and five direct-module mypy errors were reproduced on the baseline and remain recorded.

The saved-reading failure exposed two distinct purposes. Restarting an old research run must not
reactivate a changed inquiry. Reading its saved contextual account uses complete frozen inputs
under today’s source/owner access. Preserve the research guard; use the existing historical saved
reader. Contextual product receipts now select that reader, with a native regression proving
before-answer → same-inquiry update → exact saved answer GET with zero further models. Ordinary
non-contextual fresh-assessment behavior is unchanged.

The study’s missing outer reading receipts were recovered from exact acknowledged journal outcomes:
the journal verifies request/context/config digests, the native answer producer reconstructs the
bit-identical delivered answer, and the normal historical receipt reader reauthorizes all frozen
inputs. No journal/State rewrite, new model or new source grant. Fresh-process cold proof passes
both inquiry reviews and saved accounts. The native worker then settles both existing delivery
rows as complete, with no duplicate effects: [employee-visible native delivery](artifacts/work-context-20261110/complete-worker-delivery.json).

Future canaries now issue/save `ask_with_receipt` results at answer time and cold-read those receipts,
rather than replaying the historical research controller. The separately approved final review
used one contact and 19,030 reported input tokens, within its 100k threshold and five-minute window.
It repeated no learning and regenerated neither account.

No migration, actual plant/account activation, external employee message, deployment, old allowance
change or human-pause resumption occurred. `todo.md` did not need an empty edit: existing Work
holds remain, and unexecuted practitioner/deployment requirements are gates rather than invented
agreements to defer work.


## Final independent verdict and cleanup — 2026-11-10

[Independent review](artifacts/work-context-20261110/final-value-review.json): worthwhile inquiry
and supported improvement both **pass**. The question invited a concrete example and correction.
The reply added that the sheet records target quantity, a reported grade-change label check and an
unrecorded mismatch. The after account cites the new source, attributes its claims to Maya and
preserves the unresolved run-level question.

The verdict also flags two open precision findings: a follow-up should not assume Tuesday’s
mismatch occurred on Packing Line 2, and one attributed report should not be called a documented
procedure. The better next inquiry asks Noor which line/run was involved and whether a readiness
decision occurred, then compares the identified sheet, reconciliation and handover records.
No approved policy, universal rule, causal explanation or measured benefit was established.
These findings remain open quality requirements; a positive value verdict does not prove flawless
inquiries. No prompt/runtime change or extra model contact was made after this bounded review.

The full study used **8 CLI model contacts / 841,460 reported input tokens**, with zero unknown or
in-flight contacts. All three ledgers are closed; original stopped receipts remain unchanged.
[Final fresh-process, model-blocked reading](artifacts/work-context-20261110/final-value-review-cold.log)
passed before the reviewer ran. [Database retirement](artifacts/work-context-20261110/study-database-retirement.json)
checks exact OID 637446436, no active clients, successful retirement and final catalog absence.
Free space recorded at retirement: 29,105,246,208 bytes. No owned study database remains.

This demonstrates native mechanics and useful semantic improvement in one simulated employee
case. It does not qualify real employee elicitation, sustained reliability, scale or unreviewed
plant operation. Keep the precision findings visible in prospective pilot review; actual plant
sources, participants, environment, restore and support gates remain as described above.

Follow-on: [the two precision policy fixes and focused native regressions](inquiry-precision-20261110.md)
are now implemented. This preserves the study's original outputs and verdict; autonomous accuracy
of the changed prompts remains a separate unexecuted qualification.
