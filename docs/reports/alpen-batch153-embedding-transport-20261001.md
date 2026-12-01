# Alpen batch 153: transient State embedding request

V61 completed batch 152 in one model call (643.4 seconds) with zero repairs and
exact 12/12 route publication. Batch 153 stopped during initial State context
preparation, before a model call, repair, or route publication. All 12 routes
remain pending. Four embedding requests succeeded; the fifth, containing one
3,081-token Evidence query, failed after 0.94 seconds. The State cache boundary
replaced the provider exception with the generic `State embedding provider
unavailable`, so the saved run cannot distinguish an HTTP status from a network
failure. A direct request with the same Evidence text succeeded shortly after.
That supports a transient request failure; the exact original provider error
cannot be recovered from V61's receipt.

The OpenAI embedding transport supports an explicit `max_attempts=3` policy:
retry only network failures and HTTP 408/409/429/5xx, after one and two seconds.
Existing callers default to one attempt so their physical request budgets do
not silently change. Permanent HTTP errors and invalid responses still fail
immediately. A diagnostic sink receives safe start/completion events for every
physical attempt and can reject a request before it spends a call. The safe
provider error now survives the State boundary. Unknown exceptions retain only
their class name. All source text, credentials, and provider bodies stay out of
these diagnostics.

V61 and its worker remain frozen and paused. On an authorized continuation,
the new worker must opt into three attempts and use the start event to charge
its existing embedding call/token limits for each physical request. No
State ranking, authority, schema, migration, model or prompt behavior changes.
The generic masking of redacted provider failures is retired. Existing vectors,
failed bundles, databases and receipts are preserved. No compatibility path or
deferred cleanup is introduced.

Provider-free tests cover transient recovery, exhausted retries, permanent
HTTP errors, redaction, and unchanged request bytes. The direct successful
embedding probe verifies current provider availability, not the original
failure status or the new retry path. Live batch 153 remains a separate gate.
