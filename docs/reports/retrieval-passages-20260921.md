# Record and passage selection experiment — 2026-09-21

## Outcome

The smallest offline selector reduces saved Evidence bodies from17,828 to12,791 characters
(28.25%), retaining the Jira operator-composition uncertainty, exact original offsets and source
metadata. It FAILS the relevance gate: the7,998-character technical bridge block still appears
in full. This is not a production optimization or a semantic-retrieval success. No live calls,
database writes, original receipt edits or Alpen resume occurred.

## Record-selection audit

Current `_lexical_websearch_query` turns the actual question into an OR query over day, announced,
mainnet, operator, plan, subsequently, aligned, decided, including, target, number, operators,
many, would, internal, timing, adding, more. Its focus query is day OR mainnet. Thus mentioning
operator is enough to enter the lexical candidate pool; matching does not mean approval evidence.
The lexical executor ranks content matches using term frequencies and PostgreSQL text rank,
limits sections per document, and exposes candidates to multi-path fusion and context budgeting.
The saved request ran six retrieval programs. We did not reconstruct each candidate's exact path
contribution, so the audit does not assign its final rank solely to lexical scoring.

The saved shortlist includes technical bridge mechanics, operator onboarding and a mainnet
infrastructure issue. The latter explicitly asks whether launch composition is internal-only or
includes external partners. This is relevant uncertainty, not proof that four operators were
approved. The shortlist may omit a decisive message: this experiment only operates on already
returned records and does not measure corpus recall or claim no approval exists.

## Executable core and quality gate

`scripts/qualify_retrieval_passages.py` reuses current lexical term extraction, ranks exact blank-line
paragraphs by distinct query-term overlap, selects two matching paragraphs plus neighbors, merges
adjacent ranges and emits original character offsets. It preserves source metadata and marks the
view partial. It uses no model, generated summary, index, hard record exclusion or production tool.
Long paragraphs remain intact rather than silently severing conditions.

| Record | Original characters | Selected characters |
| --- | ---: | ---: |
| Notion bridge-design section | 7,998 | 7,998 |
| Slack onboarding message | 3,047 | 3,047 |
| Jira mainnet infrastructure snapshot | 6,783 | 1,746 |

Three focused tests pass: Unicode/exact offsets plus adjacent qualification, no-match abstention,
and no silent cutting of long blocks. Ruff passes. These tests establish mechanics only. Manual
review confirms the operator-composition paragraph survives, but the technical section and Slack
list remain overbroad. The selector is too sensitive to serialization boundaries and generic term
matches to activate. A future candidate must handle list/comment/transcript structure and separate
question-specific relevance from topic overlap without discarding contrary or qualifying evidence.

## Production boundary and lifecycle

Added evaluation script/tests, plan, public measurements and this report. Private derived excerpts:
`~/fyralis-company-trial-alpen/alpen-selection-canary-20260921-01/passage-experiment.json`.
Public audit: `artifacts/retrieval-passages-20260921/summary.json`.
Reproduce using the script with the saved call-001-review.jsonl and a fresh output filename.

Runtime selection/delivery remains unchanged: no API, prompt, schema, migration, persistence,
configuration, compatibility path or new model stage. No existing behavior retired. This follows
the executable-core gate: adding production plumbing before a relevant selector works would add
complexity without demonstrated value. In particular ContextEvidence validates reference offsets
against its full content; silently substituting excerpts under that contract is invalid. Production
passages need explicit original offsets, tested citations and replay, accurate context costs and
an authorized expansion route. None is claimed implemented by this experiment.

Updated current/journey/learnings. No new architecture decision beyond the existing gate;
decisions unchanged. TODO unchanged: no user-agreed deferral. The failed experiment is preserved
as evidence; the requested bounded audit/experiment is complete, production passage retrieval is not.
