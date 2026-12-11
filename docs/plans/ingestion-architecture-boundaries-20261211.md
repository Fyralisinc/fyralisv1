# Repair ingestion architecture boundaries for PR 30

The owner authorizes repair of the 78 unbaselined violations, including the SAP dependency
cycle, while preserving behavior and tests. Base is PR 30 head c9131f39 and canonical 1ce464ad.
The baseline checker fails with 78 findings; seven older reviewed violations are separate debt.
Do not expand dependency rules, native bridge exceptions or the debt baseline.

## Requirement, affected paths and lifecycle

Ingestion must not depend on connector configuration/decoding. Cross-component consumers must
use deliberate public contracts. Keep source semantics, authority and durable recovery intact.

- Add `connectors/sap_b1/evidence.py` as the sole owner of versioned decoder registrations,
  config-bound authority subclasses, format checks and the SAP snapshot adapter. Move existing
  bodies unchanged. No alternate canonical writer, registry framework or new source profile.
- Keep `ingestion/sap_b1.py` for normalized authority/identity contracts and a typed adapter port.
  Move the existing resource Literal here without changing its values. The connector's existing
  type export retains the identical alias. Keep base-authority validators and policy identities.
- Modify `ingestion/coordinator.py` to require a composed SAP adapter for SAP handoffs. Keep all
  other source dispatch, command rederivation, canonical append, transaction/fault boundaries,
  grounding policy selection and durable receipt/replay logic. Uncomposed SAP fails closed.
- Modify app SAP capability composition to inject the exact connector adapter, preserving fresh
  authority reads, locked admission and existing producer tuples. Update authority, normalizer,
  grounding, attachments, cutover/projection, sync, runtime/source composition and onboarding reads.
- Export only currently consumed connector/ingestion/Product contracts. Update affected synthetic
  ERP normalization/authority/capability and WhatsApp rendering/media/outcome imports. Preserve
  existing approved native bridge imports and gateway public prefixes. No new exception.
- Update all active Python consumers, tests and demo imports of moved SAP decoder symbols. Retain
  all test inputs, assertions, parameters and setup except explicit import-owner changes.
- Preserve configuration, all schemas/migrations and wire formats, all prior receipts/reports,
  original source worktree and111 consolidation obligations. No deployment, resource change, data
  copy, provider/model calls or paid calls. Think and route release stay disabled; worker 2 CPU/2 GiB.
- Retire ingestion-owned SAP decoders/config subclasses immediately; no compatibility shim or dual
  implementation. Historic report/package pins remain historic. Current docs point to the new
  owner. No newly postponed compatibility cleanup.

## Proof

Inventory full affected import paths and moved definitions against c9131f39. Compare complete
function/class bodies (ignoring import-owner edits only), schemas, original test assertions/setup
and migration/config bytes. Run `make consolidation-check` before affected scoped proof; review
any changed fingerprint against original inputs rather than regenerating witnesses blindly.
Check architecture, contracts, scoped lint/types, independent cold imports, SAP Service Layer,
alternate V1, native V2 families and V3 normalization/admission/replay/authority/grounding,
attachments, native correction/cutover/recovery and actual runtime gateway wiring. Exercise the
changed synthetic ERP and WhatsApp consumers using existing focused checks. Use only owned empty
native test databases and retire them through existing exact-OID/client-safe fixture cleanup.
Provider-free/native synthetic proof does not qualify actual SAP/engine/SDK, live models, production
or scale/latency. All readiness/pilot pauses remain in force.
