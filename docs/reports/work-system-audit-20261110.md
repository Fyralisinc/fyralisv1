# Work: purpose, end-to-end audit and simplification — 2026-11-10

Audit begun 2026-11-10; closeout recorded 2026-11-11. The dated artifact directory is preserved.

## Conclusion

Work is supposed to turn a short company request into a completed, evidenced result, with less preparation and supervision from the person asking. It must find relevant company context, use permitted tools, keep going across interruptions, ask for a decision when necessary, and check what actually happened. Reusable methods should make later work easier. Keeping an outcome current and improving the method are additional commitments, not automatic consequences of completing one task.

The repository contains a substantial execution core, not merely a company-understanding product with an empty Work screen. The common executor, durable action journal, typed handoffs, correction paths, waits, source checking and bounded maintenance are worth preserving. A current provider-free native Ask-to-completion journey passed during this audit.

However, **Work is not ready to operate broadly**. There are reproducible authority and recovery defects, several ways eligible work can get stuck, a context-size dead end, and a gap between the broad product ambition and the tools/context available in the normal host. The authored-method path also cannot express a required mid-task human decision, despite the executor already supporting human waits. These are implementation and product-contract gaps, not just installation or qualification work.

The recommended direction is one small, explicit Work agreement over the existing engine: **the result wanted, the relevant context, the permitted actions, the evidence or person needed for acceptance, and the limits**. Let the model revise its approach within that agreement. Make a reusable method optional. Do not build another executor, separate company memory, general automation platform, or new approval layer around every action.

This is an audit and proposed direction. No runtime fixes, product redesign, new authority, paid calls, company API connections, deployment or paused-run resumption were performed.

## 1. What Work is meant to do

The governing requirements come from the [company harness plan](../plans/fyralis-company-harness-tools-execution-abilities-20261023.md), its [implementation specification](../plans/fyralis-company-harness-implementation-spec-20261023.md), [modular expansion](../plans/company-harness-modular-expansion-20261024.md), [conversational teaching](../plans/conversational-workflow-teaching-20261026.md), and the subsequent [shared Work repair](work-contract-repair-20261108.md). Current source and this audit's executed receipts take precedence over historical implementation claims.

The product contract has seven parts:

1. **Accept a real outcome.** A person can ask “prepare the audit packet and coordinate review,” rather than manually orchestrating each tool call. Ask, Goal and Request origins retain their actual identities and authority.
2. **Find and use company context.** Work should use the existing authorized knowledge system, original sources, current native identities and relevant prior practice. A document or tool result cannot grant permission.
3. **Execute and adapt.** The model can choose tools, interpret results and revise its plan. Trusted code determines what operations, accounts, resources, effects and spending are permitted.
4. **Keep responsibility across time.** A restart, corrected input, late response or recoverable uncertainty should not force the person to reconstruct the job. A human pause remains a pause.
5. **Prove the result.** “Completed” must be supported by the required checks or an explicitly required human decision, and by current evidence of external effects. A model saying it succeeded is insufficient.
6. **Reuse without overclaiming.** One successful attempt can inform a proposed method. It does not establish general reliability, standing authority or measured improvement. Ordinary authorized one-off work need not wait for a learned generalization or publish a reusable ability.
7. **Maintain or improve only when asked.** Keeping a report current needs a scope, freshness condition and end/review boundary. Improving a process requires actual adoption and comparable outcome measurements, not merely another generated proposal.

These distinctions are essential to both power and simplicity: tool = one operation; method = reusable guidance; Work = one attempt/commitment; maintenance = an expressly authorized mode of that Work.

## 2. Scope and evidence

Audit baseline: branch `codex/company-harness-20261023`, HEAD `48b73198f638170cd516170805cf8aa2ed9c3643`. The local remote-tracking ref matched; no remote fetch or remote-head claim was made. The checkout already contained 876 dirty/untracked status entries, including summarized directories. The source baseline records 118 relevant files; all 118 retained their hashes at closeout.

The audit traced the product entry points, preparation, authoring, executor, dispatcher, action persistence, result custody, waits/events, maintenance, method reuse, improvement, tool families and host/release wiring. It combined source review with existing native success gates and targeted adversarial reproductions. It is not exhaustive statement coverage, a live browser UX certification, autonomous-model qualification or production qualification.

Evidence is in [the artifact directory](artifacts/work-system-audit-20261110/):

| Evidence | Result | What it establishes |
|---|---|---|
| [Selected existing native gates](artifacts/work-system-audit-20261110/selected-native-gates.log) | 9 passed; 1 failed | Current successful mechanics for the selected journeys; maintained supplier-report gate did not complete. |
| [Native app journey result](artifacts/work-system-audit-20261110/native-api-journey/result.json) | Cases A/B/C completed; same method reused; saved readback passed | Actual native app API selection, typed binding, correction, execution and recovery, using controlled models/provider simulators. No physical provider contacts; no company APIs. |
| [Final audit probes](artifacts/work-system-audit-20261110/audit-probes-final.log), [source](artifacts/work-system-audit-20261110/test_audit_probes.py), [JUnit](artifacts/work-system-audit-20261110/audit-probes-final.xml) | 8 reproductions passed | The assertions intentionally prove the faulty behavior or capability limitation still exists. These are not green acceptance tests for a fixed system. |
| [WorkReceipt probe](artifacts/work-system-audit-20261110/WorkReceiptAudit20261110.tsx), [log](artifacts/work-system-audit-20261110/ui-probe.log) | 1 reproduction passed | Actual React component loses control-command identity after a simulated committed response is lost. Native API is mocked; this is not a browser/native integration result. |
| [Maintenance diagnostic](artifacts/work-system-audit-20261110/maintenance-diagnostic.log), [native rows](artifacts/work-system-audit-20261110/maintenance-diagnostic.json) | Existing failure reproduced and localized | `table.reconcile` cannot import `openpyxl`: `OSError: [Errno 81] Need authenticator`. The initial report never becomes ready. This is an environment/dependency failure, not evidence of a maintenance algorithm defect. |
| [Source preservation](artifacts/work-system-audit-20261110/source-preservation.json), [DB before](artifacts/work-system-audit-20261110/database-before.json), [DB after](artifacts/work-system-audit-20261110/database-after.json) | Source unchanged; same 35 database names/OIDs | No retained audit database or changed original database identity. Database contents were not globally diffed. |

Existing successful gates exercised native wait/reply/restart/completion; uncertain-write reconciliation without repost; cancellation fencing; wrong reply followed by corrected reply and worker continuation; atomic inbox/Work rollback and recovery; finite follow-up and late reply; sourced improvement; and authored repository-trial correction. See the [rerun instructions](artifacts/work-system-audit-20261110/README.md) for exact targets.

Prior live reports remain useful but bounded evidence: [Slack/Jira app qualification](slack-jira-app-qualification-20261107.md) used real models with simulated company APIs; [unseen app qualification](unseen-app-qualification-20261107.md) exposed binding failures; [the repair](work-contract-repair-20261108.md) subsequently proved native corrected paths without current autonomous-model qualification. The [unfamiliar-work report](unfamiliar-work-completion-20261106.md) covers particular controlled local tasks. None establishes general company-work reliability.

## 3. End-to-end architecture and coverage

The intended common path is:

```text
Ask / Goal / Request
  → current native context and authorized preparation
  → selected method OR reviewed one-off proposal
  → one WorkService / durable WorkFrame
  → model plan and next decision
  → typed handoff + current grant/resource checks
  → one dispatcher / durable action journal
  → result + source labels + verification evidence
  → continue, wait, request a decision, or complete
  → optional method reuse / authorized maintenance / measured improvement
```

| Boundary | Owning paths | Current audit coverage and remaining gap |
|---|---|---|
| Entry and origin | `product/conversation.py`, `product/goal_work.py`, `app/capability_request_work.py`, `app/compose.py` | Shared service wiring and origin pins source-reviewed. Ask path freshly exercised. This audit did not freshly execute every Goal/Request branch. |
| Native preparation | `app/preparation.py`, `execution/preparation.py`, `app/company_work_grounding.py` | Typed slots, issued references, caller authority and correction inspected; native binding journey passed. Legacy producers remain (section 6). |
| Method selection and authoring | `app/workflow_authoring.py`, `execution/workflow_authoring.py`, provider authoring models | Native selection/binding/correction and repository trial passed with controlled semantics. F6 limits mid-task decisions. Autonomous unfamiliar planning not requalified. |
| Plan and execute | `execution/contracts.py`, `runner.py`, `handoffs.py` | Plan revision, budgets, typed predecessors and exact checks inspected. F3 demonstrates a valid result can make continuation impossible. |
| Work durability and control | `execution/service.py`, `store.py`, `product/work.py` | Restart/cancel/reconcile tests passed on selected paths. F1 and F5 show important alternative paths do not preserve the same invariants. |
| Tool admission and effects | `tools/dispatch.py`, `actions.py`, `contracts.py` | Current grants, resources, output contracts, intent identity and readback inspected/exercised. F4 lacks definitive negative settlement. |
| Result authorization/currentness | service readers; dispatcher `reauthorize`/`result_current`; artifact source readers | Normal fresh authorization and source invalidation exist. F1 bypasses native-input authorization on control responses; F5 loses result restrictions after recovery. Currentness also depends on adapter callbacks. |
| Worker and discovery | `execution/worker.py`, Work list projection | F2/F7 reproduce eligible Work hidden or starved by skipped rows. |
| Replies and follow-up | `execution/events.py`, provider inbox/reply correlation, event migrations | Native identity, atomic recovery, correction and finite follow-up passed. F8 exposes retry starvation. Normal reviewed-host external ingress remains unwired. |
| Maintained Work | `execution/conditions.py`, maintenance branches in service/installation | Source invalidation, dependent-result propagation and repair bounds inspected. Fresh maintained-report gate blocked by dependency load failure. No live freshness or sustained operation claim. |
| Artifacts and formats | `app/work_artifacts.py`, `connectors/operations/local_formats.py`, artifact/qualification tools | Local artifact operations are installed; native journeys exercise selected operations. Not all file types/dependencies exercised. Spreadsheet failure is retained. |
| Repository work | `connectors/operations/repository.py` | Controlled authored repo journey passed. Installed checks are syntax/JSON/diff checks, not arbitrary project test execution. |
| External/MCP operations | `connectors/operations/company.py`, MCP bridge | Slack/Jira adapter implementations exist, as do pinned MCP admission checks. Normal host does not register the Slack/Jira bindings. Simulated journeys do not prove live accounts. |
| Building tools | `tools/building.py`, bounded Wasm/computation implementations | Source reviewed. Current generated-tool examples are bounded declarative/numeric tools, not general self-extension into arbitrary environments. No fresh generated-tool gate run. |
| Demonstration, save and reuse | `app/demonstrations.py`, authoring publication, `app/workflow_qualification.py`, execution bindings | Native same-method reuse passed. Independent configured qualification remains narrower than general useful-method learning. |
| Improvement | `app/improvement.py`, `execution/improvement.py` | Sourced improvement gate passed. Adoption and measurement remain distinct from trial completion; no autonomous process-improvement claim. |
| UI and recovery | `WorkHub.tsx`, `WorkflowReview.tsx`, `WorkReceipt.tsx`, API client | Source review plus F9 component interaction. No fresh full-browser/visual/accessibility verdict. |
| Installed host and release | `company_work_installation.py`, `scripts/company_work_preview.py`, `scripts/serve_company_preview.py` | Default local modules, finite worker, policy configuration and verified-release activation rejection inspected. General enabled multi-person production Work is not delivered by the read-only verified release. |

## 4. Reproduced findings

### F1 — High: control responses can release a source that ordinary reads deny

**Requirement:** Every response containing Work inputs/results must honor current source authorization. Stopping work should remain possible without disclosing revoked content.

**Paths/root cause:** `execution/service.py:224` checks native inputs and completed outputs in `_authorized_frame`. `read` uses it. The cancel/resume/reply/steer branch at `service.py:320–421` returns `store.command`'s full frame without that check. A successful mutation or replay is also a read boundary.

**Executed proof:** F1 submits a Work input, successfully reads it, revokes its native source authorization and observes GET 403. A cancel POST still returns 200 with the exact denied source content. The next GET remains 403. This traverses `ProductWorkHttpApp`, service and PostgreSQL storage.

**Smallest correction/acceptance:** Centralize the permitted control response projection and freshly authorize every returned detail, including replay. Retain a minimal cancellation acknowledgement when full source access is lost. Prove revoked native input and completed-result cases, both fresh/replayed commands, then restored access to the original permitted receipt. Do not merely prohibit cancellation.

### F5 — High: operator reconciliation drops result restrictions before later actions

**Requirement:** A recovered result carries the same access/destination restrictions as an ordinary successful result.

**Paths/root cause:** `execution/runner.py:397` merges a completed result's `access` label into `frame.labels`. The operator reconciliation update in `execution/service.py:350` only changes results/pending/phase. Later dispatch trusts `frame.labels` for information-flow restrictions.

**Executed proof:** With the same local adapter, ordinary completion of a private operation causes a later public write to be rejected (`destination_denied`). If the private operation loses its acknowledgement, operator reconciliation returns the private-labelled result but leaves frame labels empty. After explicit resume, the identical public write succeeds. Real Work/action/dispatcher/store boundaries are exercised; no real private data or external account was used.

**Smallest correction/acceptance:** Make all result-settlement paths preserve the same result, provenance and label update. Prove normal dispatch, restart reconciliation and operator reconciliation produce equivalent restrictions; private-to-public remains blocked while an authorized destination completes. Preserve original action identity and no-repost behavior.

### F2 / F7 / F8 — Reliability: skipped items can hide or indefinitely block eligible work

**Requirement:** Bounded scanning must not confuse “the first rows could not be used” with “no eligible work exists.” It must not regain authority, restart paused work or discard pending evidence to make progress.

**Three independently reproduced paths:**

- **F2, `service.py:238–294`:** Work listing fetches at most 100 rows, then filters by current native read authorization. With 100 denied rows before one readable row, the response is empty with `next_cursor=None`. The readable item cannot be discovered through this pagination sequence.
- **F7, `worker.py:24–56`:** The worker selects the oldest bounded prefix before resolving principals. An unresolved principal stays at the front. Repeated limit-one polls never execute a later eligible item. The normal finite host uses limit one, making this a practical host-composition risk.
- **F8, `events.py:305–318`:** Pending-event replay always selects the oldest prefix. An unmatchable earlier event occupies each poll while a later reply has become matchable. Two bounded polls fail to deliver it; exact replay of that later reply succeeds.

**Existing lesson:** `wake_due` and `test_deferred_followup_does_not_starve_later_eligible_work_at_poll_limit` already address a related skipped-prefix problem. The invariant has not been carried across sibling queue/list boundaries.

**Smallest correction/acceptance:** Use appropriate bounded scan continuation, fair selection or deferred retry at each owner. Keep candidate/scanned progress separate from returned/executed count. Add the same successful-later-item invariant to all three affected paths, with hidden data remaining hidden, revoked actors staying inactive, pending events retained, and no unbounded polling.

### F3 — Reliability/capacity: an accepted tool result can permanently block the next step

**Requirement:** Admitted results must remain usable by the continuing Work, within a bounded context and budget.

**Paths/root cause:** `tools/dispatch.py:412` permits serialized results up to 1,048,576 bytes. `runner.py:107–137` serializes the entire accumulated WorkFrame plus tool schemas and rejects it above 262,144 bytes. No selected working-context projection or result paging is used there. Merely resuming retains the oversized history.

**Executed proof:** A valid 270 KB result is accepted and recorded. The following step enters `needs_attention` before the model is called. The local model-reservation count increases from one to two despite no second contact. This is a local counter observation, not a claim of provider billing.

**Smallest correction/acceptance:** Keep original full receipts durable, but give the model a bounded current working view with authorized references and bounded reads of larger results. Check fit before consuming a contact reservation where possible. Prove completion after a large result and after many smaller results, including handoff/source identity, restart and revoked-source checks. Raising the cap alone postpones the failure.

**Related source-only scaling concern:** Full frames contain growing results, messages and plan history, and are appended to Work events. This can duplicate history across transitions. No large-history latency or storage benchmark was run; do not claim a measured production slowdown. Do not redesign storage before the bounded-context core is demonstrated.

### F4 — Reliability: authoritative “did not happen” cannot settle an uncertain action

**Requirement:** Unknown external outcomes must be reconciled without blind retry. Authoritative proof that no effect occurred must permit a terminal known-failed outcome and explicitly linked correction.

**Paths/root cause:** `tools/actions.py:200–245` accepts reconciliation as an output contract or `None`. An output confirms success; `None` leaves uncertainty. There is no supported typed negative settlement. The legal state graph includes failed settlement, but this path cannot express it.

**Executed proof:** An adapter times out, then reports an authoritative known-no-effect status through `ToolRejected`. Dispatcher reconciliation leaves the action uncertain and a linked corrective command fails with `action_conflict`.

**Smallest correction/acceptance:** Add the smallest explicit reconciliation result that distinguishes confirmed output, authoritatively no effect and still unknown. Only qualified adapter evidence may settle no-effect. Prove restart, identity retention, successful linked correction, and continued prohibition on retry when absence is ambiguous. A generic timeout or 404 is not automatically negative proof.

### F6 — Capability gap: authored methods cannot require a decision during execution

**Requirement:** “Prepare the result, have the named person review it, then deliver if approved” must be expressible without deciding approval before the result exists.

**Paths/root cause:** The execution model and native reply controls support exact human-decision waits. Nevertheless, `execution/workflow_authoring.py:697–706` rejects every material rule with `enforcement="human_decision"`, instructing the author to resolve it before trial. The teaching plan explicitly includes human-decision waits as an enforcement option.

**Executed proof:** A valid authored-method fixture compiles. Giving its rule human-decision enforcement causes `human_decision_required` rejection. This is safe rejection of an unsupported contract, not an authority bypass. Model-chosen runtime waits exist; the missing piece is a required, compiled human gate.

**Smallest correction/acceptance:** Bind the reviewed rule to an exact native wait/decision contract. Prove useful work before the wait, correct-person/current-result approval, continuation afterwards, and denial/expiry/stale-result behavior. A decision about one result must not silently become reusable approval for future results.

### F9 — Reliability: the Work receipt UI retries a lost response with a new identity

**Requirement:** A retry of the same uncertain user command must first recover or replay that exact command, not create a second intent.

**Paths/root cause:** `web/src/app/WorkReceipt.tsx:104–135` creates a fresh UUID per click and retains no exact pending control payload. After an uncertain response it refreshes the Work; retrying uses a new command and the newer version. Native idempotence cannot deduplicate different command IDs. Other authoring/tool surfaces already retain pending command identity.

**Executed proof:** The real component sends a steer command; the mocked API commits it then loses the response. Refresh and retry send a different command ID with version eight and append the direction twice. This proves control identity loss and repeated steering, not duplicate external writes or complete browser behavior.

**Smallest correction/acceptance:** Retain the exact pending payload until native read/replay resolves it, bound to the same person and Work. Prove committed-lost-response recovery, truly uncommitted retry, stale-version correction, remount and identity change, without losing private writing or silently repeating intent.

## 5. Capability and operating gaps beyond the reproduced findings

### Company understanding is not yet a general Work tool

Work receives pinned capability, Goal/Request and evidence context; it is not context-free. But the normal installation mainly exposes local files/artifacts and optional repository operations. The evidence reader in `app/tool_bindings.py` requires known issued IDs and has no caller in the inspected production source/scripts. No general company search/history/source-discovery binding is registered by the normal reviewed host.

Authoring's `_request` constructs context from the authenticated instruction, corrections, installed components/tools and explicitly selected examples. `begin` scans the first 100 artifact index entries per workspace for filename mentions. These are useful bounded conveniences; they are not a general ability to investigate the company while executing.

**Consequence:** The system can understand a company elsewhere, but Work still depends heavily on someone or a preparation path supplying the right context in advance. The next integration should wrap the existing authorized company readers/searchers as Work tools, preserving native identities and source authority. It should not create a second memory store or dump the entire company into a prompt.

### Installed tool breadth is substantially narrower than the intended work breadth

The normal reviewed host wires local file/table/document tools and optional repository operations. Slack/Jira HTTP adapters and the MCP bridge exist, but adapter code is not the same as installed accounts, granted actions, reply ingestion and qualified recovery. In inspected `src`/`scripts`, Slack/Jira binding factories have definitions but no normal-host registration.

General browser work, email/calendar, cloud-document editing and an execution environment for arbitrary project checks are not supplied by this host. `repository.check` runs Python syntax, JSON decoding and diff whitespace checks; it does not establish that a changed application works. Bounded generated-tool/computation examples do not fill those gaps automatically.

**Recommendation:** Add only the tool families needed for representative company outcomes, with current scope, receipt and recovery contracts. Existing qualified adapters/MCP can supply operations. Do not add a universal permissive escape hatch or activate every provider at once.

### Doing a task and proving a reusable method are too closely coupled in the general authoring route

One-off trials can run without publishing a canonical reusable capability; that separation already exists and should be preserved. However, novel tasks still depend on the authoring schema/compiler, available execution bindings and installed verification profiles. A materially useful but variable result is harder to express than a narrow deterministic transformation.

The normal `WorkflowQualificationReader` requires installed source labels for the exact method digest, independent cases, and exact expected full artifact content. That is meaningful proof for supported deterministic methods. It is not a general way to qualify research, writing, negotiation or other variable business results.

**Recommendation:** Keep objective mechanical checks and independent evidence. Add explicitly scoped human acceptance where the result requires judgment. Separate “saved guidance/example,” “a method independently qualified for this scope,” and “standing authority to use it.” Do not force every one-off through reusable-method qualification, and do not replace qualification with model self-grading. These are product recommendations, not an approved new schema or implementation plan.

### Continuation machinery exists; normal operating wiring is incomplete

The common service supports waits, provider-event correlation, finite follow-up, source observations and maintained outcomes. The reviewed host starts only a finite worker when explicitly configured, uses local/repository modules, and does not install general company-event ingress/reply polling. Condition probes are optional and default empty. Without the appropriate host wiring, implemented event and maintenance services do not create a functioning ongoing company operator.

The verified team release intentionally rejects Work/model/company-write activation flags. Its individual access/read-only checks must not be described as enabled Work qualification. An enabled multi-person host needs its own scoped source-bound proof and authority, not a bypass of that release restriction.

### Current live evidence is insufficient for the broader claim

This audit makes no new model calls. The repaired native API journey now works with controlled decisions, but that does not show an autonomous model can repeatedly select the right context, bind inputs, recover expected mistakes and deliver useful unfamiliar work. Actual users accepting results, live external effects/readback, sustained operation, concurrency/scale and cost/latency remain separate gates. The failed spreadsheet dependency check additionally leaves this environment's maintained-report workflow unqualified.

## 6. What to preserve and what to simplify

**Preserve:** one native Work service and dispatcher; durable effect intent/identity; current grants and resource restrictions; typed predecessor references; original receipts and attributed evidence; bounded spending/time; cancellation fencing and human pauses; currentness checks; native Goal/Request identity; independent verification; separation of reuse, standing authority, adoption and improvement.

**Simplify the user contract:** “Here is the result I want, the boundaries, and how we will know it is done.” The system should fill relevant context and propose the approach. Ask the person only for genuinely missing information, a required decision or a concrete expansion of authority. The working plan may change without redefining the outcome or limits.

**Simplify implementation at existing owners:** use the same authorized projection for every response carrying Work details; the same result settlement semantics for normal and recovered execution; the same bounded-progress invariant across queues; and one bounded working context over durable records. This addresses observed divergence without creating a general framework for hypothetical cases.

**Treat reusable methods as optional guidance over the same executor.** A method should reduce repeated explanation, not become a second workflow engine or a prerequisite for ordinary authorized work. A human decision gate should reuse native waits. A company search tool should reuse native readers. General task execution should not wait for the method-learning subsystem to finish.

**Retire compatibility deliberately.** The existing [TODO](../learnings/todo.md) names the harness integrator as owner of remaining WorkTemplate/WorkPreparer, non-installed Request fallback, Python Goal launch and old Alpen-review adapters. The current source still contains compatibility branches. Migrate each actual producer to common preparation and prove its current successful/corrected flow plus saved-history/replay before deleting the writer. Preserve codecs needed by historical receipts. This audit does not authorize deleting them or claim all are currently exercised by the normal host.

No additional registries, schedulers, background agents, schemas, feature flags or dual-write paths are required by the audit itself. Any later implementation should identify precisely what is added, changed, superseded and retired before editing. No runtime item was removed now.

## 7. Recommended order and acceptance gates

1. **Close the authority defects first: F1 and F5.** Prove ordinary reads, controls/replays and every recovery path share the same current authorization and data-flow restrictions. Preserve safe stopping and successful authorized continuation.
2. **Make work reliably finish: F2/F3/F4/F7/F8/F9.** Preserve exact command identity, settle both positive and authoritative negative outcomes, make eligible later items progress, and continue through large results. Add shared lessons to the actual affected owners' executable gates, not another rejection-only suite.
3. **Connect Work to company knowledge.** Prove a short task discovers the right current sources without manual source-ID assembly, uses them through native authorization, and revises or stops appropriately after a source changes or access is revoked.
4. **Make ordinary one-offs and required human decisions first-class.** Use the existing executor, dynamic plan and native waits. Demonstrate a useful novel task without requiring reusable publication, then a result-dependent decision and permitted continuation.
5. **Install a small practical set of operations and continuation wiring.** Choose real end-to-end outcomes that cover research/preparation, an external action and a delayed response. Qualify each adapter's actual effect/readback/uncertainty behavior before treating it as available.
6. **Qualify the experience, then reuse and maintenance.** Re-run current autonomous unfamiliar-task cases under explicitly authorized bounded calls only after source-bound native gates pass. Prove real human usefulness/acceptance and honest failure handling. Then prove transfer to a different case, maintained freshness over changes, and any claimed improvement with adoption/measurements.

The minimum persuasive whole-system demonstration should include all of these, with current sources and preserved receipts:

| Scenario | Required success and correction |
|---|---|
| Short novel task | Discover needed company context; choose permitted tools; correct a wrong input from actionable feedback; deliver a useful checked result without pre-publishing a method. |
| Human decision | Prepare the actual result; wait for the exact authorized decision; survive restart; reject wrong/stale replies; accept a valid correction and finish. |
| External uncertainty | Lose a reply after an effect and confirm without repost; separately establish authoritative no-effect, settle failure and complete an explicit linked correction. |
| Revocation and restoration | All detail-bearing read/control/replay paths suppress revoked content; cancellation remains possible; restored authority returns the original permitted records. |
| Information flow | Normal and recovered private results equally prevent an unapproved public destination while permitting the approved destination. |
| Busy/blocked queues | Later eligible Work and replies progress past inaccessible/unmatchable entries within bounded polling, without reopening paused/revoked work. |
| Longer work | Large outputs and accumulated history remain readable by reference; restart continues under the original bounds; no arbitrary cap increase substitutes for the proof. |
| Reuse and maintenance | A different case uses the saved method correctly; changed sources trigger only warranted bounded repair; approval and end/review boundaries remain; the actual dependency/tool chain works. |

Passing these native gates does not itself authorize paid qualification or production operation. No percentages of “done” or guarantees of zero mistakes are justified by the evidence.

## 8. Changes, preservation and remaining limitations

Added this report, focused reproduction/diagnostic artifacts, current native receipts and concise current/journey pointers. No production source, migration, runtime config, policy, frontend implementation or existing test was changed. The temporary React probe was removed from `web/src/app` after execution; its source remains in the audit bundle. No proposed repair is implemented.

Tests used existing fixtures to create empty isolated synthetic databases, never copies of company databases. Fixture cleanup checked exact owned OIDs and zero clients before drop, then absence. Final catalog equals the original 35 name/OID pairs, with no retained owned audit database. Free space at final catalog check was approximately 22.17 GiB. Original source hashes, databases, receipts, work/requests, allowances and pauses were preserved; there was no physical provider call, live company API connection, deployment, commit or push.

The report records findings and recommendations, not acceptance of an architectural change or an agreement to defer work. `decisions.md`, `todo.md` and `learnings.md` therefore receive no new speculative entries. The recurring queue invariant and its existing incident are recorded here with executable reproductions; later fixes should carry that lesson into maintained acceptance tests.

Open proof boundaries: autonomous model behavior after current repairs; actual external provider operations; full browser interaction/accessibility; every Goal/Request origin; all file formats and environment dependencies; generated-tool generality; real human usefulness/adoption; large-history/concurrency performance; sustained maintained outcomes; enabled multi-person hosting and production operation.
