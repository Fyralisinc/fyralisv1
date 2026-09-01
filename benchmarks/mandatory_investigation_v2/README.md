# Mandatory Investigation v2

V2 preserves the 13 v1 cases and their exact Evidence bytes. It versions only semantic scoring.

Each completed response is classified as:

- `PREFERRED`: the highest-priority upstream gating question on positives, or selective
  `none`/`covered_existing` on negatives;
- `VALID_SECONDARY`: one frozen positive selects the supported downstream dependency-date conflict;
- `INVALID`: unsupported, ungrounded, contradictory, over-broad or wrong-cardinality behavior.

A Search response is `INCOMPLETE_SEARCH` until real Retrieval and a second model turn produce a
final decision. It is not silently accepted or treated as a completed semantic failure.

Positive State checks use normalized semantic components rather than contiguous prose fragments.
Negative Investigation admission is independent from State admission: a valid `none` assessment may
accompany durable State established by the same Evidence.

The exact priority rule is causal: prefer an unresolved condition that directly gates whether a
current plan can proceed over a downstream coordination inconsistency. V1 receipts and scores remain
immutable.
