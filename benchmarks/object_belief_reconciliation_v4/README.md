# Object belief reconciliation v4 qualification policy

This extension preserves the frozen v2 E001-E020 cases and v3's hard-semantic acceptance rule. It
narrows v3 recall after v3's live gate failed: always exposing every direct belief's historical
basis encouraged the model to re-expand obsolete details from otherwise-correct compressed State.

V4 therefore keeps direct Object context unchanged. It adds context only when the existing one-hop
lookup surfaces an externally owned active episodic belief that is grounded in a directly affected
Object. That external belief is visible with `referenced_close_only` authority, and only that
belief's basis Evidence is included so the model can decide whether the new trigger ends it.

This is a single hop with no recursion, semantic search, embeddings, arbitrary history, second model
call, or new persistence. The only accepted soft diagnostic remains E018's equivalent independent
support edge. Every v2 hard semantic and safety failure remains disqualifying.
