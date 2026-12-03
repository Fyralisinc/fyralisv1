# GitHub exact PR bases and code cloud packaging — 2026-11-20

Status: implemented and locally deployed; full real corpus/vector and cloud release gates remain open.
Think and route release are disabled. Employee access and public-domain setup remain deferred.
Earlier GitHub completion reports/receipts are historical evidence, not overwritten proof.

## Requirement and affected paths

Exact PR comparison must use the provider-observed base, including a non-default branch or older
base commit. Added `pull_request_base` to the existing graph/job identity, READY only. The existing
native acquirer pins PR head/base/repository/current installation, walks full base content and
reuses only scoped immutable Git objects after raw SHA256 and Git SHA/size verification. Mutable
provider witnesses are fetched again. Migration012 extends the existing queue constraint,
acquisition side and indexes; no second queue, canonical schema or provider configuration is added.

Scheduler handoff, retries, closure/change fencing, model upgrade, registry, base-witness selection,
explicit authorized base/head readers and effective overlay composition use the same exact scoped
relationship. Current default selection is preserved. Unchanged PR metadata can reuse completed
capture only with the exact persisted context. Callback acquisition uses the existing configured
tick budget/cadence; it cannot recursively build or seal snapshots while the graph/model are resident.

The release wheel/image now contains the locked code/embedding/ingestion dependencies and seven
verified pinned local model files. Publisher staging hashes all files; runtime downloads/remote
inference are absent. The code-only cloud Helm profile supplies native configuration, App key,
nonowner DB credential, CA/forced verify-full TLS, scoped custody keys/buckets, exact egress and a
private health endpoint. One nonroot Recreate owner retains2Gi/2CPU and a4Gi disposable workspace.
The legacy local code script mode and placeholder code credential environment are retired. Other
local script modes, chart profiles, explicit intake APIs, historical migrations/attempts/custody and
provider grants are preserved. There is no compatibility dual writer.

## Executed proof

- Exact-base core: differing current default, base registration, lexical/semantic/symbol/structural
  reads, replay, closure/current-authority denial and unchanged default behavior.
- Native affected acquisition/scheduler/worker/progress suite:55 cases passed, including detached
  bases with/without vectors, restart, same-generation immutable reuse, successor isolation,
  fresh metadata reuse during a running model upgrade and applied nonowner/RLS checks.
- Final targeted checks: two explicit-reader variants and the Kubernetes setgid correction passed.
  A new workspace becomes0700; an existing unsafe0750 directory stays rejected and unchanged.
- Native health/TLS, entrypoint, pinned model staging, chart positive/negative/schema/render and
  source/migration-lock gates passed. Counts describe scoped receipts and must not be summed as
  independent coverage. Scoped lint/type/diff checks passed.
- Actual approved Dockerfile built a whole-wheel nonroot image. Offline, network-disabled local
  inference produced a finite unit768D vector; runtime role commands were exercised. Fresh isolated
  nonowner PostgreSQL proved the full246-migration release bundle and replay. Syft generated a real
  CycloneDX1.6 SBOM containing the installed application.
- The preserved GitHub lab received only forward012 through a checksum-validated228-entry bundle
  (its original227 plus012). Eighteen unrelated newer source migrations were not applied there.
- GitHub code uses the native CLI from `code-cloud-v2`; the UI's v19 changes only base/head progress
  grouping over v18. UID65532/workspace0700 and seven ready GitHub Deployments were observed.
  Existing installations/lifecycle records match baseline. Other namespaces' Deployment specs and
  the other five GitHub Deployment specs are unchanged.
- Actual native model attempt19 yielded `lexical_priority` for captured work, then resumed as
  attempt20 with checkpoint reuse. The pod retained zero restarts/OOM events; observed peak memory
  was1,907,130,368 bytes under unchanged2Gi. This is one bounded recovery observation, not full
  vector completion or a claim of lower long-term failure incidence.

Protected receipts, XML, images, SBOM/scan, failed logs and live-state snapshots are under
`/home/sarthak/fyralis-live-qualification/github-completion-20261120`. No credential values are copied
into this report. The [sanitized receipt](artifacts/github-pr-bases-cloud-20261120.json) records the latest measured
counts, not guessed progress.

## Failures preserved and corrected

The first real image staged model files before creating its virtual environment and failed; model
copy now follows environment installation. Local PATH selected an older sibling uv despite the
pinned publisher tool; selection now honors the pinned PATH binary without rewriting the local venv.
Migration fixture counts and the manifest hash entry lagged actual source; the full set is246.
An exact approved preexisting Notion initializer is recognized by the source guard; altered guard,
mode or image remains rejected. No Notion workload behavior changed.

The first native nonroot rollout failed custody permission validation: Kubernetes fsGroup made a
new0700 directory2700 through setgid inheritance. Creation now chmods only its newly created child;
existing-path validation remains strict. Actual UID65532/0700 was then observed. Failed build/rollout
receipts are retained. Disk exhaustion was addressed by deleting reproducible Docker build cache,
not images of active workloads, provider state, database volumes, backups or custody objects.

## Remaining gates

| Gate | State |
| --- | --- |
| Exact non-default/older base core and native lifecycle | Implemented; scoped component/native proof passed |
| Real approved PR full-base acquisition/active canonical-linked overlays | In progress in the managed worker; not yet complete |
| Full default corpus model generation and promoted exact chunk/vector coverage | In progress; cached vectors alone do not close it |
| Whole-wheel offline model packaging/native code cloud profile | Implemented and exercised locally; unsigned working-tree qualification |
| Vulnerability policy | Blocked internally:23 High/Critical IDs in pinned OS/Python, PyJWT and pypdf |
| Clean signed publisher artifact/workflow | Open internal work; policy expects release.yml, currently absent |
| Cloud nonowner UI composition | Open internal deployment work; historical local UI still uses an admin DB credential |
| Actual cloud TLS/IAM/KMS/gateway/load/backup/stale-authority restore | Requires target deployment and executed proof |
| Public domain/employee access/Think | Explicitly deferred/disabled |

No finding was allowlisted or severity threshold weakened. Fix the release base/dependency pins and
prove their affected contracts, then rerun the actual scan and clean-source/signing gates. A local
working image, tiny real-model smoke, lexical index or cached subset cannot establish a signed,
fully embedded, production-qualified GitHub release. No fresh onboarding/revocation campaign,
provider write or employee-authorization proof is claimed by this continuation.

Cleanup owner: ingestion/release maintainers. Remove development overlays after a clean signed
image proves equivalent lifecycle, coverage, recovery and UI-state preservation. Retain historical
migrations, failed receipts, durable checkpoints and custody. See the dated TODO for unclosed gates.
