# AWS native selected tagged-resource core — 2026-11-06

Base: `b1640ab9`; source-owned Lane B change. Provider-free qualification only.

## Requirement and affected paths

The violated requirement was native-provider-first source acquisition. AWS previously acquired
tenant data only through MCP fixed scripts (`run_script` / `get_tasks`), despite source-owned
collectors and custody. The replacement is an official Boto3/STS native core for **one selected
commercial AWS account, up to eight selected regions, and explicitly selected tagged-resource
families**: EC2 instances, RDS databases and Lambda functions. This is tag metadata discovery,
not full EC2/RDS/Lambda configuration, all AWS resources, all enabled regions or AWS history.

Before replacement the producers/consumers were the AWS collectors/plans/results/ingestion/types,
the source-local generic Evidence candidate, public AWS exports and two source-local MCP suites.
The external symbol consumer is `tests/connectors/test_native_and_mcp_source_integration.py`, which
still imports `AWS_READ_TOOLS`. Shared MCP runtime classifies AWS by source type; public API
snapshots also retain that classification. Those shared seams belong to the integration owner and
are deliberately untouched. The existing raw AWS topic is preserved. There was no discovered AWS
app worker, onboarding command or activated canonical writer to migrate.

## Native authority and acquisition

`AwsInstallationV1` starts disabled and seals tenant/source/installation/generation, selected account,
exact role ARN, opaque secret reference, regions, resource types and required compartments. The
deployment resolver supplies temporary bootstrap credentials and the external ID in memory only.
The native construction contract uses `AwsReadOnlyClientV1.assume_role` with an explicitly injected
`AwsSdkPort`: fixed STS AssumeRole (900 seconds,
external ID, inline session policy allowing only `tag:GetResources` in selected regions), followed
by exact GetCallerIdentity account and assumed-role ARN verification. No default credential chain,
caller-selected endpoint, arbitrary operation, script, secret read or write operation is exposed.
The source owns all operation names/arguments, retry/time bounds and exact pre-parse custody. The
SDK port delegates client/session/configuration construction and names SDK transport exceptions;
it contains no source policy. The injected SDK session constructor exists for transport
qualification, not deployment composition. No direct or dynamic SDK import exists in this source.

The account owner must grant only the named deployment principal `sts:AssumeRole` on the selected
role, require the installation's unique `sts:ExternalId` in the role trust policy, and give that
role `tag:GetResources` with `Resource: "*"` and an `aws:RequestedRegion` bound. GetResources does
not support resource-level IAM restriction; selected families are additionally enforced by request
filters and returned ARN checks. No IAM policy/trust is created or edited by this change.

Only GetResources is called for data acquisition. It uses ResourcesPerPage and PaginationToken;
response records are independently checked against selected account, region and resource type.
The SDK gets one physical attempt and bounded connect/read timeouts. Explicit retry uses the same
checkpoint; expired tokens require a fresh run ID, not token mutation under the existing capture ID.
Exact duplicates are suppressed, conflicting duplicates and pagination cycles park the run.
The total page budget bounds aggregate work, and per-page byte/item bounds remain enforced.

## Exact custody, restart and normalization

The pinned SDK's `before-parse.*.GetResources` event supplies the original HTTP response body bytes.
The hook calls shared V3 object custody and confirmed broker handoff **before the SDK parser runs**.
No parsed dict is serialized and called an exact response. STS credential responses are deliberately
excluded from custody. Malformed/provider-error bodies remain raw and cannot advance checkpoints.
No successful checkpoint is possible without a capture callback and validated custody receipt.

A checkpoint CAS follows deterministic replay and a second current-authority check. Recovery first
reads the immutable capture object, repeats the confirmed handoff idempotently and replays without
another network request. Object-read faults other than explicit missing-object signals propagate;
they are not treated as absence. Capture identity binds authority digest, run ID and page index;
raw commands also bind tenant/source/installation/generation and capture time.

`AwsRawNormalizerV1` binds the exact trusted run/command/object digest to shared control/DLQ delivery.
Its output is `AwsControlV1` on `fyralis.v1.control.aws`, never a NormalizedEnvelope or canonical
Evidence candidate. Required compartments and source authority survive this boundary. Unsupported
schemas, denied reads and expired pagination park as failures/DLQ instead of empty inventories.
Canonical mapping and access semantics must be reviewed separately before registration.

## Canary, activation and reconciliation contract

An operator explicitly requests a canary against the current disabled generation. It can capture
only the first regional page within the configured page/byte/item bounds. The operator reviews the
custody/control receipt and calls `activate_after_canary` explicitly. This returns an enabled next
generation for authoritative configuration persistence; it starts no worker or schedule. A newly
verified STS client and a fresh checkpoint are required. Scope/credential/role changes invalidate
the old digest and canary; no native/MCP fallback or automatic activation is retained.

Repeated full selected-region scans under distinct run IDs provide bounded reconciliation.
GetResources returns tagged or previously tagged resources and omits untagged resources; its
pagination is not an authoritative point-in-time inventory. No absence, denied read, empty page or
completion token proves deletion or revocation. The control schema fixes inventory completeness,
deletion authority and history completeness to false. CloudTrail, EventBridge, Config and
CloudWatch ingestion are not implemented or claimed. No near-live cadence or complete lifecycle
claim follows from this polling core. Expired STS sessions require a new verified client; no
automatic scope widening or provider retry policy change occurs.

## Lifecycle and executed proof

Added: native authority/STS client, exact transport capture, checkpoint/replay, typed controls,
trusted normalizer, explicit activation function and focused tests. Modified: source AWS exports.
Removed after native gates passed: six MCP-only implementation modules, their exports and two
MCP-only source suites, including the unqualified generic MCP Evidence candidate. Preserved:
historical MCP fixtures, plans, receipts, migrations, shared custody and the raw topic. No schema,
migration, dependency/lock, deployment, scheduler, canonical contract, Think/model or shared wiring
change. No temporary compatibility path or dual writer remains in the source package.

Executed from the AWS worktree with the existing repository Python environment:

- `pytest tests/connectors/test_aws_native.py -q`: **21 passed**. Includes a real botocore
  signing/endpoint/parser with fake HTTPS bytes, byte-identical noncanonical body custody,
  broker failure before SDK parsing and credential-free restart, object/broker/checkpoint failures,
  selected scope/generation fences, pagination/duplicates/cycles/bounds, explicit correction to
  enabled generation, changed-duplicate reconciliation, and shared control/DLQ delivery.
- `ruff check src/fyralis/connectors/aws tests/connectors/test_aws_native.py`: passed.
- `ruff format --check src/fyralis/connectors/aws tests/connectors/test_aws_native.py`: passed.
- `mypy --strict --follow-imports=silent src/fyralis/connectors/aws`: passed for two source files.
  The initial dependency-following invocation exposed unrelated existing errors in
  `connectors/operations/company.py`; that file was not changed or repaired.
- `git diff --check`: passed. Global symbol/source scan located the shared integration seams above.

Remaining gates: integration-owner removal of the cross-source MCP test/import and shared AWS MCP
classification/snapshots, provision of `AwsSdkPort` by the approved SDK dependency/composition owner,
shared normalizer registration only after canonical/access semantics are
approved, durable deployment checkpoint/config persistence, real STS role/trust/denial/expiry/quota
qualification, real provider response captures, and deployed object-store/broker/restart proof.
No real credentials, paid/provider calls, live model or production activation were used. Passing
provider-free tests does not establish AWS completeness, live-provider quality or production
reliability. Shared learning records were not edited because the Lane B integration owner owns them;
this source-local record supplies that owner's closeout evidence and pending seams.

## Architecture review correction — 2026-11-06

The first source commit imported Boto3/botocore directly. The combined changed-file architecture
check found four violations because SDK external imports belong to the existing runtime SDK
owner. Those imports are now removed, without dynamic-import bypasses or shared rule changes.
`AwsSdkPort` is the explicit injected client/session/configuration/exception seam. The source
continues to construct the fixed operations and enforce budgets; tests inject an adapter using
the real official SDK. Both real botocore transport tests remain unchanged in meaning, including
byte identity and failed-broker-before-parser recovery. The adapter also asserts exact retry and
timeout configuration. No deployed SDK composition is claimed.

Re-executed: 21 AWS tests pass; source/test Ruff lint and format check, strict source mypy,
`python scripts/check_architecture.py src/fyralis/connectors/aws/native.py
src/fyralis/connectors/aws/__init__.py`, and `git diff --check` pass. The injected SDK seam is a
required integration dependency, not a native/MCP compatibility path or alternate acquisition
architecture.

## Official contracts consulted

- [GetResources API](https://docs.aws.amazon.com/resourcegroupstagging/latest/APIReference/API_GetResources.html)
  — tagged-resource coverage, pagination and 15-minute token expiry.
- [Boto3 GetResources](https://docs.aws.amazon.com/boto3/latest/reference/services/resourcegroupstaggingapi/client/get_resources.html)
  — official SDK request/response fields.
- [Boto3 AssumeRole](https://docs.aws.amazon.com/boto3/latest/reference/services/sts/client/assume_role.html)
  — external ID, duration and intersected session policy.
- [Boto3 GetCallerIdentity](https://docs.aws.amazon.com/boto3/latest/reference/services/sts/client/get_caller_identity.html)
  — account/assumed-role principal verification.
- [Third-party role access](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html)
  — trust principal and external-ID authority.
- [Tagging service authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_resourcegroupstaggingapi.html)
  — `tag:GetResources` and lack of resource-level IAM scope.
- [Official botocore 1.40.61 endpoint source](https://github.com/boto/botocore/blob/1.40.61/botocore/endpoint.py)
  — exact response-body pre-parse event ordering, pinned and exercised by the transport gate.
