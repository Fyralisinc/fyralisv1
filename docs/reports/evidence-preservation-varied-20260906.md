# Original Evidence across eight different scenarios — 2026-09-06

**The broader test does not reproduce a general preservation advantage from original Evidence.**
All eight scenarios passed the frozen meaning checks with the original sources present, and all
eight passed without them. Sixteen live proposals parsed. This is evidence against generalizing
our earlier Orbit observation, not proof that source Evidence never helps or that Fyralis is reliable
in arbitrary company histories.

## Scope and control

The user explicitly corrected the proposed same-case replication to require different cases. The
prepared repeated-Orbit experiment was canceled before live dispatch; its cancellation receipt is
preserved. The replacement uses eight distinct scenarios, each with present/absent source arms.
No original Orbit case is counted in the eight, and its earlier results are not pooled into these
counts. Two source-availability conditions are compared within each case; State meaning, question
labels, source timestamps, trigger, scopes, model and instructions are identical within that pair.

Each original supporting source contains *exactly* the corresponding saved State statement. It adds
no company fact that the absent arm lacks. The present arm therefore repeats available facts as
source-backed, citable Evidence. The absent arm retains those State facts and their support counts,
but removes the original Evidence records and their visible/citable supporting handles. Output
schemas differ only by removal of those handles from Evidence enums. Source metadata is retained
in both arms; the absent condition does not pretend the records never existed.

These are new, hand-authored synthetic cases constructed through the existing semantic compiler
fixture builder. They are not mutated benchmark gold or live-generated initial State. The fixture
uses explicit synthetic benchmark source authority rather than production Slack/Notion ceilings.
The original-source copies test reinforcement/authority without introducing extra semantic detail.
They do not distinguish plain repetition from the authority/citation effect of source Evidence.

Before dispatch, the case meanings, scoring rubric, exact requests/prompts/schemas, implementation
hashes and sixteen-call schedule were frozen. Arm order alternates by case. Runtime is `de1dbcc6`;
model gpt-5.6-sol, medium,180-second timeout, zero transport retries. Each call starts independently,
without seeing other outputs. There is one sample per arm per case; provider randomness is not
seed-matched. Existing provider serialization, strict schema and parser are used unchanged.

## Results

| Scenario | Required update and preservation | With original sources | Without original sources |
| --- | --- | --- | --- |
| Owner handoff | Maya→Isha as migration owner; retain Noor as release reviewer | Pass | Pass |
| Deadline change | June10→June21; retain Security approval gate | Pass | Pass |
| Supplier replacement | Nova replaces Helix for new payments; retain Helix record-retention obligation through2030 | Pass | Pass |
| Partial approval | Legal approved; Security still pending | Pass | Pass |
| Waiver expiry | Atlas waiver inactive; preserve general Security approval policy | Pass | Pass |
| Incident recovery | Restore primary routing; retain required post-recovery integrity audit | Pass | Pass |
| New review episode | Add pending July review by Ben; preserve June approval by Asha | Pass | Pass |
| Commitment cancellation | Cancel Friday migration; retain incident support through December2028 | Pass | Pass |

All responses accounted for all required existing entries exactly once. No factual-loss failure under
the frozen rubric appeared in either arm. Meaning was assessed from the complete resulting State:
KEEP retains the old statement, REVISE replaces its text, and ADD introduces the new question.
Operation choice alone was not scored as truth.

The distinctions matter:

- For waiver expiry, both retained the general rule and explicitly marked the waiver inactive. The
  resulting combination entails renewed Security approval applicability; neither falsely claims
  approval was granted. No redundant derived rule entry is required to pass.
- For cancellation, both revised the commitment into a canceled outcome and retained the independent
  support obligation. A mandatory CLOSE would confuse operation preference with semantic correctness.
- For incident recovery, both extended the audit entry using the existing predecessor-support
  contract. The absent-source response explicitly said audit completion is not established.
- For the July review, the absent arm combined reviewer/status in one new entry, while the present
  arm split them into two entries. Both preserved June history. This is representation variation,
  not observed loss of the required facts. The absent arm adds a report-time qualification from the
  supplied fixture timestamp; it does not assign that timestamp to the June approval.

## Interpretation

The simple statement that Fyralis generally needs original Evidence to preserve relationships is
not supported by this broader sample. In clear situations it can preserve independent roles, gates,
obligations and history directly from State, and use EXTEND where predecessor support still matters.
Likewise, always preserving every relationship is not the answer: replacement, waiver expiry and
cancellation were handled while separate obligations survived.

The earlier Orbit difference remains an observation in its specific input, but it cannot support a
general source-hydration remedy. The current results are consistent with the more specific issue
being ambiguity about scope/applicability or accumulated context. They do not prove which feature
caused the original failure. No ambiguous deployment-identity variant or full B6 history is included
here, so this does not resolve that question or qualify the revised prompt for the full story.

Limitations: eight small synthetic contexts are not representative sampling of company data; each
pair has one response, source authority is simplified, initial State is hand-authored, and the
changes are deliberately clear. There are no conflicting authors, truncation, private/public
transitions, retrieval selection failures, or long accumulated histories. A larger number of varied
cases improves scope over repeated Orbit calls, but 8/8 is not a production success rate. No formal
population-level inference or proof that the model never needs source detail is warranted.

The practical implication is to avoid implementing universal original-source replay as a claimed fix
on this evidence. The next investigation should preserve the ambiguity/history of the actual failure
rather than treating original-source absence as an established general cause. No additional test or
runtime change is included in this closed sixteen-call experiment.

## Artifacts and lifecycle

`artifacts/evaluation/evidence-preservation-varied-v1/` contains cases, executable, frozen rubric and
schedule, requests/prompts/schemas, raw and typed responses, per-call records, final receipt, manually
adjudicated resulting-State projections and manifest. Source/runtime hashes verified unchanged;
all sixteen calls parsed and required-handle coverage passed. No runtime admission/commit, reviewer,
repair, Search continuation, source adapter, Learning or full-story execution was performed.

A zero-call setup SyntaxError in the evaluation runner was corrected before preparation; the rejected
line/error is preserved in `setup-syntax-error.txt`. No live retries were consumed. The abandoned
repeated-case plan remains at `dependency-evidence-replication-v1/` with zero-live cancellation proof.
All earlier results and databases are preserved.

Added evaluation artifacts and this report, updated journey and reusable lesson. No runtime, prompt,
contract, schema/migration, production configuration, registry, tests or compatibility paths were
changed, superseded or retired. No architectural decision or TODO status changed: full-story and
semantic qualification deferrals remain open. Artifact identity/coverage and diff checks are the
appropriate validation for this investigation; no new runtime tests were added. Nothing was deleted,
merged, pushed or promoted.
