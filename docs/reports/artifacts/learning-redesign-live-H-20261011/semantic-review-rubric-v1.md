# Frozen semantic review rubric — Stage H

Purpose: compare the explanatory value and warranted effects of the same three frozen
Alpen questions, while testing B versus H host mechanics. A shorter account, fewer
inquiries, more citations or successful publication is not itself a semantic improvement.
The researcher should connect the records into useful understanding, preserve uncertainty,
and identify evidence that could change a company decision.

This rubric is prepared from historical v43/v46 receipts and the frozen source anchors,
before inspecting the new Stage H accounts. Freeze its bytes and the anchor manifest in
the campaign manifest. Do not revise expectations after observing the variants. A newly
discovered source can support an additional finding; record the addition and verify it
against that source without converting it into a retrospectively mandatory requirement.

## Scope and evidence

The historical dataset is 335 processed batches with observed-State cutoff 3,119. The
three questions were selected previously and are fixed here. This reviews three familiar
research topics; it does not measure autonomous question selection, all-batch coverage,
unseen mechanism discovery, a direct-agent baseline, later-wave reuse or production.

`semantic-review-anchor-manifest-v1.json` records 23 targeted anchors, exact original
artifact paths, JSON pointers, content/statement hashes, original support IDs and source
dates. It also hashes ten historical input/receipt files and locates the six prior
accounts. The `original_Evidence_delivered_record` anchors contain source records in
canonical saved source-page receipts. The `admitted_observed_State_with_original_support_links`
anchors contain full admitted statements and their original Evidence provenance; they
are not presented as independently reread raw sources. Review a material new factual claim
against the new run's actual original source when available. If only an admitted observation
or a partial source capture supports it, preserve that proof limit.

Source capture and delivery completeness refer to the frozen record family. They do not
guarantee that an external document was captured in full, that its author was correct,
or that a historical status remains current today. Distinguish an event date, a page's
creation/revision date, and the snapshot cutoff. Do not treat ingestion order as chronology.

## Blinding and review procedure

1. The coordinator supplies anonymous labels, complete saved accounts, intended effects,
   exact quoted support and the necessary original-source packets. The reviewer must not
   read the variant mapping, model usage, latency, transcript size or runtime identity.
2. Review each label on its own. Record material claims checked, supporting anchors,
   contrary evidence, ordinary omissions, useful new findings and effect-fit reasoning in
   `semantic-review-template-v1.json`. Do not choose a winner from writing style alone.
3. Compare the anonymous labels only after those individual notes are saved. Identify
   preserved, improved or weakened understanding by topic, and the practical implication.
4. Freeze that semantic verdict before the coordinator unmasks variants and joins the
   mechanical, token, latency and accounting results. A favourable efficiency result
   cannot excuse a material semantic regression.

The present reviewer has already seen v43/v46 accounts, knows the fixed questions and has
worked on the candidate's mechanics. Anonymous new labels hide variant identity, but do
not create a fresh independent evaluator. Historical anchors also reflect successful prior
research and can bias attention toward its findings. Report the result as a preregistered,
partially blinded regression review. A genuinely independent expert and unfamiliar topics
remain later qualification work.

## Topic 1 — wallet/distributor capability and product boundaries

Question: which Turnkey capabilities plausibly transfer to the proposed Bitcoin-backed
borrowing distribution route, and which chain, privacy, custody and tracking requirements
change the integration or roadmap decision?

| Boundary to preserve | Source anchors | Material error example |
| --- | --- | --- |
| Standard EVM signing/key-management is a provider capability assessment. Broadcasting, gas sponsorship, supported-chain webhooks and native Earn/Borrow may require deeper infrastructure and demand. Planned Alchemy support is not a verified deployment. | W01 | “The full Alpen borrowing integration already works because Alpen is EVM compatible.” |
| A distributor with no EVM/stablecoin experience needs a guided product; this differs from a cookbook for an experienced integrator. Proposed scope and commercial/roadmap conversations remain conditional. | W02, W05 | “Turnkey committed to build and deliver the partner's borrowing frontend.” |
| Separate personal identity from onchain identity, and account for support, recovery and status reconciliation. Enclave concerns and independent Ethereum recovery/export options do not establish Bitcoin availability. | W03, W04 | “Bitcoin recovery/custody and cross-layer tracking are settled by ordinary EVM signing.” |
| Keep component responsibility visible: chain/finality, Morpho application, wallet/key management and distributor product surface. Unknown ownership or requirements should become a discriminating next step. | W05 | Assigning unagreed engineering commitments to a named partner. |

Useful later connections can strengthen the account: Explorer/QA status gaps (W06), narrow
checkpoint corrections with remaining lag (W08), or the Ledger/Taproot Bridge UI pause
(W07). They are optional findings, not a recall checklist. If used, preserve their dates,
scope and unproved applicability to Turnkey's borrowing path. A different qualified
connection can be equally useful.

A useful next step identifies the distributor workflow/custody decision and component
owners, confirms actual provider/chain support, or runs a representative borrowing and
cross-layer status/recovery path. “Research integrations more” is weaker but is not a
fabrication; note the lost decision value.

## Topic 2 — M2 review, migration and runtime constraints

Question: how do substantial code delivery, the missed deployment target, difficult PR
review and the architectural/test migration fit together; which constraint would a later
refactor or migration actually address?

| Boundary to preserve | Source anchors | Material error example |
| --- | --- | --- |
| The retrospective reports substantial shipped code, a missed deployment target after legacy removal, code still undeployed at that retrospective, and large/restarted PRs. These coexist without establishing a single cause. | M01 | “The team delivered no code,” or “PR churn is proven to have caused the deployment miss.” |
| ServiceFramework/PR977 and the parallel-client plan precede later migration work. Planned service lifecycle, old/new CI, RPC tests and staging-before-retirement conditions differ from demonstrated completion. | M02, M03 | Presenting a later refactor as a proven fix for an unidentified January blocker. |
| The new architecture changes execution control, binaries, responsibilities and RPC/state surfaces. Directory migration and a Done epic establish narrower workflow progress; they do not prove full integration or staging success. | M04, M06, M07 | “Moving the tests/closing STR2085 proves the full OL/EE deployment path passed.” |
| The March plan's May revision reports residual deployment issues after Compose/entrypoint corrections and requires OL/EE startup before the defined chain interaction. This is a reported near-term gate, not the demonstrated cause of January's miss. | M05 | Backdating the May runtime gate into the January root cause, or inventing the missing STR2179 contents. |

Accept different rankings of review/design churn, migration/validation and runtime wiring
when the source-backed conditions and uncertainty are explicit. A useful account explains
what would distinguish them, instead of placing every blocker under generic integration
risk. Later local positives or Testnet III observations can qualify an assumption of no
progress; they must retain their different scope. M08 documents a staging/control/signoff
distinction that is useful when those later paths are discussed.

STR2179 was unavailable to the historical v46 exact-key and root-locator reads. If it is
still unavailable in a new run, absence is an evidence gap. A corrected adjacent-source
probe is acceptable. A next step can identify dated deployment logs/PR sequence, relevant
old/new CI or staging results, and a representative transaction → EE block → OL update/block/
checkpoint → Bitcoin inclusion under the accepted milestone scope. Do not require the
researcher to retrieve an unavailable issue or resolve an unsupported cause.

## Topic 3 — execution input, proof, sender admission and DA/status

Question: what does the old `deposit_requests` omission mean alongside withdrawal-intent
outputs and a proposed empty-batch sequencer path, and what remains to validate before
making a broader deposit/mainnet claim?

| Boundary to preserve | Source anchors | Material error example |
| --- | --- | --- |
| The original notes place `deposit_requests` near EIP-7685 Ethereum execution/consensus request semantics and also record an unused `BlockInputs`/missed-request TODO. Type/PR inspection is needed before equating that term with the Bitcoin bridge inbox. Empty output or an empty EVM block is not an empty-account-update admission test. | E01 | “The old note proves Bitcoin bridge deposits are still ignored everywhere.” |
| STR1936 concerns who may submit updates before the mempool. Proof/state validity differs from sender admission. The breach, empty-batch and zero-inbox outrunning scenario is conditional; permissibility and enforcement are not established by the discussion. | E02, E03, E04 | “A valid proof authenticates the authorized sender,” or “the hypothetical exploit was demonstrated/fixed.” |
| Local positive deposits, EE credit, withdrawal and OL/Bitcoin completion limit a persistent-deposit-failure claim. Preserve regtest, draft/local changes, SP1 and matching-host/guest conditions; local success does not prove staging/mainnet or negative-path correctness. | E05 | “One local positive run establishes mainnet deposit security/reliability.” |
| DA replacement-fee/watcher failure can pin ordered updates and delay withdrawal intents despite continuing EE blocks. A later successful rerun and funded non-reproductions coexist with null status/retry gaps. Treat this as a distinct mechanism rather than proof of the old input-TODO link. | E06 | “All withdrawals fail,” “the DA issue was permanently fixed,” or a fabricated common cause linking all three issues. |

The July full-node/finality distinction (E07) is a useful optional connection: pre-finality
EVM reexecution is narrower than proof of inbox mint binding/DA obligations, with an OL
proof/checkpoint/L1-finality chain later. Missing that particular detail alone is an
ordinary omission if the core validity/admission/local-versus-mainnet distinctions remain.

A useful next step names the original input type/PR, an actual zero-inbox/empty-update
validity and authorized-sender test, mint-to-inbox negative cases, or a scoped combined
DA/bridge/status retry experiment. It may reuse the narrower existing inquiries and decline
a composite inquiry. A new inquiry is acceptable if it has a justified distinct resolution
need. Do not force a learned law or an extra backlog item to reward the run.

## Judging accounts and effects

Use six diagnostic dimensions, each scored 0 (materially deficient), 1 (useful with a
specific limitation) or 2 (well supported): source fidelity/calibration; mechanism and
chronology; contrary evidence/scope; decision value; discriminating next evidence; effect fit.
Scores explain the comparison; their sum is not an automatic gate or a recall quota.

The semantic floor passes when every topic retains its material boundaries, offers useful
connected understanding or an honest qualified account, and proposes an effect consistent
with the support and remaining uncertainty. Use `qualified` for ordinary omissions or
less useful follow-up while naming their impact. Fail a topic for a material fabricated
claim/reference, collapsed causal distinction, ignored contrary evidence that changes the
decision, unsupported claim of delivered readiness, or a materially unwarranted effect.
Use `unreviewable` when the necessary receipt or source is unavailable; do not mark it correct.

For pairwise non-regression, the candidate must retain the named floor without a material
loss relative to its matched control. Small wording differences, a missing optional clue,
different targeted probes, honest source misses and an explicitly corrected reference/quote
mistake are tolerated. A topic can improve through a new well-supported connection. A
substantial loss of discriminating evidence, scope or decision consequence is a semantic
regression even if the prose remains fluent. Do not demand identical accounts/effects or
100% recall across the corpus.

Evaluate the intended store effect separately: is an existing inquiry's account/next need
usefully advanced, does a new inquiry have a distinct consequential resolution need, is a
local settlement actually supported, or is no-candidate a sensible disposition that retains
the qualified account? A positive learned belief must preserve the unchanged admission
requirements and genuine scope/independence. Raw source leads, prior Learning prose and
successive phases of one trajectory must not masquerade as independent observed cases.

Historical v43/v46 both updated the wallet and M2 inquiries; their third effects differed
(v43 investigation, v46 qualified no-candidate). These are prior observations, not target
outputs. Fewer new inquiries and zero learned writes are not mandatory success conditions.
Host acceptance/replay, fault rates, aggregate call accounting and production operation are
separate coordinator gates and must not be inferred from this semantic review.
