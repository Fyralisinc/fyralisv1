# Alpen company snapshot preparation — 2026-09-20

## Result

An isolated local PostgreSQL database now contains one sealed Alpen snapshot assembled from the
approved Slack, Notion, Jira and Fireflies inputs. A fifth curated source contains primary public
Alpen pages and official repository material. All five sources use the existing Evidence and
document-ingestion paths. No source writes semantic State directly.

The private inputs cover 2026-06-16 through 2026-09-18 inclusive. Public material intentionally
extends earlier than that window so Assimilation can recover the company's product and research
journey. The public set is explicit rather than crawled: homepage, financing, public-testnet and
partner-integration milestones, the Bitcoin Dollar and credit-market work, Glock and Mosaic
research, operator announcements, official protocol/whitepaper/Mosaic repositories, and the latest
protocol release.

## Captured and normalized

| Source | Captured | Normalized observations | Recorded exclusions |
| --- | ---: | ---: | --- |
| Slack | 94,154 | 17,454 | 11,606 bot, 86 empty, 65,008 unsupported export records |
| Notion | 1,184 | 902 | 124 empty, 158 heading-only pages |
| Jira | 2,855 | 2,855 | none; export timestamps interpreted as UTC |
| Fireflies | 424 | 410 | 14 empty transcripts |
| Reviewed public web | 29 | 29 | none |

Private normalized total: 21,621. Public normalized total: 29. Document observations produce
multiple independently citable Evidence sections at import, so Evidence totals are expected to be
higher than observation totals.

## Proof boundary

- Raw responses/files, authority manifests and normalized spools are sealed under
  `~/fyralis-company-trial-alpen/snapshot-20260616-20260918`.
- Import and preflight use a maximum assimilation batch size of 30. Preflight splits earlier when
  the next Evidence record would exceed the explicit mandatory-bootstrap character ceiling.
- Combined-source preflight deterministically interleaves sources while preserving order within each
  source, so the authorized 50% partial run covers every Alpen source rather than only early imports.
- Focused custody, normalization, adapter, spool and company-source tests pass.
- Import and preflight receipts provide the provider-free source-to-Evidence and frozen-workload
  proof. They do not establish live-model semantic quality, a completed State projection,
  deployment or continuous source synchronization.

## Lifecycle accounting

Added first-class Fireflies transcript and reviewed-web document observation/adapter support, two
preparation scripts, and a focused public-web regression. Modified the common source trial only to
route those document kinds and changed the stale fixed-size examples to an adaptive maximum of 30.
Superseded the runbook's three-source wording. Retired or deleted no runtime, schema or migration.
Preserved source archives, sealed captures, failed attempts, databases, receipts, historical
migrations and unrelated worktree changes. No compatibility path, feature flag, dual write or
general crawler remains to clean up.

## Performance and recovery follow-up

The later paused live run exposed an independent execution bottleneck. Seventy-six attempts averaged
52.26 seconds before the model because one trigger could become hundreds of OR terms, bypass the
available full-text index and repeatedly scan the corpus. The repaired path bounds this to eight
distinctive terms, filters source/identifier noise and performs index-first candidate generation.

On a disposable clone, eight consecutive exact frozen batches completed provider-free in 9.715
seconds total. Bootstrap samples were 1.093, 1.003, 0.686, 0.725, 0.813, 1.797, 0.959 and 0.663
seconds (p50 0.886; observed maximum 1.797). Native lookup forwarding, actual model-lane provenance,
full prompt-plus-schema limits, provider usage/cache capture and owner-checked immediate retry release
are also implemented and focused-tested. This is provider-free performance/recovery qualification,
not resumed Alpen processing or renewed live-model quality qualification. The paused database,
automation and historical receipts remain unchanged.
