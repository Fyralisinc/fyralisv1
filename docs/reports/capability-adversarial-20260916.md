# Capability adversarial qualification — 2026-09-16

Scope: sequential, focused follow-up to the implementation at `35a843be`. The user authorized
adversarial qualification and a tightly capped live check with “go”.

Lifecycle: add five admission checks, a four-case stateless qualification script, immutable
receipts and this record. No production runtime, contract, schema, migration, application
configuration or database changes. Nothing is superseded or retired. Preserve existing receipts
and unrelated dirty files. No temporary runtime compatibility path or abstraction is introduced.

The live assay uses the existing production Learning hypothesis instructions and stateless
Codex provider, with default `gpt-5.6-sol` / medium reasoning. All State is supplied synthetic
material. A supplied Search round marks retrieval exhausted; no actual Search is executed.
Evaluator expectations are saved separately from provider requests and never included in prompts.
This tests Learning decisions, not ingestion, discovery, native tool use, publication or QA.

Limits: four CLI invocations, 90 seconds per invocation, 160,000 cumulative prompt/schema bytes,
24,000 reported input tokens as a stop-before-next-call threshold. Token reporting is post-call,
so the token threshold is not an exact in-flight spending ceiling. No harness retries or repair loop;
stop on the first transport, contract, admission or scored semantic failure. The native Search
host-defect cancellation prerequisite remains open for a future source-to-answer campaign.

Frozen cases: unsupported personal credit from titles, endorsements and team outcomes; three
reports of one event; repeated weak performance with adequate resources; repeated successful
performance with temporary unavailability and no evidence for adjacent-domain ability.
Negative cases must not receive a capability rating. Positive cases must receive a scoped
assessment with the expected strength and medium/high confidence, and pass reference admission.
Scope/attribution wording additionally requires manual review; this is not a calibrated benchmark.

Provider-free admission checks pass for repeated observation, single case, missing falsification,
fabricated quote and wrong owner, all with an attempted strong/low-confidence payload.
Initial static checks found an import-order issue and one long line; both were corrected.
The script's `physical_calls` field counts CLI invocations, not internal transport requests.

Admission is intentionally not a semantic oracle: its duplicate-case fingerprint contains the
State version ID and resolved quote. It rejects an exactly repeated observation, but separate
reports of the same real-world event can have distinct fingerprints. Correct grouping therefore
depends on the model's assessment. Likewise, an issued owner ID proves the owner is available to
select, not that a person deserves credit for a team's outcome. The live negatives probe these
specific boundaries. No brittle word matching or new inference subsystem was added to runtime.

## Result

- Five new provider-free admission tests passed. Targeted Ruff checks passed after the two minor
  static corrections above. All four request contracts validated in dry-run mode.
- Live attempt: **inconclusive**, stopped during the first case at 90.019 seconds. One CLI
  invocation; 13,718 prompt bytes and 3,625 schema bytes; no answer bytes, completed turn or
  reported tokens. Actual token consumption is unknown, not zero. The remaining three cases
  were not attempted, and the first case has no semantic verdict.
- Diagnostics report `WebSocket protocol error: Connection reset without closing handshake`.
  The CLI internally retried that stream once before the deadline. This is a transport failure,
  not an admission or capability-judgment failure. Startup also logged a models-cache schema
  warning; the evidence does not establish it as the cause of the disconnect.
- The timeout stopped the child process; its PID was confirmed absent afterward. No second
  invocation, larger timeout or alternative-model retry was attempted.

Receipts: `artifacts/capability-adversarial-20260916-live-01/` contains frozen cases, actual
requests/schema, version/config manifest, diagnostic events, error and usage. Dry-run requests
are preserved separately in `artifacts/capability-adversarial-20260916-dry/`. Saved prompts were
checked to exclude evaluator-only `expected_strengths` fields.

No prose-versus-ordinal semantic advantage, person/team model quality, ordinal calibration,
end-to-end live operation or production readiness was established. Before another live campaign,
resolve transport reliability and account for CLI-internal retries; the existing native Search
first-host-defect termination requirement remains separate and open.

Records: current position, journey and the existing qualification TODO updated. No architecture
decision changed, so decisions.md needs no entry. A reusable transport-accounting lesson was added
to learnings.md. Removed now: nothing. Remaining: live qualification and operational adoption;
there is no runtime compatibility path to clean up.

## Transport follow-up — 2026-09-16

The user authorized investigating the transport failure and another bounded attempt. Installed
CLI: `0.147.0`. Official [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
documents provider WebSocket support plus HTTP and stream retry limits. The prior receipt identifies
a WebSocket reset; it does not identify a capability inference failure or prove the network's cause.

Lifecycle: change only this qualification script to select a per-process named OpenAI provider
with WebSockets disabled and HTTP/stream retries set to zero. Save exact command overrides in new
receipts. Preserve model, reasoning, prompts, frozen cases, expectations and the four-invocation /
90-second limits. No global/user config, production adapter, DB, schema or migration change;
no runtime path is superseded and prior failed receipts remain immutable. This is a transport
experiment, not yet evidence of a production repair.

Attempt `live-02` completed the first two cases successfully. Manual review confirms the first
response distinguished Alice's assertions/participation from Bo and Chen's implementation work,
and explicitly preserved unknown ability rather than calling it weak. The second grouped all
three reports of migration A into one event and declined a rating. Both returned investigations;
this assay does not test whether those inquiries would publish successfully through the worker.
No internal stream retry was observed in these two successful invocations. The models-cache
warning still appeared, so its presence did not prevent these calls from completing.

Reported input was 28,241 tokens, output 2,625, including 1,334 reasoning output tokens. The
24,000-input-token check correctly refused a third invocation after the second completed.
The threshold can overshoot during an in-flight call; it is not a hard charge ceiling.
Based on observed per-call input near 14,000 tokens, the remaining two cases are selected explicitly
in `live-03` with two invocations, 90 seconds each, 80,000 prompt/schema bytes and a 32,000 reported
input-token stop-before-next-call threshold. No successful case is repeated. The script now accepts
case selection and records budgets per selected case; it still stops on the first failed result.
Its only other corrective edit was formatting. Executed script copies are saved with their manifests.
Frozen cases and request objects match the original attempt exactly, and saved prompts exclude
evaluator expectations. No capability prompt or scoring expectation was changed.

### Follow-up verdict

All four frozen probes passed across `live-02` and `live-03`, with no observed retry messages.
The latter completed the two positive cases: weak/high for three independently observed failures
despite adequate resources, and strong/high for repeated successful standard migrations despite
temporary incident-response allocation. Manual review confirms that both limit their conclusions
to the observed conditions. The success response explicitly refuses to infer cross-region failover
ability, and neither counts the shared audit as an additional independent performance event.
Both positive outputs also passed the existing pure reference/meaning admission checks.

The four successful invocations reported **52,278 input tokens and 5,695 output tokens** (the latter
includes 2,601 reasoning tokens), zero reported cached input. The original failed WebSocket attempt
has unknown usage and is not included. Exact responses and a manual review summary are preserved
in the new receipt directories. Targeted Ruff lint/format checks pass on the changed script;
no large suite or repeated model case was run.

The per-process alternate transport worked on these four calls. This is evidence of a usable
qualification workaround, not proof that WebSockets caused every failure or that transient network
problems are eliminated. No global transport defaults were changed. The cache warning was nonfatal
on the first two successes and absent on the later two.

Scope remains narrow: supplied synthetic State, one model/sample per case, existing stateless
Learning prompt. No actual source ingestion/Search, native conversation, SQL publication,
advisory QA, ordinal calibration study, prose-baseline comparison or deployment was exercised.
The broader qualification TODO remains open. Current position, journey and the partial TODO were
updated, with a transport lesson appended; no architectural decision or runtime cleanup changed.
