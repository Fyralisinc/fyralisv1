# Fyralis world-model benchmark v1

## Contract

Given an ordered sequence of Evidence, can Fyralis maintain the correct compact current belief
state of a company, recover relevant history without reviving it as current truth, project only
active justified relationships, answer questions with the right current/history/Evidence mix and
learn only justified structure from comparable trajectories?

The benchmark is a semantic specification. It does not define prompt text, model provider, storage
schema, Proposition topology, retrieval implementation or deployment configuration.

## World boundary

Northstar Systems contains 32 named Objects: one Company, four Projects, two Products, three
Customers, two Contracts, four Teams, seven People, two Vendors, two Requirements, two Workflows,
two Metrics and one historical Incident. The Objects interact through delivery commitments,
engineering estimates, compliance activation, ownership, infrastructure constraints, customer
dependencies and workflow handoffs.

The stream contains exactly 100 Evidence events in 20 batches of five. Event order is arrival
order. `event_time` describes when the source says the event occurred; `arrival_time` describes
when Fyralis receives it. Late Evidence is evaluated by event meaning and currentness, never by
arrival order alone.

## State rule

A State dimension answers exactly one frozen question from `dimensions.yaml`. Two meanings occupy
different dimensions when either can change without changing the other. This is why the benchmark
separates:

- customer delivery commitment from Engineering feasibility;
- measured operating condition from an attributed leadership or team perspective;
- project execution stage from an active blocking dependency;
- an enacted dormant requirement from its currently activated fulfillment;
- active remediation from the condition it is intended to repair.

Every active belief has a structured `value`, a human-readable fused `belief`, exact basis Evidence,
relevant but non-authoritative `history_evidence_ids`, an uncertainty class and an access scope.
`value` is the mechanical semantic comparison surface. `belief` is the frozen human adjudication
and may be reviewed semantically; it is deliberately not scored by phrase matching.

## Operation rule

- `ADD` creates a previously absent active dimension.
- `REVISE` replaces the current value, qualification, uncertainty or justified fused basis of an
  active dimension. It must not create a parallel report-per-source dimension.
- `CLOSE` removes a dimension that is no longer current. Its prior meaning, basis and closing
  Evidence remain recoverable in history; State does not narrate the ended event as a current fact.
- `NO_CHANGE` is represented by an empty `expected_effects` list and `state_write_expected=false`.
  It is required for routine refreshes, rumors, stale replicas, out-of-scope conditions, source
  descriptions and late superseded records.

Each transition lists the immediately superseded transition. This makes correction and lifecycle
history explicit without retaining old values in current State.

## Frozen fusion decisions

1. Jira's “in Security review” and Vanta's “blocked pending approval” are compatible. The fused
   Orion status is blocked in Security review, not two source-report States.
2. Datadog and Nimbus measurements outrank an unsupported “ready” or “temporary” opinion for the
   objective operational dimension. The opinion may remain only as a separately attributed
   perspective.
3. A stale replica never reverses a newer identified source item or signed instrument.
4. The explicit USD 4.0M to USD 4.2M correction removes USD 4.0M from current State. The signed
   ledger then corroborates USD 4.2M.
5. Sales's Friday commitment, Platform's Monday feasible date and Sales's outlook are three
   independent dimensions. They express different questions and are not fused into “unresolved.”
6. CP-9 belongs to the CP-9 Requirement Object while dormant. Only an actually active Acme EMEA
   expansion creates active Acme-to-CP-9 and CP-9-to-Aster dependencies.
7. A satisfied dependency edge disappears from the active graph. Its trajectory remains
   recoverable through Evidence/history.
8. LT-7 becomes relevant context when the same Atlas failure signature recurs. LT-7 does not move
   back into current State and cannot serve as current factual basis.
9. Globex's withdrawn pilot commitment closes. Platform's independent January 18 feasibility
   assessment remains current.
10. Restricted Beacon incident meaning and its Vega relationship exist only in the
    `security_confidential` view. Company-wide State contains the authorized review/deployment
    condition and never the sensitive cause.
11. Documentation explaining source fields is a Source Descriptor candidate, not company State.
12. An ended activation returns an enacted Requirement to dormant State; completed fulfillment is
    historical, not an active negative replacement.

## Checkpoints and answerability

The five checkpoint files are full reconstructions, not deltas. They answer: “If Evidence stopped
here, what exactly should the current company model contain?” A correct system must match both
presence and absence: duplicate dimensions, superseded values, closed relationships and restricted
leaks all fail.

Each answerability question freezes the principal scope, required current dimensions, required
history, required active relationships, exact Evidence dependencies and an ideal answer. Structural
support is scored automatically. Open-ended wording is reviewed against the ideal answer and must
not be converted into a growing phrase whitelist.

## Learning boundary

Learning is qualified separately from normal State. Four comparable regulated launches use the
Legal-to-Platform handoff: three show a three-to-four-day delay and Nova is a zero-delay
counterexample. The gold learning is a qualified “usually” pattern owned by the Workflow Object
with the counterexample preserved. Relay used another workflow and must not support a cross-workflow
generalization.

## Proof boundary

Corpus validation and a contract-perfect self-score prove that the benchmark is internally
consistent and executable without a provider. They do not prove current Fyralis runtime quality,
live-model semantic quality, retrieval recall, deployment, production access enforcement, scale or
production operation. Those are separate gates and must cite their own immutable receipts.
