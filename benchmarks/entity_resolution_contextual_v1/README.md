# Entity-resolution contextual shadow fixture v1

This provider-free fixture freezes the M7 scorer/calibration/policy plumbing. It contains synthetic,
aggregate binary calibration observations across six raw-score bands and source/Object-kind policy
thresholds. It proves deterministic integer feature scoring, monotonic offline calibration, stable
policy digests and replayable shadow comparisons.

It is not production data, a live-model evaluation or ER5 contextual-link qualification. Its
thresholds may produce `contextual_link_recommended` only inside immutable shadow receipts; they
cannot write a binding or Object. M8 must add and pass a separately adjudicated positive, homonym,
identifier-conflict and no-match pair evaluation before any contextual recommendation can become a
canonical link.

Files:

- `calibration.json`: aggregate training observations and the expected fitted isotonic model;
- `policy.json`: exact source-profile/Object-kind shadow policy; and
- `manifest.json`: byte hashes and expected scorer/calibration/policy digests.
