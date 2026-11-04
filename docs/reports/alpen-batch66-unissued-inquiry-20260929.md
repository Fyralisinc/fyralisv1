# Alpen batch 66: unissued inquiry decision

2026-09-29. V09 completed batches 59–65 with exact route publication. Batch
66's first call took 298.930 provider seconds and reported 637,905 input
tokens (557,952 cached) and 7,899 output tokens. The one-call guard stopped
before repair. The preserved V09 batch and its 17 routes remain retryable.
No model answer quality was reviewed.

The saved host feedback was `joint_response_invalid` with the generic error
`provider referenced an unissued opaque handle` and no target. A disposable
clone replay located the failure at
`/response/investigation_decisions/0/investigation`: the final request had
zero activated inquiries. The handle appeared only in the model's final
proposal, not in its issued request or tool results. The row's `keep_open`
action had no valid inquiry to update. The same proposal contained an
independent Investigation opening, which remains subject to normal admission.

The native parser now ignores only an unissued `keep_open` row when no inquiry
is activated. An unissued close/reject decision, or an invalid reference while
inquiries are active, receives an exact row error. The local reviewer can
replace that row with an issued target or delete it; all siblings remain
frozen and the complete proposal is revalidated. The host does not invent an
inquiry mapping. The prompt still allows later tool-issued inquiries because
its schema is frozen before tool use.

The two focused provider test files passed (32 tests) with plugin autoload
disabled; scoped Ruff passed. A separate clone of the preserved V09 database
replayed the saved first proposal under the fixed code, with model transport
disabled. Batch 66 completed with zero new calls and exact 17/17 route
publication. This is mechanical admission proof, not semantic answer review.

The failed V09 bundle and database, the diagnostic clones and prior V04–V08
receipts are preserved. No migration, persistent contract, configuration,
public API or routing change was needed.
