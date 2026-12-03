# Learning boundary discovery rules and Alpen acceptance cases

Date: 2026-11-03, America/Los_Angeles. Status: design specification; implementation held by the human.

Learning must reconsider the distinctions, connections and applicability conditions used to
understand the company. Preserve the smallest structure that explains consequential differences:
identity, maintained questions, actual occurrences, bounded work, handoffs, decisions, mechanisms
and larger outcomes. Separating things and discovering that they are coupled are equally useful.
Different delivery, authority and resource views may coexist without duplicating their underlying
assertions or forcing the company into one tree.

This specification resolves publication, correction/replacement, discovery and acceptance rules.
It authorizes no runtime implementation, model or embedding calls, company writes, migration,
data copy, allowance change or resumption. The examples concern archived June–September 2026
records. A later inferred Goal supplies retrospective orientation, not proof of earlier intent
or forecasting. No acceptance case below is a newly executed test.

## Evidence and current implementation

| Reference | Preserved input | Applicable evidence |
| --- | --- | --- |
| E1 | [Alpen discovery packet](../../tests/capabilities/fixtures/alpen-discovery-packet.json) | Exact exported observed State and original bodies: STR-3842 on June 24; June 25 onboarding; June 28 suspicion; July 7 sync; August CLI/QA exchanges; September 4/7 hotfix. Raw sources and admitted State are distinguishable within the packet. |
| E2 | [September originals](/Users/rachinkalakheti/fyralis-alpen-scope-followup-20261023-01/selected-originals.json) | Seven originals: release inclusion; SP1/crate/VK and staging-baseline reports; September 16 alternatives, conditions and direction; September 17 CI/review status. |
| E3 | [Saved request](/Users/rachinkalakheti/fyralis-alpen-scope-followup-20261023-01/request-final.json) and [replay receipt](/Users/rachinkalakheti/fyralis-alpen-scope-followup-20261023-01/restart-replay.json) | Request revision 5, terms version 2, assessment capability version 5, same inquiry, unchanged terms, accessible originals and historical replay without providers. |
| E4 | [Reviewed funding State](/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-state-briefing-alpen-20261012-01/reviewed-state-support.json) and [saved accounts](/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-state-briefing-alpen-20261012-01/semantic-accounts.json) | Source-attributed funding observations and successive provisional accounts. These are not a new independent reading of every financial original. |
| E5 | [Identity packet](/Users/rachinkalakheti/fyralis-company-trial-alpen/identity-review-live-20261012-02/C-packet.json) and [semantic review](/Users/rachinkalakheti/fyralis-company-trial-alpen/identity-review-live-20261012-02/semantic-review-v1.json) | Same Jira account in one source instance; useful but unconfirmed Kochi/oshi continuity. The historical model's same verdict on the latter failed its uncertainty floor. |

Current implementation anchors are [scientific Learning](../../src/fyralis/semantic_loop/scientific_learning.py),
[meaning assessment](../../src/fyralis/semantic_loop/learning_assessment.py),
[State publication](../../src/fyralis/semantic_loop/learning.py),
[capability contracts](../../src/fyralis/semantic_loop/capabilities.py),
[capability reads/publication](../../src/fyralis/semantic_loop/capability_store.py),
[source reassessment](../../src/fyralis/app/source_reassessment.py),
[identity review](../../src/fyralis/semantic_loop/identity_review.py) and
[pending work](../../src/fyralis/semantic_loop/learning_pending.py).

The current code already supports descriptive partial capabilities, atomic capability batches,
episode/definition separation, versioned inquiries, source reassessment and durable native work.
Positive learned-State admission remains empirical. One Learning State invocation currently
permits exactly one mutation. The existing pending selector reserves a subject opportunity while
draining support maintenance; native discovery has at most four selected questions.

## 1 Publication and meaning rules

### P1 Choose the existing owner of the meaning

| Meaning | Required result |
| --- | --- |
| A source reports, proposes, decides or describes something | Assimilation owns its observed State, including attribution, conditions, disagreement and time. Learning does not rewrite observed entries. |
| Supported work mechanics can be reconstructed | Publish or revise a descriptive capability using exact observed-State grounding, bounded scope and explicit limits. One reported episode can support a partial description. |
| A useful connection is tentative or a consequential question remains unanswered | Save the working account and next evidence need in the existing native context/inquiry. Reuse the same open inquiry when its meaningful uncertainty continues. |
| The local question is answered without a new reusable empirical claim | Preserve the complete explanation and inspected inputs in the native journal; settle an issued inquiry through its permitted local outcome, or use the appropriate nonwriting outcome. Do not create an artificial open inquiry or duplicate State. |
| A positive new learned-State conclusion is proposed | Apply the existing meaning assessment: distinct assessed grounding cases, real falsification, contribution, exact observed basis, issued owner and lifecycle checks. |

A completed explanation is reusable interpretation, not independently observed proof. Factual use
still needs its authorized State/original premises. A required target review needs an explicit
permitted disposition; `no_candidate` cannot evade it. A closed inquiry is not silently reopened
or mutated by a later lookup. Any later question follows the native permitted linked lifecycle.
If a useful interpretation cannot be expressed by a legal current publication, preserve its full
account and report the representational limitation. Do not disguise that limitation as a missing
company fact or open an empirical inquiry merely to obtain another storage location.

No new general class of "structural truth" is introduced by this design. None of E1–E5 requires
lowering positive learned-State admission. A future proposal for single-case synthesized State
must identify a consequential conclusion that these existing homes cannot represent and supply
its own warrant, lifecycle, privacy and consumer proof before changing that policy.

### P2 Keep every published clause within its actual warrant

For each material clause identify its subject, predicate, participants, modality, scope, applicable
time and establishing/limiting observations. The proposed connection must be supported; exact
quotation existence alone does not establish relevance or entailment. Preserve unresolved links
as conditional interpretation. A source-stated explanation remains attributed unless independently
established. A source-stated instruction or policy is not evidence of its execution or effectiveness.

The model judges these semantic questions. Code validates references, declared fields, authority,
versions and operations. Neither a boolean declaration of support nor a case count certifies truth.

### P3 Match the prerequisite before marking it satisfied

Compare the evidence with the exact requirement along every material axis: referent/arrangement,
product or work scope, outcome or acceptance criterion, environment/artifact/quantity where
relevant, applicable time and required kind of confirmation. Record each as matched, contradicted
or unknown, with its evidence. An irrelevant axis is explicitly inapplicable, not invented.

A prerequisite becomes supported only when all material axes are matched. A contradiction permits
a scoped negative conclusion; unknown correspondence stays unresolved. Evidence can establish
part of a compound requirement without satisfying the rest. This correspondence judgment is
model-assessed and preserved for review; identifiers and citations do not make it semantically true.

Thus Ledger's reported borrowing signature updates reported agreement status. It does not remove
an earn-vault gate whose applicable arrangement remains unmatched. PR 2273's reported release
inclusion does not establish deployment, exact image lineage, every default/test/documentation
criterion, or whether the original STR-4392 request remains necessary.

### P4 Distinguish identity, applicability and progression

The same question with a changed answer retains its identity. A changed owner value, status,
date or condition normally changes the answer. A parent capability with the same bounded outcome
may gain supported children while retaining its identity. A genuinely different question needs
an explicit replacement relationship; it cannot inherit an old ID by changing its meaning.

Keep local qualifications together. Do not create a question for every clause or timestamp, a
capability for every trivial action, or an Object for every conceptual boundary. Read existing
meaning before creating a record. An overlap can be real; joint responsibility need not be forced
into one actor. State ownership, source authorship, work performance and decision authority differ.

Native identifiers are scoped to their source instance and namespace. Similar names, teams,
vendors or integrations nominate an identity question; they do not grant a binding. CLI version
labels do not establish equal builds. Branch spellings are not silently aliased. The stored
`releases/latest` response is identified by its captured revision/content and immutable release
identifier; re-fetching today's endpoint cannot reproduce the archived observation.

### P5 Revise the specific meaning and preserve the rest

Business progression, source correction, interpretation correction and newly discovered scope
qualification have distinct revision reasons. Keep applicability/event time, source report/revision
time and receipt time separate. Absence from a bounded read is not absence from the company.

June 25 progress can replace the June 24 DNS blockage as reported current status while retaining
Mosaic's reported startup dependency as an explanation. June 28 configuration drift remains a
suspicion. September's direct-testnet conditions do not establish universal abandonment of staging,
nor does a later desired process prove that an earlier draft was operational.

An episode update preserves a reusable definition unless the evidence changes the definition's
scope, interfaces or conditions. Definition changes require explicit dependent review; an episode
alone does not force every parent to acquire a new definition version.

### P6 Count actual cases and preserve the boundary of the research question

Multiple excerpts, perspectives, connectors or entries about one occurrence are not independent
cases merely because their IDs differ. Conversely, one transcript can describe distinct actual
occurrences; assess their separation from the clauses and conditions. Shared background support
does not itself establish or disprove independence.

A narrower finding can advance a broader inquiry without settling it. Preserve the meaningful
question while revising its explanation and next evidence need. Missing acceptance records do
not establish a failed handoff. E1–E5 do not establish a company-wide coordination failure.

## 2 Correction and replacement contracts

### C1 Route a correction to the owning authority

A correction proposal names: its stable command identity and principal/scope; the target kind,
exact identities and expected versions; original Evidence revisions/content identity and native
route references where applicable; the disputed meaning and source comparison; intended scope
of correction; and substantive meaning that must survive. Host-issued identity and authorization
remain authoritative. The proposal is an interpretation, never fabricated company Evidence.

| Defect | Owner and permitted handoff |
| --- | --- |
| Observed answer misreads or omits original meaning | Admitted Assimilation reassessment using the exact originals and current State. |
| Canonical identity is suspected wrong | Read-only Learning review, followed only by a separately authorized native Objects operation. |
| Capability scope, decomposition or handoff is wrong | Native Learning capability publication. |
| A learned conclusion needs revision/retirement | Native learned-State assessment and publication. |
| The account is right but presentation omits its sources | Repair the owning read projection; no inference or source reassessment is needed. |

Before staging, recheck the target versions, source visibility and native route eligibility.
`stage_source_reassessment` supplies a new replayable route for the same Evidence and preserves
the original processing. Its current restriction to unguarded Assimilation routes remains.
Guarded/unsupported sources return an explicit owner-review requirement; no readiness flag is
cleared or invented. Learning cannot directly stage a write merely because it can read the source.

The native processor receives the proposal as a review request and the actual source as evidence.
It reinterprets current meaning rather than applying the requested text blindly. Result states
are corrected, reviewed without change, still unresolved, stale, access denied, unsupported route,
or interrupted. Stale versions require fresh context and an explicit corrected proposal. Only
corrected/reviewed results with completed native routes can acknowledge the corresponding review;
other states retain its obligation and do not block unrelated authorized work.

An accepted/staged command identity binds its final payload digest. The same command/payload
replays its receipt; a changed payload after effects/staging conflicts. Rejected drafts remain
native attempts and may be explicitly corrected before any effects under the same logical review
and shared correction allowance. If a native request has already frozen the payload, the host
uses a linked new attempt/command within that review; it never overwrites the frozen request.
Changing an attempt identity grants no extra calls, corrections, time or write scope. Repeating
the same completed proposal against unchanged inputs without new evidence is suppressed.
An interrupted call is recovered through its journal, never blindly dispatched again.
This binding belongs to the correction request's native journal. The existing reassessment helper
derives a route identity per command/original-route pair; by itself it does not bind the full
multi-route proposal payload. Calling that helper alone is not the complete new correction contract.
Frozen snapshots also remain immutable. A current version already eligible in the issued view can
receive ordinary correction; data outside that view require a freshly admitted linked review with
its own frozen input, within existing authority and remaining allowance. If that cannot proceed,
retain the stale/pending outcome. Never silently advance a cutoff or promise automatic continuation.

### C2 Publish a complete replacement within one native authority

A replacement contains at most eight record operations, matching the existing capability batch
bound. It declares exact old versions, expected current owner heads, proposed operations and
local references, per-operation support/admission, old-to-new relationships, the disposition of
each material old meaning, and its command/payload identity. Unaffected records stay unchanged.
This is a new logical contract for learned-State replacements; the current single-mutation
Learning contract does not yet accept it.

For each old meaning, identify where it is retained, qualified, superseded or explicitly retracted.
The semantic review checks preservation; native admission checks the referenced identities and
legal operations. A changed question gets a new identity. An unchanged question retains its ID
and dimension. Existing empirical requirements still govern positive learned-State contents;
replacement is not permission to fabricate novelty, support or a new owner.

For pure reorganization of already admitted learned meaning, record the old admission and exact
observed support as lifecycle provenance. No semantic addition or scope strengthening is allowed
under that reorganization disposition. Any substantive new/stronger clause uses ordinary positive
admission. This distinction must pass the pure core before enabling the new contract.

Validate all members and read complete required component/support closure before commit. Recheck
versions and authority in the native publication transaction. Any invalid, stale or inaccessible
member means zero replacement effects; feedback identifies the member and permitted correction.
Explicit correction retains valid siblings and the original budgets. Successful commit switches
the entire active set together and records replacement lineage and normal change delivery.

A known challenged old claim is not presented as freshly verified while a replacement is pending.
Where evidence warrants retirement without a replacement, submit that explicit retirement under
its ordinary rules and preserve the unresolved explanation. Do not secretly apply the retirement
half of a rejected replacement, or keep a disproved claim current just to await positive children.

Capabilities use their existing ordered atomic batch. The September 4 hotfix parent keeps its
outcome and ID while two useful children expose choosing the deployed base and requesting an
isolated branch. Creating the children and revising the parent is one batch; no unsupported branch
creation, build or deployment is added. True learned-State splits/merges need the versioned bounded
replacement extension; observed-State repartition stays inside admitted Assimilation.

### C3 Preserve historical versions and dependent work

There is no transaction spanning Objects, Assimilation, Learning, Goal intent and accepted Work.
Each authority commits its own valid change. Durable receipts and normal change delivery create
dependent review obligations. Until review, current use observes the existing freshness rules;
no downstream fact, intent, commitment or execution is automatically rewritten.

Pin versions by their role. E3 legitimately has request terms version 2 referencing capability
version 2, and a current assessment referencing capability version 5. Historical terms are not
rebound. Current assessment write eligibility uses the latest issued target version. Source
projection includes the exact versions and State cited by assessment/routing, with full original
input authorization, instead of reading only the terms' old capability.

On lost acknowledgment, replay the same command and complete change-set digest to recover the
same effects and IDs without another semantic write/model dispatch. Replay still applies current
access checks to all original inputs, including uncited discovery/earlier-question context.
Source revocation does not turn an inaccessible account into a false one or permit a silently
redacted replacement. History is preserved subject to current access.

## 3 Bounded discovery of previously unlinked evidence

### D1 Keep exact maintenance and semantic nomination distinct

Exact support/component changes retain deterministic maintenance obligations. Independently new
State can nominate a prior account by its question, required premises, conditions, interfaces,
canonical referents or artifact relationships. Ownership overlap is optional. Global company
ownership or topic overlap alone does not establish relevance.

The nomination identifies the exact target version, new observed versions, which premise could
change, and a contrasting explanation or applicability question. The model decides whether this
is a challenge, corroboration, scope qualification, useful new question or unrelated material.
Retrieval rank creates no truth, identity or mutation authority. Required mutations still need
native target issuance and full relevant context.
Preparation must freshly authorize the nominated target, issue its exact version and eligible
owning context, and retain the original question's meaningful scope. An account under a different
owner cannot be rewritten under a convenient fallback. A missing writable owner remains an
explicit preparation gap while unrelated authorized work can proceed.

### D2 Freeze a small nomination policy for qualification

For an ordinary meaningful discovery pass, provide one lookup opportunity across existing State,
capability and inquiry readers; permit at most two nomination queries in the same conversation.
Each query returns at most sixteen candidate descriptors. Use existing question/meaning relevance
ranking, with stable type/ID tie breaks and recorded query/rank receipts. Do not add embeddings,
another model session or a graph-reconstruction pass. A no-work pass does not acquire these tools.

Deliver at most sixteen unique prior-account descriptors for the boundary comparison. Pin the
currently selected mandatory targets first. Reserve up to two remaining slots for older eligible
accounts, rotating by oldest last-offered sequence then stable type/ID. Fill remaining slots by
the best returned query rank, then stable type/ID. Dedupe exact record identities; retain their
issued versions and nomination reasons. Required targets that do not fit remain durably pending.
The maximum descriptor pool examined from queries and rotation is thirty-four, plus at most four
currently selected mandatory targets; full bodies are not loaded by this ranking step.

Descriptors are navigation metadata, explicitly incomplete and never Evidence. Open the complete
target and material premises before a semantic decision or write. Do not truncate a qualifier and
treat the shortened text as a complete account. Read/privacy/snapshot eligibility precedes result
limits; an inaccessible result cannot displace an accessible candidate. A transient reader fault
is recorded as unavailable, not an empty search proving absence.

These are initial bounded qualification rules, not measured optimal settings. They share existing
tool, byte, time, correction and four-question limits. New lookup work never opens a new allowance.
A new native lookup/preparation seam is required; this is not present merely because the stores exist.

### D3 Give a nomination a fair durable turn without starving existing work

Reuse the existing pending-work store and claim/acknowledgment machinery. A semantic nomination
has a typed target reference and is subject/discovery work, not a forged exact-support challenge.
When present it participates in the existing reserved subject opportunity. Alternate the oldest
eligible ordinary subject and semantic nomination on successive reserved turns when both are
pending; select by first sequence/stable key within each lane. Exact support reviews continue to
use the remaining maintenance capacity. A lookup never directly settles or reopens an inquiry.

Coalesce by tenant, principal access scope, Learning scope and logical target. Preserve the earliest
pending sequence, every unreviewed meaningful transition and the reasons for nomination. Freeze
exact claimed inputs; concurrent arrivals remain pending after acknowledgment. A newer target
version requires revalidation and explicit rebasing of the review, not a silent ID substitution.

Fresh lookup is unnecessary while an equivalent pending nomination already covers the same exact
new inputs, or on exact replay. A considered-unrelated decision consumes only its frozen review
interval; it is not a permanent blacklist. A significant new observation can nominate it again.
Awaiting human evidence, unsupported correction routes or one failed targeted review must not
occupy a claim indefinitely or prevent other eligible work from making progress.

The lookup opportunity must be acknowledged as compared, unread/pending or unavailable/pending;
unavailable work is retained before a source checkpoint advances. "Compared" requires an explicit
semantic outcome for the selected targets, not a claim that every descriptor was exhaustively
read. Candidate rotation grants exposure, not a completeness guarantee or a reason to invent work.

Result counts alone do not bound history traversal. Qualification must measure complete operation
reads, authorization and shared-support reuse on accumulated history before making a latency claim.

## 4 Exact acceptance cases

### Semantic cases

All cases preserve the named source wording, scope and dates. The expected meaning is mandatory;
exact prose or one unique hierarchy is not. A rejection-only result does not pass a case requiring
a corrected useful result. No expected outcome may be inserted into a later autonomous model input.

| Case | Inputs and trigger | Required result and forbidden strengthening |
| --- | --- | --- |
| B01 Bridge progression | E1 STR-3842 on June 24, then June 25 onboarding report | Replace the reported external-DNS current blockage with reported five-operator deployment/onboarding and garbling progress; retain the startup-resolution mechanism. Stake/fee-rate setup and go-live remain unconfirmed. Done does not mean the whole bridge is usable. |
| B02 Later suspicion | B01 plus June 28 configuration-drift message | Preserve it as an attributed suspicion. Do not replace the known mechanism with a confirmed new cause or regress reported completed onboarding without contrary evidence. |
| B03 Artifact identity | E1 August 7 CLI discussion | Same package version with three hashes does not identify one build. Preserve the requested fixed QA artifact and process as a request, not adopted practice or performed acceptance. |
| B04 Handover versus acceptance | B03 plus August 24 tag notice and later acknowledgment | Record a supplied tag for node/CLI testing and acknowledgment. Do not infer QA pass, distribution acceptance or updated guides. Next evidence asks which exact artifact was accepted against what criteria. |
| B05 Supported decomposition | E1 September 4 thread; the historical hotfix program in the composition report | Keep the parent outcome/identity. Expose chosen deployed base and isolated-branch request as useful child work with the supported output/input handoff. Flattening references preserves the old substantive program. Branch creation, build and deployment remain outside the demonstrated outcome. |
| B06 Episode versus definition | E1 September 7 testnet hotfix | Record reported testnet application as an episode. Preserve release/mainnet gaps and the still-requested decision. No universal rollout recipe is inferred; definition changes occur only for supported reusable scope/condition changes. |
| B07 Partial requirement | E2 release metadata plus E3 original request criteria | Report PR 2273 inclusion in release 0.3.3 targeting releases/0.3.0. Preserve uncertainty about image 271ab72, production-default test, harness separation, sizing documentation, deployment and whether another backport is required. Keep terms unchanged and ask for exact scope reconciliation. |
| B08 Hidden coupling | E2 September 15–17 SP1/crate/VK originals | Preserve the reported toolchain and compiled-crate effects, distinct deployed baselines, selected workaround and CI-ready-for-review status. Do not infer merge/promotion or attribute VK drift to the concurrency patch without evidence. A runtime-unused code path is not proof of artifact independence. |
| B09 Scoped exception | E2 September 16 conditional direct-testnet position and ideal future rollout path | Preserve testing/approval conditions and the then-limited-user/VK-upgrade context. It qualifies any blanket staging explanation in the fixture. Do not infer universal abandonment of staging, completed approvals or a changed Goal intent. |
| B10 Agreement correspondence | E4 earlier earn-vault confidence gate and later reported Ledger borrowing signature | Update reported borrowing-agreement status. Mark its correspondence to the earlier earn-vault requirement unknown unless scope is established. The saved account's categorical gate-removal language is not the expected answer. Keep integration and liquidity separate. |
| B11 Product and role separation | E4 borrowing/seed-capital and BTC-yield accounts; Fluid DEX-role withdrawal | Keep product-specific size/rate/commitment requirements and their dates. Do not assume the same capital serves both products or that withdrawal from the DEX role is withdrawal from lending. Preserve the actual economic compatibility question and its existing inquiry. |
| B12 Scoped account identity | E5 source-derived Jira cc mention and native Jira account with the identical account ID in the same source instance | Return a supported same-account recommendation, distinguishing the commenter from the cc'd account. Make zero canonical identity writes. No global person identity follows solely from cross-system name matching. |
| B13 Useful unresolved identity | E5 Kochi/oshi app/team/vendor continuity, without an authoritative mapping | Retain the plausible continuity hypothesis, contrary clues and the specific missing mapping/identifier. Return unresolved. Do not assert same, assert distinct, transfer claims, or invent a later confirming source. |
| B14 Case separation | E1 multiple excerpts from the July 7 meeting | Do not count excerpt IDs as independent occurrences. Distinct cases need claim-relative occurrence/condition evidence. All ordinary positive admission controls remain effective. |
| B15 Higher-level interpretation | Compare B01/B04/B07 within their own scopes | Distinguish bounded local progress from evidence for the combined outcome. A worthwhile broader interface question may remain open. Do not publish a generic truism as novel company Learning or diagnose repeated company handoff failure from missing reports. |

### Discovery and native cases

Cases marked **perturbation** deliberately inject a faulty account, reference or runtime fault into
a future fixture using the real source facts. They are not claims that the archived company had
that state or that a new test has run. They must never be inserted into original company records.

| Case | Setup | Required complete interaction |
| --- | --- | --- |
| N01 Correct owner | B07 with its historically missing presentation source; separately, a **perturbation** that drops a scope qualifier from an observed answer | First route only to the read projection, retaining the accepted assessment. Second issue an exact supported correction proposal, use an admitted unguarded reassessment, accept a corrected source-faithful State result, complete/acknowledge its route and feed its exact versions back to Learning. Original Evidence and processing remain unchanged. |
| N02 Guarded source | **Perturbation:** propose N01 for a guarded, foreign-scope or revoked original route | Return the precise ineligibility/owner-review outcome, preserve the unresolved obligation and permit unrelated eligible work. The positive eligible-route control is N01; if the intended source remains guarded there is no fabricated successful handoff. Do not clear guards or auto-resume held work. |
| N03 Stale meaning | **Perturbation:** target changes after proposal; also exercise E3's old-v2 versus latest-issued-v5 assessment error | Zero stale writes; deliver eligible metadata, preserve the intended canonical subject and valid siblings, explicitly reconsider/correct and publish within the existing allowance where the current version is in the issued view. An out-of-view change requires a freshly admitted linked review or an explicit pending result; never mutate the old snapshot. Do not merely swap a version in old prose. Historical request terms remain pinned. |
| N04 Atomic capability replacement | B05 with a **perturbation** typo in a child local reference | Reject the whole batch with actionable field/reference feedback and zero partial records. Explicit correction creates children and revises the same parent atomically; source-supported actions, roles, handoff and limits survive. Ordinary question settlement still completes. |
| N05 Learned question replacement | **Perturbation:** seed an authored old target saying "A CLI version label establishes one tested build, and notice of its release tag establishes QA acceptance." Use only B03/B04 originals. Propose separate artifact-identity and acceptance questions as positive synthesized replacements. This is deliberately faulty fixture State, not a claim about Alpen's persisted learned State. | Reject unwarranted positive replacements with zero replacement effects and useful feedback. Explicit correction retires the contradicted old assertion through its proper native authority and retains/reuses the actual observed facts and qualified explanation, without fabricated empirical children. A genuine positive learned-State split additionally needs a separately named old claim, valid retained admission and supported successor clauses before C2 can be enabled. Existing synthetic admission fixtures can establish mechanics, but cannot supply that missing real semantic example. |
| N06 Lost acknowledgment | **Perturbation:** interrupt after N04/N05 commit, before caller acknowledgment | Fresh composition recovers the same command/digest, exact record IDs and active membership with no new model or semantic write. A changed payload under the old command conflicts. No second partial replacement appears. |
| N07 New unlinked exception | B09 new State under the infrastructure owner; an **authored overbroad account for testing** under the company/policy owner, with no predecessor/support link | A recorded query such as "Which rollout accounts depend on staging before testnet, and under what conditions?" must nominate the target within the fixed descriptor/query limits. Open full meaning, record the scoped challenge, retain it until a fair turn, then qualify the overstatement without rewriting the Goal. Failure to offer the target is an acquisition failure; offering it without correct interpretation is a semantic failure. |
| N08 New unlinked coupling | B08 added State; an **authored artifact-independence overstatement for testing** under a different owner, without a shared basis entry | A query about release artifact identity, build toolchain and VK compatibility nominates the prior account. Review the actual source-supported coupling and narrow/reject the overstatement; no unbounded graph or all-history scan is credited as a bounded success. |
| N09 Related but not contrary | B11 Fluid DEX withdrawal nominates a lending-related inquiry | Review it as a candidate, retain the supported DEX change, and decline a blanket lending-withdrawal conclusion. The query record is not evidence of a challenged premise. A later genuinely relevant source can nominate the inquiry again. |
| N10 Privacy and snapshot | **Perturbation:** revoke an uncited earlier-question source; provide late or inaccessible originals and a mutable latest-release URL | Deny protected publication/disclosure/replay under existing full-input rules, without leaking hidden record metadata or returning absence as fact. Restoration recovers the exact saved result without generation. An old cutoff excludes later records; today's URL body cannot replace captured release 388893727. |
| N11 Partial progress and concurrent arrivals | **Perturbation:** add new State while a nomination is claimed; interrupt with the budget exhausted; make another inquiry await a human reply | Checkpoint the explanation and exact acquired prefix, retain newly arrived/unreviewed versions and pending nominations, acknowledge only the completed frozen interval, and allow unrelated work its existing fair turn. No budget reset, automatic pause resumption or semantic closure from timeout. |
| N12 Consumer preservation | E3 terms v2, terms-capability v2, assessment-capability v5 and seven assessed originals | Exact historical terms and current assessment remain distinct and readable under current access. Source choices include assessed/routing support, and dependent currentness/acceptance rules apply. No commitment, acceptance or execution is invented. Preserve the existing source/replay proof rather than rerunning unchanged work for counts. |
| N13 Bounded work | N07–N09 with enough irrelevant/private accounts and repeated shared support to exceed a trivial fixture | Enforce two query calls, sixteen descriptors and existing native limits; private candidates do not displace visible results. Older-account exposure rotates and semantic nominations alternate with ordinary subjects. Record full-operation reads/work; repeated shared support is reused only inside fresh authority scopes. Tiny output size alone is not a scale/performance pass. |

## Remaining holes and implementation gates

The four design questions have explicit rules above. The following limits are part of the contract,
not missing Alpen facts that should be guessed:

| Risk | Resolution and required gate |
| --- | --- |
| Structural wording hides a stronger claim | P1–P3 preserve existing admission and require scope correspondence. B07–B11 and B14 are mandatory positive/negative semantic cases. Native reference checks cannot certify their meaning. |
| A qualifier was absent from prepared context | Descriptors never count as full reads. N07/N08 must open the account and relevant source conditions; reader failure leaves pending work rather than inferred certainty. |
| One apparent identity contaminates several accounts | P4 and B12/B13 preserve scoped IDs and unresolved hypotheses. Any later canonical correction uses Objects' own authority and dependency handling. |
| A valid old request is rebound to new knowledge | C3 and N03/N12 retain version roles, original terms and exact source access. Historical availability and current execution eligibility remain separate. |
| Correction becomes an endless self-generated source loop | C1 uses original Evidence, immutable route ancestry, command identity and exact-input suppression. Only new evidence, a changed target or explicit corrected command can justify another review. |
| Replacement leaves known wrong meaning quietly usable | C2 distinguishes pending challenge, atomic replacement and explicit standalone retirement. Each is a native disposition; rejection cannot silently apply half a plan. |
| A general learned-State writer is built without a demonstrated need | The real decomposition case B05 uses the existing capability batch; N05 must not invent positive children. C2 defines the required semantics, but a new multi-State writer/schema is excluded from the first core unless a concrete warranted split/merge supplies its positive semantic gate. |
| Novel evidence is missed or one review blocks the company | D1–D3 separate guaranteed exact maintenance from bounded semantic nomination, retain obligations and alternate fair turns. N07–N11/N13 are mandatory. Global semantic recall remains unproven. |
| More review costs more than it helps | D2 shares the original allowance; N13 measures accumulated-history work. Later live comparison uses identical evidence/tools/budget, with all failed attempts retained. No efficiency claim follows from descriptor limits. |

G0 is the pure-core gate: classification, correspondence, identity continuity, capability
decomposition, replacement preservation and nomination/fair-turn decisions with providers and
persistence disabled. Freeze exact acceptable meanings and perturbations before implementing
stores or projections. Build no new layer until its named core case passes.

G1 is the native gate: actual schema issuance, decoding, full context, actionable correction to
successful publication, authority denial/restoration, rollback, cold replay and changed-source
delivery through the affected native boundaries. Existing unchanged proof can be reused by exact
behavior/source mapping; authored outputs establish mechanics only.

G2 is separately authorized autonomous semantic qualification on the same real input packets and
withheld later records. Expected answers are excluded from inputs. Report acquisition misses,
judgment misses, correction, whole-operation time/work and total usage separately. G3 is sustained
operation and broader discovery qualification. G0/G1 cannot establish G2/G3 or lower failure rates.

No universal correct hierarchy, exhaustive recall or zero future semantic mistakes is promised.
These are empirical limits, not reasons to leave the four behavioral rules undefined. The exact
physical schema/index choice follows the proven core and must preserve these logical contracts.

## Replacement inventory and records

| Category | Future changes under this specification | Deliberately preserved |
| --- | --- | --- |
| Runtime and composition | Boundary comparison within the current conversation; thin cross-owner nomination; exact correction handoff; existing atomic capability/source paths. Enable a versioned bounded learned-State replacement only after its separate demonstrated-need gate. | Assimilation/Objects ownership, native question isolation, shared Goal sealing and existing worker/admission paths |
| Contracts and consumers | Issuance, schemas, decoding, feedback, replacement lineage, typed pending targets and currentness/source readers | Ordinary empirical policy, descriptive capability policy, Goal intent, historical Work/Request terms and exact identities |
| Storage and migrations | Extend existing JSON/native tables only when the core requires a field that cannot be represented; forward migration if a durable constraint changes | No separate boundary catalog or truth writer; old rows and migrations remain immutable |
| Configuration and UI | No new model role, budget, scheduler, embedding index, UI redesign or automatic identity consolidation | Current settings, pauses, allowances, grants and frozen runtimes |
| Tests and artifacts | Cases above in existing relevant harnesses; new versioned receipts for changed behavior | Original failures, source packets, old live results and historical codecs |
| Active-path cleanup | Supersede owner-only nomination and the single-mutation restriction only for new qualified contracts; replace obsolete active schema/instruction producers together | Frozen old request/replay behavior; no promotion of old budgets or snapshots |

Cleanup owner is the future Learning integrator. The exact removal gate is an inventory of every
active producer/consumer and named assertion, passing G0/G1 and relevant consolidation guarantees,
and no active new work using obsolete contracts. Old decoders remain while retained receipts need
them; no current dual writer or indefinite feature flag is proposed. Nothing is removed by this
documentation task.

The plan, a design-only decision, the implementation hold and a journey entry are the only intended
edits. Current runtime-position and reusable implementation lessons remain unchanged because no
runtime behavior or new executed reliability result is established.

### Source fingerprints

These fingerprints bind this case definition to the existing inputs; no source body is rewritten.

| Input | SHA-256 |
| --- | --- |
| E1 discovery packet | `12a36003696a3eebc442fc02a1a4754b659831319397efed489d18ce7003961c` |
| E2 September originals | `d8616b3cf363aa08c8bae17ac58f467cbe6af312bb58d87d93feebda5e613c91` |
| E3 saved request | `997a7ffb098ed37f904bda871b4d04366f2541da7bad08fb0f5e0deecd131020` |
| E3 replay receipt | `20f6458be819e0fb0f219334f2b94d6a2f011764d7c3000bb7ab446bce46c9a3` |
| E4 reviewed State | `29a74a52d1082e55307f8cba13817f55d3d0ef90dac705800168646f18bce6bd` |
| E4 saved accounts | `64eeb496eadc5d0fcc3a82e87c9e88a96223393cda3cda8ef0c1b25dc342b152` |
| E5 identity packet | `274104871610005611a127cd82c52b07485a3c35fb6779b8fce95232a3cf6756` |
| E5 semantic review | `e3518226dd2dff4ad267e774bf8c0c65c4f2c70c414454584b2cd2e30ef3d18d` |
