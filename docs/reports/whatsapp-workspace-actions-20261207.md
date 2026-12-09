# WhatsApp workspace actions — 2026-12-07

The configured CEO WhatsApp conversation now uses the same application routing, review,
permissions and durable native action services as the web workspace. It supports contextual
questions, native reviews and explicit controls in the same chat. Native Work progress/results
return through versioned durable transport receipts. This is provider-free engineering proof,
not a live handset, model-quality, SAP or production deployment qualification.

## Requirement and ownership

The original WhatsApp producer directly submitted independent ProductQuestionCoordinator
questions. It omitted native conversational routing and the thread/parent/selected-item context
that web Ask already supplied. A per-event final reply existed, but there was no second-reply
identity for later native Work outcomes. Reusing HTTP as an internal workflow API would have
created the wrong application boundary.

ProductAskApplication now owns the former native Ask behavior; ProductAskHttpApp adapts its
responses to ASGI and retains its compatibility helpers. The exact configured product host
exposes ask_application and workspace_actions. WhatsApp authenticates its own trusted transport
and passes the configured PrincipalContext; every native owner retains its original role,
source, review, version, finite-budget and effect checks. The CEO label grants no authority.

| Producer/consumer | Added or changed | Preserved owner and boundary |
| --- | --- | --- |
| Signed web Ask and native request readers | Common accept/run/read/cancel/report/citation entry; HTTP callback adapter | Original request journal, synthesis, conversation, source reads and response branches |
| Restricted text/legacy Ask prefix | Existing question row records immutable conversation context and authority cutoff | Gateway ingress, event identity, generation, digest, duplicate/lease and raw custody |
| Native mic transcript | Durable shared question handoff; no automatic company Evidence | Existing media capture/interpretation and input provenance |
| Uploaded audio/image/bounded PDF caption or default summary | Shared handoff carries exact already-approved attachment Evidence IDs | Original approved media Evidence and source reread; attachment contents remain data |
| Native workspace commands | Closed adapter directly calls installed native services | Work/authoring/staff routine/monitor/followup/report/source owners, not a new executor |
| Question response release/recovery | Exact fresh authorized projection; stale/protected bytes become terminal_suppressed | Existing immutable final-reply outbox, Kafka confirmed publisher and edge custody |
| Implicit context/confirmation/version selection | Exact edge Sent receipt, original event/reply/JSON/wire digest/scope and time fence | Existing whatsapp_gateway_ack_deliveries, never a second delivery ledger |
| Long-lived chat | Explicit /ask new selects a durable new native thread epoch | Existing native64-turn limit, old threads and Work remain unchanged |
| Asynchronous native Work | Exact native reference/version, immutable outcome outbox, passive native read/publish | Existing Work worker and state; no independent workflow execution or scheduler |
| Edge control consumer | Fourth typed work-outcome contract and version-bound event exception | Legacy one-reply-per-event uniqueness, same-chat/generation fencing, ambiguous send custody |
| Deployment policy | One new table in reviewed inventory and matching policy digest | All managed principals/grants/functions and historical SQL unchanged |

The detailed action matrix and configuration are in the [operator runbook](../runbooks/whatsapp-workspace-actions.md).
All six installed staff routines retain their existing native route: collections, orders,
lost_sales, dispatch, management electricity and daily reconciliation. Source setup/review,
reply/promise review, monitoring, record followup issue/share/revoke/accept/update, Work
prepare/submit/cancel/resume/reply/steer/reconcile and all eight authoring commands use their
existing contracts. Registered table/document/artifact operations execute through controlled
Work; there is no arbitrary tool execution endpoint. Existing natural Ask interpretation is
reused. Typed /workspace commands cover direct controls without a natural interpreter.

The selected six-workflow profile has no Goal/Next/outcome/decision/delegation/scenario write
grants. Its legacy capability catalog metadata is enabled, but capability_roles is empty and
actual request-role admission is denied. These broader optional host APIs are not advertised
as universal WhatsApp parity. Uninstalled/unknown operations fail before mutation.

## Confirmation, correction and recovery

A message cannot acquire a review or version that appeared after it was issued. Admission
freezes min(original provider received_at, native database admission clock). Broker publication
alone is insufficient: implicit parent/review/Work/reset selection additionally requires the
existing exact edge sent receipt at or before that cutoff. Pending, retrying, ambiguous,
unpublished, suppressed and mismatched receipts confer no implicit approval. Coarse same-second
provider timestamps conservatively require a fresh message. This is not proof of a human read.

A delivered preset review binds its exact native token. Bare yes/confirm/do it cannot duplicate
an effect or approve a different/latest unseen review. Bare status reads the selected Work;
bare cancel uses only the last displayed version and refuses a stale one. Native wait replies
retain exact wait keys. Why reaches shared Ask with that selected Work; unrelated questions
retain independent routing. Explicit /ask status/cancel remains scoped to the admitted native
reference and can bypass a genuinely pending predecessor.

Selected native business records use the typed WorkflowWorkspaceDetail subscription/snapshot/selection scope. Only an exact sent-before-cutoff bounded native record reply supplies that scope to shared Ask. Fresh native authorization rejects source-revision changes; an explicit fresh detail read and follow-up question are the correction path. Arbitrary result dictionaries, ambiguous sends and `/ask new` do not retain selection authority.

Malformed types and missing/unknown read arguments receive bounded correction guidance before native invocation. Unavailable IDs are safely rejected by native readers before mutation. Neither failure terminates intake or starves subsequent messages. Internal post-effect faults are not reclassified as safe retries. Unissued preparation
feedback returns fixed guidance without protected source alternatives. Prepared submission reuses
its exact native input closure instead of resubmitting without those inputs. Cancelled terminal
Work cannot resume; explicit new Work is separate authority.

Suppression preserves exact interactive bytes. It does not orphan admitted Work: later freshly
authorized native versions can notify through new deterministic outcome identities. Oversized
interactive guidance retains tracking references but marks the version undisplayed so it cannot
supply an implicit cancellation basis. Authoring trial_work references use the same outcome owner.
Microphone/caption jobs consume the question owner's exact confirmed publication receipt without
publishing a second reply, and stop polling a suppressed shared reply.

## Executed verification

Final stabilized feature gate: **PASS — 89 Python cases in 1067.87s, 4 edge tests, TypeScript build and consolidation checks; no skips or failures**. Its retained output is
[feature-gate.txt](artifacts/whatsapp-workspace-20261207/feature-gate.txt).
The gate checks consolidation, builds/tests the changed edge consumer, and exercises native
Ask, actions, bridge, media, timing, reset, outcomes/actual edge custody and managed roles.
Both private fixture administrator variables are supplied; role acceptance is not skipped.
Only per-session PGOPTIONS disables JIT for functional fixtures; cluster configuration is unchanged. Scoped gateway-runtime Ruff I001/F401 were reproduced from the base commit; no unrelated lint cleanup or weakened baseline was applied.

Additional executed proof (overlapping cases are not summed):

| Command or exact scope | Result and limit |
| --- | --- |
| make consolidation-check | Green after independently reviewed runtime-input mappings; all109 obligations retained |
| pytest tests/architecture/test_consolidation_preservation.py tests/architecture/test_provider_free_gate.py tests/providers/test_product_ask_host_contract.py tests/providers/test_product_ask_cli.py |77 passed; static/mutation/prompt/provider-free protocol preservation, not performance |
| Existing Ask HTTP and threads |22 passed in the initial shared-core run, including3 then-new core cases; final core expanded to4 |
| Existing workspace/staff-workflow/correction adapters |12 dependent passes; a new fixture failure was corrected and separately rerun |
| Existing saved Work and staged-answer recovery |7 dependent passes, plus3 shared-core cases in that10-pass run; no additive10-count claim |
| Existing media runtime/media PostgreSQL/native company-question plus new core and connected chat selection |37 passed on that earlier source snapshot; native source/media behavior separately retained |
| Database access contracts + actual managed-role/backup/fail-closed tests |11 passed; grants unchanged and actual nonowner no-write preserved |
| Native Work outcome suite after suppressed-initial recovery fix |11 passed, including real edge PostgreSQL acceptance and ambiguous-send recovery |
| Timing/selected Work with exact edge receipts |8 passed; queued/delayed/coarse-time, pending/ambiguous, stale cancel/correction and tampered receipts |
| Explicit native64-limit/reset |3 passed; actual grounded post-limit correction, old Work/history preserved and unsent reset denied |
| Typed selected business scope |2 passed; actual native Collections record, same-thread why/source-revision rejection/fresh-read correction, exact Evidence membership and delivery/reset/type isolation |
| Shared native Work/authoring | Real durable preparation/input closure/control/correction/completion and actual four-operation local repository trial pass; scripted providers only |
| Scoped mypy | Shared Ask, action adapter, gateway/question/media/outcome runtime and launcher pass |
| Scoped Ruff and whitespace | Action/question/media/outcome/launcher/new selection tests and whitespace pass; inherited Ask SIM102 and gateway-runtime I001/F401 remain exact baseline debt |

Prior RED receipts remain separate: the [consolidation report](fyralis-all-branch-consolidation-20261207.md) records the repository-wide architecture command failing on41 inherited findings beyond its older baseline and176 inherited Ruff findings across123 reviewed files. Those broad gates were not rerun or declared closed here; current scoped green checks and the reproduced unchanged lint findings above are narrower evidence.

The shared-source question test also pins approved attachment Evidence IDs in the native request,
then withdraws/restores source access without regeneration. Concurrent ASGI and native workers
share durable execution claims without foreign-loop tasks. The source/mutation tests retain the
original full witness/setup bodies. The independent review found the old native response body
exactly equivalent after callback/name normalization, all37 prior methods retained, and no removed
admission or authorization branch. Reviewed mappings are retained in
[preservation-review.json](artifacts/whatsapp-workspace-20261207/preservation-review.json).

## Failed approaches retained and corrected

Initial preservation correctly failed when Ask/goals/manifest and then the additive Make gate
changed. Only reviewed runtime-input fingerprints were refreshed; no guarantee ID, assertion,
original test body or fixture setup was removed. The later callback typing repair was verified
by exact AST rename equivalence before its reviewed source pin changed.

The actual PostgreSQL edge witness rejected a second same-event reply despite decoder success.
Forward066 now retains a partial legacy event uniqueness rule and exact work/version outcome
identity. Original V1 uniqueness and duplicate-after-ambiguous behavior remain executable checks.
Cached publication originally lacked a fresh source/content fence; unissued feedback and stale
acceptance suppression also exposed correction/outcome holes. The final native tests cover their
successful correction and late-denial behavior. Broker-only approval was rejected during review;
existing edge sent custody now governs implicit authority.

New fixture errors retained native rejection rather than weaken it: missing prepared input-reader
permission, wrong completion operands, attempting to resume cancelled Work, strict Python decoding
of JSON snapshots, and missing human-wait reply. The first broad onboarding probe was interrupted
in expensive native source-visibility work, with owned fixture cleanup. It is not a passing full
onboarding or performance qualification. Final Work mechanics use bounded scripted preparation
and the real native journal/dispatcher; the separate installed authoring trial executes actual
local repository tools. An earlier74-case feature snapshot passed; the sent-receipt snapshot later passed87 cases before the final selected-business-scope correction. A pre-edge-fence run was
stopped after70 passes to avoid treating stale source as final. The interrupted log remains
[retained](artifacts/whatsapp-workspace-20261207/feature-gate-pre-edge-fence-interrupted.txt).

## Lifecycle, limitations and closeout

Added two forward idempotent connector migrations, one outcome table, a typed edge contract,
shared application/action adapters and focused tests/documentation. Modified the current
composition roots, existing context/outbox rows, strict release/delivery consumers and additive
current gate. No second workflow engine, generic tool runner, source mirror, new dependency,
new provider, historical migration edit, frontend redesign or old source-branch deletion exists.
The compatibility HTTP helpers and legacy plain questions/media/voice/intake-only behavior remain
intentional supported entry points; no temporary dual engine or retirement flag was introduced.

Kafka acknowledgements in the connected fixtures use a recording publisher; actual native PostgreSQL and edge custody/codecs are exercised, not a new broker outage/capacity qualification.

No physical provider/model/WhatsApp/SAP contact, production credentials, SAP write-back, VPN, production
activation, deployment, allowance reset, paused-run resumption or held ERP/Learning capacity or
performance command ran. No latency preservation is claimed. Independent fabricated approved
aged-bill/bank/source inputs support the tests; the four SAP resources are not treated as payment
or aging proof. The SAP real_schema_v2.json SHA remains
01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4.

Native Work must be progressed by the existing installed worker; the outcome adapter only polls.
Independent routine lifecycle alerts without a native Work reference remain native status reads;
no new alert scheduler or external staff sender was added. Binary artifact push is unsupported.
External exactly-once delivery is not claimed: uncertain sends remain ambiguous. Production
WhatsApp database write-principal installation, live handset/model quality and broader optional
host adapters remain unqualified under the existing holds.

[Cleanup receipt](artifacts/whatsapp-workspace-20261207/cleanup.json): the owned lab returned to only postgres/template0/template1 (OIDs 5/4/1), zero other clients and only its original sap_alt_lab role. All disposable fixture databases/roles retired under exact OID/client checks. Global JIT remained on; only test subprocess options changed. Free space was 14,466,134,016 bytes at closeout. Smart stop succeeded and pg_ctl status exit 3 confirmed it stopped.
No preexisting Docker container or company database was touched.

Records: journey, decisions and reusable learnings updated. TODO holds remain unchanged: the existing WhatsApp operator-production and media-exchange entries already retain live identity/revocation, key/backup/HA and handset qualification. The broader proactive-messaging gate is not closed by these provider-free native Work notifications. This work does not invent a new human agreement to resume production/performance/optional APIs.
Git: feat/whatsapp-workspace-actions from codex/fyralisv1-consolidated at
8af2bf75cfbeccd1cda88e95f50a96ca9c8ef049; local verified commit(s), no push or PR. An unrelated concurrent web/package-lock.json peer-metadata change appeared during final checks; neither implementation agent nor root owns it. It is preserved untouched and excluded from this feature commit, so the overall working tree is not claimed clean.
