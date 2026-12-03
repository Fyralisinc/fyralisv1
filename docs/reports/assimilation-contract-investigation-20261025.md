# Why assimilation still fails — 2026-10-25

The earlier audits were incomplete. They established useful rejection, selected correction,
publication and recovery properties, but did not establish one coherent assimilation interaction
across every current input/mutation path and Alpen's accumulated history. The most recent run
contains both a real model interpretation error and implementation/design defects that make
ordinary work fragile and expensive. Calling those remaining failures simply model mistakes
would misclassify the evidence.

This investigation is read-only with respect to the application. The human-stopped qualification
remains stopped. No model/company call, database replay/write, copy, runtime promotion, budget
increase or pause change is part of this work. Pure in-memory probes and investigative records
are the only additions. The inspected current runtime files match the frozen runtime that failed.

## Actual latest assimilation trajectory

Thirty delivered Evidence bodies total 6,798 characters. The rendered author prompt contains
211,211 characters, including the existing company context, identity cards and schemas. Thirty
Goals appear in both the main Goal projection and the participation projection; the latter supplies
173 basis references. This measures repeated representation and input cost. It does not isolate a
cognitive cause of the model's interpretation error.

The model performed two Searches/eight questions, Goal lookup and Object lookup. Its first proposal
contained ten State answers across five Object rows, one Goal revision, and four identity source
cards/five identity proposals over the thirty routes. Native staging returned `settled:true` after
249.347 seconds. Mechanical acceptance did not mean semantic approval or publication.

The candidate preserved useful State but incorrectly connected an Alpen miner `max_fee` signoff to
an existing EE user-fee Goal. The Goal description already distinguished the economic/user-fee
scope. Basis handles and thread identifiers were available, but no exact Goal-basis original was
read. Thus the failure includes ignored available scope and an unperformed evidence comparison;
it is not solely an omitted-source-delivery problem.

The model then self-amended. It supplied `draft_digest` where amendment expects `digest`, receiving
a generic unknown-field rejection. A second amendment used the right key but inserted `null` into
an identity-proposal list instead of explicitly removing the entry. That amendment was still
outstanding at the 600-second timeout; canonical rejection arrived during shutdown. No independent
participation reviewer ran and nothing from this intake was canonically published. This run neither
proves nor disproves the new v12 reviewer's fresh semantic behavior.

Outstanding tool intervals account for at least 489.728 seconds, 81.62% of the contact deadline.
These intervals include host/transport/scheduling. They are not SQL timings. One call is charged
with unknown token usage; the three unspent intake contacts were held and later closed on the
human's stop. The accounting repair worked. It does not establish successful assimilation.

## Root causes at the affected abstraction levels

| Level | Evidenced defect | Why earlier hardening did not close it |
| --- | --- | --- |
| Model-facing protocol and decoder | Initial staging expands compact native input; amendment submits patched input without that expansion. The same compact new State row passes stage/restage but fails as a whole-row amendment. | Codec tests and selected amendment tests did not establish conformance across every mutation producer. This is an active implementation bug, not a semantic mistake. |
| Tool contract enforcement | `WithJsonSchema` advertises nested schemas on `dict[str, Any]`; strict interception checks outer keys. Wrong nested fields can reach callbacks instead of receiving schema/path feedback at the gateway. | Tests separately validated the JSON Schema and tested outer SDK rejection. They did not prove nested enforcement through the real registered boundary. |
| Protocol consistency | A settled response returns `draft_digest`, while amendment accepts `digest`; pending repair uses `repair_digest`. Legacy belief/candidate `null` removes a row, whereas generic path `value:null` stores null and needs `remove:true` for deletion. | Each dialect can be internally legal. Their combined affordance is unnecessarily easy to misuse. The latest mistakes were expressible correctly; neither blanket null normalization nor accepting arbitrary authority aliases is justified. |
| Semantic evidence obligation | Author-added Person links to existing Goals need not read/compare the actual Goal basis. Prior support may be inherited while citing only the new role fragment. Reviewer-demanded links have stronger paired-source obligations. | Making the basis and parent references available fixed acquisition availability. It did not ensure the missing comparison occurred. Correct identity and a real role quote do not establish participation in this pursuit. |
| Correction expressivity | Post-review selected-target correction can replace or append Goal rows but cannot directly withdraw an unsupported optional Goal proposal. Its prompt explicitly requests full repair for that case. The original author path already supports removal. | This is an intentional older design restriction that was not reconciled with the newer minimal-correction requirement. Full regeneration remains a normal, advertised escape for a local negative correction. |
| Execution cost | Stage repeatedly obtains current turns, rehydrates context, rehearses canonical writers in a rollback transaction, reconstructs the session and can validate again. Malformed-result feedback can incur this work too. | Small/injected native proofs and physical-contact feasibility do not bound accumulated-history context/SQL work. The supposedly short preview was not qualified at the data shape that took 249 seconds. |
| Durable draft recovery | A later rejected edit leaves the valid draft in memory, but the native checkpoint records the latest payload/feedback rather than distinct last-settled and pending candidates. Cold restore starts from the invalid candidate. | In-memory preservation and saved error recovery were tested without proving explicit custody of both draft states across this transition. The prior draft survives in event receipts; this is not evidence that canonical company knowledge was deleted. |
| Verification method | Selected fixtures script correct source judgments and legal tool grammar; entry-point inventories check registration, not all schema/transition combinations or realistic cost. One earlier semantic fixture also encoded the wrong fee-pursuit relation. | A passing boundary inventory was treated as stronger closure than it supplied. These proofs do not establish fresh model meaning, first-attempt completion or lower production repair incidence. |

The compact amendment mismatch is independently reproduced with the actual native expander,
`StateReviewSession`, and canonical parser: stage succeeds, amendment rejects missing canonical
fields, and full restage of the identical compact meaning succeeds. It was not the observed terminal
failure in the last run, but it is an uncovered active path that could cause a subsequent failure.

The withdrawal finding is also bounded: an unchanged metadata revision can pass pure replacement
and transition checks. That is not a proof of full native publication, and generating an unnecessary
revision is not the intended local withdrawal. No claim that every truthful replacement is impossible
is required to establish the missing pending-row removal operation.

## Existing paths inspected and responsibilities retained

| Boundary | Existing owners and evidence | Finding / retained obligation |
| --- | --- | --- |
| Source membership and delivery | Linked source reassessment, batch routes, saved actual request | All thirty original bodies and lineage were delivered. No source-normalization root cause was demonstrated. Parent-scope acquisition is distinct from fragment delivery. |
| Entry and admission | `run_current.py`, source trial, composition, feedback/outcome intake, ingest workers, operator qualifiers | Nineteen callsites inventoried. Shared atomic/native, ordinary, rebased and legacy routes have different contracts. The current failed run used the selected repaired atomic/staging path. |
| Identity and local references | Shared batch session, native wire, identity decoders and canonical admission | Keep source-qualified creation references, exact native identity authority and atomicity. The bad null identity element is invalid; decode it cheaply before rebuilding company context. |
| Context and reads | `_BatchSession.request/turn`, native preview, Search replay, Goal lookup, EvidenceNavigation | Preserve current read authorization and frozen membership. Repeated representation/hydration and optional missing scope reads are different problems. |
| Initial stage and every amendment | `CodexCliProvider.propose_atomic_joint_batch`, StateReviewSession, native expansion and path replacements | One legal semantic operation must have consistent encoding across stage, amendment, correction and cold recovery. Cheap envelope/target checks must precede expensive validation. |
| Independent review | Goal participation v12, authorized acquisition, acknowledgment/input digest | Retain independent source judgment, exact quotes and final-input binding. The latest live run did not reach this boundary. Do not mark it freshly qualified. |
| Selected semantic correction | `native_joint_repair`, target schema/application and target prompt | Reuse the existing amendment core for explicitly selected replacement/addition/removal; do not add a second repair framework or invent new company intent. |
| Publication | Rollback preview, canonical preflight/conversation, final atomic commit | Invalid drafts must not publish. Commit-time authorization, concurrency and identity fences remain necessary; deleting them is not a latency fix. |
| Custody and restart | StateReviewSession checkpoint, shared batch recovery JSON/session store, event receipts | Preserve both the last settled payload and latest rejected intent explicitly; no old approval becomes current authority. Cold recovery must revalidate. |
| Resource and stop behavior | ConversationBudget, accounted transport, MCP callback settlement and human stop receipt | Unknown use remains charged; no automatic retry/top-up. A contact bound and token admission threshold do not establish wall-time or in-flight token bounds. |
| Completed replay | Saved final receipt and authorized native read path | Keep zero-provider saved replay and revoked-input denial separate from pending recovery. No replay was run against the human-stopped qualification during this investigation. |

See the detailed [entry-point/schema/resource audit](../../artifacts/assimilation-contract-investigation-20261025/entrypoints-resources-and-schema.md)
and [source adjudication](../../artifacts/system-contract-live-20261025/semantic-batch-audit.json).
September's latency experiments and local-repair decisions were reviewed as historical evidence.
Their smaller data shapes and different interaction protocols do not establish today's bottleneck.

## Smallest repair sequence and completion gates

These are proposed changes, not implemented fixes or authority to resume the run.

1. **Close codec and gateway parity first.** Apply the same existing compact expansion and nested
   contract validation at every active mutation boundary. Exercise every issued operation variant
   through stage, amendment, rejection/correction and restored recovery. Prove exact feedback,
   explicit successful correction and unchanged siblings through the actual native SDK.
2. **Make draft edits one coherent operation.** Retain explicit deletion rather than inferring it
   from null. Remove current generation's competing amendment conventions where safely superseded;
   preserve historical readers. Permit only host-selected unsupported row withdrawal in the selected
   correction path. Keep accepted and pending payloads in the existing recovery envelope and prove
   cold restoration/revalidation of each, without silently finalizing the older candidate.
3. **Make the evidenced semantic comparison explicit.** For newly added Person links to existing
   Goals, compute the delta in trusted code and reuse the existing Goal-basis references, original
   navigation and paired-source grounding. Compare only those links. Ambiguous parent scope remains
   qualified State/a gap, not an invented Goal relationship. Source reads still do not mechanically
   establish semantic entailment; the ordinary independent reviewer remains.
4. **Measure and reduce actual host work.** First place timings/query counts around current turn,
   reauthorization, Search/Goal/State hydration, identity rehearsal, preflight, canonical conversation,
   rollback reconstruction and feedback refresh. Reject bad local shapes before those operations.
   Reuse stable membership/data inside one authorized stage while retaining required reauthorization
   and final commit fences. Demonstrate the complete stage/correct/finalize interaction at Alpen's
   actual history/cardinality within the unchanged deadline. No dominant SQL cause is yet measured.
5. **Qualify the unit the user actually needs.** A provider-free production-shaped batch must retain
   source meaning, correct/withdraw a selected error, publish and replay through the selected wiring.
   Separately authorized blind real-model evidence must then test source selection, pursuit scope,
   omissions and uncertainty. Model decisions are not injected expected answers. No further real-model
   test or stopped-run continuation is authorized by this investigation.

Do not raise timeouts, allowances, drop independent review, prune company history or add another
truth/retrieval/repair system to make the gate pass. No broad reliability claim follows from test
counts or a single corrected batch.

## Proof and lifecycle accounting

Executed: saved request/event/source inspection; current-versus-frozen byte comparison; pure
annotation/schema comparisons; explicit deletion/null controls; equal-meaning stage/amend/restage
probe; settled → rejected → cold-restore → explicit known-good restage probe; and selected-target
withdrawal/valid replacement controls. Native live behavior is the preserved failed run, not a new
successful model run. Full SDK/canonical publication and accumulated-history profiling remain gates.

Concrete receipts and executable probes:

- [Registered-schema versus annotation counterexamples](../../artifacts/assimilation-contract-investigation-20261025/nested-contract-probe.json).
- [Same current compact schema/request across stage, amendment and restage](../../artifacts/system-contract-live-20261025/assimilation-compact-amend-probe-v2.json),
  with [executable probe](../../artifacts/system-contract-live-20261025/assimilation_compact_amend_probe.py).
- [Explicit removal versus null controls](../../artifacts/system-contract-live-20261025/assimilation_contract_probe.json),
  with [executable probe](../../artifacts/system-contract-live-20261025/assimilation_contract_probe.py).
- [Fresh-session checkpoint/revalidation controls](../../artifacts/system-contract-live-20261025/assimilation_checkpoint_probe.json),
  with [executable probe](../../artifacts/system-contract-live-20261025/assimilation_checkpoint_probe.py).
- [Semantic causal map](../../artifacts/assimilation-contract-investigation-20261025/semantic-causal-audit.json)
  and [selected-target expressivity controls](../../artifacts/assimilation-contract-investigation-20261025/semantic-expressivity-probe.json).
- [Rendered-packet measurements and frozen-source matches](../../artifacts/assimilation-contract-investigation-20261025/packet-size-audit.json)
  and [saved live stage timing/limits](../../artifacts/system-contract-live-20261025/stage-latency-diagnosis.md).

Added: investigative reports, reproducible pure probes/receipts and current/journey/learning records.
Modified: documentation only. Added/changed runtime paths, schemas, migrations, configuration and
product tests: none. Superseded/retired/deleted production contracts: none; the identified mismatches
remain open. Existing company data, original frozen runtime, closed allowances and human pauses are
preserved. The stopped unfinished qualification copy remains retained for its partial journals; this
investigation performs no retirement or new export.

No new architectural decision or agreed deferral was made, so `decisions.md` and `todo.md` do not
receive empty status edits. The old full-repair decision is identified above for explicit revision
when implementation is authorized.
