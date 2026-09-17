# GitHub Think code-context A/B v2 — 2026-09-17

## Result

The GitHub signal-semantics blocker is fixed, and the complete graph-assisted execution path now
works in one sanitized live-model session. The required-context candidate called `search_code` once,
received seven exact-commit excerpts from `src/retry.py` and `src/checkpoint.py`, completed without
repair, and persisted only Evidence-grounded State. Code remained noncanonical and was not used as
an operation basis.

This is a **positive operational result and a useful preliminary quality signal**, not a statistically
conclusive model-quality win. The ordinary optional candidate skipped `search_code` even when the
sanitized Evidence named unresolved implementation questions. The retained graph-assisted result
therefore used an explicit evaluation-only required-context switch. That proves what the model does
when it actually receives graph context; it does not prove that default model discretion invokes the
tool reliably or that one stochastic candidate/control pair generalizes to company data.

## Frozen retained comparison

- Data: eight Evidence items derived from five sanitized GitHub objects under `github-work-v2`:
  five attributed authored records plus issue lifecycle, pull-request lifecycle and submitted-review
  disposition provider facts.
- Code: one exact synthetic commit, `7805c944c62a8e92574a22db6a5cee524e007ae2`, containing
  `src/checkpoint.py`, `src/retry.py` and a README.
- Graph: deterministic Level-1 Tree-sitter generation; three files selected and two parsed.
- Model: `gpt-5.6-sol`, medium reasoning.
- Think: one equal eight-Evidence batch, prompt v52/protocol v34, separate disposable PostgreSQL
  databases.
- Control: Evidence/Memory only.
- Candidate: the same inputs plus trusted exact-commit `search_code`, with one evaluation-only
  requirement to use it before finalization.
- Provider data: sanitized synthetic content only; no customer/private data and no GitHub write.

## Observed comparison

| Measure | Evidence-only control | Required code-context candidate |
| --- | ---: | ---: |
| External model calls | 1 | 1 |
| Repairs/retries | 0 | 0 |
| `search_code` calls | 0 | 1 |
| Exact-commit excerpts | 0 | 7 |
| Excerpt characters | 0 | 1,721 |
| Paths represented | 0 | 2 |
| Persisted active State entries | 2 | 6 |
| Completed batches | 1 | 1 |

The control retained two attributed reports: checkpoint loss after restart and the reported need for
restart-path generation fencing. The candidate retained those relevant ideas while also recording
all three narrow provider facts, the PR's attributed retry-policy claim and a qualified unresolved
checkpoint-fencing assessment.

The retrieved source shows that retry attempts and jitter are bounded and the resulting delay is
capped. It also shows that `resume` checks generation equality, while `advance_checkpoint` accepts no
generation and advances solely from an `accepted` flag. The candidate did **not** turn either code
observation into an unsupported governing fact. Instead it kept the implementation assessment
unresolved and based the State entry on issued PR/comment Evidence. That is the intended
Evidence-versus-context boundary: code can prevent an overconfident interpretation without becoming
canonical truth by itself.

The candidate's broader coverage cannot be attributed solely to code from one stochastic pair; the
model also selected more provider facts. A repeated blinded corpus would be needed for a causal
quality claim.

## Failed attempts retained as evidence

Two earlier GH-K5 pairs each used one call per arm and completed admission but produced no code-tool
receipt. The first used the original wording; the second made the implementation question explicit.
Those attempts demonstrate that exposing a tool and adding ordinary prompt guidance do not guarantee
natural uptake. Across GH-K5, five external calls were consumed in total: two in the first pair, two
in the optional code-dependent pair and one in the retained required-context candidate.

## Receipt identities

- Sanitized qualification: `70282f6e4c432ba631cc37982a32d5685743cca01b92c59488592230ca558c53`
- Control live receipt: `83488d9e22cef7ceef007e6fc54e63d1ca59595bd7d1787bd8b9e4cc737a18b9`
- Candidate live receipt: `30d48cac9d28e78c19d399965fa9168ed5fb09a4981fe60089fa1c9eb87871f5`
- Candidate code-context journal: `f5bd119c0e81b388ef50eb569ea16d8d20e758bcac4c9d1bfc0567fb65d8c379`

The protected artifacts remain outside the repository under
`/home/sarthak/fyralis-github-ablation/gh-k5-v2/`. The journal is source-text-free and records exact
Repository, commit, generation, path, line range and content-digest provenance.

## Claim boundary

This result proves sanitized one-Repository graph-assisted Think execution and fail-closed required
tool use. It does not prove default tool-selection quality, repeated model-quality uplift, private or
company-data behavior, multi-Repository selection, complete Rust/Go cross-file semantics, precise
call/impact analysis, production transport, deployment or activation.
