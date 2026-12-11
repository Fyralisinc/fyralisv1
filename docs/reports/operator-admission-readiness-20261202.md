# Operator admission readiness — December 2

Requirement: unauthenticated connections must not allocate unbounded handler threads or hold TLS,
header and body admission indefinitely. An incomplete declared body must never reach credential
consumption or a controller action. Correcting the request must allow normal native login.

Native RED returned303 and created a session for a valid bootstrap token inside an incomplete
Content-Length:1000 body. The retained failure proves the actual HTTP boundary was affected;
application.handle's body-size and credential checks alone did not protect it.

## Affected paths and replacement lifecycle

The only active server producer is build_source_onboarding_admin_server; source-onboarding CLI
composes it for local HTTP or explicit TLS. The listener previously wrapped TLS before accept
returned, allowing one incomplete handshake to stall new admissions. The builder now owns TLS
wrapping inside a bounded worker, replacing that listener wrapper. No parallel legacy TLS path
remains in this operator composition. All builder call sites and socket wrapping references were
searched, including tests.

The wider native-listener inventory also contains jira_byoc_http.py/jira_byoc_service.py (separate
credential broker with its own listener TLS wrapper), webhook_ingress.py (managed webhook runtime),
github_code_health.py (code-process probes), trial_onboarding_http.py and telegram_onboarding_http.py
(standalone loopback builders). They still use ThreadingHTTPServer; the broker sets a30-second idle
socket timeout only after headers. Those separate handlers have not received this operator fix or
native admission proof. Their global admission/framing gates remain OPEN; no shared-server or
whole-ingestion admission completion is claimed. qualified_transport.py also owns an unrelated
loopback model transport listener; model runtime changes are outside this ingestion slice. Mounted
source applications served by the main operator builder inherit its admission boundary without
changing their authorization, staging, publication or durable recovery owners.

The private server admits at most8 active connection handlers; excess connections close before
request parsing. Each admitted connection has a10-second absolute deadline across TLS negotiation,
headers and the complete declared POST body, including trickling clients. It closes the connection
on expiry. After full input admission, the timer is canceled and existing provider/controller
budgets apply. The connection slot remains held until response completion. This does not claim a
new provider-operation timeout or public-edge capacity qualification. Fixed internal limits add
no configuration keys or flags. The existing65536-byte body bound is preserved.

A truncated declared POST body returns400 with instructions to resend the complete request,
without calling the application. The native correction test then resends the complete login and
receives303. Non-loopback construction now requires both explicit permission and a TLS context;
a boolean alone cannot silently construct plaintext. CLI loads the certificate before binding,
retains TLS1.2 minimum, passes the context to the builder and preserves shutdown cleanup.

Modified: HTTP server, CLI TLS composition, focused native/CLI tests and operator runbook.
Added: this proof record and dated learning records. Retired: wrapped listening socket and
unbounded admission behavior. Preserved: authentication/session/CSRF/controller contracts, local
bootstrap mode, provider callbacks and their budgets, persisted state and historical receipts.
No schema, migration, database, dependency, credential, source generation, chart, worker resource,
allowance, feature flag or deployment change. No temporary compatibility path or cleanup flag.
No proof database or company copy was created; native sockets/threads close in test finalizers.

## Executed proof

The full admin HTTP file passes33 checks, including the original authentication/session/mounted
route assertions. New native checks prove truncated-login rejection plus corrected success,
header/body trickle expiry, over-cap closure, released capacity plus successful login, and complete
admission followed by a controller taking longer than the admission deadline. Verified local TLS
preserves wrong-password feedback, corrected managed login, secure cookie and catalog access while
another raw client stalls its handshake; that client expires. CLI plain/TLS construction and
interrupt cleanup pass separately after correcting a fixture comparison of parsed Path values.
The combined receipt retains that initial fixture failure; no production error or guard weakening
was needed. Focused Ruff, format and whitespace checks pass. Static consolidation passes; no witness manifest was refreshed. Unchanged provider/database/frontend suites were
not rerun because application/controller/persistence behavior did not change.

Private receipts remain under /home/sarthak/fyralis-live-qualification/production-foundation-20261201:
operator-admission-red-20261202.xml, operator-admission-green-20261202.xml,
operator-admission-final-20261202.xml, operator-admission-cli-corrected-20261202.xml and
operator-admission-consolidation-20261202.txt. RED and intermediate failures remain evidence.
These are provider-free socket/component proofs, not cloud, public-edge, sustained load or
production qualification. Managed password deployment and exact release promotion remain open.
Pilot workload/history, freshness, retention and RPO/RTO targets still need human agreement before
capacity/restore acceptance; the outstanding question does not authorize invented targets.

## GitHub checkpoint

Read-only observation at13:18:35UTC: generation2 healthy; attempt37 RUNNING with a fresh lease and
no current failure; cache51,266 inputs, current visible head56,735 chunks and0published vectors.
All4 explicit Think/release settings in this namespace remain false; code limits remain2CPU/2GiB.
One previous container termination at12:19:14UTC has exit137 with Kubernetes reason Error. Earlier
logs/events did not establish its cause; it must not be labeled OOMKilled without evidence. Native
attempt reclamation resumed work, but this does not close sustained reliability. No pod restart,
source recovery or runtime mutation was performed in this slice. Exact input/vector publication,
current nonowner reads and final managed restart/audit remain open. The older finalizer's zero
restart requirement is not silently weakened. github-admission-observation-20261202.json retains
the sanitized checkpoint; cache counts are neither published vectors nor a completion percentage.
