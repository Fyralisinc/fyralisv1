# Rook Systems: two months inside a 25-person engineering company

Version: 1. Authoring date: 2026-09-06. Fictional company and fictional source records.
Story window: 2026-07-01 through 2026-08-31, inclusive. All source times use UTC.

Rook builds a distributed streaming SQL engine for operational telemetry. Its engineers are trying
to make a customer pilot useful while keeping checkpoint recovery correct and determining whether
an adaptive query-execution technique actually helps. The company has 25 employees, two customer
relationships, six active workstreams, a smaller research thread, and ordinary work continuing
around the central launch.

| Material | Count |
| --- | ---: |
| Employees, all represented as source authors | 25 |
| Slack messages and edited revisions | 134 |
| Weekday standup excerpts | 44 |
| Jira events | 40 |
| Notion page bodies and revisions | 20 |
| Total source records | 238 |
| Source-content words | 11,277 |
| Evaluator-only questions | 66 |

The technical story includes a misleading benchmark corrected after harness inspection, a
publish/cancellation race, rejected recovery designs, a liveness check that catches zero-output
false passes, customer key skew, conditional enablement, and explicit people/ownership handoffs.

## Read this pack

- [Company story and cast](evaluator/company-story.md): the complete author/evaluator narrative,
  including later developments. **Do not ingest this file.**
- [Sourcebook](preview/sourcebook.md): readable, chronological rendering of the actual fixture
  records. This duplicates the source JSONL and is for human inspection only.
- [Questions](evaluator/questions.jsonl): checkpointed expected understanding, evidence references,
  required distinctions and forbidden overclaims. **Do not ingest this file.**
- [Pattern and realism review](evaluator/patterns-and-validity.md): comparison cases, alternative
  explanations, negative controls and the limits of this fixture.
- `sources/`: the only company content eligible for a future model run.
- `runtime-inputs.json`: explicit input allowlist and hashes; no oracle paths or semantic labels.
- `manifest.json`: complete freeze hashes and fixture counts for the operator/evaluator.
- `validate_fixture.py`: local artifact-integrity validation only; it does not run Fyralis or score it.

## Scope of step 1

This is a frozen, hand-authored story fixture and evaluation contract. It is not a full-volume export
from a real company, a generator, a runtime adapter, an automated semantic scorer, a model run, or
evidence that Fyralis passes. Forty-four weekday coordination-standup excerpts cover both calendar
months. Other sources are a curated selection, with uneven coverage and intentionally unobserved
work. No public-holiday calendar or perfect attendance is assumed for this distributed company.

The pack deliberately includes engineering detail, quiet successful work, ordinary chatter,
correlated reports, uncertain causality, unresolved endings, revisions and delayed availability.
It remains denser in consequential events than a typical unfiltered export. Scores on this one
authored company cannot establish a statistical estimate of real-company performance.

## Content boundary

`sources/*.jsonl` records contain source-native identity and content plus a small transport envelope:
source creation/update times, availability time, access compartments, stable item/revision IDs,
native author identity, locator and optional parent/predecessor links. They do not contain expected
Objects, expected State operations, story arcs, pattern labels, answer keys or event dispositions.
Source IDs are locators, not semantic classifications. Company directory content is an ordinary
dated Notion source, not an evaluator-provided entity catalog.

For a prospective replay, release records by `available_at`, then update time and record ID.
Preserve source and stated effective dates; do not rewrite late observations as timely knowledge.
A historical checkpoint permits only records available by its cutoff. A final-history question can
use later reports about an earlier period only when its question contract expressly allows that.
For the default company principal, exclude records with nonempty `required_compartments`.

Each Notion revision is a complete selected page body, not a delta. Jira records are individual
issue creations, changes or comments with native text. Slack replies retain their parent item IDs.
Standups are explicitly excerpts, not fabricated exhaustive transcripts of all 25 employees.
The user-directory IDs identify authors; the system must discover mentioned entities normally.

Only the source allowlist may enter a model's searchable corpus. Do not index the repository,
evaluator directory, story narrative, sourcebook, manifest commentary or questions' expected answers.
Freeze corpus and expected answers before testing. If authoring errors are found after a run, retain
v1 and create a versioned correction; do not adjust this contract to match model output.

## Lifecycle

Added: this independent fixture, source records, human preview, evaluator-only story/questions,
freeze manifests and an artifact validator. Modified: the parent demo plan and journey record to
record completion of story-definition step 1. No production code, prompts, runtime contracts,
schemas, migrations, configuration, provider adapters or dependencies change. Existing benchmarks,
worktrees and receipts remain preserved. Nothing is superseded, retired or deleted. No compatibility
path or feature flag is introduced. Runtime qualification is not part of this step.
