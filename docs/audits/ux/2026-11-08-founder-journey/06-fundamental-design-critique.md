# 06 — Fundamental design critique

Audit scope: the current founder React product, with separately identified synthetic/prototype and optional operator-onboarding evidence. This is a critique of the implemented experience, not a redesign specification or an implementation authorization. Finding identifiers use the consolidated `UX-01` format; original review aliases are retained where useful.

Fyralis has useful native distinctions, but asks the founder to coordinate too much of their presentation. Intent, current understanding, a proposed next move, a human commitment, issued Work and an assessed effect are different things. The product becomes difficult when the user must know which subsystem owns the next question, which writing survives, whether a saved contribution changed understanding, or which screen still hides the result they requested. Reducing the number of native objects would not repair those gaps.

## The founder's natural model

An overloaded founder's interaction can be organized around five questions. This is a design hypothesis grounded in the task persona and current product purpose, not a participant-tested replacement architecture.

| Founder question | What the implementation supports | Where the experience diverges |
| --- | --- | --- |
| What needs me, and what is still uncertain? | Current personal Goal interventions and independent Decision requests, with source-backed scope and coverage disclosures. | Home omits Work human waits and the delivery-contract queue; missing assessment coverage is less prominent than the quiet agenda. UX-01/14. |
| What outcome are we trying to achieve, and why? | Goal intent, current or historical assessment, completion checks, relationships, observed company context and original sources. | Useful context exists. The remaining question is whether a first-time founder can explain the important company mechanism without already knowing the right Goal or Ask prompt; this has not been tested with a founder. |
| What can I do here, and what will it cause? | Separately confirmed decisions, contributions, adoption, Work and method publication. | Work versus Work requests, optional inquiry versus personal assignment, and the unconditional file instruction require interpretation at entry. UX-13/17/18. |
| Was my action recorded, carried out, accepted or found effective? | Native receipts distinguish those states and preserve source evidence. | Lost correction details, repeated assessment prose, post-reply selection changes and missing operator completion cues interrupt recognition of the result. UX-08/10/19/20. |
| Can I leave and return without losing my place or writing? | Shared identity-bound drafts, saved reads, native journals and explicit current-version review. | Some Work/Request writing bypasses shared custody; failed logout clears recovery pointers; restricted routes and read-only retry can strand the return journey. UX-02/05/06/07. The observed Updates→Return to answer issue is addressed below as UX-22. |

The public interaction model can be small—**outcome, understanding, my input, work/result and evidence**—while native commitment, scope, version and authority remain precise underneath. The audit does not establish that every internal detail should be hidden. Review of a future reusable method, a human delivery promise or a consequential choice may need those distinctions to be visible.

## 1. The attention contract is fragmented

The deepest product problem is the gap between “Needs your attention” and the independent places that can require input. Home's waiting type and native producer cover Decisions, approvals and delegations. Work has a separate human-decision wait, and Work requests have their own role-dependent information/commitment/acceptance lifecycle. The founder must remember to check the appropriate destination.

The primary's fictional Work sequence shows the actual current UI exposing a human question in Work while Home contains no entry for it. This supports UX-01's cross-surface omission; it does not prove that every readable job is assigned to the current Person. Request-contract wait omission has source evidence rather than a complete native four-role runtime journey. [Product review](reviews/product-critique-draft.md), [E03 Work question](evidence/E03-waiting-work-detail.dom.txt), [E04 Home](evidence/E04-home-missing-work-attention.dom.txt).

Conservative assessment filtering is appropriate: an old intervention must not become a current obligation. The design problem in UX-14 is that uncertainty about the agenda is placed behind disclosures while the immediate view can look quiet. A founder should be able to distinguish **no current request found** from **insufficient current understanding to establish the agenda**, without auditing the coverage system first.

The smallest conceptual change is an explicit attention scope and a consistent entry/return path for actually attributed current input. It need not replace native queues. A Work answer must still go to its exact wait key; a Decision must still use its authority binding; delivery acceptance must still have its own actor and record.

Counterevidence limits this critique: S13 shows that recording the certification Decision preserves the independent Atlas staffing request. The audit rejects the broader claim that a Decision generally hides all Goal work. [S13 positive control](evidence/S13-home-all-after-decision.dom.txt).

## 2. Similar words conceal different jobs

“Work” offers outcome-first assistant execution through Ask. “Work requests” asks a human/provider to agree on delivery terms, resources, commitment, reporting and acceptance. These are legitimate business lifecycles. Their peer names, shared use of “request” and different prerequisites leave an unfamiliar user to choose the model before understanding its consequence. UX-13 identifies that conceptual burden; actual founder misrouting remains unmeasured.

Two smaller ambiguities reinforce it. A supporting factual inquiry has “Your answer” even when no personal request is recorded; it is an opportunity to contribute, not evidence of assignment (UX-17). A person-only Work question is preceded by “Save the requested file…” even though the successful fictional reply requires no upload (UX-18). The user must infer which parts of the screen apply to their present job. [Product critique and sources](reviews/product-critique-draft.md).

The design direction is to name the business job, action scope and actual consequence at the point of entry. It should preserve optional contribution and file support without inventing tasks. It should explain a one-off assistant job separately from a human delivery agreement. Merging Work, Request, Decision and inquiry records would erase valuable distinctions without proving that the user can choose correctly.

## 3. Trust depends on the current view, not only correct native authorization

Native authorization can remain intact while the frontend communicates the wrong relationship or availability. A delayed source from Request A appears beneath selected B (UX-03). A denied reread leaves cached Request/source content and old execution affordances on screen (UX-04). A restricted Work/Requests URL resolves to a blank main region rather than an explanation (UX-06).

These are state ownership problems. The source read needs a stable issuing Request/source identity; the detail consumer needs an explicit current/stale/denied state; the selected route needs an availability outcome. Making the controls prettier or adding a permission disclaimer would not correct the underlying transitions. [Adversarial review](reviews/adversarial-findings.md), [state review](reviews/state-findings.md).

Their proof is bounded. Request probes use simulated HTTP and minimal `in_progress` records lacking the commitment required by normal native Start. They prove the frontend race/cache mechanisms, not valid native commitment, delivery or an authorization bypass. Missing `deliver_by` itself is allowed. The stronger design requirement is to release correctly scoped current information and preserve a permitted recovery path; it is not to promise that a browser can erase information previously read.

## 4. Writing and return paths have incompatible guarantees

The shared draft provider correctly preserves supported writing across detours and same-person reauthentication. Work teaching narration and Request forms have different owners and can disappear when the authentication gate unmounts them (UX-02). Failed sign-out changes the epoch, aborts streams and clears Ask recovery before its server result is confirmed (UX-05). Individual polling/refetch may remain; the confirmed loss is pointers and that event subscription, not native records or all freshness.

The required conceptual consistency is ownership: the user should know which exact writing is retained, what can be resumed, and which current native record must be reviewed before reuse. The existing in-memory model is sufficient for the evidenced same-person defects. Full reload/process loss is an explicit privacy/recovery tradeoff and **PM-06 is withdrawn as an implementation defect**. Durable draft storage is a separate product decision. [State findings](reviews/state-findings.md), [independent challenge](reviews/findings-challenge.md).

Reading context also needs ownership. UX-19 shows that opening an automatically selected personal check does not commit the selection; when the assessment becomes stale, the correctly invalidated action closes but the reader can jump to an unrelated satisfied check. Explicitly selecting the same check avoids the jump. Keeping the reading selection must not keep stale submission authority. [AQ-F04 and both controlled variants](reviews/adversarial-findings.md), [selection evidence](evidence/goal-check-context-vitest.log).

The primary also observed Return to answer from Company updates remove its banner while leaving Updates in front; closing Updates reveals the retained answer. UX-22 / NAV-01 is now independently confirmed by AQ-14 with the required prelude: visible answer→Home→Company updates→Return to answer. Direct fresh answer→Updates alone has no return banner. The failing action removes the banner while leaving Updates visible; closing Updates reveals the retained answer. This shows that “return” must restore an actual visible destination and focus, not merely change one of several visibility flags. [S43](evidence/S43-ask-return.dom.txt), [S44](evidence/S44-answer-behind-updates.dom.txt), [independent characterization](evidence/updates-answer-return-vitest.log). It is not evidence that the answer was deleted.

## 5. Correction and completion expose more machinery than usable guidance

The corrected Work contract supports real typed preparation, use-only case correction and native grounding. That is valuable functionality. Yet ordinary input can still become raw schema-key labels, unconstrained-looking reference lists and formats whose bounds are not exposed (UX-16). Native workflow exceptions provide actionable `detail` that the shared client drops, leaving an error code (UX-10). These are different defects: one concerns business meaning, the other a concrete producer/consumer error-field mismatch.

The appropriate direction is to carry the missing meaning, authorized alternatives and applicable constraints through the existing correction contract, and preserve a public corrective message. Native reference aliases already work; the audit does not establish that a searchable picker or a new editor is always necessary. Permitted correction must complete through the same native origin/method and bounds; rejection-only proof would miss the user's intended outcome. [Preparation critique](reviews/product-critique-draft.md), [decoder finding](reviews/state-findings.md).

Completion needs equal care. Rendering equivalent saved assessment text twice (UX-08) dilutes the explanation without adding understanding. The optional trial operator page accepts a valid resource subset but returns to an identical unchecked discovery form without a completion receipt (UX-20). Its private writer is deliberately idempotent/write-once; making checkboxes look like editable settings could create a new mismatch. Show the actual saved disabled result and next review/stop step, without implying ingestion or activation. [Assessment reproduction](reviews/adversarial-findings.md), [operator finding and positive/correction probe](reviews/onboarding-findings.md).

## 6. Inclusive task completion is part of the interaction contract

UX-09's pending Goal save lets keyboard focus escape a still-mounted modal because disabled fields remain in its target boundaries. UX-11's initial source/Decision errors lack explicit announcement semantics or a focus transition. UX-12's visible follow-up command differs from its accessible name. UX-21's separate operator document omits language and a main landmark. Each is tied to a concrete state or consumer; none requires a wholesale visual redesign. [Accessibility review](reviews/accessibility-findings.md).

The most important distinction is between a page that can be inspected and a task that can be completed. S20/S21 cover a specific pending-focus defect and a successful synthetic save, not every keyboard path. The source-error announcement finding remains source-supported; screen-reader silence was not measured. Automated label/name evidence does not establish speech activation failure. The initial faint workflow-label allegation **A11Y-S01 is withdrawn**: the current more-specific stylesheet already restores those labels. No contrast repair for those named labels belongs in the roadmap. [Independent CSS challenge](reviews/findings-challenge.md).

## What remains a design hypothesis

| Question | Why it matters | Evidence still required |
| --- | --- | --- |
| Can a first-time founder explain the important cross-team mechanism, uncertainty and next decision? | Company understanding is the intended outcome, beyond finding a card or receiving a receipt. Real relationships, context and capabilities already exist; “there are no connections” is false. | An unfamiliar-company task with sourced explanation and justified next action; participant evidence, not evaluator navigation success. |
| Is method teaching proportionate to a one-off request? | Review/trial/publication may be meaningful authority boundaries yet burdensome when the user wants one result. | Use-only and author journeys through successful one-off completion, optional reuse and wrong-turn recovery. Do not remove approval because it looks like an extra click. |
| Does a conversational correction finish the user's understanding loop? | `saved_for_processing` is truthful recording; whether the user recognizes the later effect is not established. | Attributed correction→permitted processing→current understanding→return/replay, with no resumed human pause or model spend inferred from this audit. |
| What recovery promise should survive full reload or process loss? | “Session” may mean different things to users. | A deliberate privacy/recovery decision and comprehension check. Existing in-memory behavior is not a storage defect. |
| Does the actual pilot identify an operator who can resolve blocked setup? | The founder shell names internal prerequisites without an in-app operating route (UX-15). | The real onboarding/support handoff. A separate operator Slack/Notion setup UI exists; it is not integrated founder signup or proof of active source capture. |

The highest-value direction is coherent attention, dependable writing/return custody and trustworthy current evidence. These improvements preserve the product's essential truth boundaries: a suggestion is not assignment; a saved answer is not reassessment; adoption is not execution; Work completion is not acceptance or Goal achievement; a reusable method needs separate qualification; disabled source configuration is not running ingestion. The detailed roadmap translates those directions into small proposed repair gates rather than a speculative replacement architecture.
