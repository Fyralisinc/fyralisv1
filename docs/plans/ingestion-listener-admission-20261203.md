# Remaining native ingestion listener admission

Requirement: native ingestion listeners bound connection/thread admission and absolute input reads;
incomplete declared POST bodies cannot invoke controller/native protocol/configuration publication.
A corrected complete request must finish through the actual boundary, retaining authorization,
state/custody and publication controls. This follows the prior operator/broker/webhook incidents;
reuse their existing fixed eight-connection/ten-second admission owner without changing it.

Affected inventory: github_code_runtime composes start_github_code_health for running-process
/live and /ready; callbacks check liveness and existing DB/S3 readiness without a second model.
scripts/run_trial_onboarding.py uses build_trial_onboarding_server; its web app issues operator
sessions, OAuth/discovery and selected disabled Slack/Notion configuration through the native
TrialOnboardingService writer. The Telegram CLI uses build_telegram_onboarding_server; its web app
checks CSRF and native onboarding states, sends protocol requests through TelegramOnboardingService,
and writes the reference-only activated installation through its callback. These three constructors
still use direct ThreadingHTTPServer. Existing operator/broker/webhook constructors already reuse
the shared owner; no change to their runtime or executed proof is needed.

The provider qualified-transport loopback forwarding server owns model allowance settlement and
is outside ingestion control; do not touch or invoke it or resume paid/paused campaigns. Retained
private qualification HTTPS routers are also not shipping native ingestion builders. Neither
receives qualification from this work. Telegram/trial loopback rules and external TLS ownership
remain unchanged. Native raw/current/pre-Think publication is not a consumer of probe input and
receives no blanket qualification from these HTTP checks.

Lifecycle: modify only the three listener builders, their scoped socket/native correction tests,
the named existing admission target and explicitly reviewed full-Makefile input fingerprints.
Add this plan/report and private RED/positive receipts. Supersede direct unbounded construction and
partial-body controller dispatch in these builders. Retire no public API or compatibility path.
Preserve all callback, CSRF/operator/origin, body/path bounds, native state, reference/configuration
formats, file permissions and replay/conflict checks. No schema, migration, dependency, new flag,
policy setting, background task, tenant data copy or deployment is added. Leave the active v3 code
image and 2 CPU/2 GiB limits fixed; Think/release remain disabled. Preserve all original evidence.

Executable gates: reproduce partial-body issuance/publication before patch through real local HTTP
and native trial/Telegram configuration writers; prove corrected complete save, denial, revisit and
idempotence with actual files. For all three builders prove excess connection rejection, absolute
header/body trickle expiry where applicable, freed capacity and corrected successful read/action.
Prove complete input releases the admission timer before readiness/controller work, preserving its
existing operation budget. Retain existing probe health/error distinctions, loopback and CLI guards.
Run only the directly affected tests and scoped static checks. Do not rerun unchanged source or
frontend suites. No live provider/model is needed. Full release/deployment and external/load proof
remain open. Check managed indexing progress/OOM/authority separately; do not count this fix as
current-default full publication or memory qualification.

## New shared framing failure found by the candidate gates

The first reuse candidate passes partial-body correction and connection bounds but fails all three
header-trickle no-dispatch assertions. BaseHTTPRequestHandler accepts EOF while reading headers;
expiry shuts down the socket, then its permissive parser can dispatch the incomplete GET anyway.
Early half-close has the same effect before the timer fires. Expand the affected boundary to all
six native ingestion builders, including already bounded operator/broker/webhook. Twelve native
half-close cases (six builders, with/without final header-line CRLF but no blank terminator) must
fail first. Add a minimal shared handler base that observes header read termination while the
standard parser retains its request/version/limit semantics, restores the reader, and returns
content-free actionable 400 before dispatch if required termination was absent. Keep the server,
connection cap, timer, TLS and operation budgets unchanged. Wire every native builder to this one
base; no compatibility path or parser copy. Rerun the directly affected operator/broker/webhook
native correction and custody checks because their actual parsing boundary now changes.

The original trial saved-receipt fixture selects a private DM without required compartments. Its
unchanged ad038aac test also fails the existing native authorization contract, independent of HTTP.
Preserve that original body and assertions; do not weaken source authorization or edit its input to
claim a pass. The new native public-channel case proves actual disabled-file publication, exact
replay/receipt and session/origin denials. The private-DM fixture/legacy picker gap stays separately
visible and is not a blocker for the framing repair or a private-resource qualification claim.
