# CLI/gateway startup repair and fresh unfamiliar-work qualification

Historical run03 result. [Later Ask repair and fresh campaign](ask-correction-repair-20261106.md).

Date: 2026-11-06. The human authorized this transport repair, a new source-bound G0 and a **fresh**
finite allowance under the original limits. The earlier failed campaign and its closed allowance
remain preserved under `run02`; this candidate and authorization use `run03`.

## Requirement, affected paths and replacement

The same installed CLI, plain/MCP runner, sandbox, gateway and pre-contact accounting used by real
Ask/authoring/Work must complete their permitted startup path in G0. Refusing company egress or
counting mocked requests alone cannot prove successful transport continuation.

The new regression first reproduced the exact failure through `ModelAllowance.runner` and
`ModelGateway`, with only the upstream HTTPS connection replaced by a strictly loopback server.
The installed CLI's opaque model-host startup tunnels set a fatal flag and blocked its separately
configured Responses route before a reservation. After the first correction, the full startup test
also caught an analytics connection to `ab.chatgpt.com` after successful response completion.
These are zero-call setup failures, not real-model failures.

The smallest repair is confined to evaluation scripts and their focused regression:

| Path | Change |
| --- | --- |
| `scripts/unfamiliar_work_transport.py` | Opaque tunnels remain refused before DNS/connection. A refusal for the exact selected model host is logged as `model_tunnel_denied`; it does not disable the separate metered Responses route. Every other destination still records the fatal `transport_denied` event. Analytics, feedback and telemetry exporters are disabled per CLI process. |
| `scripts/unfamiliar_work_preflight.py` | Replace the substitute HTTP capture handler with the actual production runner/gateway. Both plain and MCP-enabled installed CLI startup consume a simulated valid SSE response through a strictly loopback upstream and emit the declared structured output. Then the same gateway must refuse company CONNECT before reservation and enter its fatal stop state. |
| `scripts/qualify_unfamiliar_company_work.py` | G0 retains its actual startup receipts and additionally fingerprints the seed helper imported from `tests/capabilities/test_inquiry_loop.py`. |
| `tests/execution/test_unfamiliar_company_work_qualification.py` | Exercise selected-model tunnel denial followed by a successful metered request, source failure/restoration, unknown-usage stop and fatal company denial through the same gateway. Existing gate and cap assertions remain. |

No tunnel is opened, no new external host is allowed and no company adapter or credential is
installed. Model traffic can leave only through the gateway's fixed, reserved Responses request.
The exact-host comparison does not allow arbitrary subdomains or lookalike company domains.
The background analytics destination is disabled rather than allowlisted. The settings are CLI
arguments in the isolated model home; global configuration/authentication are preserved. The
[official Codex configuration reference](https://developers.openai.com/codex/config-reference)
documents the per-process analytics/exporter controls. Simulated stream messages follow the
[Responses streaming event contract](https://developers.openai.com/api/reference/resources/responses/streaming-events).

The original native authoring/compiler/publication/preparation repair is preserved. No production
runtime contract, schema, migration, feature flag, compatibility architecture, frontend change or
new background worker is introduced here. The old substitute capture is removed from the active
preflight, while its historical failed receipts remain evidence. No deferred cleanup is needed.

## Executed proof and live result

The corrected integrated startup smoke passes plain and MCP modes, producing two valid structured
outputs through two loopback capture reservations while keeping actual external contacts at zero.
Its negative company control sets the fatal stop before another reservation. The original failing
startup and intermediate analytics finding are retained separately.

- [Original reproduced failure](artifacts/unfamiliar-company-work-20261106/run03/startup-before.log).
- [Intermediate startup/analytics failure](artifacts/unfamiliar-company-work-20261106/run03/startup-after.log).
- [Successful plain/MCP capture](artifacts/unfamiliar-company-work-20261106/run03/startup-after-02.log).
- [Scoped guard regressions](artifacts/unfamiliar-company-work-20261106/run03/transport-guards.log).

The full source-bound G0 **passes**. The repaired transport also succeeds against the real provider:
two actual HTTP 200 responses, two CLI exit-zero results and known token usage. The end-to-end
company-work qualification **fails at Ask**, before authoring or Work. B/C are held by the agreed
stop rule; no script or operator repaired the live output or restarted the campaign.

| Requirement | Executed proof | Result / remaining gap |
| --- | --- | --- |
| Actual plain/MCP startup continues through the metered gateway | Installed CLI, unchanged production runner/gateway, simulated valid SSE response and final structured output;18 opaque selected-host tunnels denied | Pass with zero external G0 contacts and two explicitly labelled loopback capture reservations. |
| Denied company egress remains fatal | Same gateway refuses company CONNECT before DNS/reservation; native fatal flag and regression assertions | Pass. No company destination was attempted by the live campaign. |
| Native corrected lifecycle, output checks and restart | Full controlled A/B/C, qualified publication, access denial/restoration, fresh-process C/readback and child-binding retirement | Pass with authored semantic controls. No claim of real-model Work reliability. |
| Real provider transport and accounting | Two source/setup-bound, pre-reserved Ask requests complete HTTP200; actual usage retained; model-host startup refusals do not disable Responses | Pass for this actual two-contact path. No bypass, unknown usage or hidden upstream retry observed. |
| Real-model A interpretation/correction | First model passage is paraphrased; native parser requests correction. Second passage becomes verbatim but the model nulls outcome/kind and drops values | Fail: native interpretation coherence rejects the second output. No authoring, Work, business outputs, promotion or reuse occurs. |
| Real B/C and complex-work quality | Stopped after A's unresolved native failure | Not run. Real composition, expected tool-error correction, independent live files, activation and fresh reuse remain unqualified. |

New allowance totals: **2/80 actual upstream contacts**, all in Ask (2/6); selection/authoring0/14;
Work A/B/C0/20 each. One confirmed fixture-source upload, zero authoring events and zero Work rows.
The allowance closes after31.30 real seconds without a top-up or reopening. Known reported usage is
35,689 input tokens and1,247 output tokens (36,936 total; no dollar estimate).18 additional opaque
model-host startup attempts were refused locally before DNS/forwarding, separately from the two
upstream requests. Company destinations attempted:0. The earlier run02 allowance stays closed.

- [Passing G0 and source/configuration fingerprint](artifacts/unfamiliar-company-work-20261106/run03/g0-01/gate.json),
  [executed G0 output](artifacts/unfamiliar-company-work-20261106/run03/g0-01.log),
  [real startup capture receipts](artifacts/unfamiliar-company-work-20261106/run03/g0-01/cli-capture/).
- [Fresh user authorization](artifacts/unfamiliar-company-work-20261106/run03/authorization.json),
  [actual contact/usage ledger](artifacts/unfamiliar-company-work-20261106/run03/live-01/model-contacts.jsonl),
  [campaign verdict](artifacts/unfamiliar-company-work-20261106/run03/suite-result.json).
- [First real output](artifacts/unfamiliar-company-work-20261106/run03/live-01/stage-1342206251938916/response.json),
  [bounded correction output](artifacts/unfamiliar-company-work-20261106/run03/live-01/stage-1342223084786875/response.json),
  [native consumer replay](artifacts/unfamiliar-company-work-20261106/run03/live-01/message-consumer-replay.json),
  [failed native API receipt](artifacts/unfamiliar-company-work-20261106/run03/live-01/failure.json).

### Remaining native Ask gap

`providers/message_wire.py:parse` requires a verbatim work passage and constructs the coherent
`semantic_loop/types.py:MessageInterpretation`. A work proposal must retain outcome, passage and
kind together. The first captured response raises `work_passage_not_verbatim:work_passage`; the
second raises `A work proposal requires outcome, verbatim command and kind`. A zero-call replay
through that actual parser with the original message reproduces both failures.

The second model explicitly says it corrected only `work_passage` and did not regenerate frozen
siblings. Its actual repair prompt contains generic frozen-sibling guidance but no structured
`repair_scope`/`invalid_calls`/`frozen_siblings` fields. This observation does not establish which
prompt/projection/repair change will solve it. The next semantic repair gate must preserve a coherent
complete interpretation while correcting the original mistake and complete through normal native Ask,
without weakening verbatim command custody or inventing authoritative values. That repair and a
later paid qualification are outside this failed campaign. Safe rejection is containment, not
successful work or reliable live correction.

## Authority, allowance and preservation

The original ceilings apply to this new allowance: 80 actual upstream contact attempts in aggregate;
Ask 6; selection/authoring 14; Work A/B/C 20 each; 24 admitted tools per case; 90 real elapsed minutes.
Native compiler repairs remain capped at two. No lane borrowing, top-up, scripted live decisions,
provider fallback or automatic repeat campaign is authorized. Unknown usage, company-egress attempt,
source/setup drift, uncertain effects and exhausted limits retain their original stopping rules.

The selected model/configuration remains `gpt-6.1-sol`, medium reasoning, 120-second contact timeout,
with the installed CLI hash recorded in G0. The offline stream is an explicit control, not evidence
of live model availability, semantic quality or token cost. Model-provider traffic is the only
permitted external traffic; the business fixture remains local, supplied and synthetic.

The [new baseline](artifacts/unfamiliar-company-work-20261106/run03/baseline.json) preserves 101 current
dirty/script files and fingerprints all 414 files in the earlier campaign. No reset, staging,
commit, original-host restart, old allowance reopening or human-pause continuation is performed.
The [local read-only state](artifacts/unfamiliar-company-work-20261106/run03/local-state-before.json)
records the actual Unix-socket PostgreSQL host, existing databases and client groups before owned
work begins. All qualification databases are newly created empty synthetic databases, not company
copies. Both owned G0/live databases are retired by exact OID/zero-client checks after compact receipts
and outputs are preserved. No forced disconnect or cluster-file deletion occurs. The private model
home is removed, and original model authentication matches its pre-allowance digest. The failed
synthetic workspace is retained only as a compact failure-review artifact. The final [preservation/retirement receipt](artifacts/unfamiliar-company-work-20261106/run03/final-preservation-cleanup.json)
confirms both exact owned targets absent, unchanged previous campaign bytes, no extra provider contact
and refusal to reopen the closed fresh allowance in a new directory. Free space at that check is
27,473,305,600 bytes. A concurrently created test database belongs to other work and is left untouched.
The existing preview test and TODO also changed outside this repair; their current bytes are retained
and distinguished from the eight intended source/record changes. No other baseline file is changed
by this repair.


Owned retirement identities:

- `fyralis_unfamiliar_g0_0d75cc0cc65b`, OID628098016:
  [G0 resource receipt](artifacts/unfamiliar-company-work-20261106/run03/g0-01/resources.json).
- `fyralis_unfamiliar_live_ebd6e1c62850`, OID628390256:
  [live resource receipt](artifacts/unfamiliar-company-work-20261106/run03/live-01/resources.json).

No owned database remains for another consumer. Retained files serve current review: the dirty-source
backup, original failed startup, successful zero-call controls, real model request/response/usage
receipts, native parser replay, controlled G0 output files and compact failed synthetic workspace.

Scoped Ruff and whitespace checks pass. G0 runs eleven guard/API/oracle regressions, two focused
native lifecycle regressions and the full controlled lifecycle; no unrelated frontend, browser or
application suite is run. Records updated: current, dated journey, the material transport decision,
the reusable learning and this report; the earlier report gains a historical cross-link. TODO is
not edited by this repair because no discretionary deferral was agreed. The campaign stops at the
observed Ask failure under the existing rule, rather than changing its authority or tuning until pass.
