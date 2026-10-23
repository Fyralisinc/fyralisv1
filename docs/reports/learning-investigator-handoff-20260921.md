# Learning depth failure: investigator handoff and repair history

**Prepared:** 2026-09-21 local time (some receipts are dated September 22 UTC).  
**Project:** Fyralis.  
**Purpose:** Enable an independent investigator to reconstruct what failed, distinguish repaired defects from unresolved reasoning failures, challenge our diagnoses, and recommend an evidence-backed remedy.  
**Status:** The intended outcome remains unproven. This is not a success report.

## 1. Executive finding

The product goal is a system that autonomously develops useful, deeply connected understanding of a company: consequential questions, hidden patterns, changes in dependencies over time, explanatory mechanisms, and implications that can surprise an informed founder.

We repeatedly improved necessary machinery—source access, query compilation, context delivery, inquiry persistence, prompt sequencing and tool wiring—without consistently demonstrating that those improvements solved that goal. Several defects were real and have bounded evidence of repair. Others were hypotheses about model behavior. We did not consistently keep those categories separate in our communication or experimental decisions.

The most recent verified failure is **selective synthesis of available evidence**. A model received an explicit account of a failed shutdown, the controller/autoscaler mechanism that caused it, the successful intervention, and a separate future restart risk. It omitted the operational causal sequence from its saved explanation. A generic review recovered several other omissions but still omitted that sequence. A targeted, general mechanism-preservation prompt change also failed a native live qualification and was removed.

However, an earlier diagnostic using the same model family and reasoning setting explained that exact mechanism correctly. Therefore:

- Missing retrieval is not a sufficient explanation for the latest failure.
- Publication did not delete the missing mechanism; it was absent before publication.
- Inherent inability to understand the mechanism is not established.
- A particular internal cause—attention dilution, anchoring, task competition, compression, model variability—has **not** been isolated.
- No result here establishes reliable founder-surprising insight, a general causal-discovery capability, or an orders-of-magnitude improvement.

The strongest architectural observation is that the system explicitly checks authority, references, lifecycle and publication validity, but has no demonstrated reliable check that the explanation accounts for consequential evidence. That asymmetry is a plausible contributor, not proof that another validator or schema will fix it.

## 2. Read this evidence in the right order

For a fast investigation, start with:

1. Sections 5 and 6 below: concrete Koshi and shutdown cases.
2. Section 7: latest experiment ledger, including the positive diagnostic that prevents a simple incapacity diagnosis.
3. Section 9: established causes versus unresolved hypotheses.
4. Section 12: precise receipts and code entry points.
5. The full chronological inventory in section 4 and linked historical reports.

**Evidence hierarchy:** exact frozen request/tool result/response and database receipt > reproducible trace > contemporaneous report > current code for historical behavior > conversational diagnosis. A later report must not silently overwrite the verdict of an earlier run.

Older chronology below is reconstructed from repository reports read for this handoff. The latest five experiment usage/verdict files and current runtime entry points were also inspected directly. This handoff does not claim an independent replay of every historical experiment, complete accounting of every call, or reconstruction of hidden model reasoning.

### Current checkout provenance

The checkout HEAD is `78e1045459685251a01344c5b675e7c66ec3793c`, with extensive uncommitted shared changes. HEAD alone does not identify the executed implementation. Individual private bundles freeze source/migration files and hashes. Other tasks have changed unrelated assimilation, identity and product code; those changes must not be reset or attributed to Learning.

Current inspected Learning constants are contract **v35**, prompt **v46**. The failed prompt47 trial is preserved only in its frozen bundle and historical plan/report. Retrieval structured-read work is documented at compiler v6 / fusion v5. Inspect the frozen request snapshot for each experiment rather than applying those labels retrospectively.

## 3. What the system does—and what the tests actually measure

### 3.1 Relevant data and authority boundaries

- Original **Evidence** is the canonical source authority.
- Assimilation creates attributed **observed Object State**, which orients Learning and supplies its formal observed-State grounding.
- **Synthesized State** records admitted Learning findings; it is not independent observed proof.
- **Goals, Gap and Next** orient what matters and what evidence could change a decision. Plans or expectations are not observed outcomes.
- **Investigations/inquiries** retain unresolved questions, provisional understanding and next evidence needs.
- Learning can now search original Evidence as well as State. Raw sources may develop a provisional explanation, but must not be quoted as though their full text were an admitted State statement.

This distinction explains why some rich source-supported explanations end as inquiries rather than learned beliefs. It does not justify dropping those explanations from inquiry prose. Conversely, merely admitting more source-only assertions as learned State would not fix the demonstrated omission before publication.

### 3.2 Current native path

The background worker invokes one continuous tool session per frozen Learning pass. The model selects questions, reads indexed State material, uses Search, and saves an explanation through `finish_learning_explanation`. The tool then exposes publication instructions/schema. Submission follows the normal admission and inquiry rules.

The checkpoint persists explanation text and Search-round count in existing conversation JSON. Further Search makes the prior checkpoint stale; the text survives but must be refreshed. Final outcome/inquiry materialization preserves the provisional explanation alongside the publication assessment. Acknowledged recovery and completed replay avoid new model calls. Unacknowledged sessions are not silently restarted.

Explicit standalone/component entry points remain. Earlier tests and the former worker used standalone repeated requests. Do not assume a test exercised the native path because that path existed in code.

### 3.3 Separate these proof claims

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

## 4. Chronological repair and experiment inventory

Dates reflect report dates. Within a date, order follows the documented causal sequence rather than pretending every timestamp is known. Tests overlap and must not be summed into a unique global test count.

### 4.1 Early selection, temporal depth and preservation work — September 19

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

Sources: [retrospective](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-depth-retrospective-20260919.md), [contrast](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-contrast-qualification-20260919.md), [framing](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-framing-and-goal-integration-20260919.md), [Goal live](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-goal-live-20260919.md), [hidden mechanisms](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-hidden-mechanisms-20260919.md), [temporal depth](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-temporal-depth-20260919.md), [drain](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-temporal-drain-20260919.md), [expandable context](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-expandable-context-20260919.md), [boundary trace](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-boundary-trace-20260919.md), [explanatory selection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanatory-depth-20260919.md), [Morrow](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-unseen-discovery-20260919.md).

Important lesson already available then: **delivery, assessment detail, saved prose and downstream answering are different information boundaries.** The later controller omission is not the first occurrence of selective omission.

### 4.2 Valuable questions and future evidence — September 20

1. Founder-value research and a six-dimension rubric separated consequence, grounding, additional understanding, discrimination, scope/calibration and next evidence. This was a draft evaluation instrument, not validated founder preferences.
2. A concrete prompt tension was removed: question importance no longer depended on answerability from present history. v25/prompt33 reused existing inquiry lifecycle to retain questions for future evidence, evolving working state and next-needed. Learning-origin inquiries stopped expiring merely because unrelated Evidence accumulated.
3. Bracken's45-observation synthetic fixture selected four substantive questions. Two distinct inquiries failed persistence because semantic novelty instructions did not match lexical review-coverage requirements.
4. v26/prompt34 repaired that admission mismatch through explicit candidate review and constrained existing repair machinery. Two questions survived; later evidence advanced them. A separate validation failure required a retry, so this was not uninterrupted end-to-end success.
5. Alpen document-proxy Learning selected eight questions; seven became open inquiries, no synthesized State. Some questions were useful, others elaborated explicit source risks. Founder surprise was not measured. The agent supplied a document-derived baseline when the user requested it; this was not an actual founder interview.
6. v27/prompt35 added authorized original-Evidence Search alongside State. The first live retry made zero Searches and reused the unresolved inquiry: available tools were not automatically used.
7. Prompt36 asked Learning to check accessible sources before concluding evidence was missing. The bounded retry searched twice and delivered seven distinct originals, but still did not establish the hidden answer.

Sources: [rubric](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-founder-question-rubric-20260920.md), [question selection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-question-selection-20260920.md), [future evidence](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-future-evidence-20260920.md), [inquiry review](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-inquiry-review-20260920.md), [Alpen](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-real-company-discovery-20260920.md), [source access](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-source-search-20260920.md), [check before deferral](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-check-before-deferral-20260920.md).

The requested batch-size increase to30 was subsequently withdrawn by the user. It was not an authorized solution to the depth problem. Later changes to total tool allowance must not be confused with that batch request.

### 4.3 Koshi intake, missing bridge fact and prompt repairs — September 21

The intended question was whether changed financing dependencies undermined an earlier borrowing-to-card design while a narrower demo could still appear successful. See section5 for exact facts and uncertainty.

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

Sources: [intake](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-state-intake-20260921.md), [discovery](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-discovery-20260921.md), [directed](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-directed-20260921.md), [credit link](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-credit-link-20260921.md), [core postmortem](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-core-postmortem-20260921.md), [prompt audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-prompt-audit-20260921.md), [repair candidates](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-repair-20260921.md).

### 4.4 Selection, retrieval and handoff repairs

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

Sources: [selection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-selection-20260921.md), [retrieval trace](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-retrieval-trace-20260921.md), [blind spots](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-blindspot-audit-20260921.md), [handoff repair](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-handoff-repair-20260921.md).

### 4.5 Native-session adoption and infrastructure case

A later autonomous pass used26,351 original Evidence records,608 observed State versions, three Goal versions and six existing inquiries. Four questions were selected without target hints. All four investigations hit the standalone provider input ceiling before saving final findings.

One request contained214 distinct State versions repeated505 times and reached1,049,514 characters; the provider limit was1,048,576. This was an actual request-construction defect, not proof that the model could not reason deeply.

The worker was switched to the existing native-session path after integrating prior improvements. Source results append once per question; rationale persists; long records remain readable; total Learning tool allowance rose32→128, while per-question Search allowance remained. Legacy downstream1,000-character publication caps were also removed.104 focused tests passed. Across separate bounded runs/recovery, four selected questions reached three inquiries and one learned belief; this was **not** one uninterrupted successful four-question run.

The adoption qualification itself had three distinct failures worth preserving: candidate 01 lost its network stream after 189.9 seconds before submission; candidate 02 saved the first three inquiries but exhausted the old 32-tool guard on question4; candidate 03 submitted a 1,166-character explanation that the leftover 1,000-character publication adapter rejected after durable acknowledgement. Candidate04 recovered that exact acknowledged output with the model forbidden. The larger 128-tool limit was qualified separately; it was not retroactively exercised by candidate 02. This sequence must not be described as one clean four-question success.

A quality audit then found that the infrastructure finding was modest and missed ten accessible exact issue/comment records. A natural-language exact-read parser repair passed its saved-case test, but failed a new live phrasing. Structured `source_reads` fixed that interface through actual native tool use. All ten target records reached the first Search in the next qualification, yet the explanation still omitted key costs and dependencies.

Sources: [autonomous latest](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-autonomous-latest-20260921.md), [native adoption](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-native-adoption-20260921.md), [outcome audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-insight-audit-20260921.md), [named-source repair](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-named-source-repair-20260921.md), [live parser failure](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-named-source-live-20260921.md), [structured reads](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-structured-source-repair-20260921.md).

## 5. Worked case A: Koshi's changed funding dependency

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

## 6. Worked case B: shutdown, controller demand and retained state

### 6.1 The original question

The fourth autonomously selected question asked whether the same Jira user's two scale-downs reflected a repeatable staged-reclamation approach—unused compute removed while reusable/stateful assets awaited testing decisions—or case-specific retention.

Subsequent runs pinned that question. They are repair regressions, not fresh autonomous discovery. The original analyst review already judged this question less consequential than the other three unless it went beyond recognizing an explicit routine.

### 6.2 The important evidence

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

### 6.3 Useful contrasting cases the model found

- **STR-4135:** Disposable FDB state and12 PVCs were deleted, reclaiming about 240 GiB. Full-node data survived because it was required; deployment configuration remained for regenesis. This challenges a mechanical compute-first/storage-later rule.
- **STR-4433:** In the earlier reasoning diagnostic, after testing, selected S3/PVC state was deleted while chain state was retained to avoid regeneration/refunding/restaking. That source explicitly supported shutdown ordering. This record was not identical to the later review's third-case packet.
- **STR-3883:** The coverage review connected one-operator-then-two stale-cache deletion while preserving the current cache and avoiding re-download. This was genuinely present in supplied sources, not an invented rescue example.

### 6.4 Exact omission trace

In checkpoint-live02, events.jsonl line77 contains the second Search result, including the controller passage at `source_searches[0].results.visible_evidence[6]`, the STR-4060 warning at index7 and STR-4409 root at index9. Line118 is the final Search result/rationale; line140 is the saved explanation. These are one-based lines of that specific immutable bundle.

All three Search rounds were used. The final Search pursued STR-4135 as a valid contrary case. Therefore our earlier claim that the model simply stopped early was too strong. More Search was unnecessary to articulate already delivered mechanisms, although resolving follow-ups could require it.

In coverage-review01, the full controller comment is `delivered_source_records[9]`. The exact JSON-escaped text appears in the physical prompt; the paragraph begins at character109202 of127115. The output cites that same comment for its later sync warning but omits the earlier failed intervention and resolution. The process exits normally with valid structured output. There is no observed output-cap truncation.

This establishes delivery through the recorded request/tool boundary. It does not prove every sentence received attention, or expose internal reasoning. Server-side tool logs alone are also not universal proof of identical client-side model presentation; compare the actual client transcript when available.

## 7. Latest experiment ledger: results, not narratives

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

## 8. Pitfalls in the engineering and investigation process

### 8.1 We confused prerequisites with the product outcome

Retrieval accuracy, no-call replay and durable inquiry state matter. They do not show hidden insight. Green test counts and successful publication repeatedly became the headline while the depth gate remained unmet. The user repeatedly corrected this drift.

### 8.2 We named root causes before isolating them

Successive explanations included missing sources, limited capacity, question selection, proof-oriented framing, publication pressure, context repetition and selective synthesis. Some were demonstrated local defects; others remain hypotheses. Replacing the latest hypothesis with a new confident label did not produce causal understanding of the failure.

### 8.3 We did not maintain one stable experimental contrast

Question selection, source intake, dates, prompts, inquiry state, schema, context packaging and runtime paths changed across stages. A later good result cannot identify which change mattered. Failures on a reused known case are valuable regressions but not unseen benchmark estimates.

### 8.4 Tests sometimes proved the wrong boundary

Examples: direct MCP invocation without client allowlist; source existence without delivery; lexical token preservation without rank/delivery; a full read parser tested against one saved phrasing; forecast from learned prose only presented too broadly; inquiry reuse treated as working-state development; publication mechanics treated as understanding.

### 8.5 We generalized from favorable synthetic tasks

Synthetic cases often supplied explicit dates, clean aliases, matched contrasts and even randomized interventions in verbatim seeded State. Real company data contains proposals, evolving terminology, uncertain effective dates and partial outcomes. Synthetic success establishes capability under those conditions, not reliable transfer through ordinary intake and source retrieval.

### 8.6 We overfit the visible case and risked answer contamination

The evaluator knows Fluid and the controller answer. Repeated changes around the same cases risk teaching to a known rubric. The latest prompts avoided source-specific answer hints, but the development process is still informed by those answers. Any eventual remedy needs transfer beyond this case. A correct alternative consequential insight should receive credit even when it differs from the analyst's target.

### 8.7 We risked mistaking caution for explanatory progress

“No end-to-end proof,” “needs later evidence,” and “not admitted State” may be correct but can become stopping destinations. Good uncertainty handling must coexist with developing the mechanisms already supported. Conversely, forcing a causal claim would create a different failure.

### 8.8 We did not consistently honor the user's investigative constraint

The user asked for power of learning, not primarily token reduction, and repeatedly asked to stop drifting. We acknowledged this but continued serial local repairs. A persistent instruction now records this correction. The next investigator should not repeat answered tests or build another subsystem without a concrete failure-linked gate.

## 9. Established facts versus causal hypotheses

| Proposition | Status | Reason |
| --- | --- | --- |
| Longest-eight query selection lost decisive subject terms | Established historical defect | Replayed exact requests; direct predicates; corrected delivery/use afterward |
| Some early failures lacked necessary intake/context | Established | KOSHI-112 absent, then normally assimilated |
| Exact source identity was lost through natural-language parsing | Established | Saved phrasing pass, new phrasing failure, structured native read success |
| Repeated context exceeded provider ceiling | Established | Measured request sizes and repeated immutable versions |
| Explanation text was cut by legacy field limits in earlier candidates | Established | Exact-limit unfinished outputs and remaining downstream cap |
| Latest omission happened before publication | Established | Checkpoint/output lacked mechanism; saved text preserved exactly |
| Latest source passage was present | Established at recorded request/tool boundary | Exact source content and locator in saved material |
| Same model can explain controller mechanism | Demonstrated once in earlier diagnostic | Explicit correct causal sequence and qualifications |
| Model never noticed or understood that paragraph | Not established | Omitted output does not reveal internal cognition |
| Question anchoring causes the omission | Plausible | Output stays organized around original comparison; no controlled isolation |
| Publication pressure is the root cause | Weakened as sole explanation | Omission persisted before publication and in publication-free review |
| Context load or position causes omission | Plausible | Different packet sizes/positions; no matched positional or load test |
| More Search would solve it | Unsupported for already delivered mechanism | Source was available; budget allocation may affect follow-up only |
| Generic review is sufficient | Not supported | Partial recovery, full gate failed |
| Explicit causal-episode instruction is sufficient | Not supported in native trial | Trial47 failed and was reverted |
| Hard semantic completeness checks will solve it | Untested proposal | A second model can repeat omissions; deterministic keyword gates can overfit |

## 10. Questions and remedy directions for the independent investigator

These are **not** a request to run an unbounded new campaign. First inspect existing receipts and state what uncertainty remains. Choose a discriminating intervention only if it changes a decision.

1. **Model-facing presentation:** Verify the actual client transcript for long structured tool outputs. Did the model receive full structuredContent, a rendered/truncated view, or different portions across calls? The coverage diagnostic's exact prompt supports intact input there; do not transfer that certainty automatically to every native turn.
2. **Selection versus expression:** Does the model use the controller prerequisite when answering a new decision question yet omit it from explanatory prose? If so, the failure differs from inability to reason about it. Such a test must be reported as directed capability, not discovery.
3. **Anchoring versus context load:** Existing positive and negative packets differ in read-State count, sources, prior explanation, task and history. A matched contrast should change only one of these, with identical evidence and output latitude. Do not attribute clean-context success to publication removal alone.
4. **Materiality:** Why does the original comparison select one episode but not another? Score whether a preserved mechanism changes an actual decision, not whether it contains expected terms or every available detail.
5. **Temporal reconciliation:** The trial47 output omitted later closure despite delivery. Is the issue source chronology, attention to observed State over source updates, or failure to reconcile newer facts into the current account? This may be broader than causal-chain preservation.
6. **Stopping condition:** Does the system terminate because an admissible answer exists rather than because the consequential uncertainty has been developed? The host validates structural eligibility, not semantic coverage. Any changed stopping rule must demonstrate useful additional understanding without forced speculation or endless searching.

Candidate remedies worth evaluating only against those diagnoses:

- A source-grounded, decision-relevant mechanism account before summarization, separating observed failure, successful intervention and future recurrence. The prose-only version already failed; merely repeating it is not a new remedy.
- Deterministic deduplication and source-aware presentation that makes temporal episodes inspectable without discarding original text. Do not truncate away exceptions or assume smaller context is inherently better.
- A genuinely independent omission check that can point to an unaccounted source clause and explain its decision consequence. The generic self-review already gave a partial result; a new reviewer must have a distinct demonstrated advantage.
- Explicit return from answer drafting to investigation when material contradictions or causal prerequisites remain unexplained. Avoid requiring all uncertainty to be resolved before retaining useful provisional understanding.

Minimum decision rule for any remedy: recover materially correct mechanisms and qualifications in the actual native path; preserve them durably; avoid new false claims; then demonstrate transfer to an untouched case. Separate discovery, explanation coverage, prediction and founder value. If the bounded gate fails, state failure and stop or revert the candidate rather than accumulating unproven machinery.

## 11. Where the implementation stands now

### Retained

- Goal-oriented and future-evidence question guidance.
- Inquiry review/resumption repairs and expanded explanation capacity.
- Original Evidence Search with authority and snapshot checks.
- Query-term/ranking/anchor/Slack-parent repairs and structured source reads.
- Native worker session, append-only per-question source delivery and call-free recovery/replay.
- Prompt46 explanation checkpoint before publication and corrected tool allowlist.

### Not retained or not established

- Generic coverage-review diagnostic is not a production stage.
- Trial47 causal-episode instruction is reverted.
- No new causal graph, multi-agent investigator, completeness model, schema or background process was introduced by these last trials.
- No production deployment, full company reprocessing, founder-surprise validation or causal failure-rate reduction is established.
- Earlier synthetic/pinned successes do not establish reliable autonomous real-company insight.

## 12. Evidence map and reproducibility

Private evidence root: `/Users/rachinkalakheti/fyralis-company-trial-alpen/`.
Private company material is not copied wholesale into this repository report. The cited source locators identify snapshot records, not public URLs. An investigator needs authorized access to the private bundles; linked summaries alone cannot replace raw evidence.

| Bundle suffix | Inspect first |
| --- | --- |
| learning-reasoning-diagnostic-20260921-01 | diagnostic-input.json, call-001-request.json, outcome.json, verdict.json |
| learning-explanation-checkpoint-live-20260921-01 | failure.json, events.jsonl, actual command in call-001-request.json, quality-verdict.json |
| learning-explanation-checkpoint-live-20260921-02 | events.jsonl lines77/118/140; saved-explanation.txt; outcome/replay/verification/quality-verdict.json |
| learning-coverage-review-20260921-01 | diagnostic-input.json record9; call-001-request.json; outcome.json; preflight.json and verdict.json |
| learning-mechanism-preservation-live-20260921-01 | frozen runtime prompt47; all Search results; checkpoint; outcome/replay/verification/verdict.json |
| learning-handoff-repair-20260921-01 | original queries, source delivery, inquiry working-state exports and verification |
| learning-koshi-explanation-repair-20260921-01 through05 | sequential candidate prompts/responses, truncations, validation failure and separate recovery receipts referenced by report |

Other useful read-only audit artifacts:

- `artifacts/learning-core-postmortem-20260921/audit.py`, `audit.json`, `input-hashes.json`.
- `artifacts/learning-prompt-audit-20260921/` exact rendered instructions and audit results.
- `artifacts/learning-handoff-repair-20260921/core-gate.json` and `live-verification.json`.
- `artifacts/learning-insight-audit-20260921/` missed exact target records and source review.
- `artifacts/learning-explanation-checkpoint-20260921/tests.xml`:74 focused tests after allowlist fix.
- `artifacts/learning-mechanism-preservation-20260921/tests.xml`:26 native tests for failed trial, not depth proof.
- Private `learning-depth-trace-20260921.json`: exact extracted mechanisms, source-events digest, Search budget trajectory and checkpoint.

### Current code entry points

- `src/fyralis/app/learning_worker.py:369`: active native pass dispatch.
- `src/fyralis/semantic_loop/scientific_learning.py:117`: contract/prompt versions.
- Same file`:1553`: explanation persistence;`:1585`: submission gate.
- Same file`:4103`: final application;`:4674`: inquiry source basis;`:5023`: shared reasoning guidance.
- `src/fyralis/providers/codex_cli.py:1528`: native pass;`:1625`: checkpoint releases publication instructions;`:1901`: client tool configuration.
- `src/fyralis/providers/codex_search_mcp.py`: actual tool registration and argument contract.
- `src/fyralis/semantic_loop/learning_assessment.py`: grounding and falsification checks.
- `src/fyralis/providers/learning_material.py`: model-facing State material projection.
- `tests/semantic_loop/test_native_learning_pass.py`: checkpoint freshness/preservation, actual MCP invocation and enabled-tool assertions.

Line numbers are current-checkout navigation aids; frozen runtime hashes are the historical authority.

### Safe reconstruction sequence

1. Read the bundle's scope/preflight and input/runtime manifests before the outcome.
2. Verify file hashes; record model, effort, snapshot, prompt/contract, Search budget and selection method.
3. Extract actual question and all delivered/read material without evaluator answers.
4. Compare source fact → tool response → checkpoint → acknowledged output → persisted inquiry/State.
5. Record omitted, contradicted, qualified and preserved claims separately.
6. Review elapsed time and reported usage without equating cached input with novel context or top-level calls with inference turns.
7. Keep any new adjudication separate from original receipts. Do not mutate historical databases or overwrite failures.

No new live model call, runtime change or database mutation was performed to produce this handoff.

## 13. Final instruction to the investigator

Do not assume our latest diagnosis is correct. The strongest contribution would be to identify the earliest reproducible divergence, show why the proposed cause predicts that divergence, and demonstrate a remedy at that exact boundary without weakening grounding or manufacturing insight.

The user has already spent a long sequence of turns redirecting this investigation toward depth. Avoid another series of loosely connected improvements. A concrete negative result is preferable to another claim that a necessary prerequisite has solved the central problem.

## Appendix: linked report inventory

The following September19–21 reports preserve additional detail and historical boundaries. A link is not an endorsement of every diagnosis in that report; later evidence may weaken it.

- [Why autonomous Learning stopped at partial explanations — 2026-09-19](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-autonomous-discovery-audit-20260919.md)
- [Latest autonomous Learning qualification — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-autonomous-latest-20260921.md)
- [Founder review packet — provisional autonomous leads](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-autonomous-review-packet-20260921.md)
- [Learning handoff blind-spot audit — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-blindspot-audit-20260921.md)
- [Learning information-boundary trace — 2026-09-19](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-boundary-trace-20260919.md)
- [Check sources before deferring Learning — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-check-before-deferral-20260920.md)
- [Current-main Learning contrast qualification — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-contrast-qualification-20260919.md)
- [Controller-demand omission investigation — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-controller-omission-20260921.md)
- [Learning core postmortem — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-core-postmortem-20260921.md)
- [Learning evidence-coverage diagnostic — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-coverage-review-20260921.md)
- [Learning depth retrospective — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-depth-retrospective-20260919.md)
- [Learning depth failure trace — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-depth-trace-20260921.md)
- [Expandable Learning context — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-expandable-context-20260919.md)
- [Learning explanation checkpoint — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-checkpoint-20260921.md)
- [Repaired Learning checkpoint live qualification — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-checkpoint-live-20260921.md)
- [Learning explanation repair — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-repair-20260921.md)
- [Learning explanation selection — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanation-selection-20260921.md)
- [Autonomous explanatory Learning — 2026-09-19](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-explanatory-depth-20260919.md)
- [What makes a Learning question valuable to a founder?](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-founder-question-research-20260920.md)
- [Founder-value question rubric v1 — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-founder-question-rubric-20260920.md)
- [Learning framing experiment and Goal integration — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-framing-and-goal-integration-20260919.md)
- [Learning can retain questions for future evidence — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-future-evidence-20260920.md)
- [Latest Goal-informed Learning live run — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-goal-live-20260919.md)
- [Learning retrieval and handoff repair — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-handoff-repair-20260921.md)
- [Hidden-pattern, prediction and causal-discrimination pilot — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-hidden-mechanisms-20260919.md)
- [Learning inquiry review repair — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-inquiry-review-20260920.md)
- [Learning saved-outcome quality audit — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-insight-audit-20260921.md)
- [Koshi credit-link diagnostic — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-credit-link-20260921.md)
- [Directed Koshi Learning diagnostic — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-directed-20260921.md)
- [Koshi State-based discovery — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-discovery-20260921.md)
- [Koshi State-based discovery test — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-koshi-state-intake-20260921.md)
- [Mechanism-preservation repair trial — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-mechanism-preservation-20260921.md)
- [Named-source repair live regression — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-named-source-live-20260921.md)
- [Learning named-source repair — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-named-source-repair-20260921.md)
- [Learning native-session adoption — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-native-adoption-20260921.md)
- [Learning prompt audit — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-prompt-audit-20260921.md)
- [Autonomous founder-value question selection — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-question-selection-20260920.md)
- [Alpen autonomous Learning: document-proxy test, 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-real-company-discovery-20260920.md)
- [Real-company Learning test readiness — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-real-company-readiness-20260920.md)
- [Learning reasoning diagnostic — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-reasoning-diagnostic-20260921.md)
- [Learning retrieval trace — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-retrieval-trace-20260921.md)
- [Learning source access and one-question retry — 2026-09-20](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-source-search-20260920.md)
- [Structured source reads and consequence review — 2026-09-21](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-structured-source-repair-20260921.md)
- [Supported temporal answering — 2026-09-19](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-supported-answer-20260919.md)
- [Temporal-depth stress test — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-temporal-depth-20260919.md)
- [Temporal Learning backlog continuation — September 19, 2026](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-temporal-drain-20260919.md)
- [Frozen autonomous Learning on a new company history — 2026-09-19](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-unseen-discovery-20260919.md)

## Appendix: current code navigation

- [src/fyralis/app/learning_worker.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/learning_worker.py:369)
- [src/fyralis/semantic_loop/scientific_learning.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:117)
- [src/fyralis/providers/codex_cli.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_cli.py:1528)
- [src/fyralis/providers/codex_search_mcp.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_search_mcp.py:906)
- [src/fyralis/semantic_loop/learning_assessment.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:1)
- [src/fyralis/providers/learning_material.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/learning_material.py:1)
- [tests/semantic_loop/test_native_learning_pass.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/tests/semantic_loop/test_native_learning_pass.py:1)
