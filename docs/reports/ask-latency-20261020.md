# Ask latency and Luna qualification — 2026-10-20

The performance changes are implemented on the local Alpen preview at port5176. Ask uses
`gpt-6-luna` / `xhigh`; exact/current stored answers still require no generation. The application
work is reduced, but the model change does not establish faster total generation. A material
coverage omission in the final dated comparison remains a quality failure, despite successful
native answer release and working citations. This is not a claim of complete Ask reliability.

## Requirement and measured cause

The requirement was to locate the approximately13 seconds outside model execution, remove
redundant app work and avoidable sequential calls, preserve data/ledgers/authority, and verify
real question → cited answer → original source with the requested model.

Across the previous unchanged Sol/medium release's12 deep answers, total time was526.326s,
CLI process time370.499s, and outside-CLI time155.827s:12.986s per answer, or29.61% of total.
The CLI duration includes startup, networking/provider wait, reasoning and output; it is not
instrumented hosted inference time.

A representative old-path Luna quotation profile measured54.039s total,40.285s CLI and13.754s
outside CLI. Its nested spans attribute7.213s to three broad Evidence bootstraps,2.620s to the
first question-index load,0.763s to native Search,0.926s to coverage checks,0.361s exclusive to
release reauthorization,0.263s to native input reauthorization,0.094s to State search,0.213s
to turn construction, and approximately1.3s to other service/journal/poll work. Nested authority
and coverage spans must not be added twice. Repeated lexical candidate selection—not JIT—was
the principal avoidable work: the broad query matched10,357 records; on/off JIT trials were
2.367s/2.163s. The old-path status profile independently showed5.033s in two bootstraps and a
3.765s cold index load (with profiler overhead).

## Affected paths and lifecycle

- **Modified:** nominated Product Ask freezes its snapshot, reads State and hydrates selected
  original support through the existing authorized hydrator. It avoids broad initial scans,
  Goal-orientation re-scans and a final broad candidate search used as an access check.
  Full native receipt/input-closure reauthorization remains, including uncited inputs.
- **Modified:** composition supplies that existing hydrator independently of Learning embedding
  flags. The runtime limits initial raw support to the existing4k allowance, prioritizes relevant
  sources and trims their descriptor/object projection consistently. Two existing20k Search
  rounds remain; combined prompt plus schema stays within100k.
- **Modified:** the provider's Question schema permits one Search call per response, matching
  the native decoder. Comparisons retain compact State/source leads while Search remains;
  raw originals remain available after discovery is retired. Native vector norm computation
  uses `math.sumprod`. Ask preview defaults and explicit live configuration use Luna/xhigh.
- **Added:** provider-local issued paragraph selectors for explicit quotation requests. The
  model selects visible source text; the provider expands a cited issued selector to the exact
  paragraph before unchanged native quote/citation admission. Unknown or uncited selectors
  receive bounded correction. Literal quotations and historical receipts remain readable.
- **Removed/superseded now:** redundant nominated-Ask bootstraps, mandatory discovery-only
  first turns when originals are already visible, and Question schema permission for multiple
  simultaneous Search calls. No compatibility flag or parallel legacy dispatch was added.
- **Preserved:** canonical stores, all historical migrations and receipts, old ledger ceilings,
  source/identity/access rules, Question/Answer/HTTP contracts, Goal workflows, query recovery,
  model-call/token/byte limits and the historical human pause. Unnominated and specialized
  Goal requests retain their existing bootstrap. No schema, migration, frontend, worker,
  scheduler, source sync, canonical backfill or full company database copy was added.

The frozen runtime manifest, baseline-to-final implementation diff, stage traces, native XML,
failed attempts and original text receipts are under the private local proof directory:
`/Users/rachinkalakheti/.local/share/fyralis/previews/ask-latency-20261020-01/proof`.
The nine changed runtime resources are enumerated in `changed-runtime-resources.json`.

## Executed native proof and failures retained

The focused native checks exercise original mistaken requests through actionable feedback,
explicit bounded correction, successful native release, durable reread and source navigation.
They cover cited and uncited source revocation, State support, initial-source subset metadata,
ordinary questions, quotation copying/issued selectors, unknown and wrong-source selector repair,
compact post-Search leads, and initial support plus both native Search rounds within the complete
serialized packet. The final schema/relevance run passes11 cases; its cumulative fixture initially
exceeded the seeding helper's20k context allowance. Restoring the intended fixture size makes the
separate final cumulative check pass. These are native deterministic checks, not model-quality
statistics. Ruff passes all changed code/tests; scoped mypy passes7 source modules.

Earlier live candidates remain failures where appropriate: subset metadata reauthorization,
Luna changing quoted words or merging speakers, a100k packet overflow after repeated source reads,
and losing a material role proposal after removing discovery leads too early. A later candidate
completed all six with the required facts, but spent five calls on the comparison because it
emitted multiple Search calls and then oversized a source request. The final schema and smaller
initial allowance address these concrete producer/consumer failures. Passing those mechanics does
not guarantee the model selects every material source.

## Final live verification

| Question | Seconds | CLI seconds | Outside CLI | Calls | Originals | Quality |
|---|---:|---:|---:|---:|---:|---|
| temporal-comparison | 102.94 | 91.31 | 11.63 | 3 | 5 | partial |
| exact-quotation | 16.12 | 12.62 | 3.50 | 1 | 1 | pass |
| engineering-completion | 49.49 | 42.40 | 7.09 | 2 | 2 | pass |
| first-person-ownership | 19.60 | 16.43 | 3.17 | 1 | 1 | pass |
| unsupported-premise | 59.77 | 54.85 | 4.92 | 3 | 6 | pass |
| company-status | 36.71 | 33.33 | 3.37 | 1 | 11 | partial |

Frozen runtime10 digest: `5bcf99d6ed66ece81a51b27b7846406b37d8e0eb9e4c7d371865145b4ecd0d5d`. All six complete natively, with26 source
opens (24 distinct originals), all HTTP200; each factual paragraph has citations.
The rendered quotation is an exact whitespace-normalized substring of its cited original.
There are11 physical calls and no protocol/semantic correction turns: two searches plus answer
for comparison and unsupported premise; one search plus answer for engineering; one answer
for quotation, first-person and status. Native one-turn/no-copy fixes are observed, not just tested.

Mean outside-CLI time falls from12.986s to5.613s (56.8% lower).
This is an operational comparison, not an isolated randomized A/B: model and architecture both
changed and the final matrix runs once. Average calls fall from14 per six old cases to11 (21.4%).
Total final time is284.628s versus263.163s for half the old12-run total:8.2% slower.
Final CLI time is250.948s; Luna/xhigh outweighs the saved app work on this sample.
The cold comparison still spends11.63s outside CLI, including two legitimate source reads; warm
no-Search cases spend3.17–3.50s outside CLI. These are not extremely-fast generated answers.

The real browser submitted an exact stored question, showed the stored answer, and opened its
original June18 transcript. Three API repeats of that same exact question take957/332/261ms,
all zero model calls and five working sources. This tiny concurrent sample does not qualify p95.
Receipt: `browser-stored-final.json`; screenshot: `browser-stored-original-final.png`.

The original six questions retain their exact wording and frozen material expectations. Each final
answer is checked against its captured authorized source records; original-source reads refer to
local ingested records with external source locators, not a fresh login/read of external Slack,
Jira, Notion or Fireflies. Review is by Codex, not an independent human audit.

The final comparison covers both dates, loadout prototype/blocker, proposers and unresolved
operator decisions, but omits Simanta's proposed integrated coordination remit for Monika and its
unresolved decision rights. It therefore fails the frozen material-completeness expectation.
The focused first-person question separately addresses that proposal. The status answer includes
the2.5-times economics objection and unresolved terms, but omits the explicit requested revisit
of coverage mechanics. Four cases pass every frozen material expectation; two are partial. Successful API200/native
admission is not substituted for semantic completeness.

At the user's latest request to finish fast, the final six are run once. A repeated six-case matrix
on this final build is not executed; prior-build repeats do not establish final-build consistency.
Small synthesis's5s target, cold-query/saved-assessment targets, production concurrency, source
freshness and broad completeness remain unmet or unqualified. Extra-high reasoning can dominate
latency and is retained exactly as requested. No remaining gap is silently marked passed.

## Preservation, accounting and records

Final read-only preservation proof matches all22 canonical table roots, original database OID
517453042, all30 prior generation/embedding ledgers and the historical paused proof tree byte
for byte. New operational Question runs are separate from canonical company data. The current
ledger is live-09 at11/48; all this task's nine serving allocations total48 calls, plus one
baseline profile call:49 fresh physical calls, all settled and retained in separate ledgers.
All12 fresh embedding allocations record zero physical calls (prepared cache reused). No old
ledger ceiling was changed or old campaign resumed. No full company database copy was made.
All89 distinct owned blank fixture databases are absent in the final catalog; drops checked
exact OID and no active clients without FORCE. Final free space is46.47GiB.
Runtime source/scripts/migrations match the root; static files match the unchanged baseline.
See `preservation-final.json`, `final-summary-runtime10.json` and individual retirement receipts.

The implementation plan records the replacement lifecycle before changes. Current and journey
records identify this serving build; decisions and reusable lessons record authority, serialized
budget and producer-schema boundaries. No TODO is invented for an unagreed deferral. Historical
reports and failed artifacts remain intact. Component mechanics, these live model observations
and production reliability are separate proof states.
