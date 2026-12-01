# Learning saved-outcome quality audit — 2026-09-21

## Verdict and scope

The four saved outcomes demonstrate useful synthesis, but do not demonstrate autonomous discovery of a deeply hidden, founder-surprising explanation. Three are open inquiries; the fourth is a modest descriptive pattern with unresolved competing explanations. No founder evaluated these findings, so this audit cannot measure actual surprise or value.

Read-only audit of native-adoption candidate02 questions1–3 and candidate04's recovered candidate03 question4. Inspected saved questions, issued State, exact outputs, Search receipts and 26 cited original Evidence records; then read ten accessible issue/comment records for the two exact targets missed by question4 Search. No new model calls, runtime edits, publication changes or source intake. Historical receipts and learned State remain unchanged. This is an independent audit, not a rewritten run verdict.

Local evidence bundle: `artifacts/learning-insight-audit-20260921/`: `audit-inputs.json`, `source-review.txt`, `target-source-availability.json`, `missed-target-records.json`.

## Outcome review

| Question | Useful contribution | Limitation |
|---|---|---|
| Delivery readiness | Separates code/staging progress from process correction and public-user validation; identifies later bounded deployment progress. | Most distinctions are already in initial State. Does not trace whether review/design/planning failures persisted. An April placeholder does not establish the September plan's condition. |
| Partner readiness | Distinguishes basic signing, deep integration and market/liquidity prerequisites. Most commercially consequential lead. | Sources already explicitly describe these dependencies. No dated dependency chain establishes which constraint governs progress. Waiting for completed deployments is too narrow for investigating present prerequisites, though needed for some elapsed-time claims. |
| Sequencer testing | Correctly distinguishes restart testing from an adversarial proof race. | The source itself raises the conditional risk, and State already distinguishes authentication from liveness. Whether empty transitions are currently allowed is explicitly uncertain. This is a useful coverage inquiry, not a newly established vulnerability. |
| Infrastructure cleanup | Compares removals and retention across July/September episodes. | Broadens the claim to selective cleanup, fails to discriminate ticket-local scope from recurring strategy, overlooks available qualifications and misses decisive issue records and later updates. |

Cited State versions / newly retrieved cited versions: Q1 8/1; Q2 9/4; Q3 6/1; Q4 4/2. Q4's two new versions derive from one comment. These counts are provenance diagnostics, not insight scores. All four used two of three available per-question Search rounds, with truncated source results. This does not prove that an extra round alone would solve them; the shared old tool allowance also affected the earlier pass.

## Concrete question4 failure

### Named-source intent was not fulfilled

The second Search explicitly requested “Retrieve only Jira issue STR-4060 … and all of its comments” and STR-4409 plus later comments. The raw source results instead included unrelated STR-2105, STR-3625, STR-4020 and STR-4029. The audit found both requested issue bodies and eight comments inside the same frozen evidence cutoff26351. All ten passed the recorded principal's document visibility check at catalog/entitlement1341 with empty compartments. Their absence from those results was not evidence of missing company data.

`src/fyralis/retrieval/postgres.py::_exact_source_reads` recognizes only whole-string `read|open|fetch|show <locator-or-key>` commands. Natural requests beginning “Retrieve only Jira issue…” cannot activate that path. This establishes an exact-intent routing mismatch; it does not attribute every ranking failure to that regex. Bare issue lookup also does not itself guarantee collection of all comments. Any repair must cover the requested issue family, chronology and authorization, not merely add another verb.

### The missed records answer the purported uncertainty

- STR-4060 issue body (`ev_71b55b57608887c3969b3b2c0b9a5c76`) explicitly says scale down to save cost, preserve keys/data/configuration so the stack can resume easily. The model's narrow extension comment lacked that rationale; the original issue supplied it.
- STR-4409 body (`ev_e43b99182f6f8e16a8126b5972feabf6`) says destruction forces days of re-garbling, had previously triggered invalid-table-seed failures (STR-4360), and releases IPs that Chainflow must allowlist again. Thus retention has concrete recovery-time and external-partner dependencies, beyond generic “future reuse.”
- STR-4409 intermediate comment (`ev_86ea8da38404aa4aaa7c0970dd486079`) reported23 running pods. Later full-shutdown/closure comments (`ev_dfe16db3a70b541d2b41ff40073fb7d2`, `ev_39b070d3049b2ed595839b689a6edc15`) report zero pods and zero nodes, retained storage and network identities. The saved assessment accurately quotes an intermediate episode but does not integrate this later evolution; it must not be presented as the final operational state.
- Closure says Testing II confirmation was handled directly with Abishek, while destructive reclamation remains open. It does not disclose the decision clearly enough to infer that Testing II will or will not happen.

### More consequential cross-time connection in the missed sources

STR-4060 closure (`ev_4572446f068d2791e45483dc02f876df`) warns a future Terragrunt apply would restore node minimums and restart capacity. STR-4409's later comment records actual autoscaler regrowth because the FoundationDB operator still demanded18 pods; pausing the controller removed that demand. It separately warns manual scale-down is not GitOps-durable: syncing five apps can restore workloads and nodes. STR-4411 owns the durability follow-up.

Audit synthesis: across these episodes, durable cost reduction depends on changing the automation's desired state, not just stopping resources. Preserving data supports resumability; leaving automation inconsistent can reverse the shutdown. That is a more specific mechanism and decision-relevant question than “this person cleans up selectively.” It is source-supported audit synthesis, not an autonomous Learning success, novel-to-founder claim, proof the follow-up remains unresolved today, or proof of company-wide causality. Next evidence would be the durability follow-up and observed post-apply/sync behavior.

### Reasoning failed to use available qualifications

The cited STR-4330 State `olstev_da5f5cdeb38744966c89d84e5ca62788` explicitly includes invalid Route53 IAM keys. The final explanation selects harmless DNS retention and omits that qualification. This was not lost during assimilation: it was present in the cited State. Invalid credentials do not establish that retention was forced, but complicate its use as clean evidence of deliberate policy.

The output acknowledges ticket-specific scope as a credible alternative, then uses STR-4330 to reject “indiscriminate or accidental retention.” Those are different alternatives. Both a general selective practice and ticket-local instructions predict selective deletion. The evidence therefore supports the bounded description better than the implied explanatory inference. STR-4330 also explicitly links the July shutdown; its temporal relationship is not a hidden link independently discovered by Learning.

## Deepest evidenced issue and next repair

The session now completes useful work, but it can accept a plausible synthesis without establishing that it read the decisive records, followed later updates, or tested the actual competing explanation. Three interacting failures are visible here:

1. Search can miss explicitly named, accessible source families while returning adjacent material.
2. Reasoning can omit qualifiers already in State and substitute an easier alternative to reject.
3. Selected questions and completion judgments reward useful categorization more readily than a consequential, evidence-discriminated explanation. This last point is a hypothesis from four outcomes, not a measured universal prompt defect.

Priority is a bounded repair around the demonstrated failure: make named issue-plus-comment reads dependable, verify chronology, and require an explanatory conclusion to confront its original strongest alternative and material qualifiers. Do not turn this into a blanket requirement for final outcomes: valuable future-evidence questions must remain open, and pre-outcome mechanisms can still be investigated.

A focused regression should use the actual saved natural-language requests and authorized snapshot, verify issue-family retrieval and later updates, then evaluate whether Learning integrates recovery cost, partner allowlists, controller demand and durability without overstating causality. The now-revealed answer is a regression target, not a fresh autonomous-discovery benchmark. Founder-surprising discovery still requires an untouched case and independent founder judgment.

## Lifecycle and records

Added this report and read-only audit artifacts; updated current position and journey. No contracts, schemas, migrations, configuration, tests or runtime paths added, changed or retired. Preserved all historical failures and saved outcomes. No new compatibility path or cleanup deferral. No decision/TODO change: this audit recommends a repair but does not implement or explicitly postpone it. The reusable lesson is recorded below in engineering learnings.
