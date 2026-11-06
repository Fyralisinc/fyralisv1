# GitHub ingestion through stock MCP (historical, superseded)

> Superseded on 2026-11-06 by the restored native GitHub App/API/webhook acquisition path.
> This runbook is retained only as historical qualification evidence. Do not use it to activate
> ingestion; the source-MCP runner and acquisition modules no longer exist.

This runbook is disabled by default. It uses the unmodified official GitHub MCP server v2.0.2,
pinned to OCI index digest
`sha256:ffced0d76e77428532a2ced185516992d77fd146d69eec2f244e6237d1a97796`.
The configured selected-repository installation token remains the authorization ceiling.

## Sidecar

The only enabled tools are the eight reads required by Fyralis. The `repos` toolset is enabled only
to register the official commit-pinned repository resource templates; every additional repository
tool is excluded again. The sidecar binds to loopback. In HTTP mode the short-lived installation
token is sent as the MCP request bearer and is never placed in the container configuration:

```bash
docker run --rm --name fyralis-github-mcp --network host \
  ghcr.io/github/github-mcp-server:v2.0.2@sha256:ffced0d76e77428532a2ced185516992d77fd146d69eec2f244e6237d1a97796 \
  http --listen-host 127.0.0.1 --port 8082 --read-only \
  --toolsets=repos \
  --tools=get_commit,get_file_contents,get_repository_tree,issue_read,list_issues,list_pull_requests,pull_request_read,search_users \
  --exclude-tools=get_latest_release,get_release_by_tag,get_tag,list_branches,list_commits,list_releases,list_repository_collaborators,list_tags,search_code,search_commits,search_repositories
```

Do not place the installation token in JSON, command arguments, receipts, PostgreSQL, Kafka, S3,
or logs. Restart the sidecar with a newly minted token when it expires.

## Qualification and cutover sequence

1. Copy `deploy/local/ingestion/github-mcp.example.json` outside the repository and replace the
   stable installation/account/repository identifiers. The checked-in example remains disabled;
   set `enabled` true only in the external qualification copy while actively running the gate.
2. Start the disposable PostgreSQL/Kafka/MinIO stack and apply all migrations.
3. Start the pinned sidecar, discover the complete catalog, verify the server identity, protocol,
   typed output schemas, read-only annotations, and exact eight-tool inventory, then pin the
   catalog digest in the external configuration.

The bounded smoke commands are:

```bash
export FYRALIS_GITHUB_INSTALLATION_TOKEN='short-lived-selected-repository-token'
uv run python scripts/run_github_mcp_ingestion.py discover --config /tmp/github-mcp.json \
  > /tmp/github-mcp-tools.json
# Pin tool_profile_digest as expected_tool_profile_digest in /tmp/github-mcp.json, then:
uv run python scripts/run_github_mcp_ingestion.py observe --config /tmp/github-mcp.json
```

`observe` makes one bounded typed `list_issues` call per selected repository, writes the exact
exchange through raw S3/Kafka custody, and records an immutable `custodied` observation. It is a
transport/authority smoke gate, not a complete ingestion cycle or canonical Evidence cutover.

The executable work and default-code gates are:

```bash
export FYRALIS_DATABASE_URL='postgresql://...'
export FYRALIS_S3_ENDPOINT_URL='http://127.0.0.1:9000'
export FYRALIS_KAFKA_BOOTSTRAP='127.0.0.1:9092'
uv run python scripts/run_github_mcp_ingestion.py ingest-work --config /tmp/github-mcp.json
uv run python scripts/run_github_mcp_ingestion.py ingest-code --config /tmp/github-mcp.json
```

Both commands are restartable from immutable custody. `ingest-code` uses the official file tool
below one MiB and the official exact-commit repository resource at or above one MiB. Every byte is
checked against its Git tree blob SHA before the immutable workspace and existing code graph can
promote. The client parses the standard Streamable HTTP JSON-RPC event directly because the Python
SDK's default SSE decoder truncates multi-megabyte single events.
4. Dry-run native identity alias generation. Every existing issue/PR source item must map exactly
   or appear in the reviewed unmapped report. Never infer aliases from title, author, or time.
5. Run initial closed-window, all-open, incremental, default-code and open-PR cycles. A cycle is
   complete only when every expected resource has a terminal page and the manifest digest seals.
6. During shadow, write MCP results only to custody, observations and comparison receipts. Do not
   dual-write canonical Evidence or promote MCP code heads.
7. Compare work coverage/semantics, exact source bytes, structured graph digests, PR overlays,
   retrieval, authority narrowing, crash recovery and bounds. Rehearse rollback.
8. After owner approval, enable MCP as the sole canonical producer. Keep native acquisition only
   for the bounded rollback/soak window; remove it at GHM-9 after rollback remains unused.

## Inspection

```sql
SELECT observed_at, provider_repository_id, resource_kind, resource_id, tool_name,
       normalization_status, normalization_detail, raw_object_key
FROM connector_runtime.github_mcp_observations
ORDER BY observed_at DESC;

SELECT cycle_kind, status, expected_resource_count, completed_resource_count,
       capture_started_at, completed_at, manifest_digest
FROM connector_runtime.github_mcp_cycles
ORDER BY capture_started_at DESC;

SELECT provider_repository_id, resource_kind, resource_number,
       native_provider_resource_id, native_source_item_key
FROM connector_runtime.github_source_identity_aliases
ORDER BY provider_repository_id, resource_kind, resource_number;
```

The exact raw exchange is replayable from its `raw/v3/<sha256>` object without GitHub or database
access. Missing poll items never imply deletion. Only a complete current all-repository open-PR
cycle may retire overlays; historical Evidence and graph artifacts are retained.

## Known stock-MCP parity boundaries

- The configured repository IDs are authoritative because stock MCP does not expose the complete
  GitHub App installation repository inventory.
- New issue/PR identities are `repository_id:number`; permanent aliases preserve native biographies.
- Inline review-comment actor IDs require an exact `search_users` support call; the complete call
  bundle is custodied as one logical observation.
- Files below 1 MiB come from `get_file_contents`; files at or above 1 MiB come from the official
  exact-commit `repo://.../sha/.../contents/...` resource. Both remain MCP reads and must match the
  tree's Git blob identity. GitHub's 100 MB file ceiling is the materializer bound. Symlinks and
  submodules remain explicit exclusions from the regular-file workspace.
- Poll absence is never a deletion fact, and MCP does not expose REST headers, delivery signatures,
  original response bytes, or exact rate-limit headers.

## Pause, resume, reset and upgrade

Pause/resume uses the existing governed installation and resource operator events. A cursor reset
must create a new bounded cycle; never mutate a sealed cycle or raw object. Any server image,
protocol, catalog, schema or binding change requires a fresh qualification corpus and digest before
promotion. On disablement, generation change, repository narrowing or uninstall, fence calls and
retrieval immediately; unfinished work remains replayable but cannot promote under stale authority.
