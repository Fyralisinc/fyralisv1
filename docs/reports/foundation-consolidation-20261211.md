# Integrate ingestion foundation with canonical SAP — December 11

## Requirement, inputs and lifecycle

The owner requests a conflict-free PR into canonical `codex/fyralisv1-consolidated`, preserving
independent work. Frozen inputs: canonical `1ce464adb664461fc3ecffe5ecf3565fa72afa0e`, foundation
`cda4a0db`, common base `3ae54d25`. Use isolated branch
`fix/ingestion-foundation-integration-20261211`; the original foundation checkout stays untouched.
The older SAP carry-forward report describes its dated source pin, not today's canonical SAP state.

Canonical now contains ERP/SAP versioned native reads/expansion, leased State refresh, gateway,
readable WhatsApp workflows, signed inquiries/linked orders, and brief-led UI. Foundation adds
shared operator/session and HTTP admission, AWS observation/authority/grounding, code-index memory
bounds, S3 response cleanup, RLS-safe recovery, Kafka restore admission and native recovery tests.
The current requirement would be violated by replacing either side with a whole-file snapshot,
reusing stale fixture pins, deleting independent assertions, or treating a clean textual merge
as proof of native migration compatibility.

Added: the foundation implementation/tests/reports; two forward-only convergence migrations,
its native regression and preservation inventory. Modified: the overlapping registrations,
migration metadata/current artifact counts, preserved witness mappings, two merged import blocks,
the exact SAP visibility-function policy inventory and staff-audience role binding,
and dated project records. Removed/retired: no runtime feature, prior SQL, independent assertion,
source history or canonical frontend deletion. Superseded: obsolete hardcoded current migration
counts and old Make/manifest fixture pins after explicit review. No temporary flag, dual reader,
new service, runtime configuration, credential, source state, company-data copy or deployment.
The convergence migration is permanent migration history, not an indefinitely active fallback.

## Incoming-behavior dispositions

The [preservation audit receipt](artifacts/foundation-consolidation-20261211/preservation.json)
inventories all 19 overlapping paths, original SQL bytes, named test bodies/decorators, and reviewed
fixture changes. The audit checks all 2,591 canonical-only and103 foundation-only path dispositions, including
canonical deletions. Reviewed exceptions are additive records, exact access-policy inventory,
public AWS imports, and the explicitly mapped test setup/extensions described below. No other
canonical-only or foundation-only input is changed.

| Boundary / producers and consumers | Retained implementation and proof obligation |
| --- | --- |
| Operator issuance, session decoding, mounted actions and deployment admission | Foundation password verifier, login/session/CSRF/expiry/restart logic, runtime/CLI and Helm Secret contract, all original correction assertions |
| Native HTTP request acquisition | Foundation bounded server/header admission plus all six listener integrations; no claim that unrelated new canonical endpoints adopt this helper |
| Canonical authority and grounding | Both SAP and AWS registrations in `coordinator.py` and `grounding.py`; canonical ERP/SAP branches plus AWS authority snapshot in `authorization.py`; both environment capability branches |
| AWS acquisition retry | Foundation prepared-attempt eligibility reuse alongside canonical acquisition types/imports; no scheduler/allowance relaxation |
| S3 custody/read rejection | Canonical S3 bound-client behavior and foundation raw/code response-close scopes coexist; read/digest/length checks retained |
| SQL principal issuance, authorized backup and restore | Canonical expanded access-policy inventory plus foundation backup SELECT RLS binding/admission, exported snapshot/locks, complete schema selection and exact restore pins |
| Kafka archive staging/publication/offset recovery | Foundation full-batch validation before target mutation, with prior exact SDK/offset replay and conflict fences |
| Evidence/control receipt recovery | Canonical media-control parameters plus foundation Slack-control parameters and explicit receipt-namespace authority/correction/replay regression; test body preserved |
| Artifact publication metadata | All canonical migration paths retain order; foundation AWS SQL retained unchanged; new convergence precedes that old patch. Exact inventory/hash/wheel assertions retained with combined current count |
| Model-facing and workflow behavior | All111 canonical preservation obligations, full bodies/setup/inputs retained; source authentication witness adds managed-password coverage. Newer canonical model/ERP fixture pins remain; older foundation fixture hashes do not overwrite them |
| UI, gateway, SAP helpers and other canonical-only work | Exact input bytes/deletions retained; no frontend edits or tests inferred from this backend integration |
| Historical receipts and qualification | Both record histories combined; old failed approaches and the December7 readiness hold remain. No source reconnection, real provider/model call, pilot continuation or runtime promotion |

The Make changes retain existing canonical recipes and add the foundation listener/memory gates
and the new convergence regression to `test-pilot-source-onboarding`. Witness review is limited to
these Make inputs, the additive migration manifest, managed-password test, and the explicitly isolated historical SAP migration test. The AWS forward-migration witness
uses the convergence first; the trial correction fixture supplies explicit reviewed classifications
instead of treating discovery as permission. All original assertions remain; this does not add an
access-classification editor to the legacy trial UI. The backup witness adds private staff rows,
ordinary audience/tenant denials, backup write denial and PUBLIC-binding correction. Source CLI/TLS assertions retain the original argument vector through a named variable;
Notion's empty successful response remains, with additional partial-body feedback. Obsolete276-row
artifact counts are replaced by complete inventory/hash equality. Canonical's newer function
argument names and definer body pins supersede the unchanged base/foundation policy test inputs.
Other canonical assertion/body pins are not refreshed.

## Native conflict found and corrected

The first `make test-consolidation-behaviors` passed static preservation then failed native empty-DB
migration: unchanged `057_aws_current_authority.sql` requires a unique primary-head lookup, while
canonical ERP/SAP early branches add their own lookups. Preserve this failing receipt; textual
merge success was insufficient.

Add `067_aws_sap_current_authority_convergence.sql` before that incoming AWS patch, after all
existing canonical connector migrations. It verifies the INVOKER contract and both retained early
branch boundaries, then installs the exact AWS resource/account/region/type guard only in the
original native tail. Both entire SAP/ERP early branches, owner and grants remain. The unchanged
historical AWS migration recognizes its installed marker; repeated convergence is idempotent.
The combined manifest has324 migrations. No existing SQL is edited, renamed or reordered.

The new native regression reconstructs the retained pre-AWS function in its own empty test DB,
reproduces the exact old failure, applies explicit correction plus the old AWS patch, and proves
exact restored function, byte-identical SAP/ERP prefixes, owner/grants/INVOKER and idempotent replay.
Existing SAP guard assertions stay intact: its original forward-patch test isolates its original
SAP bundle from the independent later AWS convergence. Actual current SAP and AWS authority/read/
claim tests separately cover the combined runtime, not just SQL containment.

## Additional native recovery interactions

Nonowner tests exposed three SAP reconciliation visibility functions absent from canonical's
exact function inventory. Add only their exact INVOKER signatures and update the pinned policy
hash/contract. Existing objects, principals and privilege maps remain equal; unknown functions still
reject. A native read-only backup then correctly rejects the PUBLIC restrictive staff-question
policy, which would filter protected rows despite backup SELECT. Bind that exact known predicate
and WITH CHECK to every approved non-backup principal (including the forced-RLS owner). The
backup role remains NOBYPASSRLS/NOINHERIT, SELECT-only; ordinary tenant/channel/principal/audience
filters remain. Unknown restrictive policies and tampered known predicates still fail closed.
This explicit role binding is administrator tooling for the closed managed-principal inventory;
it is not applied to a live database or a broad PUBLIC policy deletion.

Exact restore next exposed PostgreSQL deparsing two original row-comparison policies as nested
AND expressions; dump/restore re-parses equivalent flattened AND expressions. Only those two
catalog rows differ in retained diagnostics. New `tool_execution/034_follow_up_policy_roundtrip.sql`
re-parses their existing expressions through PostgreSQL before backup, without changing roles,
commands, permissiveness or predicate terms. The native regression recreates the exact original
CREATE POLICY statements, proves the old digest difference, then exact corrected catalog/digest
and idempotence. No schema-digest assertion or normalization algorithm is weakened.

The current hash lock also omitted six already-canonical SQL files. Add their actual hashes only;
every previously listed SQL checksum matches and remains unchanged. Source count is324 and the
lock now covers all325 entries including the manifest. Fix two incoming AWS private-component
imports through already-existing public exports; assert the underlying callable identity. No
architecture baseline is expanded.

## Verification and limits

- `make consolidation-check`: active-path classification and all111 preservation obligations.
- `make test-consolidation-behaviors`:253 passed, zero skips,875.32s. Executed after authority
  convergence; later fixes are covered by the scoped final authority, policy and recovery gates.
- Final authority cohort:19 passed with one missing-opt-in case skipped; that exact nonowner AWS
  case then passes separately with the opt-in supplied. Includes original SAP authority consumers,
  native AWS correction, the combined guard and parser-roundtrip regression.
- Final recovery cohort:6 passed, zero skips,172.177s: complete two-tenant/private-question backup,
  exact restore, correction/unknown-policy controls, old-prefix upgrades and nonowner roles.
- Packaging/release/access-policy contracts:71 passed, zero skips,42.949s; includes reproducible
  wheel/exact migration bytes and installed inspection outside the checkout. No release publication.
- Helm rendered-environment/operator Secret boundary:26 passed, zero skips. Shared HTTP/operator/
  custody/Kafka/memory checks pass in scoped batches; retain initial fixture failures. Four actual native listener/cold-restart cases pass separately after missing SQL opt-ins are supplied. The S3
  external-stack opt-in remains skipped; earlier unchanged native transport receipts remain evidence.
- Native code-index allocation/ownership regressions:3 passed, zero skips. No live model or
  complete-operation latency qualification.
- Public contracts pass; scoped Ruff/format and mypy for all24 changed runtime modules pass.
- Full architecture check fails on the **same78 inherited path/message violations** as exact
  canonical1ce464ad; zero new violations after fixing the two incoming AWS imports. This is a
  known baseline CI blocker, not a green architecture claim. No frontend changes/tests or baseline
  widening. PR remains draft for the inherited check issue; do not merge automatically.
- One failed owned nonowner fixture was retained after a closing-client assertion. Compact
  policy/function/OID/failure custody precedes exact-OID/zero-client retirement and all11 role
  removals. A separate final native audience-tamper/correction case passes without silently repairing
  an altered predicate. Final database/role catalog equals the pre-test baseline. All other owned test DBs
  retire through their native fixtures; generated provider-free artifacts are retained privately.

Private evidence includes original failures (legacy guard; missing function inventory/policy pin;
restrictive staff policy; parser-normalization drift; stale hash lock), exact reviewed fixes and
scoped retests. None is replaced by a test-count-only qualification claim. Private diagnostic output, failed checks,
source inventory, catalog baselines and native logs are retained under
`/home/sarthak/fyralis-live-qualification/foundation-consolidation-20261211`.

This is integration and bounded provider-free/native SQL validation, not production qualification.
No paid/model call, real source grant, resource-policy change, live indexing/restart, frontend
qualification, release image, signing or production deployment is authorized or claimed. Think and
route release remain disabled policy; existing worker limits are untouched. Full company-scale
latency, live GitHub completion and original readiness recovery/capacity gates remain held/open.
