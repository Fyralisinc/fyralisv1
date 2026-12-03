# Why Next needed two corrections: identity preservation across Goal phases

2026-10-31. Read-only investigation of saved real Alpen run15 and current consolidated code.
No implementation/test-suite changes, database access/copy, model/company calls, paused work,
budget changes or frozen-runtime edits. Three parallel reviewers checked identity production,
native reference consumers and prior audit/test oracles. Seven relevant current files match
frozen15 byte-for-byte.

## Intended requirement and the actual abstraction error

A selected Goal already identifies its canonical participants and systems. The next reasoning
phase must retain usable references to those exact readable entities, while selecting only the
State/source bodies it needs. Source grounding, actual roles, current authority and permission
must still be checked independently. Reading an identity does not establish its duties.

Today, a selected Goal's canonical identity graph is rendered into names for orientation, while
the machine-usable Object graph is reconstructed from whatever source bindings and Search context
happen to be present. Retrieval/context membership therefore determines what structured entities
the author can name. Changing reasoning phase changes opaque references too. We require the
model to bridge both gaps, despite already knowing the canonical identities ourselves.

This is the concrete lost information: **Goal knows Alex by canonical ID; Next shows Alex in prose
but cannot accept a structured reference to that same Alex.** It is not missing raw evidence or
an unknown name needing another company search.

## Exactly what happened

1. Gap issued Alpen Labs `h_95a465bd4a1409b02b655d4d` and Alex
   `h_f1e6d87a63dfba54bfe6fb06`. Alex was a grounded Goal participant and appeared in interventions.
2. At ordinal40, Gap committed and Next preparation removed61old Object rows and upserted32.
   The removals were correctly delivered. Alpen Labs received a new reference; Alex Person was
   absent from Next's eligible Object set and current Person choices.
3. Next ordinal51 retained both earlier references. The decoder rejected focus_objects.
4. Ordinal52 read changes;53 restored the current view. Ordinal54 changed prose but reused exactly
   the same two references, producing the same rejection. The trace proves that behavior; it does
   not reveal a certain psychological reason for the model ignoring the first field diagnostic.
5. Ordinal55 used current Alpen Labs and Anne Baker references and completed. The question and
   rationale still discuss Alex. This changed structured focus, not a named message recipient.
   We cannot infer that a message was routed to Anne or prove Anne was wrong. We can prove that
   accepted correction alone did not establish preservation of the intended person.

A current company-only focus was a permitted correction, and one Search round remained to seek
Alex. Search success was not tested. It would be incorrect to say the host forced selection of
Anne or that no valid proposal could be submitted. Neither option repairs the missing already-known
Alex identity automatically.

## The complete producer → consumer chain

| Boundary | Current behavior | Consequence |
|---|---|---|
| Goal and Gap | Exact canonical Goal IDs; grounded Alex, infrastructure, Grafana and company. Gap has interventions and sources. | Required identity information exists. |
| Next request producer | Transfers Gap source Evidence IDs. Reduces conditions to id/label/status; does not carry corresponding typed Goal/intervention Objects. | Canonical person meaning survives primarily in text. |
| QA Goal orientation | `_goal_names` freshly reads owner/grounded/contextual Object metadata and stores canonical ID→name in receipt. It renders names into orientation. | Fresh readable Alex identity is available to the host. |
| QA working context | `_state_first_context` starts with empty resolved_objects. `_goal_gap_sources` adds Objects bound to/authoring sources. | A transcript mentioning Alex can supply only its document Object. |
| Question State selection | Explicit identity seeds operate on already resolved context identities. | Goal orientation names alone do not restore the exact canonical binding. |
| Native references | `make_run_handle` hashes tenant, snapshot scope, access digest, kind and canonical ID. | Same Object obtains different tokens for Gap and Next. |
| Native continuity | Evidence has same-canonical/body/current-rights aliases. Object/Person has no equivalent canonical rebind. | Same-identity representational changes require author edits. |
| Decode and feedback | `_handle_map` reads raw current/Search Objects; feedback labels those choices using the narrower projected catalog. | Eligibility and usable named choices disagree. |

Pointers: [Next producer](../../src/fyralis/app/goal_next.py#L950),
[QA working context](../../src/fyralis/answering/service.py#L617),
[source-bound identity hydration](../../src/fyralis/answering/service.py#L690),
[already-authorized Goal names](../../src/fyralis/answering/service.py#L1061),
[scope-dependent handle](../../src/fyralis/retrieval/types.py#L95),
[current decode map](../../src/fyralis/providers/codex_cli.py#L8755),
[reference-error feedback](../../src/fyralis/providers/codex_cli.py#L3856).
Simply adding context_object_ids to Next is insufficient: current QA uses that field for
reauthorization, but does not independently project those identities into the native context.
The fix must reach the actual context and wire consumers.

## Broader findings, with evidence tiers

### Confirmed in the same saved run

- Selected Goal names include company, infrastructure, Grafana and Alex. The last three are absent
  from Next input Object closure, current reference eligibility and restored Object catalog.
  This is broader than a missing single person.
- Parser correction eligibility contains41Objects, while restored catalog contains32. The exact
  nine remaining handles have null names/kinds in correction choices. The join uses two different
  projections; merely deleting nine choices would conceal the disagreement.
- The final structured focus changes Alex→Anne during reference correction. Semantic preservation
  and best-person choice remain unqualified despite durable publication/replay.

### Mechanically reproduced using actual saved snapshots and current resolver

Eighteen previously issued canonical Objects remain in Next's eligible map but have different
phase tokens. For each, the current resolver rejects the old token and accepts its new token.
Sixteen have named current catalog cards; two are among the metadata omissions. Anne Baker is a
same-person example. These are pure counterexamples to stable reference use, **not eighteen
additional observed model errors**.

[Reproducible pure probe](../../artifacts/goal-next-identity-investigation-20261031/probe.py),
[executed proof](../../artifacts/goal-next-identity-investigation-20261031/proof.json).
No database or provider was invoked. These assertions reproduce present behavior; they are not
passing conformance gates for an implemented repair.

### Other active paths sharing the mechanism

| Field family | Owner | Status |
|---|---|---|
| Gap supporting inquiry focus_objects | goal_gap_wire + current Object map | Code-path exposure; not a new observed live failure |
| Gap condition intervention person | goal_gap_people current typed Person set | Same exposure; eligibility is not a permission/role grant |
| Next question focus_objects | goal_next_wire current Object map | Observed live failure |
| Next Action subject_handles | same Object resolver | Code-path exposure |
| Next child Goal owner_handle | same Object resolver; later adoption authority remains separate | Code-path exposure |
| Ordinary open-Investigation focus_objects | ordinary native Object resolver | Same reference-lifetime mechanism; not exercised here |
| Selected-Goal Ask and outcome preparation | shared QA selected-Goal/source projection | Same identity omission can affect working context; recall impact not measured here |

A real identity merge is distinct from token rekey. Existing registry representative/merge
validation and operational append fences prohibit transferring authority implicitly. Do not
replace those with name matching or automatic redirect in a reference repair.

## Why extensive audits missed this

The audit implementation reconstructed validity from each current interface; it did not preserve
an independent canonical intent across interfaces.

- `test_goal_reference_continuity.boundary` changes snapshot scope and Evidence handles but copies
  Object handles unchanged. That fixture cannot expose production Object rekey.
- The strongest native support-continuity actor reuses old Evidence aliases, then freshly picks
  company focus from Next's current catalog. It avoids the actual lost-person case.
- Other native actors choose current Object/Person anew every phase, or call a scripted model with
  private `native.turn.current_turn()` rather than relying only on delivered material.
- Stale-reference tests corrupt a known-valid fixture, then regenerate the original valid fixture
  and assert recommendation.type. They prove containment/correction with an supplied solution,
  not recovery of the same canonical person from real transition feedback.
- Publication/cold assertions prove accepted records are durable. They do not prove that a repair
  kept the same person, scope, quantities, time boundary or unresolved meaning.

Exact witnesses: [scope fixture](../../tests/providers/test_goal_reference_continuity.py#L50),
[fresh focus after transition](../../tests/providers/test_learning_support_continuity.py#L137),
[current-view actor](../../tests/providers/test_native_goal_hardening.py#L470),
[precomputed valid answer](../../tests/goals/test_unified_goal_reasoning.py#L278),
[wrong-kind injection](../../tests/goals/test_unified_goal_reasoning.py#L453),
[rebuild valid correction](../../tests/providers/test_goal_next_answer.py#L151).

The prior reports correctly excluded best-person/live-quality claims, but the promised audit
still omitted this requirement: canonical identity must survive phase lifetime and correction.
The earlier recorded lesson to compare the complete accepted meaning was not turned into a
native semantic-preservation assertion at this boundary. Another passing interface recipe would
repeat the same methodological mistake.

## Smallest coherent repair direction (not implemented)

1. **Keep known identity metadata usable.** Carry exact selected Goal owner/grounded/contextual
   identities and applicable existing intervention identities into Next's typed working context.
   Reuse already authorized metadata and selective State readers. Four Goal identities do not
   require carrying all232Gap Objects or loading their entire State.
2. **Host-own reference translation.** Extend existing canonical reference continuity for
   Object/Person addresses. Translate an earlier actually issued pointer only to the same currently
   eligible canonical identity, with fresh visibility and exact kind/scope checks. If identity is
   genuinely unavailable, keep that an explicit gap; never map Alex to Anne by name or convenience.
3. **Align presentation, decoding and correction.** Use one existing canonical identity view for
   admissible references and named correction cards. Rebind same-entity representations; preserve
   all admission, identity, source/uncited support, version, principal and authority controls.
4. **Prove meaning across the whole interaction.** Native actors must retain earlier issued
   references, merge actual wire deltas and preserve the intended canonical identity through
   publication and cold replay. They must not regenerate the answer from hidden current context.

No new service, reviewer, cache framework, schema, registry or LLM repair layer is needed. Current
opaque stored receipts/decoders remain supported; no historical rewrite. Proposed changes belong
to existing QA context construction, native reference projection/decoding and their focused gates.

Do not alias exact State/capability/work versions, assessment condition IDs, active Goal versions,
decision authority bindings or execution selections to newer/different records. Those represent
changed knowledge or authority, not merely another spelling of the same entity.

## Required fail-fast proof before another paid qualification

- Actual stored-identity issuance with real make_run_handle across two scopes; retain same intended
  Object/Person, including a person whose source binds only to a document.
- Current Goal metadata visible but source has no Person binding: preserve exact identity without
  discovering someone new or loading broad State.
- Same-name people, unknown/fabricated pointer, different principal/tenant, genuine removal,
  identity merge and visibility withdrawal/restoration remain fenced correctly.
- Parser eligible choices and delivered named identity cards/valid aliases agree; include the
  nine-row metadata case and a partial/delta/full-restore transition.
- Parametrize shared decoding branches; run minimal actual native Gap→Next and intervention
  paths, explicit correction, atomic publication and cold replay. Compare canonical people and
  evidence-supported facts/uncertainty in the complete accepted result.
- A reference-only correction preserves canonical targets; changed evidence or authority requires
  explicit reassessment instead of automatic retargeting. Best-person routing is separately
  tested only where source evidence establishes an actual recipient decision.

No full native suite, paid test, implementation change or current conformance claim was made in
this investigation. Latency/token failures from run15 remain separate unresolved work.
