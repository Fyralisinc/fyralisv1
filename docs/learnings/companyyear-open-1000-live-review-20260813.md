# CompanyYear post-review open canary: 1,000-signal expert report

Date: 2026-08-13  
Execution: `open-live-reviewer-v6-gpt-5-6-sol-medium-cap1000-20260813`  
Model: `gpt-5.6-sol`, medium reasoning  
Partition: open development data  
Disposition: stopped normally at the exact authorized 1,000-signal boundary; **not qualified for a
larger live run**

## Executive verdict

The run proves that the repaired system is materially safer and more faithful than the paused v4
execution. Exact native author identity worked, all Evidence/Object bindings resolved, duplicates
and non-head revisions were routed safely, rumors did not become Memory, no arbitrary Search result
was superseded, every admitted Proposition retained complete cited Evidence/Object/access closure,
and all runtime/database/artifact invariants closed normally.

It does **not** prove that Fyralis now delivers consistently valuable Proposition compression. The
first 760 signals behaved well. A deterministic grounding error then rejected a compact six-action
answer because ordinary pronouns (`it`/`its`) were classified as unknown Objects. The repair answer
expanded that batch to nineteen record-by-record Propositions. From that point onward, the model
stored 207 of the next 228 routine signals as separate Propositions. Character compression fell
from 55.58:1 before the event to 1.11:1 afterward.

That is the main result of this canary. The failure is narrower and more actionable than “the model
over-saves”: the trusted repair boundary created a bad semantic example, and the subsequent live
behavior strongly suggests that the noisy current Memory then reinforced the pattern. The
pronoun-trigger and action expansion are directly proven from persisted attempts. The later
self-reinforcement is a causal inference from the abrupt, persistent regime change, not a formally
isolated experiment.

| Review dimension | Verdict | Evidence |
|---|---|---|
| Exact 1,000-signal stop and resumable state | Pass | `next_ordinal=1001`, `native_records_read=1000`, `completed_at=null`, run status `partial` |
| Evidence integrity and idempotency | Pass | 1,000 appends, 985 insertions, 15 exact duplicates, zero conflicts |
| Source-native Person identity | Pass for selection authority | 960 exact author references; 976 author bindings by source reference; zero ambiguous/unresolved bindings |
| Access and citation closure | Pass | every Proposition has basis Evidence and Objects bound by its cited Evidence; creation-time access derivation has zero mismatches |
| Lifecycle safety | Pass in this slice | zero replace/retire actions, zero false supersessions, five revision scopes and zero arbitrary targets |
| Rumor and perspective handling | Pass | zero rumor-based Propositions; 7/7 perspective records retained with explicit uncertainty/attribution |
| Eventual hidden-story coverage | Qualified pass | all three stage-0 facts are present after post-runtime oracle opening; only 1/3 was captured on its primary signal |
| Valuable compression | **Fail** | 207 routine Propositions; post-break 90.8% routine retention and 1.11:1 character compression |
| Prompt efficiency | **Fail** | p50 73,144 characters; p95 100,516; max 114,331 against the declared 40k median/60k max targets |
| Formal I11 / production readiness | **No-go** | no completed checkpoint questions, one open partition only, no sealed lane, compression and prompt gates failed |

## 1. Frozen execution identity and proof boundary

The run used a fresh digest-separated execution and database. No v1-v4 failure bundle was resumed.

- Git commit: `a123b272167f66138acf42592bab2b5eb467297b`
- Runtime digest: `a58b1be8b9a30d2d11c6d450b035b0073c0f567de491ab8611b872f672e195c3`
- Configuration digest: `542a5da2ad42aa7584d2da8c948120ae0e7cd27140e1e8aee32d3b0744124e77`
- Corpus digest: `464a09d288b0fe14f9baf2f40eab22fb7e2bce7a7ec4d97d148289e7778f98ce`
- Database identity: `0eb3a70960a23f4143af08cf4a32fda303b839d7465c13c773698b5f9199c875`
- Tenant: `companyyear-northstar-open-open-live-review`
- Retained database: `postgresql:///fyralis_companyyear_a78dabadcf48`
- Runtime receipt digest: `1ba5d9ce66e737debf0ed2f3e18002885565741a0e974ef0dc8ec90e66c6304b`

The pre-launch current-byte gate passed formatting, Ruff, strict mypy, architecture, public
contracts, I0-I10, and all 465 repository tests. The corpus v3 preflight found zero immutable
Evidence identity conflicts and measured the maximum mandatory bootstrap at 29,422 characters,
below the configured 40,000-character Retrieval ceiling.

This is an open-development live-model canary. It is not a sealed qualification, external connector
proof, production activation, or cost claim. Token counts are estimates. `cost_microusd=0` means no
pricing schedule was configured; it does not mean the provider work was free.

## 2. Exact terminal state and artifact integrity

The bounded process exited normally after ordinal 1,000 and did not process ordinal 1,001.

- `state.next_ordinal = 1001`
- `state.counters.native_records_read = 1000`
- `state.completed_at = null` because the 52,047-signal partition is intentionally incomplete
- `run.json.status = partial`
- no failure receipt
- zero running screen, Python, provider, assimilation, reconciliation, or semantic-run work
- 30 GiB filesystem space remained at closeout

The retained live database and the portable export match exactly: 61 tenant tables and 36,764 rows,
with no table-count or row-count differences. Gzip validation and `pg_restore --list` both pass.

| Artifact | Bytes/rows | SHA-256 |
|---|---:|---|
| `state.json` | state cursor | `99341dcb1e853e332edec5cedef1eb94cb5bc8f615ee44e7b91a5cfaa768cf4d` |
| `run.json` | bundle manifest | `68b8160285b7a6c8573b484cf7d862139442503497b3752ef335b1c94b408a56` |
| `analysis.json` | closeout analysis | `59c0068eeb4f6675d03fae3e69d9bf22f3a96aae2438af2b24da9dbec19dbc53` |
| `events.jsonl` | 2,054 events | `b2b4ad6ae1e23003bbb9ff633e353baa71df3415f2680997437f76e2bc751d51` |
| `model-calls.jsonl` | 66 calls | `003966c9f7f846bf496af21c233eb05c11bf07356510473f7fb7af6e16a30eb7` |
| runtime receipt file | 2.1 KiB | `a7ced8e4ba05b6030fc4f64eb3f9161d2a5f2bc0e9b9a5041f886b89986d2692` |
| `tenant-state.jsonl.gz` | 2,871,507 bytes; 36,764 rows | `3b132a1488aa4d5f2649264ca929cfc2de00395a67bf20865473e08a8d3d4d63` |
| `database.dump` | 2,849,943 bytes | `02e371e3e38ba665a45eb3fdc352494cbee36028b2e6c161d07cd23e00a3462a` |

There are no query files because the first 1,000 ordinals contain no scheduled checkpoint
questions. The retained PostgreSQL database and both portable exports remain directly queryable.

## 3. What the system ingested and routed

The 1,000 deliveries covered all 48 source profiles.

| Signal role | Count | Observed handling |
|---|---:|---|
| routine | 957 | 974 total assimilation routes include routine plus semantic special cases |
| duplicate | 15 | exact append replay; no new Evidence and no semantic route |
| revision | 11 | 5 head advances reconciled; 6 historical revisions stored without semantic route |
| perspective conflict | 7 | 7 explicitly qualified Propositions |
| story primary | 3 | hidden only from runtime; used in post-runtime recall analysis |
| story corroboration | 3 | used as basis or corroboration for all three eventual facts |
| story rumor | 3 | no Proposition basis |
| long document | 1 | 13,840 characters compressed into six coherent document Propositions |

The Evidence Ledger recorded 985 immutable Evidence rows: 974 initial heads, 5 head advances, and 6
non-head historical revisions. The other 15 appends were exact duplicates. There were 974
assimilation routes, 5 reconciliation routes, and 21 safe no-route outcomes. All 50 assimilation
batches and all 5 reconciliation admissions settled successfully.

## 4. Identity and Object-grounding quality

The simple source-native identity design worked as intended.

- 960 distinct native author references were added to existing Person Objects.
- 40 repeated mappings were seen again during the same invocation and remained idempotent.
- 976 signal bindings used `(source instance, author namespace, native author locator)` rather
  than a possibly ambiguous display name.
- 2,931 non-author bindings resolved by canonical name.
- zero bindings were ambiguous or unresolved.
- all 228 Propositions have at least one grounded Object; mean 2.98, range 1-5.
- all 679 Proposition/Object links point to Objects bound by that Proposition's own cited Evidence.
  There are zero Person or non-Person grounding gaps.

Twenty-four deliveries did not produce a literal author binding: ten duplicate deliveries, five
routine records without a textual author surface, and the nine story primary/corroboration/rumor
records. This is the correct fail-safe behavior. A native locator registers identity, but Fyralis
does not manufacture an Evidence mention when the source text contains no author surface.

This proves Person selection authority, not actor-role entailment. A citation that binds Alice can
authorize the Person Alice in a generated claim; it does not yet prove that the cited text entails
that Alice approved, owned, or performed the stated action.

## 5. Proposition topology and lifecycle behavior

The run produced:

- 228 `remember` actions / 228 Propositions;
- 1 `support` action;
- 0 `replace` actions;
- 0 `retire` actions;
- 21 Memory commits;
- 229 basis links and 1 corroboration link;
- 679 Proposition/Object links;
- 0 exact normalized-meaning duplicates;
- 0 supersession links and 0 retirement records.

Every Proposition has at least one basis Evidence link. Only two Propositions have more than one
Evidence link. Creation-time access derivation matches the union of the action's cited Evidence in
all 228 cases. The one later apparent access difference is legitimate: a public Proposition later
received restricted executive corroboration; its original public basis remains intact. There is no
public Proposition whose creation depends only on restricted Evidence.

Five revision head advances created five reconciliation scopes. None had a current directly
affected predecessor Proposition, so reconciliation issued zero lifecycle targets and made five
new current memories rather than speculatively replacing a merely similar Search result. The six
late non-head revisions made no semantic call. This is the conservative behavior intended by the
authority repair.

## 6. Semantic quality by special case

### Uncertainty, rumor, and conflicting perspectives

All seven explicit perspective-conflict records became qualified, source-attributed Propositions
such as “considered ... potentially blocked” and “no accountable owner had confirmed the risk.”
None became an unqualified company fact. All three rumor records remained Evidence only.

Across all 228 meanings, 223 contain an explicit date anchor. Eighty-six contain an explicit
qualification marker such as unverified, unconfirmed, provisional, tentative, partial draft,
without asserting root cause, or narrower public statement. This is good linguistic fidelity, but
the count is descriptive rather than an entailment score.

### Long document

The 13,840-character plan yielded six reusable document-level Propositions covering ownership and
economics, staged operating rationale, completion criteria, risk thresholds, milestones, and named
follow-up assignments. The document itself therefore achieved useful coherent compression.

The first model answer actually proposed six actions total for the document batch, including a
separate story fact. Admission rejected it on `unknown_object[it]`; the repaired answer emitted
seven. The extra split was not catastrophic here, but it was the first evidence that the pronoun
grounder could turn a valid compressed answer into a larger repaired one.

### Hidden story facts, opened only after runtime

The first 1,000 signals contain three stage-0 oracle facts and three expected corroboration
no-changes. No oracle data entered runtime or provider prompts. Post-runtime inspection found all
three facts in current Memory:

1. Product `8A6F7B` architecture migration proposal, January 6, tracked value 41.
2. Customer `477E74` proposed for discovery, January 20, tracked value 20.
3. Customer `6DE6AF` proposed for discovery, January 27, tracked value 27.

Immediate primary-signal capture was only 1/3. The Product fact was first remembered from its
corroboration. The Customer `477E74` fact was remembered later using both searched primary and
corroborating Evidence as basis. Customer `6DE6AF` was remembered from its primary and later gained
the run's only explicit `corroborates` link. Thus eventual fact recall is 3/3 and all corroborating
Evidence is connected, but initial primary recall is weak and topology is inconsistent.

No official checkpoint score exists because no checkpoint falls inside the authorized 1,000
ordinals. The checkpoint scorer also requires normalized text equality, while live Propositions
use faithful paraphrases such as “had” instead of oracle “has” and natural-language dates instead
of ISO dates. This report therefore does not fabricate a formal checkpoint pass from a semantic
manual match.

## 7. The compression failure: exact causal reconstruction

### Before the break

Before signal ordinal 761, the run processed 729 routine signals and remembered **zero** of them.
The fifteen existing Propositions were high-value items: qualified perspectives, document
synthesis, story facts, and revision corrections. Evidence-to-Proposition character compression
was 55.58:1.

### The triggering batch

The batch beginning with Evidence sequence 750 / signal ordinal 761 contained nineteen routine
records and one perspective record. The model's first finalization proposed six actions:

- four selected durable observations; and
- two multi-Evidence conflict summaries that combined related, contradictory project states.

That answer demonstrated the desired behavior: omit low-value triggers and compress multiple
sources into reusable understanding. Trusted Admission rejected the entire answer with
`unknown_object[its]`. The failing tokens were ordinary coreferential pronouns in phrases such as
“described its delivery date,” “while its owner remained unresolved,” and “Project ...'s state.”

The repair answer removed those pronouns by emitting one near-verbatim Proposition for nineteen of
the twenty inputs. Action count expanded from 6 to 19, the two cross-source conflict syntheses were
lost, and per-record operational metrics and source-template boilerplate entered current Memory.

### After the break

From ordinal 761 through 1,000:

- 228 routine signals arrived;
- 207 routine Propositions were created: 90.8% retention;
- 213 total Propositions were created from 236 new Evidence rows;
- source Evidence contained 60,158 characters;
- new Proposition text contained 54,001 characters;
- compression collapsed to 1.11:1.

The next ten write-producing assimilation batches remembered 17-20 items each. Many Propositions
are faithful but not valuable compression: they preserve one source's date, project, customer,
vendor, operational metric, and recurring source-template caveat in roughly as many characters as
the Evidence itself. Project `BC87A6` alone appears in fifteen current Propositions; projects
`6C4D8A`, `9CDDC4`, and `B97F4E` appear in 13, 12, and 12 respectively.

The overall routine retention rate is 207/957 = 21.6%, which superficially passes the predeclared
25% global threshold. That aggregate is misleading: it averages a healthy 0/729 regime with a
failed 207/228 regime. Windowed/regime-aware measurement is mandatory for the next canary.

### Attribution of failure

Four of 55 semantic runs repaired, and all four repair diagnostics were the same deterministic
class: `unknown_object[it]` once and `unknown_object[its]` three times. Provider transport succeeded
66/66 times. Therefore:

- the pronoun classification is a deterministic system/admission defect;
- the 6-to-19 expansion is a directly observed repair-quality failure;
- persistent near-total retention in later batches is a model/policy outcome likely reinforced by
  the newly visible noisy Memory; and
- it would be incorrect either to blame the provider alone or to change lifecycle/identity code.

## 8. Retrieval and prompt economics

The run made 66 physical calls: 59 finalization responses and 7 Search responses. All succeeded;
there were no timeouts or provider errors. Fifty-five semantic runs completed, with 34 no-change
outcomes and 21 commits.

| Prompt statistic | Characters |
|---|---:|
| minimum | 32,634 |
| p50 | 73,144 |
| p95 | 100,516 |
| maximum | 114,331 |
| mean | 68,746 |

Finalization p50 was 74,405 characters and Search p50 was 66,426. The declared efficiency targets
were p50 <= 40,000 and maximum <= 60,000, so both failed materially.

Prompt character composition across all calls:

| Component | Characters | Share |
|---|---:|---:|
| visible Evidence | 1,623,716 | 35.8% |
| Objects and sources | 1,249,883 | 27.5% |
| instructions | 451,176 | 9.9% |
| current Propositions | 397,934 | 8.8% |
| Retrieval metadata | 382,880 | 8.4% |
| Search history | 167,173 | 3.7% |
| provider wrapper | 117,282 | 2.6% |
| triggers | 75,261 | 1.7% |

The 40,000-character bootstrap setting bounds Retrieval context, not the complete rendered provider
request. Objects/source descriptions, protocol instructions, metadata, history, and wrapper text
add substantial overhead. Search history reached 45,430 characters in one call. A next-run budget
must apply to the final rendered request, not only the Retrieval bundle.

Estimated usage was 1,134,341 input tokens and 25,138 output tokens, with 1,198,896 milliseconds of
aggregate provider latency. The end-to-end run lasted about 22 minutes 34 seconds. Ingestion itself
was healthy: median 56.7 ms per signal, p95 64.8 ms; provider/semantic drains dominated wall time.

## 9. What is proven, injectable, and still unproven

### Proven by this live slice

- exact source-native author selection across many aliases and same-name Persons;
- action-local Object closure for all admitted Propositions;
- access derivation and later restricted corroboration without public-fact contamination;
- Evidence replay, duplicate, head-advance, and historical-revision routing;
- no Search-derived lifecycle mutation during assimilation;
- safe rumor abstention and qualified perspective retention;
- Proposition-first/Search paths can recover missed primary Evidence;
- normal exact-bound closeout with portable and live-database equality.

### Not proven

- semantic entailment beyond Object grounding;
- consistent primary-signal recall;
- stable valuable compression under accumulated Memory;
- safe automatic subsumption of noisy current Propositions;
- question answering at a completed CompanyYear checkpoint;
- sealed-corpus behavior, robustness variants, external connector behavior, or production operation;
- prompt latency/cost acceptability at larger horizons.

## 10. Required next actions before another live signal

The smallest justified sequence is:

1. **Fix the deterministic pronoun false positive.** Closed-class coreferential pronouns (`it`,
   `its`, `they`, `their`, etc.) must not be treated as unknown canonical Object mentions. Preserve
   rejection of unknown proper names and preserve action-local Person identity authorization.
2. **Add the exact repair regression.** Replay the persisted compact six-action shape and prove it
   admits without repair. Also prove an actual unknown named Object still fails and that Person
   smuggling remains rejected.
3. **Measure repair semantic drift.** Persist/score action count, cited-trigger coverage, and
   compression before versus after every repair. A repair is not a neutral retry.
4. **Add windowed compression gates.** At minimum report routine-retention and character-compression
   rates per assimilation window. Abort a canary when consecutive windows enter the observed
   record-copy regime, even if the global average remains under threshold.
5. **Budget the complete rendered prompt.** Reduce repeated Object/source and Search-history text,
   then enforce p50/max targets on `rendered_prompt_characters`, not on Retrieval content alone.
6. **Run provider-free proof first.** Full focused grounding/repair/compression tests, then the full
   repository gate. Do not change identity, lifecycle, or automatic subsumption semantics to solve
   this problem.
7. **If and only if those gates pass, ask for a new capped live authorization.** Use a fresh database
   and digest-separated bundle. Do not resume this run across changed runtime bytes. Do not open the
   sealed partition or expand beyond 1,000 without a separate decision.

Automatic synthesis/subsumption is still the wrong immediate fix. The first rejected live answer
already showed that the model can form compact multi-Evidence propositions. The shortest path is to
stop the trusted admission/repair layer from destroying that output, then remeasure.

## 11. Final recommendation to an expert reviewer

Accept the run as strong evidence for the system's canonical safety, identity binding, access
closure, replay behavior, and conservative lifecycle authority. Reject any claim that the core
Proposition-compression offering is qualified. The live data reveal a specific systemic mechanism
that converts valid synthesis into record copying, plus an independent whole-prompt efficiency
problem. Both must be fixed and requalified before spending on a larger CompanyYear horizon.
