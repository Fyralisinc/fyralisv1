# Fyralis Learning system and optimization review

Technical review brief prepared for an external expert

Date: October 11 2026, America Los Angeles. Architecture reviewed: scientific-learning-v46, scientific-learning-prompt-v58, Learning wire version 6, 132 migrations through semantic_runs/087. The latest live qualification used a frozen copy of this runtime. Code and receipt references appear in the evidence appendix.

## 1 The objective and the review request

We want Fyralis to develop autonomous, deeply connected company understanding: mechanisms behind outcomes, changes across time, contradictions, hidden constraints, and patterns whose future importance is still uncertain. A founder should receive a supported explanation that changes an expectation or decision, or exposes a worthwhile anomaly, rather than a collection of rewritten status updates and open questions.

Our engineering objective is to reduce cost and latency while making that understanding stronger. We want the host system to handle identity, authorization, exact references, durable effects and deterministic bookkeeping. We want the model to handle relevance, meaning, competing explanations, novelty, case comparison and useful uncertainty. We are asking the reviewer to identify the smallest architecture and interaction design that preserves those responsibilities with less repeated work.

The current system is one continuous model conversation per Learning pass, connected to PostgreSQL through typed MCP tools. It selects up to four questions, investigates them against observed company State and original Evidence, saves explanations, and publishes either governed learned State, an evolving inquiry, a local settlement, or a qualified decision to write nothing. No separate semantic judging model is added inside this native research path.

The latest three-question test completes successfully and produces useful connected accounts. Compared with its earlier control, reported input falls 18% and explicit source-page calls fall 60%. Fresh input rises 1.8% and total time rises 4%. This is a partial efficiency gain. We have not demonstrated a lower bill, faster whole-pass execution, autonomous discovery quality across the whole company, or full processing of the Learning backlog.

The central review question is concrete: how can we preserve full, authorized evidence and deep model reasoning while reducing acquisition volume, repeated context processing, administrative turns and host validation latency?

## 2 The company information model

Fyralis separates records, entities, observations, learned conclusions, goals and unresolved questions. That separation is important when interpreting both the research results and the system's checks.

| Concept | What it stores | Example and authority |
| --- | --- | --- |
| Evidence | An immutable captured source record, its provenance, sequence and access scope | A Jira issue comment or a captured meeting transcript section. It is original source material. |
| Object | A governed entity with a stable identity | M2, Strata, a person, customer or project. It provides identity and an owner for State. |
| Observed State | A versioned, source-grounded statement admitted during Assimilation | M2 missed a deployment target, while the retrospective reported substantial code delivery. Its support links back to Evidence. |
| State dimension | The question or property a State entry answers | What constrained M2 delivery? State versions preserve how that answer changes. |
| Synthesized or learned State | An admitted comparison or conclusion formed by Learning | A bounded recurring relationship between integration conditions and an outcome. It requires a declared comparison, observed support and falsification review. |
| Goal | A governed desired state, potentially with authorized Gap, Next and Outcome releases | A desired operational condition can orient why a finding matters. A Goal is not evidence that the condition has been achieved. |
| Inquiry or Investigation | A durable unresolved question with working understanding and next-needed evidence | What actually blocked M2 deployment? It can evolve, resolve, be rejected or be superseded. It is not a learned fact. |
| Trajectory or history | A container of an Object's observed State versions | Several dates and dimensions about Strata. An Object history is not automatically one independent empirical case. |
| Frontier | A bounded intake of changed observed State and outstanding review work | Up to 64 meaningful transitions, with existing beliefs and relevant inquiries available for orientation. |
| Seed | One selected research question in a pass | The M2 deployment question, with exact trigger versions and optional inquiry or belief target. |
| Snapshot | Frozen corpus cutoffs, scope and version information used by authorized reads | The researcher sees a reproducible company slice while current authorization still constrains what may be read or written. |
| Journal and receipt | Durable records of requests, issued context, reads, acknowledgements and effects | These enable recovery and evidence-based audits without silently rerunning a model. |

The system has two ways of knowing something. Original Evidence supplies richer source context, including facts that Assimilation may not have retained. Observed State supplies already-admitted, governed statements and their provenance. Learning can reason from both during investigation. Current learned publication and inquiry assessment references are anchored to issued observed State; raw source delivery by itself does not mint an observed-State reference or grant an Object owner.

That last boundary is a significant expressiveness question for the reviewer. A useful mechanism visible only in raw sources can enrich an explanation, yet cannot simply be relabeled as admitted observed support. A future design could reuse the existing Assimilation admission path for selected missing observations. Such a design would need qualification; it is not implemented here.

## 3 The architecture at a glance

![The information and Learning flow](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/artifacts/learning-system-expert-review-20261011/system-flow.png)

Figure 1. Upstream source processing creates the governed records that Learning investigates. Research effects feed future company understanding; journals separately retain the reasoning and execution evidence.

The active composition root constructs the Scientific Learning loop with Object State, the learned-State writer, the Investigation store, shared Retrieval and a Goal reader. It constructs the background worker around that loop. The provider exposes typed research tools through the MCP server. This is one connected runtime, with historical and standalone interfaces retained for their existing callers and receipts.

### 3 1 Source capture and Assimilation

Connectors and ingestion preserve original records as Evidence. Assimilation resolves their entity relationships and admits source-grounded Object State, Goals and appropriate inquiry effects through its own governed workflow. Learning does not replace this intake layer.

For example, a retrospective can yield an observation about a missed deployment target and a separate observation about large PRs being restarted. Assimilation records what the source establishes. Learning later asks whether review churn, architecture changes, functional-test migration or deployment wiring explain how those observations fit together.

The upstream boundary matters to power: if Assimilation omitted a material relationship, Learning's observed-State index may not expose it. Original-source Search is therefore an important escape route. Nevertheless, accessible source material and an admitted State statement remain distinct authority types.

### 3 2 Background scheduling and job ownership

BackgroundLearningWorker normally becomes due after five completed Assimilation units that have not already been accounted for by this worker scope. It handles batch and eligible single-record completions. A principal and access-scope advisory lock prevents two workers from claiming the same local job concurrently.

The worker freezes the observed-State watermark, source snapshot, completed-unit membership and fallback company owner. It creates a durable job and loops over Learning passes until the frozen pending work is drained, progress stops, or a pause or failure is recorded. One background job can therefore contain several native model sessions, even though one pass normally uses one continuous conversation.

The latest test invoked the Learning loop through an isolated qualification harness, rather than exercising the five-unit scheduler. Scheduler mechanics are part of the architecture, not newly live-qualified by this test.

### 3 3 Frontier intake and durable fair work

The frontier reader follows the learning sequence of authorized observed State. Current default intake allows up to 64 meaningful transitions; the SQL candidate scan and subsequent visibility checks are separate from that meaningful-transition limit. Existing pending work survives later passes.

Changed support for an existing learned belief becomes maintenance work. Subject opportunities are also retained durably. The pure work selector drains older maintenance while reserving a subject opportunity when available. Required subject review means the opportunity must be considered; it does not require inventing a research question. Intake capacity and execution capacity are deliberately separate.

For example, a new Strata issue may undermine a learned belief owned by M2. The maintenance obligation follows the changed support rather than requiring the new evidence to have the same Object owner. If the pass cannot execute every obligation, the unselected work remains pending.

Discovery also receives existing learned beliefs, Goal orientation, open-inquiry titles and a rotating bounded shortlist of resumable inquiries. The shortlist is orientation, not proof, and its ordering is not a model judgment of consequence. The recorded ordinary runs supplied up to 16 resumable inquiry contexts.

### 3 4 Goal orientation and live authorization

GoalLearningReader loads relevant governed Goals and accessible released Gap, Next and Outcome information. It retains dependency records so access to a released conclusion does not become authority after its underlying support becomes inaccessible.

A Goal might make a deployment constraint consequential. It cannot prove that a deployment occurred or that an engineering explanation is correct. The model is told to distinguish desired state, proposals, accepted decisions and observed outcomes.

In-flight research checks that its issued Goal versions remain current and accessible. Completed-result reading instead checks the historical Goal versions and dependency access. This distinction allows an old Learning result to remain inspectable after a Goal changes without authorizing a new publication against a stale Goal.

The latest mechanical change replaces a discarded broad company Search used only to obtain a Goal snapshot with direct snapshot capture. Goal-version, access, dependency and backend/version checks remain. There is no authorization cache that skips revocation checks.

### 3 5 Question selection

The model ordinarily chooses up to four useful questions. Existing belief challenges precede novel hypotheses. Useful inquiry resumption follows new or contrary evidence, including evidence owned by a dependency. New questions need grounded stakes or explanatory potential, not merely easy-to-answer status counts.

The instructions explicitly permit empty slots, useful latent patterns and questions that require future observations. Present answerability determines the next evidence step, not whether a grounded question deserves attention. The system should neither manufacture a finding to fill four slots nor turn every unfinished administrative detail into a permanent inquiry.

A seed includes the question, why it matters, issued trigger State versions, focus Objects and an optional existing inquiry or belief target. Trusted code verifies the references, scope and frozen obligations. The model chooses the semantic opportunity.

The latest controlled test used three previously autonomous questions and selected them in trusted code before model research. Its provider path used the existing selected-seed continuation interface. This controls topic choice for the comparison, but bypasses a fresh autonomous discovery decision. The 18,277-byte starting prompt is a fixed-question research prompt, not the normal full discovery prompt.

### 3 6 One native conversation and typed tools

The normal native provider keeps selection and the selected questions in one continuous conversation. It settles one question before preparing the next. Earlier work remains available in the model conversation, helping it connect topics and revise an account.

The MCP boundary provides selection, preparation, State material reads, history reads, Search, exact source-page reads, inquiry lookup, explanation saving and final submission. Tool results are structured data. The text content is a notice rather than a second copy of the payload.

A physical CLI session is not one inference. The model may reason and call many tools inside that session. The latest run used one physical session and 55 domain replies: 50 research operations and five inquiry lookups. Exact internal inference counts were not retained.

The native server enforces a shared 128-tool backstop. Current source-enabled native research has no separate three-Search-round ceiling. Standalone and historical interfaces retain their own bounded contracts, including a three-round setting for many versions. The test also applied a 1,800-second provider deadline and a separate one-call ledger. That ledger is qualification machinery, not a universal global budget built into every background job.

### 3 7 Material indexes and reference handles

Preparation produces a structured index of observed and synthesized State. Index rows include identity, dimension, Object, state version, history membership, a short observation preview and relevance guidance. The preview is navigation, not a complete observation.

Exact State bodies are obtained through read_learning_material, which returns up to six selected records per request with a roughly 24,000-character batch target. It returns a large first record intact rather than slicing it to fit. A partial batch explicitly returns the remaining selected IDs.

LearningHandles maps canonical identities to stable conversation-local handles such as S51 for a State version, O36 for an Object and E-prefixed handles for logical State entries. Raw Evidence IDs are a different type. Canonical IDs remain in trusted persistence. Decoding an unknown or wrong-kind handle fails rather than resolving it by similarity.

One conversation-wide delivery catalog reuses unchanged index definitions. Each question still receives its own eligible-version set. A handle visible in the wallet question does not become support in M2 unless M2's issued context authorizes it. Goal orientation and publication guidance are also reused when unchanged. Source Search results append within their question rather than replaying every previous bundle.

In the latest run, 690 index definitions were delivered, all with distinct version handles, and there were zero exact repeated definitions. The control delivered 634, also without exact repeats. The observed issue is acquisition of additional metadata, not a broken index cache.

### 3 8 State Search and original-source Search

One search_state_history operation can carry one to three subquestions, a rationale and exact source locators. It searches governed State and, when enabled, original authorized Evidence under the same frozen snapshot. The State branch discovers matching entries and relevant Object histories; the source branch returns its shared Retrieval bundle, provenance, coverage limits and source bodies.

Current acquisition widens automatically with the successful Search ordinal within a question. Width is 1 for the first round, 2 for the second and 4 thereafter. State Search can grow from eight to 32 Objects and 16 to 64 entries per subquestion. The trajectory loader can consider 24 to 96 Objects and eight to 32 versions per Object. Source budgets grow from eight to 32 results and 8,000 to 32,000 characters. Exact-source overflow can increase its character envelope up to the existing 100,000 ceiling; that retry is internal to retrieval, not another model session.

This is an important design coupling: depth in the investigation changes breadth in acquisition, even when the model follows a narrow dependency. Wider results can reveal valuable contradictions and connections. They can also introduce many previews and sources into a conversation that will be processed again on later rounds.

Search finds candidates. It does not certify full company recall or complete history. No result for a source or fact is not proof that it does not exist.

### 3 9 Complete history and source reads

An initial trajectory can omit other records while preserving every issued statement intact. The truncated-history marker means omitted records, not a clipped quotation. The model decides when the broader history could change its account.

Starting an explicit full history read selects that scope. Pages contain up to six complete authorized records and one visible lookahead determines continuation. The model must follow the returned cursor to completion before settling the question. Invisible records do not establish completion. Starting a full source read similarly selects the source's frozen authorized record family and uses explicit page offsets until the final page.

For example, two indexed M2 observations cannot establish that deployment remained blocked forever. A complete relevant history may show later deployment, a changed scope or a different failure. A large transcript may require several source pages. The host retains those pages and progress rather than accepting the model's assertion that it read everything.

Current v46 also credits complete source pages already delivered by this question's Search. It uses the existing authoritative page producer and compares every full Evidence object with delivered material under the same snapshot. An identical complete page gains a receipt; a missing or changed record retains explicit continuation. This removes duplicate delivery without granting new observed-State or owner authority. A partial Search can still incur an extra backend page probe while verifying what was actually complete.

### 3 10 Explanation and evidence freshness

The model develops a natural-language working account before publishing a formal judgment. It should explain competing mechanisms, their support, contrary cases, limiting conditions, scope, useful uncertainty and the evidence that would discriminate the alternatives.

finish_learning_explanation durably saves that account. The first explanation reply supplies publication instructions and schema; later replies reuse them and do not echo the full account. This separates explanation development from publication bookkeeping.

New Search or genuinely new complete-read material makes an older explanation stale. The host requires a refreshed explanation before a first acknowledgement of publication. Reopening an already-complete identical saved page can preserve freshness. This is a deterministic correspondence check; it does not judge whether the prose is insightful or causally sound.

### 3 11 Inquiry lookup and backlog maintenance

Before opening an inquiry, the model looks up possible existing questions and resolution needs. The lookup uses lexical and optional focus overlap to find candidates. Similarity proposes candidates; it does not establish equivalence. The model decides whether to reuse a question or explain a distinct uncertainty.

Lookup IDs grant scope-safe reuse only. They do not grant settlement authority or factual support. Settlement requires an explicitly issued inquiry and appropriate observed support. The host checks that a reviewed candidate was actually delivered, is available, open and in the same access scope. It permits partial candidate review; it does not require every fuzzy page.

The open-inquiry capacity is 1,000. It is storage/admission capacity, not a target and not a requirement to examine 1,000 questions per pass. working_state and next_needed retain useful partial understanding; progress and no-progress counters inform later activation. Repeated no-progress focus can be suppressed after the existing threshold. Current activation preserves unresolved inquiries until an explicit semantic lifecycle decision; it does not automatically expire them solely because evidence has not arrived. Older expired records remain historical evidence.

Resolution answers the local question. Rejection records a defeated premise. Supersession retires a duplicate in favor of a canonical inquiry without pretending the uncertainty was answered. A latent pattern can remain a grounded inquiry while its present value or decisive future observation is uncertain.

### 3 12 Meaning assessment and learned admission

For publication, the model specifies a comparison unit, cases, exact clauses from issued observed State, case roles, separation limits, contribution and owner. Object IDs and source counts are not proxies for real empirical independence. Several Objects may describe one event; one Object history may contain several events.

The host checks exact references, supported quotes, unique observation sets, operation/target consistency and owner eligibility. A new, retained or strengthened positive learned claim requires at least two distinct declared grounding cases and a falsification test. The implementation counts declared, nonidentical observation sets; it cannot certify their real causal independence. Narrowing, retirement and local inquiry settlement have different requirements. An inquiry can cite a real observed gap while declaring no positive grounding cases.

The model should not manufacture a second case to satisfy the minimum. A single important incident can support a worthwhile investigation or local answer. The two-case policy is a publication policy for positive empirical conclusions, not a guarantee of truth and not a mechanical law the reviewer should treat as inevitable.

The model chooses a natural owner from issued candidates. A configured company fallback can own a scoped cross-project conclusion when no narrower owner fits; it supplies neither support nor permission to generalize. A targeted revision retains its exact existing owner and target.

The Scientific loop adapts an accepted learned proposal into the existing governed Learning admission and State-writer path. It retains explicitly assessed limiting and excluded observations in provenance without counting them as positive support. This reuses a common writer but leaves multiple contract and validation layers that merit a simplification review.

### 3 13 Publication and durable recovery

The host acknowledges the exact submitted judgment before applying its effects. Inquiry updates use the Investigation store; learned conclusions stage a trusted State transition and use the existing State writer. Accepted siblings remain settled while another question is corrected. Effect receipts and digests make replay idempotent.

A capacity-blocked acknowledged result can be publication_pending, preserving the semantic work for host-side recovery. A resource checkpoint can be budget_paused, preserving issued contexts and the pending tool. Resuming that checkpoint requires current authorization and a new authorized resource allowance.

An unacknowledged interrupted model conversation is indeterminate. The host does not silently restart it and pretend it continued the same reasoning. A completed or acknowledged result can recover with zero new model calls. Durable evidence of selection is not evidence that all selected questions completed, so the worker reads pass receipts before claiming the backlog was consumed.

### 3 14 Future use and reassessment

Published learned State joins ordinary State and can be retrieved or challenged when its support changes. Inquiry working understanding and next-needed evidence guide later intake and research. Complete explanations and qualified no-candidate reasons also remain in journals.

These destinations have different retrieval visibility. A no-candidate account in a journal is auditable, but is not automatically a learned State entry or an inquiry lead for a future pass. A reviewer should examine whether useful qualified insights remain easy to rediscover across sessions. Durable storage alone does not prove future semantic reuse.

Hypothetical continuation: a later dated deployment log could show the OL/EE startup issue was corrected while one particular test still failed. Assimilation would admit the new observation. Learning could resume the existing M2 question, narrow its competing explanations and update next-needed evidence. If a reusable comparison became supported across genuinely distinct cases, it could propose a learned conclusion. That is the intended feedback loop; the latest test did not execute this future-evidence wave.

## 4 A complete worked example from the latest test

The actual M2 question was: How did M2 code delivery, its missed deployment target, difficult review cycles, and architectural change fit together, and which constraint would the later Strata service refactor and functional-test migration actually address?

The sources span successive stages. A September 2025 ServiceFramework proposal and November client plan describe architecture and testing intentions. The January/February 2026 retrospective reports shipped code, a missed deployment target and restarted PRs. April describes a functional-test migration across embedded execution and split OL/EE components. A May revision of the M3 plan reports packaging corrections and residual deployment issues before full interaction testing. Later Done statuses and local green tests cover narrower scopes.

The model must avoid a tempting compressed story: review was difficult, deployment was late, a later refactor exists, therefore the refactor fixes the original cause. The records instead support several candidate constraints and a chronology that changes the meaning of the comparison.

| Handoff | Actual interaction | What the next component can do |
| --- | --- | --- |
| Selection to preparation | The fixed harness selects the already-existing M2 question; the native tool issues its index and eligible owners | The model can read exact issued State and seek original sources. |
| State index to exact material | read_learning_material retrieves the relevant complete statements | Short previews become exact observations with provenance. |
| Research to Search | Successful Searches read the retrospective, migration and milestone-plan sources | The context expands under the frozen snapshot; complete one-record source pages gain coverage credit. |
| Failed exact source request | Operation 22 asks for STR-2179 and STR-2085 as locators; operation 24 probes jira://offline/STR-2179 | Both receive source_unavailable_in_snapshot. Neither creates a support reference. |
| Explicit correction | Operation 25 searches adjacent deployment and testing records without the unavailable exact-source request | The model continues investigating the original question and treats STR-2179 as missing. |
| Available source continuation | Operations 28 and 29 read the available original issue family | Valid complete records can inform the final comparison. |
| Research to explanation | Operation 30 saves the qualified M2 account | The formal judgment can cite the observed clauses and unresolved comparison. |
| Explanation to publication | Operation 31 submits an investigation update and is accepted | The existing inquiry retains the improved account and specific next-needed evidence. |

The submitted assessment makes a useful distinction. It labels the phases as successive parts of one M2 trajectory rather than independent delivery episodes. Every positive grounding flag in this inquiry assessment is false. The observations motivate the question and constrain the alternatives; they do not establish a recurring causal rule.

An excerpt of the actual submission follows. This is a shortened receipt excerpt, not a complete API request. The handles are those of this test conversation.

    decision: investigation
    claim_change: retained
    comparison_unit: M2 delivery and deployment across the migration plans
    observations:
      S51: "missed a mid-milestone target to deploy after removing legacy code,
            which led to substantial plan changes."
      S52: "PRs growing large and sometimes being closed and restarted."
    case roles: grounding false; falsification_test false; counterexample false
    case_separation: successive phases of one trajectory, not independent episodes
    owner_object_id: O36
    reuse_investigation_id: inv_3decd7e5917e24c18a5d69dac4f8781d

The resulting account distinguishes three mechanisms. Review/design churn may delay merge; substantial shipped code is a limiting observation. Architecture and test migration may delay validation; completed directory moves and local tests weaken a claim of no test progress, but do not establish staging success. Deployment wiring and startup may block interaction testing; the May plan reports a packaging correction and continuing issues, but does not identify the original cause of January's miss.

The retained next step is specific: recover the dated deployment issue or equivalent logs and PR sequence, compare old/new CI and staging outcomes with the accepted scope, then verify an actual transaction through OL update, checkpoint and Bitcoin inclusion. This is a useful provisional explanation with a discriminating evidence request. It neither invents a root cause nor converts an inaccessible source into a fabricated reference.

## 5 What the host validates and what the model must judge

| Boundary | Host responsibility | Model responsibility |
| --- | --- | --- |
| Identity and issuance | Known canonical IDs, correct handle type and question-local eligible set | Which entity or relationship the claim concerns |
| Access | Tenant, principal, compartments, evidence support closure and current permissions | No semantic judgment substitutes for access |
| Frozen scope | Snapshot, State watermark, exact source membership, version and request digests | Which dated scope the explanation warrants |
| Record integrity | Complete statements, exact quote spans, permitted display-format normalization | Whether a cited clause actually supports the interpretation |
| Coverage | Finish explicitly selected history/source pages; preserve pending cursors | Which additional scope is worth selecting |
| Freshness | Explanation corresponds to the current research material; current Goal/target checks | Whether new evidence changes the account |
| Inquiry reuse | Delivered candidate, same access scope, available open record and explicit review | Whether resolution needs are equivalent or materially distinct |
| Cases and contribution | Enforce declared policy and reject duplicate exact observation sets | Define comparison units, independence limits, counterexamples and new understanding |
| Ownership and lifecycle | Issued owner, exact target, supported operation and current State conditions | Natural ownership, warranted strengthening, narrowing or retirement |
| Recovery | Acknowledge before effects, idempotent receipts, no silent restart of indeterminate work | Continue acknowledged research coherently after an authorized checkpoint |

The boundary is not perfectly free of policy. Minimum grounding counts, maximum question capacity, payload envelopes, selected-scope completion and publication structures shape model work. Some are integrity/resource rules; some are scientific or product-policy choices. We want the reviewer to identify which are necessary, which duplicate another check and which constrain useful expression without enough benefit.

| Current envelope | Limit or behavior | Implication for review |
| --- | --- | --- |
| Scheduler cadence | Five qualifying completed Assimilation units | Scheduling policy, separate from the amount of research within a job |
| Frontier intake | Up to 64 meaningful transitions by default | A bounded intake; unselected obligations remain pending |
| Discovery | Up to four questions | Capacity rather than a quota; empty slots are permitted |
| Seed text | Question and why-useful fields up to 1,000 characters each | Schema length policy; this is not automatic clipping of input evidence |
| Initial owner and belief context | Up to eight owner candidates and 16 active synthesized entries | A bounded issued view; broader research can change the context |
| Search operation | One to three subquestions, each up to 1,000 characters | Multiple subqueries can increase acquisition within one tool call |
| Native research | 128 shared tool operations; no separate source-enabled three-round ceiling | Some standalone/historical contracts still bound Search rounds |
| State material and history pages | Up to six full records; approximate 24,000-character targets | Large first records stay intact and selected continuations are explicit |
| Open inquiry capacity | 1,000 | Storage capacity; titles and matching candidate packets can still grow |
| Live qualification | One physical call and a 1,800-second provider deadline | Test-specific allowance, not a guarantee of a globally bounded production job |

The qualification also refuses an initial prompt plus schema above 1,048,576 bytes. That is a transport admission check, not evidence of a provider's internal context handling. Complete discovery orientation can grow with the inquiry pool. A simplification should distinguish a deliberately bounded result set with explicit continuation from silently cutting a record or removing its qualifying clauses.

Quote matching proves a string is supported, not that it entails a conclusion. Distinct observation sets prove the model did not repeat precisely the same clauses, not that the cases are independent. Successful publication proves governed execution, not semantic completeness or founder usefulness.

## 6 The latest controlled live test

The source contains 335 already-processed Alpen batches, with an observed-State watermark of 3,119. That number is a sequence boundary, not a count of all records read in this test. One frontier exposed 64 entries and three fixed questions were investigated. This was not a Learning sweep of all 335 batches or the full sequence backlog.

The control used frozen v43 continuous research. The current run used v46/prompt58. Both used GPT-6 Sol with high reasoning, the same principal, fixed clock, exact source membership, snapshot, discovery input and selected questions. The initial research prompt and response schema also matched exactly. Before migration, all 118 logical table roots matched. The earlier control was preserved and analyzed again; it was not rerun in this one-call allowance.

The current test allowed one physical model session, 128 shared tool operations and a 1,800-second provider deadline. Its 25-million byte/token allowance fields are pre-dispatch/terminal accounting gates, not exact live per-inference caps. The old four-call ledger stayed closed and unchanged. The new ledger closed after one call.

| Result | Earlier continuous control | Latest current run |
| --- | --- | --- |
| Physical model sessions | 1 | 1 |
| Completed topics | 3 | 3 |
| Outcomes | Three provisional investigation accounts | Two existing inquiry updates and one qualified no-candidate account |
| New inquiries | The third comparison opened another inquiry | Zero |
| Learned-State writes | Zero | Zero |
| Unexpected source probes | No comparable source-unavailable error in this control | Two unavailable-source Search requests, explicitly corrected |
| Submission correction | One invalid clause-dimension request rejected then corrected | All three submissions accepted on their first final submission |
| Fresh-process replay | Earlier replay completed without another model | Completed with zero calls and all 118 roots unchanged |

The wallet account preserves EVM signing portability versus chain services, product scope, custody/privacy and status tracking. It adds later Explorer checkpoint/QA observations and a hardware-signer exception as qualified clues. The M2 account develops the competing constraints described above. The third account separates EIP-7685 input semantics, Bitcoin inbox handling, empty-proof validity, sender admission and the DA ordered-update/status problem. It identifies existing narrower inquiries and declines a new composite one. Its substantive explanation remains in the completed reason.

Manual receipt-grounded review passed the named quality floor: those distinctions, contrary evidence, honest uncertainty and next discriminating evidence remain useful. This is not blind evaluation, complete independent adjudication of every claim, autonomous question-selection proof or broad failure-rate evidence. The ordinary source misses did not fail the quality gate because the model corrected the requests and preserved their uncertainty.

The 68 affected component/native/provider-free tests from the preceding repair cover complete/partial source delivery, source-miss correction, publication, history visibility, Goal authority, pause/replay and migrations. They are separate evidence from this actual model run. Original source and canonical databases remained identical across all 118 table roots. The completed independent evaluation was archived and removed; the full bundle, source freeze and receipts remain. Archive restoration was not executed. The original Alpen run stays paused.

## 7 Token accounting and why input becomes so large

![Reported input and the cumulative context mechanism](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/artifacts/learning-system-expert-review-20261011/token-flow.png)

Figure 2. Cached input is part of total input. A tool-rich session can repeatedly process its earlier context even when the tool layer delivers each new record only once.

| Provider reported measure | Control | Current | Change |
| --- | ---: | ---: | ---: |
| Total input tokens | 7,685,205 | 6,302,621 | -18.0% |
| Cached input tokens | 7,501,312 | 6,115,328 | -18.5% |
| Fresh input tokens | 183,893 | 187,293 | +1.8% |
| Output tokens | 19,750 | 16,939 | -14.2% |
| Reasoning output within output | 2,929 | 2,890 | Included above |
| Whole-pass seconds | 899.91 | 935.68 | +4.0% |

We count one terminal turn.completed usage event per physical session. Its repeated appearance in a completion summary is not another charge or another measured inference. Fresh input is total minus cached input. Reasoning output is included in output, not added again. Missing terminal usage in a failed session must remain unknown, not zero.

The current cache share is about 97.0%, versus 97.6% in the control. The 18% reduction in total input is therefore mostly reduced cached processing. Fresh input increased by 3,400 tokens. Output fell by 2,811. Without provider billing receipts or applicable separate rates, those facts cannot establish a dollar saving. This is a Codex CLI session with reported telemetry, not a logged sequence of individually billed API requests.

The starting prompt was only 18,277 UTF-8 bytes, and the final completion response was only 80 bytes. Neither describes the work. During the session the model generates Search questions, arguments, explanations, quotes, cases and assessments. The tools introduce substantial new material. Later reasoning can reuse the accumulated earlier material as input.

A deliberately simple illustrative calculation shows the mechanism. Suppose an initial context is 10,000 tokens and each of ten sequential rounds adds 5,000. If eleven inferences each use all preceding context, their aggregate input is 10,000 + 15,000 + ... + 60,000 = 385,000 tokens. Only 60,000 tokens entered that final context. This is an illustration, not a reconstruction of the provider's internal scheduling in our test.

The value of caching, processing latency and billing depend on the provider. Our host records complete packets and tool boundaries, but not exact per-inference context, internal compaction or per-tool billed tokens. An absence of a compaction marker cannot prove that the provider performed none. We can prove host packet integrity and explicit page coverage; we cannot prove how every token was attended to internally.

## 8 The emitted payload breakdown

We have three different byte measurements. The starting prompt is one input string. Direct MCP HTTP observations include protocol envelopes and other traffic; current cumulative response bytes are 1,206,986. Normalized domain replies serialize each result as compact UTF-8 JSON. Those are contained within transport activity and must not be added to it as separate evidence deliveries. Bytes are not tokens.

The earlier brief reported research replies only. The following table includes the five inquiry lookups as well, giving a complete domain-reply decomposition. The current total is 1,117,335 bytes versus 1,196,066 for the control, a 6.6% decrease. Research-only totals are 1,053,573 versus 1,159,623, a 9.1% decrease.

| Domain reply producer | Control calls | Control bytes | Current calls | Current bytes |
| --- | ---: | ---: | ---: | ---: |
| State and original-source Search | 6 | 544,954 | 9 | 631,141 |
| Complete source pages | 25 | 391,888 | 10 | 135,721 |
| Exact State material | 11 | 99,460 | 13 | 125,099 |
| Preparation | 4 | 81,016 | 5 | 93,147 |
| Inquiry lookup | 5 | 36,443 | 5 | 63,762 |
| Complete Object history pages | 2 | 10,964 | 7 | 37,504 |
| Explanation acknowledgement and first publication guidance | 3 | 30,566 | 3 | 30,566 |
| Submission feedback or acknowledgement | 4 | 775 | 3 | 395 |
| Total | 60 | 1,196,066 | 55 | 1,117,335 |

Search accounts for 56.5% of current domain-reply bytes. Source pages account for 12.1%, exact State reads 11.2%, preparation 8.3%, inquiry lookup 5.7%, history pages 3.4% and explanation guidance 2.7%. These shares describe payload producers, not exact fractions of the model's 6.30 million input tokens.

The current nine Search attempts include seven successful rounds and two rejected exact-source requests. The rejected bodies are small. Their extra interaction can still cause a large existing context to be processed again. M2 performs three successful rounds versus two in the control, causing its third round to use the wider acquisition envelope.

Within current Search replies, serialized index values occupy 336,758 bytes and source-search bundles 243,262 bytes. The equivalent control values are 302,959 and 199,408. Other fields include truncated-history IDs, eligibility sets, owners, cumulative rationales and progress. These field-value sizes exclude keys and delimiters and are diagnostic subtotals, not another additive transport measurement.

The largest new source-page reduction is in the third topic: explicit pages fall from 15 to four. M2's explicit source pages fall from seven to three; wallet pages remain three. The automatic completion receipt removes a mechanical reason to reread exact delivered bodies, but different model choices and different final outcomes also affect these totals. We cannot attribute every avoided page to that one code change.

| Research topic | Control research replies | Current research replies | Interpretation |
| --- | ---: | ---: | --- |
| Wallet integration | 238,343 bytes | 241,637 bytes | Similar volume; current adds qualified data-path clues. |
| M2 deployment | 303,222 bytes | 436,118 bytes | More Search, source-gap correction and useful later milestone evidence. |
| Execution and bridge comparison | 618,058 bytes | 375,818 bytes | Fewer source pages and a qualified composite decline. |

The per-topic rows exclude inquiry-lookup replies and sum to research-only payload totals. Exact per-topic model token consumption is not available. Tool-argument generation is another output cost: current research arguments total 38,629 compact bytes, including 12,597 for explanations and 11,905 for final submissions. The corresponding control arguments total 49,180 bytes. Lookup arguments are recorded separately and are not included in those subtotals.

The old three-session audit helps establish recurrence. It recorded 25,796,323 input tokens, including 25,176,704 cached and 619,619 fresh, plus 68,624 output over 2,800.8 seconds. Its 186 substantive replies totaled 4,291,370 bytes; Search contributed 52.1%. Those sessions produced ten provisional accounts and no learned State. The 97.6% cache share did not make them small. They were different work and must not be pooled with the latest matched test as a causal performance estimate.

## 9 Latency and mechanical work

The latest provider session took 890.90 seconds; the full pass took 935.68. The approximately 44.78 seconds outside that interval includes host setup, selection/preparation orchestration and final result assembly. It is an elapsed boundary measurement, not a complete breakdown of that overhead.

The recorded pass timer wraps run_pass_with_tools after qualification preparation. Database copying, forward migrations, initial frontier preparation and later source/replay audits are outside that timer. The earlier control uses the same boundary. This is a matched runtime measurement, not production source-to-Learning job latency or the user's total wait for the qualification.

Receipt timestamps also measure each research tool's argument-to-result interval. The table sums those intervals by tool. It omits lookup timing where matched argument timestamps are unavailable, may include overlapping work, and does not isolate individual SQL operations. It is not a critical-path profile.

| Tool | Control summed seconds | Current summed seconds | What changed |
| --- | ---: | ---: | --- |
| Preparation | 86.67 | 65.50 | Five current calls versus four control calls |
| State material reads | 0.03 | 0.06 | Already-issued in-memory record delivery is small |
| Search | 183.89 | 243.78 | More attempts and broader successful acquisition |
| Source pages | 37.72 | 12.19 | Fewer explicit pages |
| History pages | 21.95 | 51.63 | Seven reads versus two |
| Explanation save | 38.91 | 16.92 | Three saves in each run |
| Submission and publication | 201.05 | 80.67 | Three current submissions versus four, with different decisions |

Preparation, explanation and publication are visibly faster in these aggregates. Search and history expand. The lower aggregate host intervals coexist with a slower complete pass. The remaining difference cannot simply be assigned to model inference: unmeasured lookups, thinking, transport, tool scheduling and other overhead remain mixed. This is precisely why local speed improvements are not whole-run speed proof.

An earlier read-only profile isolates a more controlled mechanical case. Ten pages of 59 Strata records returned identical full bodies, page boundaries and cursors. Original history handling performed 391 visibility evaluations; the revised paging performed 139. Paging alone changed 117.93 seconds to 119.21, so it did not prove a speed gain. Profiling located the expensive discarded Goal bootstrap. Direct snapshot capture reduced the same page slice to 77.65 seconds, about 34% below the original, with the same hash. Most remaining time was still in Goal validation. These sequential measurements are one slice under changing load/cache conditions.

We currently lack a query-level profile splitting Goal version loading, feedback dependency authorization, source membership checks, State Search, trajectory expansion and hydration. That measurement gap limits how confidently we can choose the next host-side optimization.

## 10 What we tried and what survived

The history matters because several appealing optimizations changed behavior enough to erase their expected savings.

| Intervention | Executed result | Current disposition |
| --- | --- | --- |
| Reuse stable Goal orientation, index definitions and publication guidance; acknowledge saved explanations without echo | Exact reconstruction of 186 prior replies and typed native roundtrips demonstrated 14.73% less reply data in the retained delivery proof | Retained. Byte savings alone do not establish live token savings. |
| Relax exhaustive fuzzy inquiry-page instructions while preserving delivered review and exact reuse | Host already permitted partial review; native correction/publication and scope controls passed | Retained. Further pages remain available when useful. |
| Explicit focused or expanded Search experiment | Candidate input 4.09M to 6.05M and time 10.3 to 15.4 minutes; Search four to eight, with different questions and added findings | Retired. The comparison was confounded and the efficiency gate failed. |
| Fresh model conversation for each investigation with earlier saved accounts accessible | Same fixed topics: control completed three in 899.9 seconds; candidate completed two and timed out at 1,876.2 seconds; research 55 to 113 and Search six to 20 | Retired. Useful additional findings did not offset added work and handoff overhead. Third terminal usage remained unknown. |
| Bound repeated history visibility work and reuse complete Search-delivered source pages | Actual native complete/partial/correction/publication/pause gates passed; identical 59-record history showed fewer checks | Retained in v46. Paging alone did not improve measured time. |
| Capture Goal snapshots without discarded broad retrieval | Same snapshot and authority gates passed; the measured history slice fell to 77.65 seconds | Retained in v46. No skipped Goal/access checks or authorization cache. |
| Latest combined mechanical qualification | Total input down 18%, fresh input up 1.8%, output down 14.2%, time up 4%, all three topics completed | Partial gain. Full pre-registered efficiency gate remains unmet. |

The split-session failure contains a concrete late-stage defect. Search had already delivered the complete three-record Bridge source. Near the deadline, submission demanded an additional source-page receipt. The duplicate read completed, but invalidated the saved explanation; refresh and publication did not finish before timeout. v46 credits verified identical Search delivery. Removing that duplicate requirement alone does not prove the failed pass would complete: its submission already began with little time left.

The deep audit also found 687 repeated metadata rows across fresh frames, approximately 393 KB, and about 159 seconds between candidate processes. Within each frame the index cache worked. The first candidate topic did more research before any split occurred. Therefore partitioning alone is not the established cause of the whole regression, and repeated framing is only one contributor.

## 11 The most useful simplification questions

The following are review candidates, not implemented changes or demonstrated savings.

### 11 1 Keep a small executable core

The essential loop is: issue authorized context, let the model investigate, save the account, validate exact support and intended effect, publish idempotently, and revisit when evidence changes. The reviewer should examine every additional contract, projection and compatibility layer against that loop. Current scientific, legacy learned-admission, native wire and batch contracts create several transformations. Some preserve necessary historical or standalone behavior; some checks may be expressible once at the correct boundary.

A useful review output would identify an exact producer, consumer and invariant for each proposed removal. Eliminating an early reference check is safe only if rejected references cannot gain authority before an equivalent later check. Completed replay and fresh publication have different authorization needs and should retain that distinction.

### 11 2 Let research depth vary without automatically multiplying acquisition breadth

The current width schedule is a clear candidate for change. A narrow question about one deployment issue receives a wider context simply because it is the third Search. The reviewer could propose exact source, owner, date or dependency filters, or an explicit exploration/expansion decision using shared Retrieval. Broader access must remain available for hidden relationships and contrary cases.

The earlier focused/expanded experiment failed its live cost gate, so its flag or wording should not be reintroduced as an assumed win. A new acquisition core should first demonstrate that it retrieves the decisive material and preserves useful unexpected connections. Its full-session cost must then be compared. Fewer candidates or shorter initial replies cannot establish that by themselves.

### 11 3 Make delivered evidence and completion one mechanical fact

v46 already reuses the canonical source-page producer for Search coverage. Could acquisition issue an authoritative delivery receipt directly so the host avoids probing the same page family again? The design should retain exact frozen membership, current access, full-body equality and replay, while avoiding a second evidence path or a model-declared completeness flag.

The aim is to simplify the existing coverage implementation. A proposal should name how Search, explicit pages and resumed contexts share one receipt contract and how old receipts remain readable. It should not require the model to understand additional implementation details.

### 11 4 Optimize authorization queries while preserving current permissions

Every research operation can revalidate seed/Goal context and support. The discarded Goal bootstrap was demonstrably wasteful; remaining Goal validation was still the dominant history-slice wait. Query-plan and dependency-level profiling should precede new caches or architecture.

Potential local work includes batching exact support checks, reducing repeated object/Goal hydration and reading the minimal current version/dependency records. Those are hypotheses until measured. Frozen evidence cutoffs do not freeze permission revocation or current Goal status. A faster implementation must still reject changed or inaccessible authority and permit supported corrected publication through the actual native boundary.

### 11 5 Reduce unnecessary rounds through a clearer research interaction

A model can generate a broad Search, inspect an index, read a few records, request a larger source family, refresh an explanation and then discover a remaining coverage requirement. Each interaction can revisit a long conversation. The reviewer should distinguish necessary investigation from bookkeeping that the host could resolve earlier.

Useful questions include whether preparation can show the exact actionable source locators already available, whether Search can return its coverage status more plainly, and whether publication readiness can be reported with the saved explanation. Such changes should express existing facts; they should not force a research recipe, weaken source checks or replace semantic investigation with procedural quotas.

### 11 6 Preserve the long term value of provisional and declined accounts

The latest third topic contains useful distinctions but creates no new inquiry or learned State. Its explanation is durable in a journal. Is that sufficient for future discovery, or will later research repeat it? The reviewer should inspect this actual retention path before proposing another memory layer.

We want important unresolved patterns to remain discoverable without filling the backlog with trivial questions. Existing inquiry working_state is one route; scoped search over already-stored qualified accounts may be another. Neither journal count nor a new summary subsystem proves semantic reuse. A future-evidence test should demonstrate that the system retrieves and revises the earlier account without a leading prompt supplying the missing mechanism.

### 11 7 Reassess publication policy and schema burden

The model currently authors comparison units, case flags, exact quotes, separation explanations, contribution labels, ownership, prose, resolution needs and a formal proposal. The host enforces reference and lifecycle consistency as well as the two-case/falsification policy. This can protect meaning, but generates structured output and correction work.

The reviewer should ask which fields support a concrete downstream invariant and which repeat the working explanation. A smaller typed judgment could preserve exact observation references and the model's meaningful distinctions while letting the host derive more mechanics. A policy that permits useful bounded conclusions from one incident would be a semantic publication change, not merely token optimization; it needs its own qualification. Ordinary inquiry gaps should remain publishable without manufactured grounding cases.

### 11 8 Borrow proven shared mechanics and retain a fair direct agent baseline

Assimilation already owns governed source intake and shared entity/State operations; Learning uses shared Retrieval, State and inquiry stores. More reuse may be possible in evidence issuance, typed correction and publication rather than creating another retrieval or admission stack. The reviewer should compare the actual producer/consumer contracts before consolidating them.

We should also compare Fyralis with a capable direct model plus company-data tools on the same frozen data and a later correction. Fyralis should earn its additional machinery through durable, revisable, scope-safe understanding and reduced repeated work. Successful plumbing or a large number of stored objects is not sufficient product-value evidence.

## 12 A qualification sequence for a proposed optimization

First, name the observed expense or expressiveness restriction and the exact invariant being preserved or intentionally changed. Identify every active producer and consumer. Implement and prove the smallest local core before adding persistence, caches, summaries or orchestration around it.

Then test acquisition and successful correction with providers forbidden where appropriate. Preserve full evidence, quote fidelity, source membership, per-question eligibility, Goal/dependency revocation, target/owner rules, incomplete-read handling, accepted siblings and zero-model replay. A rejection-only test proves containment, not the user's successful interaction.

Next, use separately authorized matched live runs. Measure all physical calls, retries, failed attempts, terminal usage, missing usage, fresh/cached/output tokens, complete elapsed time and domain payload. Add query-level and model-round telemetry where the actual provider exposes it; do not fabricate per-tool inference attribution from payload bytes. Record useful additional work rather than labeling every larger packet waste.

Finally, assess autonomous selection, discovery of hidden connections, correction under later evidence, scoped learned publication, useful uncertainty and future reuse. Include an unavailable source, a misleading local success, a real local settlement, an existing equivalent inquiry, a valuable latent pattern and a claim requiring revision. Keep the intended answers out of the research prompt. Allow ordinary misses that receive explicit correction; require preserved authority and honest limits.

The latest pre-registered efficiency gate asked for three completed topics, lower total and fresh input, no increase in complete-pass time and no material loss in the named semantic distinctions. It failed the fresh/time conditions while passing completion and manual quality. Those small increases may be noise, but the gate cannot be rewritten after seeing the result. A future gate should state material tolerances and replication requirements in advance. No new live allowance or broader Alpen continuation is authorized by this report.

## 13 Questions for the expert reviewer

1. What is the smallest core that preserves autonomous, evidence-grounded and revisable understanding? Which present layers can be removed, and which invariants would move?
2. Where does the host unnecessarily make semantic decisions, or require the model to perform bookkeeping that the host can derive?
3. How should retrieval balance precise follow-up and broad discovery without automatically widening every later Search?
4. Can full-body delivery and selected-scope coverage use one simple authoritative receipt across Search, exact reads and resumption?
5. Which current authorization queries cause the largest waits, and what minimal query changes preserve revocation and support closure?
6. Which assessment fields and the two-case publication policy improve quality in practice, and which restrict expressive useful learning?
7. How should provisional and no-candidate accounts remain available when later evidence changes their relevance, using existing storage where possible?
8. Which additional measurements would distinguish useful depth from protocol churn and permit a credible cost/latency claim?
9. What evidence would justify changing the conversation boundary, given the failed split-session comparison?
10. What matched task and later-correction test would show that Fyralis offers more value than a competent direct model with company-data access?

We would like a ranked set of small changes, with affected paths, expected benefit, semantic risks, a minimal executable gate and explicit items to remove. We prefer an evidence-based simplification over a new general framework.

## 14 Evidence and source appendix

This report is a read-only architecture and receipt analysis plus document creation. It performs no new model call, company migration, worker continuation or runtime implementation. The current checkout is a shared working tree; the frozen live-run source is stronger provenance for that test than a Git commit alone.

| Area | Source entry point |
| --- | --- |
| Runtime wiring | [src/fyralis/app/compose.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/compose.py:119), scientific_learning_loop construction |
| Scheduling and multi-pass jobs | [src/fyralis/app/learning_worker.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/learning_worker.py:29), run_once, _claim and _execute |
| Frontier and research host | [src/fyralis/semantic_loop/scientific_learning.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:1213), _claim_frontier_chunk, run_pass_with_tools, _prepare_native_question |
| Fair pending work | [src/fyralis/semantic_loop/learning_work.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_work.py:1) and [learning_pending.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_pending.py) |
| Native model protocol | [src/fyralis/providers/codex_cli.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_cli.py:2376), run_learning_pass_with_tools |
| Tool boundary and shared backstop | [src/fyralis/providers/codex_search_mcp.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1), Learning pass registration and interceptor |
| Material delivery and exact reads | [src/fyralis/providers/learning_material.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/learning_material.py:197), material_context, read_material, LearningMaterialDelivery |
| Reference issuance and decoding | [src/fyralis/providers/learning_handles.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/learning_handles.py:1) and [learning_wire.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/learning_wire.py) |
| Snapshot and source membership | [src/fyralis/retrieval/postgres.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/retrieval/postgres.py:413), freeze_snapshot and read_source_page |
| Goal feedback authority | [src/fyralis/app/learning_goals.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/learning_goals.py:35) and [semantic_loop/learning_goals.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_goals.py) |
| Scientific judgment checks | [src/fyralis/semantic_loop/learning_assessment.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:80), assess_learning_meaning |
| Shared learned State admission and writer | [src/fyralis/semantic_loop/learning.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning.py:516), build_learning_state_transition and PostgresLearningStateWriter |
| Inquiry novelty and lifecycle | [src/fyralis/semantic_loop/inquiry_lookup.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:1) and [investigations.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/investigations.py) |
| Model usage ledger | [src/fyralis/providers/conversation_usage.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/conversation_usage.py:1) and [codex_transport.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_transport.py) |

Current reviewer-specific derived measurements and source hashes are retained in [receipt breakdown](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/artifacts/learning-system-expert-review-20261011/receipt-breakdown.json) and [source manifest](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/artifacts/learning-system-expert-review-20261011/source-manifest.json). They can reproduce the all-domain, per-topic, index and Search-field byte calculations. The table above uses repository-relative locations so a reviewer with a source copy can find the components.

The primary implementation and test records are [mechanical repair](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-mechanical-reuse-20261011.md), [latest actual-model qualification](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-mechanical-live-20261011.md), [original token audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-token-investigation-20261011.md), [failed conversation experiment](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-investigation-sessions-20261011.md), and [deep failed-run audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/learning-session-split-investigation-20261011.md).

The latest raw receipt bundle is /Users/rachinkalakheti/fyralis-company-trial-alpen/learning-mechanical-live-20261011-01. It includes dataset and preregistration records; a frozen runtime and source manifest; full requests, ordered tool arguments/results and diagnostic events; saved outcomes and tables; comparison data; the closed one-call ledger; source invariance and replay proofs; and the archived completed database. The earlier matched control and failed split candidate remain under learning-investigation-pair-20261011-01. These local files are not automatically available to an external reviewer. The narrative, examples and quantitative tables in this report are self-contained; additional raw company records should be supplied separately if the reviewer needs to audit every claim.
