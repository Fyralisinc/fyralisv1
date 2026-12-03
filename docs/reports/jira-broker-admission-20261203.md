# Jira broker admission and local transport recovery — December 3

Requirement: incomplete HTTP input must never issue durable Jira authorization work; clients must
receive actionable feedback, correct the request and complete native authorization/recovery.
Unauthenticated connections must not allocate unbounded handlers or hold TLS/header/body reads
indefinitely. The earlier operator repair exposed this same failure family in the separate broker.

Before implementation a native truncated /v 1/jira/begin POST returned 200 and issued a flow despite
declaring Content-Length:1000. The retained RED receipt is broker-admission-red-20261202.xml.
The corrected boundary returns 400/incomplete_body with instructions to resend the complete request,
before calling the application or mutating encrypted state. Native correction completes the actual
begin/callback/redeem flow and reads its grant after cold reconstruction. The strengthened
correction witness resends the exact original body with corrected framing and proves the same
return state/verifier reaches redemption; that focused final case passes separately.

## Producers, consumers, active wiring and recovery

- JiraBrokerOAuthCoordinatorV 1 produces JSON begin/redeem/token/retire requests; browser callbacks
  use the existing GET route. JiraBrokerHttpApp authenticates enrollment and dispatches to the
  existing JiraByocBroker/EncryptedJiraBrokerStore. All broker routes cross one server handler.
  Native refresh, ambiguous-result containment, cold replay, retirement, stale generation and
  enrollment/backup-restore denial controls remain unchanged and execute in the focused HTTP gate.
- jira_broker_http_server now uses the same bounded admission owner as the operator. It rejects
  incomplete declared bodies before dispatch, keeps its 16384-byte input ceiling and existing
  30-second post-admission socket timeout. Provider call budgets, transactions, issuance, credential
  projections and grant/state formats are unchanged.
- jira_byoc_service constructs TLS 1.2+ context/certificate before binding and passes it into the
  builder. TLS negotiation runs inside an admitted worker; the listening socket is no longer
  wrapped. Non-loopback builder use requires a TLS context. The actual executable proves correction
  from forbidden plaintext wildcard binding to a working verified-TLS wildcard service.
- The prior operator-only private server class moves unchanged into bounded_ingestion_http.py as
  BoundedIngestionHttpServer. AST comparison proves the class body identical after its explicit
  rename. Both current consumers use it; the old class/constants are removed from the operator
  module. Defaults remain 8 active connections and 10 seconds absolute TLS/header/body admission.
  Complete admission cancels that timer; existing controller/provider budgets then apply, while
  the connection slot stays held through response completion. No compatibility alias remains.

The wider listener search still finds webhook_ingress.py, github_code_health.py and standalone
trial_onboarding_http.py/telegram_onboarding_http.py, plus the local-only HTTPS router script.
They do not inherit this fix or its qualification. The unrelated qualified model transport is
preserved outside ingestion scope. No whole-ingestion/public-edge admission claim is made.

Added: one shared implementation file, focused native regression assertions, a named Make target
and this report. Modified: broker HTTP/service, operator import/construction, existing HTTP/service
proof, the reviewed Makefile input fingerprints and learning records. Retired: duplicate operator ownership and broker listener TLS wrapping.
Preserved: all grant/credential/authorization/custody/publication owners and historical receipts.
No schema, migration, dependency, application configuration flag, credential, source generation or
production deployment changes. No temporary compatibility path or postponed owned-copy cleanup.

## Executed proof and retained failures

50 focused checks pass with zero skips: both complete HTTP files, standalone broker service tests
and the operator CLI shutdown/context cases. The original operator framing/login/session controls
survive the extraction. Header/body trickle expiry, over-cap closure, released slots and corrected
login execute through both server builders. The broker adapter in the shared admission test isolates
framing/slot behavior; actual broker authorization and encrypted persistence are proved separately.
Both native TLS boundaries accept verified clients while another stalls its handshake, then expire
that connection. CA/hostname rejection controls remain. Two focused TLS checks pass again after
strengthening the actual service's positive TLS case to wildcard binding; no repeated broad suite.

One additional provider-free native PostgreSQL test passes through broker credentials, source
onboarding, discovery/canary/activation, refresh, cold recomposition and explicit successor. This
uses synthetic local provider responses, encrypted SQLite and an empty owned PostgreSQL database,
not a live Jira grant or company copy. The normal fixture checks OID/clients, drops its own empty
proof database and checks absence. Final catalog shows zero fyralis_test_* databases. No copied
company database was created. Free host disk at closeout preparation was 8.6 GiB.

The first native test setup failed because no default local Unix PostgreSQL socket existed;
the first explicit configured DSN then hit a stale Docker address after restart. Neither is a
passing/skip receipt. Reusing the identified original PostgreSQL container's verified loopback
55439 port allowed the isolated proof, without modifying original company data or test infrastructure.
The December 2 interrupted combined test has no final receipt and is not counted. Original RED and
setup failures remain retained; no test, denial assertion or witness was removed to pass.

make test-ingestion-http-admission now names these same 50 checks plus the native onboarding case.
Its exact test selections were already executed in the receipts above; make -n verifies wiring.
The aggregate command was not redundantly rerun as a new 51-check claim. Static consolidation,
scoped Ruff/format and whitespace pass after explicit Makefile witness review. The initial gate
correctly rejected the additive target because168 input records across14 guarantees pin the entire
Makefile. The private review script proves removing exactly the new target reconstructs every old
Makefile byte, including all recipes and selections. It then changes only those168 input hashes
and review links; undoing those fields reconstructs the entire old manifest exactly. Test bodies,
parameters, fixtures, assertions, guarantee membership and prior target recipes remain unchanged.
No blind manifest regeneration or weakening was used. The affected guarantee IDs are:
learning-provider-callback-phase-continuity, company-learning-intent-conformance,
goal-native-identity-continuity, learning-complete-operation-reuse,
product-comparison-packet-delivery, product-context-budget-discoverability,
pilot-native-interaction-qualification, ask-material-coverage-identity-support,
learning-complete-authorization-batching, learning-complete-host-performance-qualification,
learning-provider-inquiry-complete-operation-batching, learning-verified-receipt-and-source-work,
structural-host-work-owner-bounds and learning-host-contact-checkpoint-and-page-reuse.
The failed checker receipt remains preserved alongside the reviewed passing result. No frontend,
unrelated application, provider/model or broad performance suite was run.

Private receipts under /home/sarthak/fyralis-live-qualification/production-foundation-20261201:
broker-operator-admission-final-20261203.xml, broker-admission-native-loopback-20261203.xml,
broker-admission-wildcard-tls-20261203.xml, broker-admission-exact-correction-20261203.xml,
broker-admission-gate-consolidation-20261203.txt
(the retained rejected input pin), broker-admission-reviewed-consolidation-20261203.txt and
review-admission-makefile-witness-20261203.py.
The native protocol/core is provider-free qualified for these cases. The candidate is not deployed
to the running operator or authorization broker, nor qualified for public edge/sustained load.

## Authorized existing GitHub transport recovery

After the host restart the original PostgreSQL/Kafka/MinIO containers remained running but their
kind-network addresses moved. The configured PostgreSQL address refused connections; several
GitHub deployments were unready. Source generation 2 remained healthy, enabled and unpaused; no
human-paused run was resumed. The existing reviewed recovery CLI first ran dry with the retained
trusted object-store ID/mount receipt and credential-bound HEAD preflight at the current original
store. It then applied only PostgreSQL hosts in local-runtime/local-code-runtime, and S 3/Kafka
endpoints in transport-runtime, replacing all 7 consuming deployments. No SQL job edits, provider
credential rotation, activation change, allowance or resource increase occurred.

Before/after hashes prove only those 4 Secret fields changed and all ConfigMaps stayed identical.
All 7 replacement GitHub pods later report ready with 0 restarts. A repeat dry run reports no remaining
changes. This is another observed manual address recovery, not automatic reboot-safe service
identity or sustained reliability. The prior exit 137 remains historical unclassified evidence.

At 04:26:08 UTC (10:11:08 Nepal), the current visible head remained 56,735 chunks/0 publishedvectors and
the global cache 58,130 inputs. All 56 explicit Think/release settings across local deployments remain
false; code limits remain 2 CPU/2 GiB. The newer default lexical job is RUNNING attempt 2 with a fresh
lease; the original pinned embedding job still records attempt 37 with an expired pre-restart lease.
They are different jobs. This newer default commit does not match the old qualification pin.
A later pod read shows all 7 ready; one intervening deployment-status sample showed raw ready 0,
so no sustained-availability claim follows from these snapshots.

The existing native scheduler prioritizes lexical work for the live default branch. Do not label
its attempt 2 as embedding progress or silently change the pinned final audit. The choice of final
qualification snapshot has been surfaced to the human; no pin/allowance/scope/flag was changed.
The old finalizer was not run, its restart/assertion requirements were not weakened, and caches
are not published vectors or a completion percentage. Full exact input/vector/current-read proof,
closed-PR retirement re-audit and final managed restart remain open.

Private recovery receipts: transport-dry-run/applied/noop-20261203.json,
transport-preservation-before/after-20261203.json and broker-final-github-checkpoint-20261203.json.
Historical receipt files were not overwritten. No new data copy or cleanup scheduler was added.

## Remaining gates

Broker/operator code requires exact artifact promotion and deployed acceptance. Remaining native
listener admission paths require their own custody/correction gates. Agreed 15-minute freshness,
zero loss after durable acknowledgement and one-hour recovery are provisional targets, not passed
by these component tests or this manual recovery. Backfill/retention, current workload coverage,
representative load, explicit restore failure domains and external cloud/provider qualification
remain open. Think/model search, employee serving and route release remain disabled/deferred.
