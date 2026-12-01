# Capability gap to human evidence to reassessment — 2026-10-23

Implemented on `codex/learning-first-class-capabilities`, starting from the existing completed
partial-capability repair at `e859e2f870b7c5e03b675bc51aa54a5a2c5df98b`. The backend now closes a
request-specific loop through existing Learning, inquiries, human Evidence, native intake,
capability publication and Goal invalidation. Proof uses authored outputs with providers disabled.

## What changed

1. **A need can trigger Learning now.** `CapabilityNeed` supplies an exact capability reference,
   requested outcome and materiality. A targeted frontier uses existing observed State and the
   native Learning conversation without waiting for five incoming batches. It does not advance
   normal discovery checkpoints or acknowledge unrelated pending work.
2. **The gap has a canonical inquiry and a concrete question.** Native results retain a request
   assessment, missing conditions and, when responsibility is supported, an exact question to an
   issued Person with quoted responsibility evidence. The existing inquiry admission/lookup/reuse
   path remains authoritative. Saved Learning inputs/results link the capability, request,
   condition, recipient and inquiry; there is no additional inquiry table or queue.
3. **The named person can answer asynchronously.** The application coordinator exposes an issued
   question to its recipient, including a different authenticated login. It reauthorizes the
   complete original input, including uncited and nested capability inputs. Existing capability
   reads and Learning writes remain bound to their original principal. Existing human-report
   custody preserves exact text, author and date in immutable Evidence with held native intake.
   Replies use owner-specific host grants, command idempotence and the existing payload-conflict
   guard. A changed assessment does not discard an attributed historical answer.
4. **The answer gets a targeted review.** `process_answer` uses the existing shared identity/State
   runner and then resumes the exact inquiry in native Learning. It accepts processing only under
   the original Learning principal and refuses automatic recovery of unfinished intake batches.
   The original answer is also delivered through the existing authorized source-page machinery,
   so an acknowledged answer that makes no State change still receives a review. New capability
   versions already emit the existing Goal change events; request reassessment is part of the
   same Learning result, and existing Goal maintenance can refresh dependent assessments.

The small application entry point is `runtime.capability_inquiries`, composed in `app/compose.py`:

```python
review = runtime.capability_inquiries.review(operator, need, "order-120")
question = runtime.capability_inquiries.get_question(planner, review.question_id)
answer = runtime.capability_inquiries.submit_answer(planner, human_answer)
updated = runtime.capability_inquiries.process_answer(
    operator, answer.evidence_id, runner=existing_shared_identity_runner,
)
```

The host supplies `capability_inquiry_authorizer` for question recipients/replies. It must map the
current authenticated principal to its Person and provider-specific grant. The conservative initial
handoff requires matching compartment sets and fresh access to the complete source/identity scope.
These methods are trusted backend entry points; this change adds no HTTP/UI/messaging delivery.

## Requirements, affected paths and executed proof

| Requirement | Existing paths extended/reused | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Review a capability need without unrelated arrivals | Learning frontier/pass, frozen context and existing budgets | Initial need at zero completed intake batches; ordinary checkpoint unchanged throughout | Authored question selection, not autonomous discovery |
| Ask the right person about a material missing condition | Native effect schema/decoder, issued owners, quoted State, inquiry admission/reuse | Wrong Person rejected through MCP with remaining corrections; corrected result accepted; another request reuses the same inquiry | Host/model still judge semantic responsibility and question quality |
| Preserve an attributed answer | Existing human report custody and native source route | Different planner login, wrong actor denied then corrected, verbatim dated Evidence, exact retry and changed-payload rejection | No external person was contacted |
| Learn from an incomplete or non-changing answer | Shared identity/State runner, exact source pages and targeted Learning | Native intake corrects newly delivered inquiry context within its existing allowance; no-State-change answer gets follow-up; incomplete answer stays open | A report remains attributed, not verified production |
| Revise and reassess | Versioned capabilities, local inquiry settlement, request assessment and Goal change router | Versions 1→2→3; maintenance inquiry resolves; request remains conditional on loading/transport; dependent Goal invalidates, refreshes and cites version 3 | No reservation, commitment or physical execution |
| Preserve durable meaning and authority | Existing frozen inquiry read receipts, complete input authorization and native publication receipts | Later inquiry progress/resolution does not erase earlier capabilities; exact historical and current versions can coexist; revocation denies and restoration recovers | No production reliability or scale claim |
| Recover without generation | Saved Learning/answer receipts and existing native intake completion | New coordinator and fresh Python process replay; no new scripted sessions or model dispatch | No restart of an indeterminate or human-paused run |

`tests/capabilities/test_inquiry_loop.py` drives the actual MCP server/client and native effect
compiler/publication callbacks. It uses the actual shared atomic identity/State runner for human
reports, not direct State mutation for those answers. Initial plant observations and model outputs
are authored synthetic fixtures; they are not real cement-company observations or a live model test.
The example reports 75 unallocated tonnes, asks about 45 additional tonnes after commitments, then
retains uncertainty about maintenance. A later report supplies 06:00 and stock information;
loading/transport remain unresolved. Reported availability is not a commitment.

Final loop receipt: six authored Learning sessions and six authored intake invocations (including
bounded native context corrections), zero physical model/embedding calls. A fresh Python process
with model methods and provider-process launch blocked replays the conditional version-3 result.
The test checks that an incorrect processing principal is denied before any intake/model dispatch.

The scoped selection passed **118 checks, no failures or skips**. It covers capabilities and the
existing Alpen proofs; native effect/material delivery; native pass/recovery; original Goal replies;
human signal projection; the governed catalog; and the directly affected runtime catalog projection.
After the final coordinator guard and snapshot fences, the changed full loop was rerun successfully.
Strict mypy passes for seven changed core/coordinator modules, Ruff passes for changed Python, the
public contract snapshot passes, and whitespace/diff checks pass. No full suite or frontend checks
were run.

## Failures retained and lessons applied

Candidate logs are preserved in the proof bundle. Early fixture mistakes included missing semantic
run setup, an invalid create-version field, strict Python-versus-JSON record decoding and comparing
command IDs under different logins. The existing Evidence ledger already rejects changed payloads;
its replay returns the original append receipt, so the coordinator separately records replay status.
No ledger policy was weakened or replaced.

Full-boundary execution additionally required native signal classification for the new source and
review of inquiry context newly exposed during native identity intake. Additive catalog v13 supplies
an attributed-report definition; old source formats remain unchanged. Initial authored records carry
an explicit existing signal type rather than bypassing the native requirement.

Targeted reviews retain frozen inquiry read receipts and use existing historical reauthorization.
Current mutable inquiry progress must not become the evidence scope of an old capability. The
publisher also selects the newest issued record independently of read order when the requested
historical version and current version are both present. The complete loop is now the executable
regression gate for these boundaries. Failed candidate logs are fixture/runtime diagnostics, not
failed live-model experiments.

## Lifecycle and cleanup

- **Added:** typed need/question/assessment and reply/read receipts, one composed coordinator,
  optional fields on existing Learning JSON, governed human source projection, migration096 for
  v50/promptv62 admission, native proof and this report/plan.
- **Modified:** native Learning preparation/authorization and targeted selection, effect schema and
  decoder, material delivery, capability publication's issued-version selection, report custody,
  application exports/composition, public snapshot, scoped tests and architecture records.
- **Superseded/retired:** no domain record, worker or current discovery path. No second truth store,
  scheduler, queue, model role, feature flag, execution authority or transport configuration.
- **Preserved:** original Evidence/State/inquiries, normal five-batch discovery and pending work,
  scientific admission, all correction/tool allowances, historical v48/v49 decoding, historical
  migrations, failed experiments, closed budgets, serving data and human pauses. v50 is the new
  current native writer; no old paused writer was resumed.
- **Removed now:** no source history, compatibility record or existing runtime path. Completed
  empty owned fixture databases were retired using exact OID/client checks without forced clients.
  The proof bundle retains the database retirement receipts and final catalog/free-space inventory.
  All 63 recorded owned fixture names are absent; no capability-inquiry fixture prefix remains.
  Final Data-volume availability was 33.44GiB; no owned copy is retained.
- **Compatibility owner/gate:** Learning capability feature. Omitted optional fields preserve old
  request bytes. Retain historical codecs until all retained publication/Goal dependencies can be
  retired; the existing deferred record remains applicable. There is no dual current writer.

No company database was copied, migrated or modified, and no paid model/embedding call or paused
campaign continuation was made. The proof bundle is
`/Users/rachinkalakheti/receipts/capability-inquiry-loop-20261023-01`.

Current/journey, decisions, reusable lessons and the completed-work record were updated. Remaining
live quality/value qualification stays in the existing TODO; this change grants no new call budget.
Request quantities/conditions remain descriptive and model assessed. Typed capacity solving,
production operation, external delivery and autonomous semantic quality are outside this proof.
