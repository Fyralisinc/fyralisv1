# Why ecosystem facts and two pursuits were omitted

2026-09-27. Read-only investigation of captured sources, model requests, tool
results, original proposals and accepted readbacks. No runtime/prompt/database
changes, no model calls, no resumed worker. Full Alpen remains paused.

## What the trace establishes

### Ecosystem facts were compressed away at their first exposure

The original paid batch-one call belongs to frozen v133; its unchanged terminal was
later recovered into the v134/v135 prefix. Its Search result delivered the 3,982
character July 21 transcript containing David's unannounced ecosystem report:
Morpho native on day one, Circle USDC, Agora AUSD and Fluid. The model then used
`read_evidence` to retrieve a 465-character passage containing that very paragraph.
This rules out failure to retrieve that paragraph as the explanation.

The submitted new State question was instead “What distribution ecosystem was
Alpen Labs pursuing for Bitcoin-backed credit?” Its answer retained a focused
ecosystem, larger distribution partners, fixed-maturity credit and attributed
market demand. It did not retain the partner/asset-specific claims. This is directly
observable compression of distinct source meaning, not an observed explanation
of the model's internal reason for choosing that abstraction.

In batch two the source arrived as trigger Evidence. The existing broad summary
was in the initial model packet, including a basis preview containing the partner
paragraph. The model returned that State as unaffected and added no specific
ecosystem answer. The omission therefore began in batch one and persisted when the
same source was encountered again. Topic-level deduplication, mistaking a broad
summary for coverage of its details, is the strongest causal hypothesis.

The correct retained claim would be a dated, attributed report of unannounced
arrangements with the source's ambiguity intact. It need not assert that every
integration was independently verified or already operational. A company-owned
answer can preserve the report without inventing separate identities for every
partner. The prompt explicitly allows that representation.

### Knowledge-sharing intent was understood but retained only as State

The entire retrospective proposal appears in batch two's saved initial request.
It specifies sessions and the intended lasting outcome: engineering-wide system
understanding. The original proposal creates a State answer preserving both. Its
consequence even calls this the “proposed system-understanding outcome.”

Only a mainnet-readiness Goal appears in that batch's original Goal updates. No
knowledge-sharing Goal was proposed and then rejected. The goal-update schema
permits sixteen operations; a one-operation result is not a host array-limit hit.

The saved instructions explicitly allow company background Goals without a named
assignee, deadline, repeated activity or active project. They require supported
pursuits to be compared with the Goal catalog independently of State, and allow
inferred standing for tentative intent. Lack of adoption therefore needs uncertainty
in the proposed Goal, not an automatic assertion that no pursuit exists.

Possible classification weaknesses are treating sessions as routine activity,
treating an unadopted suggestion as an unowned idea, or treating State retention
as sufficient coverage. The trace does not identify which internal classification
was used. “The model failed to read the intention” is too strong: it wrote the
intended outcome accurately in State.

### CLO secondary-market liquidity was distinct but absent from Goals

Batch nine's saved initial request contains David's proposed secondary-market
backstop and Ellis's intended internal DeFi referral. The proposal creates two
accurate State answers: the below-par purchase/redemption mechanism, and
Cumberland's exploratory response. It explicitly distinguishes the instrument
being traded from the underlying collateral.

The three submitted Goals cover collateral liquidation capacity, development of
the onchain CLO concept, and a borsh feature gate. Developing the instrument is
supported by the same source as the missing instrument-liquidity pursuit. Thus
that source was delivered, usable as Goal support, and capable of producing a
company-owned inferred Goal. The schema permits sixteen, not merely three.

Neither the collateral-disposal outcome nor instrument-development outcome covers
having secondary-market liquidity for the instrument itself. These can succeed or
fail independently. The missing Goal should remain exploratory, with Cumberland
participation uncommitted; it must not assert secured liquidity.

The strongest hypotheses are deduplication against nearby “backstop”/CLO Goals or
classification of the conditional mechanism as State-only. The saved State shows
semantic differentiation, but the Goal result does not retain every differentiated
outcome. No model explanation proves which hypothesis caused the omission.

## Why the workflow did not catch them

Mechanical staging validates the submitted proposal. It cannot reject a missing
Goal that was never submitted, and adding semantic truth/coverage checks there
would contradict the intentionally cheap mechanical validator boundary.

The source-level audit is also coarser than meaning-level coverage. A source can
support several independent facts and intended outcomes; one accepted citation
does not account for all of them. The retrospective supports State without a Goal;
the CLO source supports State and a development Goal while omitting its separate
liquidity outcome. Successful routes and replay prove delivery/publication integrity.

There was also a review-gate weakness. Batch two's preserved `source-review.json`
already identified incomplete USDC/Agora/Fluid representation and knowledge-sharing
being State-only. It nevertheless passed “for sequential continuation; not
exhaustive semantic completeness,” leaving these as watchpoints. The broad
distribution overlap was treated as sufficient for that bounded gate. Those known
gaps were not closed before continuation. Batch nine's bounded review recognized
CLO development and collateral liquidation but did not flag instrument liquidity
as another pursuit; the later full nine-batch audit did.

## Prompt assessment and proof limits

The prompt contains the positive requirements needed for these cases: preserve
distinct material meaning, compare complete answers rather than topic labels,
retain independently supported meaning despite missing identity, and consider
Goals independently of State. There is no explicit prohibition on these outcomes.

However, “smallest accurate change,” “compact current understanding,” and exclusion
of routine activity/unowned possibilities sit alongside those positive requirements.
A model may overapply compression or conservative classification. That is a
plausible prioritization problem, not proof of a formal instruction contradiction.
The saved prompts are large: 179,681 characters in batch two and 287,253 in batch
nine. Size could contribute, but no controlled comparison establishes it as causal.
The direct short passage read in batch one also cautions against blaming size alone.

The confirmed common failure is incomplete semantic selection before validation,
followed by a quality gate that does not demonstrate all material meanings were
retained. Retrieval changes cannot reconstruct omitted structured State or Goals.
The exact internal reasons and a demonstrated remedy remain unproven. A future
uncued test should separate fact retention, distinct-pursuit detection and review
coverage, while preserving source qualifiers and the cheap validator boundary.
Mandatory per-source no-Goal justifications are not required to measure that gate.

## Evidence and lifecycle

### Follow-up: causal attribution versus the proven success condition

The user correctly challenged the earlier explanations as hypotheses. A trace of
where meaning disappears does not identify the instruction or contextual factor
that caused the model to omit it. No controlled intervention has demonstrated
compression pressure, topic deduplication, activity classification or Goal
conflation as the specific generation cause. Do not restate those with stronger
causal certainty merely because they sound plausible.

The executable success condition does expose a concrete system weakness:

- The actual request asks for the smallest accurate change against existing
  compact understanding. The direct response is a list of State/Goal operations;
  it is not a complete inventory of source meanings. Correct positive guidance
  exists, but candidate discovery and coverage remain model judgments.
- The captured Goal array allows zero through sixteen updates. This is necessary
  for sources without pursuits; it cannot distinguish a correct empty list from
  an omitted material pursuit. The solution cannot be a minimum Goal count.
- `source_trial.py` collects distinct Evidence IDs cited by any State effect or
  Goal operation and reports only the uncited remainder. It has no accounting of
  the independently material facts/outcomes within each cited record.
- That same receipt's `semantic_successful_batches` metric counts a completed
  disposition with no Goal rejection. It performs no semantic completeness test.
  The name must not be interpreted as proof of source/pursuit coverage.

Consequently an accurate subset of claims can pass mechanically, be reported as a
successful batch and leave the missing distinctions absent from structured memory.
This is the proven reason the system accepts and retains silent incompleteness;
it does not establish why the model selected that subset in the first place.
Keep those two causal questions separate. Model causation requires a matched,
uncued experiment varying one factor while holding source, prior State/Goals,
schema, model/reasoning and tool availability constant. No such new model run was
performed here. The intentionally mechanical validator should not become a
semantic completeness oracle.

`artifacts/alpen-material-omissions-20260927/trace.json` preserves hashes, delivered
passage locations, original State/Goal proposals, actual Goal guidance, array bounds
and review/execution receipts. Original v133/v135 files remain unchanged.

This investigation adds a report and derived trace only; current/journey record the
new first-exposure and review-gate findings. No architectural decision, runtime
replacement, cleanup, migration, test or new deferral is introduced. Existing
semantic/live-answer/full-run gates remain open under the user's stop.
