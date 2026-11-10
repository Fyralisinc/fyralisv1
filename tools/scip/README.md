# Pinned SCIP linter correction

`scip-v0.10.0-global-relationship-pass.patch` is the complete Fyralis correction applied to exact
upstream `scip-code/scip` tag `v0.10.0`, commit
`1c2b6db7e560d5233c944f36e4ac1377cc6963fc`.

The upstream linter says relationships require a second pass after every document symbol has been
registered, but it performs that check inside the per-document registration loop. The patch makes
the intended global two-pass algorithm explicit, sorts document paths for deterministic validation,
and adds a document-order regression. It changes no SCIP schema, producer output, accepted symbol,
relationship rule or warning classification.

The companion JSON manifest binds the upstream source, official Go archive checksum, patch and
expected Linux AMD64 binary. The qualified build uses:

```text
go test ./cmd/scip -count=1
go build -trimpath -buildvcs=true -o scip ./cmd/scip
```

The patch is retained under the upstream project's Apache-2.0 license. It is not applied at Fyralis
runtime, no binary is committed here, and its presence does not enable SCIP graph enrichment.
