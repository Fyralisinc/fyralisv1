# Alpen paused-run semantic quality audit — 2026-09-20

**Verdict: useful, generally careful source extraction; incomplete and sometimes stale company understanding. The current checkpoint does not qualify the intended Goal-centered experience, and continuing the same runner would extend the demonstrated gaps.**

The strongest positive is preservation of attribution, uncertainty, proposals versus execution, and detailed technical explanations. The strongest negative is that workflow completion conceals semantic abstention: eleven completed batches committed none of their proposed State, and a later completion report was consequently omitted while an earlier pending status survives. In addition, the operator runner does not enable inferred Goals or semantic identity discovery.

This is a read-only audit. Alpen remains paused. No live model calls, replay, migration, runtime repair, source fetch, or canonical database writes were performed. These findings describe `fyralis_alpen_20260920_run5`, not a new model trial or the entire Fyralis product.

## Evidence and method

- Audited database: `fyralis_alpen_20260920_run5`, tenant `tenant-alpen`.
- Inspected checkout: `codex/alpen-performance-reliability`, HEAD `78e1045459685251a01344c5b675e7c66ec3793c`, with pre-existing uncommitted work. Code pointers explain inspected wiring; persisted journals and receipts establish executed behavior.
- Frozen preflight: `~/fyralis-company-trial-alpen/snapshot-20260616-20260918/preflight-batch30-complete-v3.json`.
- Preflight SHA-256: `36c912c8de14810116b2652404b1b08cb44b9c2742310d65c628cc8d81b6d38f`.
- Authorized target remains the first 1,746 plan batches containing 13,158 Evidence records.
- A read-only, repeatable-read export is preserved at `~/fyralis-company-trial-alpen/audit-20260920-paused/snapshot.json`, SHA-256 `3c49b909b8da64ec088e0dd7f5f63dccec2f53f42aba28e1cec28eb1de3b8d36`.
- The protected audit directory also contains `summarize.py`, `structural-summary.json`, `entries-labeled.json`, `state-inventory.txt`, `review-packet.json`, inquiry/batch-attempt/route exports, and `prefix-10-evidence.json`.
- Structural checks cover all 566 persisted entry versions and all 75 durable batches. Qualitative review screened the State inventory and examined 38 deliberately selected current entries against supporting source passages, including inherited support for extended revisions. Additional targeted checks examined omitted source updates and five malformed endings. This is a diagnostic sample, not a random benchmark or an estimated factual-accuracy percentage.
- Evidence labels such as S324 refer to `entries-labeled.json`; each resolves to the actual entry/version, owner, basis IDs, and statement. The sample registry below records what was checked.

Source fidelity means a statement correctly represents its cited source. It does not independently verify a meeting participant's assertion, a design document's safety claim, or a historical record's continued truth. No new QA or frontend interaction was run; conclusions about user-visible risks follow from saved State and absent Goal records.

## What has actually completed

| Measure | Observed |
| --- | ---: |
| Imported Evidence | 26,351 |
| Durable completed batches | 74 |
| Evidence in those completed batches | 583 |
| Completed batches with State writes | 63, covering 504 Evidence |
| Completed batches ending in abstention with no writes | 11, covering 79 Evidence |
| Retryable batch | 1, covering 5 Evidence |
| Published routes | 595 |
| State effects | 336 |
| State-entry versions | 566 |
| Active entries | 488, on 156 Objects |
| Entry operations | 488 adds, 78 revisions, zero closes |
| Goals / Gap / Next / Outcome records | 0 / 0 / 0 / 0 |
| Learning batches | 0 |
| Inquiries | 4: one open, three expired |
| Journaled model-requested Searches | 0 |

The 583 completed-member Evidence records are 2.21% of all imported Evidence and 4.43% of the authorized target. Evidence includes document sections; these are not 583 complete meetings or 583 whole source documents.

The 74-batch figure is an operational terminal count, **not 74 semantically successful batches**. Journal row status also needs its terminal outcome interpreted: all 76 semantic run rows say `completed`, but their outcomes comprise 63 runs with writes, 11 abstentions and two retryable failures, including a superseded attempt.

There is a separate coverage anomaly: exact completed membership matches plan ordinals 1–9 and 11–75. **Ordinal 10 is missing from durable batch membership, although all twelve of its routes are published.** That accounts for 595 published routes versus 583 completed batch members. No singleton jobs cover those twelve records, and no surviving State basis in this export cites them. Their current-state provenance is therefore unproved. This audit did not establish which historical recovery step caused that discrepancy.

`_pending_think_batches()` currently skips batches based on published routes after checking only explicitly failed durable batches. It does not establish that every skipped published batch has a complete matching receipt. The next continuation must reconcile ordinal 10 and use exact prefix membership; a count-only remainder could move beyond the intended prefix while retaining this hole.

## Findings that affect semantic quality

### 1. Goal and semantic identity capabilities were omitted from this runner — critical for the intended experience

`TrialLiveThinkControllerV1.run()` passes the model, frozen semantic config and batch size to `compose_runtime()`, but passes neither `identity_model` nor `normal_write_capabilities`.

The composition defaults are `{SEARCH, OBJECT_STATE}`. Goal context and Goal tools are gated by `RunCapability.GOAL`. The database corroborates the consequence: every saved run has null Goal context, no Goal disposition, and no Goal versions; identity runs, shared-identity sessions, aliases and semantic identity-definition support are all empty.

This differs from the existing inferred-Goal demo, which explicitly supplies `identity_model=model`, Goal capability, current inline Search contracts, and live provider metadata. The implemented capability exists elsewhere in the repository; the Alpen operator entry point did not use it.

Clear Goal candidates already occur in processed source material:

- S324: Simanta corrects himself from August 31 to **August 21** as the target for an operational shadow mainnet.
- S549: Stefano describes a three-week CLI safety-testing ambition before tentative internal mainnet, including recovery and movement of funds.
- S059: partner deployment in less than a week is explicitly an **aspirational** goal and must retain that weaker standing.

These should be evaluated through ordinary Goal admission with evidence-backed owners and standing; they should not be blindly turned into accepted objectives. Zero Goals here is a configuration exclusion, not evidence that Alpen has no goals or that the model cannot infer them.

### 2. Repair failure discarded otherwise useful whole-batch proposals — critical coverage defect

Eleven completed batches terminate as `abstained_no_write`. They cover **79 of 583 completed-member records (13.55%)**. None of those 79 records appears as basis in any surviving entry version. Their source Evidence remains intact, so this is loss from the derived State representation, not deletion of original data.

The eleven first proposals contained **90 add/revise operations** before rejection. This is a candidate-operation count, not 90 validated facts: the proposals themselves were not admitted.

- Nine batches hit mandatory same-scope inquiry novelty review. The diagnostic requests `lookup_investigations`; the repair turn cannot perform it, and the saved replacement abstains.
- One batch tried to revise a newer entry using older material, encountered the temporal-regression guard, and abstained.
- One batch tried to add an already-active dimension whose exact mutable entry had not been exposed, then abstained.

Saved repair language explicitly states that the required lookup is unavailable in the repair scope. The ordinary v55 terminal-turn path does not supply the native investigation-lookup callback that the inline path supplies. This is a contract/composition and recovery problem, not simply a failure to understand the source.

`workflows/outcomes.py::status_for_outcome()` intentionally maps `ABSTAINED_NO_WRITE` to workflow `COMPLETE`. The live runner counts that terminal status as completed. That mapping can be operationally valid, but it is insufficient for the user's semantic-success target and must not be reported as captured understanding.

The dropped proposals included operator counts and launch topology, QA constraints, controlled-sandbox mainnet operation, release/deployment updates, and partner/product dependencies. They were not exclusively low-value conversation.

**Concrete consequence: STR-3847 has stale active State.**

- Evidence `ev_e8e9504c5811158712385af636528a89`, July 21 at 12:51 UTC: scope deployed, functional testing still remains before Done.
- Evidence `ev_b645a08783d69e030064d6125702fc84`, ten minutes later: explicitly closing as Done; testing continues and any findings get separate tickets.
- The later record belonged to an inquiry-repair abstention. It has no admitted State basis.
- Active S525 still says testing remains before the issue can be marked Done.

S525 faithfully paraphrases its own older source. It fails as a sufficient account of the latest status available in the acknowledged input. This distinction is why citation validity alone does not establish company-state quality.

### 3. Useful inquiries expired almost immediately because intake order is not assimilation progress — high

Three consequential inquiries were opened and expired at the next semantic run:

| Question | Opening Evidence sequence | Expiry threshold | Approximate interval between opening and closing run starts |
| --- | ---: | ---: | ---: |
| Did Finance know about the additional 2 BTC fronting requirement? | 5,832 | 10,832 | 112 seconds |
| Was BIP39 wallet compatibility implemented before mainnet use? | 5,845 | 10,845 | 107 seconds |
| Does the integration payment trigger on shadow mainnet or public announcement? | 17 | 5,017 | 105 seconds |

All closed as `inactivity_window_elapsed`, with no progress state. Their last matched/evaluated sequence stayed at their opening sequence.

The source snapshot was imported in source groups and then processed in an interleaved plan. `investigations.py` derives current sequence from the maximum trigger Evidence sequence and expires ordinary inquiries whose threshold is below it. Switching to a previously imported higher-sequence source can cross the threshold immediately without thousands of relevant observations being processed. Learning-origin inquiries have a special exemption; these assimilation-origin questions do not.

The sole surviving open inquiry concerns an unresolved Jira mention and began at sequence 23,504, giving it a threshold beyond the current corpus. This creates an accidental source-order advantage rather than evidence of superior semantic importance.

### 4. Saved knowledge is largely a collection of source reports, with weak company identity and cross-source integration — high

There are 2,937 registered Objects, but their kinds are 1,341 documents, 1,475 `other`, 117 people and four projects. The four projects are source-local Jira projects. The 117 people retain Slack, Notion or Jira account labels. There is no canonical Object named Alpen/Alpen Labs, David Seroy, Simanta Gautam or Stefano Pepe in this registry. A `koshi` source container exists; that does not establish a canonical cross-source product identity.

Active State ownership is:

- 346 entries on document Objects;
- 126 on `other` Objects, principally source containers/issues;
- 14 on people represented by source account labels;
- two on a Jira project.

All 566 versions are observed `Attributed report` statements. Across the 488 active entries, **none has support spanning source families, even after inherited revision support is included**. There are no localized capability records and no Learning batches. This does not imply all useful relationships were omitted: many are accurately recorded within individual meetings and documents. It does mean this run has not demonstrated the joined company representation expected by the product.

Example: Ledger negotiation, Fluid/Bebop dependency, curator response, borrowing rates and liquidity availability are all described. They remain scattered over meeting Objects instead of being maintained around canonical Alpen/partner/product identities and Goals.

An ownership risk is visible in S074: a Slack assertion about the bridge system is attached to an Object named `Bridge` whose exact source reference is a Notion page ID. The statement is textually accurate, but an existing source container with a matching name is not proof of business-entity identity. This needs review before treating that node as the canonical technical system.

### 5. Zero model-requested Search, alongside concrete unresolved referents — high qualification gap

No journaled Search exists in the 76 semantic runs. This **does not mean there was no retrieval**: saved State context and prior supporting Evidence were automatically loaded, and 132 of 336 State effects carry historical State inputs. The defect is the absence of demonstrated active discovery to settle missing context.

Multiple saved statements explicitly retain unknown referents or opaque account IDs. The model also attempted to open inquiries about unknown approvers, assignees, linked issues and the basis for launch requirements, then encountered the repair dead end described above.

The run therefore does not prove cross-source identity resolution, source-thread reconstruction, or Search-dependent understanding. Enabling Search in a capability set is not the same as exercising it successfully. A new bounded qualification should require discovery on cases where the answer exists outside the trigger packet.

### 6. Five active statements have unfinished or malformed endings at the exact schema limit — medium, directly user-visible

All five are exactly **1,959 characters**, matching the response schema's `1,980 - len("Qualified synthesis: ")` statement ceiling. Their bad endings are present in saved model responses, so they are not merely terminal-display clipping.

| Label | Subject | Saved ending/problem |
| --- | --- | --- |
| S252 | BTC credit-market thesis | Ends in an unexpected language fragment after “without hidden…” |
| S271 | Trust/governance controls | Ends “slow upgrades gated by” |
| S282 | Liquidity bootstrapping terms | Ends with malformed “Kirk Hُt” after an otherwise detailed account |
| S286 | Alpen architecture | Ends “bundlers and full nodes in the Alpen” |
| S561 | Account abstraction | Ends “allowing account inclusion to be0” |

The common boundary strongly implicates output-length pressure, but this audit did not isolate provider constrained decoding versus generation behavior. There is no evidence that the database independently chopped these values. Preserve the source-supported substance, then repair the incomplete statements into complete, concise answers to their maintained dimensions; simply raising the ceiling would not demonstrate a semantic fix.

### 7. The processed subset is not representative of three months of company activity — scope limitation

| Source | Evidence in completed batches | Imported Evidence | Coverage |
| --- | ---: | ---: | ---: |
| Slack | 105 | 17,454 | 0.60% |
| Jira | 106 | 2,855 | 3.71% |
| Notion | 105 | 2,035 | 5.16% |
| Fireflies | 106 | 3,753 | 2.82% |
| Public web | 105 | 196 | 53.57% |
| Public research | 56 | 58 | 96.55% |

These are completed-member counts and include abstained batches; they are not counts of successful extraction. Interleaving covers every source early but gives the small public collections much greater relative coverage than day-to-day Slack. Several meetings contribute many sections; those are not independent company episodes.

The private input also includes historical content outside the advertised three-month interval. Among the completed members, 89 Notion records and 46 Jira records have source-updated timestamps before June 16, 2026. Examples include a September 2025 refactor plan and a 2025 insurance proposal. These may be useful imported historical context, but the checkpoint cannot be described as exclusively current three-month material. Public historical research was explicitly intended.

## What the model did well

The targeted review found substantial positive semantic behavior. Examples below are source-fidelity findings, not independent verification of Alpen's current operations.

- **Modality:** S083 keeps an exploratory marketing design explicitly unadopted. S088 describes PRs expected to close a ticket without claiming closure. S125 preserves Ledger as unsigned. S194 keeps counterparty onboarding subject to compliance. S246 keeps private mainnet as an uncertain expectation. S324 correctly captures August 21 after the speaker's correction and does not claim the target was met.
- **Uncertainty and authority:** S295 preserves the question of Finance awareness instead of concluding Finance was uninformed. S360 retains uncertainty over both the integration-fee payment status and launch trigger. S510 attributes the four-week notice requirement to the Slack speaker instead of claiming to have independently read a contract.
- **Technical distinctions:** S109 preserves that BTCIO's problem was operationally unusable change under sustained posting, not permanently unspendable 546-satoshi outputs. S130 preserves the building-versus-validation empty-account mismatch. S216 preserves the trusted-operator restriction for reduced security parameters. S396 preserves recovery without data loss, together with the reported root cause.
- **Nontrivial relationships:** S147 retains the causal chain linking stake, disprove/assert costs, challenge cost, denomination and fronting. S167 connects slow-bridge settlement, Cumberland's constraints and a proposed fast-bridge liquidity float. S282 preserves different economics for initial seed capital versus larger callable liquidity, although its ending is defective. S445 retains the distinction between incentives and a repayable interest-free loan.
- **Historical qualification:** S330 explicitly records that the earlier soft-fork-dependent rollup design was paused in favor of a buildable design. S298 qualifies the signet description as the captured document's position. The records support an evolution story; they do not yet establish one canonical current architecture.
- **Source-grounded revision:** All 78 revision predecessors exist and remain in history. However, 75 revisions join material with the same source-updated timestamp, usually different sections of the same document/meeting. Only three revisions span different source timestamps, all in Jira. This is stronger evidence of within-document accumulation than of robust evolving-company reconciliation.

Mechanical provenance checks found no missing direct basis Evidence, missing owner/grounded Object, broken immediate predecessor, or direct basis outside the recorded model Evidence exposure. These checks validate referential integrity, not entailment or recall. The stale STR-3847 example passes them.

## What a user could reasonably learn from the saved material

A human reading the stored reports can already reconstruct several useful themes:

1. Alpen's target product connects Bitcoin-backed borrowing/lending, distribution partners, market infrastructure and liquidity. Technical deployment alone does not settle commercial readiness.
2. The mainnet plan distinguishes a constrained or unannounced phase from public announcement, with partner readiness and communications affecting that transition. Records from different dates must not be collapsed into one definitive launch date.
3. Ledger distribution, Fluid/Bebop integration and curator/LP commitments are interdependent in the reported go-to-market discussion. The sources explicitly leave major liquidity commitments unresolved.
4. Fronting capital, settlement float, incentives and integration payments are different financial requirements. The saved text preserves several of these distinctions; it does not resolve a current complete funding requirement.
5. Engineering readiness includes wallet recovery and BIP39 compatibility, operator assumptions, notice obligations, deployment verification and test completion. A merged PR or Done ticket alone is not reliable proof of every downstream readiness condition.

These are audit syntheses from saved statements, not newly persisted Learning or demonstrated application answers. The product's ability to reliably retrieve and present them remains untested in this paused checkpoint.

## Recommended order before resuming

1. **Close the runner composition gap on an isolated clone.** Use the existing identity/Goal/native-lookup path already exercised by the inferred-Goal demo. Freeze a new versioned execution plan if contracts/configuration change; preserve this database, frozen preflight and receipts.
2. **Prove the inquiry-review path can finish.** Reproduce one rejected batch without fresh broad processing, ensure mandatory lookup is actually callable, and validate the final batch including previously valid sibling State. Keep novelty and temporal checks intact.
3. **Repair semantic coverage explicitly.** Reconcile ordinal 10, the eleven abstained batches and the retryable batch. Do not mark routes pending or reset journals by hand without the existing recovery invariants. Success reporting must distinguish writes, valid no-change, semantic abstention and transport failure.
4. **Fix expiry against the actual interleaved processing order.** A question opened now must not expire solely because the next source has a much higher import sequence. Verify funding, BIP39 and payment-trigger inquiry survival and eventual resolution with relevant evidence.
5. **Repair the five incomplete statements and qualify source-time handling.** Prefer complete concise maintained answers over endlessly extending prose to the cap. Confirm that a later completion updates the current view while preserving the earlier pending report.
6. **Run one small discriminating live qualification, then expand.** Suggested cases: STR-3847 pending → Done despite out-of-order input; inferred mainnet target with correctly qualified standing; source-discovered person/project identity; unresolved funding question surviving interleaving; Search-based discovery of a decisive non-trigger record; complete text under the response limit; exact replay without extra model calls.
7. **Only then continue the frozen 50% objective**, with exact target-membership and semantic-outcome monitoring. Increasing throughput first would produce more of the same gaps.

No implementation or new live-run authorization is assumed by this audit. The run and monitor remain paused.

## Targeted review registry

The selected sample examined 38 active statements. “Supported” below refers to the central claim and highlighted qualification checked against source passages; it is not an exhaustive independent audit of every clause of every source. The long records were checked with their inherited evidence lineage. No overall accuracy score is inferred.

| Labels | Checked meaning | Result |
| --- | --- | --- |
| S005, S061 | Planning status; unpopulated testnet-plan placeholder | Supported; historical-date limitation remains |
| S059 | Aspirational sub-week partner deployment | Supported; no Goal was created |
| S074 | Bridge reads assignments from ASM | Text supported; canonical owner identity questionable |
| S083, S088 | Unadopted design; expected PR closure | Supported modality |
| S109, S130 | BTCIO UTXO nuance; Pectra account divergence | Supported mechanism |
| S125 | Ledger unsigned and proposed fee split | Supported qualification |
| S134, S137 | Limited Grafana exposure; staged readiness and recovery | Supported attributed reports |
| S147, S167, S194 | Cost dependencies; settlement float; tentative onboarding | Supported relationships and conditions |
| S173 | Borsh feature-gating decision | Supported |
| S205, S216 | Benchmark placeholders; reduced versus full security parameters | Supported source-specific bounds |
| S246, S324 | Private-mainnet expectation; corrected August 21 target | Supported, not proof of launch |
| S268, S282 | Curator engagement; seed versus callable capital | Main claims supported; S282 malformed ending |
| S295, S317 | Finance awareness unknown; wait for named input | Supported uncertainty; identity remains unresolved |
| S298, S330 | Captured signet state; historical design paused | Supported source-time qualification |
| S345, S360 | Wallet compatibility requirement; payment uncertainty | Supported; related inquiries prematurely expired |
| S396, S434 | Runner recovery; premature Jira automation closure | Supported |
| S417, S445, S486 | Swap-provider proposals; liquidity constraints; NYDIG role | Supported attributed positions |
| S500, S510 | Alert-query revert; four-week notice requirement | Supported attributed reports |
| S525 | Testing needed before Done | Supported by its older source, stale against the later acknowledged comment |
| S549, S555, S563 | CLI safety plan; VK recovery; qualified mainnet announcement risk | Supported plans/outcomes as reported |

## Lifecycle record

Added this audit report and a protected local diagnostic bundle. Updated current context and the journey with the corrected proof boundary. No runtime paths, contracts, schemas, migrations, model configuration, tests, database contents, automation settings, or existing receipts were modified. No path was superseded, retired or deleted. Historical failures and all pre-existing working-tree changes remain preserved. Decisions, learnings and TODO records are unchanged: this turn diagnoses existing behavior and recommends work; it does not select a new implementation design or agree to a deferral.
