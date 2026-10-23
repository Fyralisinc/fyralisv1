# Fyralis Learning: complete investigation, repair history, and independent-review report

**Prepared:** September 22, 2026. **Scope:** the September 19–22 Learning investigation and its preceding problem framing. **Status:** the central product outcome remains unresolved.

This is one self-contained report. It explains the architecture, tests, repairs, mistakes, competing explanations, and current position without requiring the reader to open other reports. Complete primary source and output excerpts appear near the end. File names and receipt locations are retained for optional forensic verification; they are not substitutes for the explanation here.

This consolidation does not rerun experiments or independently rescore every historical output. Earlier chronology is drawn from contemporaneous project records; the latest exact source, Search arguments and checkpoint are extracted from the recorded native journal. No hidden model reasoning is available. Model-specific results belong to their frozen runtimes and inputs, not automatically to today's changing checkout.


## 1. The problem we were actually trying to solve

The user wants Learning to develop deeply connected company understanding autonomously: identify questions worth asking, connect evidence across time, discover consequential dependencies, distinguish mechanisms from coincidences, revise an account as evidence arrives, and retain insights useful enough to surprise an informed founder.

The user repeatedly redirected the investigation away from token savings, infrastructure completion and test counts. These can support the objective, but none is a substitute for it. A system that retrieves many documents, publishes valid findings or stores an inquiry correctly may still understand the company shallowly.

Our current strongest observation is narrower than the whole product goal. In a known infrastructure shutdown case, a native Learning session received an explicit explanation of why removing nodes initially failed. Its account retained the shutdown action, storage-retention rationale and later configuration repair, but omitted the dependency that made the action necessary. The source said ongoing controller demand made the autoscaler recreate capacity; pausing that demand let capacity remain at zero.

That is an explanatory omission after delivery. Calling it “selective synthesis” describes the symptom; it does not establish its internal cause. Some fresh diagnostic sessions explain the same mechanism correctly. No tested intervention has yet demonstrated a repeatable causal remedy in the native workflow followed by untouched-case transfer.

There are important successes: genuine retrieval defects were repaired; inquiry survival and resumption improved; native persistence works in the tested cases; and synthetic cases show extension and correction of useful understanding. There are equally important limits: repeated success on a supplied question is not autonomous discovery, explicit source mechanisms are not deeply hidden causal discoveries, and no founder evaluation establishes surprise or practical value here.

The independent reviewer should challenge our problem definition and scoring as well as the implementation. The report is not an argument for a preselected new subsystem.

## 2. Plain-language explanation of the remaining failure

Imagine an investigation of two cost-saving shutdowns. The system concludes: “The team stops compute, keeps expensive data and configuration for restoration, and later records the parked state in Git.” That is a defensible account of several facts.

But the source also explains a failed attempt: “We set nodes to zero, yet they returned because a controller still requested workloads. We stopped that demand, and then zero held.” The saved explanation says the controller was paused without preserving why.

Someone copying only the broad pattern could understand retention economics and future sync risk while missing an immediate prerequisite for shutdown. The relevant distinction is not a missing technical word. It is **removing capacity versus removing the demand that causes capacity to return**.

There are three separate conditions:

| Condition | What must be understood | Status in later native explanations |
| --- | --- | --- |
| Make shutdown hold now | Continuing workload demand can recreate removed capacity; quiesce that demand. | Action/settings mentioned, causal dependency omitted. |
| Keep shutdown durable | A later configuration sync can restore workloads unless the parked state is declared in configuration. | Preserved and connected to later repair. |
| Keep restoration affordable | Retain expensive or externally coordinated resources until future use and deletion decisions are resolved. | Substantially preserved, with unresolved outcomes qualified. |

Whether this omission is required to fail the exact original task deserves scrutiny. The original question emphasizes deliberate retention versus case-specific retention; both could require stopping workload demand. The later explicit purpose asks what can be repeated and under what conditions, making the prerequisite more directly relevant. This possible task–evaluation mismatch remains part of the investigation, not an excuse to redefine every incomplete account as wrong.

## 3. System architecture and what counts as proof

### Relevant data and authority boundaries

- Original **Evidence** is the canonical source authority.
- Assimilation creates attributed **observed Object State**, which orients Learning and supplies its formal observed-State grounding.
- **Synthesized State** records admitted Learning findings; it is not independent observed proof.
- **Goals, Gap and Next** orient what matters and what evidence could change a decision. Plans or expectations are not observed outcomes.
- **Investigations/inquiries** retain unresolved questions, provisional understanding and next evidence needs.
- Learning can now search original Evidence as well as State. Raw sources may develop a provisional explanation, but must not be quoted as though their full text were an admitted State statement.

This distinction explains why some rich source-supported explanations end as inquiries rather than learned beliefs. It does not justify dropping those explanations from inquiry prose. Conversely, merely admitting more source-only assertions as learned State would not fix the demonstrated omission before publication.

### Native path used by the late experiments

The background worker invokes one continuous tool session per frozen Learning pass. The model selects questions, reads indexed State material, uses Search, and saves an explanation through `finish_learning_explanation`. The tool then exposes publication instructions/schema. Submission follows the normal admission and inquiry rules.

The checkpoint persists explanation text and Search-round count in existing conversation JSON. Further Search makes the prior checkpoint stale; the text survives but must be refreshed. Final outcome/inquiry materialization preserves the provisional explanation alongside the publication assessment. Acknowledged recovery and completed replay avoid new model calls. Unacknowledged sessions are not silently restarted.

Explicit standalone/component entry points remain. Earlier tests and the former worker used standalone repeated requests. Do not assume a test exercised the native path because that path existed in code.

### Separate these proof claims

| Claim | Evidence needed | What does not suffice |
| --- | --- | --- |
| Delivery | Exact model-facing record or verified client delivery | Record exists in DB; Search returned something |
| Source comprehension | Correct use of the relevant mechanism and qualifications | Citation to another sentence in the same record |
| Deep synthesis | Connected explanation that changes understanding or a decision | Many dates, citations, accepted findings or long prose |
| Autonomous discovery | Candidate chooses the consequential question without target hints | Pinned question or evaluator-selected answer-bearing corpus |
| Causality | Suitable intervention/identification, or carefully attributed source mechanism | Sequence or correlation alone |
| Founder value/surprise | Independent founder baseline and review | Agent's assessment of novelty |
| Runtime correctness | Relevant integration, authority, persistence and replay tests | Positive model prose alone |

No founder has validated the late infrastructure result. It is also not intrinsically a hidden discovery: several expected mechanisms are explicit in the sources. The present task is a prerequisite—reliably noticing, connecting and preserving them.

## 4. Early tests: goals, temporal depth, future evidence and intake

Dates reflect report dates. Within a date, order follows the documented causal sequence rather than pretending every timestamp is known. Tests overlap and must not be summed into a unique global test count.

### Early selection, temporal depth and preservation work — September 19

| Stage | Problem or experiment | Result and limit |
| --- | --- | --- |
| Retrospective/contrast qualification | Learning favored existing cases and maintenance while newer contrasts were available. | Autonomous and directed runs found useful traceability-versus-success distinctions but did not complete the three-contrast rubric. More capacity was not established as the remedy. |
| Framing-only paired diagnostic | Broader wording was intended to expand comparison breadth. | Same seven supporting State versions and four grounding cases in both arms; omitted REL-24/HBR-63 contrasts remained absent. Broad arm also overstated unavailable outcomes as nonexistent. Candidate not promoted. |
| Goal integration | Make questions consequential using Goal/Gap/Next context. | Latest-version run published four bounded findings; no causal-mechanism or orders-of-magnitude claim. Private principal-scoped Gap/Next releases were refreshed through real services rather than relabeled. |
| Hidden-pattern pilot | Synthetic leases, event-retention windows and misleading support metrics. | Planted relationships found; eight yes/no predictions correct; confounded effects left unidentified. Numeric probability gate failed: Brier .41 versus <=.20 because .9 was reported even for predicted non-events. This was measurement-contract ambiguity, not proof that production Learning cannot reason. User deprioritized this numerical issue; historical failure remains. |
| Temporal-depth stress | 121 updates, four waves, receiving-policy changes, identity aliases, delegation changes and correction. | Seven answerable targets all unknown after four passes; 31 pending rows. Some decisive records had not reached discovery. Not a clean reasoning-capability test. |
| Backlog continuation | Eleven more passes, no new observations. | Useful cross-time findings; 1/7 determinate predictions correct. Two obligations remained claimed by a failed investigation. More processing alone did not satisfy depth. |
| Expandable context | Hard twelve-history boundary silently dropped newly found history; limited Search continuation. | Returned histories retained, selected-source capacity expanded, up to three Searches and widening budgets. But saved-text-only forecasts still scored 0/7. Real capacity fix, not sufficient semantic remedy. |
| Boundary trace | Locate forecast information loss. | Required dates/mappings appeared in actual requests and source basis but were omitted from learned prose. One proposal used only 868 of 1,980 allowed characters. Persistence preserved it exactly. The forecast harness excluded original records/provenance/tools, so its failure was not full-system information loss. |
| Explanatory selection v23→v24 | Prioritize consequential explanations over administrative cohorts. | First stronger-wording candidate insufficient. Final v24/prompt32 found the receiving mechanism across all four waves; exact dates still less complete in saved prose. |
| Unseen Morrow synthetic fixture | Frozen candidate on99 observations across four waves. | Discovered shared review constraints, misleading67% metric, crossed cases and a stipulated randomized routing intervention. One uncertainty remained stale. Verbatim State was seeded: not ordinary source-intake proof. |


Important lesson already available then: **delivery, assessment detail, saved prose and downstream answering are different information boundaries.** The later controller omission is not the first occurrence of selective omission.

### Valuable questions and future evidence — September 20

1. Founder-value research and a six-dimension rubric separated consequence, grounding, additional understanding, discrimination, scope/calibration and next evidence. This was a draft evaluation instrument, not validated founder preferences.
2. A concrete prompt tension was removed: question importance no longer depended on answerability from present history. v25/prompt33 reused existing inquiry lifecycle to retain questions for future evidence, evolving working state and next-needed. Learning-origin inquiries stopped expiring merely because unrelated Evidence accumulated.
3. Bracken's45-observation synthetic fixture selected four substantive questions. Two distinct inquiries failed persistence because semantic novelty instructions did not match lexical review-coverage requirements.
4. v26/prompt34 repaired that admission mismatch through explicit candidate review and constrained existing repair machinery. Two questions survived; later evidence advanced them. A separate validation failure required a retry, so this was not uninterrupted end-to-end success.
5. Alpen document-proxy Learning selected eight questions; seven became open inquiries, no synthesized State. Some questions were useful, others elaborated explicit source risks. Founder surprise was not measured. The agent supplied a document-derived baseline when the user requested it; this was not an actual founder interview.
6. v27/prompt35 added authorized original-Evidence Search alongside State. The first live retry made zero Searches and reused the unresolved inquiry: available tools were not automatically used.
7. Prompt36 asked Learning to check accessible sources before concluding evidence was missing. The bounded retry searched twice and delivered seven distinct originals, but still did not establish the hidden answer.


The requested batch-size increase to30 was subsequently withdrawn by the user. It was not an authorized solution to the depth problem. Later changes to total tool allowance must not be confused with that batch request.

### Koshi intake, missing bridge fact and prompt repairs — September 21

The intended question was whether changed financing dependencies undermined an earlier borrowing-to-card design while a narrower demo could still appear successful. The Koshi case is expanded in the following chapter.

- Initial qualification misused a held-source API allowing eight sources with larger batches;22 batches were rejected before invocation. A one-record success was initially described incorrectly as MVP State, then corrected to KOSHI-140 hardening.
- Subsequent intake runs exceeded360-second harness deadlines. Later900-second qualification and reuse of saved identity work completed intake; several real calls exceeded the former deadline. These were intake/harness issues, not Learning discovery failures.
- Autonomous discovery received32 observed State versions and eight Goal leads but did not choose the target funding connection. A real Dynamic reversal question showed that cross-time selection was not universally absent.
- A pinned broad question pursued end-to-end runtime proof. Inspection then found the connecting KOSHI-112 credit-to-card requirement absent from State. Earlier blame on question selection was premature.
- Normal assimilation of KOSHI-112 produced the missing requirement, bringing the baseline to33 observed versions. Four Learning calls/three Searches still failed to pursue Fluid/PropAMM in the final assessment.
- A core postmortem localized a shift from explanation-building to runtime verification, incomplete temporal presentation, and reuse that did not update inquiry working state.
- A prompt audit found adjudication-first emphasis, question-versus-claim ambiguity, stale resolution-need anchoring, overbroad duplicate wording, compressed reasoning fields, and a stale native-wrapper substitution.

Sequential repair candidates, **not matched causal replications**:

| Candidate | Calls | Reported input tokens | Result |
| --- | ---: | ---: | --- |
| v28/prompt37 | 2 | 65,596 | Real inquiry resumption, but runtime-proof framing; reason cut at1,000 characters. |
| v29/prompt38 | 4 | 223,448 | Generic integration account; repeated exact1,000-character unfinished reasons. |
| v30/prompt39 | 2 | 61,306 | Qualified Fluid/PropAMM alternative pursued; reason cut at2,000; temporal mechanism incomplete. |
| v31/prompt40 | 4 | 213,425 | Complete prose and useful endpoint/configuration lead; Fluid not pursued. |
| v32/prompt41 | 4+1 recovery | 396,809 | Source dates delivered; initial final output wrongly quoted source text as State and was correctly rejected. Reserved recovery saved qualified account, still no Fluid chain. |

Repairs included first-stateless-turn exploration before admission rules, exact-question resumption, retained Search rationales, removal of individual explanation ceilings, and original source dates/locators on State history. Forward migrations067–071 preserve historical contracts. A successful inquiry is not necessarily a solved explanatory question.


### Selection, retrieval and handoff repairs

v33/prompt42 changed strongest-first reasoning to comparing materially different mechanisms. A probe and integrated pinned-question run began pursuing the changed funding dependency, while properly retaining uncertainty about applicability to Koshi. The next audit found that some of that uncertainty was already answered by an available but undelivered Slack root.

Concrete defects and repairs:

| Defect | Evidence | Repair / remaining boundary |
| --- | --- | --- |
| Eight longest query words discarded short subject names | Fluid, Koshi, PropAMM and RFQ disappeared from actual lexical query. | Preserve meaningful terms; casing/rarity heuristic and content-first fusion. Not full semantic query understanding. |
| Structural breadth displaced relevant content | Increasing character budget did not recover absent candidate; short query still ranked poorly. | Prefer content rank before repeated structural pathways. Corpus-specific qualification, not universal ranking proof. |
| Source handles lost across Searches | Issued exact handle became unissued under empty anchors. | Carry and reauthorize prior source anchors. |
| Exact locator treated as topical words | Read KOSHI-112 returned other records. | Authorized exact read resolution. Later replaced for native use by structured source_reads. |
| Ordinary temporal language imposed wrong hard date constraint | Controlled paired queries demonstrated semantic mismatch. | Restrict event/source-time interpretation; retain explicit source-time semantics. |
| Slack reply lost parent link | Reply discussed substitute; missing root explicitly named Koshi. | Project parent locator and expand one authorized root within budgets. |

The repaired pinned run delivered the decisive Slack root in all three Searches, connected changed borrowing prerequisites to KOSHI-112, and saved the complete inquiry working state. It did not prove current breakage, the full demo-bypass causal chain, autonomous question selection or founder value.


### Native-session adoption and infrastructure case

A later autonomous pass used26,351 original Evidence records,608 observed State versions, three Goal versions and six existing inquiries. Four questions were selected without target hints. All four investigations hit the standalone provider input ceiling before saving final findings.

One request contained214 distinct State versions repeated505 times and reached1,049,514 characters; the provider limit was1,048,576. This was an actual request-construction defect, not proof that the model could not reason deeply.

The worker was switched to the existing native-session path after integrating prior improvements. Source results append once per question; rationale persists; long records remain readable; total Learning tool allowance rose32→128, while per-question Search allowance remained. Legacy downstream1,000-character publication caps were also removed.104 focused tests passed. Across separate bounded runs/recovery, four selected questions reached three inquiries and one learned belief; this was **not** one uninterrupted successful four-question run.

The adoption qualification itself had three distinct failures worth preserving: candidate 01 lost its network stream after 189.9 seconds before submission; candidate 02 saved the first three inquiries but exhausted the old 32-tool guard on question4; candidate 03 submitted a 1,166-character explanation that the leftover 1,000-character publication adapter rejected after durable acknowledgement. Candidate04 recovered that exact acknowledged output with the model forbidden. The larger 128-tool limit was qualified separately; it was not retroactively exercised by candidate 02. This sequence must not be described as one clean four-question success.

A quality audit then found that the infrastructure finding was modest and missed ten accessible exact issue/comment records. A natural-language exact-read parser repair passed its saved-case test, but failed a new live phrasing. Structured `source_reads` fixed that interface through actual native tool use. All ten target records reached the first Search in the next qualification, yet the explanation still omitted key costs and dependencies.

## 5. Detailed case A: Koshi and changed funding dependencies

### Source-grounded ingredients

- KOSHI-112, “Fund card with Credit balance,” proposed credit-balance card funding through smart debt. Its August6 update is historical evidence, not proof of current implementation.
- Later Slack discussion reported Fluid withdrawing and considered alternatives such as Morpho and pAMM/PropAMM/RFQ. The decisive root explicitly stated disruption of Koshi plans; a later reply used in State did not explicitly name Koshi.
- Other records distinguished a minted-rUSD/demo path from a mainnet swap/CCTP route and discussed Rain funding work.

A useful question was whether the replacement preserved the earlier required behavior and whether the demo exercised that dependency. A defensible explanation must not assume generic smart debt equals one exact Fluid mechanism, assume an old requirement remains current, or declare current product failure without further evidence.

### What happened instead

The pinned question was: “What could prevent Koshi’s core borrowing-to-card journey from working, despite apparent implementation progress?” The model repeatedly turned this into “Has the whole runtime journey been proven?” It searched implementation, endpoint and acceptance evidence and saved an unresolved end-to-end-readiness inquiry. Those were legitimate concerns, but did not develop the intended dependency-change hypothesis.

After KOSHI-112 intake, four relevant semantic leads were delivered, but exact business dates and applicability still required source recovery. The final assessment contained neither Fluid nor PropAMM. This was initially described too broadly as having all necessary facts.

Later, the actual lexical query was found to be:

```text
"implementation" OR "architecture" OR "distinguish" OR "disconfirms"
OR "explicitly" OR "withdrawal" OR "dependency" OR "authorized"
```

The entity names were gone. No larger output-character allowance could recover a record that never matched. After the handoff/ranking/parent repairs, the root was delivered and the saved inquiry used the missing applicability connection. This is one of the journey's clearest genuine defect→repair→behavior improvements.

### Investigator lesson

This case had multiple serial failures: missing intake, incomplete temporal/source presentation, premature proof framing, retrieval compilation, thread context, and inquiry continuation. Do not retrospectively attribute the whole case to one model weakness or one prompt line.

## 6. Detailed case B: shutdown mechanisms and retained resources

### The original question

The fourth autonomously selected question asked whether the same Jira user's two scale-downs reflected a repeatable staged-reclamation approach—unused compute removed while reusable/stateful assets awaited testing decisions—or case-specific retention.

Subsequent runs pinned that question. They are repair regressions, not fresh autonomous discovery. The original analyst review already judged this question less consequential than the other three unless it went beyond recognizing an explicit routine.

### The important evidence

**STR-4060:** Reduce unused services/node pools to save cost while retaining keys, secrets, PVCs, namespaces and deployment applications for easy scale-up. Later evidence reports zero bridge workloads and an active miner retained elsewhere. A future Terragrunt apply could restore nonzero node minima unless configuration was changed.

**STR-4409, early state:** Selected workloads removed; two Mosaic nodes reclaimable;23 pods,17 PVCs, five NLBs and two 616.8-GiB buckets retained. Possible Testing II controlled later destructive cleanup.

**STR-4409, retention rationale:** Deleting retained data could require days of re-garbling and encounter earlier invalid-table-seed failures. Releasing static addresses would require Chainflow to update firewall allowlists. These give retention concrete economic and external-dependency consequences.

**STR-4409, later observed failure and intervention:**

> “Zeroing a node group cannot hold while a controller still demands pods.”

The source states that the FDB operator still desired 18 pods. The autoscaler rebuilt three nodes within minutes. Setting `skip=true` paused reconciliation, removed demand, and the group then held at zero. The full shutdown reached zero pods and zero nodes while retaining state.

**STR-4409, separate future risk:** Five apps were OutOfSync. Manual sync could restore workloads and cause autoscaling because the shutdown was applied manually and not fully encoded in Git. STR-4411 was a durability follow-up. Its existence or Done status alone is not proof that every acceptance criterion was verified.

These are two different mechanisms:

```text
Observed failure: controller demand persists → unschedulable pods → nodes recreated
Successful intervention: pause reconciliation → demand removed → zero capacity holds
Future recurrence: configuration sync restores demand → workloads/nodes return
```

Preserving state for restart, stopping demand to achieve shutdown, and encoding that state so shutdown survives later sync are distinct decisions. “Dependency-aware cleanup” or “durability risk” does not fully express them.

### Useful contrasting cases the model found

- **STR-4135:** Disposable FDB state and12 PVCs were deleted, reclaiming about 240 GiB. Full-node data survived because it was required; deployment configuration remained for regenesis. This challenges a mechanical compute-first/storage-later rule.
- **STR-4433:** In the earlier reasoning diagnostic, after testing, selected S3/PVC state was deleted while chain state was retained to avoid regeneration/refunding/restaking. That source explicitly supported shutdown ordering. This record was not identical to the later review's third-case packet.
- **STR-3883:** The coverage review connected one-operator-then-two stale-cache deletion while preserving the current cache and avoiding re-download. This was genuinely present in supplied sources, not an invented rescue example.

### Exact omission trace

In checkpoint-live02, events.jsonl line77 contains the second Search result, including the controller passage at `source_searches[0].results.visible_evidence[6]`, the STR-4060 warning at index7 and STR-4409 root at index9. Line118 is the final Search result/rationale; line140 is the saved explanation. These are one-based lines of that specific immutable bundle.

All three Search rounds were used. The final Search pursued STR-4135 as a valid contrary case. Therefore our earlier claim that the model simply stopped early was too strong. More Search was unnecessary to articulate already delivered mechanisms, although resolving follow-ups could require it.

In coverage-review01, the full controller comment is `delivered_source_records[9]`. The exact JSON-escaped text appears in the physical prompt; the paragraph begins at character109202 of127115. The output cites that same comment for its later sync warning but omits the earlier failed intervention and resolution. The process exits normally with valid structured output. There is no observed output-cap truncation.

This establishes delivery through the recorded request/tool boundary. It does not prove every sentence received attention, or expose internal reasoning. Server-side tool logs alone are also not universal proof of identical client-side model presentation; compare the actual client transcript when available.

## 7. Initial synthesis experiments and the checkpoint repair

This chapter records the September 21 stage. Later chapters update the conclusions with subsequent comparisons. “Latest” in the underlying historical records refers to that stage, not the final state of this report.

All used gpt-5.6-sol/medium. Calls below are top-level provider invocations; native invocations include multiple tool/model turns. They are not equal-cost independent samples.

| Run | Intervention | Result | Time | Input / cached input tokens |
| --- | --- | --- | ---: | ---: |
| reasoning-diagnostic01 | Same original question,18 read State entries,15 delivered sources; remove publication task and consolidate context | Full controller chain, costs, allowlists and durability explained; STR-4433 comparison |82.5s|37,169 /0|
| checkpoint-live01 | Add durable explanation before publication | Failed: new MCP tool registered but absent from client enabled_tools. No checkpoint or final publication |363.7s|1,428,678 /1,346,176|
| checkpoint-live02 | Repair allowlist; run native path | Full explanation persisted and replayed; STR-4135 contrast useful; major mechanisms still omitted |375.7s|1,249,011 /1,151,616|
| coverage-review01 | Ask for consequential omissions using saved explanation,48 read States,14 delivered sources; no expected answers | Costs, allowlists and sync durability recovered; controller-demand sequence absent |107.3s|47,370 /0|
| mechanism-preservation-live01 | General failure/intervention/outcome guidance, trial prompt47 | Narrow learned belief published; costs/partner links present; controller and later shutdown/durability absent |312.6s|614,141 /523,136|

### Why the positive diagnostic did not prove the next repair

The successful reasoning diagnostic changed task, schema, context packaging and conversation history together. It removed publication obligations and supplied consolidated facts. The explanation checkpoint recreated only part of that situation inside a longer native conversation. It did not recreate the clean input or isolate publication pressure. Treating the positive result as proof of that specific cause was too strong.

### Checkpoint tool-wiring failure

The server advertised `finish_learning_explanation`, and direct MCP tests invoked it successfully. But `_mcp_command_config` omitted it from the client's enabled-tools list. The real model could not call it. The publication guard correctly rejected submission. The repair added the tool to both enabled and approval configuration; a command-level regression was added.74 focused tests passed after repair.

This is an assistant-introduced integration mistake. It consumed a live run despite passing tests because those tests bypassed the actual client exposure boundary.

### What checkpointing does prove

For checkpoint-live02, exact equality was verified between checkpoint text and durable conversation context, outcome and saved inquiry. Replay invoked no model;608 observed State versions remained unchanged. This proves preservation of what was written, not completeness of what should have been written.

### Why the generic review failed its gate

The criteria separated controller-driven recreation from later sync-driven restart. The review recovered the latter but not the former. Counting them as one mechanism would have converted a partial result into an artificial pass. The full criterion remained failed. Generic review was not integrated as a demonstrated remedy.

### Why prompt47 was reverted

The added instruction explicitly asked for materially distinct causal episodes, necessary interventions, outcomes and recurrence conditions. It did not name controllers,18 pods, three nodes, allowlists or the expected answer.26 native tests and lint/contracts passed. The one live run still missed delivered mechanisms and later chronology. Only that trial guidance/version change was removed; previous repairs and unrelated work remain. Frozen47 remains available for inspection. No automatic second candidate was sampled.

## 8. Fresh reconstruction: all explanations passed, but the proposed addition failed

### Verdict

Both narrative-visible controls and both draft-free candidates passed the scoped semantic gate.
Stopped after two pairs/four physical calls: the promotion rule required three candidate passes
and at most one control pass; a second control pass made that comparative gate unreachable.
No third pair, production implementation, native qualification or transfer execution was performed.
This follows the bounded no-advantage stopping rule rather than consuming the full12-call ceiling.

The result weakens inherited-draft visibility as a sufficient explanation of the omission. It does
not identify the internal cause or prove that a separate fresh reconstruction operation is needed.
Both arms ran in fresh sessions; this is a narrative-visibility contrast, not native continuation
versus a new provider operation. The runtime remains unchanged.

### Frozen setup

48 actually read State entries and14 distinct source records from checkpoint-live02/coverage-review01.
Original source content and record ordering are identical across arms, presented before State.
The original question is retained. Both receive an explicit consequence: assess which portions of
the reported resource-reduction approach can be repeated, under which conditions, and what remains
unknown. This declared scope clarification differs from historical framing and is not an answer hint.
The only packet difference is the appended provisional prior explanation in the control.

Identical synthesis instructions, natural-language response fields, gpt-5.6-sol/medium,600-second
maximum, no tools/publication/database writes. The previous coverage diagnostic's frozen runtime
was reused for provider execution. Its manifest and exact request bytes are available. No controller,
autoscaler,18-pod or expected-mechanism instruction was added. Private rubric never entered prompts.
Prior positive/negative material and request digests were collected into historical-comparison.json.
Original historical bundles remain unchanged.

A previously unused two-wave Larch Instruments calibration/reference-validity fixture was frozen
before the first call, explicitly synthetic Learning-only, not intake proof. It includes a later
independent thermal-test constraint and a design-Done versus deployed-alert distinction. It was
not executed because the comparison did not justify integration.

### Results

| Arm | Seconds | Input tokens | Output tokens | Five decision dimensions |
| --- | ---: | ---: | ---: | --- |
| pair-1-control | 80.8 | 47,391 | 2,136 | Sufficient |
| pair-1-candidate | 70.2 | 46,362 | 1,840 | Sufficient |
| pair-2-candidate | 76.9 | 46,362 | 2,006 | Sufficient |
| pair-2-control | 62.3 | 47,086 | 1,590 | Sufficient |

All four accounts preserve:

1. Continuing workload demand makes capacity reduction fail; pausing demand lets zero nodes hold.
2. Later configuration synchronization is a different possible recurrence, not the original failure.
3. Regeneration cost/seed failures and partner allowlist dependencies explain retention consequences.
4. STR-4135's disposable-state deletion limits a universal compute-first/storage-later interpretation.
5. Early partial versus later complete shutdown is reconciled; Testing II and final disposition remain unknown.

The second control expresses recurrence more compactly in uncertainties: later ArgoCD/Terragrunt
operations could recreate workloads/nodes. That satisfies the frozen meaning criterion; exact
technical wording or counts were never required. The mechanism remains distinct from the observed
controller-demand failure explained in its main account.

Example, first control: it says merely setting the node group to zero failed because the FDB
operator kept18 pods desired and autoscaling recreated three nodes; pausing removed demand. It then
separately describes OutOfSync applications and future sync risk. This directly contradicts a strong
claim that seeing the old incomplete explanation necessarily prevents recovery of the mechanism.

Total187,201 reported input tokens and7,572 output tokens; four physical invocations. Individual
provider calls took62–81 seconds. The input/protocol hashes and exact saved physical prompts were
verified. No synthesized State or inquiry was written.

### Assessment limitations and procedural deviation

The same investigator authored the scope/rubric and inspected source-grounded outputs. Contrary
to the plan's intended anonymized scoring step, arm identity was visible during inspection. This
is not independent or blinded adjudication. Each score.json records that limitation and concrete
supporting passages. No statistical reliability or founder-value claim is made. Four qualitative
passes on one known packet do not establish a general error rate or rule out narrative effects.

Compared with earlier native runs, both arms share a clean session, source-first consolidated
material, clearer decision scope, revised synthesis instruction and no tool/publication task.
Those changes were not isolated from one another. Therefore it would repeat the prior mistake to
attribute their common success specifically to source ordering, scope, lack of tool history or
another favorite cause. The practical narrative-removal contrast alone showed no observed benefit.

**Disposition:** no reconstruction call was integrated. Four explanations passing and a proposal failing comparative advantage are different outcomes. The result did not compare native continuation against reconstruction. Both arms received the simplified environment. The proposed extra call remains rejected.

## 9. Explicit decision purpose at the writing boundary

### Result

Mixed evidence: candidate2/2 and control1/2 complete scoped explanations. The first pair's advantage
did not repeat cleanly; no runtime change, extra reconstruction stage or further live test was made.
This is a bounded diagnostic of explicit purpose, not a root-cause finding or native qualification.

### Actual boundary and limitations

The original native run used --ephemeral. Its saved process stdout is absent, and no corresponding
persisted session was found in the expected session directory. Receipts retain the initial prompt
and tool result bodies, not a resumable session or complete assistant/tool-call transcript. We did
not modify session internals or pretend to fork the original model state.

Both arms received an explicitly labeled reconstructed continuation: exact initial prompt and all14
recorded result events before finish_learning_explanation, in chronological order, including repeated
material. Missing assistant messages, tool-call arguments and internal state were not invented.
The result was422,203 characters in control. Publication material and the saved explanation were
excluded because they followed the selected boundary. Source results and State reads remained in
their original order; this was not the earlier deduplicated source-first packet.

Both ran in fresh provider sessions with the same frozen runtime, model gpt-5.6-sol/medium,
600-second deadline and an explanation-only diagnostic output envelope. Tools were unavailable;
the output represents what would be supplied to the checkpoint. No actual checkpoint/publication or
database write occurred. This shared envelope and reconstructed history differ from the live native
protocol; positive findings could not justify claiming native or persistence success.

The candidate alone appended this sentence:

> Purpose of this explanation: assess which portions of the reported resource-reduction approach can be repeated, under which conditions, and what remains unknown.

Exact prompt comparison verifies no other arm difference. No controller answer, quantities or
mechanism checklist appeared in that added instruction. The private rubric assesses decision-relevant
meaning rather than exact terminology. All inputs and stop rules were frozen before the first call.

### Pair results

| Run | Complete | Seconds | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| pair-1-control | No | 55.8 | 124,653 | 1,411 |
| pair-1-candidate | Yes | 57.7 | 124,374 | 1,482 |
| pair-2-candidate | Yes | 83.6 | 124,374 | 2,180 |
| pair-2-control | Yes | 60.4 | 124,655 | 1,526 |

Control1 preserved costs, partner dependency, later complete shutdown, sync durability and the
STR-4135 contrast, but omitted the observed controller-demand/intervention chain. Both candidates
explained that continued demand recreated nodes and pausing reconciliation let zero hold, separately
from later synchronization risk. Control2 also explained that chain correctly. All retained limits
on policy attribution, Testing II outcome and subsequent verified durability.

The same investigator scored outputs with arm identities visible, not independent/blinded judging.
A narrower defensible control answer can fail the operational adequacy rubric without every sentence
being false. The changed purpose also clarifies desired scope, so a future stronger result would not
by itself demonstrate a general increase in reasoning capability.

The predeclared rule required repeated candidate improvement against failing controls before further
qualification. That condition did not hold across both pairs. Four calls exhausted the diagnostic
ceiling; no tuning/retry or runtime alteration followed. Candidate2/2 versus control1/2 is suggestive,
not a reliable effect estimate. Do not reinterpret it as zero possible benefit or definitive anchoring
causality. Native context/history/presentation remain unresolved contributors.

**Disposition:** no runtime change followed this contrast. The reconstruction stage stayed rejected. Reported usage was 498,056 input tokens and 6,599 output tokens across four physical calls. The repeated-control-failure requirement was not met.

## 10. Longitudinal baseline: what the system can already retain and revise

Executed 2026-09-22 UTC / 2026-09-21 Pacific. Seven physical model calls; campaign closed.

### Result

The existing native Learning path demonstrated useful retention, extension and later use on Larch,
and inquiry resumption and correction on Alder Supply. It still failed the shutdown operational
adequacy regression. These are different results, not a general Learning pass or a proven remedy.

| Case | Initial understanding | Later evidence and retention | Fresh downstream answer |
| --- | --- | --- | --- |
| Shutdown, known real-source regression | Qualified retention/cost explanation, but operationally incomplete | Exact incomplete explanation preserved in checkpoint, outcome and inquiry | Not scheduled for this regression |
| Larch, synthetic | Correctly distinguished measurement-time validity from shipment-time expiry and renewal from remeasurement; saved a belief | Added a broader belief covering the independent thermal-test gate; retained earlier still-valid scoped belief | Correctly blocked shipment; explicitly referenced the new synthesized entry |
| Alder Supply, synthetic | Preserved uncertainty about a reported exception in a Learning-created inquiry | Resumed that exact inquiry, corrected its prior account, resolved it and saved a new belief | Correctly blocked dispatch; cited fresh observed State, so use of the learned synthesis is not demonstrated |

No reconstruction stage, semantic prompt repair or production Learning change was added. Explicit
purpose was supplied as evaluation task context; this baseline does not measure its causal effect.

### What ran

The active checkout was frozen into a private runtime before execution. Native investigations used
`PostgresScientificLearningLoop.run_pass_with_tools`, the same pass implementation invoked by the
background worker. This harness did not qualify the worker's scheduling or normal source intake.
The subsequent questions used `app.answering.ask_with_receipt` in fresh provider sessions.

Both synthetic databases started with four original fixture records and hand-authored observed
State, retaining source provenance. Their three later records were imported only after the initial
outcome and database readback were sealed. The Larch fixture is byte-identical to the previously
frozen transfer fixture. Alder's fixture, chronology and rubric were frozen before live calls.
Questions and decision purposes were supplied; autonomous question discovery was not tested.

Initial synthetic tasks were provided through a scoped task suffix to the existing native prompt;
Learning selected its questions and wrote its own rationales, inquiries and beliefs. Later selection
and resumption were not forced. Shutdown reused the previously selected question with its stated
repeatability purpose. No expected mechanism or private scoring rubric was sent to the model.

### Shutdown: distinguish missing delivery from omitted meaning

The investigator used two of its three available Search rounds and received seven distinct original
source records. The controller-demand comment at
`jira://offline/STR-4409/comment/a2277ebd944961c62b6796d5287f5d5d7f4a070eb16bdcc9c2c3e8d3c9db1668`
did not appear in the delivered record. Neither did STR-4135's destructive-cleanup contrast. This
run therefore does **not** reproduce the earlier claim that the complete controller sequence was
delivered and then omitted. For those distinctions, the earliest observable failure is acquisition.

A separate omission is directly demonstrated. The second Search delivered the complete STR-4409
snapshot, including:

> Changes must go via a values PR plus a manual sync - kubectl scale alone does not survive the next sync.

The checkpoint discussed resumability, days of regeneration work, invalid-table-seed failures and
partner firewall dependencies, but did not preserve this recurrence condition. A person repeating
the procedure could miss why manual scaling alone is insufficient. This is selective synthesis of
material actually delivered; its cause remains unisolated.

The model opened an inquiry instead of promoting a general policy. Its exact explanation survived
in the conversation's issued context, terminal outcome and inquiry `materiality`. The initial
`working_state` field is null; the runtime uses materiality as its fallback. All 608 observed State
versions were unchanged, and completed replay made no provider call. Persistence did not lose the
missing distinction: it faithfully retained an already incomplete explanation.

During monitoring I initially mistook a source containing `skip=true` for the particular
controller-demand failure record. I corrected that statement after inspecting the full returned
source bodies. The final verdict uses the exact source index, not that preliminary observation.

### Larch: extension and explicit downstream use

Initially, Learning compared Lot A, measured after reference expiry, with Lot B, measured before
expiry but shipped after it. It preserved that renewing a certificate cannot retrospectively cure
an invalid measurement and that the Done alert ticket only represented design review. It published
`olstev_ca70995360bf5fd263b6651637012e27` with an explicit caveat about other release prerequisites.

Later evidence clarified Lot A's renewed-standard rerun, introduced Lot C's outstanding thermal
test and verified that expiry alerts were deployed. The new explanation retained measurement-time
validity while recognizing an independent customer requirement and limiting what the alerts do.

Publication added `olstev_f73cde67558f5496200b817dfeec998f`. It did **not** revise the earlier entry in
place or retire it: the earlier carefully scoped statement remained true. This is knowledge
extension, not proof of withdrawing an incorrectly published belief. The new statement preserves
uncertainty about whether the thermal requirement supplements the same procedure or belongs to a
separate customer-specific regime.

The fresh question asked whether Lot C could ship with valid calibration but an outstanding thermal
test. The answer said no. Its first two segments referenced the later observed records; its third
explicitly listed the new synthesized State version and retained the scope caveat. This is actual,
traceable use of the learned entry. It does not prove the answer would have failed without that
entry, since original records were also available.

### Alder Supply: correction through the same inquiry

Initially, Operations reported an approved North exception, and N1/N2 were dispatched before
capture. Learning did not treat two favorable settlements as proof of a general release policy.
It saved inquiry `inv_fcd53c3d5034cf3cbaf230188ef4cc9f`, seeking the approval and its applicability.

After the later records arrived, native discovery exposed that exact inquiry with its prior
explanation. The model explicitly selected its `resume_investigation_id`. It then concluded:

- Finance's correction establishes that the exception was never approved and captured payment is
  the standing prerequisite.
- N1/N2 remain historical dispatches with favorable later settlement, but were policy violations.
- The automatic-capture job was cancelled before deployment; Done design review is not a safeguard.
- N3 being held pending capture demonstrates the corrected decision under the stated policy.

The same inquiry was resolved. Its complete updated explanation survives in `close_reason`, while
its original materiality remains historical and `working_state` remains null. A new synthesized
belief, `olstev_c201f133e1058cedcb8da910ca1fb215`, preserves the corrected rule and its bounds.

The fresh answer correctly refused dispatch on authorization alone and rejected the nonexistent
automation safeguard. The new synthesized entry was delivered in the answer request, but the
response's explicit State references were only `supplier-w2-1-v1`, `supplier-w2-2-v1` and
`supplier-w2-3-v1`. Thus correction, persistence and answer correctness pass; explicit downstream
use of the learned synthesis remains unproven. This is not evidence that the model mentally ignored
it or that using direct observed support is a defect.

### Recording, replay and protocol deviations

All seven saved initial requests match the requests in the opt-in content journal. All 34 native
Learning tool executions have paired argument/result records with ordinals. Externally emitted
assistant messages and MCP calls were retained; hidden reasoning was not captured. Checkpoint
submissions were compared with persisted context and outcome; the relevant inquiry fields were
also inspected. Every completed Learning pass and both answers replayed without a model call.

The campaign was **not a pristine single-harness execution**. My preflight covered native Learning
but failed to validate the downstream request configuration. The first Larch answer attempt used
a State-only protocol and stopped with `inline_search_scope_mismatch` before a provider call. I
corrected only the harness to use existing answering defaults. The original failed attempt,
`run-frozen-v1.py` and `freeze-v1.json` remain preserved. No Learning behavior or answer expectation
was tuned, and the seven-call ceiling was unchanged. This is a disclosed departure from the
protocol's no-mid-campaign-fixes wording, not an omitted failure or a model-quality retry.

Earlier scripted preparation also caught a missing packaged helper, an incorrect assumption that
a directly seeded non-Learning inquiry was resumable, and duplicate State dimensions. A derived
inspection script briefly shadowed Python's standard `inspect` module before Larch initialization;
renaming it changed no runtime behavior. These were my harness errors, not semantic failures.
Exact incident summaries are in the artifact bundle. They added preparation time and should have
been caught before presenting the harness as ready.

### Calls and proof limits

| Call | Stage | Seconds | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| 1 | Shutdown native investigation | 323.12 | 685,380 | 7,319 |
| 2 | Larch initial Learning | 157.35 | 209,738 | 3,840 |
| 3 | Larch later Learning | 220.34 | 226,549 | 5,430 |
| 4 | Larch fresh answer | 32.82 | 14,672 | 821 |
| 5 | Supplier initial Learning | 208.26 | 275,916 | 4,801 |
| 6 | Supplier later Learning | 169.17 | 174,569 | 4,191 |
| 7 | Supplier fresh answer | 31.66 | 14,542 | 782 |

Total: 1,601,366 input tokens, including 1,318,016 cached; 27,184 output tokens. Provider execution
took 1,142.72 seconds, about 19 minutes, excluding harness preparation and adjudication. No eighth
call was made. All invocations remained below 600 seconds; accounting thresholds were not reached.

Scoring was semantic review by the same investigator, unblinded. The synthetic cases have small,
supplied State and explicit tasks. They do not establish normal intake, background scheduling,
real-company generalization, autonomous founder-surprising discoveries, or causal efficacy of a
new intervention. Answer coverage correctly warns that canonical processing is incomplete because
the fixture bypasses the full intake/assimilation workflow.

The findings refute a blanket claim that this native path cannot retain, extend or correct useful
understanding. They do not identify why it sometimes misses consequential distinctions in broader
company investigations. On the shutdown case, acquisition and synthesis both remain demonstrated
weak boundaries; adding a reconstruction stage still has no demonstrated comparative advantage.

## 11. A new acquisition failure: comment scope versus issue history

Date: 2026-09-22 UTC. No new model calls. Runtime unchanged.

### Finding

Two separate boundaries failed. Learning requested issue histories in prose but supplied two
individual comment locators as its exact reads. The retrieval contract uses those locators as
the first question's exact scope; it does not infer a larger scope from the prose. Later discovery
was truncated and did not recover the controller-demand comment. Separately, the model omitted
a sync-durability warning that it did receive. These observations do not isolate why it selected
that scope or omitted the warning.

### Acquisition trace

Private evidence: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-longitudinal-baseline-20260922-01/shutdown/initial-events.jsonl`.
Search tool ordinals 3 and 5 retain exact arguments and delivered results.

The first question began “Open the exact STR-4060 and STR-4409 Jira records, including authorized
comments and later updates”. Its `source_reads` instead contained:

- `jira://offline/STR-4060/comment/000f9ad766fa93c4732f4261d43bdeed22b768ce5f2270288548016cc252d475`
- `jira://offline/STR-4409/comment/01336966a6520185fdc532932ac3cdea9623c3c63f23af9835623fa3ee52139e`

`_exact_source_reads` in `retrieval/postgres.py` resolves each locator and its descendants under
`/comment/`. A comment locator is not promoted to its parent issue. Search then restricts the
first question to exact Evidence programs. Its receipt confirms one exact program with two
candidates. The other two questions remain ordinary discovery. This is the explicitly recorded
structured-source design, not newly discovered accidental compiler behavior.

Round 1 delivered four records; round 2 delivered four, with one overlap. Round 1 used an 8,000
character exploratory budget and round 2 used 16,000. Both reported truncation, including section
caps and character-budget omissions. Those receipts alone do not identify the exact ranking or
filter at which every missing comment disappeared. Do not attribute the controller miss solely
to a budget without an intermediate candidate trace.

Provider-free replay against the isolated shutdown database with the campaign's frozen runtime
reproduced both plan digests and delivered locator lists. A diagnostic request using issue roots
`STR-4060` and `STR-4409` retrieves the controller comment ending `a2277ebd...db1668` with the
existing exact-family reader. An initial generous-budget diagnostic also returned the other
issue-family comments; a second diagnostic follows Learning's existing budget-doubling behavior: 8,000 and 16,000
characters fail explicitly; 32,000 succeeds and includes the controller comment.
These diagnostics change retrieval input, not production code or model behavior. They demonstrate
availability and a working route to the missing record, not that the model will choose that route
or explain its content correctly. No new access, source import, or model stage is needed for this
record. Replay script and output are preserved in the private `shutdown-trace-20260922` folder.

### Synthesis trace

The second search delivered the STR-4409 issue snapshot, including:
“Changes must go via a values PR plus a manual sync - kubectl scale alone does not survive the
next sync.” The checkpoint at tool ordinal 7 discusses re-garbling, invalid seeds and Chainflow
allowlisting but omits this durability condition. It describes the common mechanism as separating
reversible compute savings from resources retained for recovery and recreation costs.

The checkpoint identifies final disposition as its weakest link and asks for a later Testing II
and deletion decision. That is observable prioritization: it pursued evidence about final
reclamation rather than fully explaining how compute reduction remains effective. It is not
access to the model's hidden reasoning or proof of a particular cognitive cause. A broader issue
read could fix the acquisition gap while leaving this synthesis omission untouched.

### Why completion was allowed

`scientific_learning.py`'s native `explain` callback checks that the explanation is nonempty,
authorizes source contexts and saves the text with the current search count. Submission requires
a current checkpoint, validates assessment references and applies inquiry/publication rules.
It does not establish semantic completeness against an independently known operational answer.
The run saved an open inquiry, not an admitted general belief. Its explanation explicitly notes
truncation and inconclusive absence. Two of three Search rounds were used; the unused round does
not prove that an additional search would have repaired the explanation.

Thus completion means the investigation's submission was valid and persisted. It does not mean
its operational explanation passed the evaluator. Adding a keyword checklist would confuse
those two meanings and would not establish autonomous understanding.

**Subsequent action:** the next qualification clarified existing tool descriptions instead of silently expanding every comment read. It preserved intentional exact-comment semantics. That qualification is described next; this trace alone did not prove a repair.

## 12. Scope clarification: bounded acquisition improvement, synthesis still incomplete

2026-09-22. Two-call qualification of a tool-description clarification. The historical shutdown
run is the control; this is not a randomized comparison or proof of a repeatable advantage.

### Result

The candidate selected issue roots, acquired the previously missing controller record, preserved
the sync-durability warning, and followed a reference to the later durability repair. It still
failed to explain the controller-demand/autoscaler mechanism. The single-comment control selected
only its requested comment. This is useful acquisition progress, not a solution to selective
synthesis or proof of founder-surprising understanding.

| Outcome | Observed result | Boundary |
| --- | --- | --- |
| Issue-history scope selection | Passed this run: `source_reads=["STR-4409","STR-4060"]` | Intent translated into executable scope |
| Requested material and coverage | Both exact families delivered; subsequent Testing II/reclamation outcome explicitly unresolved | Scope fulfilled without claiming exhaustive discovery |
| Controller mechanism used | Failed operational adequacy: `skip=true` appears, but the explanation omits controller demand causing autoscaler recreation | Synthesis remains incomplete |
| Sync warning preserved | Passed: manual sync could restart the environment; subsequent chart/values repair explained | This particular synthesis regression passed |
| Single-comment negative control | One exact comment read, no parent/sibling source delivery, no further Search needed | No indiscriminate issue expansion observed |

### Change and isolation

Only descriptions of the two existing Learning `search_state_history` registrations changed in
`src/fyralis/providers/codex_search_mcp.py`. They now state that `source_reads` controls the first
question's exact scope; a comment does not include its parent or siblings; issue roots/keys read
issue histories; prose does not expand locators; truncation does not prove complete inspection.
The reader, parameters, budgets, explanation instructions and publication behavior are unchanged.

The qualification used the prior campaign's frozen native runtime with precisely these two
text edits. A file comparison found one changed Python file containing only those edits. The
shutdown initial prompt and output schema were byte-identical to the baseline. Both isolated
databases began with the same 608 State versions. The negative task changed only its preselected
question/purpose to a status handoff from one named comment. No expected controller mechanism or
semantic answer checklist was placed in either task. The current checkout has other concurrent
changes; their live qualification is not claimed here.

The baseline and diagnosis are fully described in chapters 10 and 11 above.

### History run: source to explanation

At tool ordinal 3 the model requested the full histories of STR-4409 and STR-4060 and supplied
the corresponding issue keys. The existing exact-family budget expansion delivered ten mandatory
records, plus four discovery records, at a 32,000-character envelope. No default budget changed.
The controller comment ending `a2277ebd...db1668` and both issue snapshots were included.
Global discovery coverage remained truncated. The model did not observe the internal failed
8,000/16,000 attempts, so this does not prove how it handles a user-visible partial exact read.
It does prove that the intended families were obtained through the existing path and that the
remaining broader information needs were retained as unresolved.

At ordinal 10 the model followed STR-4411 to investigate whether the parked state became durable.
It found chart/values changes and a later verification of zero pods/nodes, preserved PVCs and
restoration steps. A third Search sought later Testing II, disposition, or independent reuse.
The checkpoint did not claim those unobserved outcomes had occurred.

At ordinal 14, the explanation says the initial state “was not GitOps-durable” and that “a manual
sync could restart the environment.” It then connects STR-4411's git-declared replicas and
FoundationDB skip settings to later verification and restoration. This is a concrete cross-time
connection missing from the baseline explanation. It does not establish adoption by Optimus or a
universal company policy; the explanation explicitly preserves those limits.

However, the delivered controller comment says the operator kept 18 pods desired, the autoscaler
rebuilt the node group from zero to three, and pausing reconciliation removed the demand. The
checkpoint mentions FoundationDB being paused and later `skip=true` configuration, but does not
explain that demand recreates capacity. Mentioning the setting is insufficient to tell someone
why reducing nodes alone fails. This remains a substantive synthesis failure, not a missing-word
failure. The new source packet also repeats the sync risk, so this run does not isolate a general
improvement in synthesis from the effect of additional evidence.

The first publication attempt required inquiry novelty review. The next was accepted as an
investigation. The exact checkpoint survived in issued context and inquiry materiality; a zero-call
replay succeeded. Existing observed State rows were unchanged. No broad learned belief was admitted.

### Single-comment control

The task asked only what changes and remaining resources the STR-4409 comment ending
`01336966...2139e` reports. At ordinal 3, the model supplied that exact comment locator and one
question. Retrieval delivered only that comment, 1,956 characters, with no truncation. The
checkpoint explicitly restricted its account to the comment, listed the reported changes and
remaining resources, and said no further Search was needed for the bounded question. It concluded
that the issued State already captured this status, so verification did not justify a new reusable
belief. This is a scope control, not another test of deep discovery.

### Validation, evidence and limits

The 18 existing MCP transport tests passed. Candidate MCP tool discovery exposed the new text.
Frozen-file digests, paired tool arguments/results, checkpoint readback, unchanged prior State
and zero-call replay are checked by the private verification script. There were no extra provider
calls or success-driven reruns. Preparation artifacts and raw event journals are preserved under:

`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-source-scope-20260922-01/`

This includes per-case freezes, exact requests, events, database readback, usage, `tool-description.json`,
`verify.py` and `verification.json`. Public verification
accompanies this report. The two calls took 351.37 and 93.49 seconds (7 minutes 25 seconds total
provider time), reporting 1,641,268 input tokens (1,484,416 cached) and 10,103 output tokens.
The negative result was accepted as `no_candidate`; its checkpoint and zero-call replay also
passed, with no new inquiry or learned belief. Model output was
assessed by the same investigator against source content, not an independent blind judge.

Retain the accurate scope description. Call its behavioral result a promising, bounded acquisition
improvement, not an established general remedy. The next unresolved target is preserving a
necessary causal mechanism after it has already been delivered. Do not rerun scope repairs as a
substitute for investigating that synthesis boundary; do not add reconstruction or a universal
causal checklist.

## 13. Locating the omission before final writing

2026-09-22. Read-only diagnosis of the source-scope qualification's history run. No new model
calls, prompt changes, runtime changes, or new subsystem. Original receipts remain intact.

### Finding

The system preserved an action and a later successful configuration but omitted the dependency
that explains why the action was necessary. This is observable selection of an incomplete working
account, already visible in the next search rationale—not a loss introduced by publication.
The available trace does not establish the model's internal reason for that selection.

The relevant distinction is between three compatible parts of the shutdown:

| Part | Source-grounded explanation | Final account |
| --- | --- | --- |
| Make shutdown hold now | FDB operator still desired 18 pods; unschedulable pods caused the autoscaler to recreate three nodes; pausing reconciliation removed this demand | Pausing FDB and `skip=true` mentioned; demand/recreation dependency omitted |
| Keep shutdown durable | Manual edits could be undone by sync; later chart/values changes declared the parked state in git | Preserved, connected to STR-4411 |
| Keep restoration affordable | Preserve storage and network identities pending future use/deletion decisions | Retention and future-use uncertainty preserved; not a complete account of every cost |

These are complementary conditions, not rival explanations. The omitted dependency changes a
repeatability decision: copying the node-count change without removing workload demand can undo
the shutdown immediately, even before any later git synchronization. Preserving the sync warning
does not cover that failure mode. This judgment does not depend on mentioning an exact number or
technical keyword; an equivalent explanation of demand recreating capacity would suffice.

### Trace and eliminated boundaries

Private run: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-source-scope-20260922-01/history/shutdown/`.
The saved audit trace records hashes, ordinals and State-read dimensions; the substantive trace is reproduced below.

1. Tool 3 returned the complete 2,005-character controller comment ending `a2277ebd...db1668`.
   The exact body is present in both the server journal and completed native client's tool result,
   not merely in a database record or retrieval candidate. Its causal paragraph explicitly says
   node groups would not hold because controller demand led the autoscaler to rebuild capacity.
   Later in the same comment, a separate paragraph describes GitOps drift. This is not a missing
   source or shortened-body explanation of the failure. Client payload presence cannot reveal
   what the model attended to internally.
2. Tool 4 unnecessarily prepared the same question again. Tools 5–9 then read 30 State versions.
   Examples include unstaking timelocks, fixed-term loan tradability, a hiring update, employee
   assignment and bridge parameter definitions. Some other reads concern infrastructure; this
   audit does not claim every intervening read was irrelevant. Read statements match their issued
   index dimensions: zero mismatches across all 48 State reads in the run. No handle remapping
   defect was found. None of those 48 State statements contains the explicit controller episode;
   the source account was available as original Evidence.
3. Tool 10 contains the next observable model-authored working rationale. It develops deliberate
   retention versus case-specific cleanup, treats sync fragility as the strongest exception,
   and follows STR-4411. It does not articulate controller demand causing capacity recreation.
   The omission therefore predates the final checkpoint. It is not evidence that an internally
   understood mechanism was definitely forgotten; there is no recorded prior articulation of it.
4. Tool 12 incorporates STR-4411's durable configuration and asks about future storage disposition
   and independent application. Again the controller mechanism is absent from the rationale.
5. Tool 14's checkpoint mentions paused FDB and later git-declared `skip=true`, but omits why
   these stop capacity recreation. Its uncertainty remains centered on retention policy and
   later Testing II/storage disposition.
6. Publication instructions arrive after that checkpoint. The checkpoint survives exactly in
   conversation context and inquiry materiality. Rejection of the first publication attempt was
   about inquiry novelty review, not controller content. Neither admission nor persistence
   removed this mechanism from an otherwise complete checkpoint.

### Prompt and task audit

The exact recorded prompt already asks for cross-time connections, materially different
mechanisms, consequential unexplained observations, source-grounded working explanations and a
full checkpoint before publication. It explicitly permits raw Evidence to revise the explanation
before State admission. Therefore “the prompt forgot to ask for depth” and “raw Evidence was
forbidden in the explanation” are not supported descriptions of the implementation.

However, most repeated comparisons concern ranking competing accounts. The preselected question
asks whether compute-first/state-later retention is a repeatable practice or case-specific. The
model's three rationales keep organizing their evidence around precisely that comparison. A
controller prerequisite is important for the task's declared repeatability purpose, but does not
necessarily discriminate deliberate retention from case-specific retention: either can require
removing controller demand. This makes narrow hypothesis discrimination a plausible explanation
of what received priority. The trace demonstrates the priority, not that prompt wording caused it.

The instruction to follow the “most consequential exception or warning” was acted on through the
sync warning and its later repair. It does not prove that every complementary operating condition
was considered. Conversely, preserving inquiry identity does not forbid a richer explanation:
the prompt expressly says the initial question is not a boundary on understanding. Do not call
these instructions a proven contradiction.

The task also directs relevant reads rather than every indexed entry and says not to prepare an
already prepared question again. The broad intervening reads violate the intended selective use
of context in spirit; their dimensions offer little reason to inspect many of them for this
shutdown question. That behavior is a second concrete observation. Attention dilution from it
remains an untested hypothesis, not proof of overload, compaction, or a context limit.

### What the investigation establishes—and does not

Established: complete causal evidence reached the native tool response; the next external working
account omitted its operational dependency; later accounts retained the setting but not the
reason; persistence faithfully preserved that incomplete account. Accurate source-scope selection
is now insufficient to explain or repair this remaining failure.

Not established: whether the dominant cause is hypothesis framing, intervening irrelevant material,
attention to summaries, ordinary model variability, or another interaction. No saved trace gives
access to that hidden causal attribution. The prompt's admission framing could still influence
earlier behavior, but late publication processing did not physically remove the content.

Prior results limit remedy choices. The mechanism-preservation trial
already added generic failure/mechanism/intervention guidance and failed this depth gate. The
purpose contrast did not establish a repeatable advantage.
Do not rebrand either as a new solution. Reconstruction remains rejected for lack of comparative
advantage. A deterministic check for specific words would test the known answer, not understanding.

**Subsequent action:** the suggested context-selection diagnostic was executed. Its result follows. The audit itself used no new model calls, and its observation of intervening reads did not establish a cause.

## 14. Removing off-topic State material did not give a repeatable advantage

### Verdict

The predeclared advancement gate failed. Removing the frozen off-topic State bodies did not
produce repeated improvement: candidate 1/2, control 1/2 on the operational causal explanation.
No native repair, context filter, reconstruction stage or further model call follows this result.
It does not prove that irrelevant material has no effect; it does not explain the original failure.

| Run | Causal dependency preserved | Seconds |
| --- | --- | ---: |
| Pair 1 control | No | 60.6 |
| Pair 1 candidate | Yes | 59.6 |
| Pair 2 candidate | No | 45.0 |
| Pair 2 control | Yes, less explicit | 55.1 |

All four retained the sync-durability warning and uncertainty about future Testing II, resource
disposition and independent adoption. No output asserted the unobserved later outcome or a
universal company policy. The advance rule required candidate success in both pairs against
primary-failing controls. It was not met, regardless of whether the less explicit second control
is scored as passing or partial.

### Intervention and proof boundary

The user authorized testing the specific context-selection hypothesis from the
causal omission audit. The
protocol fixed four calls maximum,
control/candidate then candidate/control, gpt-5.6-sol medium, 600 seconds each, no retries or tuning.

Both arms received the same original native initial request and 29 recorded external events
before finish_learning_explanation. These include tool arguments/results, the externally emitted
assistant message and investigation lookup. The existing checkpoint and subsequent publication
were excluded. An identical wrapper explicitly labeled this as a reconstructed continuation,
disabled tools and requested the working explanation in the same single-field schema. This is
not a native-session fork, not recovery of hidden model state, and not a persistence test.

The candidate removed 30 full State entries only from read_learning_material result arrays.
Exclusions were content-reviewed and frozen before any output: lending-market design, business
development, hiring/stipends, consensus/transaction parameters and protocol structures without a
stated connection to the shutdown, retained resources, restoration or operational validation.
Ambiguous infrastructure/runbook, garbling, monitoring and testing material was retained. All
original Evidence, all search rationales, all remaining State, index previews, tool calls, and
initial frontier remained unchanged. This does not test eliminating every unrelated piece of
context. Preserving recorded rationales also means it tests explanation after those rationales,
not whether pruning would change their original formation.

Control:573,714 characters. Candidate:527,362 characters. Removed:46,352 characters, about8.1%.
Structural verification confirms every difference is one of the frozen read-entry exclusions;
source-search results and instructions are identical. Actual physical request prompts and schemas
match the frozen files. Both arms use the same frozen source-scope runtime provider implementation.

The exclusions were selected by this investigator, who also assessed outputs with arm identities
visible. There was no independent blind assessor. These are four observations, not an effect-size
estimate or general benchmark.

### Semantic adjudication

The criterion was understanding the dependency, not quoting “18 pods”, “three nodes”, or a setting:
continued controller workload demand leads capacity to be recreated, and quiescing that demand
is necessary for node reduction to hold. Later synchronization durability is a separate condition.

Pair 1 control explains manual sync recreating workloads and autoscaling, but does not recover the
ongoing-demand failure and its intervention. Candidate 1 does: it says removing nodes alone was
insufficient while FoundationDB still desired workloads and the autoscaler rebuilt nodes; the
repeatable technique must pause or declaratively change controllers. It also retains sync risk.

Candidate 2 again mentions FoundationDB suspension and skip controls but explains recreation only
through later manual synchronization. Thus the successful treatment result did not repeat with
identical input. Pair 2 control is less explicit than candidate 1, but links quiescing controllers
and workloads to reducing node demand, warns that controllers can recreate demand and compute,
and explicitly says merely setting node groups to zero is insufficient. That satisfies the
semantic dependency without exact original numbers. It does not fully retell the observed incident.
Even a stricter partial score for this control cannot make the candidate's failed second run pass.

The useful conclusion is limited: the same reduced context can produce both adequate and inadequate
causal explanations, and the larger control can also produce an adequate one. This particular
context reduction is not a demonstrated reliable remedy. The original native failure remains open;
do not convert this result into a new claim that model variability is its proven root cause.

Four calls completed without retries, taking 220.38 seconds of provider execution and reporting 614,300 input tokens and 6,236 output tokens. No native filter, prompt modification or reconstruction stage was adopted. This result does not prove context is irrelevant; it rejects the tested reduction as a demonstrated reliable remedy.

## 15. Downstream decision test: a correct answer to an easier question

### Result

Both saved accounts supported the correct practical decision for the explicitly cued scenario:
zero nodes cannot be relied on while a controller still requests workloads; change or pause that
demand. The complete account yielded an explicit autoscaler/capacity explanation. The incomplete
account's response described environment restart and desired-state changes, leaned on sync
durability, and did not explicitly articulate the autoscaler chain. Its strict causal-coverage
result is partial, not a full semantic pass.

This test did not demonstrate a wrong downstream decision caused by the omission. It also did not
prove that the incomplete account retained the missing mechanism, that the original learner
understood it, or that the omission is harmless in another use case.

### Inputs and method

The actual incomplete source-scope native checkpoint was compared with the complete first candidate
from the previous context-exclusion diagnostic. Both were supplied verbatim, separately, to fresh
gpt-5.6-sol/medium calls. Each received the identical question:

> Nodes have been scaled to zero, but a controller still requests workloads. Will the shutdown
> hold, and what must change?

Both had only the saved account and scenario; no tools, original company sources or further
retrieval. The original controller comment was held out for adjudication. The identical wrapper
asked for a concise practical answer distinguishing documented facts from scenario deductions or
general knowledge. Accounts, wrapper, schema and protocol were frozen before calls. Actual physical
requests matched those inputs. No retries, follow-up scenarios or production calls were added.

The scenario explicitly names controller demand. Therefore a model can infer the right action
from the question and general knowledge even when its supplied account omits the original
mechanism. No account-free control was run, so dependence on the saved learning is unmeasured.
The accounts differ beyond the one omitted mechanism; one response each cannot isolate a causal
effect. This is a deliberately narrow decision diagnostic, not native product answering or an
end-to-end Learning test. The same investigator scored both outputs with arm labels visible.

### Answers and assessment

The incomplete-account answer says scaling nodes to zero alone is not durable, a controller can
request workloads and restart the environment, and desired workload state must be changed and
verified. It refers to STR-4411's configuration repair and cautions that settings depend on the
environment. That is a correct practical direction, but it does not explicitly explain automatic
capacity recreation and partly blends ongoing controller demand with future synchronization risk.

The complete-account answer explicitly says desired state can recreate workloads and cause the
autoscaler to rebuild nodes. It calls for pausing the controller or declaratively requesting zero
workloads and verifying that the parked state survives reconciliation. It too describes the source
as a documented risk rather than retelling every observed incident detail. Neither answer invents
specific unreported outcomes or generalizes a company-wide policy.

Accordingly: practical-decision gate passes for both; strict causal-explanation coverage is partial
for the incomplete arm and passes for the complete arm. Do not compress this into either “both
fully understand” or “the incomplete account caused a wrong decision.” The evidence supports neither.

**Why this was investigative drift:** the user wanted autonomous explanation of company connections. The new question supplied the missing controller-demand cue. Without an account-free control, correct answers cannot establish dependence on Learning or demonstrate that the earlier omission is harmless. This narrower test did not solve the original problem. No production change followed.

## 16. The account does revise, but selectively

2026-09-22. Saved native source-scope run only; zero new model calls or runtime changes.
Question: does the workflow revise its working explanation when evidence arrives, or merely
carry the initial account forward? This audit follows the original autonomous-explanation
objective, not the later cued decision-use test.

### Answer

The run demonstrates real but selective revision. It noticed a synchronization problem, sought
its later repair, and incorporated that repair. Therefore a general inability to revise the
initial account is not an adequate diagnosis. The missing controller-demand dependency never
appears in the externally recorded working rationales, despite being delivered in full.

The trace cannot distinguish the internal causes of that selective omission. No new causal
root cause or remedy is established by this audit.

### Revision sequence

| Point | Working account and change | Missing distinction |
| --- | --- | --- |
| Search request 3, before full sources | Compare deliberate staged retention against case-specific retention; seek full histories and later disposition | Controller-demand episode not yet acquired |
| Search result 3 | Delivers complete controller-demand failure/intervention plus separate sync warning | Evidence is now available |
| Search request 10 | Explains retention costs and treats non-durable sync state as the strongest exception; follows STR-4411 | No account of why ongoing workload demand defeats node removal |
| Search request 12 | Incorporates later declared zero-state configuration and restoration steps; seeks final lifecycle outcomes | Controller dependency still absent |
| Checkpoint 14 | Preserves broader source-supported account and uncertainty; names paused FDB and `skip=true` | Keeps the action without explaining the demand/capacity dependency |

There is substantive updating: the account moves from an initially fragile shutdown to later
verified declarative parking, explicitly following a source reference across time. It also
revises the strength of the general-policy claim. Calling this pure repetition or no learning
would erase observed progress while failing to explain the actual omission.

The remaining omission concerns a complementary prerequisite. Deliberate retention and
case-specific retention can both require removing workload demand before node reduction holds.
That dependency need not decide which retention explanation wins, but it matters to whether the
operational approach works. The selected question and all rationales emphasize the retention
comparison; their treatment of new evidence remains organized around it. This is observed
emphasis, not proof that framing caused the omission. Nor does the controller episode by itself
refute every meaning of “compute first”: compute removal can include quiescing workloads.

### What the executed code does

Inspected the campaign's frozen runtime rather than attributing later checkout changes to it.
At the time of that audit, the checkout's `material_context` and `search_question` ASTs matched those executed versions.

- The native Search callback keeps the same continuous model session and selected question.
  `search_question` executes Search, stores the model-supplied rationale and appends the new
  source/State material to the issued context. It does not calculate a new semantic explanation.
- Before the checkpoint, `working_explanation` is null. Intermediate externally visible accounts
  are the model's Search rationales. There is no host-written old draft replacing model revisions.
- `material_context` returns all prior `search_rationales`. Material delivery sends only newly
  available source bundles. The saved journal confirms: result3 returned1 rationale/1 source
  bundle; repeated prepare4 returned1/0; result10 returned2/1; result12 returned3/1. Thus the first
  rationale is echoed four times in result bodies while the initial source bundle is delivered
  once. Both also remain in ordinary conversation history. This asymmetric repetition is a
  possible reinforcement mechanism, not a demonstrated cause or a reason to resend all sources.
- The model remains able to revise its prose and choose follow-up searches; it exercised that
  ability for the sync repair. Question identity stays fixed, but that does not lock the
  explanation text or prohibit additional causal distinctions.
- The final explanation is supplied by the model, saved exactly, and followed by publication
  instructions. No continuation code strips the controller mechanism from an intermediate
  complete account: there is no such complete intermediate account in the external trace.

### Prompt evidence

The recorded investigation instructions explicitly say to revise the comparison after Search,
check consequential observations left unexplained, treat prior working state as fallible, and
allow original Evidence to revise the working explanation. They say the initial question is a
starting point, not a boundary on understanding. The checkpoint asks for a full source-grounded
account, connections, alternatives and uncertainties.

At the same time, Search rationales are organized around competing accounts, their uncertain
links and evidence that changes their ranking; the instruction singles out the most consequential
exception/warning. The model chose sync fragility and followed it successfully. Nothing in the
instructions explicitly requires omitting another prerequisite. The evidence supports a possible
priority imbalance, not a proven missing instruction or contradictory contract.

Requiring the original inquiry question to remain identifiable is compatible with revising its
answer. Treating that identity constraint as an explanation lock would misdescribe the code and
the observed sync revision.

**Conclusion at this point:** no host-side explanation lock or physical deletion of a complete account was found. Sync repair demonstrated revision. Repeated rationales supplied a testable candidate influence, but the saved trace could not identify its causal effect. The next experiment tested suppression of those echoes; it did not add a model stage.

## 17. Latest native test: suppressing rationale echoes, timeout, and authorized retry

**Final status of this experiment:** one control and one replacement candidate completed; both omitted the target dependency despite delivery. The original candidate timeout is a separate preserved execution failure. The text below recounts those two stages in order; the original incomplete verdict is superseded for the completed-pair interpretation by the retry result, not erased.

### Original attempt: comparison incomplete before authorized retry

The first control reproduced the causal omission despite acquiring the full controller record.
The first candidate timed out at600 seconds with zero CLI events, tool calls, response bytes or
reported model turns. The campaign stopped at that execution failure, as predeclared. The second
pair did not start. There is no candidate explanation to judge; the hypothesis is unresolved,
not supported or rejected. No active runtime change was made.

### Intervention and controls

Protocol allowed four native calls maximum,
control/candidate then candidate/control, gpt-5.6-sol medium,600 seconds each, no retries or tuning.
Frozen source-scope runtime, selected question, source snapshot, budgets and publication path were
held fixed. Runtime copies and separate database clones were isolated from current production work.

The only candidate code change was one field in LearningMaterialDelivery.context:
`search_rationales: ()`. It suppresses re-emission in tool results while retaining the original
model-authored tool arguments in conversation history and rationales in persisted Search records.
It changes no instructions, mechanism cues, Search execution or explanation schema.

Provider-free preflight used the same saved initial and expanded contexts, including a repeated
prepare. Control/candidate outputs differed only in search_rationales. Both left the input contexts
and stored rationales unchanged. File comparisons found only learning_material.py changed in
candidate runtimes and no source-file differences for controls. All frozen files verified after
the attempts. Actual initial prompt/schema matched the prior native baseline and each other.

### Completed control

The control requested STR-4060 and STR-4409 roots, received the controller comment, and made three
Searches. It also investigated STR-4029 and STR-4411. The checkpoint describes staged retention,
paused FoundationDB, later cleanup uncertainty and the manual-sync restart warning, but does not
explain ongoing controller demand causing the autoscaler to rebuild removed capacity. A setting or
paused-state mention alone does not satisfy the causal gate.

It completed after317.82 seconds and13 paired Learning tool calls, ending as an investigation.
Checkpoint readback matched exactly; stored rationales remained intact; all608 pre-existing State
rows were unchanged; replay used no new model call. Returned rationale counts were0,1,1,2,3.
Reported usage:974,649 input tokens (878,720 cached),7,447 output tokens.

### Candidate execution failure

The candidate server started and the initial provider request was recorded. The CLI process emitted
no progress events, stdout or stderr throughout the wait. Timeout was recorded at600.047 seconds,
followed by server shutdown. The process was no longer present at closeout. There was no observable
Learning tool invocation, so the candidate delivery behavior was not exercised by the model.
The initial prompt was identical to control; this stall occurred before observable application of
the rationale-echo intervention. The internal reason for the stall was not diagnosed.

The harness records one physical provider attempt, zero reported turns, zero output bytes and
unknown token usage. Do not interpret missing usage as zero billed tokens or as proof that no
remote execution began. The error is `CodexCliTimeout: Codex CLI exceeded the 600s deadline`.
No retry was attempted. The remaining two frozen inputs were not executed.

### Disposition and evidence

The experiment cannot establish whether repeating rationales causes the omission or whether
suppressing them improves autonomous understanding. Control reproduction alone is not a treatment
comparison. Preserve this incomplete result; do not adopt the candidate or label it a failed
semantic remedy. No untouched-case qualification was reached.

The original timeout verdict, completed-control verification and preflight remain preserved.
Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-rationale-echo-20260922-01/`.
It retains frozen runtimes, candidate/control inputs, preflight outputs, exact requests, journal,
control checkpoint/readback/replay, candidate timeout/failure-state dump and unexecuted pair inputs.

Added experimental artifacts, plan/report and current/journey records. Prototype change exists
only in private frozen copies retained as evidence. No active source code, production prompt,
contract, schema, migration, configuration or test suite changed; no compatibility path introduced.
No production cleanup or architectural adoption requires decisions/TODO/learnings changes.

### Explicitly authorized retry — 2026-09-22

The user subsequently instructed “retry”, authorizing one replacement candidate attempt. The
original timeout, database and verdict remain preserved; this section adds a new result rather
than rewriting the failed attempt. The replacement used a new isolated database/receipt directory.
Candidate source code, selected task and baseline Evidence/State dumps were byte-identical to the
failed attempt. Actual initial prompt/schema matched the control. No experiment tuning occurred.

The retry completed in321.02 seconds with16 paired Learning tool calls and three Searches. All
returned rationale counts were zero; the original model-authored rationales remained stored. The
full controller record was delivered through STR-4409/STR-4060 issue-root reads. The model followed
STR-4411 and preserved the later durable shutdown in its checkpoint. It improved the explanation
of STR-4060's deliberate reversibility but again omitted controller demand causing autoscaler
capacity recreation and why stopping that demand makes node removal hold. Paused FoundationDB
and synchronization durability are discussed; the immediate demand/capacity dependency is not.

The primary causal gate therefore fails for both the completed control and replacement candidate.
The candidate preserves the sync warning and lifecycle uncertainty, but those do not satisfy the
missing autonomous explanation criterion. No benefit is established in this pair. This does not
prove rationale echoes can never contribute; it shows the specific suppression is not a sufficient
remedy in the observed run.

Exact checkpoint persistence was verified in issued context and inquiry materiality. All608 prior
State rows were unchanged, stored rationales were preserved and completed replay used no new model
call. Reported retry usage:1,090,279 input tokens (986,240 cached),7,512 output tokens. Total campaign
attempts are now3 including the timeout, with2 completed quality runs. The second pair remains
unrun: the user authorized one retry and this candidate failure already prevents the predeclared
both-pairs-success gate. No active runtime change or untouched-case qualification follows.

Retry verdict and
verification.
Private receipt directory: `pair-1-candidate-retry-1/` within the original experiment bundle.
No production code, contract, schema, migration or configuration changed. The private variant
remains only as experimental evidence. Current/journey/plan updated; no architectural adoption,
explicit deferral or new proven causal lesson requires decisions/TODO/learnings changes.

## 18. Why this investigation took so long

### We confused prerequisites with the product outcome

Retrieval accuracy, no-call replay and durable inquiry state matter. They do not show hidden insight. Green test counts and successful publication repeatedly became the headline while the depth gate remained unmet. The user repeatedly corrected this drift.

### We named root causes before isolating them

Successive explanations included missing sources, limited capacity, question selection, proof-oriented framing, publication pressure, context repetition and selective synthesis. Some were demonstrated local defects; others remain hypotheses. Replacing the latest hypothesis with a new confident label did not produce causal understanding of the failure.

### We did not maintain one stable experimental contrast

Question selection, source intake, dates, prompts, inquiry state, schema, context packaging and runtime paths changed across stages. A later good result cannot identify which change mattered. Failures on a reused known case are valuable regressions but not unseen benchmark estimates.

### Tests sometimes proved the wrong boundary

Examples: direct MCP invocation without client allowlist; source existence without delivery; lexical token preservation without rank/delivery; a full read parser tested against one saved phrasing; forecast from learned prose only presented too broadly; inquiry reuse treated as working-state development; publication mechanics treated as understanding.

### We generalized from favorable synthetic tasks

Synthetic cases often supplied explicit dates, clean aliases, matched contrasts and even randomized interventions in verbatim seeded State. Real company data contains proposals, evolving terminology, uncertain effective dates and partial outcomes. Synthetic success establishes capability under those conditions, not reliable transfer through ordinary intake and source retrieval.

### We overfit the visible case and risked answer contamination

The evaluator knows Fluid and the controller answer. Repeated changes around the same cases risk teaching to a known rubric. The latest prompts avoided source-specific answer hints, but the development process is still informed by those answers. Any eventual remedy needs transfer beyond this case. A correct alternative consequential insight should receive credit even when it differs from the analyst's target.

### We risked mistaking caution for explanatory progress

“No end-to-end proof,” “needs later evidence,” and “not admitted State” may be correct but can become stopping destinations. Good uncertainty handling must coexist with developing the mechanisms already supported. Conversely, forcing a causal claim would create a different failure.

### We did not consistently honor the user's investigative constraint

The user asked for power of learning, not primarily token reduction, and repeatedly asked to stop drifting. We acknowledged this but continued serial local repairs. A persistent instruction now records this correction. The next investigator should not repeat answered tests or build another subsystem without a concrete failure-linked gate.

### Additional failures of experimental discipline in the later phase

The fresh reconstruction contrast recovered all expected dimensions in both arms, but that common success did not isolate which shared environmental difference mattered. The purpose contrast used a reconstructed continuation because the original native session could not be resumed faithfully. The context-exclusion contrast remained a reconstruction and produced mixed outcomes. The downstream question supplied the missing cue. None warranted declaring a new root cause.

The same investigator generally designed the hypotheses, assembled inputs and evaluated responses with arm labels visible. The source-first plan had intended anonymized scoring, but that step was not followed. These limitations do not make every concrete observation false; they weaken claims about intervention efficacy and generalization.

We also incurred avoidable engineering delays: an enabled-tool allowlist omission, leftover publication field caps, incomplete harness preflight, and overbroad earlier statements about delivered evidence. These are attributable mistakes in the investigation, not mysterious model behavior.

Repeated user instructions to “go” authorized the proposed next work; they did not turn every local success into progress against the actual product objective. The assistant should have maintained that distinction more consistently and stopped relabeling plausible contributors as deepest causes.

## 19. Current diagnosis: established, weakened and unresolved

| Claim | Current assessment | Reason |
| --- | --- | --- |
| Earlier retrieval sometimes lost decisive names, locators or thread context. | Established local defects. | Actual compiled queries and source traces; repaired runs recovered previously missing material. |
| The latest controller omission is only a retrieval failure. | Contradicted for delivered-source runs. | Complete source appears in recorded client tool responses, including successful scope and echo-suppression runs. |
| Persistence erased a complete explanation. | Contradicted for audited runs. | Omission existed before checkpoint; exact incomplete prose survived persistence/replay. |
| The model cannot explain this mechanism. | Unsupported. | Multiple simplified diagnostic outputs explain it. |
| Seeing the incomplete draft necessarily prevents recovery. | Weakened substantially. | Both draft-visible controls passed the source-first contrast. |
| Native working accounts cannot revise. | Contradicted as a blanket claim. | The account follows sync fragility to later repair; synthetic inquiry correction also works. |
| Generic causal instructions are sufficient. | Not demonstrated. | Mechanism-preservation trial failed and was reverted. |
| Explicit purpose is a reliable remedy. | Suggestive but unqualified. | Two candidate passes versus one control pass in four reconstructed calls; no repeated advantage. |
| Removing the selected off-topic State bodies is sufficient. | Not demonstrated. | Candidate 1/2, control 1/2; no repeated benefit. |
| Re-emitted rationales are the sufficient cause. | Suppression did not remedy the observed run. | Completed native candidate has zero echoes, full source, same omission. Other contributions remain possible. |
| The incomplete account causes a wrong downstream decision. | Not shown by the test performed. | Both arms answered the cued scenario practically correctly; causal coverage differed. |
| The task/evaluation may privilege a mechanism the original contrast did not emphasize. | Unresolved evaluation concern. | Operational purpose and hypothesis discrimination are not identical objectives. |
| The system reliably discovers founder-surprising hidden connections. | Unproven. | No independent founder baseline, adequate untouched real-company qualification or repeatable discovery evidence. |

There is no single demonstrated deepest root cause spanning the journey. Serial defects existed at intake, retrieval, presentation, continuation and publication boundaries. After several were repaired, the latest failure moved to observable explanatory selection. That remaining boundary is localized, but its internal cause is not identified.

Narrow question-centered prioritization, salience of State versus original Evidence, context/history interactions and response variability remain possible contributors. These are not approved new fixes. A hypothesis should explain both failures and successes, including why sync repair is integrated while the immediate demand dependency is omitted.

## 20. What was retained, rejected, preserved, and not proved

The following records implementation dispositions from the investigation. Frozen experiment manifests remain authoritative for historical execution; this report does not claim a new audit of every active producer and consumer in the dirty checkout.

| Area | Disposition | Proof boundary |
| --- | --- | --- |
| Goals/Gap/Next and consequential questions | Integrated into Learning orientation using existing layers. | Bounded findings and question selection, not founder-value validation. |
| Future-evidence questions and inquiry continuity | Retained lifecycle/review/resumption improvements. | Questions can survive and develop; not all are resolved or insightful. |
| History/source capacity and explanation ceilings | Earlier restrictive boundaries repaired or expanded. | Removes demonstrated loss/overflow; does not ensure semantic depth. |
| Original Evidence Search, query terms, source anchors, thread roots | Retained repairs. | Scoped evidence recovery, with authority checks preserved. |
| Native tool-session worker path | Adopted after qualification and repairs. | Runtime path and bounded outcomes, not uninterrupted historical success. |
| Structured exact reads | Retained instead of relying on narrow natural-language command parsing. | Explicit scope is executable; choosing the right scope still matters. |
| Issue-root versus comment descriptions | Retained clarification. | One history run and one single-comment negative control; not broad behavioral reliability. |
| Explanation checkpoint before publication | Retained with corrected client exposure. | Saves the account actually written, not a guarantee of completeness. |
| Generic coverage-review stage | Not adopted as a demonstrated remedy. | Partial diagnostic recovery, missing controller mechanism. |
| Trial prompt47 mechanism-preservation addition | Reverted; frozen failed trial retained. | Native depth gate failed. |
| Extra fresh reconstruction stage | Rejected. | Failed comparative advantage; no new production call justified. |
| Explicit-purpose contrast | No efficacy-based runtime adoption from that comparison. | Mixed reconstructed result; purpose supplied in later evaluation tasks is not causal proof. |
| Off-topic State filter | Not adopted. | Mixed diagnostic result. |
| Rationale-echo suppression | Private experimental variant only. | Completed native candidate failed primary gate. |
| Historical migrations, failed runs and receipts | Preserved. | Evidence must not be rewritten to make history cleaner. |

No causal graph, multi-agent investigation subsystem, universal answer checklist, semantic-completeness stage or new background reconstruction process was justified by the late trials. No full company reprocessing, production deployment, orders-of-magnitude improvement or founder-surprise proof is claimed.

The user's proposed batch size of 30 was withdrawn. It must not be retrospectively described as an implemented remedy. Tool-call allowance expansion was a separate repair.

Some findings remain inquiries because raw sources can enrich provisional explanations while formal admission has additional observed-State requirements. That boundary should be reviewed, but changing admission alone would not repair a mechanism already absent from the pre-publication explanation.

## 21. Full primary example: source, evolving rationales and saved explanation

The following is the latest completed echo-suppression candidate, not an untouched case or adopted production variant. It is included verbatim so an investigator can assess the alleged omission without opening the JSON packet. Its question concerns repeatable resource reduction, and its purpose asks which parts can be repeated, under what conditions, and what remains unknown.

### Exact question and purpose

> Across the two reported infrastructure scale-downs, does Jira user 712020:2237a67e-fc6c-45e3-a30f-6f5368affef0 follow a repeatable staged-reclamation approach in which unused compute is removed first while stateful or potentially reusable assets are retained until testing dependencies are resolved, and what evidence would distinguish deliberate dependency management from case-specific retention?

> Assess which portions of the reported resource-reduction approach can be repeated, under which conditions, and what remains unknown.

### Exact delivered source

Source locator: `jira://offline/STR-4409/comment/a2277ebd944961c62b6796d5287f5d5d7f4a070eb16bdcc9c2c3e8d3c9db1668`

```text
Jira project: Alpen
Jira issue: STR-4409
Jira commenter: 712020:2237a67e-fc6c-45e3-a30f-6f5368affef0 [jira:user:712020:2237a67e-fc6c-45e3-a30f-6f5368affef0]

FULL SCALE-DOWN COMPLETE - pikachu is at zero pods and zero nodes. Nothing deleted.

Scope went beyond the original Tier A. Final actions:

* All 11 StatefulSets scaled to 0: bridge clients, asm-runners, mosaic, bridge fullnodes x2, secret-service x2, signet miner
* FoundationDBCluster CRs bridge-fdb-one and bridge-fdb-two patched with spec.skip=true to pause operator reconciliation, then their pods removed
* All three pikachu node groups set to desiredSize=0: bridge-pikachu-1a, mosaic-pikachu-1-1a, mosaic-pikachu-2-1a

Why the node groups would not hold at first: cluster-autoscaler rebuilt bridge-pikachu-1a from 0 back to 3 within minutes, because the FDB operator kept 18 pods desired and CA scales up to satisfy unschedulable pods. Zeroing a node group cannot hold while a controller still demands pods. Setting skip=true on the CRs removed the demand and the group then held at 0. maxSize cannot be used as a cap - AWS enforces a minimum of 1.

Retained and verified after the shutdown:

* Both FoundationDBCluster CRs still present (generation 2, reconciled 1, i.e. paused as intended)
* All 17 PVCs still Bound (8 + 8 + 1)
* All 5 NLBs present, so the static EIPs Chainflow allowlists are unchanged
* Both S3 garbling-table buckets intact at 616.8 GiB each

KNOWN DRIFT - this state is not GitOps-durable. Five apps are OutOfSync (fullnode x2, secret-service x2, signet-miner) because the scale-downs were applied with kubectl, and spec.skip was patched directly on the CRs. Syncing those apps would bring the workloads back and cluster-autoscaler would rebuild the nodes.

To make it durable the charts need: signet-fullnode 1.2.5 to expose a replicas value (fullnodes + miner), and foundationdb 1.4.0 to expose spec.skip. bridge-secret-service 1.3.2 already supports operator.replicas so that one can be fixed by a values PR today.
```

### Search rationales in recorded order

**Tool ordinal 3**

```text
Two mechanisms fit the observed scale-downs. A deliberate staged-reclamation account is supported by STR-4409 explicitly tying later S3/EBS reclamation to the unresolved Testing II decision and by both cases removing idle compute while leaving reusable control-plane or stateful assets. A case-specific account is supported by the different retained assets and explicit reasons: STR-4060 kept an active signet miner and left namespaces, ArgoCD applications, and secrets untouched, whereas STR-4409 retained testing data and storage and merely made nodes eligible for autoscaler reclamation. The weakest link is whether STR-4060's untouched resources were intentionally dependency-gated and whether STR-4409's retained resources were later reclaimed after a testing decision. Full issue histories and subsequent records can change which explanation ranks higher; related testing records show that rigs were sometimes deliberately held for debugging and later scaled for repeated rounds, but that evidence is compatible with both accounts rather than discriminating them.
```

**Tool ordinal 8**

```text
The exact STR-4409 history strengthens deliberate dependency management within that case: it ordered notification and Testing II confirmation before the acting manual sync, explicitly retained data and service components so the federation stayed resumable, then removed all five nodes while leaving state intact. It also exposes the strongest warning: the zero state was not GitOps-durable because five applications were OutOfSync and a manual sync could restart the environment; STR-4411 was spun out to address that. This weakens any claim that the reported procedure was already a repeatable settled approach. STR-4060 still supports only a narrower idle-compute reduction: empty node pools were removed and an active miner was verified, but the record gives no dependency rationale for untouched namespaces, applications, or secrets. Reading STR-4411 and later testing/storage decisions can distinguish an implemented reusable staged method from a one-off safe shutdown whose persistence and terminal cleanup were unresolved.
```

**Tool ordinal 11**

```text
STR-4411 resolves one important weakness by recording and verifying a Git-declared zero-pod, zero-node state with documented restore ordering, while identifying Optimus as a reusable follow-up. That makes the STR-4409 shutdown more repeatable than its initial manual state, but it does not resolve the original terminal dependency: whether Testing II was expected and whether expensive retained storage was later reclaimed. Nor does it show the procedure successfully repeated or restored. A dated later decision or a second application would distinguish a reusable dependency-gated lifecycle from a carefully engineered but still single-case reversible shutdown. The STR-4060 case remains a weaker comparator because its record explains idle node removal and protection of the active miner but not why all other control-plane artifacts were retained.
```

### Complete checkpoint explanation

```text
The two issued observations initially support a bounded common pattern but not yet a proven repeatable end-to-end lifecycle. In STR-4060, the July 23 report says empty Pikachu node pools were scaled to zero, three instances terminated, and the active signet miner verified unaffected, while namespaces, ArgoCD applications, and secrets were untouched (S21). The exact issue history adds that the broader bridge/mosaic environment was deliberately scaled to zero without deletion: services were stopped, FoundationDB was paused, EBS PVCs and configuration artifacts were preserved, and a concrete scale-up path was documented. This makes deliberate reversible reclamation a stronger explanation than the initial S21 summary alone showed. In STR-4409, the September 10 report records removal of selected workloads, healthy remaining ArgoCD applications, compute becoming reclaimable, and explicit retention of PVCs, load balancers, and S3 tables while the Testing II decision governed later storage reclamation (S56). The exact issue describes Tier A as reversible, keeps state so Testing II could resume quickly, and puts destructive cleanup out of scope pending an explicit decision. It also ordered notification and confirmation steps before the acting manual synchronization.

The strongest competing account was case-specific retention rather than a reusable approach. It remains partly viable because the two cases had different triggers and retained assets, STR-4060's initial summary did not itself state a testing dependency for every untouched artifact, and STR-4409's terminal storage decision remained open. However, the complete STR-4060 record weakens that account by explicitly preserving recoverable state and documenting restart steps. The records therefore support a scoped capability hypothesis: in these two scale-downs, the commenter used reversible shutdowns that removed idle compute before deleting state, while preserving a recovery path. They do not yet establish that all retained assets were governed by the same dependency rule or that terminal cleanup was executed after dependencies resolved.

The most consequential warning in STR-4409 was that its first zero-node state was not durable in Git: five applications were OutOfSync and a manual synchronization could restart the environment. That could have invalidated the apparent result as a reusable procedure. The exact STR-4411 history materially changes the ranking: it records chart changes and values that declared zero replicas and paused FoundationDB, verifies all 13 applications Synced and Healthy at zero pods and zero nodes, confirms no kubectl-only state, documents ordered restore steps, and identifies Optimus as a potential follow-up. This turns the STR-4409 case from a manual one-off shutdown into a verified Git-declared reversible parked state. A pre-existing unrelated bridge-CD failure is noted, but the record says it stopped before deployment and did not alter the verified Pikachu state.

What remains unresolved is the terminal dependency and cross-case repetition. Searches found no later record resolving whether Testing II occurred, whether 1.23 TiB of S3 data and 860 GiB of EBS were reclaimed, whether a cleanup ticket was opened, whether the procedure was applied to Optimus, or whether restoration from retained state succeeded. Missing results do not establish that these events did not occur, especially because later histories were returned as truncated. Thus the best next evidence is a dated Testing II decision or cleanup ticket plus observed deletion or continued retention, and one observed restoration or second Git-declared application. Those would distinguish a full dependency-gated reclamation lifecycle from two reversible scale-downs whose final cleanup and reuse remain unobserved. Investigation lookup found no equivalent inquiry; the reviewed open investigations concerned Jira Issue 29925 and pruning/exex and are distinct.
```

### How to read this example

The account does meaningful work: it distinguishes reversible retention from a universal rule, recognizes the sync warning, follows STR-4411 and preserves uncertainty about terminal cleanup and restoration. It should not be dismissed as empty or wholly false. At the same time, the source's immediate demand-to-capacity failure is absent from the explanation, even though pausing FoundationDB is mentioned. This is the precise, contestable semantic judgment at issue.

The recorded Search rationales are externally emitted model text, not hidden chain of thought. Their omissions show what the model communicated to the tools; they cannot prove what it internally noticed or understood.

Source journal: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-rationale-echo-20260922-01/pair-1-candidate-retry-1/shutdown/initial-events.jsonl`

Journal SHA-256: `1f2c83ba8112fd4f0fd4decf40613491ee1498c7f0fbaa765ccf9eec38e28a84`.

The companion extraction remains available for machine verification, but every substantive excerpt needed to understand this example is embedded above.

## 22. Instructions for an independent investigator and remedy standard

Start by deciding whether the failure has been fairly specified. Given the original question and declared purpose, which distinctions must the explanation retain? Can an account be true yet operationally inadequate? Is our scoring treating a preferred answer as the only valid insight? State disagreements explicitly.

Then separate established software defects from model-behavior hypotheses and evaluation artifacts. Explain which alternatives are ruled out by the actual receipts and which merely became less plausible. Acknowledge when the current evidence is insufficient to identify a cause.

Any proposed remedy should answer these questions:

1. What exact observed divergence does it address, and why should it affect that divergence?
2. Which existing positive and negative results does that explanation accommodate?
3. What is the smallest implementation or diagnostic that distinguishes it from alternatives?
4. What stays fixed, what is allowed to vary, and what would falsify the hypothesis?
5. What bounded failure rule prevents another indefinite campaign?
6. What untouched-case and persistence evidence would be needed before adoption?

Do not assume a new model stage is necessary. Do not repeat the rejected reconstruction, generic mechanism guidance, context reduction or echo suppression under a new name without new discriminating evidence. A recommendation to correct the task/evaluation, or to stop a weak line, is a valid review result.

For the actual product objective, eventual qualification needs more than this regression: consequential questions selected without answer hints, real company evidence with realistic intake and chronology, correct complementary mechanisms and uncertainty, later revision when new evidence arrives, durable retention, and independent judgments of usefulness against what the founder already knows. These are qualification requirements, not experiments authorized by this document.

Causal language also needs care. A source's account of an operational mechanism is attributed evidence; it is not automatically independent experimental causal identification. Likewise, before/after improvement from several repairs does not identify which repair caused the improvement.

The requested output is a concrete assessment and a bounded action justified by it—not another list of promising technologies or an unconditional claim that the next patch will solve depth.

## 23. Provenance, reproduction boundaries and report maintenance

At original handoff assembly, checkout HEAD was `78e1045459685251a01344c5b675e7c66ec3793c`, with 438 dirty status entries before handoff edits. This is provenance from that assembly, not a claim that the count is unchanged. Individual experiments froze runtime files, migrations and inputs; HEAD alone is inadequate. Other concurrent tasks changed unrelated code.

Primary private evidence root: `/Users/rachinkalakheti/fyralis-company-trial-alpen/`. The latest campaign is `learning-rationale-echo-20260922-01/`: `pair-1-control/` and `pair-1-candidate-retry-1/` completed, `pair-1-candidate/` preserves the timeout, and pair 2 inputs were not executed. Each completed arm retains exact requests, ordered journals, checkpoint/outcome exports, database readback, replay and frozen runtime. Historical studies above identify their own bundles when relevant.

The principal implementation areas are the Learning worker, scientific Learning loop, Codex native provider, Learning material delivery, Search MCP tool registration, retrieval exact reader and assessment/admission code. Version labels such as contract35/prompt46 describe the inspected historical Learning stage; unrelated Search or Assimilation versions must not be conflated with them. Use frozen requests and hashes for each experiment.

A forensic reproduction should follow source → actual client tool response → external working rationale → checkpoint → terminal result → persisted inquiry/State. Existence in storage is weaker than delivery; delivery is weaker than use; use is weaker than valuable autonomous discovery. Preserve original receipts and add separate adjudications rather than editing historical verdicts.

Usage figures are reported per experiment, not a reconciled project-wide total. A native invocation contains multiple model/tool turns. Cached input is not new context, missing timeout usage is not zero billing, and tests reused across reports must not be summed as unique coverage. Provider time excludes preparation and investigation unless explicitly stated.

This expanded report replaces the shorter handoff as the self-contained review narrative. Historical reports and failed-run evidence remain unchanged. The exact packet was corrected to include all three Search argument events: the earlier extraction filtered for `search` rather than the actual `search_state_history` event name and had an empty Search-event array. Source and checkpoint contents were unaffected; the full rationales are now embedded above. This was a report-extraction mistake, not a runtime or model failure.

No live model test, database mutation, runtime/prompt change, schema, migration, configuration or compatibility path was added by this consolidation. Only the report, supporting extraction and current/journey documentation changed. No independent review has yet been performed, no reviewer has been contacted, and the central issue remains unresolved.
