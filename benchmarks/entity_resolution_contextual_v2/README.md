# Entity-resolution contextual qualification v2

This is the separately versioned, provider-free ER5 qualification corpus. Its cases were manually
adjudicated and held out from the aggregate observations used to fit contextual calibration v2.
Runtime projections omit expected dispositions, selected Objects and match labels.

The corpus covers positive abbreviated-person links, insufficient independent support, no context,
homonyms, a plausible wrong candidate, an authoritative conflict, no candidate, inaccessible
support and input-order permutations. A passing result qualifies only scorer v2 and its exact
calibration/policy digests for `generic-document` / `person`, subject to two independent Evidence
roots and at least 500,000 ppm context overlap.

Passing this provider-free gate does not authorize production traffic, provisional creation, broad
source/type activation or a live-model quality claim. Removing the activation rule is the exact-only
rollback path.
