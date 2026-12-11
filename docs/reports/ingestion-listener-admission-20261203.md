# Native ingestion listener admission — December 3

Requirement: bounded connection/thread and absolute input admission, complete request headers and
declared POST bodies before controller/native side effects, and successful explicit correction
through the actual native boundary. Preserve authentication, authorization, replay, state and
publication controls. The affected inventory/lifecycle and new shared failure are recorded in
[the plan](../plans/ingestion-listener-admission-20261203.md).

## Failure evidence and minimal repair

The original remaining builders accept excess stalled connections. Partial valid forms return 303
and publish the trial/Telegram configuration rather than rejecting incomplete declared bodies.
The first reuse candidate fixes those body/bound violations, but three trickled-header cases still
invoke callbacks after admission expiry. Python's standard header parser accepts EOF without the
terminating blank line: shutting down the socket can turn incomplete input into dispatch. Early
half-close has the same defect on already bounded operator/broker/webhook listeners.

All twelve early-EOF cases fail before the shared fix: six native builders, with/without the last
header-line CRLF, all lacking the actual blank terminator. A shared CompleteHeadersRequestHandler
now observes only the standard parser's header readline calls, then removes that temporary hook.
It preserves standard version/error/line-count/line-size parsing and returns content-free actionable
400 before dispatch when header termination was absent. It does not copy the parser, retain headers
or add another input buffer. The standard BufferedReader remains the body reader; successful native
configuration/custody checks prove buffered body bytes survive this boundary. The native ingestion
frame requires a terminating blank line; incidental headerless EOF acceptance is superseded, with
no promised legacy HTTP/0.9 compatibility introduced.

All six native builders use this one handler base. Existing operator/broker/webhook servers keep
their unchanged bounded server owner. Health/trial/standalone Telegram now reuse that owner at the
same fixed eight handlers and ten-second absolute input admission. Health callbacks and standalone
controller work cancel the admission timer only after complete input, retaining their own operation
budgets and holding a slot until response completion. Trial/Telegram reject a short body before
application dispatch with fixed resend instructions. No credential/form content enters feedback.

## Affected producers, consumers and lifecycle

- GitHub code runtime starts the existing /live and /ready server. Existing liveness/dependency
 callbacks, safe errors and running-model reuse remain; no second model or changed readiness policy.
- Trial runner composes the standalone loopback builder and operator web app. Session/bootstrap,
 OAuth/discovery, selected disabled configuration writes, private file durability/replay and receipt
 reads retain their existing owners. The new native proof uses the existing public-channel contract.
- Telegram CLI composes its loopback builder/app. CSRF, native protocol/current state, scope/terms/
 consent guards, reference-only activated installation callback and file permissions remain intact.
- Managed operator HTTP, Jira broker TLS/controller and shared webhook composition now inherit the
 same header guard. Native broker grant/recovery and Notion signed custody/wake/replay are retested
 because their parsing boundary changes. No raw/normalize/canonical/current/pre-Think owner changes.

Added: one minimal handler base, focused socket witnesses and public-trial native correction case,
this plan/report and private proof receipts. Modified: shared module and six builders, strengthened
existing Telegram native file-publication proof, named admission target and reviewed Makefile input
fingerprints. Original trial fixture/assertions are preserved verbatim. Superseded: three direct
unbounded server constructors, their incomplete-body dispatch and all six EOF-header dispatches.
No obsolete native constructor wiring or parallel parser remains. There is no temporary compatibility
mode/flag/alias to retire. No schema, migration, dependency, source scope/state/credentials, resource
policy, deployment or background observer changes. Existing live indexing image stays fixed.

Global search also identifies the model qualified-transport forwarding server, whose settlement
and paid/paused campaigns are outside ingestion control; it is untouched and unqualified here.
Private qualification HTTPS routers are not shipping native ingestion builders. No public-edge,
external TLS/proxy, live-provider/load or full-release claim follows from this internal gate.

## Executed proof and preserved failed approaches

The final focused socket/native correction set passes 28 cases: twelve six-builder header EOF/
correction cases, eight connection/header/body-trickle cases, six complete-operation budget cases,
and both actual standalone configuration writers. Resource adapter callbacks test only admission;
they are not represented as provider or authority qualification. The real trial case now also
proves incomplete-header bootstrap cannot consume the one-time token, corrected bootstrap issues
a session, partial-body save has no file, absent session/wrong origin deny, complete correction
writes a disabled 0600 configuration, exact replay preserves bytes and receipt revisit succeeds.
Telegram partial-body activation does not write or send a protocol request; bad CSRF stays denied;
corrected activation writes the native reference-only 0600 installation under existing authority.

The directly affected component/composition run executes 99 cases: 97 pass, two unrelated cloud-DB
TLS composition cases fail before probe setup. Their existing test guard replaces subprocess.Popen
with a function, then a first import of an unchanged gopls annotation indexes that function. No
HTTP listener or changed parser is reached. Leave that infrastructure untouched and do not count
them as proof; the admission target selects the actual native probe health/error test. Its separate
scoped rerun passes. The combined distinct successful socket/component/composition evidence is
123 cases (the two standalone correction cases overlap the 28-case set); this is not a passing
99-case aggregate or a claim to repair those unrelated import cases.

One native PostgreSQL broker onboarding/refresh/cold-successor case passes. An initial launcher
omits FYRALIS_PR1C_ADMIN_URL, so three Notion cases skip; those skips do not count. The corrected
launcher retains existing local administrator authentication, creates only the fixture's empty
isolated databases/nonowner roles, and all three affected Notion custody/nonce/bootstrap/current/
replay/correction cases pass with zero skips. It does not copy company data or change credentials.
The fixtures check exact owned OID and clients, drop their own databases/roles and verify absence.
Final catalog/resource/source-state checks are recorded separately before closeout.

The old trial saved-receipt fixture selects a private DM without explicit compartments. Executing
its exact unchanged ad038aac body reproduces failure against the existing native authorization
contract (valid-looking save returns 400). Its original input/assertions remain unchanged; no guard
is weakened and no private-DM qualification is claimed. The new native public-channel fixture makes
the required complete correction/file-publication proof concrete. Original failure, first reuse
candidate, header RED, skipped launcher and corrected positive receipts remain preserved.

Private evidence root: /home/sarthak/fyralis-live-qualification/production-foundation-20261201,
with remaining-listener-*, shared-header-* XML/JSON receipts. No real tenant data, keys or logs are
committed. No model/provider call or allowance change is needed for these provider-free proofs.

## Gate preservation and remaining qualification

The existing test-ingestion-http-admission target gains only the new focused selectors. Exact
removal reconstructs Makefile at ad038aac byte-for-byte; every previous target/selector remains.
Only the 168 full-Makefile input hash/review fields across the existing 14 guarantees are refreshed
following that additive review. All other manifest data, witness bodies/parameters/fixtures and
membership remain unchanged. The review receipt and static/dry-run results are retained privately.
The larger unchanged aggregate is not rerun for test-count confidence. Scoped Ruff/format, mypy on all seven affected source modules, whitespace and static preservation
checks pass. Dry-run validates the selected paths; full release/deployment is not part of this proof.

The running code worker is deliberately not redeployed for this HTTP repair. Think/route release
remain disabled and worker resources remain 2 CPU/2 GiB. Current-default full vector publication,
exact input/vector/current-read audit, final managed restart and sustained memory qualification
remain open. Bounded managed progress is recorded at closeout independently of HTTP evidence.

## Managed indexing and cleanup closeout

At 06:53:41 UTC the exact current default target has 15,038/85,181 canonical inputs cached,
70,143 missing and zero published vectors. The retained qualifier passes fresh current authority,
exact capture pin, strict 2 CPU/2 GiB and all 12 retired-view denial reads, with default:model pending.
At 06:54:45 UTC the same managed Pod as the 06:11:46 handoff is Ready on the unchanged v3 image,
model attempt 11 RUNNING, zero restarts and parent oom/oom_kill/oom_group_kill all zero. Global
cache is 61,890. Anonymous memory is 1,863,925,760 bytes and file cache 242,991,104; max-pressure
events are 584. This is a bounded observed interval, not full or lower-incidence OOM qualification.
All 56 explicit Think/release flags remain false and source state is unchanged. No runtime rollout,
restart, source activation or paused-work resumption is performed by this HTTP work.

The native fixtures retire only their empty owned databases and nonowner roles after OID/client
checks. Final catalog has no fyralis_test_* or fyralis_pr1c_* database; free space is
7,865,077,760 bytes at closeout. No new full data copy, persistent test server, background observer
or compatibility path remains. Socket servers close in finally blocks, private fixture outputs
stay under isolated temporary directories, and original source/cache/failure receipts are preserved.
The shared handler and three bounded constructors replace their obsolete uses now; remaining work
is exact deployment/external/load proof and the explicitly unverified profiles, not duplicate wiring.

Records updated: journey current position and dated entry, decisions for the shared header law,
learnings for parser EOF versus socket expiry, and TODO status for the completed provider-free
listener slice versus open release/memory gates. The memory plan retains its earlier pressured
result and now explicitly links the actual bounded managed handoff; no failed gate is erased.
