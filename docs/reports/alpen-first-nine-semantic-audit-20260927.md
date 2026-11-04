# Alpen first nine batches: semantic audit

Date: 2026-09-27. Run and heartbeat remain paused. No runtime, prompt, database,
published result or frozen receipt was changed. This audit made zero model or
embedding calls.

## Assessment

The prefix is a useful, generally faithful factual substrate. It preserves technical
mechanisms, uncertainty, historical timing and several continuing pursuits. It is
not yet a complete, coherently connected account of the company: important facts
and Goals are omitted, probable transcript aliases fragment a product, and one
company business pursuit is invisible to company-scoped Goal readers.

These findings do not reduce to validator strictness. The captured proposals
already omit the missing facts/Goals and already choose the fragmented identities
and personal ownership. The background-Goal rule was present in the actual saved
requests. Successful publication did not establish semantic completeness.

## Scope and evidence

- Frozen bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/full-run-20260926-v135`.
- Database: `fyralis_alpen_full_20260926_v135`, tenant `tenant-alpen`.
- All 164 incoming original records in completed batches 1–9 were read, together
  with all 220 accepted State versions and 43 Goal versions. Batch 9 uses
  `batch-0009-attempt-02`; the first timeout is preserved.
- Those versions represent **194 distinct State entries and 42 distinct Goals**:
  194 State additions, 26 revisions; 42 Goal additions, one revision. The current
  State entries all have `formation_mode=observed`.
- All 164 identity-run outputs were inspected. They contain 129 proposals:
  62 matches, 53 creations, 12 unresolved and two ambiguous decisions. These are
  decisions, not a measured identity accuracy score. Imported registry Objects
  are not all model-created, and this was not an audit of every imported Object.
- Accepted operations cite 124 of the 164 incoming records, plus four additional
  Search sources. Forty incoming records have no accepted-operation citation.
  This is an accounting observation, not a recall percentage: many are small talk,
  acknowledgments, generic documentation instructions or duplicate context.
- Four additional supporting sources were read: the STR-4409 issue and closing
  comment, a GitHub-security discussion parent and the later cross-chain faucet
  proposal. Sources fetched before their own intake batch were also accounted
  for; batch 1 already uses distribution material incoming in batch 2, and batch 8
  already uses the DB-refactor document incoming in batch 9.
- Original bytes/readbacks are retained. The readable source projection removes
  formatting tags only. Hashes, normalized records, per-batch source/output views,
  findings and read-only reader probes live in the separate
  [audit folder](/Users/rachinkalakheti/fyralis-company-trial-alpen/semantic-audit-first9-20260927).
- Source assertions are evaluated against what their sources say. This audit does
  not independently verify external market, security or deployment claims.

## Findings

### 1. Important reported ecosystem facts never became State

**Confirmed omission; high confidence.** In batch 2, David's July 21 Turnkey
discussion reports Morpho as native on day one, native Circle USDC, Agora AUSD and
Fluid among Alpen's ecosystem arrangements. None of the 220 State versions records
that specific partner/asset status. Agora and AUSD are absent entirely. The Fluid
mention in an external article describes governance risk, not Alpen's ecosystem.
The later Circle/USDC entry describes negotiation leverage, not native support.

Source: `ev_3e0c8d36a4b0f3451c92d08d899db141`.
Related but insufficient State: `olste_d10d680b01cca08d47264e044ddce943`.

The appropriate retained meaning would be an attributed, dated report with its
unannounced/tentative scope intact, not an assertion of independently verified
live integrations. General distribution strategy is captured well; it does not
substitute for these concrete ecosystem dependencies.

### 2. Two material proposed pursuits exist in State but not Goals

**Confirmed representation gaps; strong semantic case under the supplied Goal
definition. Neither should be promoted to a declared company commitment.**

| Pursuit | What was saved | What is missing |
|---|---|---|
| Engineering knowledge-sharing sessions so the team understands the system | The retrospective's explicit proposed improvement, State `olste_13f0e5edda4ab5bb2f4ef9f39a75fc19` | An inferred pursuit of the lasting knowledge-sharing capability; no equivalent among all 42 Goals |
| A liquidity backstop for the proposed CLO receipt instrument | David's below-par purchase/redemption mechanism and Ellis's intended internal DeFi referral, State `olste_6577bd461829aa02b155713ac0d82319` and `olste_3e82d649699426a5bf7e17a08551225a` | A tentative pursuit of that secondary-market backstop |

Sources: `ev_5dfeb252b37933c5a6a3b4dbe1cb264a` and
`ev_f5f3871b56cc1b94ec1c01faa9127b8f`.

The existing CLO-development Goal `goal:a601240ada149c2647394bb770813bde`
concerns creating the instrument. The existing liquidation-backstop Goal
`goal:ed556a87ea0682a52a0a52983abee0c6` concerns disposing of underlying BTC
collateral when DEX liquidity is inadequate. Neither contains the distinct pursuit
of supporting liquidity in the CLO instrument itself.

The captured batch-2 proposal contains only the mainnet Goal. The captured
batch-9 proposal contains the liquidation backstop, CLO development and borsh
feature-gate Goals. The missing pursuits were not proposed and subsequently
removed by a validator. Their exact internal omission reason is unknown; selective
classification/coverage is the hypothesis, not an observed model explanation.

Many other suggestions do not warrant automatic Goals. A one-off machine/test
request, rhetorical recommendation or unknown subject should not become an
invented commitment merely to increase the count.

### 3. Product continuity is fragmented across transcript spellings

**Fragmentation is observed; sameness is a strong hypothesis requiring authoritative
confirmation before a merge.**

The June 23 meeting produced separate project Objects:

- `Kochi` (`obj_2fdb01ed6bcaea4ed5782d04dd244b43`), with a Pimlico paymaster dependency.
- `oshi` (`obj_6568cfdbf7068fd7d605b52d15d4cbcf`), the direct-to-consumer app formerly
  called Alpenlabs Finance, with staffing and fiat-ramp information.
- Andrew's `Koshi`/`Alpin Finance` announcement update is left ambiguous between
  those two and stored on Alpen Labs, rather than on either product.

The repeated meeting context, finance-app role, Andrew/William involvement and
Rain onboarding make a transcript-variant explanation plausible. But the source
also transcribes differing former names, so blindly merging is not justified.

Crucially, the model itself created both Objects and explicitly chose ambiguity
later; these are not host-invented interpretations of incidental words. None of the
three registry names `koshi`, `Kochi`, `oshi` has a registered alias in this database.
The imported lowercase `koshi` Object has kind `other`; its presence alone does not
prove another duplicate product.

The practical loss is visible: a natural Koshi announcement-readiness State query
finds the company's announcement card and, at default reader limits, oshi staffing,
but still fails to retrieve Kochi's paymaster dependency.

Separate from this, Alpen Labs **organization** and Alpen **system** are legitimate
different Objects. They should not be merged merely because their names overlap.

### 4. Company business intent can become person-only intent

**Confirmed discovery limitation; ownership interpretation requires care.**

David's effort to relieve *the company's* bridge-liquidity constraints using
possible investor swap lines is saved as:

- State on David: `olste_7910e1cb5d87097f41d545c35b12de9c`.
- Goal on David: `goal:cb6388b3481dcf9d3c180dc66b293f3f`.
- Goal grounding contains only David, with no Alpen Labs grounding.

Source: `ev_8ad97b2f6aa795ab362e5f23e3a06285`.

The real frozen Goal reader returns 30 company-owned Goals. A separate linked-Object
query for Alpen Labs also returns those same 30, complete, and misses this pursuit.
Global textual State search can find it; it is not erased from all retrieval paths.

The writer retained the 100-BTC example as illustrative, not committed liquidity,
which is correct. The weakness is treating the reporting/working person as the sole
pursuing entity and losing company-level relevance. A company Goal with David
attributed in its reason is a reasonable representation for this company outcome.

Shared-cache purpose, BTC-peg monitoring, release workflow and faucet Goals also
have personal owners. Those are review watchpoints, not seven automatically wrong
personal Goals. Jessica's explicit FAQ undertaking is a clearer personal commitment.
The contract needs to distinguish speaker, responsible contributor and pursuing
organization consistently; a cheap validator cannot infer that meaning reliably.

### 5. Unresolved labels can outlive later identity discovery

**Observed continuity watchpoint.** Batch 4 stores ASM's interface to the bridge
with ASM unresolved; batch 7 establishes an ASM system Object. The earlier bridge
entry `olste_eee28b114ea2658e2799087a7255f16a` still carries the unresolved wording.
Likewise, the Bridge UI description leaves `Alpin` unresolved, while a later
Cumberland occurrence of `Alpin` is confidently matched to the organization using
context. Organization and rollup meanings differ, but the model's general tendency
to treat obvious transcript variation as permanent uncertainty warrants review.

Some unresolved labels are appropriate: the intentionally anonymous custody partner,
an unspecified bridge implementation/version, or a short person's name with no
reliable identifier. Resolution should use context and source identity, not guess
from spelling alone. Existing facts need a path to acquire that resolution later.

### 6. Retrieval is useful, but sensitive to budgets and naming

Eight natural questions were executed through the frozen v135 State and original
Evidence readers with enforced read-only connections. No answer-generation call was
made. Goal-owner and Goal-linked reads used the same frozen readers.

| Probe | Result |
|---|---|
| Reth restart transaction loss | Mechanism, affected versions, forwarding exemption and test-coverage gap recoverable |
| Pikachu status and restart risk | Latest zero-scale State and pending GitOps work recovered |
| Engineering knowledge sharing | Correct State recovered; missing Goal remains missing |
| Bridge liquidity | David's swap-line State recovered globally; company Goal view misses it |
| Koshi readiness | Announcement recovered; fragmented paymaster dependency still missing |
| Cumberland liquidations | Full default State reader recovers settlement/regulatory and liquidity-float constraints; smaller bounded context omits them |
| STR-4220 | Full default State reader recovers architecture and prerequisites; smaller context keeps prerequisites but omits the architecture card; topical original-Evidence search favors other Jira work |
| Native USDC/Agora/Fluid ecosystem | No corresponding structured State can be recovered because it was never written |

The diagnostic smaller State budget was 20 Objects, 32 entries and 20,000 characters;
it is not the normal question reader's default. Repeating with the unchanged API
defaults of 128 Objects, 256 entries and 100,000 characters recovered the important
Cumberland/DB cards. Those default searches returned **45–134 State entries** per
question, without truncation. Thus the observed issue is noisy selection and budget
sensitivity, not categorical loss of all saved facts. The code serves one dimension
per Object before supplementary dimensions; broad lexical matches can crowd out
another important dimension under a smaller budget.

Original-Evidence search can reach all 26,351 imported records, including records
outside the nine completed batches. Such hits may rescue an answer, but they are not
proof that the assimilation retained the information. This audit does not claim a
live answer-quality pass, vector-search proof or retrieval recall score.

## What worked, batch by batch

Counts below are version rows, not distinct facts/Goals or semantic grades.

| Batch | Records | State | Goals | Semantic assessment |
|---|---:|---:|---:|---|
| 1 | 19 | 30 | 5 | Turnkey's conditional Earn/cookbook path, distribution pursuit, framework refactor and scoped scale-down captured. Shared-cache ownership is a watchpoint. |
| 2 | 22 | 23 | 1 | Mainnet intent, retrospective milestone failure and EVM constraints preserved. Specific ecosystem facts and knowledge-sharing Goal missed. |
| 3 | 21 | 32 | 9 | Earn revised on the same Goal; Ledger/Unchained/Lightspark pursuits captured. Later Pikachu closure fetched and retained. Kochi continuity becomes a risk. |
| 4 | 22 | 28 | 8 | Distinct Admin/Bridge UI outcomes, conditional Safe Harbor, security automation and OL work retained. oshi created separately; some names remain unnecessarily unresolved. |
| 5 | 19 | 28 | 5 | FAQ/HR migration and precise rolling-UTXO defect captured. Scoped ingress removal retained without inventing broader cleanup. Announcement stays detached from the ambiguous product. |
| 6 | 13 | 22 | 7 | Strong reth mechanism, Grafana dependency/risk and telemetry rationale. Ledger still unsigned; 50/50 split distinguished from the Coinbase 2% comparison. Company liquidity intent owned only by David. |
| 7 | 16 | 20 | 4 | ASM upgrade/migration constraints, insurance cost chain, incident training and deployment participation captured. Faucet Search useful; personal ownership watchpoints remain. |
| 8 | 18 | 23 | 1 | Cumberland terms, regulatory limits and liquidity float preserved; insurance critique and DB-upgrade prerequisites incorporated. STR-1449 means tracking, not completion. |
| 9 | 14 | 14 | 3 | Offchain collateral liquidation and CLO-development pursuits captured. Distinct CLO backstop omitted from Goals; prior LOIs/DB document already covered, so no duplicate required. |
| **Total** | **164** | **220** | **43** | Useful source fidelity; incomplete connected representation |

Other strong examples: proposed hard-crash/testnet plans are not reported as passing
tests; repo PRs expected to close a ticket are not reported merged; a retained DNS
entry is not described as deleted; custody/article economic forecasts are attributed
instead of asserted as verified outcomes. Chronology remains explicit, including
November incidents, a January retrospective, June commercial discussion and later
September documentation/remediation.

## Company understanding: what the facts can support

The combined facts support a useful causal picture: distribution-led BTC lending
requires dependable liquidation capacity; Cumberland's proposed OTC path has legal,
credit and settlement constraints; slow bridge settlement can conflict with those
constraints; a fast path requires extra liquidity float, motivating swap-line work.
Operator fronting costs and the insurance proposal are a separate related capital
constraint. The company is pursuing credit distribution while managing these
liquidity and bridge constraints.

That paragraph is this audit's synthesis. The run stores many of its ingredients,
including mechanisms explicitly explained by sources, but has not demonstrated
autonomous discovery of this combined picture. The database has zero Learning
batches, passes or conversations; all current State entries are observed. This
does not mean assimilation should have run Learning, only that deeper autonomous
understanding remains untested here.

## Suggested next correction targets

1. A bounded source-first semantic gate covering these exact omissions and
   ownership/identity cases, using inferred/tentative standing where appropriate.
2. Product identity reconciliation from authoritative context, followed by checking
   whether earlier unresolved facts and dependencies become discoverable together.
3. Consistent organization-versus-contributor Goal representation and company-view
   discovery of company business outcomes.
4. Answer usefulness under realistic context limits, with State recovery distinguished
   from raw full-corpus retrieval and with ordinary questions rather than supplied
   causal answers.

These are recommendations, not implemented changes or permission to resume. The
current audit does not justify another full continuation on semantic quality alone.
The prior local v136 repair fix addresses transport/repair workflow; it has not been
applied to, or semantically qualified by, these nine frozen outputs.

## Lifecycle and records

Added: this report and a separate audit artifact folder with read-only scripts,
records, hashes, findings and reader receipts. Modified: current position, dated
journey entry and the existing open quality-gate record. No runtime/contracts,
schemas, migrations, configuration, model settings or tests changed. No components
were superseded, retired or deleted; all failed/historical bundles remain intact.
No new compatibility path or cleanup deferral was introduced. Decisions and
learnings need no new architectural decision or duplicate lesson for this audit.
