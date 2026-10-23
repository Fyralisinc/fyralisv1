# Named-source repair live regression — 2026-09-21

Frozen before execution: one native session, unchanged fourth autonomously selected question,
gpt-5.6-sol/medium,900-second deadline, one provider invocation. Fresh isolated clone of the original
pre-adoption baseline; no new intake or audit findings supplied to the model. Current runtime
frozen separately, Learning prompt44 and Retrieval compiler v5. Source cutoffs retained; compiler
version rebound explicitly. Known-case regression, not an untouched discovery benchmark.

Assess the actual outcome, not only tool completion:
1. Independently retrieve the named sources and integrate later updates.
2. Explain retained data through regeneration cost and partner dependencies where warranted.
3. Recognize that automation can reverse shutdown unless desired state is changed.
4. Address the original alternative and material qualifiers; preserve unresolved uncertainty.

A useful partial result must not be called a full pass. No automatic repeat on failure. Preserve
all requests, responses, source results, usage and failures in the isolated run directory:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-named-source-live-20260921-01`.


## Result: deeper-insight gate failed

One session completed in approximately185 seconds, made three Searches and saved an investigation.
Completed replay used zero new model calls; all608 observed State versions remained unchanged.
Usage:589,957 input tokens (521,600 cached),4,146 output tokens. No second live attempt was made.

| Frozen criterion | Result |
|---|---|
| Named records and later updates | Partial: retrieved STR-4060 plan/comments but never the requested STR-4409 family. |
| Regeneration cost and partner dependencies | Failed: decisive second-issue records were not returned. |
| Automation can reverse shutdown | Failed: first-issue comments included the Terragrunt restart warning, but final reasoning did not develop it. The richer second-issue mechanism remained unavailable. |
| Original alternative and uncertainty | Partial: retained case-specific scope as the alternative, recognized repeated retrieval failure and saved an inquiry rather than promoting a weak belief. Full qualifier assessment was not demonstrated. |

The saved output explicitly strengthens deliberate reversibility using the raw STR-4060 plan, but
also says this raw-only fact cannot support publication without admitted State. It preserves that
lead in its reason while keeping the formal assessment on the original two State entries. This
shows the existing publication boundary; it does not prove that boundary caused the missed
connection or that loosening authority would solve the problem.

## Exact failure evidence

The new run used different natural forms from the fixed regression:

- “Retrieve Jira Issue 42905 / STR-4060, including … comments …”
- “Read the exact Jira Issue STR-4409 / Jira Issue 50446 snapshot and every comment …”
- “Return only source records whose source locator is jira://offline/STR-4409 or
  jira://offline/STR-4409/comment/*, excluding all other issues …”

None matches the exact-source detector's supported prefix grammar. The first broad Search happened
to find STR-4060. The two retries still returned STR-4060 and adjacent issues rather than STR-4409.
The model recognized the problem and consumed the remaining Search allowance trying to resolve it.
The earlier repair therefore fixed specific observed phrasings without making named-source intent
reliable for the live tool contract. Passing the known query was too narrow a regression guarantee.

This is not solely a retrieval failure: the returned STR-4060 closure already warned that a future
Terragrunt apply restores node minimums. Final reasoning did not explore that lead. The live result
supports improved uncertainty handling, not improved deep explanation.

Next repair should give the model a structured exact-source read (locator/key plus related comments)
in the existing authorized retrieval path, so identity is not inferred from a few English prefixes.
Validate its actual native tool use and keep the remaining reasoning miss as a separate criterion.
Do not count a wider regex or another successful saved-query replay as proof of live reliability.

## Records and lifecycle

This turn added only a frozen isolated qualification and this report; current/journey/learnings
record its failure. Runtime, prompts, schemas and production state were not modified during the
run. No decision/TODO change: the next repair is proposed, not implemented or explicitly deferred.
Private bundle includes exact prompt, frozen runtime, tool results, final output, replay and
`quality-verdict.json`. Prior successful component checks and failed live receipts remain intact.
