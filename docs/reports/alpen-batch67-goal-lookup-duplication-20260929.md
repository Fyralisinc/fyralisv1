# Alpen batch 67: Goal lookup delivery

V10 reached the 600-second limit on its first batch-67 model call. The saved
diagnostics show one completed Search and five completed Goal lookups by
second 157, followed by no recorded provider progress for roughly 443 seconds.
No final response or usage was reported. The preserved V10 database has 66
complete batches and 16/16 batch-67 routes pending. No repair call ran.

The Goal tool sent each requested page and a cumulative `context_delta`
containing earlier Goal lookup pages. Those five cumulative fields added about
337 KB of repeated content. The response projection now omits only
`goal_lookup_results`; it still returns the direct page, cursor, completion
flag and other context updates. Host lookup records and receipts remain intact.
The exact cause of the remaining provider silence cannot be established from
the saved diagnostics, so this change is a measured context reduction, not a
claim that the timeout is fully explained.

Focused verification: `tests/providers/test_codex_search_mcp.py` passed 13
tests with four unrelated cases deselected; scoped Ruff and `git diff --check`
passed. The full file has one pre-existing stale test that sends integer focus
IDs rejected by the current MCP/Pydantic contract. No answer content was
reviewed. V10 and all earlier bundles, databases and receipts remain saved.

The change modifies one MCP response projection and one existing regression
test. It removes the repeated model-visible history from this tool. It adds no
schema, migration, configuration, compatibility path or deferred cleanup.
