# Alpen batch 152: Goal support handle JSON decoding

V60 completed batch 151 with zero new model calls and exact 16/16 route
publication, then stopped at batch 152 inside its first model call. The model
made Search, Object, identity, and Goal lookups, followed by an Evidence range
read. The host rejected that read as `evidence_read_unavailable`; zero repair
calls ran and 0/12 routes published. V60 and all earlier bundles, databases,
and receipts remain preserved. No batch-152 proposal was saved.

The saved tool diagnostic identifies the failure before Evidence hydration:
`RunHandle.model_validate` received a serialized Goal `basis_evidence` handle
whose `kind` field was the JSON string `"evidence"`. The `RunHandle` contract
uses a strict enum for Python objects, so the Python-mode parser rejected the
string. The failure occurs while scanning Goal lookup results and can poison a
later Evidence read even when its requested handle was separately issued.
This is a host representation error, not an access denial or a model citation
mistake.

Goal lookup results are JSON dictionaries. Decode their nested handle through
`RunHandle.model_validate_json` so the same strict contract interprets the
declared JSON representation correctly. Keep the issued-handle membership,
frozen snapshot, fresh access checks, and hydration unchanged. No schema,
migration, persistence, configuration, model setting, dual path, or new
abstraction is needed. The obsolete Python-mode decode at this boundary is
retired. Historical failed bundles are preserved.

The prior Goal support test exercised typed handles in `turn.goals`, so it
never entered the serialized `goal_lookup_results` loop. A new integration
test performs a Goal lookup, confirms its support handle is serialized JSON,
then reads both a separately issued trigger and a Goal support. This fails at
the old boundary and passes with JSON-mode decoding. The 514-test assimilation
gate passed with typing, architecture, and contract checks; scoped lint and
format pass. V61 later completed batch 152 in one call and exact 12/12 route
publication. The previous 16-route count in this report was a transcription
error; V59, V60, and V61 frozen manifests each show 12 batch-152 routes.
