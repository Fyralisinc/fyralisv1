# Offline partner-hosted SAP B1 onboarding gate

This check evaluates declarations before existing native source onboarding and installation/resource
registration. It creates no source lifecycle state, grant, connection, credential resolver, provider
contact or qualification receipt. `source_onboarding_admin.py` and `source_onboarding_runtime.py`
retain lifecycle ownership; SAP runtime, bounds and resource authority are unchanged. This is not
SAP Sources UI integration. No real partner has been selected. G1–G8 and applicable conditional
packages remain blocked until their own inputs, authorization and executed evidence exist.

Run from the checkout with the repository interpreter and import path:

```sh
PYTHONPATH=src:. .venv/bin/python scripts/check_sap_b1_partner_onboarding.py /private/profile.json
```

The single input must be a regular UTF-8 JSON file of at most65,536bytes. Symlinks, directories,
FIFOs, duplicate keys, malformed/deeply nested JSON and nonfinite numbers are rejected. The checker
reads at most65,537bytes, never echoes the supplied path or values, and prints one fixed-text JSON
report. Exit0means only `ready_for_authorized_sandbox_qualification`; exit2means declaration
correction or a partner/compatibility task remains. There is no stdin, network, database or write
operation. Keep the file private and outside Git. Do not include passwords, tokens, cookies, raw
records or secret fields: the schema rejects all unknown fields, including nested ones. References
point to separately controlled evidence; they are not credential contents. Never paste real private
profiles or validation exceptions into public reports.

## Closed V1 input schema

Print the exact machine-readable schema locally (this prints schema definitions only):

```sh
PYTHONPATH=src:. .venv/bin/python -c 'import json; from fyralis.app.sap_b1_partner_onboarding import SapB1PartnerProfileV1; print(json.dumps(SapB1PartnerProfileV1.model_json_schema(), indent=2))'
```

Every field below is required; missing/null/unknown values never mean unlimited or approved.
Use actual JSON booleans and numbers, not strings or booleans standing in for counts. Strings must
be nonblank and control-character free (ordinary references have maximum512characters). The module
`src/fyralis/app/sap_b1_partner_onboarding.py` owns the exact strict `Contract` types. The offline profile/report
remain internal to the app. The connector facade exports the exact existing `SapB1ConfigV1` and
`SAP_B1_RESOURCE_KEYS` (an identity alias of native `RESOURCE_KEYS`) so app validation reuses the
native contract through the approved component boundary. The public contract snapshot adds only
that existing configuration model. No model semantics or onboarding/runtime wiring change.

| Object | Required declarations |
| --- | --- |
| Root | `schema_version`: `sap-b1-partner-profile-v1`; `private_ticket_ref`; `identity`; `access`; nonempty `approved_resources`; `discovered_resources` (explicit empty list permitted); `additional_data_or_change_required` boolean; `targets`; `operations` |
| `identity` | Opaque `source_instance_id`; exact `company_db` (maximum256characters); `environment`: `sandbox` or `production`; separately confirmed `confirmed_source_instance_id`, `confirmed_company_db`, `confirmed_environment`; `independent_confirmation_ref`; `known_record_evidence_ref` |
| `access` | `service_root`: native approved HTTPS root ending `/b1s/v1` or `/b1s/v2` (maximum2048characters); `b1_version_patch`; `database_engine`: `hana` or `sql`; matching `api_version`: `v1` or `v2`; `authentication`: `standard`, `alternate` or `interactive_only`; `route`: `direct`, `private`, `gateway`, `outbound_only` or `unavailable`; boolean `api_permission`, `network_permission`, `integration_account_permitted`, `sandbox_approved`; `ca_trust_ref`, `account_restrictions_ref`, `network_approval_ref` |
| Each `approved_resources` entry | Exact case-sensitive `resource` identifier; nonnegative integer `expected_records`; `visibility_ref`; `independent_control_ref`; `approval_ref` (maximum128entries, distinct names) |
| `targets` positive integers | `largest_record_bytes`, `page_bytes`, `records_per_page`, `concurrency`, `physical_calls`, `session_limit`, `memory_bytes`, `spool_bytes`, `storage_bytes` |
| `targets` finite positive numbers | `calls_per_minute`, `contact_timeout_seconds`, `session_lifetime_seconds`, `initial_import_seconds`, `refresh_seconds`, `maximum_source_age_seconds`, `recovery_time_seconds` |
| `targets` finite nonnegative number | `recovery_point_seconds` (explicit0allowed) |
| `operations` | Valid IANA `reporting_timezone`; `reporting_cutoffs_ref`; `maintenance_windows_ref` (reference an explicit no-maintenance agreement if applicable); finite positive `retention_days`; `retention_policy_ref`; `partner_contact_ref`, `administrator_ref`, `data_owner_ref`, `finance_owner_ref`, `incident_owner_ref` |

The largest record must fit the declared page and concurrency must fit the session limit. Standard
CompanyDB/password Login/GET/Logout requires at least3physical calls. These declaration consistency
checks do not increase existing runtime limits. Numeric targets are proposed qualification targets,
not proof they are achievable. HANA/SQL and v1/v2 labels do not certify an engine, patch or partner.

Confirmation and known-record references assert externally obtained independent evidence only.
The checker never reads a SAP record, authenticates an attestor or verifies the referenced document.
Different sources can share a CompanyDB; opaque source identity must remain separately confirmed.
Production declarations cannot become eligible for a sandbox check by merely setting approval true.
An expected count of0requires the same affirmative independent control/visibility references as
positive counts; missing counts or evidence cannot represent an empty business collection.

Discovery is informational. Discovering `Invoices` never approves it, expands native installation
grants or adds it to the approved list. Native resource names are `Items`, `BusinessPartners`,
`Orders`, `Invoices`. Other explicitly approved identifiers require G11; additional data or change
mechanisms declared by `additional_data_or_change_required` also require G11.

## Report interpretation and correction

Reports use `schema_version=sap-b1-partner-report-v1`, `scope=offline_declarations_only` and
`activation_authorized=false`. They contain only fixed issue codes/actions and conditional package
names; no CompanyDB, source IDs, endpoints, tickets or resource values are returned.

Status precedence is `incomplete`, then `partner_blocked`, then `compatibility_required`, then
`ready_for_authorized_sandbox_qualification`. All observed blocker codes and required packages
remain in the report even when a higher-priority status applies.

| Code | Correction / interpretation |
| --- | --- |
| `missing_declarations` | Supply every required field/reference from the schema above; rerun the same private declaration. |
| `invalid_profile` | Correct types, native root/API consistency, nonblank references, distinct/nonempty resource approvals and numeric consistency; remove unknown fields and secrets. |
| `invalid_json` | Correct UTF-8/JSON, duplicates, size or nonfinite numbers. |
| `input_unavailable` | Supply a readable regular file without a symlink. |
| `identity_mismatch` | Obtain independent source/company/environment confirmation, explicitly correct the mismatched declaration, and rerun. |
| `sandbox_required` | Obtain approval for the exact sandbox and its independent identity evidence. |
| `api_permission_required`, `network_permission_required`, `account_permission_required` | Partner administrator enables/approves the agreed permission, route or integration account; explicitly correct and rerun. The checker does not retry. |
| `machine_auth_required`, `route_unavailable` | Agree machine access/API route with the partner or retain the existing reviewed export workflow. No employee browser cookies or interactive MFA workaround. |
| `G9_required` | Alternate/interactive authentication or gateway needs separately qualified G9. |
| `G10_required` | Outbound-only route needs separately qualified SAP edge G10. |
| `G11_required` | Required additional resource/change mechanism needs separately qualified G11. |

Corrected declarations can reach eligibility only for a separately authorized sandbox qualification.
No report marks an installation active, connected or qualified. A private reachable route with
standard authentication is still an untested declaration. A compatibility requirement remains a
blocker; this gate implements no alternate authentication, edge, extensions, retries or live calls.

## Proof and preserved boundaries

`tests/app/test_sap_b1_partner_onboarding.py` exercises ON-01..04 offline declaration rejection and
explicit correction: standard/variant classification; valid-but-wrong company; production/sandbox;
exact approval versus discovery; affirmative zero; missing permission/network partner tasks;
strict malformed input and private-value redaction. Separate independent QA owns its own tests.
Local results do not establish remote visibility, permission propagation, native data delivery,
Finance correctness, scale, recovery or sustained operation. Later packages require their named
native gates and actual partner inputs. CI remains skipped, existing paused work and the failed
ERP3.507275s/2s performance gate remain untouched. No database schemas, migrations, dependencies, grant
writers, native cursors/custody, export workflow, Think or release configuration change here.
