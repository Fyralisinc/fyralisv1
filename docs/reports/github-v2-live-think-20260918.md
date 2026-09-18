# GitHub V2 required-code-context live Think — 2026-09-18

## Result

The project/change owner authorized one live Think batch over the same four private
`Fyralisinc/fyralisv1` Evidence items used by the V1 comparison, at exact commit
`a20340c4d6bced681b869a20950f3a5fc494cd6f`. The authorization required
`search_code_v2`, allowed external model egress and capped execution at five physical model calls.

The isolated V2 run completed one batch with two successful `gpt-5.6-sol` medium calls, two V2
code-search calls, no terminal failure, no retryable batch and one durable State effect. The first
model response entered the one permitted semantic repair because it did not name the Object State
target; the repaired response passed admission. All four route events were published and no work
remained.

This passes the bounded live provider-schema and required-tool behavior check for V2. It does not
prove retrieval-quality uplift, complete graph coverage, production operation or parity of V2's
durable audit record with V1.

## Frozen scope and receipts

- Tenant: `fyralisinc-live-qualification`
- Repository ID: `1353755231`
- Exact commit: `a20340c4d6bced681b869a20950f3a5fc494cd6f`
- Evidence: four items from two open pull requests
- Composition receipt SHA-256:
  `768a97ac1f207b2021c8c93f34a24daaee986adf14c6c53d261d4838b19bb2e3`
- Preflight receipt SHA-256:
  `21aa1d91e665a1222fb9f0a9ef8864903effa98f7f935447b59887fc03adfca7`
- V2 code-context use journal SHA-256:
  `e4134a3533909528ccf8d17a52e7fc1be136ac3ddd4772e1494edf69039b3e8d`
- Live Think receipt SHA-256:
  `23da7a3b6944803f9f6c7efb94f5d316ff19ef3211754fbb7f01aeeec2bc50e6`
- Authorized ceiling: five physical calls; actual use: two
- Estimated calls: 8,619 input/1,186 output tokens and 9,738 input/1,194 output tokens
- Batch result: one attempted, one completed, zero failed, zero retryable, zero remaining
- State result: one State effect with ten entry operations supported by the four authorized Evidence
  items

Protected receipts, the source-text-free use journal and the disposable database remain outside the
repository under `/home/sarthak/fyralis-github-live/`. Receipt and journal files are mode `0600`.

## Code-context behavior

Both provider attempts called `search_code_v2` once. Each call returned five excerpts totaling the
configured 30,000-character ceiling from one authorized Repository. The two calls produced distinct
request and result digests. The model could submit only turn-issued opaque Evidence handles and
questions; tenant, Repository, commit, branch, pull request, generation, path and result limit
remained trusted runtime decisions.

The resulting State retained the intended authority boundary. It recorded the two provider-backed
open-pull-request lifecycle facts and eight explicitly attributed summaries of the pull-request
author's reports. It did not promote code excerpts into canonical Evidence or claim that code
independently verified those reports. The V2 run produced more granular State than the earlier V1
run, but this unpaired observation cannot establish that V2 improved model quality.

The exact graph still reports the previously documented incomplete file
`src/fyralis/providers/codex_cli.py`: Python accepts the snapshot while the pinned Tree-sitter
grammar reports an error around its unusual parenthesized import indentation. This known limitation
does not affect the provider-schema result, but the graph remains correctly marked incomplete.

## Audit finding and next gate

The V2 journal contains two `github-code-context-use-v2` records with semantic-run identity,
provider attempt, tool-call ordinal, Repository/excerpt/character counts and request/result digests.
It contains no questions or source text. Unlike the V1 journal, however, it does not retain the
source-free per-excerpt Repository, commit, generation, path, line range and content digest. The
exact paths returned in this live run therefore cannot be audited later from the retained journal.

Provider compatibility has passed, but V1 must not be removed until V2 restores this provenance
parity, proves it provider-free and repeats a separately authorized bounded live receipt if live
proof is still required. Production activation, ongoing Think, GitHub writes and additional model
egress remain unauthorized.
