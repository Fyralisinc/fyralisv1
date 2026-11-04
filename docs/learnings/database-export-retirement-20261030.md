# Retire old export bodies while preserving evidence — 2026-10-30

The human explicitly requests more deletion and more free space after the live database cleanup.
Most remaining bulk is old full database exports, not current PostgreSQL consumers. Twenty verified
mechanically completed continuation exports contain18.75GiB of redundant routing/execution table
bodies in `completed*/supplement.json.gz`. Their original databases are already retired. Each has
an original verified117-table manifest and a mechanically-complete receipt. Keep every canonical
`core.json.gz`, original manifest, completion/row-count/hash receipt, model/tool/semantic/failure/
cost/pause record and failed-run body. Remove only these selected successful raw supplement bodies.
Write a new retirement marker rather than changing historical receipts. Those retired routing images
are no longer available for full historical restore; preserved receipt digests describe their former
bytes, not present replayability or semantic certification.

A separate native APFS copy-on-write operation can share storage for56 duplicate artifact files,
8.07GiB of logical duplicate data, while retaining every path and original full-file SHA256. Some
gzip files differ only in the four-byte timestamp header: compare their exact remaining compressed
bytes, clone the file, restore the target's original header and verify its original full-file digest
before atomic replacement. Keep independent inodes and independent later writes, not hard links.
Only matching permissions, owner, flags and extended attributes, no ACL and no open-file use qualify.
A small actual-filesystem control proves clone equality and independence after a target write.
Native clonefile is used without a full-copy fallback. No full backup is created.

The executable gate requires exact path/device/inode/size/mtime/hash, absent original database,
unchanged manifest/completion evidence, no active reader, original target SHA parity before/after
and final selected-body absence. Canonical core and receipt hashes remain readable. Current live
qualification/preservation source databases, budgets, frozen runtimes and human pauses remain outside
this operation. The copy-on-write lane preserves all original failure-artifact bytes and paths.

Plan and compact manifest evidence:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261030-02/`.
Gross file sizes, logical duplicates and actual volume free-space growth are different measurements;
report them separately because APFS may already share blocks and other work runs concurrently.
This is storage/byte-preservation proof, not company/model/replay/semantic/performance qualification.

Preparation corrections before mutations: historic continuation database names have two prefixes;
classification uses exact verified manifests and absent catalog identities, not one date/name prefix.
This macOS Python lacks os.listxattr; the native xattr reader supplies exact metadata comparisons.
