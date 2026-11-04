# Issued belief owner normalization

2026-09-29. Alpen V07 batch 52 stopped after one physical model call and before
a repair call. Its only saved rejection was `joint_response_invalid`: one issued
belief decision appeared under a different Object row. The request itself
already identified the belief's unique owner, but the parser raised a bare
error and the joint runner selected complete proposal regeneration. The native
schema uses a global handle set because Search can expand the issued context.

## Smallest executable correction

Before parsing State effects, group duplicate Object rows and route each
*issued* belief decision or removal to the owner fixed by its issued handle.
Keep the decision, answer, citations and other rows unchanged. Unknown handles
remain errors. The normal parser then checks Object authority, write scope,
duplicate belief decisions, required review, Evidence and canonical admission.
This changes transport grouping only; it cannot establish semantic quality.

## Lifecycle

- Add: focused tests for unaffected/current decisions, removals and duplicate
  rejection; a versioned V08 saved-response replay receipt.
- Modify: the native belief parser and current position, journey, decision and
  qualification records.
- Supersede: the full repair request caused solely by a misplaced issued belief
  row. Retire the corresponding wrong-owner parser rejection for issued rows.
- Preserve: unknown-handle, duplicate, write-scope and canonical guards;
  durable v26 policy ID; V04–V07 failed bundles and databases; frozen batch
  membership and one-call stop rule.
- No schema, migration, public API, configuration, persistence writer,
  compatibility path or feature flag changes.

Gate: focused provider tests, scoped lint and a zero-model-call replay of the
saved batch-52 first response on an isolated clone with exact route
publication. Live-model answer quality remains outside this mechanical gate.
