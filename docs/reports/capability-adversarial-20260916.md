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
