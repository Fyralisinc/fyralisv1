# Why Learning keeps reaching 600 seconds — 2026-10-30

The current execution can exceed 600 seconds, but the evidence does not establish that the
underlying Learning task inherently needs more time. Much of the allowance is consumed by
repeated host verification of accumulated Learning/Goal history. The deadline covers that work,
Learning, Goal Gap and Goal Next together. Next's packet becomes ready after the deadline.

This is a read-only investigation, not an implemented optimization or a successful qualification.
It uses saved run12 events, ten saved failure bundles, the exact frozen runtime and bounded
provider-free read-side profiles on the retained stopped320 head/OID606361857. No paid/model/
company API call, copy, data write, continuation, allowance reset or frozen-runtime edit occurred.

## What actually consumed the deadline

The transport starts at06:10:15.014UTC on October31, corresponding to the October30 local run.
It reports timeout at06:20:15.021UTC. Pair each of28 native tool starts with its recorded result;
for Goal callbacks use the saved elapsed_ms when the result lacks a timestamp. Union the spans
inside the deadline rather than adding overlapping or nested profiles.

| Measured interval | Seconds | Meaning |
| --- | ---: | --- |
| Native tool spans inside the600s deadline |394.317|About66% of the wall allowance is measured host tool work.|
| Remaining interval inside that deadline |205.690|Model work, transport/orchestration and uninstrumented small tools; not pure inference time.|
| All28 tool spans, including time after the deadline |418.215|Includes23.898s of the final callback after the deadline.|
| Complete controller wall |652.012|Also includes setup and cleanup; not a secretly enlarged CLI deadline.|

Principal saved tool spans: question selection/preparation37.848s; State Search19.649s;
three capability reads23.655/25.806/27.292s; successful capability publication29.684s;
scientific result submission33.883s; initial Goal preparation84.620s; Gap submission through
Next packet preparation125.968s. Fourteen material/original-source reads succeed and together
cost about1.16s. Those source reads are not the present dominant bottleneck.

Learning settles at second323.334; initial Goal preparation starts325.246 and ends409.866.
Gap submission starts497.937. Its Gap record commits around530.202; Next is registered around
576.307, leaving less than24s. The callback does not finish preparing Next until623.905.
There is therefore no opportunity for the model to complete Next within600s.

`codex_transport._run_process` enforces an absolute wall deadline, including time blocked on
MCP tools. Timeout terminates/reaps the CLI. `checkpoint_learning_timeout` then acquires the
server's execution lock, waiting for the active callback's safe boundary. This explains the
late tool result and652s controller wall. Already committed Gap/research/capabilities remain;
Next has no answer. No final backend usage event arrives, so the unknown-usage hold remains.

Evidence: `artifacts/learning-deadline-investigation-20261030/deadline-accounting.json`, saved12
`calls/events.jsonl`, `canonical-records.json`, and `live-exit.json`.

## Deepest evidenced cause: derived history becomes repeated executable work

A capability publication retains its request and working context, including earlier capability
and Goal feedback inputs. Later Learning consumes those capabilities and previous Goal feedback;
previous Goal feedback refers to earlier Learning. Authorizing a current result therefore walks
overlapping paths through older Learning, capabilities and Goals.

The required authority closure is real: permission withdrawal from an observed input must still
invalidate a derived answer, even if that input is absent from its final citations. The defect is
repeatedly loading and checking the same closure through each path, and sometimes loading full
records where only access membership is needed. Saved working context is serving simultaneously
as the model's historical workspace and the host's dependency traversal.

The concrete native capability read follows:

```
read_learning_capabilities
  authorize resumed Learning context
    authorize earlier capability publication bases
      authorize their saved Learning contexts
        authorize previous Goal feedback
          authorize earlier completed Learning inputs
            load/check their saved contexts again
  capability catalog/get_many
    authorize overlapping publication bases again
```

The first authorization ends before catalog authorization starts. The existing memo consequently
does not cover the entire synchronous callback. Within historical traversal, Goal-context memo
keys also include the enclosing Learning scope: the same historical feedback digest can be
checked under different outer scopes. `_completed_input_digest` reloads/deserializes completed
inputs even when their deeper dependencies have already been checked.

The frozen12 read-side reproduction takes27.247s:14,212 SQL statements,2,342 connections,
23 Learning-context checks,12 capability-basis checks for only6 distinct bases,9 historical
Goal authorizations and10 completed-input checks. The original background Learning input alone
is checked7times. SQL execute time17.896s and connection opening4.307s are disjoint measured
contributors, not additional wall time to add to27.247s.

A controlled diagnostic places the resumed-context check and exact saved catalog references
inside the **existing** answering authorization boundary. Result digest is identical; time falls
to15.217s, statements to8,705, connections to1,437 and basis checks12→6. Historical Goal checks
still occur5times. This demonstrates a boundary gap and remaining repetition; it is not a
production fix, withdrawal/concurrency qualification or a prediction of whole-run savings.

### Permission checks materialize Objects unnecessarily

`QuestionAnsweringService.reauthorize_feedback` calls Object.get solely to test whether an
Object is accessible, then discards the Object. PostgreSQL get also loads the body, aliases and
native display name. A feedback profile makes1,317 such calls for440 distinct IDs, some8times.
All recorded callers are reauthorize_feedback. This is unnecessary data acquisition inside a
necessary access check.

The existing `PostgresObjectRegistry.visible_ids` checks the same exact identity access without
loading bodies/names/aliases. Its probe checks those440 IDs in0.214s with identical decisions on
the unchanged read-only head. That is the visibility subproblem, not a claim that the entire
15.293s feedback operation can become0.214s. Permission changes, restoration and successful
publication/replay still need native proof for any implementation.

### Identical native reads repeat the whole path

Saved operations9–11 have the same seed, query, limit8 and offset0. They return byte-equivalent
canonical JSON, SHA256 b97ef4763674805f29e73dfb55a8df3cf9a2e82a9d673eca835f5668b0890d8c,
16,926characters each. Distinct native MCP item IDs confirm these are separate calls, not
duplicate logging. They cost76.753s; the second/third alone cost53.098s. The server serializes
execution, so repeated requests do not hide this cost through parallelism.

The trace establishes repetition, not the model's internal reason for requesting it. The host
reacquires/reauthorizes historical context instead of answering an unchanged request from its
retained working views with the necessary fresh access checks. The explicit Goal restore also
returns another84,186-character full packet; its host cost is small, but it adds conversation
volume. No token-cost claim is possible for12 because backend usage is unknown.

### This grows despite unchanged raw company knowledge

Across saved05/08/10/12, evidence remains26,351, Objects3,262, State versions10,275 and Goal
versions3,688. Capability versions grow7→9→10→12; completed Learning passes2→3→4→5. New derived
results add paths through old feedback even without new raw ingestion. Earlier scale results on
the retained128 head therefore do not bound later320 work. This is observed repeated traversal
and growing retained provenance, not proof of a particular asymptotic complexity.

The closure can also include more Object IDs than visible context bodies. That difference alone
does not make the IDs unnecessary: State comparisons and other read-only dependencies may need
them. This investigation does not authorize pruning those dependencies.

## Phase allocation does not reserve the promised time

`run_learning_pass_with_tools` gives Learning+Gap+Next one600s session, using200s base×3. Its
prompt reserves the first200s for Learning, but the host enforces this only for
`search_state_history`. Capability reads, publication, other necessary reads and result
finalization can continue beyond200s. Several responses do not carry the time-budget reminder.
Learning actually uses323s; the intended400s Goal reserve is not maintained.

`GoalReasoningSession.accept` synchronously advances Gap acceptance into preparing Next. The
call can begin with102s left and require126s of host work, committing a prefix before returning.
There is no demonstrated whole-phase cost bound ensuring that the remaining window can finish
the host handoff and subsequent Next author turn. A larger timeout would accommodate some
current waste but would not bound the next, larger historical closure.

## Not every recent failure is a deadline failure

Of the **ten inspected saved failures**,3 have an actual transport600s timeout: bounded02,
next05 and next12. Five stop on reported input allowance overruns, at259–537s, with3.01–3.93M
input tokens. Two stop on Goal packet/snapshot overflow at331/400s. All configure600s, but that
setting does not make every failure a timeout. One next05 controller assertion masks the timeout
as its outer failure; its transport record establishes the actual deadline hit.

Expanding/repeated work contributes to cost, packet size and wall time, but these are distinct
failure boundaries. No claim is made that all three classes have an identical fix.

## Why previous audits missed this

The earlier callback/source repair is present. Frozen12 and the post-repair source08 have the
same GoalNext, source retrieval, capability store and Learning/Goal reader owners. Relevant
Learning authorization ASTs and reauthorize_feedback also match. Current measured owners match
frozen12. This instance is not evidence of another omitted merge.

That repair genuinely reduced completed Next reads29.230→6.073s and read-side computation
56.437→10.470s on the earlier128 head. Its two-cycle native gate checks exact answers, required
withdrawal controls and two unique publication bases/source scopes. It does not bound:

- The Learning callback's separate resumed-context and catalog authorization scopes.
- Repeated identical MCP requests and permission checks that materialize full Objects.
- More generations of overlapping Learning↔Goal history.
- The complete Learning→Gap→Next timeline under the shared wall deadline.

Correctness/cold-replay checks establish preserved authority and durable outputs. They do not
establish bounded whole-operation work. My previous audit treated local boundary improvement as
too much evidence about the complete workflow and did not test the growing historical workload
against a complete phase budget. The missing executable requirement is **same required closure,
bounded repeated acquisition across the actual operation and successive cycles**.

## Smallest supported correction direction — not implemented

1. Use existing batched identity visibility for permission-only questions. Keep complete observed
   dependencies; load full Objects only when their contents are actually needed.
2. Extend the existing authorization boundary over each complete synchronous read, including its
   resumed-context and catalog parts. Reuse exact completed-input/feedback validation inside that
   operation without restarting it for an unrelated enclosing scope. Preserve principal, snapshot,
   support/version checks, failed-boundary clearing and fresh checks after a model wait/save.
3. Answer unchanged reads from already retained working views where valid, with fresh necessary
   authority checks. Do not reconstruct the same historical workspace or add a new cache service,
   dependency registry or reviewer. Preserve discovery changes and support withdrawal.
4. Bound the complete phase/handoff work before starting another expensive phase. Use existing
   receipts/checkpoints and time accounting; retain incomplete work explicitly rather than
   claiming success or resetting budgets. Optimize first, then determine whether600s meets the
   intended workload. Merely increasing it is not an evidence-backed core repair.

The fail-fast native gate should exercise repeated identical reads, growing persisted cycles and
Learning→Gap→Next, with unique-input/work-count assertions. It must also withdraw/restore observed
uncited support, change relevant State, return actionable correction, publish and cold-replay the
same outcomes. Measure the actual existing-data host operation before another paid qualification;
tiny-fixture timing and the diagnostic15s boundary do not prove the whole45s target or600s SLA.

## Executed proof, preservation and remaining gaps

Six bounded profiles complete: catalog baseline/shared-boundary, feedback authorization, Next
computation before yield, answer preparation before yield and passive Object-call instrumentation.
Every connection is server READ ONLY, ReplayCursor rejects writes, providers/subprocesses are
forbidden, and no write attempts occur. Next preparation yields the exact saved frozen question
and the generator is closed without authoring or publication. No canonical save is replayed.

All1866 frozen runtime files and the controller match their manifest; current usage equals the
saved exit usage, with no reset. Final READ ONLY OID check confirms12capability versions, failed
Next and no other connected clients. Original data/budgets/pauses remain outside all writer paths.
No new global before/after database fingerprint was captured this turn; preservation claims rest
on enforced read-only execution and the specific manifest/accounting checks, not an invented
full-database comparison. No new databases require retirement; the retained320 head keeps its
existing diagnosis consumer and cleanup gate.

The complete125.968s callback is measured but not internally decomposed across every writer and
post-save stage. Post-commit read-side profiles do not replay its exact in-flight state. No new
full-flow correction/publication/cold test, optimized live run, token target, whole-operation45s
proof or guarantee that600s suffices is claimed. The S55 read→support publication mismatch also
remains distinct and unresolved; its immediate rejection costs0.389s, not the dominant delay.

Only investigation artifacts, plan/report and meaningful Current/Journey/Learnings records are
added/updated. No runtime, contract, schema, migration, configuration or test change is made;
none is retired. No architectural decision or agreed implementation deferral changes Decisions/
TODO. Profile/counterfactual results and earlier failed receipts are preserved, not replaced.
