# State-first assimilation context

Authorized 2026-09-09 after the checkpoint183 failure: prioritize State, retrieve Evidence selectively, raise recall budget to200.

Lifecycle: modify initial non-question context preparation to expose State without eagerly hydrating discovered history or all affected-entry support. Remove the exhaustive affected-State recall helper. Modify related-entry review eligibility to require the same source overlap as direct entries; remove related-owner hard-required presentation pinning. Preserve relationship discovery, State/provenance storage, source-linked correction reviews, explicit Search and its historical Evidence hydration, question answering, admission grounding, atomicity, and original run receipts. Raise the existing historical recall count budget to200; keep character bounds. Add regression coverage and version prompt/protocol/default/public snapshot. No schemas, migrations, configuration flags, workers or compatibility path. No live restart in this change.

State is orientation, not independent Evidence. New Evidence can warrant an update without ritual review of unrelated State. Explicit Search retrieves missing source details when needed. Retain original validation exception detail in initial hydration failures.
