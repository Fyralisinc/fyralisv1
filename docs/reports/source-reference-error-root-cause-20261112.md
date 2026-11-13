# Recurring source-reference errors: root-cause investigation

2026-11-12. Investigated `codex/multimodal-ingestion-20261111` at `90f1c20f`; the
preceding live study used runtime `72269c35`. **Investigation only: no runtime, prompt,
schema, model allowance or company-data change.** No new model contact or database connection.

## Finding

The earlier repairs still work for their tested cases. They did not establish a consistent
failed-read contract across all Learning paths. The model-facing schema accepts a reference that
the retrieval parser rejects; the resulting exception bypasses the narrowly typed translators;
MCP masks it as a generic failure. A separate source-alias reuse path can bypass even the existing
missing-source translator. The regression gates preserve particular examples rather than the
complete correction requirement across those paths.

The deepest evidenced cause is **fragmented ownership of source-read validation and recoverable
error behavior**, combined with acceptance tests scoped to particular exception classes and routes.
The repeated model mistake is the visible consequence. More tokens or another instruction alone
would leave the deterministic defect intact.

## What actually happened

The closed [two-episode model study](company-quality-20261112.md) recorded three failed
`search_state_history` calls in the **synthetic Example Digital episode**, not the Alpen episode:

| Physical contact | Exact `source_reads` | CLI-visible result |
| --- | --- | --- |
| 6: initial inquiry author | `A-197`, `A-201`, `A-204` | `Error executing tool search_state_history` |
| 9: reassessment after reply | `A-197`, `A-201` | Same generic error |
| 9: another attempt | `A-197` | Same generic error |

The associated prose asked useful questions about work between completion and deployment. The
release labels were legitimate scenario vocabulary, but were neither supplied locators nor keys
accepted by the resolver. That fixture contained a tracker summary and later employee reply,
not the original per-release histories. The correct operation was to search by those labels,
then open an available source by its delivered address, or retain the evidence gap.

The host log preserves `RetrievalHandleError: Source read requires an exact locator or issue key`.
The CLI received neither that reason nor a structured corrective result. Failed argument lists
were narrowed, but the invalid reference form persisted. This does not prove why the model chose
that form cognitively; it proves the host failed to explain a correctable mistake.

Both saved author prompts already say to use exact locators or issue keys, avoid retrying a named
read by rephrasing prose, and retain a retrieval gap when still unavailable. They also allow retrying
an exact read when possible. The guidance depends on actionable feedback and does not expose the
parser's hidden key grammar. This is a contributing interface ambiguity, not evidence that one
more prompt sentence is the root remedy.

Valid broad search, useful inquiry/reply learning and cited reading still completed. The study's
selected useful outcomes remain valid within their stated scope; they do not qualify read-error
recovery. Unnecessary employee contact caused by this error is a plausible downstream risk, not
an observed outcome of these two cases. Global tool, time and spending limits remained in force.

## Where the contract breaks

| Boundary | Current implementation | Consequence |
| --- | --- | --- |
| Typed request and issued schema | `SearchRequest.source_reads` and both MCP registrations accept bounded strings without a reference syntax constraint. | `A-197` is a schema-valid request. |
| Retrieval parser | `_exact_source_reads` requires a locator URI or `[A-Z][A-Z0-9]+-\d+`. | The same value raises `RetrievalHandleError`; the key branch requires at least two pre-hyphen characters. |
| Ordinary Learning adapter | `_execute_search` translates `RetrievalNotFound` into `LearningSourceUnavailable`. | Malformed/ambiguous `RetrievalHandleError` is outside the translation. |
| Direct source reader | `read_source` has the same narrow missing-source translation. | The direct reader also lacks the caller-error normalization. |
| Comparable-read alias shortcut | Native `search` calls `_resolve_source_read` directly before `search_question`. | A new well-formed missing locator can escape as raw `RetrievalNotFound`, bypassing the old fix. |
| Native and standalone MCP wrappers | Catch `LearningSourceUnavailable` and `ValueError`, with a separate trusted-host abort. | Neither raw retrieval exception above is handled; SDK masking discards the useful reason. |
| Result journal and search history | Normalized tool-result events and successful search rounds are written after handled return. | Escaped errors lack a normal result event and actionable read outcome in those histories. |

Sources: [typed request](../../src/fyralis/retrieval/types.py#L763),
[late parser](../../src/fyralis/retrieval/postgres.py#L3399),
[alias shortcut](../../src/fyralis/semantic_loop/scientific_learning.py#L2324),
[direct reader](../../src/fyralis/semantic_loop/scientific_learning.py#L2479),
[ordinary translation](../../src/fyralis/semantic_loop/scientific_learning.py#L7669),
[standalone wrapper](../../src/fyralis/providers/codex_search_mcp.py#L2165),
[native wrapper](../../src/fyralis/providers/codex_search_mcp.py#L2542).

`RetrievalHandleError` inherits from `RetrievalError`/`FyralisError`, not `ValueError`. Its name also
covers more than safe input mistakes. Catching every retrieval or foundation error would conflate
caller correction with authority, stale-state and host defects. The repair must classify only the
appropriate outcomes, preserving non-disclosure and hard failures.

The native and standalone wrappers also disagree for an already-handled `ValueError`: the native
material tool raises a tool error; standalone returns a `status: rejected` object with the SDK error
flag false. The diagnostic establishes that inconsistency, not its independent effect on quality.

## Why earlier repairs did not prevent this

1. **October 10 solved unavailable exact sources.** The
   [core-completion plan](../plans/fyralis-v1-learning-core-completion-20261010.md) and
   [result](learning-core-completion-20261010.md) explicitly targeted well-formed sources that
   cannot be read in the authorized snapshot. That translation remains effective today.
2. **October 27 repaired the semantic error port and a second actor.** The
   [lifecycle repair](operation-lifecycle-core-repair-20261027.md) identified raw retrieval fixtures
   and standalone behavior. Its source-miss tests deliberately translate `RetrievalNotFound`.
   That is valid port testing, but does not cover malformed input or every production route to
   the port.
3. **October 30 and later choice/continuation work protected different input paths.** The
   [host-owned interfaces](host-owned-model-interfaces-20261030.md) cover issued choices and
   continuation correction. Those do not replace the still-active free-form `source_reads` input.
4. **The current gates encode those narrower obligations.** The consolidation guarantee
   `learning-publication-prerequisites` names expected source misses and host/authority controls.
   Preserving those checks prevents their deletion; it cannot detect an unasserted input/path.

The [earlier integration audit](integration-history-audit-20261026.md) also recorded a different
Search failure degrading into a generic error after composition. That is evidence of the recurring
error-boundary family, not evidence that the same trigger caused every incident.

Specific current blind spots:

| Existing proof | What it establishes | What it misses |
| --- | --- | --- |
| `test_learning_source_feedback.py` | Well-formed absent/private/future/other-tenant reads; safe feedback and an available read. | Malformed/ambiguous source strings and production alias shortcut. |
| `test_learning_standalone_source_feedback.py` | Actual Science/native/SDK missing-source correction, completion and cold replay. | A different retrieval exception or a translator bypass. |
| `test_source_lookup_work.py` | Python ambiguity rejection, followed by a test-selected exact locator. | Whether the model receives useful feedback through MCP. |
| `test_learning_source_identity_contract.py` | Successful alias equivalence, paging, publication and replay. | A new missing source after a comparable successful read. |
| Native host-fault/argument tests | Hard host abort and correction of schema/`ValueError` inputs. | A schema-valid string rejected later as `RetrievalHandleError`. |

Thus the issue is not demonstrated to be an old patch removed by a merge. Current controls show
the old handled case still works. Precise commit ancestry for the shortcut was not established:
the slow history walk was stopped; the finding rests on current source, retained reports and
executed controls. Earlier closeouts should have distinguished the scoped repair from a
family-wide reliability claim.

## Executed investigation proof

The [diagnostic receipt](artifacts/source-reference-error-root-cause-20261112/receipt.json) records
the real parser, current CLI callback wiring and real local MCP HTTP/SDK boundary, with controlled
read ports instead of a database/model:

- The typed request accepts `A-197`; the actual parser rejects it before SQL. An ambiguous supported
  key, using two controlled authorized candidate rows, raises the actual ambiguity error.
- Both native and standalone MCP tools mask malformed and ambiguous errors. Their direct
  `read_learning_source` registrations mask the same parser-error class too.
- The earlier `LearningSourceUnavailable` control still returns useful safe guidance in both
  tools/actors. A raw untranslated `RetrievalNotFound` produces the generic error.
- Explicitly corrected broad search and an available exact read return typed material/page
  through both actors. This proves transport acceptance, not source discovery, publication or
  autonomous model correction.
- Six native search argument events yield only three normalized result events: the three escaped
  cases skip the result emission.

The separate [alias diagnostic](artifacts/source-reference-error-root-cause-20261112/alias-reuse.json)
executes the exact current closure body with controlled ports. The same well-formed missing
locator yields `LearningSourceUnavailable` through the ordinary path, but raw `RetrievalNotFound`
after a comparable prior read. **This is a sibling hole, not the cause of the latest three label
errors.** It is not a database/recovery qualification.

Frozen diagnostic sources and source hashes accompany those receipts. The
[preservation check](artifacts/source-reference-error-root-cause-20261112/preservation.json)
verifies eight runtime/test file hashes and five original study/approval/ledger file hashes.
No paid model, application suite, database connection/copy or paused-run continuation was needed.

## Smallest durable correction to implement next

The underlying requirement is: **a caller-correctable failed read must return a safe, actionable
outcome consistently across every active read route, and permit an explicit corrected read to
complete within existing authority and budgets.** A failed read must never establish source absence.

1. Align the source-reference input contract with the actual resolver. Distinguish search terms
   and business labels from exact addresses; expose supported syntax/issued locators consistently.
   Avoid company-specific examples or simply widening the regex for this one release label.
2. Normalize safe malformed, ambiguous and unavailable-source outcomes at one shared Learning read
   boundary used by ordinary search, alias reuse and direct reading. Reuse existing structured
   rejection machinery and issued navigation; preserve fresh authority, hard host/stale failures
   and privacy-safe absence. Do not silently substitute broad search for a promised exact read.
3. Add one named family acceptance gate through the actual native MCP boundary: bad reference →
   actionable feedback → explicit discovery query → delivered available locator → exact read →
   accepted native completion/publication → cold replay. Cover ambiguity and a missing source
   after comparable-read reuse in both actor variants, with hard authority/host controls. Preserve
   successful alias equivalence and bounded-work assertions. Then update only the prompt guidance
   needed to match that executable contract.

These are proposed changes, not implemented repairs or new execution authority. No new semantic
store, reviewer model or broad exception framework is evidenced as necessary.

## Requirement → affected paths → proof → remaining gaps

- **Requirement:** uniform, safe correction of expected source-read mistakes.
- **Affected paths:** typed/schema producer; parser/resolver; ordinary and alias Learning search;
  direct/page reader; native and standalone MCP consumers; tool-result/search histories;
  prompt instructions and preservation gates.
- **Executed proof:** saved live event reconstruction; deterministic parser and both MCP actors;
  successful explicit transport correction controls; exact-closure alias bypass; source/ledger
  preservation. The defect is reproduced, not repaired.
- **Remaining:** implement the shared contract; prove real native discovery/correction through
  publication and cold replay; then separately qualify autonomous correction with a newly
  authorized bounded model run. Production incidence and unseen-company transfer remain unknown.

Only this report, compact diagnostic artifacts, current/journey and the reusable lesson changed.
No architectural implementation decision or user-agreed deferral was made, so decisions/TODO need
no new entries. Historical failures, migrations, model receipts, pauses and ledgers remain intact.
