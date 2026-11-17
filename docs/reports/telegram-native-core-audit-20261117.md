# Telegram native core audit — 2026-11-17

Status: source-local correction gates, managed V2 exact-role current-read/admission, lifecycle
controls and guided successor onboarding pass provider-free. The original V1 successor **RED** is
retained below. Deployed/live and historical V1 retained-queue qualification remain open.
Think and route release remain disabled. No provider access, authorization request, SMS/code/QR
login, content write, model call, allowance change or production lifecycle reset occurred.

## Requirement and active-path inventory

The actual Sources onboarding artifact must activate the same reviewed account/dialog/session
generation, preserve current lifecycle fences during acquisition, and validate bounded message
bytes before its private canary can be reviewed. A reviewed successor must preserve canonical
message identity for unchanged provider content, without granting tenant-wide visibility.

| Boundary | Existing producers, consumers and wiring | Audit result |
|---|---|---|
| Issuance and selection | `telegram_onboarding.py`, `source_onboarding_telegram_bridge.py`, mounted HTTP/runtime | Emits `telegram-user://` and `telegram-dialog://` authority references; DMs need explicit account-owner consent and ordinary dialogs configured audiences |
| Native acquisition | `source_activation_telegram.py`, `source_poll_runtime_environment.py`, official TDLib owner, governed worker | Activation incorrectly expected bare numeric refs and only `secret://`, although onboarding supports opaque `vault://`; cached worker also needed current lifecycle checks |
| Private canary | `_TelegramOwner.canary`, prepared disabled installation, process history page | A positive item count with `{}` provider body passed; now existing raw-bundle/semantic replay validates actual bounded bytes before count acceptance |
| Raw custody and normalization | Telegram governed/custody/transport, shared raw normalizer composition | Preserves timestamped V3 custody and native semantics/control output; historical readers retained |
| Canonical owner | `native_chat_ingestion_capability`, native adapter, Evidence coordinator | Sole managed native message owner is shared Evidence ingestion; do not also compose the historical `TelegramMessageProjectionService` document writer |
| Current reads and lifecycle | Native authority observer, Telegram lifecycle control, shared authorization; historical `TelegramMessageAccessService` | Current managed owner/dialog read, pause/removal and successor projection still need shared exact-role proof; historical document entitlement tests do not establish that native path |
| Durable recovery | Governed capture journal and source lifecycle store, mounted prepared/active files | Existing scoped governed recovery and mounted HTTP restart tests pass; no new persistence introduced |

## Minimal change and cleanup lifecycle

Modified activation to consume the emitted namespaced references and the existing opaque-reference
contract. Its acquisition callback now reloads and checks current lifecycle authority before and
after process reads. Added the pure `telegram_native_chat_authority_v1(configuration, snapshot,
session_reference=...)` callback, reused by activation, with exact reviewed generation/account/
scope/session matching and only the existing `telegram:grounding:<digest>` compartment. This is
internal grounding authority, not an employee audience or company-admin grant.

Modified private canary to replay the sealed process body through existing source normalization.
Added actual bridge-to-activation, cached pause/resume, malformed-body correction, exact native
output adaptation and negative authority checks. Removed no runtime implementation: old erroneous
bare-reference checks were replaced; no fallback or compatibility branch was added. Preserved
TDLib/V1 document/access/lifecycle semantics, historical migrations, old receipts and failed probes.
No schema, migration, deployment, configuration, policy, credential, queue, or shared runtime
composition change. Integration and learning-record updates belong to the batch owner.

## Executed proof and limits

Protected PostgreSQL harness receipt `telegram-source-core-receipt-20261117T052524503322Z.json`
records **30 passed**, covering activation, mounted HTTP/runtime, bridge, pure native authority and
governed acquisition tests. The HTTP path rejects malformed preview bytes, preserves SCOPE_SELECTED,
rejects premature review, then accepts corrected real fixture bytes, review and activation after
cold reconstruction. These are provider-free component/PostgreSQL proofs, not actual nonowner
production-role, deployed service, live-account or production-reliability qualification.

The named successor gate uses the same provider body under reviewed generations 7 and 8, actual
V3 custody/Telegram normalizer/native authority/`IngestionCoordinator` and disposable PostgreSQL.
It fails at the intended assertion: **two canonical items, two lifecycle heads, unequal source item
keys**. Corrected semantic RED receipt: `telegram-source-core-receipt-20261117T052722276906Z.json`;
executable: private `telegram-successor-semantic-red-probe.py`. The earlier invalid synthetic capture
ID harness failure is preserved separately. No deliberately failing test remains in the repository.
Private artifacts are beneath `/home/sarthak/fyralis-live-qualification/collaboration-20261115/`.

V1 deliberately hashes generation into message key, dialog reference and semantic revision. Merely
removing it from the message key would retain mutable authority attributes/access digest in the
immutable candidate. A managed V2 or explicitly proven stable-alias contract is required before
successor-complete wiring; V1 historical contracts must remain unchanged. Stable provider identities,
immutable body/provenance and current authority must be proved separately through the sole owner.

## External authority and provider boundary

Rechecked primary documentation on November 17: [application credentials](https://core.telegram.org/api/obtaining_api_id)
are app credentials, not account authorization. A session encryption key also does not prove an
authenticated session. [Message history](https://core.telegram.org/method/messages.getHistory) is a
user-account boundary; the current connector uses official TDLib, not a Bot API history substitute.

[API terms §1.5](https://core.telegram.org/api/terms) and [content licensing](https://telegram.org/tos/content-licensing)
retain the AI/data-use restriction and narrowly scoped explicit continued consent exception. A
generic admin checkbox does not establish each relevant user's affirmative continued per-chat
consent. The existing terms/participant authority gate remains required. No live auth/content
operation is justified by secret availability alone, and one account cannot grant company-wide DMs.

## Managed V2 core correction after the named RED

The batch owner authorized the smallest managed V2 branch after the preceding V1 semantic RED.
Added `connectors/telegram/managed.py::TelegramManagedRawNormalizerV2`, exact version
`telegram-native-v2`, and `telegram_native_chat_authority_v2`. The managed claim is
`telegram.dialog.identity.v2` with compact JSON `[account_user_id, chat_id]`; its source item key
hashes stable account/chat/message identity. Public V1 document/projector/access/lifecycle behavior
and historical source receipts remain unchanged. No second canonical writer is composed.

Exact raw V3 custody and current generation/account/selected-dialog metadata are checked before
conversion. The native adapter validates original current assertion, authority digest, original
generation/installation/account/chat/message attributes, selected reference and recomputed V2
revision before excluding only mutable `telegram_authority_digest`,
`telegram_installation_generation` and `telegram_connector_installation_id` from the canonical
candidate. Stable provider semantics and topic identity stay in the immutable payload. The V2
compartment hashes tenant/source/account/chat into `telegram:service-custody:v2:<sha256>` and is
marked as custody-only through the existing handoff contract; it grants no employee audience.

The source helper `reconcile_telegram_managed_revision_v2` reads existing Evidence revision/head
state, preserves the original order/predecessor for recapture and binds a genuinely new revision
to the existing predecessor. The batch owner wired its exact source/version call in the sole
`IngestionCoordinator`. New observations use original raw V3 capture time in microseconds rather
than cross-generation Kafka offsets, which may belong to different partitions. No persistence,
schema, migration, policy, background process or compatibility flag was added. Current managed
raw composition must select V2 explicitly; the old V1 class stays a historical/component API.

Protected receipt `telegram-source-core-receipt-20261117T053707953488Z.json` records **8 passing
actual native PostgreSQL tests**: unchanged generation successor retains one canonical ID/head and
original provenance while recording both raw/generation receipts; real corrected message advances
with the exact original predecessor; recapture retains payload/ID; old generation, selected-scope
change and paused authority reject; raw byte mutation rejects and exact corrected bytes succeed;
content, generation, digest and account envelope mutations reject before explicit corrected retry.
The first edit check sampled a different normalized message than the mutated provider fixture;
the fixture was corrected to mutate the actually sampled message. That failed receipt is preserved.

Shared nonowner current-owner/dialog reads, current lifecycle/read/admission fences, grounded route
publication and deployment remain batch integration gates. These native tests do not establish
production role grants or a live account. Existing private app secrets, reference-only authority/
installation files, session directories and a native library matching the pinned SHA are available;
their metadata was inspected without opening an owner process or adopting old six-dialog scope.
Current authentication, consent and session health remain unverified.

### Typed intrinsic grounding and final source freeze

Added pure `app/telegram_grounding.py` primary and optional actor registration builders. The primary
builder accepts only policy `telegram-dialog-v2`, exact captured compact two-integer identity and
the managed dialog relationship. V2 author locators retain the exact account/chat/message URI and
add typed `#sender=<user|chat>:<id>&is_bot=<true|false>`; stable sender kind/ID/bot attributes must
agree at the native adapter. V1 author/source locators remain unchanged. The actor builder requires
the lease's actual source item key to match the URI message identity; absent or mismatched keys
fail closed. Nonbot user actors use provider PERSON identities, bots/chats use OTHER, with only
numeric provider labels and no employee/name inference or audience grant.

Final managed native correction receipt `telegram-source-core-receipt-20261117T054251810196Z.json`
records **10 passing tests**, adding sender-kind and opaque-author mutation→explicit correction
proof to the preceding eight. Pure intrinsic-grounding checks pass **12 cases**. Public V1 native
adapter/canonical/authority/activation checks pass **13 cases**, protected receipt
`telegram-source-core-receipt-20261117T053820237950Z.json`. Scoped Ruff and strict typing of the five
changed source modules pass. Shared integration owns actual lease source-item wiring, current
owner/dialog role reads, SQL gates, grounding/admission composition and deployed qualification.

## Current loader, managed lifecycle and guided successor closeout

The source current loader resolves the protected configured floor through the actual latest
lifecycle generation, requires exact current disabled/enabled artifacts, and rejects account,
owner, app-reference, source or tenant substitution. SETUP, READY, PAUSED, DISCONNECTED and
ACTION_REQUIRED never fall back to a predecessor. `TelegramManagedActiveTransportV2` starts no
owner during construction, closes an existing owner on no-current/change/pause, and checks current
authority before and after each native exchange. A named duplicate-owner RED justified one Linux
advisory ownership file inside the already private configured session root. Its descriptor is held
only for the managed owner lifetime; close/startup failure releases it. The inode is retained to
prevent competing lock identities. No session directory was adopted or actual TDLib started.

`load_current_telegram_native_chat_authority_v2(config, store=..., tenant_id=...)` is the shared
Evidence/pre-Think callback. Always pass the configured **floor** to
`telegram_runtime_generation_v1`; successors use sibling `generation-N` authority/prepared/active
paths and preserve original files. Reference-only authority files are atomically published without
overwriting an existing generation. Same-account session continuity never grants prior dialog
selection or participants' content.

### Actual nonowner native current/read/admission and controls

Protected receipt `telegram-source-core-receipt-20261117T063122886382Z.json` qualifies actual
source-runtime acquisition/lifecycle, raw worker, Evidence-coordinator sole canonical writer,
identity-repair-redrive current projector/grounder/pre-Think worker, and assimilation publication
in a disposable database with each role verified and IDLE before use. It proves READY, exact
grounding, single/bulk/visible current reads, pause and READY-state denial, same-grant primary/item
denial retention across capture, and reviewed successor restoration with the same original
ID/payload/order plus fresh current receipt. A principal without internal custody compartments
receives no read; no employee serving audience is inferred.

An exact delete control was ACKed while its message remained readable; RED receipt
`telegram-source-core-receipt-20261117T061627213524Z.json` is retained. Added explicit
`TelegramManagedControlV2` with original V3 capture clock, generation/assertion, producer versions
and raw lineage. `TelegramManagedLifecycleControlHandlerV2` applies only selected restrictive
facts through existing heads: message deletion, dialog revoke/migration and exact topic-member
item-scope revoke. Positive/current facts create no grants. The actual-role gate proves delete
persistence fault→no ACK with reads still READY, retained retry→denial, malformed quarantine→corrected
completion, foreign/generation rejection, idempotent replay, topic closure/read denial, and dialog
revoke remaining denied after a positive active observation. Pair-array Evidence attributes are
matched as exact JSONB pairs. Historical V1 document/lifecycle writers remain inactive here.

Known old-control same-consumer RED receipt `telegram-source-core-receipt-20261117T062735363541Z.json`
is preserved. Only a full exact V2 control SHA already journaled CONTROL_COMPLETE may retire as a
terminal no-op under current approved newer authority for the same installation/source. Unknown
old controls remain no-ACK. Journal SELECT uses explicit canonical-role `journal_connect`;
identity-role denial is retained in `telegram-source-core-receipt-20261117T062904596761Z.json`.
No grants were expanded. This proves known-control retirement, not full queue recovery; unseen
controls require original-object/version replay, and V2 Evidence retirement is a separate gate.

### Guided native HTTP correction and reconnect

Fixed-floor `/reconnect` RED receipt `telegram-source-core-receipt-20261117T063343773795Z.json` is
preserved. Source-owned `compose_telegram_source_onboarding_runtime_v2` in
`source_onboarding_telegram_managed.py` exposes the existing binding/mounted-app/acquisition-
transport/close interfaces; root composition must use this managed factory. Forms and callbacks
are generation fenced; stale callbacks/forms cannot contact an owner after handoff.

The native HTTP gate explicitly reconnects after review/activation, creates a cold disabled
successor without adopting scope, rejects a wrong account **before discovery**, supplies actionable
feedback, then verifies the corrected original account, selects fresh chats, cold restores and
reverifies, runs body canary, reviews and activates. Existing authorization/source services are
reused; no phone/code/QR login or new account is fabricated. Source-owned Pause/Disconnect actions
make busy-session feedback actionable. Missing Pause RED receipt `...064216399761Z.json` is retained;
the corrected gate exercises an active mock poll owner, feedback, HTTP pause, loader-driven owner
release, then full successor review. Positive source facts cannot clear same-grant denials.

Final affected current/onboarding/HTTP/component checks: **30 passed**, receipt
`telegram-source-core-receipt-20261117T064637139084Z.json`; strict typing of eight changed modules
and scoped Ruff pass. No schema/migration, second Evidence writer, paid/model/provider call,
allowance increase, production cursor/lifecycle reset, session adoption or deployment occurred in
this source work. Public V1 APIs and failed receipts remain preserved. Learning-record updates
belong to the batch owner.

Remaining external gate: staged native runtime, exact authenticated account/session and continued
per-chat participant consent/provider exception before any live read. App credentials and encrypted
directories do not establish these facts. Actual provider revoke/expiry, native session restart and
production reliability remain unqualified; Think/release stay false. Employee access and
domain/Cloudflare deferrals remain unchanged.

### Final handler delta and publication proof

Final consumer review found that topic membership must use the current Evidence head, not every
historical revision. Named RED `telegram-source-core-receipt-20261117T065353871350Z.json` proves that
closing an old topic incorrectly revoked a message already moved to another topic. The minimal
query now joins `evidence.source_items.current_head_evidence_id`; both moved-out preservation and
current-topic restriction pass. Combined membership/full-role receipt:
`telegram-source-core-receipt-20261117T065445744730Z.json` (**2 passed**). Final full-role receipt
`telegram-source-core-receipt-20261117T065611780464Z.json` additionally proves an authorized
assimilation claim and release of the exact READY route, alongside all negative publication gates.

The handler now exposes optional `retire_control: Callable[[bytes], bool]`. It is invoked only for
an older same-installation/source typed V2 control after current approval and exact-journal miss;
only verified True plus a second current-authority check returns a terminal no-op. Default/False
remain no-ACK. The batch's separate original-V3 replay callback and its pending-frame proofs own
qualification of that optional recovery path; this report does not infer blanket retirement from
the port. Known exact completed controls keep their original narrow journal gate.

### Raw factory recovery and separate verified retirement proof

Scoped actual root raw-factory receipt `telegram-source-core-receipt-20261117T070238090888Z.json`
passes the retained raw restart gate under source-runtime credentials: g3 custody under reviewed
g4 emits typed DLQ, lost ACK repeats idempotently, and the **same consumer** advances the following
g4 frame through the actual Evidence coordinator and managed pre-Think READY. Paused current
authority and backend failure retain position without output or ACK; explicit restore/retry works.
Original object bytes and provider request count remain unchanged. This was proof-only source
work; the root-owned unavailable-authority branch now raises PermissionError separately from
obsolete-context ValueError. It is provider-free PostgreSQL/worker proof, not real Kafka recovery.

The separate retirement owner reports root-factory V2 Evidence pending/lost-ACK and original
pending control replay proof in private `hr-authority-core-receipt-20261117T070108.178288Z.json`:
exact original V3 reconstruction terminally retires the old frame without head mutation, forged
controls reject, lost terminal ACK recovers with the raw reader unavailable, and the same consumer
then applies current g4 deletion. This supersedes the earlier pending V2 replay gap when that
callback is wired. Historical V1 queues and live operation are not inferred from these V2 gates.

## Read-only local packaging inventory

Current live profile metadata remains v30: ConfigMap `onboarding-config` / `onboarding.json` has no
Telegram configuration. Owner-only `provider-apps` contains none of the three Telegram env keys.
Onboarding mounts `/state` writable; poll mounts it read-only. Other metadata readers also mount
state read-only and receive no Telegram credentials.

Local image `fyralis-collaboration-qualification:v30` is Linux AMD64, image-config digest
`f35b48e1017f01d6b7652b67c493bfe63351a81f699cc2a71cb050c4247a1bf5`; onboarding/poll pod status reports
manifest digest `dd16f1c43bd8aab7e19da5fc469ff6fbb9935fc08f7d32c61c4b665d0c00a48c`. Network-disabled,
read-only image inspection starts only Python filesystem inspection: no library binding or app
owner. v30 contains the old owner CLI but no libtdjson, native pin, or new managed/current/guided
onboarding/lifecycle/session modules. It cannot run the new flow as packaged.

| Required input | Exact source or minimum local placement |
|---|---|
| Trusted native binary | `/home/sarthak/fyralis-live-qualification/telegram/runtime/libtdjson.so`, 49,184,728 bytes, SHA-256 `b7731d9aaeada9eee6877edae046ba81e477cd7845e5c632868342db7b479b41` |
| Native pin | `deploy/telegram/tdlib/native-pin-linux-amd64.json`: TDLib 1.8.69, source `4c6377aa7386c39217878a9a56d581922ad37ca4`, Linux AMD64 |
| New image assets | Include frozen source modules plus binary, e.g. `/app/native/telegram/libtdjson.so`, and pin at `/app/deploy/telegram/tdlib/native-pin-linux-amd64.json` |
| Runtime library dependencies | Static ELF requires ssl3, crypto3, zlib, libstdc++, libm, libc and Linux loader; exact paths exist in v30 |
| Private native session | Fresh dedicated persistent owner volume, e.g. `/var/lib/fyralis/telegram/session`, writable by the same onboarding/poll UID, mode0700, same advisory lock identity; mount to those owners only |
| Approved metadata | Private floor authority/prepared/active paths under `/state/telegram`; preserve successor `generation-N` artifacts. Metadata readers keep read-only mounts |
| SDK mapping names | `FYRALIS_TELEGRAM_API_ID`, `FYRALIS_TELEGRAM_API_HASH`, `FYRALIS_TELEGRAM_SESSION_KEY` remain authority reference names only. Managed V2 resolves its exact mounted versioned JSON app bundle into a private SDK mapping; no Deployment environment setup or provider-apps envFrom |
| Guided app custody | Dedicated `telegram-app-credentials` Secret/key `credential`, mount `/var/run/secrets/fyralis/telegram-app`; owner-private staging `/var/lib/fyralis/telegram/app-staging`, separate from `session/` and shared `/state`; metadata holds references/digests only |
| Opaque lifecycle reference | `session_secret_reference` identifies approved custody, not a pasted Telegram session blob or proof of authorization |

Do not reuse old session directories or the retained six-dialog installation. A fresh configured
SETUP profile and empty private root remain lazy until an explicitly authorized operator action.
No deployment, Secret, profile, image build or shared file was changed by this inventory.

Necessary packaging verification is scoped: existing `tests/deployment/test_telegram_tdlib_build.py`
for pinned inputs; a Telegram-enabled/absent local-profile check for exact owner-only bundle, pin/lib
paths and private staging/session mounts; cold onboarding/poll/raw/Evidence/pre-Think factory tests; image
file hash/dependency verification without opening a session; and the already qualified source
current/guided/native-role gates. Actual native session/bootstrap/restart and live consent remain
separate, explicitly authorized qualification.

## Guided customer-owned app entry and key custody

The original managed page required externally supplied app credentials and a manually supplied
session key. Missing-UI RED `telegram-source-core-receipt-20261117T073021265418Z.json` preserves
that gap. Telegram's [app registration instructions](https://core.telegram.org/api/obtaining_api_id)
require the customer's own API ID and API hash; these are separate from
[account authorization](https://core.telegram.org/api/auth). The source page now links directly to
my.telegram.org, guides API development tools, asks for only those two values, and never displays
or requests the session encryption key.

Lifecycle inventory: added source-owned `telegram_app_credentials.py` and reference-only
`app_credentials` configuration; modified managed onboarding/HTTP/current-account anchoring and
the owner's lazy SDK mapping. Managed V2 external API/session-key environment inputs are
superseded. Public V1 environment composition is deliberately preserved as inactive compatibility;
its removal belongs to the batch's eventual V1 retirement gate. Existing credential-version
tables, Kubernetes writer/resolver, private atomic writer, authority artifacts and sole Evidence
owner are reused. No migration, schema, queue, new crypto, provider grant, runtime environment
mutation or second document owner was added. No historical artifact or failed receipt was removed.

The new private checkpoint is owner-owned mode0700/0600 under a dedicated staging directory,
outside shared reference metadata and the encrypted session root. It precedes digest issuance and
Secret PATCH. Same-input cold retries before/after PATCH recover the same generated key. Only an
exact mounted bundle matching the pending digest and tenant/source/install/generation/owner may
be acknowledged ACTIVE; onboarding then deletes matching staged bytes. Failed digest receipts
remain. The key stays in the managed Secret and is preserved across explicit same-account reuse
or app rotation. Missing custody for an existing encrypted session rejects regeneration.

The source-runtime principal native HTTP gate proves invalid input feedback, correction, exact
projection before any fake SDK start, account discovery, bounded body canary and review/activate;
same-account reconnect requires explicit app reuse and fresh scope review. An already open owner
rechecks its exact mounted bundle before and after each request and closes on projection drift.
Only onboarding and poll may receive the private mount; other service roles receive neither the
bundle nor session/staging volume. Packaging and its actual mount isolation remain root-owned.

Named correction RED `telegram-source-core-receipt-20261117T075937824307Z.json` showed that a
verified but never-activated account could receive “Reconnect” feedback without a usable route.
The corrected route disconnects and creates a disabled successor, anchored to the original
durable native verification receipt when no original active artifact exists. It preserves the
session key, supports explicit API correction, rejects scope/canary skipping, and completes fresh
review and activation. This receipt anchor is account identity only, never an ingestion grant.

Executed intermediate proofs: app crash/projection/key core plus guided correction **6 passed**
in `telegram-source-core-receipt-20261117T080056121002Z.json`; affected current/owner/V1 HTTP/runtime
compatibility **25 passed** in `telegram-source-core-receipt-20261117T080258316689Z.json`. Source
typing and scoped Ruff pass. Final crash-to-native HTTP proof **4 passed** in
`telegram-source-core-receipt-20261117T080429345398Z.json`: initial setup plus both pre/post-PATCH
cold retries reach fake native account/dialog/canary/review/activation, preserving the same key;
verified-before-activation correction also completes. The final private freeze hashes source,
tests and this report only, never any app bundle or staging bytes.

Integration contract: `TelegramSourceOnboardingRuntimeConfigV1.app_credentials` is required by
managed V2 and contains `secret_target {namespace, secret_name, secret_key}`, absolute
`secret_mount_root`, and absolute owner-private `staging_directory`. Its
`session_secret_reference` must equal the Secret target URI. The managed composer accepts an
optional `patch_secret` injection; production defaults to the existing in-cluster writer.
`load_telegram_app_environment_v1(config, authority, store=...)` is read-only for poll, requires
current lifecycle and exact ACTIVE mounted digest, and returns only the SDK reference mapping.
Staging cleanup belongs to source app entry, not deployment cleanup or metadata readers.

Remaining external gates are unchanged: root image/profile wiring and mount verification, a fresh
explicit account login, continued per-chat participant consent/provider exception, actual native
session restart/revoke/expiry, and production reliability. All app proofs use a fake Kube PATCH
and fake TDLib process boundary; no actual Secret, login, native library load or provider call
occurred. Think and route release remain false for live operation.

### Independent review: ACTIVE poll mounted-bundle gate

Independent custody review found no concrete implementation defect, but correctly identified that
the earlier already-open wrong-mount check covered onboarding before activation. Added only the
named `test_active_managed_poll_wrong_app_mount_blocks_sdk_and_restores_same_grant` proof. The
actual managed onboarding factory reaches ACTIVE under the disposable source-runtime principal,
then its acquisition transport and real acquisition client issue a baseline selected-dialog
history request. Replacing the mounted bundle yields no extra SDK call and no page. The native
process closes; lifecycle, active installation bytes and ACTIVE credential version remain exact.
Restoring the original bundle resumes on the same managed transport, with an identical request
cursor and response, without a new reviewed grant. Transport cursor/page behavior is proved here;
the separate governed raw-factory gate owns durable consumer/cursor progression.

Receipt `telegram-source-core-receipt-20261117T085958733011Z.json`: **1 passed**, no provider calls,
Think/release false. Scoped Ruff and diff checks pass. This is a test/report-only delta; packaged
source hashes remain identical to `telegram-guided-app-custody-freeze-20261117T080724930115Z.json`.
