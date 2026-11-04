# Scoped-claim implementation and live development gate

Local date: 2026-09-07; receipt timestamps use UTC 2026-09-08.
Branch: `codex/assimilation-persisted-scope`; implementation base `78f99a0a`.

## Outcome

The evaluation-only scoped-claim compiler is implemented, but neither it nor the matched
normalization-only procedure qualifies for production. The proposed representation does not
reliably preserve temporal meaning. G2 has decisive failures under the frozen criteria; G3–G5
remain unexecuted. This is an unsuccessful candidate experiment, not a completed coherence fix.

Completed 24 physical calls: four original packets × two policies × three configurations.
The separately authorized development ledger permits 96; 24 were consumed, with no automatic
repairs or repeated model calls. Model: gpt-5.6-sol, medium reasoning, 300-second call timeout.
These are saved-context proposals, not ingestion, Search execution, State writes or embedding
qualification. No database was changed. The broader 80-signal comparison and checkpoint6
continuation were deliberately not started after the candidate failed its prerequisite gate.

## Implementation and evidence

- `scripts/scoped_claim_prototype.py`: literal assertion/attribution/applicability assembly into
  existing State operations; issued-owner and Evidence checks; same-entry inheritance; existing
  write-scope checks; ordinary SUPPORT/CLOSE retained; no production wiring.
- `scripts/run_scoped_claim_packets.py`: frozen baseline/normalization/scoped requests under old
  policy/current contract and revised policy, with physical call accounting and raw response capture.
- `scripts/recover_scoped_claim_packets.py`: provider-free recovery from saved responses into a
  separate directory. Original errors and receipts remain unchanged.
- `benchmarks/scoped_claims_v1`: four original packets, provenance hashes and frozen expectations.
- 13 compiler tests plus four preceding adapter tests pass; Ruff passes for the new code.

Receipts under `artifacts/evaluation/scoped-claims-v1/`:

- `development-20260908T021816Z/`: all physical prompts, schemas, responses and original result files.
  Its 156-file manifest was verified after recovery.
- `recovery-final-v1/`: 20 parseable proposals, three compiler rejections, one Search request.
- `adjudication-v1/audit.json`: exact classifications and required-disposition coverage.
- `adjudication-v1/codec-diagnostic.json`: independently reproduced existing provider codec gap.

Recovery does not constitute admission. All 20 parseable proposals cover the request's required
disposition handles, but this does not prove full authority, identity, support or database acceptance.

## Decisive semantic observations

| Packet / policy | Existing baseline | Normalization, existing wire | Normalization, scoped wire |
|---|---|---|---|
| 08 old: original outcome formation | Six durations and ownership preserved; incidental absence omitted | Same targeted result | Rejected for empty basis on changed literal text; semantic success not certified |
| 08 revised | Six durations and ownership preserved; incidental absence omitted | Same targeted result | Recreates ambiguous absence for all six outcomes |
| 18 old: first February cohort | Keeps two ambiguous January entries | Revises both, retains January measurements and explicit AAAAAA control | Repairs the two targeted ambiguity clauses in the proposed text |
| 18 revised | Keeps both ambiguous January entries | Keeps both; explanations supply scope absent from saved statements | Requests Search; no finalized semantic result |
| 24 old: second February cohort | Explicitly qualifies the three January absence clauses | Keeps all three ambiguous clauses | Raw text removes the three clauses, but compiler rejects its part structure |
| 24 revised | Keeps all three ambiguous clauses | Keeps all three ambiguous clauses | Raw text retains all three; compiler also rejects part structure |

This table describes targeted observations, not a pooled pass rate or proof that every other fact
is correct. Formation01 responses were retained and parse successfully; that alone is not an
independently qualified lifecycle. Later packets use frozen inherited State, not the generated
output from the preceding packet. Ordinary evolution, delayed arrival and correction workflows
have therefore not been qualified by this screen.

The strongest counterexample is physical012 (revised/scoped formation08). It emits:

> an issue-tracker description reports that approval was granted after 4 days for the January 1
> review episode, and that no later episode had been measured.

The model puts `for the January 1 review episode, and that no later episode had been measured.`
inside an `applicability` part. Labeling that string does not distinguish event scope from source
knowledge. The compiler faithfully assembles the same ambiguity it was meant to prevent.

Physical017 (revised/normalization recovery18) keeps the predecessor and explains that its
absence is past-tense and source-scoped. Physical023 repeats this behavior for three different
project entries. The necessary interpretation remains in the reason rather than the durable text.
Physical024's raw scoped proposal also retains the absence clauses. Thus the failure is recurrent
and does not depend on the compiler rejecting that response.

The measurements and later February outcomes generally remain distinguishable. These observations
do not establish that Fyralis believes February never happened. They establish unresolved durable
scope under the frozen contract, with inconsistent recovery. Do not relabel ambiguity as an
observed false current belief.

## Harness errors and representation costs

The original run's result files incorrectly label all calls as protocol/transport failures because
the status recorder accessed `.value` on a string tool name after successful parsing. This is a
harness error, not a model failure. The prototype also initially rejected newly issued direct
owners without prior State. Both were repaired and saved bytes reprocessed without model calls.
The original in-flight process used its frozen implementation; recovery records the changed compiler.

Three rejections remain under the corrected compiler:

- Physical009 changes a retained clause's semicolon to a period and supplies no Evidence for that
  component. The literal same-entry inheritance rule rejects it. This is a brittle protocol seam,
  not evidence that the underlying ownership fact is false.
- Physical021 and024 put substantive assertions inside attribution-only parts. The compiler
  requires an assertion part per claim, whereas the strict JSON schema permits attribution-only
  arrays and the physical wire guidance did not explicitly state that requirement. This is a
  prototype schema/instruction/compiler mismatch as well as evidence of loose label semantics.
  Do not count these rejections as proof of poor factual answers or weaken production admission.

The post-run prototype also removes an accidental 16-item RESOLVE ceiling inherited from REVISE:
RESOLVE includes uncapped KEEP dispositions. A regression checks this capacity. Frozen prompts and
schemas remain unchanged; no live qualification is claimed for this mechanical adjustment.

The shared provider has a separate existing gap: StateEntryKeep supports reconsidered Evidence,
but codex_cli's KEEP schema omits it and its parser drops a supplied value. The provider-free
diagnostic confirms nonempty submitted handles become an empty typed tuple. This does not cause
the ambiguity observed here, but would block reliable repair receipt preservation if the new wire
were promoted. Production remains unchanged at this failed selection gate; the gap is recorded for
the required provider-contract integration gate rather than concealed by prototype success claims.

## Decision and remaining work

No candidate is promoted. Both require successful behavior under both supported policies, and the
simpler candidate fails on the later cohort even under the old policy. The structured candidate
adds protocol failure modes without reliable semantic benefit. This supports rejecting this
particular implementation; it does not prove all claim-based representations impossible.

One Search request remains explicitly ungraded. It was not continued after independent decisive
failures made the candidate ineligible. It is not counted as a failed final answer or a completed
workflow. Repeats, evolution, transfer and checkpoint continuation remain outstanding, not waived.

Any next candidate must resolve claim identity and source-knowledge applicability before retaining
an answer, and demonstrate that distinction in final text. Merely requiring more labels or a longer
reproduction of the old answer is insufficient based on these receipts. Do not restart the full
story or add persistence machinery around this unqualified representation.

## Replacement and cleanup accounting

Added: evaluation prototype, frozen packet fixtures, runners, recovery tooling, tests and reports.
Modified: plan authorization and journey/decision/TODO/learning records.
Superseded: original run status classification, by a separate recovery artifact; never rewritten.
Retired/deleted: no production path and no historical evidence.
Preserved: production prompts/protocol, State schema, migrations, journal, admission, identity,
object registry, embeddings, both source databases and prior failed receipts.
Configuration: evaluation-only model/call ledger; no production flag or compatibility switch.
Deferred: all production integration, ordinary-evolution/Search qualification, transfer and
checkpoint continuation behind a successful semantic candidate. Branch owns retained experimental
code; selection closeout must retire unused adapters before any production integration.
