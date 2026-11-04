# Explicit company fallback — September 9, 2026

Implemented the narrow repair for the live Relay/Harbor ownership failure. An issued owner now
has optional `is_company_fallback` orientation, set only when it is the configured, registered
organization fallback. Shared hypothesis guidance distinguishes the owner of a comparison from
the population to which the comparison applies. A bounded cross-project conclusion can belong
to the company without establishing a company-wide rule. Specific project/person owners remain
preferred when appropriate. No automatic reassignment or new semantic rejection rule was added.

Prompt v25 supersedes v24; seed/execution contract v18 and output/admission/write contracts remain.
Old candidates default to false and omit the field from serialization, preserving old frozen
request bytes. Batched requests, Search refresh, repair envelopes and journal readers retain the
existing candidate path. The public API snapshot adds only the optional candidate boolean.

## Checks

- 62 Learning, assessment, reference-repair and candidate tests passed.
- 32 provider batching, worker and prompt-consumer tests passed: **94 total**.
- PostgreSQL integration asserts that only the configured company receives the label in every
  model request, including refreshed contexts. Existing writing/owner tests remain intact.
- A new batch roundtrip control preserves the label and preserves unmarked legacy serialization.
- Contract snapshot, type checks, changed source/batch-test lint and diff checks pass. Full lint
  of the existing scientific test module also reports two preexisting overlength SQL strings;
  these unrelated lines were preserved. The newly added assertions have no lint findings.

## Live evidence

Original frozen inputs were retained. The failed packet differs only by the company label and
the new shared guidance; its Evidence, trajectories, active beliefs, hypothesis and owner list
otherwise match exactly. No expected answer or replacement owner was injected into the response.

| Control | Result |
| --- | --- |
| Previously failed Relay/Harbor comparison | `learned_belief`, Rook Systems owner, two assessed grounding cases, no reference/meaning rejection. The conclusion remains limited to those two items and explicitly does not establish general sufficiency of customer confirmation. |
| Harbor-specific acceptance transition | Initially requested Search about the acceptance sequence. After two requested searches it proposed a belief owned by Harbor, with two assessed grounding cases and no reference/meaning rejection. The company fallback did not displace the specific owner. |

Three physical calls using `gpt-5.6-sol` / medium, about 142 seconds of combined model-call time;
no transport failures or output repair. This is one live sample per control, not a reliability rate.

The control follow-up used production State Search and history readers through a database
connection enforcing read-only transactions. It did not invoke production seed/Search journaling
or the writer. `search-contribution.json` records newly returned State and its assessment use.
Search returned 30 additional State versions, but none appeared in the final assessment basis;
the final conclusion was established from the original history. This read-only adapter does not close the earlier full-worker Search/publication qualification
gate. These proposals passed reference and meaning assessment but were **not published to State**.
No assimilation, original-database mutation, full demo rerun, main merge or worker restart occurred.

## Lifecycle

Added: candidate orientation, focused assertions, live comparison receipts and report. Modified:
shared guidance, prompt version, registry-backed owner projection and public API snapshot.
Superseded: ambiguous company-only-if-company-scoped wording. Retired/deleted runtime paths: none;
no parallel fallback architecture or compatibility flag was introduced. Preserved: specific-owner
selection, Evidence/admission checks, old frozen requests, all original failed receipts and prior
dirty work. Schemas/migrations/configuration/scheduling: unchanged.

Journey, decisions and learnings record this repair and proof boundary. No new explicit deferral
or cleanup obligation was introduced, so TODO is unchanged. The earlier main-merge gate remains
open; a live component repair is not a fresh complete-worker or production qualification.
