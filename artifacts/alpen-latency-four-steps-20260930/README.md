# Provider-free four-step latency proof

Baseline commit: 87dc0c5a102b865924464a23563fe8696c880b99. Candidate: source commit
containing this artifact. V29/V30 original databases and receipts are preserved.
Scripts use read-only PostgreSQL and reject provider stage calls. They select saved
request/context metadata, never model responses. Bootstrap is outside the timer;
fresh authorization, preparation and operation delivery projection are included.

From either source checkout, set PYTHONPATH=src:. and use the isolated checkout's
`.venv/bin/python`. Use the prior profile_state.py under
artifacts/alpen-retrieval-latency-20260929 for State preparation. The new
profile_goal_operation.py takes the same BUNDLE ORDINAL OUTPUT_JSON arguments and
compares one owner-scoped Goal page plus its refreshed turn. It handles the old
two-value and new prepared-result runtime APIs only inside this proof script.
Shared baseline bootstrap caches are /tmp/alpen-profile-context-109.json and -116.json.

profile_native_packet.py accepts saved call-1-request.json paths. It counts JSON
characters, proves exact restoration of input defaults, and uses a synthetic output
fixture to prove fixed-field expansion. It never reads a response file.

measurements.json holds timings, SQL counts and complete projection digests.
packet-sizes.json holds input character counts and equal-meaning synthetic output.
Samples include ordinary local timing variation and are not an SLA. Live whole-batch
latency, semantic quality and actual batching behavior are separate unmeasured gates.
