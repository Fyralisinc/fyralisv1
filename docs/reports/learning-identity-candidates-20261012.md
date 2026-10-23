# Identity candidates beyond exact name words

2026-10-12. User-authorized focus: improve candidate selection, with no new model allowance.
[Frozen core gate and lifecycle](../plans/learning-identity-candidates-20261012.md).

## Result

The active reviewer is v3. The matched read-only company check improves named pair presence
from **2/5 to 5/5**, retaining both previously offered controls and surfacing Kochi/oshi,
organization/platform and related engineering pages. These are five named probe windows,
not a duplicate-recall denominator or proof that any newly offered pair is the same entity.
The earlier Kochi/oshi semantic uncertainty failure remains open.

Eight Objects remain the ceiling. With two representatives, six neighbor slots now use the
already allowed capacity; with four representatives, four remain. Every offered pair still
receives a provisional decision under the existing 28-pair/16-tool limits. No canonical write,
research-cadence change, new worker, persistent review store, embedding or scheduled activation.

## What changed and why

The old neighbor query admitted exact/shared name words and selected most non-exact ties by
Object ID. Generic name fragments displaced closer candidates, spelling variants without a
shared word never entered the query, and two-representative passes left two allowed slots empty.

`objects/identity_review.py` now reads authorized canonical labels and aliases, ranks exact labels,
abbreviations, spelling variants and distinctive shared terms, and shares remaining slots across
representatives. A familiar shorter label can nominate a two-token expanded label; long document
titles retain their distinctive phrase matches. Kind is a preference, not a prohibition: the
Kochi probe exposes both `koshi` Objects despite their different classifications, plus `oshi`.
All are fallible identity candidates. No alias or equality is inferred or stored.

When fewer than two plausible label candidates exist, the reader forms a bounded context query
from each representative's two authorized source records. It omits source titles, participant
lists and speaker prefixes, filters ordinary stop words, and favors known distinctive entity
terms from the authorized label catalog. Existing Evidence GIN search requires two of four query
terms. Up to 64 authorized source hits map through existing definition/reference support,
current binding postings, native author/document and exact primary-metadata associations; up to
32 mapped Objects are ranked after Object/reference visibility and merge exclusion. Matched
authorized sources receive priority within the unchanged two-source packet, so the model can
inspect the material behind the nomination through its existing source expansion tool.

Name candidates precede contextual fallbacks. Context does not replace established spelling
candidates. This is lexical Evidence context; State/vector acquisition and model-driven searches
are not added. Related vendors and shared subject matter can still be nominees, so semantic
judgment and uncertainty remain necessary.

## Requirement → affected paths → executed proof

| Requirement | Existing paths | Proof and remaining limit |
| --- | --- | --- |
| Offer differently named candidates without generic-name crowding | Registration/names/aliases → existing Object authority → review reader ranking/rotation | No-shared-word spelling/abbreviation, distinctive phrase amid distractors, and unrelated-name/context fixtures offer the target beyond the rotating representatives. Same-name candidates are retained; changed/rotation/merge/bound controls pass. Named real company probes improve 2→5. General recall is not measured. |
| Nomination uses current authorized associations | Definition/reference support, current Evidence binding postings, native source refs/author locators/document sections/primary metadata → reader | Successful context-only nomination exercises all six association families, including a matched older binding source retained despite later unrelated sources. Hidden Evidence/reference, private alias, cross-tenant, native document entitlement and later revocation controls pass. |
| Newly offered context material can complete through active boundaries | Reader → Learning session → existing worker/composition/current command → actual two-tool MCP → provisional return | An actual SDK run through the worker receives actionable missing-pair feedback, explicitly corrects and acknowledges all newly offered pairs. Native source expansion/citation-limit correction, freshness, budgets and canonical snapshots remain exercised. Runner is injected: zero model calls, no native semantic-quality claim. |
| Keep preparation lightweight | Authorized label catalog, existing Evidence index, bounded scouting and packet hydration | Failed broad-OR attempt is preserved and profiled. Final five same-snapshot packets take 0.91–1.65 s each; a genuine context-scout diagnostic takes 1.98 s, including 0.90 s scouting. These are local slice timings, not production/load or whole-model latency. |

## Matched company proof

Both selectors read one exported repeatable-read snapshot of cont241: 3,252 Objects,
26,351 Evidence records, registry version 3,369, identical principal/cursors and no changed slots.
All preparation connections are read-only. Original activity is independent; live global-root
invariance is not asserted. Baseline/current order alternates by probe to limit simple warm-order
bias; one observation per case is not a latency distribution.

| Named pair | Old offered | v3 offered | Old seconds | v3 seconds |
| --- | --- | --- | --- | --- |
| Same source-confirmed native Jira account | Yes | Yes | 1.385 | 1.647 |
| Unconfirmed Kochi/oshi variants | No | Yes | 0.665 | 1.599 |
| Alpen Labs organization / Alpen platform | No | Yes | 0.674 | 0.974 |
| Different same-title standup meetings | Yes | Yes | 0.698 | 0.916 |
| Different related Notion engineering pages | No | Yes | 0.665 | 0.908 |

Total preparation is 4.087→6.044 s, approximately +48%. The candidate pays for a visible label
catalog and often two additional Objects. This is a bounded absolute cost with improved named
coverage, not a speedup. Up to 28 model decisions can replace 15 in a two-representative packet;
total native tokens/time and quality of that change are unmeasured. No model is invoked here.

Separate live-data diagnostic chooses Lightspark, whose label has fewer than two plausible
neighbors, and actually executes the context scout. It maps 32 authorized nominees in 0.896 s;
the whole packet takes 1.976 s. Related organizations such as Ledger/Agora/Circle appear alongside
ordinary rotating/name candidates. There is no duplicate ground truth or semantic credit for
these related-vendor nominations. A first Rain diagnostic executes no context search; preserve
its mislabeled intent and record that it is not evidence of contextual execution.

## Failed attempts and verification

Preserve initial SQL failures: moving preferred-source ordering into a DISTINCT query requires
the ordering expression in its projection; joining document sections/revisions needs explicit
qualified keys because hit metadata also has `source_instance_id`. Corrected gates cover every
association branch instead of only the observed definition fixture.

First company candidate attempt gets 3/5 but takes 24–39 s per packet, totaling 137.926 s
against 4.341 s baseline. Query profiling isolates broad context searches at 15.244 and 22.660 s.
The index-selective conjunction and conditional scouting replace this active path. Intermediate
attempts preserve source hashes/populations and document the cost/crowding tradeoffs; no model
rubric, budget or historical receipt is retuned.

Fixture failures are preserved: strict Principal JSON decoding; immutable source revision
capability; private definition support hiding the whole Object rather than merely its contextual
association; and a guessed SDK prompt marker/ID field absent from the actual packet. Correct
the fixtures through their real contracts, using a private current binding for independently
public Object access and the actual rendered packet. No authority rule is weakened.

Final verification: **58 reviewer/MCP cases pass**, including the 14 new selection cases;
Mypy passes both modified runtime modules; Ruff passes four owned Python files; public contracts
pass after updating only `IdentityReviewPopulation`'s coverage default. Existing broader
architecture/old Learning provider failures from earlier reports are outside this change and
are not requalified. Repository dataless Ruff/cache imports interrupted local checks; use the
same cached Ruff 0.16.2/44-package environment and external Python cache, with no dependency
upgrade. Preserve interrupted logs; subsequent complete proof uses the final bytes.

## Lifecycle and records

Added: ranked/scouting helpers in the existing reader, qualification harness, regression cases,
private comparison bundles, small repository proofs and plan/report. Modified: reader selection/
support preference, active version v3, coverage default and its one public-snapshot entry.
Superseded/removed now: active v2 OR-token/Object-ID neighbor selection and the unsuccessful broad
OR context implementation. Historical v2 source is retained solely as the explicit comparison
baseline, alongside all v2 semantic failures and ledgers; there is no dual product selector,
feature flag or compatibility writer.

Schemas/migrations/configuration/dependencies: no change. Other identity lookup/creation, source
ingestion, ordinary Search, State/Goal/relationship/retrieval authority, Learning research and
canonical merge paths remain unchanged. Recovery remains read-only re-execution from a caller
cursor; no product durable review/reconsideration claim. No company database copy or template
continuation is created, and the old two-call ledger remains closed and unchanged.

Update current/journey, material selection decision, reusable selective-search lesson and the
existing stage TODO. Candidate selection's named core gate is complete. Targeted evidence seeking,
uncertainty calibration and a fresh separately authorized live semantic gate remain open before
durable recurrence/consolidation. The selection success does not promote the earlier failed
Kochi/oshi same judgment.

## Artifacts

Repository proof: `artifacts/learning-identity-candidates-20261012/` contains the preserved v2
selector/public snapshot, summaries, source hashes, profile and complete/interrupted test logs.

Private matched comparison:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/identity-candidates-20261012-05/`:
`source-freeze.json`, five `probe-N.json` packets, `summary.json`, and actual
`context-diagnostic-v2.json`. Preserve `...-01` through `...-04` and the earlier live screen's
source freezes, failures and closed ledger. No broad recall/semantic/production claim follows.
