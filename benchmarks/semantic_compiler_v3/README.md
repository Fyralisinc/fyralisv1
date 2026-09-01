# Semantic compiler v3

This benchmark versions the product-facing semantic checks after the v3 live run exposed two
general gaps: one atomic relation could be mirrored under several participants, and a structurally
correct revision could lose still-current predecessor meaning.

The cases test three product invariants:

- each State entry answers the smallest independently changing Object question;
- each atomic predicate has one canonical semantic locus, while other Objects remain references;
- a revision is a complete current answer to the same question, including retained and newly
  established meaning.

SC01 no longer treats a broad execution label as permission to revise an unchanged workflow phase.
SC17 checks partial revision of one composite answer, and SC18 proves that canonical relation
ownership still permits two entries when Evidence states two distinct predicates about two Objects.

`identity`, `identity_any`, `semantic`, `support_mode`, `ideal_statement`, `optional_actions` and
`forbidden_actions` are evaluator-only metadata. They are never rendered into model requests.
Historical benchmark and receipt bytes remain immutable.
