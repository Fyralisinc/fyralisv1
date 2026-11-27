### 2026-11-26 — Recheck native authority before each physical session contact

Review found a real current boundary gap: native guard SHARE locks retain generation/resource
fences, but its clock check ran only around credentials. Login could cross lease expiry before GET.
Modify only SAP read_page/acquisition: inject the existing yielded native check around credential
resolution (outside generic resolver exception masking) and immediately before Login, GET and
Logout. Count only attempted contacts after admission. Original native/GET failure remains intact;
a refused Logout after a valid GET returns exact adapter bytes plus cleanup uncertainty and2contacts,
but expired native preparation/custody still rejects. No unauthorized cleanup, expiry bypass,
additional contact, retry, shared-native change or successful expired-custody claim is permitted.
The pre-custody bytes/session may need explicit operator correction and successor acquisition.
Controlled three-boundary native witnesses must deny0/1/2 contacts and prove corrected successor
completion. Valid-lease Logout503 custody/replay remains a separate positive path. qualification-v1
is retained functional evidence; this finding invalidates its per-contact-authority qualification
until the final exact-source named gate passes.

Catalog follow-through also found three obsolete225partition assertions after adding4SAP topics.
The current closed79topic×3partition profile is237; retain exact topic/partition sets, only-failed-
partition retry and first native Produce proof. Broker errorcode75 and existing75s startup deadline
are unrelated and remain unchanged. No workload, partition count, timeout or numeric target changes.
