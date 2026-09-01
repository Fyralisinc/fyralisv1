# Object belief reconciliation v3 qualification policy

This extension keeps the frozen v2 E001-E020 semantic cases and checkpoint unchanged. It versions
two qualification rules learned from repeated live evidence:

1. Read broadly but write narrowly. A reconciliation turn may see the full basis Evidence of its
   visible active beliefs and one hop of externally owned active episodic beliefs grounded in a
   directly affected Object. External beliefs are close-only. Recall does not recurse and does not
   use semantic search, embeddings, arbitrary history, or another model call.
2. Grade hard current understanding separately from a harmless equivalent support edge. E018 may
   add independent support to Orion's already-active operational-health belief while also creating
   the required tentative Nimbus dependency. That support edge changes no belief wording, owner,
   lifecycle, currentness, or active-belief count and is retained as a diagnostic rather than a
   qualification failure.

All other v2 failures remain hard failures. In particular, wrong owner, missing current meaning,
obsolete active meaning, missing closure, duplicate active meaning, wrong lifecycle, invented
meaning, unsafe access, invalid basis, protocol failure, and incomplete trigger accounting fail the
gate.

The v2 benchmark, every prior receipt, and the direct-write production selector remain unchanged.
This package is a qualification policy over v2, not a rewritten gold history.
