# Installed release packaging QA

## Full standard candidate

The actual retained root wheel passed
`scripts.company_release._require_plugin_bundle_source_match(root, files, archive)`
against the current checkout. All **1,008** selected core package members also matched
their current source bytes. This used the persistent master-owned artifact and verified
its ownership marker and all four immutable wheel hashes; it did not synthesize a wheel.

Root wheel SHA256:
`c9859f68a9bfe102cc25b3e4e490d734faaf6be354127a9136ee239a7dff0b79`.
Exact source inventories, commands and hashes are in
[release-installed-proof.json](release-installed-proof.json).
The master's separate installed native harness was not duplicated. This receipt
establishes packaging/source matching, not an additional application qualification.

## Restricted Jagadamba candidate

An actual restricted wheel was built using the existing
`source_files(profile="jagadamba")` inventory and `PROFILE_SOURCES` overlays, then
installed offline with all three nested plugin distributions. SAP connector files
were absent. The actual restricted root wheel also passed the nested-plugin release
consumer check against its selected overlay source.

Restricted wheel SHA256:
`f483bb77bfbc50735ee7f4b6f40eed635ca77fed534a7c734694659f6a6caaf5`.

**Restricted web/WhatsApp startup is NOT QUALIFIED.** Cold imports and attempted inert
adapter startup fail with `ImportError: cannot import name 'REAL_CONFIG_ADAPTER'`.
Independent fresh-process imports confirm the failure, so it is not residue from an
earlier failed import in the probe. The active dependency chain is:

`gateway plugin → product.ask → app → company_work_installation → work_artifacts
→ restricted connectors → connectors.runtime.normalization → ingestion.coordinator
→ ingestion.sap_b1 → missing SAP exports in restricted connectors`.

SAP selection also refuses before provider ownership, but the simultaneous web and
WhatsApp failures prevent a supported restricted-profile claim. The probe recorded
233 module origins inside the isolated installation, zero forbidden network/process
contacts and no optional HANA/ODBC/COM client imports.

## Inherited failure comparison

Read-only `git archive 80743657` supplied the baseline native source. Its own Jagadamba
pruning rules and overlays produced a real baseline wheel, which built and installed
offline. A cold `import fyralis.product.goals` then failed at the **same**
`ingestion.coordinator → ingestion.sap_b1 → REAL_CONFIG_ADAPTER` boundary. That baseline
had no gateway plugin packages. The baseline/current restricted ingestion coordinator,
SAP adapter and overlaid connector facade bytes are identical.

The underlying restricted native-host import defect therefore predates Gateway V1.
The new plugin imports expose it; no repair or qualification bypass was made here.
Restricted-profile repair and positive installed startup/refusal proof remain a
separately scoped obligation.

## Scope and custody

No runtime/test edits, commits, provider calls, database calls, downloads, CI or
deployment occurred. Frontend/Vite preparation was not run: this check covers the
actual wheel/installed import boundary. Git was used only to read baseline source;
no branch, index, commit or remote state changed.

The QA directory was separately marked and owned. Compact build, install, failure,
origin and baseline comparison receipts were preserved before its cleanup. Master
artifacts/shared installed state remain untouched, and all four master wheel hashes
were rechecked unchanged.
