# Grafana live qualification runner

This command performs one bounded, read-only capture of an explicitly selected Grafana
organization. It verifies the configured server major version and organization, captures exact
folder, dashboard and Grafana-managed alert-rule pages plus a bounded annotation window, seals the
local custody set and deterministically normalizes selected resource and annotation revisions.

It does not configure Grafana, receive alert webhooks, execute telemetry queries, write a database
or Evidence, call a model or activate Think. Passing it is a live-read qualification artifact, not
a production-capacity or production-readiness claim.

## Human prerequisites

An authorized Grafana operator must provide:

1. the exact base URL, organization ID/name and server major version;
2. the supported API profile: `app_platform_v1` for Grafana 12/13 or `legacy_v11` for Grafana 11;
3. a read-only service-account token able to read the selected inventories and annotations;
4. explicit folder, dashboard and Grafana-managed alert-rule UIDs; and
5. one approved half-open annotation window in Unix milliseconds; and
6. for Grafana Cloud App Platform reads, the exact stack namespace in `stacks-<stack-id>` form.

Do not assume that a Cloud stack uses the `default` namespace. Obtain the stack ID from the
authorized Cloud stack details or its authenticated frontend settings, then pin the resulting
namespace in the installation generation. `default` remains appropriate only where the qualified
deployment actually reports that namespace.

Put only the token in the environment variable named by `credential_reference`. Never store it in
the configuration, command line, chat, capture, receipt or Git.

## Protected configuration

Create a mode-`0600` file outside the repository, for example
`/home/operator/fyralis-grafana/grafana-installation.json`:

```json
{
  "tenant_id": "tenant-approved",
  "source_instance_id": "grafana:approved-organization",
  "connector_installation_id": "grafana-installation-approved",
  "installation_generation": 1,
  "enabled": true,
  "base_url": "https://grafana.example.com",
  "credential_reference": {"variable_name": "FYRALIS_GRAFANA_TOKEN"},
  "expected_organization_id": 1,
  "expected_organization_name": "Approved Organization",
  "api_profile": "app_platform_v1",
  "expected_major_version": 12,
  "api_namespace": "stacks-123456",
  "selected_folder_uids": ["operations"],
  "selected_dashboard_uids": ["checkout-overview"],
  "selected_alert_rule_uids": ["checkout-latency"],
  "annotation_scopes": [{"dashboard_uid": "checkout-overview", "tags": []}],
  "resource_audiences": [
    {
      "resource_kind": "dashboard",
      "resource_uid": "checkout-overview",
      "required_compartments": ["operations"]
    }
  ],
  "organization_annotation_required_compartments": ["operations"]
}
```

Protect the files and inject the secret into the current shell or an approved secret manager:

```bash
install -d -m 700 /home/operator/fyralis-grafana
chmod 600 /home/operator/fyralis-grafana/grafana-installation.json
export FYRALIS_GRAFANA_TOKEN='paste-readonly-token-in-this-shell-only'
```

## Capture and normalization

From the repository root:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_grafana_live_qualification.py \
  --configuration /home/operator/fyralis-grafana/grafana-installation.json \
  --output-root /home/operator/fyralis-grafana/qualification-001 \
  --annotation-from-milliseconds 1790812800000 \
  --annotation-to-milliseconds 1793491200000 \
  --acknowledge-live-read
```

The output root must be outside the repository and is forced to mode `0700`; contained artifacts
are mode `0600`. Treat `capture/` as company-confidential. A restart resumes completed inventory
resources and annotation slices instead of refetching them. Saturated annotation windows split
recursively until complete or fail closed at the configured minimum slice.

## Provider-off replay

Remove the token and replay the sealed capture:

```bash
unset FYRALIS_GRAFANA_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_grafana_live_qualification.py \
  --configuration /home/operator/fyralis-grafana/grafana-installation.json \
  --output-root /home/operator/fyralis-grafana/qualification-001 \
  --annotation-from-milliseconds 1790812800000 \
  --annotation-to-milliseconds 1793491200000 \
  --replay-only
```

Replay must not construct a Grafana client and must reproduce `qualification-receipt.json`
byte-for-byte. Configuration, authority, window, custody or semantic changes fail closed instead of
overwriting an earlier result.

## Passing result and remaining live gates

A provider-read qualification passes when the command reports `credential_logged=false`, every
configured selected UID appears exactly once in normalized current inventory, annotation leaves are
unsaturated, the receipt contains capture/semantic digests and provider-off replay is identical.

The separate live shadow must still qualify actual endpoint compatibility, permissions, quotas,
pagination, annotation completeness, alert-webhook delivery/signing/replay, configuration changes,
access narrowing and saved Prometheus/Mimir query behavior. Production deployment, Grafana writes,
model egress and Think remain separately prohibited until their own gates pass.
