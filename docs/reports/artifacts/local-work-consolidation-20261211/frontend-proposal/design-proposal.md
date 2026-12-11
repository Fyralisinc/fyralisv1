# Fyralis frontend design proposal

10 December 2026 · Proposed for review · Application implementation has not started.

## Recommendation

Make **Today** the executive's front door: a brief organized around required decisions, follow-ups and material exceptions. Open one focused record with its current position, named next step and exact evidence. Keep **Company**, **Work** and **Ask** as stable destinations. Staff enter their own addressed work. The recommendation is a design inference from inspected contracts and existing product goals; it has not been validated with current customer users.

This improves the existing design through information architecture and context continuity. Preserve Fyralis's forest-green identity, self-hosted Instrument Sans, readable literal content and native review boundaries.

## Basis and scope

Used Softaworks [Backend-to-Frontend Handoff](https://github.com/softaworks/agent-toolkit/tree/main/skills/backend-to-frontend-handoff-docs) for contract extraction and [Interface Design](https://github.com/Dammyjay93/interface-design) for user/task hierarchy, domain exploration and visual direction. Instructions were downloaded for this task; neither skill was installed globally.

The [API handoff](api-handoff.md) pins consolidated C (`b1dfa01f`), remote consolidated R (`edc79a3e`) and independent Shaurya S (`3cd7973c`). Product and browser paths match between C and R; S has independently implemented follow-up/order behavior. Nothing was merged or promoted.

This proposal covers the general Fyralis shell and the configured Shaurya executive/staff experiences. It does not turn every source connector into a navigation module. The screen specimen uses fictional Shaurya records from existing plans; its amounts and historical dates are sample content, not live data.

## People, tasks and feel

| Person | Primary job | First screen |
| --- | --- | --- |
| Founder / CEO | Know what needs a decision, what changed, who owns the follow-up, and whether the evidence is sufficient | Today brief |
| Finance / operating lead | Review the exact balance, shipment, count or cost issue and coordinate the next authorized step | Relevant workflow or Today, according to configured role |
| Addressed employee | Understand the request, accept responsibility where applicable, and submit an attributed reply/update | My work |
| Importer / administrator | Review source mapping, permission and setup; diagnose unavailable coverage | Existing authorized setup, outside daily executive reading |

Desired feel: a calm meeting brief with the precision of a working ledger. One consequential action leads on each view; detail remains close enough to inspect without losing context.

## Domain exploration

**Domain concepts:** reviewed balances, posted receipts, dealer orders, signed acceptance, reporting cutoffs, physical counts, named handoffs, saved assessments, exact originals, deliberate reviews.

**Color world:** existing forest-green action color; graphite reading ink; paper-white records; cool neutral working surface; restrained amber for missing evidence/deadlines; red only for explicit adverse/error states.

**Signature:** an evidence-backed case that keeps three things together: **the current position, the named next step, and the exact basis**. For example, Reed F-71 can show an opening NPR 275,000 balance, NPR 75,000 in later matched Finance postings, and NPR 200,000 still overdue, alongside the original handoff and its unchanged deadline. A staff statement sits separately from the posted amounts.

**Default patterns to avoid:** a wall of metric cards that mixes incompatible scopes; a chat prompt that requires the executive to discover every supported question; a task board that collapses staff acceptance, Work completion and financial resolution into Done. Use a prioritized reading list, contextual Ask, and typed lifecycle labels instead.

## Directions compared

| Direction | Strength | Cost / constraint | Recommendation |
| --- | --- | --- | --- |
| **Brief-led** | Proactively surfaces personal involvement and current exceptions; quick case/evidence return; works with saved projections | Must preserve coverage, installation scope, and the existing agenda policy. Role-specific composition is required | **Preferred for executive daily use** |
| **Ask-led** | Flexible exploration, one conversation surface, familiar for experienced users | Users must know what to ask; fresh answers depend on configured model availability; important omissions are harder to notice | Retain as a dedicated destination and possible configured entry for exploratory roles |

The preview compares these two structures. Its navigation and sample actions are local demonstrations only.

## Navigation

```
Today     Company     Work     Ask
          ├ Goals     ├ Needs me
          └ Operating ├ Sent follow-ups
            workflows├ Executions
                     └ Methods (when available)
```

- Keep the company and signed identity visible. Changing presentation never changes authority.
- **Today:** show required decisions first when present; then overdue/unaccepted follow-ups and recorded exceptions under the existing qualified ordering. Do not invent urgency for unknown data. Keep a stable return to the same item.
- **Company:** expose Goals and available operating workflows as separate collections. A tenant without Goals access sees its operating workflows; it does not get empty generic Goal navigation.
- **Work:** use typed views for addressed items, requests the user sent, native executions and configured methods. Never merge their status vocabularies.
- **Ask:** use the existing conversation owner. Contextual Ask opens the exact selected record or Goal scope. History does not submit a new request.
- **Settings / sources:** existing authorized setup remains secondary. Do not make the executive navigate connector topology for ordinary decisions.
- On phone, four labeled primary destinations fit in a compact row. Lists become single-column; a case and original become full-width reading surfaces with an explicit return. No permanent third column or fixed composer covering content.

## Screen proposal

### Today: lead with personal involvement

Header: Today, company-local date, signed company identity. The title states the job: **What needs you today**.

1. **Needs your decision**: only actual addressed decisions. Each names the subject and consequence; selection opens the complete native review.
2. **Follow-ups you sent**: owner, original due date, awaiting/accepted state, latest attributed update. An overdue unaccepted request keeps the missed deadline visible after a later acceptance.
3. **Company exceptions**: one concise recorded issue per workflow before repeats, with exact amounts/units and current evidence date. Keep the existing agenda selection rules until a separately reviewed ranking change is justified.
4. **Coverage**: readable status for each installed workflow. Unavailable or missing coverage stays visible. It is not a synthetic company health score.

For the general founder profile, personal Goal requests fill Today from saved relevance. When that projection is unavailable, offer authorized company discovery without inventing a priority list. The preview's role switch is a design demonstration, not a proposed production identity switch.

### Focused record: current position and one next step

Use a full reading surface with **Back to Today / workflow**. At desktop widths the primary record takes roughly two-thirds of the available width and a subordinate evidence area the remainder. On phone the evidence follows the action and source summary in the same document.

- Exact record identity and domain-specific status.
- Literal current position, amount/unit and source cutoff.
- Separate verified Finance postings, physical/signed quantities, and attributed staff reports.
- Named next actor when returned by the backend; otherwise say no owner is recorded.
- Request follow-up only after fresh server eligibility/owner discovery. Existing requests open their receipt.
- One **How we know** entry for current originals, row/revision locators, and the saved reasoning. Opening a source preserves case selection, scroll and keyboard return.
- Work/report completion is displayed in its own section; it does not mark the underlying business issue resolved.

### Company: discover Goals and operating work

Goals keeps the existing literal goal title, situation and completion map. Focus one condition and its exact linked personal action; retain other conditions and full provenance through supporting disclosures.

The workflow directory exposes Collections, Dealer orders, Dealer sales, Dispatch, Management and Daily reconciliation only when installed/authorized. Inside each, use the native domain view: balance list, order pipeline, sales comparison, movement records, cost comparison or count matrix. A directory tile is navigation, not a promise that a monitor is active.

S's dealer-order lifecycle can appear within an order case with read-only stage information and exact linked invoice/order/delivery records. Its source branch must first be integrated and qualified; there is no drag-to-release interaction.

### Work: take responsibility and inspect execution

- **Needs me:** addressed staff questions, follow-up acceptance and actual native decisions. Preserve their distinct action labels.
- **Sent follow-ups:** issue, due date, acceptance and later updates remain a coherent conversation around the original record.
- **Executions:** current native Work status, waiting reason, saved outputs and precise authorized controls. No generic retry for uncertain writes.
- **Methods:** existing draft, trial, verification and reusable-method states when configured. Exact review and confirmation remain necessary.

An employee sees the originating request and due date, chooses **Accept follow-up**, then can **Post update**. A staff-question reply uses **Send reply** and can show **Reply received, Work pending**. Neither view offers a manual universal Mark complete action.

### Ask: understanding with a stable subject

Visible scope chip with its literal company/Goal/case subject; recognizable saved conversations; one chronological transcript and composer. Preserve current private drafting and exact recovery. Present an answer's evidence under one How we know disclosure, retaining every independent citation.

For consequential operations, move from the conversation's proposal to the native review. The action label should describe the actual reviewed effect. Opening, reading, copying or drafting does not imply a send or activation.

### Review: consequences before confirmation

Render the complete server-issued review: scope, exact current source basis, recipients, permitted actions, expiry, limits and effect boundary. Existing draft/read routes do not advance the operation. Confirm with the native token/current version. Show the actual returned installation/Work receipt; recover a lost response using its existing identity.

## Visual system

Preserve the current authored system. Canvas `#f8f9fa`; record `#ffffff`; ink `#1e2c26`; secondary `#59665f`; action forest `#294f43`; light divider `#e3e8e5`. These are existing token values, not a newly invented brand palette. Semantic colors keep their factual meanings.

- Instrument Sans: 28px page title (24px phone), 18px section/item, 16px reading/input text, 14px controls, 13px dates/metadata. Body leading 1.6–1.65. Dates never compete with the decision.
- Reading measure near 760px; directories can use the existing 984–1008px working width. Preserve the complete native content and qualifications.
- A 4px spacing base; tight row labels with more space between independent issues. Use 16px control groups and 24px content groups as a starting point for prototype review.
- Light neutral surfaces and understated dividers. Use elevation only for true overlays. Existing authored icons and labeled navigation remain.
- 44px interactive targets, visible keyboard focus, explicit source-return focus, and immediate reduced-motion/keyboard behavior. Short interaction transitions; no decorative looping animation.

## States the design must cover

| Condition | Visible behavior |
| --- | --- |
| Loading | Preserve the known safe page structure; mark the exact pending read |
| Empty authorized list | Explain that this list has no current items; keep available discovery |
| Missing/partial coverage | Name the missing source/cutoff; keep independently valid selected records readable |
| Source/review changed | Preserve writing, show the changed basis, and reopen the current record for deliberate correction |
| Access denied | Withdraw protected cached detail; retain safe navigation and explanation |
| Model unavailable | Keep saved reading/history usable; expose the configured Ask availability |
| Reply saved / processing pending | Show the server receipt and pending processing separately |
| Uncertain external effect | Native reconcile/readback route; no unsupported success or blind resend |
| Paused monitor | Keep the pause visible; permit only returned native actions |

## Implementation boundary after design approval

**Can reuse current contracts:** role-aware shell, existing morning-brief composition, Goal focus, current workflow/case/original readers, basic handoff lifecycle, native Work/reviews and Ask history/drafting.

**Needs deliberate configuration:** selecting the executive front door. The current SAP launcher does not enable `shaurya_morning_brief`. A presentation flag must not add a permission or start a worker.

**Needs branch integration and affected qualification:** S's richer follow-up values, linked dealer-order stages and reconciliation presentation. Preserve independent consolidated runtime changes during integration.

**Needs new product/backend requirements if requested later:** a universal business-level Done action, arbitrary ERP edits, a global company score, uniform cross-tenant ranking, due-date/owner reassignment not covered by a native command, connector-derived dashboards without projections, or an automatic canonical SAP-to-preset bridge. None is implied by the mockup.

## Delivery and acceptance after approval

Proposed first implementation slice: role-aware Today → one Collections record → original → return; existing Goal path remains available. Then carry the same composition into staff Work and review, preserving native contracts. Merge/integration work needs its own behavior-preservation inventory, not whole-directory replacement.

Acceptance tasks: a CEO identifies the material issue and source basis; requests one permitted follow-up; the addressed employee accepts and updates; the CEO sees exact original deadline and current Finance postings; a source change forces current-basis recovery; a denied reader cannot recover cached content; Ask writing survives navigation; phone controls and source-return focus stay usable. Extend using affected native/browser witnesses, then validate with actual intended users. These tasks are proposed checks, not executed results.

## What changed in this task

Added only this proposal, a source-grounded API handoff and separate conversation mockups. Application source, schemas, migrations, dependencies, product records, settings, workers, databases and external channels were not modified or activated. No implementation record update was needed: the direction remains a proposal. No commit, push, merge or PR was created.

Decision for the owner: approve **Brief-led** as the executive direction, prefer **Ask-led**, or request revisions to the proposed navigation and screens before implementation.
