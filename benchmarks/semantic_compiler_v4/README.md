# Semantic compiler v4

This benchmark versions semantic compiler v3 after the bounded live v4 review exposed one
operation-selection ambiguity and two evaluator-closure defects.

The product invariants remain unchanged:

- each State entry answers the smallest independently changing Object question;
- each atomic predicate has one canonical semantic locus, while other Objects remain references;
- operation choice follows change in the answer's meaning, not a change in wording;
- a revision is a complete current answer to the same question, including retained and newly
  established meaning.

SC10, SC15 and SC16 now admit bounded Legal-owned approval predicates when Evidence directly states
them. SC18 accepts ordinary inflections of `accept` without weakening owner or predicate identity.
SC16 still requires `SUPPORT` for Cedar's unchanged dependency and therefore continues to reject a
wording-only `REVISE`.

`identity`, `identity_any`, `semantic`, `support_mode`, `ideal_statement`, `optional_actions` and
`forbidden_actions` are evaluator-only metadata. They are never rendered into model requests.
Historical benchmark and receipt bytes remain immutable.
