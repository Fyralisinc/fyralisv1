# Six-workflow synthetic company pilot — 2026-12-09

Base: `codex/fyralisv1-consolidated` at `52e30f9c4355c658e31f6ecfef1e31940d894be0`.
Branch: `test/sap-six-workflow-live-pilot-20261209`.

Overall acceptance: **PARTIAL**. Physical WhatsApp returned an actual provider
`401 logged_out`; zero CEO test messages were sent. The saved account identity
matched before connection, but that does not establish a usable provider session.
Native revocation/fencing cleared the unusable auth. Fresh phone-side linking is
an external prerequisite; no pairing/review/recovery bypass was attempted.
The live-model trial is also **BLOCKED**: the existing qualified transport hard-codes
macOS `/usr/bin/sandbox-exec`, absent on this Linux host. Both live preparations
consumed zero provider calls, with no in-flight or unknown usage. No model-quality
pass or physical send is claimed. Preserve the confinement requirement.

## Scenario and implementation

`tests/support/sap_six_workflow_scenario.py` derives the company from the retained
independently labelled six-case corpus. There are 26 SAP-shaped records: two Items,
six BusinessPartners, one Order and seventeen Invoices, with NPR 596,000 initially
recorded outstanding. Export links associate invoice, customer and order keys with
the matching reviewed workflow rows. Twelve CSV inputs and their content hashes
are emitted with the business expectations. All company data is invented.

The native SAP test uses the existing SourcePort, acquisition, raw custody,
normalization, canonical Evidence and grounding owners. Seventeen invoices require
three pages; the complete four-resource snapshot takes six pages without changing
the eight-record/one-page/three-contact per-dispatch bounds.

Bank allocations, signed acceptances/receipts, credit/availability, meter/output
and movement/count records are explicitly supplementary feeds. The presets consume
reviewed CSV artifacts. This is separate native SAP ingestion plus reviewed-export
workflow verification, **not an automatic canonical-SAP-to-preset projection** or
ERP write-back qualification. That production bridge is not implemented here.

`tests/support/loopback_staff_routes.py` sends signed browser API requests through
an actual loopback HTTP server. The application, Origin/session/CSRF/context,
permissions, native review, Work and artifact owners remain unchanged. This is
HTTP API verification, not frontend rendering/browser-click qualification.

The new self-chat witnesses use synthetic authenticated provenance and explicitly
recorded fixture sends, then actual HTTP web staff inboxes. No real phone number,
provider receipt or external staff delivery is fabricated. Every routine reaches
native Work completion and source-verified reporting, with duplicate confirmation
replay. The retained web witnesses additionally cover source revisions, pending
business outcomes and cold recovery. Work completion does not imply an unpaid bill,
unsupplied order or unresolved investigation has been commercially settled.

## Execution evidence

The original six preset witnesses plus ordinary-language routing passed: 7 tests,
393.66 seconds. Candidate runtime origin and full-standard profile were checked.
`make consolidation-check`, scoped Ruff/format and compile checks passed.

The expanded native matrix passed all 14 checks without skips in 690.135 seconds.
The bounded live phase stopped before provider dispatch; its original failed
receipts are preserved. Live mode is
restricted to six read-only `gpt-6.1-sol`/medium intent contacts in a fresh allowance.
The preset calculations and reviewed execution remain deterministic native work.
Live interpretation, native functionality, physical transport and SAP partner
qualification are separate claims.

## Retained failures and correction

Keep failed and interrupted receipts. Initial fixture construction exposed missing
`httpx` (use the standard HTTP client), unsorted ItemCode records and a larger invoice
batch. An attempted oversized fixture page was rejected downstream; it was removed
in favor of actual bounded pagination, retaining native limits. The new channel
witness initially used fresh connections for every permission read; reuse the retained
journey's native pool, including its tenant reset. A final Work-read assertion was
corrected to read the actual nested response. The single-case roster helper rejected
an unrelated hard-coded display name; installing the complete six-workflow roster
and all twelve company inputs resolves the fixture without changing the staff guard.
The first standalone live launch also lacked pytest's plugin import roots and stopped
before inference (zero physical/in-flight/unknown calls). Retire that unused allowance
and correct the launch environment, keeping the aggregate live ceiling at six.
The corrected launch reached the existing qualified transport, which failed on the
missing macOS sandbox binary. Basic Linux `bwrap` namespace availability was checked,
but is not a qualified replacement for the existing metered transport. Do not remove
its egress confinement or reuse an unconstrained runner to turn this into a pass.
Original fixtures, substantive witnesses and production permission/review code remain
unchanged. No historical migration or paused model allowance was modified.

## Lifecycle and remaining boundaries

Add the generator, opt-in loopback adapter, fourteen scenario/channel witnesses,
bounded native/live runner, plan and runbook. No production runtime, schema, grant,
parallel store/executor, source type or scheduler is added or superseded. Preserve
synthetic inputs, compact failure/model/tool receipts, source pins and old evidence.
Retire owned build links, server processes and isolated database copies only after
exact catalog/OID/client checks. Preserve the original unrelated dirty lockfile.

No push, PR, merge, CI, actual SAP partner/server/SDK, external staff WhatsApp or
production write qualification is included. Physical WhatsApp remains blocked,
not silently replaced by its passing recorded-transport witnesses.

## Final verification matrix

| Routine | Real HTTP CEO review, execution and revised evidence | Recorded native self-chat + real HTTP web staff |
| --- | --- | --- |
| Collections | PASS: 235,000→195,000→210,000; promises remain distinct from postings | PASS |
| Orders | PASS: 47→36→27 accepted-bag gap | PASS |
| Lost sales | PASS: 84 baseline, 63 recovery floor, 64 later tonnes, 1,712 contribution | PASS |
| Dispatch | PASS: 8→5→0 signed-acceptance gap | PASS |
| Electricity | PASS: 20→22 kWh/t; 17,040 increase; 6,160 tariff component | PASS |
| Daily stock | PASS: 14→4→0 tonnes gap | PASS |

All six live-model rows remain UNRUN (zero contacts), and all six physical WhatsApp
rows remain BLOCKED (zero sends). The native web actor is an operated synthetic CEO;
staff are synthetic web/fixture actors, not actual employees contacted externally.

Other checks: scenario independent controls and bounded paginated native SAP capture
PASS; six focused proof-guard component probes PASS (mocked proof identities, not live
qualification); candidate core/full-profile origin PASS; edge TypeScript build PASS;
scoped Ruff/format/compile and consolidation static preservation checks PASS. The first
seven retained tests and the new fourteen were executed separately; the reused native
witness bodies are not fourteen newly implemented workflow engines.

Private task custody: `.sap-six-workflow-pilot-20261209` beside the checkout. Retain
`scenario/`, native JUnit/source pins, failed attempts, model accounting and sanitized
physical failure evidence. No real phone or credentials belong in this report or Git.

Cleanup PASS: exact three-database/sixteen-role baseline restored, zero other clients,
owned cluster smart-stopped, temporary edge dependency link/build removed and the
revoked-generation settings copy retired. Failed ledgers and compact receipts remain.
The original dirty lockfile retains SHA256
`4fbe36150875818d0435ed511571422d6a740eb83fee0266166e88b4ca776603`.
The final native proof still matches current source, JUnit and provider pins after cleanup.

Git handoff: conventional local commit on the branch above, base unchanged, clean after
commit; not pushed and no PR opened. Commit identity is supplied with the final response.
Records updated: journey, TODO resumption/blockers and reusable learnings. Decisions need
no new entry because production architecture/authority behavior is unchanged. Owner-side
prerequisite for physical verification is phone linking; Linux metered-transport engineering
and the automatic SAP/export bridge remain unresolved. No confirmation is requested here.
