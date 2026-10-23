# Direct State/Goal output candidate — 2026-09-23

The native shared assimilation response now asks for the decisions that can
change the company model: `response.objects` State changes, `response.goal_updates`
Goal changes, and a compact list of trigger Evidence with no change. The active
schema no longer requests `source_reviews`, comparison prose, Evidence-only
candidates or one `goal_assessments` explanation per source. Native, ordinary
and rebased provider paths use the direct schema and instructions; ordinary staging
no longer synthesizes review rows internally. The native prompt is versioned v123.

This removes two model-authored per-source review obligations. In the matched
22-record v119 trace, those had been 15 source-review rows plus 22 Goal-assessment
rows. A one-trigger synthetic schema check measured 10,265 legacy characters
versus 6,374 direct characters; source-review guidance fell from 4,774 to 1,436
characters. These are request-shape measurements, not live token, latency or
quality results.

The host still requires issued references, a current trigger Evidence basis for
State changes, valid Goal grounding, exact batch trigger accounting through
operations or no-change handles, capability checks, State/Goal admission and
fenced publication. It no longer rejects an otherwise valid proposal for
missing per-source comparison prose or Goal-assessment rows. Historical
source-review and Goal-assessment responses remain readable by the legacy
normalizer/parser; existing receipts and databases were not rewritten.

Direct draft amendments use an Object handle and belief index. A rejected draft
can be amended by repair digest or completely restaged; full draft reads remain
available after recovery. The durable digest is tied to the submitted proposal
and current context. The new direct path was checked with schema, no-change,
State compilation, Goal compilation, amendment, MCP provider and PostgreSQL
publication/replay tests. Focused Ruff and formatting checks pass. A broad
`test_codex_cli.py` run still exposes the unrelated existing scientific Learning
prompt assertion; this change does not alter that path.

At implementation close, there had been no live model call for this output
contract, so no speed or semantic-equivalence claim was supported, especially
for Goals previously prompted by mandatory assessments. The operator-paused
v114 Alpen run remained paused. Promotion required a frozen, matched live
comparison with State/Goal adjudication, repair and omission counts,
output/usage and full batch wall time.

Subsequent qualification: the matched GPT-6 Sol batch-four pair did run and
failed the semantic gate despite an 18.6% wall-time saving. The direct arm
missed two ongoing UI project identities and their State, plus supported
security-review State and a continuing Goal. The initial prompt was not
smaller. This earlier implementation-only proof boundary is superseded by the
[live screen](alpen-direct-decision-live-screen-20260923.md); Alpen remains paused.

Lifecycle: add direct schema/guidance and focused tests; modify native/ordinary/rebased
generation, Goal parsing and staging diagnostics; supersede active per-source
review and assessment output; preserve legacy readers, migrations, configuration,
runtime provider, paused databases and all receipts. No old runtime generation
path or dual-write flag remains. Cleanup of historical readers is deferred to
saved-receipt/recovery replay proof.
