# Capability operations: implementation and qualification

Date: 2026-10-23. Branch: `codex/learning-first-class-capabilities`.
Plan: [ordered work packages and gates](../plans/capability-operations-milestone-20261023.md).
Operation: [pilot configuration and human workflow](../plans/capability-pilot-runbook-20261023.md).
Receipts: `/Users/rachinkalakheti/fyralis-capability-operations-20261023-01`.

## Result and boundary

The software now supports request → assessed gaps → named human answer → capability maintenance
and reassessment → explicit human commitment → reported work → acceptance/rework/failure → outcome
learning. It uses the existing company understanding machinery. Authenticated HTTP and Requests UI
are implemented; production assets build. There is no equipment actuator, external messaging,
autonomous scheduler or Goal per dispatch.

Provider-disabled native qualification demonstrates the entire interaction, including capability
versions1→2→3. Three actual Sol/high conversations separately demonstrate discovery from an empty
catalog, evidence-based recipient selection and held-evidence reassessment on curated Alpen data.
The live request stays unknown and uncommitted. Its original QA capability correctly remains
version1: the new incident evidence does not establish a change to that August handoff definition.
Do not describe that live result as a capability revision or a completed physical delivery.

The real company fulfillment pilot, G5, is incomplete. It requires a selected company/request,
named authorized people and actual execution/acceptance evidence. The pending company-selection
question was not answered during this implementation. Authored cement data and historical Alpen
sources are qualification inputs, not invented company orders or employee approvals.

## Requirement → affected paths → executed proof → limits

| Requirement | Current paths | Executed proof | Remaining limits |
| --- | --- | --- | --- |
| Keep capabilities foundational and composed | Integrated Learningv50/promptv64; capability definitions, native publication and inquiry reuse | Composition/inquiry/preparation integration checks; actual empty-catalog discovery of six capabilities and four exact component references | Curated scope; no company-wide coverage or cross-company execution claim |
| Exact request and explicit human commitment | `semantic_loop/capability_operations.py`; `app/capability_requests.py`; migration097 | Pure success, stale/corrected commands, reconfirmation, report correction, short/late acceptance rejection, rework, failure/cancellation | Exact unit strings and human criteria; no universal conversions, automatic inventory arithmetic or solver |
| Find gaps and ask the right person | Existing `capability_inquiries.py`, canonical inquiries, targeted native Learning | Native named-recipient answer/correction; actual Alpen owner selected using independent responsibility quote | Question burden remains a semantic quality caution; no external delivery or employee response in the live assay |
| Learn sparse human information | Existing human Evidence custody, signal-typesv14, SharedIdentityBatchRunner, State and Learning | Attributed paper note → native intake → prospective readiness; human answer revises capability; report intake adds episode and outcome feedback | Typed transcription/reference; no automatic OCR, transcription or independent measurement |
| Prevent competing resource commitments | Provider transaction lock; declared resource windows; scoped resource grants | Concurrent commits yield one success and one conflict; corrected later booking succeeds without partial failed-command row | Only explicitly declared exclusive resources within one provider; planner verifies stock/reservation sufficiency |
| Protect full source and actor authority | Provider roles, original Learning principal, complete disclosure, recursive operational source closure | Wrong actor denied; uncited source revocation/restoration; newly acquired review source revoked before release; restored exact retry uses saved model result | Server-configured operators; production identity, HTTPS and deployment remain operational prerequisites |
| Human product interaction and recovery | HTTP adapter, existing cookie/CSRF wrapper, operator router, Requests UI, request-specific original-source endpoint | Four-operator HTTP lifecycle including short→corrected delivery; browser request→answer→commit→report→accept→learn; rebuilt source/history access | Authored model/data establish mechanics, not live manufacturing operation or broad reliability |
| Durable and bounded operation | Immutable versions, command digest/CAS, native run references, existing call ledger | Changed payload conflicts; exact retries retain original receipt; process restart/replay uses zero provider calls; pilot host clean shutdown releases ledger lock | Unfinished native intake still requires explicit existing recovery; no implicit continuation policy |

## What was added, modified and preserved

Added one focused request core, one operational service and HTTP adapter, a Requests screen/API
client, a multi-operator pilot launcher, scoped tests and qualification scripts. Migration097 adds
one immutable request-version table with a unique principal/command receipt. There is no new
knowledge table, mutable head table, queue, worker, background feature flag or dual writer.

Modified composition/host/session wiring, explicit role/resource configuration, human Evidence
classification/catalog and public contract snapshot. A server-owned company Learning principal
lets authorized operational people use existing principal-bound knowledge without accepting
principal/actor/grants in client JSON. Request-specific source opening reuses Evidence authorization
and rechecks the full request basis; it does not broaden the old Goal-source route.

Integrated the other chat's `a66d244b` composition/deadline repair as `4c48bb27`; retained inquiry
v50 and assigned distinct integrated promptv64. Parent/child same-batch publication uses the
existing exact references. No second capability architecture was introduced.

Preserved existing Goals, Decisions, Evidence, Objects, State, source access, historical capability
codecs/migrations, frozen receipts, serving databases, paused runs and old closed allowances.
The legacy single-operator host remains deliberately supported; the pilot composes its existing
session boundary into one origin. No obsolete current contract was left as a second writer.

Removed no historical evidence or migrations. Temporary test hosts and all owned empty databases
were retired. The local dependency symlink is not a shipped artifact. No serving deployment,
canonical company-data backfill, unrelated repair or external message was performed.

## Native and product qualification

Receipts identify individual gates and failures; counts are not reliability estimates.

- `G0-integration.log`:11 integration checks for the combined foundation.
- `W3-host-regression-02.log`:41 affected legacy host/session/projection checks.
- `G2-scoped-catalog.log`:26 affected catalog, human projection, native State and core checks.
- `G2-G3-frozen-native.log`:5 full service/HTTP cases, with physical processes and embeddings
  forbidden. Covers named answer intake, capability maintenance, outcome episode, concurrency,
  correction, source revocation/restoration and process composition recovery.
- `G3-pilot-shutdown.log`:actual pilot composition/startup/clean shutdown with zero model calls;
  the budget lease can be acquired again with the original allowance.
- `G3-final-contract-http.log` and `final-native.log`:final contract/core and native workflow
  qualification after the nonblank-note audit and typed host bridge; the final gate passed22 scoped checks.
- `final-types.log`:scoped strict mypy passes for10 affected runtime/wiring files with imported
  dependency diagnostics suppressed. Earlier dependency-only diagnostics remain in `core-mypy.log`.
- `final-contracts.log`, final lint/diff checks, production Vite build and TypeScript build pass.
- `W3-retry-executable.log`:executes the shipped client after bundling: lost response → persisted
  exact command → exact retry; actionable conflict → explicit correction; signout clears payloads.

Vitest fork and thread workers both failed to start; no Vitest test execution is claimed. The
standalone client check and browser qualification are separately identified, not substituted into
a claim that the React/Vitest suite passed. An unnecessarily broad runtime check encountered an
existing SimpleNamespace fixture lacking `config`; no runtime/test-infrastructure repair was
made. Verification was narrowed to the actually changed catalog producer/consumer, which passed.

The first manual browser journey traversed all four operator roles through accepted delivery and
outcome learning. A layout defect clipped the evidence/history controls; the Requests panel now
owns its scrolling inside the app shell. The rebuilt frontend was checked against a fresh native
HTTP-qualified fixture: the original report opens, and history preserves90tonnes before120tonnes,
then acceptance and feedback. This final fixture was populated through the actual four-person
HTTP scenario, not by inserting fulfilled records.

Saved screenshots: `browser-accepted-learning.png`, `browser-original-source.png` and
`browser-history.png`. Browser qualification source/model data are authored throughout. A future
fixture clock also exposed the native intake runner's real-time lease assumption; qualification
uses compatible frozen dates. No production clock/lease policy was changed. Local preview cookie
collision was isolated by hostname; the runbook explains that cookies are shared across ports.

## Actual Alpen model behavior

Inputs were nine exact persisted observed States,57 original records and18 canonical Objects,
with the later September7 State/original physically excluded. No capability map was seeded.
This reconstructs a curated processing-order packet, not an unbiased full-company historical trial
or fresh live extraction. Original supporting records were preserved and reviewed.

Discovery published six bounded descriptions:

1. Provide ready Alpen software through release tags.
2. Hand named releases to product QA, referencing1; the boundary ends at acknowledgement.
3. Align bridge deployment/operator configuration.
4. Deploy and onboard bridge operators.
5. Complete/verify multi-operator garbling, explicitly as an attributed report.
6. Prepare the bridge for stake setup, referencing3–5 and ending at the fee-rate dependency.

The model did not turn promised monitoring/clusterip work or an agreed hotfix branch into delivered
capabilities. Three distinct bridge activities remain reusable sub-work; individual parameter edits
and individual garbling directions stay local. This demonstrates useful macro/micro structure on
this packet, not a general success rate or a speed comparison.

The second call assessed one explicitly authored qualification request for hotfix-to-mainnet
promotion. It identified that the discovered QA capability does not establish the requested wider
promotion, kept feasibility unknown and asked the release-cuts/chainspec owner for current facts,
available participants and estimates. The independent August6 responsibility quote supports that
routing; it does not supply deployment authority or availability. Future acceptance was not demanded
as a prerequisite for prospective feasibility.

After the held actual September7 report arrived, the third call recognized the reported Testnet
hotfix and its absence from release/mainnet. It updated request version2→3, reused the same inquiry,
and asked whether earlier isolation, readiness and revert-versus-promote conditions still applied.
Current October feasibility remained unknown. Retaining the August QA capability definition was
appropriate. Fresh-process provider-blocked replay returned both exact original assessment receipts,
disclosed the named question and read the current version with zero generation calls.

Three physical calls were used, with600-second per-call deadlines; none was repeated as a paid
retry. The original ledger reached its next-dispatch input threshold after two completed calls
and was closed. A separately recorded one-call reassessment allowance stayed within the original
four-call maximum. Reported totals:3,829,364 input tokens including3,508,992 cached,25,152 output
and3,647 reasoning tokens. Cached and input totals are not additive. All unused allowance is closed.

The discovery launcher initially called an unsupported provider `close()` after saving successful
results. Both new launchers now close the actual allowance owner; the shutdown gate proves that
correction. A strict Python Decimal/datetime constructor mistake in the request harness was caught
before contact, corrected and recorded with zero added physical calls. These harness corrections
and their manifests are retained. No Learning runtime/prompt was changed between the three calls.

The final software audit tightened blank exception reasons/acceptance notes, added a static type
cast at the already checked HTTP model bridge, and formatted imports/literals. These are recorded
as post-live changes; final native/HTTP checks cover them. Live claims remain tied to the frozen
manifests and source-sensitive outputs, not silently relabelled as a new production-build assay.

## Cleanup and next gate

Every database in this work started empty; no full company database copies were made. Native
sources, results, failed-candidate receipts, manual browser history and screenshots were preserved
before retirement. Every deletion checked the exact local OID and active clients immediately
before ordinary DROP; no forced disconnection or cluster-file deletion. The final retirement
receipt records all50 exact owned identities, their absence,36,064,325,632 free bytes and zero retained owned
copies. Later verification-created fixtures are included in the final catalog check.

G0–G3 software work and the bounded G4 source-quality assay are complete within the limits above.
G5 remains a real-world acceptance gate. Before it can pass, select the company/request class,
confirm actual named roles/source visibility, launch a fresh bounded pilot allowance against its
migrated current database, and observe genuine commitment, work, acceptance and correction. Keep
normal, missing-answer and changed-condition cases distinct; one success is not reliability.
