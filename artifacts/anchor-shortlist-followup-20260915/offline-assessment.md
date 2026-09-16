# Offline candidate recall comparison

Read-only experiment against the immutable rollback initial turn and **100 exact captured State versions** fetched from the recovery clone. Every statement and version ID matched the captured turn; no provider calls, runtime edits, or database writes. Target identity is consulted only after candidate selection, for evaluation. Scripts and JSON preserve inputs, row-level grounded links, ranks and alternatives.

## Findings

| Strategy | S062 Anchor | J026 Anchor | T027 Anchor |
|---|---:|---:|---:|
| Existing lexical top seven | absent | absent | absent |
| Source-grounded-name reference, indirect owner quota two | absent | absent | rank four, misses quota |
| Equal +5 for owner OR stored entry link | rank 36 | rank 39 | rank 14, misses seven |
| Stored-link indirect quota one/two, existing lexical ranking | absent | absent | rank four, misses quota |
| Stored-link specificity, then lexical, quota one OR two | absent | absent | rank one, selected |

S062 and J026 do not ground Harbor, so neither provides a stored-link overlap with the Anchor entry. T027 does. This is why adding more rank weight to existing lexical overlap alone is insufficient.

Specificity is shared source-grounded links divided by all non-owner links in the current entry; only non-source-owned entries with a real shared link qualify. The source's own owner is excluded from the denominator. Existing lexical score breaks equal specificity; permanent entry ID breaks remaining ties. No ticket text, owner name, kind, gold ID, or special synonym determines that calculation.

T027 top indirect candidates by specificity:

1. Anchor acceptance/dependency: 1/1, lexical score 6.
2. Zoe rollback operations: 2/2, score 4.
3. Company console keyboard dependency: 2/2, score 3.
4. Jonah Harbor sponsorship: 1/1, score 1.

The latter two demonstrate that a graph link is relevance, not a semantic update requirement. Review may legitimately retain them. Broad company badge 4/5, Lens capture-pinning 3/5, Hana July acceptance 1/3, and Loom experiment applicability 1/8 no longer bury the narrow dependency. `affected_existing` alone cannot distinguish Anchor from Lens/Hana.

Both specificity quota one and two select Anchor in this captured case. This evidence does not establish that two is globally optimal. Keep the existing total of seven and protect exact-ticket/proposed-target obligations when composing a production shortlist; this offline source-only comparison is not a proof of that merge logic.

## Controls and limits

- A candidate without overlap to the source-grounded object set cannot enter the reserved lane, regardless of body words or names. Sara's unrelated task is therefore not promoted through a Harbor link.
- S062/J026 provide a negative applicability control: they do not magically acquire Harbor links or select Anchor.
- The source owner itself is excluded from the indirect lane; diversity prevents multiple reservations for the same owner.
- Narrow but unrelated-to-the-specific-event dependencies can still be nominated (e.g. sponsorship). This is a bounded review prompt, never a truth or mutation validator.
- The experimental name-matching/question/kind variants are **not recommended for runtime**. Question-scope non-person matching happened to select Anchor but adds a new heuristic despite real graph links being available.
- No stemming, TF-IDF model, embeddings, or lexical synonyms were added or tested. They would not repair the lost existing relation projection.
- Stored-link restoration is the direct information-loss fix. Specificity supplies a bounded way to use that information; this single captured case remains insufficient for broad quality guarantees.
