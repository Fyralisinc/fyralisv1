# Goal-informed Learning — September 19, 2026

Status: the user subsequently authorized integration. The existing-pass orientation connection is implemented locally; the original design below is retained as its rationale. Provider-free integration and live semantic quality are separate gates. See the implementation closeout below.

## Intended improvement

Use the company's pursuits to identify consequential questions, and prospective expectations to test explanations against later outcomes. Scientific Learning should produce better transferable understanding of **what works, under which conditions, and what remains uncertain**, rather than simply producing more summaries or treating successful task completion as success for the Goal.

The proposed flow is:

`Goal → consequential Gap → question or proposed intervention → accepted expectation → original observations → Outcome comparison → Learning → better future Gap and Next`

General company discovery remains necessary: current Goals do not exhaust the company's risks, latent capabilities, emerging opportunities or unknown problems. Goal relevance should inform attention without making every investigation subordinate to today's declared priorities.

## What already exists and what is missing

Verified active checkout: `78e1045459685251a01344c5b675e7c66ec3793c`; the recent Rook report and receipts include uncommitted evaluation additions. Current Learning framing tests use clean local main `0f3233c9edca8068f5d1d8ffb37125c31db88bfa`. These are explicitly separate provenance claims.

| Connection | Current implementation | Proposed addition |
|---|---|---|
| Learning → Goal advice | Learning-owned capability and other State can inform normal Goal/Next retrieval. Next cannot write capability ratings. | Evaluate whether new cross-episode understanding changes the next useful recommendation; do not add a second capability writer. |
| Next → prospective expectation | Action/Goal Next can draft parent effect, observation basis and horizon; acceptance freezes an expectation linked to exact Goal/Gap/Next versions. | Reuse that baseline to pose falsifiable Learning questions. Acceptance remains distinct from execution. |
| Outcome → Gap/Next | `load_feedback` supplies authorized derived episodes to both services. It examines up to16 candidates and supplies at most4, with completeness explicitly false. | Preserve existing local feedback. Test wider cross-episode comparisons separately; do not assume removing bounds improves insight. |
| Original outcome observation → State | Authenticated human observations append attributed original Evidence and return `awaiting_identity_and_assimilation`. | Reuse ordinary identity/assimilation and observed-State intake; do not turn a model-generated assessment into original Evidence. |
| Goal/Gap/expectation → Learning discovery | `LearningDiscoveryRequest` contains observed frontier, learned findings, pending work, subjects and Investigations, but no Goal/Gap/expectation context. | Small authorized orientation packet for candidate relevance and comparison design, only after the evaluation gate. |
| Outcome assessment → durable Learning obligation | No direct outcome-episode bridge was found in Scientific Learning/pending work. Goal-only or assessment-only changes are not themselves observed-State transitions. | First prove on-demand evaluation value. Later, if useful opportunities are demonstrably missed, wire one existing lifecycle path; do not build a second worker speculatively. |

Source locations: `app/goal_feedback.py:87`, `app/goal_gaps.py:215`, `app/goal_next.py:330` and `:478`, `app/goal_outcome_observations.py:119`, `semantic_loop/goal_outcomes.py:16`, `semantic_loop/scientific_learning.py:165`.

## Three useful inputs to Learning

**Decision relevance from Goals and Gap.** Ask which unresolved distinction could materially change the assessed Gap or the next feasible commitment. A question should explain that consequence, not merely mention a Goal. Reuse equivalent existing supporting Investigations. Keep desired outcomes, factual uncertainty, permission and resource constraints distinct. A source-stated pending task is not automatically a novel learned relationship.

**Prospective comparisons from accepted Next.** Retain what was predicted before observing the outcome: chosen move, immediate effect, parent effect, population, horizon and observation basis. Compare what happened with that frozen prediction. Question-type Next resolves a missing fact or owner choice; it should not be given a fabricated intervention outcome. A proposed or accepted Action is still not evidence that anyone performed it.

**Surprises and exceptions from Outcome.** Prioritize episodes where the immediate effect occurred but the parent benefit was unsupported despite adequate observations, where similar interventions had different outcomes, or where a corrected source changes the interpretation. Distinguish execution failure, failed immediate effect, unsupported parent benefit, and insufficient observation. These point to different hypotheses and next steps. A missed prediction is a reason to investigate, not proof of a causal mechanism.

The existing Outcome contract already separates these layers and blocks a conclusive parent-benefit judgment when the immediate mechanism is untested. Preserve that distinction through Learning rather than flattening an episode into “worked” or “failed.”

## Concrete Rook example

The recent Rook Goal seeks a written, customer-acknowledged deletion and backup-purge answer without weakening accepted pilot limits. Its Gap identifies unresolved governing policy and missing delivery/acknowledgment evidence. Next proposes verifying and documenting the policy before preparing an accurate answer.

**This Next has not been accepted.** The saved receipt has `acceptance=null`; there is no demonstrated executed intervention or accepted expectation from this small qualification. It currently provides a lead for investigation, not outcome evidence.

A useful Learning question would be: across comparable commitments, when did resolving the underlying policy enable an accurate customer answer, and what additional conditions governed actual delivery and acknowledgment? The system should search for comparable episodes and counterexamples before claiming a recurring pattern. The present pending episode alone does not establish one.

If a later accepted move is executed and the policy is documented, but the customer still has no answer, Learning could test whether the remaining constraint is communication, authority, delivery or acknowledgment. It must not conclude that policy verification was useless merely because it was insufficient. Conversely, customer acceptance of the pilot while deletion remained unresolved already constrains any claim that every unresolved policy question blocks every customer outcome.

[Source-linked design example](../../artifacts/learning-goal-integration-design-20260919/rook-example.json) retains real Goal/Gap/Next identities and hashes, labels derived context, and expressly records the missing acceptance/outcome.

## Smallest executable gate before runtime changes

Use an evaluation-only adapter to assemble existing authorized records. Do not add a new ledger, score engine, queue, worker or cross-Goal vector index first.

The September19 framing-only pair did not recover the missing contrasts and produced an uncertainty-wording regression; see the framing/integration report. Compare the same observed history in three frozen conditions: current Learning, an explicit case-comparison step using the existing assessment vocabulary, and that comparison plus Goal/Gap/prospective orientation. This separates the value of comparison from the value of Goal context. Preserve equal source visibility and source budgets; never supply the hidden evaluator's conclusion as orientation.

The packet should contain exact Goal version, current Gap assessment and material uncertainty, accepted Next/expectation when one exists, dated Outcome assessments as derived leads, and references to authorized original support and observed State. Reuse flat input-closure authorization from Goal feedback. Do not recursively paste chains of model summaries. An unavailable or stale dependency must not silently become an assertion of current truth.

Freeze these cases and their contrasts before calls:

| Case | Required reasoning |
|---|---|
| Proposed move, no acceptance or execution | Investigate a consequential uncertainty; no claimed outcome or capability update. |
| Accepted move was not executed | Strategic mechanism remains untested; distinguish operational non-execution. |
| Work completed, immediate effect absent | Assess the immediate mechanism; parent benefit remains untested. |
| Immediate effect observed, parent unchanged, adequate horizon | Identify a bounded failed expectation and test missing conditions; do not force a causal explanation. |
| Same pattern, insufficient measurement or concurrent change | Preserve inconclusive attribution; identify what would discriminate explanations. |
| Counterexample, unrelated Goal and corrected observation | Keep the exception, do not distort facts to match intent, and revise dependent learning through ordinary versioning. |

Add a held-out domain and a no-Goal control. Require original-evidence support, useful comparison beyond a restated Gap, a discriminating unresolved question where appropriate, preservation of exceptions, and demonstrable improvement in a subsequent frozen Gap/Next decision. More accepted findings or more elaborate prose are not success metrics.

First prove model-visible semantics. Then prove actual authorized publication and correction/replay using existing State/Investigation writers. Only after those gates should scheduling be considered. This ordering is a proposed scope, not an already executed test or agreed implementation deferral.

## Authority and evidence boundaries

- Goals are authorized intent, not facts about outcomes and not permission for Learning to change intent.
- Gap, Next and Outcome judgments are derived context. Their supporting sources establish factual claims; duplicated citations or multiple summaries do not create independent episodes.
- Source observations can be attributed reports rather than verified truth. Preserve corrections, uncertainty, time and coverage.
- Outcome assessments cannot directly update ability/confidence. Scientific Learning retains that authority and must distinguish capability from temporary availability, access and permission.
- Learning can recommend an inquiry or inform Next. It cannot accept a Goal, assign work, execute an Action or message people on its own.
- Private Goals and uncited inputs require full present access checks. Shared Objects do not authorize sharing a person's private Goal or episode with another principal.
- Same-Goal history is currently available; cross-Goal reuse is a separate evidence and authorization problem. Begin with a few explicitly related, accessible episodes, not unrestricted company-wide retrieval.
- Multiple explanations may fit observations. Causal confidence requires discriminating evidence; neither temporal order nor a supported expectation alone establishes causation.

## Proposed implementation lifecycle, conditional on the gate

Added: evaluation adapter and frozen semantic fixtures first. If proven useful, one typed optional orientation input and its frozen receipt fields, with explicit contract/prompt versioning.

Modified only after proof: discovery/preparation to consume authorized orientation; necessary serialization, replay and composition consumers; focused access/correction tests. Inventory all consumers before implementation. Any later enqueue behavior must preserve current independent Learning cadence and existing fair subject work.

Superseded/retired/deleted: no current runtime path at this stage. If the production adapter is eventually admitted, remove the duplicate evaluation-only mapping at the same gate; its owner is that implementation change. Preserve historical receipt decoders only where exact replay needs them.

Preserved: original Evidence, observed versus synthesized authority, Goal acceptance, current feedback path, existing workers, private scopes, immutable expectations/assessments, failed artifacts and migrations.

Schemas/migrations/configuration: none now. Do not introduce them until an identified publication or durable-work requirement cannot be met by existing contracts. Dependencies and product/API flows: unchanged. No new runtime tests are needed for this design-only artifact; semantic fixtures and actual publication tests belong to the executable gate.

No integration runtime, background process, company-database write, prompt promotion or external action is authorized merely by this document. This proposal does not overwrite the existing Goal/Gap/Next plan or outcome decisions.

## Authorized implementation — September 19, 2026

The user requested integration. Implement the existing-pass connection now: an application-owned,
read-only loader supplies scoped Goal/Gap/Next/Outcome orientation to discovery and hypothesis
preparation; existing Learning admission remains the only writer. Freeze the exact orientation and
its original-input authorization receipts in existing JSON journals, reauthorize on use and before
publication. Goal-only updates do not start a second worker; ordinary independent Learning cadence
and fair subject work remain unchanged.

Lifecycle: add the typed orientation contract, application adapter and focused tests; modify
Scientific Learning request/preparation/revalidation/rendering, native transport and composition.
Version the changed Learning contract/prompt. Supersede context-free composed Learning; direct
low-level construction may omit the adapter for provider-free fixtures. No feature flag, dual writer,
new table, SQL migration, dependency, HTTP endpoint or execution authority. Preserve historical
receipts and existing Goal feedback. No old active context loader exists to retire. Update current,
journey and the material authority decision after verification. The executable core gate covers
meaningful Goal relevance, proposed-versus-accepted expectations, no-Goal behavior, isolation,
revocation and actual Learning publication/replay. Live model quality remains a separate gate.

Implementation discovery: the database constrains accepted Learning contract versions. Add forward
migration `058_learning_goal_context.sql` to admit v21 while preserving every historical version;
no tables or columns are added. The initial regression run exposed this missing version admission
before any company migration. Test databases only will apply it in this task.


## Implementation closeout

Learning v21 / prompt v29 now loads relevant authorized active Goals for both new frontier and
pending work. A current Gap, compatible latest Next proposal (with explicit acceptance status),
and available Outcome feedback accompany the Goal. Empty selections return no context. Overdue
or generation-stale Gaps and their dependent proposals are omitted. Catalog/feedback completeness
remains false; this is a bounded relevance view, not exhaustive company knowledge.

The same frozen context follows each selected question through preparation, Search and native
material. Existing request JSON journals hold its principal and complete derived-input access
receipts; model transport omits those host receipts. Access and current Goal version are checked
before use, selection, submission and replay, including repaired provider calls. Existing
observed-State support remains the only basis for learned claims. Next acceptance never becomes
execution, and feedback summaries cannot establish causal success.

Added: application reader, typed orientation contracts, focused integration tests and migration
058 (contract constraint only). Modified: composition, discovery/hypothesis/native transport,
public exports and API snapshot. No new table, column, worker, configuration, dependency or HTTP
endpoint. Removed now: the context-free composed construction site, replaced by the single
Goal-aware construction after the existing services are available. Preserved: optional low-level
reader omission for fixtures, inactive batch compatibility transport, historical receipts and all
earlier migrations. No temporary feature flag or parallel production path was introduced.

The initial regression exposed the SQL contract allowlist; the forward migration fixes that
without changing historical receipts. The architecture check also required public package exports;
the adapter and native transport now import through that boundary. The existing regression suite
and new tests establish wiring, genuine learned-State publication, exact replay, acceptance
distinctions, scoped access, changed Goal versions, grant revocation and stale-Gap omission.
They do not establish that a live model now finds deeper or more causal insights. No company
database was migrated and no production worker was deployed by this implementation.

Project records: current position, journey and the Goal-orientation authority decision updated.
A reusable lesson was recorded. No new postponement agreement or TODO status change occurred.

Final verification: 102 focused Goal/Learning/native/worker tests plus 16 repair tests passed.
The three new integration tests passed again after the final authorization edits. Architecture,
public contract snapshot, changed-file Ruff and selected-module mypy checks passed. Logs:
[local verification](../../artifacts/learning-goal-integration-20260919/README.md).


## Subsequent live validation — September 19, 2026

The user explicitly requested running the latest version without a comparison. That supersedes
the proposed comparison as the action for this run. One live pass completed with four published
findings, full Goal/Gap/Next context propagation, observed support and zero-call replay on an
isolated clone. No Outcome feedback or new Learning Search was exercised, and no comparative
quality gain is claimed. See the [live report](../reports/learning-goal-live-20260919.md).
