# Ask Fyralis: reuse first, bounded reasoning second

Implementation and verification, 2026-10-20. Final serving release: local Alpen 5176,
`ask-fast-20261020-01/runtime-11`, digest
`5c04583d9f4a82c4a363efd9af872da8960dd6645eca9c51139e85f590c36783`.
Private proof root:
`/Users/rachinkalakheti/.local/share/fyralis/previews/ask-fast-20261020-01/proof`.

## Resulting design

Ask reads existing knowledge before generating. Typed Goal/Gap/Next/inquiry requests use their
existing authorized readers. Exact or explicitly selected current State questions return their
full stored answer, qualifications and original-source citations, without generation. A conservative
question-embedding match can do the same; its matched stored question is visible. Added scope,
changed status, names, dates, ambiguity or insufficient confidence sends the request to reasoning.

Reasoning reuses the native Question coordinator, Search, admission, correction and protected release.
The authenticated actor is separate trusted orientation, never a hard source filter. Ordinary fallback
gets at most 8 nominated questions and 8k State characters. An explicit comparison can nominate 32
and read 24k characters; the model receives short, labelled source leads and must read originals.
After its search allowance is exhausted, remove those discovery leads from the terminal packet,
while retaining every retrieved original. There is no repeated broad State expansion after Search.
The total prompt plus response schema is bounded to 100k characters, with 2 Search rounds, 12 results/
20k characters per Search, and existing bounded protocol/semantic correction. These bounds apply to
this product profile; specialized Goal workflows keep their existing profile.

Question vectors support direct matching; question-plus-answer vectors improve discovery of missing
facets. They share the existing 512-dimensional embedding transport and PostgreSQL vector cache.
Explicit preparation indexed 6,797 current authorized questions and prepared 13,595 vectors. Interactive
requests embed only a missing query, never the company corpus. New versions without prepared vectors
retain exact/lexical/native fallback. No scheduled index maintenance was activated.

A new operational request journal binds stable request ID, principal/body digest, frozen request and
existing release receipt. A session advisory lock prevents duplicate dispatch across hosts. Browser
refresh resumes the same request; completed reads reauthorize native receipts or current State/support.
Cancellation prevents later model turns and public product delivery; in-flight inference can finish and retain its native receipt. A
20-minute server check prevents further turns on expired requests. This journal is not company truth.

## Requirement, affected paths, proof and limits

| Requirement | Affected paths | Executed proof | Limit |
| --- | --- | --- | --- |
| Reuse an existing answer without rewriting or paid generation | `object_states.lookup_answers`, `stored_answers`, `service.ask_product`, ProductAsk |40 real exact answers across 20 questions/two repeats;20 more at concurrency 4; exact statement/version,0 generation and every original read |Selected known-answer sample; normal-question hit share is unmeasured |
| Match equivalent wording without silently accepting a different question | `question_index`, full-support native read, visible matched question |19/20 equivalent development probes accepted;30/30 changed-scope/date probes rejected after one detected false acceptance was repaired;19 real HTTP matches,0 generation |Small development set, not a fresh broad semantic qualification or universal equivalence guarantee |
| Include material facts in complex answers | Product-only actor/State nomination, native Search, source-lead projection |Six real question kinds and unchanged-build repeat matrix below, reviewed against originals and preregistered material facts |Bounded selected-source answers; not exhaustive company understanding |
| Original quotation and expected correction complete successfully | shared intent helper, Question admission, native provider rendering |Native wrong quote → actionable feedback → corrected exact source quote → released answer → durable reread; real attributed quotation checks |Native typography normalization is not a general entailment judge |
| Recovery preserves authority and spending | product request journal, HTTP 202/status/cancel, browser polling, native attempt fences |Native submit/recover/conflicting ID/scope denial/cancel-after-first-turn/expiry checks; real browser recovery receipt below |An indeterminate provider dispatch is not silently retried; deeper operational failure rates unqualified |
| Retain meanings of saved records | existing Goal/Gap/Next/inquiry readers and typed Ask routes |Repeated real reads,0 generation; three positive assessments/one Next and all 39 cited original opens succeed; Goal intent and inquiries retain their meanings |Three positive saved assessments and one saved Next also returned cited records Saved-reader latency remains above the target; freshness/access checks remain native |
| Preserve company data and ledgers | migration 092, new cache/journal only, immutable releases and fresh call receipts |Final preservation receipt below; no full company copy, source sync, Learning/Goal worker or historical campaign resume |New operational questions and derived vectors are intentional writes |

## Latency

Measured submission → usable answer over local authenticated HTTP, including polling. Acknowledgement
latency is not answer latency. Nearest-rank percentiles; small samples are observations, not a service SLA.

| Final-build path | n | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: |
| Exact State, first pass including startup |20|234 ms|328 ms|765 ms|
| Exact State, warm second pass |20|233 ms|248 ms|260 ms|
| Exact State, concurrency 4 alongside semantic matches |20|278 ms|352 ms|365 ms|
| Accepted stored paraphrases, warm vectors / mixed load |19|341 ms|805 ms|805 ms|
| Original opens, warm exact answers |38|6.9 ms|10.7 ms|11.0 ms|

The warm exact target passes. The first pass and four-way mixed-load sample miss the 300ms p95 target.
All 60 exact reads and 19 accepted paraphrases returned unchanged State with 0 generation; all originals
opened. A genuinely uncached final query took 2.34s with 0 generation, so the 1s cold semantic target remains
unmet. The mixed-load failure before native scoring had 1.86s maximum direct latency; final maximum
was 365ms under the four-direct-plus-matcher workload. Do not compare that with a standalone workload
as if they were a production SLA. Keep every earlier receipt.

A one-sentence synthesis took 12.27s and 1 generation. The twelve deep answers took 27.14–68.83s
(median 45.36s). The 5s small-synthesis target remains unmet by the native GPT-6 Sol/medium CLI path.
Three positive saved assessments took 1.14–1.65s and saved Next 5.46s, with 0 generation and 39 original
opens. Removing unused graph presentation preserves native authorization but does not meet the
300ms assessment target. All access and currentness checks remain in place.

Question scoring uses Python 3.12's native `math.sumprod`:101.37 →36.39ms median across 56 real probes
and 6,798 entries. Complete ranking orders match; maximum score difference is 1.12e-16. A 350ms short
completion wait and use of the fresh authorized result avoid an unnecessary cached reread for lookups
near the old 250ms boundary. Cached GETs still reauthorize.

Production load, broader cold workloads, real demand hit rate, source freshness, active maintenance
and cross-release recovery while inference is in flight remain unqualified. The earlier human-paused
campaign stays paused. Progressive status/recovery is usability, not fast final answer proof.

## Same-build real-question matrix

| Question kind | First pass: calls / seconds / originals | Repeat: calls / seconds / originals | Source review |
| --- | --- | --- | --- |
| company-status | 1 / 35.64 / 15 | 1 / 27.14 / 15 | Pass, bounded coverage |
| engineering-completion | 3 / 48.97 / 2 | 3 / 45.32 / 2 | Pass, bounded coverage |
| temporal-comparison | 3 / 52.22 / 7 | 3 / 45.40 / 6 | Pass, bounded coverage |
| first-person-ownership | 2 / 45.78 / 3 | 2 / 32.27 / 2 | Pass, bounded coverage |
| exact-quotation | 2 / 33.48 / 2 | 2 / 29.04 / 2 | Pass, bounded coverage |
| unsupported-premise | 3 / 68.83 / 14 | 3 / 62.23 / 12 | Pass, bounded coverage |

All 12 requests used fresh request IDs on the same unchanged backend/frontend release. Review was
performed by Codex against the frozen material-fact obligations and captured originals, not a
separate human approval or independent model judge. The browser one-sentence request also survived
a reload: 1 new request row, 1 native/physical model call, 1 original opened, 0 extra calls on reread.

Review obligations are frozen from the earlier six-case campaign: insurance negotiations versus an
issued policy, including the September 1 economics objection; staging ticket status versus live health
checks and measured savings; both comparison dates, loadout progress and the proposed coordination
remit/limits; actual Simanta ownership versus the question's premise; exact attributed Koshi wording
versus adopted process; and prospective reAmplify capacity/nonbinding LOI versus issued$25M cover.
HTTP completion alone is not a semantic pass. Original opens verify captured authorized passages,
not a fresh read from external Slack/Notion/Jira accounts.

## Failures retained and corrected

- Two release preparation mistakes cost time but 0 physical generation calls: an omitted Markdown
  resource and missing imports. Include all non-bytecode resources, validate the catalog at startup,
  run Ruff and execute actual render/schema/preflight before a paid canary.
- Initial fallback missed material insurance and role facts. Question-only similarity was enough
  for answer matching but insufficient for broader discovery. Add prepared answer-context vectors,
  dated soft discovery hints and a bounded broader comparison catalog. Do not hardcode case answers.
-10k original-read allowance could not hold required intact records. Restore 20k and preserve native
  actionable oversized-request correction. SearchCall contains questions only: native Search, not
  the decoder, owns the budget. The discarded decoder-budget experiment is preserved as a failure.
- Follow-up packets exceeded 64k/80k/100k guards because independent Search allowances and retained
  discovery metadata accumulated. Keep a total packet guard, preserve originals and remove exhausted
  comparison discovery leads. Native rendering checks prove the removal preserves raw records/searches.
- A high-cosine question adding a cost facet was incorrectly accepted in the first natural-language
  holdout. Count structural question/scope markers and preserve status qualifiers, names and numbers.
  Preserve the failed holdout; the repaired set is development evidence, not an untouched holdout.
- Actor IDs in bootstrap object filters removed sources about the actual named subject. Separate
  actor authorization/orientation from hard Evidence filtering; prove real native first-person success.
- A Goal description containing quote had caused an unasked quotation requirement. All four intent
  consumers now share raw-user-question extraction. Ordinary policy questions stop paying for that
  false repair; true quotation correction remains required and native-qualified.
- Saved record reads unnecessarily requested graph presentation. Use the existing include_connections
  option on the new Ask read and Next read-authorization checks; retain source, version and scope
  checks. Positive current/historical reads, stale/cross-principal denial and revoked-input protection
  pass. Current saved assessment/Next latency remains a measured gap.
- Synchronous-only preview tests assumed HTTP 200; update them to complete the actual 202/status flow.
  Do not change the runtime to make a fast fixture look synchronous.

## Replacement and retention lifecycle

| Category | Added / modified / superseded | Deliberately retained or removed |
| --- | --- | --- |
| Runtime | Add `stored_answers`, `question_index`, `product_requests`, shared `question_intent`; wire product cascade and native fallback |Remove unconditional product generation; no parallel old product route |
| Shared code | Native State selection, Question release, provider projection/preflight and composition |Keep shared Question/Goal Gap/Next/Outcome/feedback code because global consumers still use it |
| Legacy discovery | Product explicitly disables request-time legacy bulk embedding |`state_discovery` remains active infrastructure for other consumers; a native trap proves Product cannot invoke it |
| Contracts/UI | Optional provenance/actor/nomination fields, truthful 0 calls, stable request ID,202 recovery/cancel, visible matched question |Keep historical receipt versions and excluded default fields; no dual-write fact contract |
| Schema | Add only `semantic_runs/092_product_ask_requests.sql`; reuse existing embedding cache |Preserve all historical migrations. Restore 3 missing untracked historical maintenance files with their exact already-applied bytes. Root and serving manifests now match; no applied migration was rewritten or rerun |
| Configuration | Explicit question-embedding composition; truthful `codex-cli`/GPT-6 Sol/medium provenance |No worker, scheduler, generative model migration, canonical backfill or access-policy expansion |
| Tests/artifacts | Focused native successful correction/recovery/render/source checks; immutable runtimes and new ledgers |Preserve every failed proof and historical paused run. Retire small owned fixture DBs after OID/no-client checks, without force |
| Documentation | Plan lifecycle, current/journey, decision/lesson entries and this report |Do not remove dated research/history or turn an unmet target into an agreed deferral |

No currently active shared backend was moved into a misleading legacy folder. Historical qualification
runtimes/scripts are outside current composition and retain their receipts. No physical source module
was deleted: the superseded behavior was the old dispatch wiring, not the shared coordinator. There
is no temporary compatibility flag awaiting indefinite removal. Receipt versions remain necessary
while durable historical records reference them; removal requires an explicit retained-record migration.

## Release and preservation receipts

Canonical database OID 517453042 and all 22 sorted canonical-table roots match the pre-task baseline.
All 12 historical ledgers and the entire old paused campaign proof tree are byte-identical. New task
ledgers are separate; retired ones retain their original ceilings and hashes. Final live-09 records 29/48 physical calls, all settled, with 19 remaining on the active preview;
token/byte caps remain 2M/20MB. Across the separate implementation trials, 130 physical generation
calls were recorded; all earlier failures and their ledgers are retained.
Earlier task grants were sealed at their actual usage rather than reset or enlarged. The user's
explicit all-model authority authorized the separate bounded allocations; no further permission was
requested. All company facts are unchanged; new derived vectors and operational request/receipt rows
are intentional. No source sync, canonical backfill or paused Learning/Ask continuation occurred.

All 103 small owned fixture databases are absent after exact-OID/no-client retirement without force;
0 full company copies were created. Free space at closeout is 47.32GiB. The only owned serving
runtime is runtime-11 at 5176; earlier source bundles, failure receipts and all call ledgers are retained
as evidence. Source parity covers 412 backend/script/migration resources and 59 compiled frontend
sources. Normal checkout schema validation passes read-only against the existing live database.
See `preservation-final.json`, `final-owned-cleanup.json`, `final-root-parity.json`,
`migration-resource-restoration.json` and `final-qualified-summary-runtime11.json` in the proof root.

The serving tree remains immutable and matches the working source/resources exactly. The restored
migration files were missing and untracked, not tracked human deletions. Their checksums match the
already-applied history. The upgrade fixture now simulates a valid prefix before 091/092 instead of
leaving 092 applied behind a removed 091 hole. The strict migration-prefix rejection remains intact.

Scoped validation includes 24 native core/source cases, 4 saved-Next currentness/privacy/acceptance
cases, the forward-schema gate, native version invalidation, Ruff, 14 core/shared modules checked by
mypy, public contract snapshot parity, frontend TypeScript and the production build. The newly touched
GoalNext module retains one preexisting typing disagreement at its decision-authority construction
(`goal_route_edit` versus the declared scope union); it is outside the changed read path and its saved
reads pass. Do not report that module as fully type-clean. No unrelated suite, Vitest infrastructure
repair or legacy receipt migration was undertaken.

Records updated: current position, journey, architectural decision, reusable lessons, the plan's
implementation lifecycle and this report. `todo.md` is unchanged: existing explicit deferrals and the
version 1 receipt cleanup gate remain; no agreement to postpone the unmet latency/operating targets
was invented. Those targets remain open requirements in this report, not achieved production claims.
