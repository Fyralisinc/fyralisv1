# Question State retrieval: core investigation and first correction

Date: 2026-09-27. Authorized investigation and implementation; full Alpen writer
and heartbeat remain paused. No live model or embedding calls. Frozen v135 runtime,
database contents, failed statuses and historical receipts are preserved.

## Finding

The demonstrated failure is a mismatch between candidate recall, ranking and
delivery. The reader admitted weak matches, discarded useful ranking while packing
the context, and could not refresh lexical State during a question's follow-up
Search. Increasing the packet covered missing constraints by carrying much more
noise. Reducing its limit alone dropped relevant dimensions.

The smallest correction is a small ranked packet of complete supported facts,
using existing Object references as relevance hints, followed by targeted State
and Evidence Search when the question needs more. A new dependency ontology is not
required for the defects demonstrated here. This does not establish that existing
Object references capture every semantic dependency.

## Investigation, layer by layer

### 1. Stored meaning and identity precede retrieval

The nine-batch audit established 194 authorized active State entries from 220
versions, plus 43 Goal versions. Some ecosystem facts and inferred Goals were never
proposed during assimilation. No selector can recover them as State; Evidence
Search remains necessary. Product names oshi/Kochi/Koshi are not proven equivalent.
This implementation neither infers nor commits that equivalence.

Some necessary qualifications already occur in the same State statement. Others
are separate dimensions on the same Object, or reference another Object. The core
must preserve those statements and use their existing support/reference links
before assuming that a new fact-to-fact graph is necessary.

### 2. Lexical admission was too permissive

The old query ORed almost every question token using PostgreSQL's `simple`
configuration. Words such as `does`, `it`, `from`, `with` and `are` became matches.
For the Cumberland question this produced 129 delivered entries; for reth, 108.
English normalization reduces these function-word matches and handles inflections,
but it still finds common content words. In the corpus, `work` matched 41 entries,
`plan` 33 and `transact` 29. English normalization alone is insufficient.

Issue keys were split: STR-4220 became `str | 4220`. The generic `str` token matched
31 entries. The active helper now preserves a complete alphanumeric issue key
before tsquery construction; regressions distinguish OPS-742 from OPS-743/7420.

Object canonical names and visible aliases were included in every owner's candidate
text. Thus naming a company could admit many unrelated company dimensions. This
remains a recall signal, but exact authorized subject hints now prioritize the
question's neighborhood during selection. Names do not become hard filters.

### 3. Delivery discarded entry ranking

The SQL produced ranked rows, but the reader grouped them by Object and delivered
one entry from each Object before returning a second entry from a stronger match.
Under a small budget, a weak fact on another Object could precede a critical second
dimension on Cumberland or STR-4220. The new reader packs individual authorized
entries in ranked order. Same-owner constraints can occupy several slots.

The old candidate SQL limit also depended on the requested delivery limit. Asking
for a small packet changed which rows could be considered before authorization.
The new recall pool has a fixed existing-bound ceiling of 1,024 candidate rows;
delivery separately controls Objects, entries and characters. This is still bounded
recall, not proof of arbitrary corpus completeness or access-independent recall.

### 4. Existing references were underused

The candidate query now includes entries whose grounded Object IDs reference an
explicitly named authorized Object. Whole-name and complete issue-key matches are
soft priorities, together with owner/reference matches. This can retrieve a relevant
companion on another owner without demanding word overlap in its statement.

Authorization and frozen membership precede the delivered names and omission
metadata. Statements and their full support pointers are retained; a character
limit skips a whole entry rather than cutting its qualification away.

Overlapping names use the longest occurrence. A question mentioning Alpen Labs
does not automatically count its substring Alpen as a second subject. Independently
mentioned shorter names and true alias collisions remain. The question seed helper
also stops inferring oshi merely because it is a substring of Koshi.

### 5. Follow-up Search had a workflow gap

The ordinary question path refreshed State only when embeddings were enabled.
Without embeddings, the model could ask Search for more Evidence but received no
new lexical State. The new path always refreshes State for QUESTION Search, and
counts lexical entries in discovery progress. It preserves the selection-truncated
flag when merging results.

Initial ordinary question State now defaults to 20 Objects / 32 entries / 20,000
statement-and-dimension characters. An ordinary targeted follow-up Search uses
the already supported larger allowance: 128 / 256 / 100,000. These are separate
delivery stages; an initial small context does not silently constrain subsequent
State exploration. Several follow-up questions can accumulate more context, so
these allowances are not a new aggregate provider-envelope guarantee.

The existing native `focused`/`expanded` option belongs to the State assimilation
protocol, not ordinary QUESTION. A proposed native-question test correctly failed
preflight on that scope mismatch. The implementation uses the existing ordinary
question Search tool; no new protocol or native-question scope was introduced.

## Ablations and rejected approach

The artifact bundle preserves the old search method, corpus attribution, cap-only,
English-only and ranking experiments. A strict named-subject filter produced very
small packets, but would exclude valid comparison partners and dependencies outside
that subject. It was discarded. This follows DEC-20260907-289/290: natural-language
names and seeds express orientation, never exhaustive scope.

`candidate-probes.json` records that discarded strict experiment. It is not the
qualified final implementation. `qualification-final.json` records the chosen
soft-priority implementation. No Alpen-specific names or expected entry IDs are
embedded in runtime ranking. The qualification runner's expected IDs are assertions
on source-reviewed facts, never inputs to Search.

## Executed read-only result

Same frozen first-nine snapshot and original question text:

| Question topic | Old default entries | New initial entries |
|---|---:|---:|
| Ecosystem partnerships | 114 | 32 |
| Koshi product/readiness | 79 | 28 |
| Cumberland liquidation prerequisites | 129 | 30 |
| Bridge liquidity | 45 | 30 |
| Engineering knowledge sharing | 59 | 31 |
| Pikachu restart | 111 | 26 |
| reth startup failure | 108 | 28 |
| STR-4220 | 134 | 25 |
| **Total** | **779** | **230** |

This is 70.5% fewer delivered State entries, not a measured 70.5% token or latency
reduction. The smaller packets recover the four required fact slots missed by the
old small-budget reader: Cumberland settlement and liquidity float, Pikachu's
destructive reclamation prerequisite, and STR-4220 architecture.

All required entry IDs appear for six audited questions and six untouched
paraphrases: 32 required case/fact checks, including repeated facts across cases.
The other two original questions are diagnostics only: ecosystem/identity
completeness is not certified by their empty expected-ID sets. Two unrelated
negative queries return no State. All 16 probes repeat exactly.

The latest original-question SQL readbacks take about 0.23–0.50 seconds. This is
local reader latency, not provider or end-to-end answer latency. Connections enforce
read-only transactions. Canonical counts remain Evidence 26,351 / State versions
220 / Goal versions 43 before and after.

## Verification and proof boundary

- 150 relevant PostgreSQL/runtime/Learning/embedding/provider regression checks
  passed, with two known failing tests deselected after baseline reproduction.
- Final changed-path pass: 15 checks, including all eight new core cases. A real
  ordinary question Search discovers State without embeddings. A 40-entry case
  proves the initial 32-entry allowance can widen on follow-up. Both complete
  source-supported answers and replay without another provider call or repair.
- Private support/frozen membership, inflection, exact identifiers, overlapping
  names, alias collisions, full support and cross-owner grounded companions pass.
- Scoped Ruff, three-source mypy and public contract snapshot pass.
- Architecture checker reports 11 pre-existing import violations in unchanged
  app/provider files; no new selection-module violation.

The two existing failures were reproduced using the captured pre-change reader and
old query helper without undoing the worktree: one expects old legal-review Evidence
to be absent from an assimilation bootstrap where it is already present; another
expects a Learning source read above 8,000 characters when it returns exactly 8,000.
They were not edited to mask failures. See `verification.json` for exact test names.

This is provider-free runtime behavior and bounded frozen-corpus coverage proof.
It is not live answer quality, autonomous synthesis, general paraphrase coverage,
perfect broad-query relevance, semantic relationship completeness, or full-data
qualification. Some broad packets still include unrelated State. The optional
embedding algorithm/ranker was not redesigned or semantically qualified here.

## Lifecycle and consumers

Added a pure authorized-name/issue-key relevance helper, eight regression cases,
a read-only qualification runner, report and proof artifacts. Modified the existing
State search query/packing/defaults, QUESTION initial/seed/follow-up wiring and
merged truncation metadata. Removed the active lexical reader's Object round-robin
and the embedding-only gate for QUESTION State follow-up.

The store protocol and implementation defaults agree. Initial QUESTION, ordinary
Search, source hydration/exposure, progress and completed replay were checked.
Scientific Learning shares the atomic-key helper; its explicit budgets and authority
remain. Optional embedding discovery retains its algorithm and uses the requested
delivery limits. Assimilation's distinct orientation/round-robin paths remain.

No schemas, migrations, persisted graph, service, configuration flag, model stage,
prompt version or public tool schema changed. No temporary dual implementation.
Frozen historical readers, source receipts, rejected ablation and unrelated user
changes are preserved. The full-run stop remains in force.

The next quality gate is source-first real answer evaluation on this reader,
especially broad comparisons and separately owned dependencies. Live continuation
and further model calls require respecting the existing stop instruction. Missing
assimilation facts, uncertain identity equivalence and company Goal visibility
remain separate evidenced issues; this correction does not close those gates.

## Small live answer gate, 2026-09-27

The user authorized one small live test and then continuation of the Alpen run.
On an isolated clone of the nine-batch database, the actual Question Answering
service answered a Cumberland settlement question with GPT-6 Sol/high in one
provider call, no repairs and no follow-up Search. Source review found the
important distinctions intact: Cumberland's ordinary T+1 practice was not
presented as an agreed Alpen term; faster settlement was conditional on
fronting Bitcoin liquidity while the slower bridge completes; the liquidity
float, counterparty/onboarding, credit and final settlement terms remained
unconfirmed. Each factual segment cited the June 22/24 source sections. Exact
answer replay needed no further model call. Original and clone counts remained
26,351 Evidence, 220 State versions, 43 Goal versions and 164 published routes.

The full ask/replay took 298.52 seconds, while the model process took 38.58
seconds and reported 28,800 input/1,892 output tokens (1,034 reasoning output).
The difference was dominated by the application's repeated coverage queries on
the full corpus; the semantic gate passes, but latency is an open performance
issue. This one question does not qualify broad retrieval, omitted assimilation
facts or the remaining 1,304 batches. The full answer and receipts are preserved
under `/Users/rachinkalakheti/fyralis-company-trial-alpen/question-retrieval-live-20260927-01`.

## Artifacts

- `artifacts/question-state-retrieval-core-20260927/qualification-final.json`
- `artifacts/question-state-retrieval-core-20260927/verification.json`
- Original audit: `docs/reports/alpen-first-nine-semantic-audit-20260927.md`
- Plan: `docs/plans/fyralis-v1-question-state-retrieval-core-20260927.md`
