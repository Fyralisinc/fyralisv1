# 09 — Executive assessment

Fyralis has substantial useful capability, but the founder still has to coordinate parts of the product that should coordinate themselves. The largest gap is between the promise of one place to understand what needs attention and the separate destinations that can hold unresolved human work. The most damaging implementation defects concern continuity and trust: writing can disappear after same-person reauthentication, evidence can arrive beneath the wrong Request, denied rereads can leave stale actions visible, and a failed sign-out can remove recovery pointers.

This is an audit, not an implemented redesign. It retains **22 findings: six High, fifteen Medium, one Low; no Critical finding established**. The complete source inventory contains60 named surfaces and306 semantic action groups. Runtime evidence samples43 surfaces, with150 scene checkpoints including34 responsive checkpoints. Those figures describe breadth, not exhaustive coverage or a passing score. [Detailed findings](05-detailed-findings.md), [coverage and limits](08-coverage-confidence-report.md).

## The most fundamental problems

1. **Attention is fragmented.** Home combines personal Goal interventions and Decisions, while Work human questions and contract work live elsewhere. The founder has to remember which queue might need them. Missing assessment coverage can also require opening supporting disclosures before judging whether the agenda is sufficiently complete. UX-01/14.
2. **The product asks for domain choices before business choices.** Work and Work requests sound similar but lead to assistant execution versus formal delivery agreement. A general factual inquiry can look like a personal request; an optional file attachment can look like a prerequisite. UX-13/17/18. Their underlying native distinctions are useful and should not be merged blindly.
3. **Return and recovery are not consistent contracts.** Some writing enters shared draft custody and some does not. A read-only saved receipt can become impossible to retry because generation is disabled. A check can change selection after its reply is recorded. Return to answer can leave Company updates in front. UX-02/05/07/19/22.
4. **Safe native rules do not guarantee a trustworthy visible state.** Request source races and denied cached detail show why the current view needs exact object/read/authority ownership. Native authorization bypass was not established. UX-03/04.
5. **Correction and completion still expose avoidable work.** Native corrective detail can be dropped, form fields can require schema knowledge, saved assessment prose is repeated, and optional operator setup lacks a completion cue. UX-08/10/16/20.

## Which workflows are most problematic?

The highest-risk journeys are returning to unfinished work, switching between Requests while evidence loads, and responding after an authentication interruption. These combine otherwise reasonable components in ways that lose context or present conflicting state. The least-qualified major journeys are actual native Work execution, method trial/publication/reuse, and the multi-party Request commitment→delivery→acceptance lifecycle. They were inventoried but not completed against real company services; no claim of reliability or failure across those entire lifecycles is justified.

## What confuses a first-time founder?

The founder must infer which kind of “request” they have, where it will reappear, what is assigned versus optional, and what operator action lies behind a disabled capability. The first-principles question remains open: can a founder unfamiliar with the company snapshot explain the important cross-team mechanism, uncertainty and next personal action without knowing which Goal to open or what to ask? Existing Goal relationships, company records and Ask are real capabilities. Their presence does not establish that outcome. A participant task is needed; another dashboard or graph is not automatically the answer.

## What frustrates an experienced user?

Reconstructing lost narration, reopening a hidden answer, locating the check just answered, rereading repeated assessment paragraphs, and managing multiple attention queues are unnecessary repeated effort. These costs accumulate during interruption-heavy work. The audit inferred that burden from concrete transitions and the stated founder persona; it did not measure frustration, energy or emotional response in a user study.

## Where is behavior unpredictable?

Late Request evidence can become attached visually to the wrong selected object; a denied read can coexist with an enabled action; failed sign-out can change continuity despite the session remaining active; implicit Goal selection can change after a reply; an explicit return can fail to reveal its destination. These are sequence and state-ownership problems, not typography problems.

## What is superficial versus systemic?

The duplicated assessment and label/name wording discrepancy are localized corrections. The pending-modal focus defect sits in a shared helper. Attention scope, writing custody, current-view identity, correction contracts and navigation state affect multiple journeys. Visual polish cannot repair those mechanisms. Conversely, their repair does not require replacing every backend abstraction or redesigning every screen.

## The few changes with greatest likely benefit

First protect writing, exact evidence identity, denied-state presentation, logout continuity and pending keyboard control. In parallel, define Home’s attention promise and reliable current-person routing before adding more items. Then repair exact return/read retry and post-answer check context, carry public correction guidance through its consumers, and clarify business entry language. Each repair should prove a successful permitted path and its correction/authority controls, not just rejection. [Prioritized roadmap and gates](07-prioritized-remediation-roadmap.md).

The missing interaction contracts are a reliable cross-work personal attention entry, consistent in-memory custody for substantive writing, an actionable founder-to-operator recovery handoff, and business-meaningful correction inputs. These are specific gaps; the audit does not recommend a new generic orchestration system. Keep human initiation, exact scope, current-version review, saved requests/drafts, budgets, pauses and native completion distinctions intact.

The audit handoff is complete; **full application qualification remains Incomplete**. No production code was modified, no real company command/model call was issued, and no user request or draft was deleted. The original preview remains available. All final judgments, successful controls, withdrawn claims and unverified boundaries are linked in the [reading guide](README.md).
