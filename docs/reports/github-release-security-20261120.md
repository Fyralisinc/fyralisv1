# GitHub release security and signed-release wiring — 2026-11-20

Current result: the patched whole-wheel image passes the existing release vulnerability gate with
zero High/Critical matches. Four Medium matches remain under the unchanged policy; no exceptions
were added. Signed publisher/consumer wiring is implemented and locally tested, but actual keyless
GitHub publication requires the first approved clean-tag workflow run. Real PR-base captures and
full vector promotion are still in progress; this is not a GitHub production-completion claim.
Think and route release remain disabled. Existing connections are preserved.

## Requirement → paths → proof

| Requirement | Affected paths | Executed evidence | Remaining gap |
| --- | --- | --- | --- |
| Remediate the23 blocking vulnerability IDs | Dockerfile, approved release policy/constants, PyJWT/pypdf declarations and lock | Real image/Syft/Grype:0 High/Critical; fresh valid advisory DB; no policy waiver |4 Medium matches remain within policy |
| Preserve JWT/PDF behavior | GitHub App/Google DWD JWT issuance; Drive/Gmail/Telegram/local PDF readers |85 scoped existing JWT/PDF/release checks pass | Other providers were not rerun; their deployments were not changed |
| Run patched runtime safely | Whole-wheel image, native role catalog/commands/model, isolated migrations | All image role-command checks, offline finite unit768D model output, fresh nonowner246 migrations and replay pass | Target-cloud operation is not proved by local kind |
| Sign the exact qualified release | New release.yml and publish_release.py | Exact tag/workflow/source context, qualified/loaded/pushed digest guards, sign-before-receipt and failure/correction tests | Actual GitHub OIDC/GHCR run and artifact retrieval |
| Authenticate deployment inputs | verify_signed_release.py, check_deployment.py, Makefile | Full manifest/artifact validation; both pinned image and signed manifest crypto commands; tamper/race/issuer-context rejection; native pinned Cosign rejects an invalid bundle | Genuine keyless positive verification requires that workflow run |
| Preserve managed ingestion | Existing GitHub code Deployment only | Native shutdown/reclaim, retained cache and advancing real base checkpoints; all installation/lifecycle records unchanged; other namespace specs unchanged | Full base sealing, canonical-linked overlays and full model promotion |

Current pins: Python3.12.16, Microsoft's dated20261116 amd64 build/distroless nonroot image pair,
PyJWT2.14.0 and pypdf6.21.4. The only Python-package versions changed in the lock for this continuation
are PyJWT and pypdf. Exact image digests, scan hashes and current progress are in the sanitized receipt.
The four Medium findings are two each in opentelemetry-api1.44.0 and PyJWT2.14.0; their full fix metadata
is preserved in the scan report. They are not hidden or marked fixed.

## Signing lifecycle and trust

The publisher requires the exact version tag, repository, push event, workflow reference, source
commit and clean tree. It validates the entire candidate manifest and artifacts, loads the archive,
checks its OCI digest, pushes, checks the reported digest and signs the digest-pinned registry image.
It also signs the manifest into a separate Sigstore bundle. Verification checks both signatures
against the existing GitHub issuer/release-tag workflow policy, then rechecks artifact bytes.
Deployment validation requires that bundle and completes verification before rendering or writing
migration output. A candidate still says `pending_external_oidc`; a JSON status cannot claim crypto.
The publication receipt is written only after actual verification returns the original candidate.

The workflow is tag-only, uses commit-pinned actions and the approved tool versions, stages model and
release output outside the checkout and runs under the **release** environment. GHCR credentials and
ambient OIDC values are never packaged in customer images or handed to BYOC deployments. Registry
logout runs on success/failure. See [release instructions](../../deploy/release/README.md) for commands
and repository environment/package permissions. No remote tag, image push or signing was attempted
from this dirty local checkout. Mocked orchestration is component proof, not a signed release.

Review caught that the shared artifact hash validator does not validate the entire manifest. Both
new entrypoints now invoke the full policy validator before native signing/verification. Tests
reject a different registry, self-reported verified status and obsolete runtime before any external
operation, while the original valid candidate completes through the same command boundary.
Python module entrypoints avoid relying on an undeclared PYTHONPATH in the new GitHub workflow.

## Managed recovery and completion boundaries

`code-cloud-v3` runs the patched image through the native CLI at unchanged2Gi/2CPU, ten-request tick
budget/cadence, UID65532 and0700 private cache. Before replacement17,896 vectors were checkpointed.
The old attempt stopped as `worker_shutdown`; the new attempt reclaimed its durable job. Retained
base work advanced after replacement without reauthorization, SQL lifecycle edits or clearing queues.
The source generation, reviewed scope, secrets and UI session configuration were preserved. Other
GitHub workloads and namespaces retain their prior specs. The local UI still has its historical
admin DB credential; nonowner cloud UI composition remains a separate open item.

Full coverage requires an actual completed/promoted model generation and exact chunk/vector coverage,
not only a healthy pod, cached vectors, tiny model smoke or completed lexical graph. All five approved
PRs have base acquisitions; their full trees/bodies are still being captured. Canonical-linked active
overlays and full default/base/head model coverage are not yet qualified. The existing visible
lexical/minimal-tree snapshot remains available with56,735 unique embedding inputs. Keep the local
cluster running for its managed backfill; durable checkpoints survive subsequent restarts.

## Added, changed, retired and preserved

Added: tag-only signed workflow, publisher and verifier, operator release instructions and scoped
signing tests. Modified: current OS/Python/package pins, deployment CLI, Makefile and GitHub code image.
Retired: vulnerable current release pins and the unsigned deployment-CLI path. No compatibility skip,
extra queue, migration, provider-consent flow, runtime feature flag or model policy was introduced.
Preserved: historical images/receipts/failed scans, database migrations, custody, cache/checkpoints,
provider grants, source generations, other deployment profiles and provider-free render functions.
Reproducible build cache was reclaimed for local disk space; databases/custody/backups were retained.

Release maintainers own the first approved clean-tag CI run and verification of its downloaded proof.
Target-cloud TLS/IAM/KMS/egress/load/backup/stale-authority restore qualification remains external
infrastructure work requiring execution. Employee access and public-domain setup remain deferred.
The native capture/vector completion gates are open internal qualification, not provider approvals.
No merge, production deployment or full GitHub/design-partner readiness is claimed by this report.

Protected evidence is under
`/home/sarthak/fyralis-live-qualification/github-release-security-20261120`.
See [sanitized receipt](artifacts/github-release-security-20261120.json) for current measured state.
Earlier reports/failed scans remain historical evidence.
