# Grafana MCP live qualification v1

> Historical, superseded 2026-11-06. The source MCP runner has been retired and the commands below
> must not be used for current acquisition. Use `grafana-live-qualification-v1.md` and the native
> Grafana client instead. This runbook remains as qualification evidence.

This runbook qualifies Grafana Labs `mcp-grafana` v2.2.0 as a metadata-only shadow of the
existing native Grafana capture. It does not activate MCP ownership, write Grafana, execute a
datasource query, write Fyralis Evidence, invoke a model or qualify production.

## Fixed server boundary

Use only this published image identity:

```text
docker.io/grafana/mcp-grafana:2.2.0@sha256:697336440e34878f8e0b26a69675db8d7e97b4d0daec25ec5441c85ac6c60e81
```

The server must bind to IPv4 loopback and use all of these controls:

```text
--transport=streamable-http
--enabled-tools=user,dashboard,alerting,annotations
--disable-write
--disable-query
--usage-stats=disabled
```

Set `GRAFANA_URL`, `GRAFANA_SERVICE_ACCOUNT_TOKEN`, `GRAFANA_ORG_ID` and
`MCP_GRAFANA_SERVER_TOKEN` in the server environment. The Grafana service-account token must be
the same read authority used by the native qualification. The caller token is separate and must
match the protected environment reference in the Fyralis MCP authority file. Never put either
token in a command argument or configuration file.

An example local launch on port 18080 is:

```bash
docker run --rm --name fyralis-grafana-mcp-v220 --network host \
  -e GRAFANA_URL -e GRAFANA_SERVICE_ACCOUNT_TOKEN -e GRAFANA_ORG_ID \
  -e MCP_GRAFANA_SERVER_TOKEN \
  --entrypoint /app/mcp-grafana \
  docker.io/grafana/mcp-grafana:2.2.0@sha256:697336440e34878f8e0b26a69675db8d7e97b4d0daec25ec5441c85ac6c60e81 \
  --transport=streamable-http --address 127.0.0.1:18080 \
  --allowed-hosts 127.0.0.1:18080 \
  --enabled-tools=user,dashboard,alerting,annotations \
  --disable-write --disable-query --usage-stats=disabled
```

## Protected inputs

The Grafana MCP authority JSON must be a regular mode-`0600` file. It must bind the native
Grafana authority, selected dashboards, selected alert rules and annotation scopes to:

- `protocol_mode=modern`;
- an exact `http://127.0.0.1:<port>/mcp` URL;
- the four-tool allowlist `alerting_rules_read`, `get_annotations`,
  `get_dashboard_by_uid`, `user_info`;
- selected profile digest
  `bf0fdea235ef27a0e4d5d4ba4fbde5531d689160a3f4113e586a4bd93299e35e`; and
- a caller reference such as
  `secret://environment/FYRALIS_GRAFANA_MCP_CALLER_TOKEN`.

Use the already sealed native `grafana-live-qualification-v1` receipt for the same authority and
annotation window and its exact protected native installation configuration. Both must be regular
mode-`0600` files. The runner verifies the receipt's authority digest against that configuration,
then verifies that the native and MCP base URL, organization, namespace, selected dashboards,
rules and annotation scopes match. Native-only folder selection is allowed because the MCP profile
does not claim folder completeness. This independently verified native authority is required when
Grafana service-account `user_info` returns `orgs=null`; `currentOrgId` alone never supplies the
organization name. Store MCP output in a new external directory; the runner makes every created
directory mode `0700` and refuses repository paths or symlinks.

## Discover

Discovery authenticates only to the local MCP listener. It reads no Grafana content and seals the
exact full catalog plus content-free catalog/profile receipts.

```bash
python scripts/run_grafana_mcp_live_qualification.py discover \
  --configuration /protected/grafana-mcp-authority.json \
  --output-root /protected/grafana-mcp-qualification
```

Review the image/source identity, full catalog digest
`3bcc2076f04052dfd48ba4a3372d6820e3803206982a1293eba87b45dce6b13e`, selected profile digest,
required flags and false query/write claims before capture.

## Capture

Capture first custodies and verifies `user_info`, then reads only the selected dashboard and rule
UIDs and bounded annotation scopes. A retry reuses any exact custodied exchange instead of calling
that tool again.

```bash
python scripts/run_grafana_mcp_live_qualification.py capture \
  --configuration /protected/grafana-mcp-authority.json \
  --output-root /protected/grafana-mcp-qualification \
  --native-configuration /protected/native-grafana/grafana-installation.json \
  --native-receipt /protected/native-grafana/qualification-receipt.json \
  --annotation-from-milliseconds 1793699000000 \
  --annotation-to-milliseconds 1793701000000 \
  --poll-revision 1 \
  --acknowledge-live-read
```

Stop on a principal, organization, selected-resource, catalog or exact-custody mismatch. A 403 or
404 is an acquisition failure, never a deletion fact.

## Provider-off replay

Remove both credentials and stop the MCP container before replay. Replay reconstructs the same
qualification receipt from the sealed catalog and exact exchanges; it constructs no network
client.

```bash
python scripts/run_grafana_mcp_live_qualification.py replay-only \
  --configuration /protected/grafana-mcp-authority.json \
  --output-root /protected/grafana-mcp-qualification \
  --native-configuration /protected/native-grafana/grafana-installation.json \
  --native-receipt /protected/native-grafana/qualification-receipt.json
```

Retain the native and MCP roots as separate evidence. Capability comparison and any ownership
change remain a later reviewed gate.
