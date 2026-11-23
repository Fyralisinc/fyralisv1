# Unified release and individual founder access

Current status: the authorized provider-disabled local release/access slice is implemented and
qualified as release06. [Executed requirements, source mapping, cleanup and remaining gates](../reports/unified-release-individual-access-20261106.md).
The original plan and planning-only hold below preserve chronology; deployment, actual company-data
migration/grants and live-model execution remain outside this completed local implementation.

Implementation resumed on 2026-11-06 by explicit human instruction: implement P0–P5 with models
disabled, preserve existing data/pauses, verify two users end to end, and do not deploy. The original
planning-only status below records chronology; it is superseded only within that authorized scope.

Date: 2026-11-06, America/Los_Angeles. Status: detailed implementation plan only.
The human explicitly requests planning first and no implementation. No phase below is executed
or authorized by this document. Implementation awaits a later instruction; hosting, company-data
transfer/migration, actual user grants, provider spending and other human pauses retain their
separate authority. Proposed filenames and contracts below do not yet exist unless identified
as existing.

## 1. Outcome and smallest acceptance gate

Produce one reviewable release of the existing founder product. It serves its own frontend and
native API against a matching database, and two named people sign in independently with the
correct identity, source access, personal Goals and permitted actions. A stale browser tab must
neither display another person's response nor submit its old command as that person. Logout,
service restart, permission withdrawal/restoration and permitted correction have explicit outcomes.

The first delivery is provider-disabled local qualification plus a deployment-ready artifact.
It does not establish fresh answer quality, autonomous Work capability, public hosting or actual
employee adoption. Existing single-operator operation stays supported; team access becomes another
input to the same composition, not another product or account system.

Before changing runtime code, reproduce two focused failures through actual interfaces:

1. Launch the existing company entry with two synthetic profiles and traverse credential login →
   native personal/Goal/original reads. It currently accepts only one principal/actor/token setup.
2. Pair backend release A with frontend release B. Current startup verifies migration checksums
   and snapshots static files, but does not bind those assets to the runtime's source release.
   Demonstrate that missing binding without inferring an unobserved data-loss incident.

The smallest positive gate must then accept matching bytes, start the actual company launcher,
log in A and B, read their allowed native records, reject an unauthorized source, explicitly
restore its permission and read it successfully. Unit-only routing or rejection-only checks
cannot substitute for this gate. No model contact is needed.

## 2. Verified starting position and relevant incidents

| Existing evidence | Implication for this change |
| --- | --- |
| Current branch is `codex/company-harness-20261023`; inspected HEAD is `48b73198`. Runtime/UI/docs contain substantial later dirty and untracked work. | Record exact incoming bytes and independent behaviors before selecting a release. HEAD alone is not the current product. Recheck at implementation start. |
| [Current context](../learnings/current.md), including the November 6 Goal changes. | Preserve the latest accepted UI and all independent fixes/assertions. Do not restore a whole older directory. |
| [Saved-read qualification](../reports/first-read-latency-20261104.md). Preview 5192 uses current UI plus schema-bound 5193 reads and original 5176 routes. | This split is an intentional local review arrangement, not the unified pilot architecture. Its saved database was rejected by the full current schema guard. |
| `scripts/serve_company_preview.py`: one policy, one actor/principal, one token; `compose_runtime` receives numerous bound authorizers and personal actor inputs. | A login router around that unchanged runtime is insufficient. Every profile needs the correct complete runtime/policy pairing. |
| `src/fyralis/product/session.py`: existing credential exchange, opaque in-memory cookies, Origin/CSRF checks, logout and `ProductOperatorRouter`. | Reuse this boundary. Sessions intentionally disappear on process restart. Router credentials select server-owned profiles; request bodies cannot select authority. |
| `scripts/serve_capability_pilot.py` and the four-operator native HTTP proof. | Named routing already works for a narrower surface. Do not use that as proof that founder Home/Ask/Work composition is multi-user. |
| Client session comparisons mainly use `actor_object_id`; generic request success returns a TypeScript cast; query keys are mostly not identity-scoped. Product events use cookie-based `EventSource`. | Inventory reads, late results, mutations, recovery bookmarks, caches and streams. Actor-only comparison and logout cleanup alone do not establish safe account transitions. |
| `preview_host` rewrites session operations/owner options after session generation and has host-wide company/work switches. | Validate the final emitted contract. Effective permissions must be the intersection of host admission, per-profile policy and actual service availability. |
| `assert_preview_schema`, strict migration bundle/checksums and `scripts/check_package.py` already exist. | Extend existing mechanisms; do not add another migration engine. Wheel qualification alone does not include the launcher `scripts` or built frontend. |
| [Hosted pilot plan](alpen-hosted-pilot-20261102.md) and [runbook](../runbooks/alpen-hosted-pilot-20261102.md). | Public-origin/session mechanics have bounded native proof; service examples are not installed hosting. |
| [November 6 unfamiliar-Work gate](../reports/unfamiliar-company-work-real-model-20261106.md) failed before paid dispatch. | Keep the authoring-context/child-reference defects visible. This release/access plan neither repairs them nor claims that arbitrary new-method composition works. Do not borrow its allowance. |

These repeated mismatch lessons become executable mixed-release, final-session-contract,
cross-account late-response and complete-policy-composition gates below. No claim is made that
all existing runtime behavior has been audited.

## 3. Scope and recommended design

### Release identity and database alignment

Use a versioned source release at its final absolute path, consistent with the existing
`/opt/fyralis/releases/<release-id>` runbook. Include the reviewed runtime source, required launcher
scripts, packaged resources, unchanged migration bundle, lockfiles and built `web/dist` in one
artifact. Install dependencies from the frozen locks; verify actual imports resolve inside that
release. Retain the wheel/resource check; a wheel alone is not the deployable founder service.
This promises a repeatable build procedure and exact delivered-byte provenance, not unmeasured
bit-for-bit reproducibility across operating systems.

Add one small typed release manifest and verifier, tentatively in
`scripts/company_release.py`, with a thin preparation command
`scripts/prepare_company_release.py`. Required contents: format version, release ID, reviewed
source revision/inventory digest, Python/frontend lock digests, launcher/runtime/resource and
frontend file digests, expected migration-set digest and session contract version. Secret files,
database dumps, company records, provider receipts and local preview artifacts are excluded.
Build the frontend with the same public release ID and record its exact assets. Validate all
startup-critical files, referenced assets and required packaged resources before accepting traffic.

The launcher checks manifest → installed source/assets → applied database migration identities
and checksums. Missing files, mixed releases, unknown/changed history or incomplete migration
state stop startup with corrective instructions. No automatic migration, weakened checksum guard,
fallback to old services or runtime method injection. Developer single-operator preview may stay
manifest-free; the explicit team/pilot configuration requires a complete release manifest.
That is a supported development mode, not a temporary pilot bypass.

First inspect the selected database's actual applied migration rows read-only. Determine whether
the gap is an ordinary forward prefix or incompatible historical bytes. Freeze that exact baseline
and pending list; do not hardcode today's migration count. Rehearse forward migration, interruption,
transaction rollback, successful correction and replay on a populated synthetic baseline using
the existing migration engine. A checksum conflict needs a separately reviewed resolution, never
an edited historical migration or an invented applied row. No new domain migration is expected
for release identity or user sessions. Actual Alpen upgrade/transfer is a later data operation.

### Individual access and runtime composition

Extend `serve_company_preview.py` with an explicit `--operators-config` input, mutually exclusive
with the single-profile identity/token/grant arguments. Keep shared database/company/origin/release
settings at host level. A small typed configuration maps each private credential-file path to:

- Existing `PrincipalContext` including tenant, policy version and approved compartments.
- Existing canonical Person actor, unique principal and actor within this first pilot roster.
- Explicit Goal read owner sets and existing per-operation owner/provider/resource grants.
  Do not grant all owners merely because a Person or Goal exists.

All profiles belong to one selected tenant/company. Validate unique nonempty credentials,
canonical in-tenant Person actors, referenced owners/providers/resources and incompatible settings
before serving. Keep credentials private and out of URLs, source control, receipts and browser
storage. The roster is trusted configuration of approved access, not proof that approval occurred;
source labels/entitlements remain enforced by their native readers. Names and canonical Person
identity grant no source compartments or execution roles by themselves.

The initial roster is deliberately small (two users in qualification; a few named pilot users).
Measure startup/runtime allocation for that roster before increasing it. Separate runtimes do not
justify repeated unbounded tenant-index warming or a pool/worker per person. Reuse only genuinely
principal-independent infrastructure; preserve fresh native authorization on every released read.

Extract the current one-profile construction into one direct builder reused by both modes.
Create a complete `compose_runtime`/`GoalHostPolicy` pair per profile; route through the existing
`ProductOperatorRouter`. Explicitly carry every current authorizer, person owner/actor setting,
product service and, where configured, existing Work installation binding. Avoid a global mutable
current user, a union-of-all-users policy, or a shared runtime whose closures still capture A.
Use one host database pool and close it once. Keep bulk-read admission and four-read card overlap;
do not multiply pool limits or finite workers by the number of profiles.

The per-profile builder's explicit wiring checklist comes from the current composition call:

| Current input group | Required identity/authority preservation |
| --- | --- |
| `goal_gap_reader_authorizer`, `goal_graph_reader_authorizer`, personal owner/actor inputs | Each person's native reads and Home projection; no reuse of another profile's closures |
| Gap, worker, declaration and clarification authorizers | Exact allowed owners, attributed Person and existing maintenance admission |
| Graph, authority binding, decision, delegation and scenario authorizers | Every current named command boundary, including denied and corrected commands |
| Outcome, outcome-observation, Next and Next-inquiry authorizers | Existing read/write distinctions and exact native request/receipt scope |
| Capability authorizer and capability Learning principal | Explicit provider/roles/resources and separately configured Learning identity; no inferred company-wide grant |
| `ReviewedCompanyWork`, installation and demonstration authorizer | Bind the correct policy before runtime attachment; keep approved resources and teaching scope |
| Semantic/Goal configurations, question embeddings and provider adapters | Existing transport distinction and provider-disabled defaults; one admitted host accounting boundary if later enabled |
| Pool, packaged signal catalog, tenant question-index warm and shutdown | Share only principal-independent resources; bound repeated startup work and preserve fresh read admission |

Team mode starts with providers and company/Work writes disabled. Existing opt-in operations
must still compose correctly and preserve their single-user semantics; do not silently advertise
an operation whose per-profile native path is unqualified. Provider-free synthetic tests may
exercise explicitly admitted commands with existing deterministic fixtures. No new admin UI,
signup/email service, OAuth/SSO dependency, password database or grant-editing API is proposed.

Use individually delivered random access secrets for this narrow pilot, matching existing login.
Adding/removing a user or rotating a credential is a reviewed roster change plus controlled service
restart; all old sessions then expire. Do not claim instantaneous hot revocation or persistent
sessions. A change to an existing native source entitlement must take effect on the next native
read. This distinction belongs in the operator runbook.

### Session contract, account changes and private writing

Add a typed versioned session view in `src/fyralis/product/session.py`, mirrored and runtime-decoded
with the existing frontend Zod dependency. Include authenticated state, a complete server-issued
tenant/principal/actor identity for founder profiles, a policy/config revision, a non-authorizing
opaque session-context value, CSRF token, effective operation map and allowed options. Generic
actorless local readers may have an explicitly absent identity; team startup must reject that.
Update every active constructor and frontend fixture for the declared contract. Never append
unchecked metadata after validation; revalidate the final response after any wrapper restrictions.

Use the session-context value to bind subsequent browser API requests to the session the page
actually loaded. A mismatched cookie/context is rejected before native dispatch, including reads;
it cannot become a command under the newly logged-in user. The context is not a credential and
never grants access without its cookie. Credential login and session status are bootstrap routes.
Keep Origin and CSRF independently required for mutation/logout. A single bounded CSRF refresh
may retry only a demonstrably unexecuted identical command with unchanged full identity/context;
otherwise require fresh review. Do not replay on an arbitrary 401/403, timeout or server failure.

Carry this binding through shared `request()`, Ask's fetch stream and product invalidation events.
Native `EventSource` cannot set the proposed header: use a small fetch-stream consumer at that
one boundary, preserving existing event names, publication sequence deduplication, reconnect and
fresh-authority behavior. Do not put credentials or context in event URLs. Abort streams and
discard late responses when the page session changes. No general streaming framework is needed.

On identity/context change, cancel reads, close streams, discard late mutation completions,
clear identity-owned queries/mutation results and reset route/receipt recovery before rendering
the next workspace. Include Work/workflow queries, not just `productReadKeys`. Use the full issued
identity for the private draft provider and recovery keys. Same-person navigation retains exact
writing, request IDs and source context; a different person never receives them. A generic
cross-tab session-change notification may trigger revalidation, but server binding is authoritative.

Private text remains in the current app lifetime, with no new browser-storage or server-draft
system. Explicit logout with unsent writing retains the existing review/cancel/discard safeguard.
For involuntary session loss, suspend the old workspace and keep its in-memory drafts out of view;
offer same-identity reauthentication to recover them. Logging in as another identity explicitly
discards that suspended local writing after review. A full reload/process loss cannot recover
these private drafts and must not be described as durable saving. Recorded native work/answers
retain their existing server recovery and fresh authorization requirements.
Keep only the current person's suspended draft state above the auth rendering gate; do not add
a multi-account draft vault. A matching person may receive a newly issued session context without
losing that writing. No native command is automatically replayed after reauthentication.

## 4. Lifecycle and affected-path inventory

| Category | Add/modify | Supersede/remove | Deliberately preserve / cleanup gate |
| --- | --- | --- | --- |
| Release/build | Proposed release manifest/preparer/verifier; frozen install/import and asset checks; `scripts/check_package.py` only where its resource scope needs extension | Pilot deployment from arbitrary source/static roots | Current lockfiles/dependency choices; no new build service or container platform |
| Runtime composition | `scripts/serve_company_preview.py`, proposed `scripts/company_host_config.py`; shared one-profile builder, router, one pool/shutdown | Single operator as the only founder deployment option; any implicit all-owner grant in team mode | Supported explicit single-operator/local mode; full existing authorizer wiring |
| Session/HTTP | `src/fyralis/product/session.py`, browser constructor and availability in `src/fyralis/product/goals.py`, final session handling in `preview_host` | Actor-only browser identity; unchecked final session fields | Existing cookie/Origin/CSRF implementation, opaque sessions, native principal authorization |
| Typed consumers | `web/src/model.ts`, `web/src/api/client.ts`, `web/src/app/useProductData.ts`, App/draft provider identity boundaries; `web/src/api/work.ts` and `workflows.ts` use the shared client | Accepting unvalidated/mismatched session data; releasing stale account responses | Existing draft/request/source contracts and same-person continuity; only access-related UI changes |
| Other producers | `scripts/serve_capability_pilot.py`, `scripts/serve_goal_next_lifecycle_demo.py`, browser constructor in `goals.py`, `web/src/preview/api.ts`, DEV session in `useProductData.ts` and test fixtures | Any use of superseded session issuance shape | Narrow capability pilot and preserved lifecycle demo remain supported; no restart of their hosts/data, forced product consolidation or new allowance |
| Schemas/migrations | Reuse existing `src/fyralis/app/migrations.py`, `scripts/migrate.py` and migration bundle | No new schema/account store; no historical migration editing | Existing migration history; only separately admitted forward application on selected target |
| Configuration/deployment | Team roster example without secrets; update existing `deploy/alpen/` examples and hosted runbook to launch the exact release | Describing the single-operator example as a complete team pilot | Loopback binding, HTTPS/Secure-cookie settings and explicit provider-disabled initial mode |
| Tests/proof | Focused native release/team/session tests plus directly affected frontend tests; one versioned compact source-bound proof bundle | Assertion targets only with explicit behavior mappings | Existing independent regressions, failed receipts, API fixtures and historical evidence |
| Local previews | No change during planning or initial qualification | Mixed preview routing only when its actual consumers are deliberately replaced | Local preview owner retires 5192/5193 bundles only after equivalent complete read/source/draft proof and no remaining user tab; original 5176/frozen hosts remain protected |
| Documentation | This plan and meaningful current/journey/decision/TODO entries; later concise implementation proof/runbook updates | No historical reports deleted or rewritten as current proof | No speculative documentation churn or duplicate closeout report |

No new compatibility writer, dual-read database path, scheduler or background maintenance subsystem
is planned. Release binding and existing single-user/team configurations are permanent supported
inputs. The existing preview's temporary arrangement retains its original owner and retirement
gate until replacement is actually verified; creating this plan does not satisfy that gate.

Before any consolidation, map each selected incoming fix/optimization/assertion to retained code,
an executable replacement or an explicit retirement reason. Include fresh/reused results, authority,
invalidation, failed transactions and bounded work where changed. This checkout currently lacks
`make consolidation-check` and `scripts/consolidation_guarantees.json`; do not report a pass.
Perform the required equivalent implementation/assertion/test-target inventory, and carry an
existing checker/manifest if the actual incoming revision contains them. No branch merge is needed
merely to package the selected current source.

## 5. Implementation sequence and stopping gates

| Phase | Work and dependency | Exit gate / stop rule |
| --- | --- | --- |
| P0 — Preserve/select | Recheck dirty work, incoming revisions, active hosts/DB consumers, protected roots and current pauses/allowances. Select exact runtime/UI/scripts/resources and list included independent fixes. Inspect baseline migration rows read-only only when its target is identified. | G0 inventory: source/consumer/assertion mapping, exact test targets and baseline classification. Unknown migration lineage or unresolved ownership stops the affected selection; no provider/DB copy. |
| P1 — Executable core | Write the two failing native regressions in §1; prove profile validation and matched/mismatched release metadata with existing fixtures. Enumerate every bound authorizer at the actual composition call. | G1: mismatched inputs reject with feedback; corrected inputs start the native company host and A/B authorized reads succeed. No packaging/deployment machinery before this core. |
| P2 — Runtime/session access | Implement the single shared profile builder, team config, complete typed session issuance/final validation and cookie/context/CSRF enforcement. Exercise configured native command roles with provider-free fixtures. | G2: A/B full-policy isolation, no authority from spoofed headers/body, explicit command correction → correct attributed durable result, source denial → restored authorized read. Default mode produces zero provider contacts/company effects. |
| P3 — Browser continuity | Integrate validated session identity/context, queries/mutations/streams and suspended private writing. Reuse existing login/account surface; add only necessary state feedback. | G3: real browser A/B and shared-cookie stale-tab tests; same-identity draft recovery and different-identity exclusion, logout cancel/success, late read/mutation/event suppression, keyboard completion on desktop/phone. |
| P4 — Complete release | Build immutable artifact from selected bytes; freeze manifest; verify imports/resources/assets outside development checkout. Rehearse the exact pending migration sequence on populated synthetic data with the existing engine. | G4: wrong release/schema fails before traffic, corrected forward upgrade preserves records and cold reads; fault rollback/replay pass; source-bound proof and artifact inventory agree. |
| P5 — Local release qualification/handoff | Start the actual built launcher in a fresh process; use two profiles through one origin, same frontend/native backend. Verify successful current-source Home/Goal/source/saved-answer journeys and exact same-user drafts. Update service/config/runbook examples. | G5: §6 acceptance matrix complete for declared enabled operations; clean shutdown/restart/relogin and unchanged receipts/allowance identity. Publish readiness only for verified local release/access. |
| P6 — Later operational launch | Actual host/dataset/user identities, final grants, migrations/transfer, DNS/TLS, restore/rollback and bounded live Ask proof. | Separately admitted deployment and spending. P0–P5 cannot establish public-host behavior, semantic quality or human adoption. No P6 operation follows automatically from implementation completion. |

Do not silently add unrelated native Work authoring repairs, Learning redesign, attachment ingestion,
frontend redesign, full database maintenance or broad test-infrastructure repair. If a dependency
actually prevents the selected enabled surface, name it and its smallest gate before expanding.

## 6. Executable acceptance matrix

All gates below are proposed, not results of this planning turn. Use two synthetic same-tenant
people, a foreign-tenant control, shared/private sources, distinct personal Goals and an existing
saved native answer/work record. Preserve real native access/transaction boundaries.

| Requirement | Affected lifecycle | Required executable proof |
| --- | --- | --- |
| R1 One release | Build → manifest → startup → assets/API | Mix A/B assets, missing resource, changed launcher and missing/foreign manifest reject; explicit corrected artifact starts. Fetch actual HTML/referenced JS/CSS/font and session from the built host; verify its manifest/import/migration identity. |
| R2 Correct principals | Roster → issuer → router → runtime → native service | A/B concurrent cookie jars reach their complete native policies, actor/personal views and allowed sources; foreign/malformed/duplicate profile fails preflight, corrected roster succeeds. No union grant or body/header actor switch. |
| R3 Fresh authority | Source/Goal read → saved original/answer/artifact → changed grant | Denied source/Goal/artifact and saved receipt stay denied across GET, pagination/cursor and stream paths; restore the exact grant, reread successfully without fresh inference. A Goal role never grants private source access. |
| R4 Honest operation availability | Host restrictions ∩ policy ∩ services → final session → UI/native command | Validate final session JSON against its declared schema after wrapper restriction. A-only action absent/disabled for B and rejected natively; explicitly grant B in a synthetic configuration and complete it after relogin. No appends after typed construction. |
| R5 Correction and attribution | Mistaken native command → feedback → corrected command → transaction → receipt | Reuse an existing native clarification/decision/feedback flow with deterministic fixtures and actual per-user HTTP composition. Correct scope/version/CSRF explicitly; persist the correct actor and receipt, replay once without duplicate effects. Failed/stale attempt preserves guards. |
| R6 Account/session isolation | GET/mutation/Ask/Work/event stream → cache/draft → user change | In A's stale tab replace cookie with B's login; no A command executes as B, no B response releases into A's view. Resolve a delayed A read/mutation/stream after B login and discard it. Include same actor with changed principal/policy context at the contract boundary. |
| R7 Recoverable interaction | Login/error → same-user navigation → session loss → relogin/logout | Wrong secret → actionable feedback → correct secret → successful reads; failed login/offline keeps entered fields. Same identity recovers suspended in-memory writing; another identity cannot. Logout cancel retains writing; confirmed logout invalidates cookie and clears caches. No durable-draft claim after reload. |
| R8 Restart and roster change | Shutdown → cold startup → relogin → saved native state | Old cookies fail after restart; individual credentials recover only their authorized saved records. Remove/rotate A via reviewed synthetic roster/restart: old A access fails, B relogs successfully. No restart resumes pending inference, opens allowance or duplicates Work. |
| R9 Safe schema change | Frozen baseline → forward migration → fault/rollback → corrected replay | Exact baseline checksum history recorded; populated synthetic saved records and authorities survive the real pending sequence. Interrupted/failed transaction leaves no partial advancement. Unknown/changed migration bytes never get relabeled as applied. |
| R10 Bounded resources | Two profile runtimes → shared pool/bulk gate → parallel native reads | Prove pool/admission/worker counts do not scale accidentally per profile, fresh authority remains, card ordering and maximum-four overlap survive, and shutdown rejects new borrows. Profile the affected complete saved-read operation only if claiming preserved latency. |
| R11 Proof before external contact | Runner → proof verification → authorization → provider adapter | Missing/failed/stale/foreign source proof blocks before adapter construction/contact or allowance creation. An unchanged passing fixture reaches only a sentinel adapter within a synthetic admitted ceiling. User/roster changes never multiply an allowance. Passing proof alone grants no spending authority. |

Browser states: signed out; checking session; failed credential with correction; network-unavailable
retry; authenticated with no personal Goals; allowed shared/private content; denied content; operation
unavailable; expired/restarted session with same-user recovery; another identity; sign-out review,
cancel, pending and failure; delayed responses; event disconnect/reconnect; narrow screen/long name.
No self-service signup or persistent-session state exists in this slice.

Product Design rules for these choices: `rule/smallest-intervention`,
`rule/name-object-scope-consequence`, `rule/preserve-user-input`, `rule/cover-reachable-states`,
`rule/error-states-recovery`, `rule/irreversible-action-safeguard`, `rule/keyboard-complete-flow`,
`rule/auth-allows-assistance`. Reuse established controls/focus tokens, allow paste/password-manager
assistance, and keep sign-in errors generic about identity. Future UI implementation should load
the applicable frontend skill; this plan makes no rendered UI judgment.

## 7. Focused verification sources and evidence binding

Existing targets inspected in this checkout and suitable for reuse/extension:

- `tests/product/test_company_preview.py`: actual startup/provider roles, old-schema rejection →
  real forward upgrade, static serving and correction, company-command feedback, allowance/restart
  identity, indeterminate-dispatch rejection and pool shutdown.
- `tests/product/test_browser_session.py`, `test_local_preview_session.py`,
  `test_hosted_company_preview.py`, `test_hosted_browser_origin.py`: current session/cookie/CSRF,
  local-port behavior and HTTPS origin correction through the launcher.
- `tests/capabilities/test_operations_http.py::test_http_request_to_accepted_delivery_and_feedback_with_four_operator_sessions`:
  actual existing router/native role flow; reuse unchanged proof or rerun only when shared session
  construction/routing changes affect it.
- `tests/tools/test_migration.py::test_selected_baseline_upgrade_rollback_and_replay_preserve_saved_native_requests`
  and directly relevant `tests/db/test_migrations.py` cases. The fixture baseline is not assumed
  to equal the chosen Alpen baseline; add its exact pending-sequence test after P0 classification.
- `web/src/api/client.test.ts`, `web/src/app/GoalDrafts.test.tsx`,
  `AnswerContinuity.test.tsx`, `AskWorkRecovery.test.tsx`, `WorkContinuity.test.tsx`,
  `FirstRead.test.tsx` and `GoalUnifiedJourney.test.tsx`: select assertions affected by session,
  recovery, late responses or source/release handoff; retain their independent behaviors.

Proposed new focused targets: `tests/product/test_company_release.py`,
`tests/product/test_company_operator_host.py`, `web/src/app/IndividualAccess.test.tsx`.
Their filenames are planning suggestions, not currently runnable tests. Inspect fixture APIs,
actual test collection and exact node names cheaply before the first native run. Reuse working
fixtures and provider-forbidden adapters; do not retry failed setup blindly. Tests under
`tests/scripts` are normally excluded, so place release acceptance under `tests/product`.

Run only the changed native boundaries and directly dependent assertions, normal frontend
typecheck/build for the session changes, and package/resource proof for the artifact change.
Do not use `make check` or the full Assimilation suite as a default. Preserve unchanged proof
through exact behavior/source mapping. If source or required resources change, regenerate only
the affected evidence. Name new dependencies before adding more suites.

One compact proof bundle binds release/source/lock/migration/session-contract hashes, test target
inventory, environment/import origin, selected baseline and roster policy digest, gate results,
successful corrections, enabled/disabled operations and known gaps. Actual credentials and session
tokens are never included; any credential-rotation binding uses private operator configuration,
not a public secret hash. Bind the runner's pre-external gate to this exact release and allowed
configuration so missing, failed, stale or foreign receipts stop before expenditure. Keep all
users under one existing admitted host ledger/lease if inference is later enabled; no per-profile
allowance creation. Closed allowances, indeterminate receipts and paused campaigns stay closed.
A changed roster/policy/release cannot silently reuse an allowance bound to different host settings.
If its existing resume identity no longer matches, stop and retain the ledger; use provider-disabled
access until a separately authorized handoff is defined. Do not create a replacement allowance to
make the roster change pass.

## 8. Inputs, resource lifecycle and completion definition

Implementation can use synthetic users/data without knowing real employee identities. Before
actual pilot activation, obtain the selected source database and target, approved roster of native
principals/Person IDs and source grants, credential-delivery channel/rotation owner, enabled
operations, exact provider authority if any, and deployment/rollback owner. The hostname/US direction
is already selected; this plan does not reopen that choice or purchase a server.

No company database copy is needed for P1–P3. Prefer existing fixtures and an owned populated
synthetic database for migration/restart qualification. Any later full company copy needs its
exact source/target and evidenced isolation reason recorded before creation. Retire completed
owned proof databases only after compact receipts, exact OID/zero-client checks and final absence
verification; record free space and every retained owned resource's consumer. Never terminate
original clients or reset a paused run. No owned process/database is created during this plan.

Local implementation is complete only when R1–R11 have the declared provider-free proof, the
exact release starts in a fresh process with two users, enabled surfaces have successful native
continuation/correction, and the closeout states requirement → paths → executed proof → remaining
gaps. Retire only superseded owned proof hosts/artifacts with no consumer. Preview replacement,
actual-data migration, public HTTPS/Linux service behavior, live model quality/cost/latency,
backup restore and participant adoption remain explicitly unverified until their own work runs.

## Planning-turn closeout

Inspected current source, configuration, existing test definitions and relevant historical proof;
no application test, build, provider, database, browser, deployment or implementation ran. Only this
plan and concise current/journey/decision/TODO records change. `learnings.md` needs no new lesson:
existing release/authority/continuity lessons are applied as proposed gates, not new executed proof.
Review the final scoped text/diff and whitespace only. All implementation phases remain held by
the human's explicit planning-only instruction.
