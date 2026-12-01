# Ashby native V1 provider-free fixture

`jobs_terminal.json` uses the published `job.list` success example from
<https://developers.ashbyhq.com/reference/joblist>, consulted 2026-11-06. IDs and content are the
provider's documentation example, not a tenant capture. The fixture proves the admitted unexpanded
Job shape only. Parameterized tests extend it with documented custom-field values and optional
author records and prove exact custody/replay preservation. Related-object expansions remain
unsupported and unrequested.

The active documented API version is pinned to `2026-01-01`. See the source-local native plan for
pagination/error/webhook references, exact coverage and live/integration gates.
