# Shared grammatical reference repair

Shared exact_grounding_matches no longer treats it/its alone as unresolved Objects. Exact registered names and person/ambiguous pronouns retain their checks; no identity or binding is inferred. Removed State-only it/its bypass. Investigation seed authority includes already-issued native author IDs, like State admission. Generic Memory identity policy is otherwise preserved.

Consumer audit: ObjectRegistry.ground is the only caller of shared exact matching; its outputs feed generic Memory, State and investigation admission. No duplicate reference regex remains in active runtime. Prior State-specific exception retired. No schema, migration, flags or compatibility paths. Semantic versions updated.

140 tests exercised across objects, investigations, runtime, State language and prompts:137 passed after fixture updates; the3 remaining failures were stale expected diagnostic strings and all3 passed on focused rerun. Repair tests now use unresolved person/plural references rather than grammatical it/its. Five original failed S080 responses all pass read-only trusted admission; removing native-author identity causes the expected person-authorization rejection. Ruff, focused strict mypy, architecture, contracts and diff checks pass. This demonstrates mechanical admission, not semantic entailment of every proposed question.

Original receipts/databases preserved. Resume in new database clone after committed188; skip proven completed184-188 and reopen only failed S080. Four semantic repairs and timeout retry policy retained. No provider calls for testing.
