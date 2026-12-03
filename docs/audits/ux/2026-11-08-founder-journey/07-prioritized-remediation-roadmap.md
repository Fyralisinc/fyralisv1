# 07 — Prioritized remediation roadmap

This is proposed work, **not changes performed by the audit**. IDs follow the consolidated findings; stable review aliases identify the underlying evidence. The acceptance gates below are future repair requirements, not already-passing tests. No package authorizes company writes, external OAuth, paid calls, grants, allowance changes, paused-run continuation, migrations or deployment.

Start with the six High findings: missing Work attention (UX-01), inconsistent writing custody (UX-02), cross-Request evidence race (UX-03), denied cached Request state (UX-04), failed logout recovery (UX-05) and pending-save keyboard focus (UX-09). Attention requires a product-scope decision; the narrow data/custody/focus fixes need not wait for a broad redesign. Medium issues that block permitted recovery or correction should follow promptly. The optional operator acknowledgement is Low because its configuration is saved and its one-time flow remains recoverable.

## Fundamental conceptual or architectural UX changes

### F1 — Define Home's attention scope and represent incomplete knowledge

**Findings:** UX-01 / PM-01 and UX-14 / PM-02. **Owners:** product owner plus native personal-projection and frontend owners. **Priority:** first; agree scope before adding queue data.

Decide whether Home is the founder's entry for all current input or a deliberately limited Goal/Decision view. If it owns founder input, project actually attributed and currently authorized Work/Request waits with exact destination/context, while keeping the native response mechanisms distinct. Put material incompleteness beside the agenda's immediate claim. Do not fill missing assessments with stale obligations.

**Smallest acceptance gate:** use valid provider-free records for a current personal intervention, independent Decision, Work human wait, external-event wait and Request-contract question. Return Home→open the specific input→answer through its actual native boundary→return after settlement. Require the intended item to update while unrelated input survives; reuse S13's independent-staffing positive control. Repeat with an empty Goal agenda, a missing/stale assessment and revoked/restored read scope. No model generation or human-paused Work may start from merely displaying the agenda.

**Dependencies/risks:** visibility is not assignment. The producer must establish the current Person's responsibility and permissible response; exposing every accessible waiting job would create false duties. Request commitment/report/acceptance and Work reply/Decision authority remain separate. The current minimal Request browser fixtures are unsuitable for native lifecycle proof.

### F2 — Clarify the jobs behind Work, Work requests and optional contribution

**Findings:** UX-13 / PM-03 and UX-17 / PM-07. **Owners:** product/copy and frontend owners. **Priority:** after the attention-scope decision; avoid a premature object merge.

Explain outcome-first assistant execution versus a human/provider delivery agreement at entry. Distinguish an open factual question the founder may help answer from an evidenced request to this Person. Keep the exact original inquiry, method/contract scope and source support.

**Smallest acceptance gate:** unfamiliar participants choose between two outcome-only scenarios—one assistant task, one human delivery agreement—then recognize and recover from an intentionally wrong entry. In the actual permitted UI, show unassigned inquiry, assigned intervention and independent Decision variants; verify users can explain what is optional and what their action records. UI mechanics alone cannot establish comprehension. Native saves and positive completion remain separately scoped.

**Dependencies/risks:** this is partly a design hypothesis. Do not remove commitment/acceptance, trial review or publication approval merely to reduce concepts or clicks. No new backend abstraction is required before the language/entry problem is understood.

## Cross-feature workflow improvements

### W1 — Complete in-memory writing custody and make failed logout coherent

**Findings:** UX-02 / ST-02 and UX-05 / ST-01. **Owners:** frontend/session owners. **Priority:** first. These are two related repairs, not a reason to build a general storage subsystem.

Register the omitted Work teaching and Request writing with existing per-identity recovery and sign-out accounting. For logout, retain recoverable receipt identity or enter an explicit suspended state until the outcome is known; reestablish current-session events if a failed sign-out leaves the session usable.

**Smallest acceptance gates:**

- Type exact teaching narration and a Request note; navigate away/back, expire the session, reauthenticate as the same identity and resume exact text against the correct current record. Explicit sign-out offers keep/discard review. A different identity receives no old writing; canceling that switch preserves it. Restoring text sends no command.
- Fail logout before and after possible server contact. Establish actual current cookie/context before continuing; preserve or explicitly recover the same pending/saved Ask IDs and event subscription. Retry recovers the original request rather than submitting a fresh Ask. Verify successful logout still clears private workspace state and rejects late foreign responses.

**Dependencies/risks:** preserve immediate epoch fences, stream cancellation, exact command IDs and native pauses/budgets. Full reload/process loss remains the explicit memory-only boundary; PM-06 is withdrawn as a defect. Investigate the workflow epoch-key resume hypothesis before changing it; a copyable old draft is not proven lost text. Durable browser/server storage is a separate product/privacy decision.

### W2 — Bind Request evidence to its issuer and classify denied reads

**Findings:** UX-03 / AQ-F01 and UX-04 / AQ-F02. **Owners:** Request frontend/native read-contract owners. **Priority:** first.

Accept source/history responses only for their issuing Request and exact source/read generation. Distinguish authoritative current detail, transient stale orientation and denied/unavailable custody. Hide currently denied detail/source and disable affected stale commands while preserving separately owned unsent writing.

**Smallest acceptance gate:** valid native-shaped A/B records; defer source A→select B→complete B source→release A. B remains bound to B, a closed reader stays closed, and normal A→close→B reads still work. Cover actual sibling captured-Work-source/history setters because they share the observed pattern. Then detail/source success→403 reread→explicit access restoration→fresh read→permitted continuation, preserving draft text and dispatching no command from denied stale controls.

**Dependencies/risks:** current fixtures demonstrate the race/cache mechanisms but omit commitments required by normal `in_progress` Work-request issuance. Replace that setup for lifecycle acceptance; retain original failure evidence. Native authorization must remain independent. Do not solve the race by disabling all navigation during slow reads or discard writing with the denied authoritative record.

### W3 — Make reading and navigation returns reach a visible permitted destination

**Findings:** UX-06 / ST-04, UX-07 / AQ-F03, UX-19 / AQ-F04 and UX-22 / NAV-01. **Owners:** frontend navigation, Goal reading and saved-read owners. **Priority:** next; separate small fixes at the demonstrated boundaries.

Render explicit unavailable states for restricted Work/Requests URLs. Give a completed saved receipt's retry the same read authority as its initial load. Commit the currently displayed check selection when entering a check-specific flow. Returning to an answer must remove any foreground utility that would continue hiding it and restore meaningful focus.

**Smallest acceptance gates:**

- Open direct Work/Requests URLs with absent/false/true operations, after session settlement and browser Back. Restricted cases explain availability and offer Home/return without granting the feature.
- `ask=false` + authorized completed receipt: initial GET failure→same-ID explicit GET retry→visible saved result; deny/restore read access and repeat. Require zero fresh Ask POSTs. Pending/running receipts are a separate authority case.
- Automatically selected check→open personal confirmation→actual successful provider-free save→settled historical read: retain the same existing check and recorded response for reading, while historical actions remain unavailable. Compare explicit-selection control; removed conditions and new assessment/Goal versions get deliberate fallback.
- **Required UX-22 prelude:** visible answer→Home (enter answer-exploration state)→Company updates→Return to answer. The answer becomes visible immediately, the return banner resolves and focus is in its meaningful reading area. Also exercise normal Home/Goal returns and the close-Updates positive workaround; no new Ask is sent. Direct fresh answer→Updates has no return banner and is not this reproduction.

**Dependencies/risks:** reading continuity must not retain stale submission authority, restore an obsolete wait key or permit paid continuation. Preserve the exact saved answer/Goal/condition identity and private writing. [UX-22 independent characterization](evidence/updates-answer-return-vitest.log) supplements the primary S43/S44 browser observation.

## Individual feature improvements

### I1 — Supply usable business meaning at typed preparation

**Finding:** UX-16 / PM-05. **Owners:** preparation-contract, native resolver and shared-form owners. **Priority:** after the concrete error-message repair C3; reuse the existing form.

Expose the evidenced business label, explanation, authorized alternatives and relevant cardinality/numeric/date/length constraints of the selected method. Native aliases already resolve references; add a searchable picker only if actual candidate volume/ambiguity demonstrates the need.

**Smallest acceptance gate:** through the actual shared Workflow/Goal/Request consumers affected by any contract change, disclose a required reference list, bounded scalar and aware date/time; make an expected mistake, receive actionable feedback, correct explicitly and issue the same-origin Work with independent expected result verification. Include a use-only employee, locked-origin alteration, stale reference and denied-resource control. Proposals/visible values alone must not count as issued Work.

**Dependencies/risks:** any new public contract field needs producer and typed-consumer agreement, not unchecked metadata appended after construction. Preserve current method/version, source grounding, origin locks and native authority. No alias table or second permissive editor is justified by this critique.

### I2 — Make file support conditional or clearly optional

**Finding:** UX-18 / PM-08. **Owners:** Work UI/copy owners. **Priority:** next; narrow interaction wording.

Let a person/choice question lead with its answer. Present upload as optional unless the native question actually requires a file.

**Smallest acceptance gate:** text-only human question→reply→same-case completion without upload, plus genuine file request→authorized exact-revision upload→explicit answer→continuation. Check file read/upload error correction. Uploading must not submit the reply or change its native wait scope.

### I3 — Give blocked founder setup a real handoff and operator setup a completion receipt

**Findings:** UX-15 / PM-04 and UX-20 / ONB-01. **Owners:** product/operating owner and separate trial-onboarding owner. **Priority:** Medium founder handoff; Low optional operator acknowledgement.

Name the supported next step/owner for unavailable assessment or an empty capability catalog. The separate operator trial UI should show the actual saved subset/output names, `enabled:false` and its review/stop handoff. A completion view is sufficient; an editable settings system is not implied.

**Smallest acceptance gate:** verify the actual supported pilot handoff before writing its copy; use truly empty catalog data rather than E10's unselected-but-available method. For the operator service, valid discovered subset→native save→visible exact disabled-result receipt→revisit; empty/wrong selection→actionable correction→success; identical retry stays idempotent and different-byte output conflict preserves the prior file. Use disposable provider-free storage for a later filesystem gate; do not contact external OAuth/providers to prove completion feedback.

**Dependencies/risks:** the source-onboarding UI is a separately launched operator domain, not a founder signup route. Its writer is intentionally write-once/idempotent. Prechecked editable-looking controls without that explanation would create a new mismatch. No cue may imply that capture, ingestion, Learning or model execution has started.

## Component and interaction corrections

### C1 — Render each assessment explanation once

**Finding:** UX-08 / AQ-09. **Owner:** Goal conversation/answer renderer. **Priority:** next; narrow display correction.

**Gate:** reuse the exact saved Focus that duplicates three paragraphs; equivalent fallback/segment whitespace renders the explanation once with all citations. A genuinely additional fallback remains fully readable. Open sources and return to the same check/draft; do not rewrite native assessment text or apply semantic deduplication that could remove qualifications.

### C2 — Keep pending dialogs within their operable keyboard boundary

**Finding:** UX-09 / A11Y-S02. **Owner:** shared dialog-focus/component owner. **Priority:** first, independently repairable.

**Gate:** hold Goal save pending with Close as the only operable target; forward and reverse Tab remain within the modal. Complete a valid save and confirm meaningful focus; repeat a recoverable error→retained draft→corrected save. Exercise the shared helper's actual source/Decision/follow-up consumers only where the same target enumeration applies, including hidden/inert/closed-details and disabled-fieldset boundaries. Preserve Escape, exact opener restoration and protected source detours.

**Risk:** a per-dialog patch can leave the shared cause elsewhere, while a broad focus rewrite can regress working nested returns. S20's defect and S21's successful completion are both controls.

### C3 — Preserve public native correction messages through HTTP decoding

**Finding:** UX-10 / ST-05. **Owners:** workflow HTTP and shared client owners. **Priority:** next; prerequisite for evaluating more complex correction usability.

**Gate:** real native adapter 422 with a public corrective reason→shared decoder→visible specific feedback→explicit valid correction→same-origin native success. Include stale-revision and denied controls plus the existing structured `preparation_feedback` path. Preserve original text and exact command recovery. Normalize one declared error contract; do not expose arbitrary internal exceptions or automatically retry model/external work.

## Accessibility and polish

### A1 — Announce initial asynchronous read failures coherently

**Finding:** UX-11 / A11Y-S03. **Owner:** source/Decision dialog owner. **Priority:** next.

**Gate:** defer then fail original-source and Decision reads while focus stays on an existing control. With a supported screen reader, verify one meaningful failure/recovery announcement; retry authorized success, read the correct record and close to its exact opener. Avoid duplicate live messages or a focus jump that interrupts typing. The audit found missing explicit semantics/focus handling; it did not measure universal screen-reader silence.

### A2 — Preserve visible command text in accessible names

**Finding:** UX-12 / A11Y-S04. **Owner:** Goal follow-up component owner. **Priority:** next; bounded correction.

**Gate:** `Draft follow-up` appears unchanged in its accessible name, with exact condition context retained. Activate through keyboard and supported speech control; reach the correct private draft and return without sending. Adjudicate the separate Ask-dock raw axe node before treating it as another issue. Automated impact labels do not replace the task check.

### A3 — Complete the separate operator document's basic semantics

**Finding:** UX-21 / A11Y-S05. **Owner:** trial HTML formatter. **Priority:** next when this optional surface is maintained.

**Gate:** native formatter declares the actual language and one main region; the isolated copy no longer reports those omissions. Check primary-content navigation and speech language with assistive technology. Qualify narrow-screen behavior before claiming it; absent viewport metadata is not proof of actual phone failure. Preserve provider links, label/checkbox scope, operator authentication and disabled-config semantics.

**Explicit exclusion:** no remediation package exists for A11Y-S01's alleged faint workflow correction/scope labels. That candidate was withdrawn after resolving the current CSS cascade. Raw prototype axe nodes remain separately qualified; they are not automatically new production fixes.

## Execution discipline and completion criteria

Before each implementation, reproduce its focused failure against the current source or reuse an exact matching source-bound receipt. Name the changed producer/consumer and expected successful lifecycle. Implement the smallest evidenced change, then prove permitted correction/continuation and the relevant denial/stale/identity controls. Rejection alone establishes containment, not a reliable workflow.

A shared dependency permits the narrowly affected checks, not a broad audit rerun. Do not add unrelated abstractions, new persistence, new schemas, background jobs or feature flags to prepare for possible later work. Significant changes need explicit replacement/cleanup accounting; preserve native records, prior failed receipts, drafts, sources, allowances and human pauses.

Each closeout should state **requirement → affected paths → executed proof → remaining gaps**. Keep source/component mechanics, actual-browser interaction, provider-free native lifecycle, autonomous semantic quality and production operation distinct. None of the audit's synthetic Request records or authored Work replies qualifies real delivery. No application behavior was changed while writing this roadmap.
