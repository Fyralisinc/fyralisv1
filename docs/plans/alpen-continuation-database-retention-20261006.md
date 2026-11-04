# Alpen continuation database retention — 2026-10-06

## Observed failure and scope

From the 2026-10-01 cleanup to 2026-10-06, local PostgreSQL grew from 59 GB to
178 GB and gained 100 databases. The Alpen continuation bundles name their
parent database and use `CREATE DATABASE ... TEMPLATE` to copy it. Repeated
continuations left full predecessor databases after their state had been copied
forward. The 48-hour age cleanup recovered space but did not bound the next
chain. Run bundles and model receipts remain useful evidence even when their
superseded PostgreSQL copy is removed.

## Lifecycle

- Add a local, dry-run-first prune command and focused selection tests.
- Modify repository instructions so every future verified continuation handoff
  includes a prune pass.
- Supersede the practice of retaining every copied database in the linear
  continuation chain. Retire only verified superseded database copies; keep the
  current head, one predecessor checkpoint, paused/unfinished runs, sources
  referenced by other bundles, and any explicit checkpoint. Side branches and
  unrelated databases are outside the prune set.
- Preserve all historical run bundles, manifests, preparation records, failed
  receipts, logs, migrations and source data in retained databases. No runtime
  path, public contract, schema, migration, configuration, model policy or
  background scheduler changes.

## Prune gate

Run `scripts/prune_alpen_continuation_databases.py` with `--trial-root` and the
new verified `--head-bundle`. Review its dry run, then pass `--apply`. The
command requires a present head database, checks each parent manifest digest
and preparation source, protects non-lineage references and incomplete runs,
and requires saved failure evidence before retiring a failed ancestor. Before
each drop it rechecks database identity, active connections and the candidate
manifest; PostgreSQL performs the drop. It writes a versioned JSONL receipt in
the trial root. Use `--keep-database` for any additional named checkpoint.

The command is intentionally invoked at handoff rather than in the semantic
worker: clone preparation and acceptance are separate from model execution,
and a failed or paused worker must not remove its own recovery database.
Current clone creation uses run-specific preparation scripts, so there is no
shared creator to hook. Repository and trial-root `AGENTS.md` instructions
require the handoff step; no unattended scheduler is introduced. Frozen
runtime copies do not receive new source files automatically.

## 2026-10-06 application

The v151 continuation chain passed the manifest/preparation check. Its dry run
selected 62 existing superseded ancestors, estimated at 70.08 GiB. The prune
dropped all 62 without busy or error results. PostgreSQL fell from 97 GB to
27 GB, and Data-volume free space rose from 91 GiB to 161 GiB. The receipt is
`/Users/rachinkalakheti/fyralis-company-trial-alpen/continuation-retention-20261007T002211Z.jsonl`.
The v151 head, v150 predecessor, v58 paused run, externally referenced v110,
v126, v132, v133 and v143 databases, two side branches, separate canaries and
all file bundles remain. A second dry run found zero candidates in this
lineage. Focused selection tests and Ruff passed; this is operational retention
proof, not live semantic qualification.
