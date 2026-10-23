# Stage H receipt freeze gate

The gate checks this campaign's explicit historical/current receipt lineage, four runtime
source freezes, per-condition rendering, available actual request bytes and frozen dispatch,
usage helper and pricing. It performs no database or provider call and changes no live ledger,
original receipt, runtime or running process.

Run the private local Python with `verify_receipt_freeze.py`. [Executed proof](proof.json)
records actual-freeze success, rejection of an isolated mutated receipt with actionable
expected/observed/path feedback, and explicit restored-copy success. The failed fixture bytes
remain preserved privately. [Basis](basis.json) was written exclusively after B1/H1 dispatch;
it protects onward identity and does not pretend this gate existed before either call.

The original ledger-referenced aggregate proof bytes are explicitly reconstructed from
recorded executed constructors and the inverse metadata edit. Their SHA-256 values match the
already frozen ledger. Separately preserved pre-enrichment on-disk originals were not found;
that limitation remains part of the gate's successful result. [Incident lineage](../proof-provenance-20261012/incident-receipt.json)
retains the edit timing, current enriched captures and executed transcript excerpts.

For later qualification capture, create a fresh versioned path and write exclusively
(`open('x')` or `open('xb')`) before opening the allowance. Freeze its raw byte hash in the
allowance. Once referenced, preserve those bytes; additional validation/metadata belongs in a
new exclusively written sidecar naming prior hashes. A new receipt never gets an older capture
time, and restoring a disposable test copy never authorizes changing a historical original.
