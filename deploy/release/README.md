# Scanned and signed releases

Current release pins use Microsoft's immutable Python3.12.16 build/distroless nonroot image pair,
PyJWT2.14.0 and pypdf6.21.4. Every release still rejects fixed and unfixed High/Critical findings,
requires a valid advisory database no older than24hours and verifies model-file hashes. Updating a
pin does not establish scan success; inspect the actual image's SBOM and Grype report.

The tag-only `.github/workflows/release.yml` installs the exact publisher tool/dependency versions,
stages the pinned model outside the checkout, builds/proves a clean candidate, authenticates GHCR,
then runs `python -m scripts.publish_release`. The publisher checks the exact repository, event,
version tag, workflow reference, commit and clean source digest before loading the qualified image.
Loaded and pushed image digests must match the candidate. Cosign signs the registry digest and a
detached candidate manifest, then verifies both against the existing GitHub issuer/tag-workflow
identity before writing the publication receipt. Candidate JSON retains `pending_external_oidc`;
a self-reported status never substitutes for cryptographic verification.

The signed manifest binds image, source, wheel, lock, migrations, SBOM and scan digests. Retrieve the
release proof/artifact bundle from that workflow run, retain `manifest.sigstore.json`, and validate
from the matching clean source checkout before deploying:

```sh
.venv/bin/python -m scripts.verify_signed_release \
  --manifest /absolute/release/release-manifest.json \
  --signature-bundle /absolute/release/manifest.sigstore.json \
  --wheel /absolute/release/wheel/fyralis-0.1.0-py3-none-any.whl \
  --sbom /absolute/release/sbom.cdx.json \
  --scan-report /absolute/release/grype-report.json
```

`make deployment-check` now requires the same signature bundle in `RELEASE_DIR`; its native CLI
accepts `--signature-bundle`. Verification happens before deployment rendering/migration output.
The template validator functions remain usable for provider-free fixture/render tests. Artifact
validation runs before and after crypto verification, and mutation fails closed. Runtime workloads
need no publisher secret, signing key or GitHub OIDC token. Signing credentials are ambient only
inside the release job; the public verification bundle is safe to retain with the artifacts.

Repository administrators must enable the workflow and GHCR package writes and configure/protect
the **release** environment for approved version tags. Protect version tags against replacement;
do not move a published tag to a different commit. The workflow has no pull-request or manual
dispatch signing path. Review/commit the source before creating the matching version tag. No tag,
registry publication or remote signing is performed by a local working-tree qualification run.
Actual keyless issuance, registry publication, transparency verification and artifact retrieval
require the first approved clean-tag workflow run; mocked orchestration is not that qualification.

Public domain, employee access and Think remain outside this release change. Historical manifests,
scan failures and custody are retained. Do not add vulnerability exceptions or skip transparency,
certificate issuer/identity or image-digest checks to obtain a green release.

Provider references: [Microsoft image source](https://github.com/microsoft/sbi),
[PyJWT changelog](https://pyjwt.readthedocs.io/en/2.14.0/changelog.html),
[pypdf releases](https://github.com/py-pdf/pypdf/releases),
[Sigstore signing](https://docs.sigstore.dev/cosign/signing/signing_with_containers/),
[Sigstore verification](https://docs.sigstore.dev/cosign/verifying/verify/).
