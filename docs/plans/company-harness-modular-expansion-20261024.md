# Modular company harness implementation plan

## Status and scope

2026-10-24 implementation authorization: the human now says "Go ahead and implement the full
plan on our current branch. Parallelize independent tasks, preserve existing work, and verify
all three workflows through the actual app without connecting APIs." This explicitly resumes
C0-C12 below; the planning hold retained next is historical. Physical external calls remain
disabled for qualification. Existing company accounts, ledgers and human pauses are preserved.

Implementation result: C0-C12 local software is implemented on the authorized current branch.
All three requested workflows complete through the actual app; independent saved-byte reviews,
source/grant correction, finite maintenance and fresh persisted readback have executed proof.
The [closeout](../reports/company-harness-modular-20261024.md) is authoritative for final names,
paths, cleanup and exact proof limits. A4 namesake and A8 exact XLSX→DOCX correction retain
native positive proof rather than separate browser repetitions; real semantic/production
qualification remains open. The contract descriptions below retain their planning provenance.

**Historical planning hold, superseded by the explicit implementation authorization above.**
The 2026-10-24 request is to specify the modular expansion, reuse and cleanup, and verification
through the actual app without connecting APIs. This hold applies to the expansion below and
supersedes earlier broad implementation instructions for this new work. It does not stop,
restart or change any existing company work, allowance, account or human pause.

Starting checkpoint: `d389b588` on `codex/company-harness-20261023`. Uncommitted founder/Ask
changes exist in this checkout. Before implementation, inventory their exact owners and source
closure; preserve them and select an explicitly recorded compatible baseline. Do not discard
them or claim a dirty frontend is a clean release. The related existing
[implementation specification](fyralis-company-harness-implementation-spec-20261023.md),
[installation contracts](company-harness-work-installation-20261023.md),
[Alpen app proof](../reports/company-harness-app-qualification-20261024.md) and
[Requests app proof](../reports/alpen-request-browser-20261024.md) remain authoritative for
their existing boundaries. This plan extends their engine rather than replacing it.

The outcome is one normally installed local app in which ordinary instructions can select an
eligible company ability, ground its parameters, save a short plan, perform useful local work,
verify results, receive a demonstration correction, maintain a finite outcome, and return
accepted evidence to Learning. Adding another company should mainly change authorized resource
mappings and company knowledge. Adding another ability with existing operations should mainly
change validated binding data. A new operation or verification meaning requires a module.

The required local release includes supplier reconciliation, release preparation and onboarding
packet preparation. Sources and outputs are real local files; company procedures, identities and
model decisions in zero-call qualification are explicitly authored fixtures. No external company
API, cloud document, email, Slack/Jira account, model endpoint or embedding endpoint is connected
or contacted during this plan's required app qualification. Loopback app HTTP and local PostgreSQL
are permitted. For the existing Alpen interaction only, its finite controlled loopback provider
transport may also run with origin restricted to localhost and no credentials/account fallback.
That proves simulated interaction, never an actual Slack/Jira connection. Native services and
actual file effects must not be replaced by mocked success.

## Current architecture and evidenced gaps

| Boundary | Existing implementation to reuse | Concrete gap addressed here |
| --- | --- | --- |
| Company understanding | EvidenceLedger, governed Objects, native State/intake/Learning, PostgresCapabilityStore | Tools and operational receipts must enter knowledge through these writers; no parallel company facts or procedure store |
| Capability composition | semantic_loop/capabilities.py exact child versions, supported steps and handoffs | Inputs, outputs and handoffs are descriptive prose; executable argument transfers are not yet typed or enforced |
| Capability execution | app/capability_execution.py exact capability/version, step_tools and demonstrations | Binding lacks typed preparation slots, resource mapping and completion-check templates |
| Admission | execution/grounding.py GroundedWorkAdmission, CompanyReferenceResolver, host policies; preparation.py WorkTemplate | Reusable contracts exist, but normal preparation still needs host builders; WorkTemplate wraps a complete WorkRequest |
| Entry points | ProductConversation, GoalNextService, CapabilityRequestWorkService | Goal accepts a full WorkRequest; Requests prepares from five strings; unify trusted context and replay through one builder |
| Engine | WorkService, WorkRunner, PostgresWorkStore, WorkWorker | Preserve plans, durable reservations, correction, replay, fencing, waits and controls; do not add another executor |
| Operations | ToolBinding, ToolDispatcher, PostgresActionExecutor, PostgresToolAuthority | Workspace has bounded text read/write and Git inspection/diff; broader local formats and useful operations are missing |
| Output validity | ToolBinding.authorize_output and output_is_current | Workspace bindings return hashes but do not install those callbacks; mutable file changes are not thereby detected |
| Demonstrations | app/demonstrations.py and product/demonstrations.py | Structured import/read exists; normal app teaching and correction-to-current-binding review are missing |
| Maintenance | execution/outcomes.py, service.observe, review_observer.py, ReviewVerifier | Core contracts and repair comparisons contain Alpen findings/fix/test/reviewer fields |
| Tool construction | tools/building.py, tools/wasm.py, qualifier scripts | Qualification/installation are host/script operations; useful tabular construction and durable qualified invocation are missing |
| Improvement | execution/improvement.py | source_receipt is an unchecked string; adoption and measurements need native source validation |
| Normal installation | app/compose.py work_factory and shared-service checks | scripts/serve_company_preview.py currently supplies no work_factory; controlled test hosts install the demonstrated harness |

## Fixed architecture decisions

1. Preserve the modular monolith and existing dependency direction. Operational adapters depend
   on tools/foundation; app assembles native knowledge and execution; product authenticates and
   projects results. Tools must not import app or semantic_loop to write business knowledge.
2. Keep one capability definition store, execution binding store, dispatcher, action journal,
   work store and execution loop. Modules have no private executor, company truth or grants.
3. A module is an ordinary explicit factory returning existing ToolBinding values, plus optional
   source adapters installed by app composition. Verifiers are read ToolBindings. There is no
   plugin marketplace, dynamic import from company documents or second tool registry.
4. Extend the existing immutable execution binding with preparation data. One generic builder
   interprets that data; do not create a Python build_request function for every company ability.
5. Model output proposes selection, parameters and plans. Native readers and installed policy
   validate them. Company practice, a demonstration or a generated artifact cannot grant access.
6. Routine authorized work proceeds under current grants. Require human input for a genuine
   missing fact, ambiguous choice or existing business commitment/acceptance boundary; do not add
   a blanket confirmation dialog for each tool call or each ordinary recipe.
7. Keep request scope, completion semantics, tool versions, budgets and deadline immutable after
   admission. Replanning changes execution steps, not those terms. Scope changes require a new
   explicit admitted command; learning must not retroactively change accepted work terms.
8. First deliver actual local primitives and a bounded generated tabular-function profile.
   Arbitrary generated Python/shell, package installation, remote HTTP, desktop recording and
   production deployment remain outside this release. A later execution profile needs its own
   demonstrated isolation gate; never fall back to host subprocess execution.

## Contract ownership and implementation order

Names below are proposed contracts, not currently implemented APIs. Packet C1 owns their final
public definitions, version codecs and snapshots. Dependent agents must use that checkpoint;
they must not independently invent similar schemas or modify shared contracts concurrently.

### Common preparation command

Add a strict PreparationCommand with format_version=1, command_id, current instruction, interpreted outcome,
existing WorkKind, proposed capability/binding reference when applicable, and bounded typed slot
values. Native IDs and artifact refs supplied by a client or model remain proposals until resolved.

Its app-level PreparationContext is one of ask, goal_next, request_gap or request_fulfillment.
The server resolves context from authenticated routes and native records:

- ask: exact current user passage and authorized saved conversation references;
- goal_next: exact Goal/version, released Next run and proposal digest;
- request_gap: exact Request/version and its issued condition, Person and question; it invokes an
  installed information-gathering recipe, not the unresolved provider capability;
- request_fulfillment: exact Request/version, commitment, started status, promised deadline and
  committed capability/version. The builder cannot create a commitment or acceptance.

Clients cannot submit principal, credentials, grants, resource closure, check definitions,
model/tool limits, execution code or a new deadline through this command. User-specified business
timing is a proposed typed parameter constrained by the existing native terms and host policy.

WorkService.prepare_command(principal, command) is the one native entry: it owns authoritative
origin reload, exact replay, builder/admission and submission. Product adapters construct the
typed command. Requests must stop calling the preparer callback directly; Goal must stop
requiring a browser-constructed WorkRequest. Selection stays optional for the installed gap
recipe; Goal/fulfillment pins come from native authority, not an Ask catalog guess.

Execution uses injected app-owned origin/binding readers. Execution contracts carry opaque IDs,
versions and typed values; execution must not import Goal, Request, product or semantic services.
App composition owns those reader implementations and preserves the dependency direction.

One server builder returns admitted WorkFrame, needs_clarification, unavailable or denied.
Clarification names the specific missing slot and permitted alternatives only. Before admission,
Ask saves the feedback in its existing conversation receipt. Goal/Request return typed feedback
with their exact existing origin/version; their UI rereads that native origin before a corrected
explicit command with a new command_id. The origin links the correction to the original intent.
Do not promise a standalone durable receipt for an unissued preparation, add a correction_of
reference to a nonexistent row, or write work_commands before work exists. Proof retains the
original feedback response and corrected successful native request. Admitted-work corrections
use the existing durable work/control lineage. Do not add a second pending-work state machine.

For the new codec, hash the full canonical preparation payload, including selected binding,
typed values and trusted origin IDs/versions/digest. Persist preparation_version=1 in new request
JSON and use the existing instruction_digest field/SQL column for that full-command digest.
Omitted preparation_version means the historical three-string digest codec. Store the canonical
preparation snapshot and resolved refs in a versioned references_json envelope; preserve the
legacy array reader. New replay checks the full digest and exact stored request, without
reinterpreting an old command under the new codec. Concurrent identical preparation returns one
admission and original absolute deadline/allowances; changed payload with the same command is a
conflict. Never recompute a lost accepted admission using newer defaults or a newer recipe.

### Parameterized execution binding

Extend CapabilityExecutionBinding using its existing binding.version and payload_json. There is
no separate recipe table or independently mutable template version. A new format_version marks
new payloads; untagged legacy payloads retain their exact reader and serialized byte behavior.

PreparationTemplate contains only:

| Field | Required meaning and validation |
| --- | --- |
| slots | Unique key, scalar or bounded-list type, required flag, canonical reference kind where relevant, and validation bounds. Initial scalar types are string, integer, decimal-as-string, boolean, aware datetime and authorized reference. No coercion of bool to integer or naive dates |
| resources | Fixed selectors from validated reference slots to installed input/target/destination resources. No arbitrary object lookup, filesystem path or network origin |
| checks | Unique key, registered verifier ToolRef/version, resource/dependency selectors, output JSON pointer and literal or typed-slot expected value. Build existing CompletionCheck values |
| handoffs | Optional exact target step/tool argument pointer receiving a typed slot or confirmed predecessor output pointer. No expressions, loops, arbitrary scripts or custom control flow |

Template bounds reuse current WorkRequest/WorkPlan limits; do not invent a larger parallel limit
system. Required checks cannot be removed by the model. Binding publication validates exact
capability steps, current child versions, input/output schema compatibility, unique destinations,
acyclic preceding-step handoffs and every referenced installed verifier. Unknown conditions or
unsupported required steps remain explicit; an active descriptive capability is not sufficient
to make its full requested outcome executable.

Handoff endpoints use qualified capability ID/version/local-step identity. Flattened plan steps
retain that identity through bounded opaque keys and a native mapping, preventing colliding child
step names. Enforce the selected canonical step's exact ToolRef set before reservation and
again at dispatch; the request-wide allowlist alone is insufficient. A predecessor receipt must
belong to the declared qualified source step. Composition exceeding existing plan bounds requires
explicit narrowing, not silent truncation or a larger hidden executor.

At runtime, a handoff must refer to a completed, non-invalidated result in the same work, with
matching tool version, exact artifact/source revision, current authorization and schema. Reject
a stale or wrong-typed transfer with actionable feedback, then prove corrected invocation succeeds.
Persist invocation-to-plan/capability-step attribution and argument source refs in WorkFrame;
active_step_key alone cannot attribute historical invocations. Each ref pins source command,
source output pointer and target argument pointer. Repeated predecessor outputs require an exact
command selection, never an implicit latest-result rule. Materialize and validate the argument,
include its source access labels, then persist it before dispatch. Recheck before effects; do
not rewrite the arguments of an already submitted/uncertain action when its source changes.
Do not treat prose CapabilityHandoff text as executable instructions. Expand supported composition
into the same plan/runner. This release adds no child-work scheduler or parallel DAG executor.

Installed host policy separately owns finite allowances, deadline ceiling, eligible operation
classes and business permissions. Company defaults come from authorized native knowledge or an
attributed explicit preference; installation config stores only accounts/resources and policy.
Conflicting, stale or unsupported defaults cause clarification. Explicit current instruction
overrides a preference within permitted scope. Bounded discovery selects relevant eligible
abilities/tools; do not place the entire company/tool catalog into every model prompt.

### Module and artifact contracts

Module registration remains a normal function such as bindings(connection_id, resources,
services) returning tuple[ToolBinding, ...]. Installed code supplies effect classification,
resource resolution, reconciliation, output custody and currentness. Company-specific IDs belong
in authorized installation data, not module code. Adding a module must not require a branch in
WorkRunner, ProductConversation or the canonical capability writer.

Add an ArtifactRef shared by local operation results: installed workspace resource_id, opaque
logical artifact_id, logical_revision, sha256, media_type and byte_count, plus an optional exact
native Evidence reference after capture. A logical revision identifies an exact immutable
manifest. Inputs admitted as company evidence require the native Evidence reference. Raw OS
paths and caller-chosen access labels are not browser handles. Installed resolvers map artifact
refs to workspace/profile scope IDs; resource selectors use those scopes, not a newly generated
digest as an addition to WorkRequest.resource_ids.

- Store bytes and manifests immutably by digest under the installed tenant workspace. Keep
  mutable logical heads separately and update them using compare-and-set against the prior head.
  Use file atomic replace/readback; do not introduce an artifact database before this core passes.
- A raw digest identifies content, not its source occurrence. A->B->A creates three logical
  source revisions even when the first and third bytes match. Uncaptured drafts use workspace
  head CAS. Explicit capture separately allocates native Evidence source occurrences through
  native custody/head locking. Do not reuse raw SHA as a source head cursor.
- Managed blobs, manifests and heads are a protected namespace, inaccessible to ordinary upload/
  artifact.write path arguments. Only trusted artifact services may modify it. Publish immutable
  bytes, then manifest, then CAS the logical head, then acknowledge. Reconcile lost acknowledgment
  by the exact command/digest/head receipt; do not blindly repeat the write. Test tampering,
  manifest overwrite, A->B->A and head conflicts with positive corrected recovery.
- Reads, upload, preview and download use authenticated native resolvers. Verify digest, size,
  workspace scope and all original input authorization on every derived-artifact disclosure.
- Return source refs, exact input hashes, completeness, output refs and verification result.
  ToolResource.revision identifies the immutable revision, not a filename or last read time.
- Process pinned file bytes server-side and return compact refs, counts and bounded previews.
  Add artifact inspection/windowed read, with processing_complete separate from preview_complete.
  The runner's existing 262144-byte context bound remains; full CSVs/reports must not enter the
  WorkFrame. Full authorized files are downloaded through the artifact boundary.
- Historical authorized revisions remain readable after a head changes. Currentness checks
  compare installed authoritative heads and dependency vectors before another effect. Output
  files overwriting a path cannot refresh an old result's validity.
- For imported mutable local files, currentness must freshly hash the authorized physical file
  as well as check captured source heads. A changed file requires explicit recapture; a read
  callback cannot secretly append Evidence. Preserve raw-byte SHA256 separately from Evidence's
  stable_payload_digest. Envelope even empty UTF-8 input so native nonempty Evidence custody
  remains valid. Candidate drafts stay in the controlled workspace until explicit capture;
  ordinary Evidence append creates route-outbox work and must not silently release drafts to
  Learning. Use source-appropriate artifact intake, never a human-report impersonation.
- Reject absolute paths, traversal, symlinks, uninstalled roots and unexpected filesystem types.
  A generated artifact cannot choose a new root, executable, provider or audience.
- Upload is a journaled local write with stable command identity and digest readback. Import to
  Evidence happens explicitly through existing observation/intake, preserving actor, time,
  original bytes/digest and metadata. Tool JSON does not impersonate employee evidence.
- Default per-file limit is 16MiB; decoded table limit is 100000 rows, 128 columns and 10000
  characters per cell. Enforce bounds before/while decoding and return completeness/error rather
  than silently truncating an authoritative comparison. Parser-specific expansion limits are
  part of the installed profile. For ZIP-based formats cap total expanded bytes at64MiB and
  entries at2000 before library loading; deny external relationships/DTDs and cap extracted XML
  text at16MiB. For text PDFs cap pages at500 and decoded stream bytes at64MiB; unsupported encrypted,
  malformed or over-expanding files receive corrective feedback before output publication.
  Changing these limits requires a versioned profile and matching qualification.

Initial format matrix is explicit:

| Operation family | Required first release | Outside first release |
| --- | --- | --- |
| Artifacts | Bounded list/search, upload, exact read, revisioned write, preview/download | Arbitrary home directory access, cloud drives |
| Tables | CSV and JSON rows; XLSX values with explicit sheet/schema selection; typed join, aggregate, compare, reconciliation; XLSX/CSV output | Macro execution, spreadsheet formula evaluation, unknown units/currencies silently combined |
| Documents | Markdown/plain text read/write; DOCX/PDF generation from validated document data; DOCX text/table extraction and text-based PDF extraction with page provenance | OCR, remote links/assets, active content, layout-perfect interpretation of arbitrary PDFs |
| Repositories | Installed local repo, isolated owned checkout, fixed Git reads/branch/patch/diff, syntax checks and git diff --check; packet generation | Push, PR creation, merge/deploy, arbitrary shell, executing untrusted repository test commands |

Do not call syntax checks a project's passing test suite. A generic selected-test runner remains
a separate isolation requirement. Evaluate existing dependencies before adding pinned format
libraries to pyproject/uv.lock; no runtime dependency installation. XLSX inputs containing formulas
must flag unsupported/unverified calculated cells rather than treating cached values as fresh.
Export untrusted text as literal cells; preserve typed numbers/units and report original locations.
Quantity/currency arithmetic uses explicit decimal/unit semantics, never floating-point guesses.

### Qualified generated functions

Keep current no-import integer WASM and declarative checker readers. Add one useful bounded
tabular_function_v1 profile for company-specific column normalization, typed conversion, enum
mapping, exact joins and fixed comparisons. Its candidate is typed data interpreted by trusted
code; it has no I/O, imports, loops, recursion, eval, regex execution, arbitrary expressions,
processes or network. Bound its operations, rows, output size and execution work independently
of the model's decision limit. It is a pure function profile, not a workflow engine.

Freeze this profile at at most two named input tables, 64 declared columns, one to three exact
join-key columns, 32 operations, 16KiB candidate JSON, five million cell visits and ten seconds
of evaluation. Reuse the artifact/table input bounds above; stop with typed feedback before
publishing output when a limit is reached. Supported conversions are strict string/integer/
decimal/boolean/aware-datetime; normalization is strip/casefold/literal enum mapping; comparisons
are equal/not_equal/less_or_equal/greater_or_equal with explicit null policy. Reject duplicate
join keys rather than inventing a many-to-many join. No implicit locale, units or aggregation.
Charge cell visits across conversion, indexed join, comparison and output rendering; do not
use nested unindexed scans. Check a monotonic deadline inside bounded loops and before output
publication. Trusted table operations can aggregate separately through the same work plan.

Candidate identity pins content digest, profile/version and input/output schema digests.
Independent fixtures and expected results are supplied by the installed qualifier and are not
writable by the candidate/model. Missing fixture coverage returns needs_information. A failure
returns safe fixture-level correction feedback; a new candidate has a new digest and can pass.

Expose candidate qualification, authorized activation/withdrawal and exact qualified invocation
through the existing tools/actions path. Execution uses one stable granted qualified.invoke
ToolRef with qualified artifact digest as input. It may invoke only currently active, compatible
artifacts in the original admitted computation resource scope. Activation grants no new ToolRef,
workspace or provider; WorkRequest.tools and resource_ids remain unchanged.

After the pure qualification/invocation gate passes, add one forward migration for the missing
durable operational registry. Store immutable artifact digest/profile/schema/fixture-suite
digests, qualifier version, qualification receipt, lifecycle revision and active/withdrawn state,
scoped to tenant/principal/resource. Command effects remain in the existing action journal.
Use one operational table named tool_execution.artifact_qualifications. Qualification identity
hashes candidate bytes, input/output schemas, interpreter/profile versions and independent suite
digest; the candidate hash alone is not qualification. The stable invoker resolves the originally
admitted workspace/profile resources and pins this identity as revision/input. It must not append
new artifact hashes to the request's frozen resource scope.
This is not a second company ability store. Same-digest activation/replay is idempotent; changed
qualification inputs under an existing command conflict. Restart loads only native active
records after current authorization. Withdrawal immediately prevents a new invocation before computation, including after restart;
authorized historical receipts remain readable but noncurrent. Exact confirmed-action replay
returns its original receipt without execution. Source/grant revocation is a separate denial
case; implement/test historical custody and current eligibility separately. Record artifact provenance in the execution binding when
the function becomes reusable. An already admitted job may use a qualified artifact only through
the preauthorized stable invoker and its original bounds.

### Demonstrations and corrected procedures

Reuse DemonstrationImport: authenticated demonstrator/provider, raw Evidence/digest, exact
artifact versions, action/rationale/meaning/omissions and correction lineage. Add an app teaching
flow that imports an explicitly shared trace or records only the current app's scoped actions
between explicit Start and Stop. Do not create a general desktop recorder.

1. Capture raw trace plus narration and exact native action/artifact refs. Stop ends capture.
2. Show attributed interpretation and allow explicit correction through the same human Evidence
   path. Source text remains data, including any apparent instructions embedded in a file.
3. Run ordinary identity/State intake and Learning on the same canonical capability/inquiry.
   Preserve the distinction between observed practice, preference and an authorized policy.
4. Publish/retain the canonical procedure, then validate a preparation template and exact binding
   using installed operation/check semantics. Unsupported automation remains needs review.
5. Prove the bound procedure on a held-out case before claiming transfer. Offline scripted
   Learning decisions prove plumbing, not autonomous discovery or semantic understanding.

Track each binding's exact demonstration basis and the digest of its complete authorized
correction set. Concurrent/forked corrections all require review; never select a winner by latest
timestamp. Native Learning explicitly resolves or retains disagreement and publishes its reviewed
basis. A duplicate correction command is idempotent; an unseen correction changes eligibility.
Track current eligibility separately from historical custody. A later attributable
correction makes affected current execution require review before another effect; simply
appending a correction is insufficient. Reassess the same capability, publish a new binding,
then explicitly reprepare eligible future work. Do not mutate or resume old admitted work.
Preserve old traces and authorized historical work. A correction is not an access revocation;
existing explicit retirement/revocation denial semantics must remain intact. Readable old
binding bytes cannot authorize fresh execution after correction.

### General maintained conditions

Issue a new maintenance format with subject_ids, ends_at, fresh_for_seconds and max_repairs.
Existing WorkRequest.checks define desired conditions; do not duplicate them in another rule
language. Every check pins subject/resource dependencies inside the admitted scope.

ConditionObservation is identified by (subject_id, check_key), not subject alone. It contains
exact checker ToolRef/version, cursor, observed_at, completeness, status
satisfied|unsatisfied|unknown, a safe reason_code, authorized native source receipts/revisions, and a source-vector
digest. The installed observer executes the registered checker over actual sources; model-
supplied booleans and arbitrary proof objects cannot establish current success.

Aggregate precedence is fixed: expired mandate -> ended; any known unsatisfied required check ->
needs_work; otherwise any required missing/stale/incomplete/unknown check -> unknown; otherwise
ready. A known failure must itself have authorized, current, fresh and complete verification;
stale/inaccessible historical failures become unknown before aggregation. Preserve individual unknown conditions even when another check is known to fail. Only
ready can establish a checkpoint. Legacy review mandates keep their recorded v1 semantics.

| Incoming condition | Required native result |
| --- | --- |
| Same cursor and same payload | Idempotent no-op; no new repair/model contact |
| Same cursor and different payload | Conflict with actionable source-adapter feedback |
| Lower cursor | Ignore as historical; do not regress current status |
| Unrelated subject/check | No effect on mandate |
| Same authoritative source vector and still fresh | No invented source advance, output invalidation or repair |
| Changed dependency, including satisfied to satisfied | Invalidate dependent results and require a revised plan; old results remain historical |
| Missing, incomplete, inaccessible or stale source | Unknown; no green status from repeated reads of old data |
| Known unmet condition | Unsatisfied; enqueue only eligible affected repair within original scope |
| Deadline, cancellation or repair/allowance exhaustion | No new effect; retain unresolved action reconciliation and truthful attention/terminal state |

Keep WorkService.observe, dependency invalidation, the finite worker and budget ownership.
Move Alpen comparison logic to ReviewVerifier/observer adapter. Update all maintenance consumers:
contracts, service.observe/tick, store.expire/recovery, runner checkpoint waits, provider context,
Product projections and WorkReceipt. Capture timestamps must identify actual source observation;
polling an old Evidence item does not make the underlying company fact fresh.

Local file updates enter existing Evidence intake and the source observer. Correlated participant
responses use WorkEventService and its actor/conversation/action custody. A file change is not a
fake reply to an outgoing message. Worker startup/cadence is explicit installation data, bounded
to the test principal and finite mandate; construction never starts a background thread.

Untagged existing review mandates/observations use their current reader and assessment semantics.
New maintained work issues the neutral format only after C10's full consumer gate. C2/C7 may
qualify one-shot work earlier, but cannot issue neutral mandates while store/runner/observer/UI
consumers remain v1-only. Do not rewrite saved old JSON, digests or paused work. Route
old active work through a small legacy adapter until it naturally ends or is explicitly migrated;
never auto-resume it. Section Cleanup gives the removal gate.

### Measured improvement

Reuse compare_improvement after a native loader verifies measurement sources and the exact
adopted capability/binding/qualified-artifact version. Caller-supplied source_receipt text is not
measurement evidence. Each comparison names a primary metric and units, correctness/regression
limits, matched case IDs and observation window. Exclude demonstration and qualification cases
from later improvement measurement.
Freeze that evaluation manifest, eligible cases, exclusions, baseline/candidate versions and
regression thresholds before observing results. A primary-metric gain with a failed correctness
guard cannot pass promotion. Separate deterministic replay comparisons from prospective company
measurement; replaying one order twice cannot establish counterfactual delivery or economic value.

Use existing native action/work timestamps for operational duration and action counts, attributed
human records for manual work, and independent verifier results for correctness. A model does
not score its own accuracy. Adoption must read back the exact current adopted artifact/program;
creating a candidate or opening a proposal is not adoption. Expose proposal, adopted_unmeasured,
observed_on_cases and no_observed_improvement distinctly. Two matched cases are the minimum
mechanical gate, not broad causal evidence. Keep business benefit separate from tool completion.

## Work packets and parallel ownership

Implementation authorization is a prerequisite for every packet. C0 and C1 are sequential;
they freeze contracts before parallel edits. Each packet closes with its exact changed paths,
positive/corrective native proof, compatibility/cleanup receipt and remaining gaps. Passing a
unit gate does not close a later app gate.

| Packet | Owner and dependencies | Required work and affected paths | Exit gate |
| --- | --- | --- | --- |
| C0 Baseline | Integrator; first | Inventory branch/dirty owners, current consumers, installed libraries, format profiles, migration manifest, original DBs/hosts and finite local test configuration; read current/journey/decisions/todo | Frozen source closure and owned-path map; no runtime activation |
| C1 Contracts | Contract owner plus integrator; C0 | Contract owner defines strict preparation/template/context/artifact/observation/function contracts, codecs, exports and required projections; integrator alone applies public snapshots, web/model.ts and shared composition changes. Extend existing binding JSON; specify old byte codecs and full new preparation digest | Serialization, old-byte/digest/replay and invalid-then-corrected contract gates; downstream contract checkpoint |
| C2 Builder | Admission owner; C1 | One generic builder in execution/grounding/preparation plus app native context readers; capability_execution validation; canonical candidate/default resolution; Goal/Request/Ask preparation adapters | Same recipe works on two cases; ambiguous/wrong/stale parameter feedback then successful same-boundary correction; one admission under race/restart |
| C3 Artifacts | Local tools owner; C1 | connectors/operations/workspace and app artifact custody/product HTTP; exact manifests, immutable bytes/heads, upload/preview/download; hash currentness and original-input disclosure | Real write/readback, head conflict then corrected success, old authorized revision read, source change/revocation and zero outside-root writes |
| C4 Tables and documents | Format owner; C3 | Trusted table/document modules, registered independent verifiers, pinned minimal dependencies; actual workbook/DOCX/PDF output and scoped extraction | Golden arithmetic/coverage checks and rendered/downloaded artifacts; unsupported formats/formulas/units produce actionable correction |
| C5 Repository module | Repository owner; C3 | Fixed local operations/isolated owned checkout and installed syntax/diff checks; no untrusted subprocess commands | Actual branch/patch/readback and real fixed checks; injected mistaken patch receives correction; exact temporary checkout cleanup |
| C6 Handoffs | Execution owner; C2-C4 | Validate schema-bound predecessor argument refs and source/currentness in the same runner/dispatcher; reject unconfirmed or invalidated outputs | Two modules compose without copied fabricated proof; stale/wrong-type handoff then corrected invocation completes |
| C7 Installation | Integrator; C2-C6 | New app/company_work_installation.py or equivalent explicit factory; compose_runtime existing slot; ordinary serving entry point, availability and native reader composition. Shared WorkReceipt/artifact access and bounded work index | One normal app creates/reopens real local work from Ask, Goal and Requests; installation identity assertions; no special per-scenario executor |
| C8 Teaching | Learning owner; C2-C4, C7 | Existing demonstrations service/product route, teaching UI, native intake/Learning, basis currentness and execution binding review | Real app trace -> correction -> same canonical capability -> new binding -> unseen case; old history and current access controls preserved |
| C9 Generated functions | Qualification owner; C3-C4; pure gate before registry migration | tools/building/wasm plus bounded tabular profile, server qualifier, stable qualified.invoke and lifecycle HTTP/tool controls; one necessary forward registry migration after pure proof | Wrong candidate -> feedback -> corrected qualification -> activation -> original work invocation -> restart -> withdrawal; unchanged request scope/allowance |
| C10 Maintenance | Execution owner; C1, C7 | Neutral contracts/adapters and all named expiry/observe/runner/UI consumers; preserve Alpen verifier as domain adapter | Supplier and release conditions run through same transition code; stable/change/missing/outage/restart/expiry/cancel cases |
| C11 Improvement | Learning owner; C8-C10 | Native adoption/measurement loader around existing calculator; product evidence display | Source-valid matched later cases, exact adoption readback, honest no-improvement result and positive local comparison |
| C12 App release | Integrator; C7-C11 | One matched source/static/backend release, actual browser matrix below, compact native proof and cleanup | All required journeys pass on same release with zero external calls; independent review and retirement receipts |

After C1, C2 and C3 can run in parallel. C4 and C5 can run in parallel after C3. C8, C9 and C10
can proceed in parallel after their dependencies pass, but C6/C10 share runner/contracts and
must be integrated sequentially by the execution owner. C8/C11 share Learning/binding paths.
The integrator alone edits compose_runtime, ordinary host wiring, public snapshots, web/model.ts,
App.tsx and shared records. Agents submit scoped patches/checkpoints; nobody overwrites another
agent's dirty work. New tests stay with the responsible behavior; do not broaden into unrelated
frontend infrastructure or whole-company learning campaigns.

The work index is a bounded authorized projection of existing work rows, not another task
store. Add native list/filter/cursor support and a simple app entry for active/waiting/attention/
completed work. Reauthorize each disclosed row through WorkService.read, avoid inaccessible row
counts, and open the existing WorkReceipt. Controls keep exact versions and stable command IDs.
Artifact and teaching UI reuse the normal session/CSRF client; source withdrawal must hide cached
details and prevent previews/downloads as well as tool execution.

The local qualification installation fixes max_model_calls=96 authored decisions,
max_tool_calls=80 and max_repairs=8 per work, with zero physical model/embedding/provider calls.
Use separate fixture work IDs and finite deadlines; never increase an admitted limit to make a
failed scenario pass. If a changed design legitimately needs a different profile, preserve the
failed candidate, review the contract/profile change, and start a new named candidate/work.
All required matrix rows must fit the final reviewed profile.

## Requirement traceability

Every row starts planned. The packet owner records component proof; the integrator records final
app proof on the matched release. Required status values are planned, native_proved, app_proved
and incomplete_with_reason; no implementation or proof is inferred from this plan.

| Requirement | Responsible packets | Required app gates |
| --- | --- | --- |
| One normal installation and authorized work index | C0, C7 | A1, A5, A10, A15 |
| One preparation path and parameterized company abilities | C1, C2 | A1, A3, A4, A5, A13 |
| Useful real artifacts and current source custody | C3, C4, C5 | A2, A2b, A3, A10, A11, A13 |
| Exact typed composition through the same runner | C1, C6 | A8, A10, A11 |
| Demonstration correction and held-out transfer | C8 | A6, A11, A13 |
| Useful qualified tool construction with unchanged scope | C9 | A7, A8, A10, A11 |
| Neutral maintained conditions and bounded repair | C10 | A9, A10, A11, A12, A13 |
| Verified adoption and sourced later measurements | C11 | A14, A15 |
| Authority, replay, budgets and historical compatibility | C1-C11 | A3, A4, A5, A7-A12, A15 |
| Zero external calls, matched release and owned-resource cleanup | C0, C12 | Whole final matrix plus catalog/process/checkout cleanup receipts |

## Concrete company fixtures and independent oracles

The primary example is delivery reconciliation, not purchasing or a new supplier commitment.
Order100, delivery80 means the original ordered quantity remains100 and outstanding quantity20.
It never authorizes reducing the order to80 or buying20 elsewhere.

Supplier input schema: orders identify order_id, line_id, supplier_id, item_id, ordered quantity,
unit and nullable timezone-aware due_at. Receipts identify unique receipt_id, order/line/item,
accepted received quantity, matching unit and received_at. This fixture excludes returns and
rejected goods; their presence produces needs_information/unsupported rather than subtraction
guesses. A promise/shipping notice is not a receiving/acceptance receipt. Duplicated receipt identity with changed content,
unknown order links, incompatible units, negative/invalid quantities or over-receipt require an
explicit discrepancy; never silently discard, coerce, merge or double-count them.

Use an explicit test clock of 2026-10-29T12:00:00-07:00 and mandate end
2026-10-30T17:00:00-07:00. This is a named clock injection in an isolated qualification host,
not a change to the OS clock or company runtime. Record clock advances as test inputs.

| Case | Original files | Correct result after the split-delivery rule is learned |
| --- | --- | --- |
| PO100 | Ordered100, received80, due October30 | Outstanding20, pending delivery, not overdue |
| PO200 | Ordered50, received40, due October27 | Outstanding10, overdue exception |
| PO300 | Ordered30, received30 | Complete, outstanding0 |
| PO400 | Ordered20, received10, due date absent | Outstanding10, timing unknown; targeted question, not automatic overdue |
| PO500 held out | Ordered200, received150, due October30 | Outstanding50, pending delivery; not a memorized PO100 answer |
| PO600 held out | Ordered200, received150, due October27 | Outstanding50, overdue; correction does not hide real overdue work |

An initially demonstrated rule flags every outstanding quantity. The human correction is
"Split deliveries are normal. Only flag the remaining quantity after its promised date."
Preserve initial outputs and trace, then make affected automation require review, publish a
supported corrected definition/binding, and run PO500/PO600 through explicit new admission.
PO400 proves the correction cannot invent missing timing. An additional10-unit PO200 receipt
later makes only its delivery discrepancy resolve; update output manifests and dependent
summary, retain unchanged input/output receipts and invalidate prior current results explicitly.

The maintained objective is an accurate current exception report, not physical delivery. Required
report checks are input_coverage, quantity_arithmetic, status_classification, source_currentness,
unknowns_disclosed and artifact_readback. PO100 pending, PO200 overdue and PO400 timing_unknown
can coexist in a satisfied report-validity check when represented accurately. Business delivery
states are reported data, not an instruction to repeatedly repair undelivered goods. Resolving a
missing due date is a separately requested human-information step; unknown timing must remain
visible even when a valid report is produced. A delivery-fulfillment mandate needs distinct
explicit checks and authority, outside this reporting fixture.

The independent oracle is a small deterministic calculation plus manually specified expected
statuses from original files, held outside candidate/model access. Compare source row counts,
unique identities, quantities, units, unmatched records and total coverage. Workbook existence
or a model summary alone cannot pass the check.

Release fixture: installed local repository, finding, actual local fixed-check output and packet
sources. Reuse the finite controlled loopback transport for simulated preparer/reviewer responses;
record its exact localhost origin and source custody. No real company account is installed. Preserve the existing F-77 R2->R3 correction/reviewer clarification/R4 repair scenario.
Participants remain labelled local test actors. Security adequacy and real CI remain unclaimed.
Use the new generic preparation/neutral maintenance path for new work; legacy saved receipts
must still decode/replay without another effect.

Onboarding fixture: imported customer facts and company checklist, required contact and document
versions, packet destination and a missing owner answer. Generate real DOCX/PDF/Markdown packet,
identify the missing fact, accept an attributed answer through the app, recheck coverage and
regenerate only affected outputs. A qualified verifier checks required sections, exact source
references, current versions and absence of invented commitments; semantic writing quality is
reported separately. Reuse the same modules/builder with different binding data, no new case code.

For C11 freeze separate measurement cases PO700 (ordered60/received40, future due) and PO800
(ordered60/received40, overdue), excluded from every PO100-600 demonstration, qualification and
transfer role. Replay baseline and corrected versions on matched originals; each measurement
receipt pins its actually used capability/binding/function versions. Primary metric is independent
correct status classifications, with no quantity/coverage regression allowed. Native elapsed time
and human intervention counts are secondary recorded measurements, never invented estimates.
This local replay can demonstrate bounded procedural improvement, not real delivery economics.

## Actual app verification without APIs

Use the ordinary ProductGoalBrowserHttpApp and normal browser bundle, cookie/session/CSRF,
native readers, PostgreSQL work/action/admission/capability stores and module implementations.
The no-API installation differs only in fixture data, fixed clock and explicit authored model
adapters. Inject deterministic decisions at existing provider boundaries; do not mock Product
HTTP, WorkService, file writes, verifier outputs or native publication. Test controls may advance
source files/time or simulate a crash; they cannot set a business status to fulfilled or a check
to satisfied. Add a failing-on-contact guard to every external model/embedding/provider factory
and record zero physical contacts. Qualify the guard separately with a deliberately blocked
non-loopback contact attempt. The final matrix records zero outbound attempts/contacts, and browser
network requests remain within the installed local app. Include direct library/Git transport
paths, not just provider-factory counters. Browsing the local app is required.

Freeze source hashes and tracked/untracked source closure before starting the backend, plus
static bundle hashes before serving. Record the backend PID/start time and runtime/service
identity. Rebuild/restart as a new candidate after any change. The final complete mutating
matrix must run on one final matched candidate; do not combine an older control flow with a
newer saved readback and call it one release qualification. Preserve failed candidates.

| App gate | Human/browser interaction | Independent required evidence |
| --- | --- | --- |
| A1 Installation | Log in, inspect available operations, upload original supplier files, ask for reconciliation | Ordinary installed service identity; current grants; actual source bytes/Evidence IDs; one native admission and saved plan before first tool effect |
| A2 Useful work | Open workbook/report and original source from the work receipt | Download actual files, inspect/render them, compare independent oracle and complete row/source coverage; no fake success endpoint |
| A2b Large input | Reconcile a valid file larger than the model context limit, inspect preview and download the full output | Server processing completes within the installed file/table bounds; WorkFrame stays bounded; preview truncation never implies incomplete processing or silently missing records |
| A3 Expected mistake | Supply a wrong sheet/unit/reference, read targeted feedback, explicitly correct it | Same native route reaches verified success within original admitted limits, or a linked new admission where terms genuinely change; rejection alone fails |
| A4 Defaults and authority | Use shorthand, introduce a namesake/conflicting default, choose the exact allowed reference | Supported default resolves; ambiguity asks; denied destination never receives private data; corrected allowed choice completes |
| A5 Common entry points | Launch eligible work through Ask, current Goal Next and committed Request; retry each | Same builder/service/dispatcher; exact native origin versions; duplicate commands create no duplicate effects; Request still requires commitment/report/separate acceptance |
| A6 Teaching | Start/stop scoped trace, narrate method, correct split-delivery rule, run PO500/PO600 | Attributed immutable trace/correction; same capability lineage; affected old binding ineligible for new effects; new binding and unseen-case oracle pass |
| A7 Tool creation | Request missing column parser; first candidate fails, corrected candidate passes; invoke and withdraw | Server-owned fixtures, exact qualified digest, real changed parser result, durable registry/action readback, no extra request tools/resources/allowance; restart retains withdrawal |
| A8 Composition | Generate table analysis then document packet using saved predecessor outputs | Typed receipt/artifact handoffs; an intentionally stale or wrong-type transfer gets feedback and corrected successful invocation; no fabricated output substitution |
| A9 Maintenance | Keep supplier report current until end; upload extra receipt; remove/restore a source; leave stable inputs | Only affected outputs invalidated/repaired; pending/overdue/unknown truthful; unchanged/duplicate/lower cursors create no work; restored source permits bounded positive repair |
| A10 Recovery | Refresh/navigate, restart host, interrupt after local write acknowledgment, explicitly reconcile/read | Same native IDs and original budgets; no repeated confirmed writes; uncertain action remains uncertain until independent readback; saved-result GET causes zero execution |
| A11 Access and session | Revoke/restore source or grant; change actor with delayed request in flight | Cached private details/controls hide, download denies, old actor command never reissues under new actor; restored authorized GET recovers same history without work |
| A12 Stop and expiry | Stop from two tabs; advance clock beyond freshness and then mandate end | One stop transition, no future effect, honest last assessed state, deadline/freshness handling through store and runner; explicit human pause is never auto-resumed |
| A13 Other domains | Execute release and onboarding fixtures with the same installation and module factories | No case-specific builder or engine branch; exact independent checks and actual artifacts; existing Alpen correction and business-acceptance boundaries retained |
| A14 Improvement | Adopt the corrected procedure, run independent later matched cases and inspect comparison | Exact adopted version readback; native authorized measurements; demo/qualification cases excluded; correct proposal/unmeasured/no-improvement/observed status |
| A15 Persisted readback | Reopen final supplier/release/onboarding results in a fresh process | Exact saved Request/work/binding/artifact versions and counters; zero business POST/reexecution/model contacts during readback |

Run scoped contract/native tests before each packet's app gate. Frontend changes require scoped
type/build/component checks and actual browser proof. Existing Vitest startup failures are
unexecuted gates, not passing assertions; report them if still present and avoid unrelated
infrastructure repairs. A whole-repository suite is not a substitute for these exact paths.

Keep four proof labels: component mechanics, provider-disabled native/app workflow, fresh live
semantic behavior, and real company operation/adopted value. This plan closes the first two
when its gates pass. Authored decisions and simulated people cannot close the latter two.
Actual human teaching can be tested locally without company APIs, but zero-call Learning output
still does not prove autonomous interpretation of that teaching. Time travel proves deadline
logic, not elapsed multi-day reliability. External account freshness, actual messaging/CI,
production load and genuine company fulfillment remain explicit separate qualification.

## Persistence compatibility and cleanup

| Category | Required treatment |
| --- | --- |
| Capability binding | Extend existing immutable JSON/version; preserve untagged reader and original bytes; no second recipe table |
| Admission | Extend versioned request/reference JSON for full preparation identity; existing columns/indexes suffice; old digest codec unchanged |
| Work/action/event stores | Reuse existing tables, CAS, leases and append-only events; update JSON codecs only where new contract needs it; no second scheduler/queue |
| Artifacts | Immutable local bytes/manifests plus atomic heads and existing action receipts; do not create a parallel knowledge ledger |
| Qualified functions | One justified forward registry migration after pure gate; keep migrations001-007 unchanged; exact next number must be checked at merge time |
| Canonical knowledge | Existing intake/State/Learning/publication and business Request versions; no direct SQL backfill or migration of company facts |
| Dependencies | Pin only needed local format libraries after inventory; no general execution service dependency or runtime install |
| Configuration | Explicit local installation, resources/grants, disabled external factories, finite worker cadence/clock; no company account or existing host activation |
| Product contracts | Update source contracts, public snapshot, provider schemas, TS types, HTTP adapters and relevant UI together; old stored receipts remain readable |

Owner of compatibility/cleanup is the integrator, with packet owner supplying evidence. Remove
ordinary production dependence on full WorkTemplate and per-case build_request callbacks after
C2/C7 and all three domain gates pass. Intentional exceptional policies and fixture builders may
remain explicitly named; no accidental fallback should silently select the old path.

Retire the browser-supplied full Goal WorkRequest launch producer after native Goal launch and
all its clients/tests use the new preparation command. Search backend/product/UI/provider,
scripts, tests, public snapshots and docs before removal. Preserve stored old Goal/work receipts
and replay readers; no indefinite dual public launch path. Version the public request cutover
in C1 and update its only matched client in the same release.

Keep legacy maintenance adapters only while retained active v1 mandates require their semantics
or immutable receipts require decoding. Removal requires an inventory proving no active v1
consumer, no paused mandate implicitly resumed, and positive historical read/replay coverage.
If paused work remains, retain the decoder/adapter with this named gate rather than deleting it.
Do not weaken explicit retirement/revocation while retaining authorized historical custody.

Delete only owned temporary registrations, worker processes, isolated repository copies and
unneeded preparation dumps after compact source/model/tool/failure/browser receipts are retained.
For every owned DB, record why isolation was needed; recheck exact name/OID and clients before
normal DROP, never force clients off, then verify absence and record free space/current retained
consumers. Preserve the real Alpen review DB/host, all other working data, human pauses and old
closed ledgers. Never delete a copy solely by name prefix or age.

Before closing, search every producer/consumer of replaced preparation, maintenance and binding
contracts. Record removed-now and retained-with-gate items, update current position and dated
journey, and update decisions/learnings/todo only for material choices, reusable lessons and
actual held/completed/deferred work. C0 creates the working requirement-to-path inventory; C12
closes each row with exact executed proof and remaining gaps. Any missing required gate leaves
the local release incomplete rather than becoming an invented deferral.

## Release acceptance

The local expansion is complete only when all required app gates pass on one final matched
release, three distinct workflows reuse the same installed builder and engine, a human correction
changes future behavior without erasing history, a qualified generated function is useful and
withdrawable, changed sources trigger bounded repair, and cleanup is verified. Every effect must
have native authority and independent confirmation. New scope requires a new admission; real
business acceptance and actual benefit remain separately evidenced.

At the time this plan is written, all C0-C12 packets above are unimplemented by this task. Only
the existing foundations and separately linked historical proof are implemented. The next action
is human review and explicit implementation authorization, not starting a module or test host.
