# Jira owner-sandbox canary v1 — 2026-09-08

## Claim

The temporary Jira Cloud trial lane completed one authorized owner-sandbox canary from live
read-only Project discovery through sealed raw custody, deterministic normalization, canonical
Evidence import, exact Object grounding, fail-closed Think preflight, and one provider-free
scripted Think batch.

This qualifies only the small disposable sandbox shape described below. It does not qualify live
model behavior, full-corpus Think, production Jira authorization, OAuth, continuous synchronization,
revocation, deletion inference, production transport, recovery, throughput, or customer data.

## Authority and scope

- Requesting project/change owner: Sarthak Sharma.
- Authorized action: read issues and comments from only `ATL` and `OPS` on the disposable owner Jira
  site and store them in local trial artifacts.
- Explicitly not authorized: model egress or live Think.
- Site: `sarthaaksharma.atlassian.net`.
- Selected immutable Project IDs: `10003` (`ATL`) and `10002` (`OPS`).
- Excluded visible Project: `10000` (`SAM1`).
- Tenant: `tenant-sarthak-jira-sandbox`.
- Credential: hidden entry in the encrypted local vault; no token value was logged or recorded.

## Execution result

| Stage | Result |
| --- | --- |
| Account and Project discovery | Passed against the live sandbox |
| Exact-ID disabled configuration and activation | Passed; only `10002` and `10003` selected |
| Raw issue/comment capture and seal | Passed; 23 resources |
| First normalization attempt | Stopped before seal on provider `author: null` |
| Provider-shape correction | Tests first; null-author content preserved without actor invention |
| Resumed normalization and seal | Passed; 81 observations, 0 skips, 0 truncations |
| Canonical import | Passed; 81 Evidence and 81 pending routes |
| Exact grounding | Passed; 23 Objects and 183 bindings |
| Think preflight | Passed; 9 deterministic batches and 45-call full ceiling |
| Provider-free Think | Exactly 1 batch passed; 0 external calls and 0 State effects |

The 81 observations comprise 20 issue snapshots and 61 comments. Jira returned `author: null` for
all 60 CSV-imported comments and a normal immutable account author for the one manually written
comment. Import produced 2 Project Objects, 20 issue Objects and 1 Person Object. Every Evidence
item received exactly one Project and one issue binding. The 21 actor bindings are the 20 issue
reporters plus the manually authored comment; no anonymous comment received an actor binding.

The preflight froze eight batches of 10 Evidence and one final batch of 1. Its full ceiling is 45
physical model calls and 675,000 estimated input tokens. The one provider-free batch processed 10
Evidence, rendered 31,806 prompt characters, estimated 7,952 input tokens, published 10 routes,
left 71 pending, made zero external calls and wrote zero State entries/effects. Eight planned
batches intentionally remain unexecuted.

## Artifact commitments

All artifacts are mode `0600` outside the repository under `/home/sarthak/fyralis-jira-trial`.

| Artifact | SHA-256 |
| --- | --- |
| Capture manifest | `e497cab7cdd4e87408cc598d06c582af7f6240a704e3b8790686c356bdcfeeba` |
| Normalized manifest | `301b126f920827e8868a08fd9c791eb9293355fb2013ff6225f276787f817f96` |
| Normalized V2 spool | `bbd2e07b68e7abbb16fa01a4224e4de16db8a9e3975508b82d14f58ce57e79bf` |
| Canonical import receipt | `d87758f70dbdc539866ea6a79184b4d678b630d14ab8a09f5d3813faff53c92a` |
| Think preflight | `b88cac4f34b358ec837a34a7a44a6dbe2fcf86b810685328aa48bb28225b3f06` |
| Scripted Think receipt | `249b62c91c95b6f444bf03865bdaf1ac94354484641f17a9bd5b125310767dc9` |

## Validation and limitations

The null-author correction passed 116 provider-free Jira tests with one existing skip, 12 Jira
PostgreSQL import/Think tests, strict mypy over 185 source files, architecture checks, the reviewed
public-contract snapshot, Ruff lint and formatting. The disposable regression database was removed.
A supplemental strict-mypy command over test modules was non-green with 34 existing test-helper
typing errors and is not claimed as a pass.

Two exploratory read-only SQL diagnostics used obsolete guessed table/column names and failed after
the underlying import/Think commands had already succeeded. Correct queries then proved 2 Project,
20 issue and 1 Person Objects; zero State effects/entries; and route counts `published=10`,
`pending=71`. These diagnostic mistakes did not mutate product data.

The corpus is too small to exercise live issue pagination, and no issue exceeds one comment page.
The provider-free JIRA-T5 rehearsal—not this live canary—covers pagination faults, retries, restart
and scale. The next owner-sandbox gate is the already-generated 1,000-issue/10,220-comment load,
including one 120-comment issue per Project, followed by a new sealed capture generation. No live
model run is implied.
