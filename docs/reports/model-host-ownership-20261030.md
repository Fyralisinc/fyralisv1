# Model reasoning and host bookkeeping — 2026-10-30

Status: implementation complete in the isolated local candidate; the 214-case partitioned gate passed; final prompt-consistency proof is recorded separately.
This is not a merge into the main chat's checkout or a new live-model qualification.

## Requirement and source custody

The model chooses meaning, relevance, support, targets and intent. The host owns immutable
identities, exact issued versions, publication receipts, command reservations, pagination,
serialization and presentation of already grounded structured claims. A committed capability is
not proof of availability, permission, successful execution or a scientific conclusion.

Source: the dirty working snapshot of `codex/alpen-harness-live-loop-20261024` at
`3bdd37ceb5c26fdd11249e066818440daf4e87d3` in the requests-harness-integration checkout.
The implementation is in `codex/model-host-ownership-20261030`, an independent local snapshot
with baseline `0822a1a`. It is not ancestry-equivalent to the source branch. Initial Git worktree
and shared-clone setup stalled on local dataless Git metadata/objects; owned setup processes were
stopped and no original files were restored, overwritten or discarded. The exact incoming file
manifest is retained in `artifacts/model-host-ownership-20261030/incoming.json`.

No company APIs, paid inference, original Alpen continuation, frozen-runtime modification,
allowance/budget reset or pause change is part of this work. Tests create small owned fixtures,
not copies or migrations of original Alpen databases.

## Requirement → affected paths → replacement

| Requirement | Existing producers and consumers | Implemented ownership |
| --- | --- | --- |
| Do not ask the model to redeclare a committed publication | Shared Learning tool contracts, effect decoder, native question submit, completion and replay | Fresh authored reviews offer only `retained`/`not_supported`. Once publication commits, the returned effect schema omits the review. `CapabilityReview.from_committed` binds the exact saved writes and scoped assessment anchors. Full definitions/grounding remain immutable; publication never certifies readiness. |
| Select a capability without reconstructing its metadata | Capability operation schema, per-pass Learning handles, normalization, canonical publisher | Existing records use issued `C` selectors carrying one exact ID/version. Operation-specific inputs bind provider/version from that selected record. Flat canonical inputs remain historical readers. The host derives a seed/principal-scoped command identity from exact authored input; an exact retry reuses its receipt. |
| Do not repeat the fixed request target | Native request assessment schema/decoder and canonical request validator | The existing `CapabilityNeed` owns one shared issued-target policy. The author supplies assessment meaning and unresolved conditions; the host supplies the reference. Explicit legacy stale references still reject. No database-latest substitution occurs. |
| Select execution/authority without rebuilding binding tuples | Goal Next schema/decoder, current Goal writer and canonical admission | Stable issued `X` choices bind exact capability/binding versions. A selected authority binds its declared scope. Unissued choices and stale canonical inputs remain rejected. This proposes work; it does not authorize execution. |
| Read an advertised source without reconstructing cursors or acquisition state | Goal source leads, native reader/Search, shared and standalone Learning readers, Goal/Person/identity review readers, canonical source/history paging | An unloaded advertised Goal original routes through the existing exact journaled Search and existing allowance. It returns the acquired context plus source page. Exhausted acquisition preserves an explicit gap. Omitted cursors continue existing progress; explicit offsets retain replay. Canonical membership, source visibility and authorization remain mandatory. |
| Supply structured support once | Goal Next/Outcome authoring, trusted writer provenance, runtime admission and public release | Current Next v15 and Outcome v2 compile their own authored claims with their selected sources before citation checks. Outcome reuses the existing five-part renderer for execution, effects, limits and review; current release uses those admitted segments and preserves additional qualifications. Legacy rendering stays versioned. Unsupported extra prose is not given invented citations. |
| Record delivery without pretending it proves reasoning | Goal Gap/Next inquiry schema/decoders and existing inquiry admission | The host binds delivered inquiry IDs. The model still compares candidates and chooses reuse or explains novelty. Delivery is explicitly not semantic review; duplicate-inquiry and authority checks remain. |
| Stop Work authors from manufacturing machine commands and receipts | Work authored schema/compiler, WorkFrame, runner, dispatcher and durable recovery | The author selects an issued tool and supplies structured arguments. The host supplies command identity, serialization, declared handoff values and qualified completion receipts. Current completion predicates, source dependencies, authority and uncertain-write reconciliation remain. |

Scientific structured single/batch adapters were inspected. They do not offer the shared
capability-publication tool or a second authored publication-receipt contract. Their canonical
scientific output and historical decoding remain. Standalone native completion still uses the
same native question owner; its source/history wrappers now preserve implicit cursor semantics.

## Removed, preserved and versioned

Removed from fresh authoring: publication command IDs, the flat capability metadata alternative,
copied published-review status/IDs/versions, fixed request capability metadata, Next binding
tuples/authority scope, echoed inquiry delivery lists, required cursor arithmetic, Work command
IDs/tool-version objects/JSON-in-JSON arguments/completion receipt lists, and host-supplied handoff
leaf values. No cache framework, registry, reviewer, service, feature flag, migration or frontend
was added. The stored scientific contract remains v50; current scientific instructions are v73.

Preserved: canonical records and historical readers, original traces, current permission/version
and State support checks, source scopes, Goal/inquiry comparisons, publication transactions,
rollback, completion receipts, replay, fixed budgets and pauses. Historical canonical command IDs
round-trip byte-for-byte. Saved model trace JSON is unchanged; qualification explicitly projects
its old bookkeeping out of fresh authoring. Expected creation identities derive from the durable
publication identity, while every other expected capability field is still compared exactly.

Compatibility ownership remains with the existing wire, Goal and qualification maintainers.
Retire old readers only after inventorying retained frozen/pending consumers and proving their
historical current-authorized replay; never rewrite original evidence to retire a decoder.
The saved-trace test adapter is qualification-only and remains until its historical fixture
consumers have an explicit replacement. There is no dual production writer.

## Executed proof and investigation lessons

Focused development checks passed the actual SDK Learning → capability → Gap → Next → fresh-process
cold replay, including source pressure and revoked/restored support. Semantic-only publication and
an exact publication retry produced one canonical version, then cold-replayed with providers
forbidden. Separate native correction cases preserve the complete authored program through stale
selection, source-view mistakes, authority withdrawal and transaction rollback. The actual Goal
session/retrieval/journal acquired an advertised unloaded original. Work native transport/runner
checks complete planning, invocation, handoffs and receipt-bound completion with original limits.

Final execution is recorded by the partitioned `test-model-host-ownership` gate receipts below.
It includes the existing two-phase Alpen evidence fixture and the physical-company question →
named human answer → learning → capability revision → reassessment fixture. These are authored,
provider-free decisions, not autonomous model or employee answers.

The implementation audit itself found two important producer/consumer omissions before closeout:

- One standalone source wrapper still supplied offset zero. The first implicit read test looped;
  the owned test process was interrupted and the fixture cleaned up. A retained progress assertion
  now fails on its first repeated page. Both native paths forward the omitted cursor to the same
  canonical reader. A per-component cursor check would not have found this wrapper mismatch.
- Outcome public release independently rebuilt its narrative and dropped additional author prose.
  The new end-to-end test exposed this. One existing five-part projection now owns admission and
  legacy rendering; current v2 release retains the admitted result and additional qualifications.

Legacy scripted inquiry intake also copied IDs from feedback without reading current selected
inquiry content. Its fixture now uses the existing lookup/selection port. The current-view guard
was retained; no Assimilation guard was weakened. Fresh native routing mistakes still receive
actionable feedback and correct successfully. Legacy stale metadata remains a canonical-decoder
negative control, since fresh authors no longer supply those version fields.

The consolidation gate preserves all 53 prior obligations and their required assertions, adds
the non-removable 54th ownership obligation, and records exact witness/input replacements in
`artifacts/model-host-ownership-20261030/consolidation-review.json`. This static inventory is not
proof that tests ran. Final executable receipts and source hashes distinguish those claims.

## Remaining proof and integration boundary

No new real-model run was authorized or performed. Zero live-model repairs, semantic correctness
for unseen company situations, the 2M-token target, production reliability and complete Alpen
latency remain unproven. Correct deterministic bookkeeping reduces avoidable work; it cannot
guarantee error-free model reasoning. The advertised-original path still depends on the existing
acquisition allowance, and completed reads do not establish exhaustive corpus knowledge.

The candidate must be integrated deliberately into the main chat's dirty checkout. It is not
automatically merged. Use the scoped patch and incoming source comparison; preserve any later
independent changes and rerun the affected gate after integration. Original/frozen data were not
fingerprinted exhaustively here; preservation claims are limited to the actions performed,
source comparison and recorded fixture cleanup, not an unexplained assertion of whole-system audit.


## Closeout receipts

The declared gate ran in four disjoint parallel partitions: Core 41/12.42s, Goals 114/129.29s,
Learning 27/77.09s and Inquiry/preservation 32/34.01s. All 214 passed with zero failures, errors or
skips. This complete gate precedes the final prompt-consistency changes: a last consumer inventory
found that older capability instructions/tool descriptions still described copied ID/version
objects, despite the new C-selector schema. Those directions and the nested schema descriptions
now match fresh authoring, and the native actor explicitly checks the actual delivered prompt
and tool description. Final v73 native proof is separately recorded, not retroactively attributed
to the earlier 214-case result. Consolidation/architecture/contracts and 24-module typing pass.

The main source comparison checked 3,399 incoming files: 3,388 still match; 11 changed independently
in the main chat. Overlaps include capability semantic descriptions/guidance, the scientific prompt
version, MCP publication guidance, Makefile, contract snapshot and consolidation manifest. These
changes were not made or reverted here. Main's independent prompt v72 and this candidate's host
ownership work therefore use distinct versions (candidate v73). Integration must retain the main
semantic guidance and guarantee row, union the manifests, and review the three overlapping runtime
files. No snapshot restoration or whole-file overwrite is appropriate.

The main active branch remains `codex/alpen-harness-live-loop-20261024`. The aborted worktree setup
left a `codex/model-host-ownership-20261030` branch reference in its common Git repository pointing
to the original 3bdd37c base. That reference is not the independent implementation commit. Use the
explicit independent checkout and scoped patch; no source branch/ref is deleted during closeout.

Records changed: this report, its implementation plan, Current, Journey, Decisions and Learnings.
TODO has no new agreed postponement/status transition, so it is deliberately unchanged. Legacy
reader cleanup ownership and its exact retirement gate are recorded above rather than presented
as an invented authorization to resume, migrate or delete data.

Final v73 proof: 15 affected checks passed in 15.73s, followed by 3 native publication/retry/Goal/cold checks in 15.91s after line wrapping. Exact final runtime hashes have zero drift. Scoped Ruff has zero new diagnostics; eight inherited diagnostics remain unchanged. All 30 explicitly receipted owned fixtures are absent; preexisting catalog OIDs have zero drift. Free space is 10387709952 bytes. No owned company-data copy remains. These checks do not constitute full original-data fingerprints or production qualification.
