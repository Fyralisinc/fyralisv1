# Batch 68: Investigation focus handle truncation

2026-09-29. V11 completed batch 67 in one call with exact 16/16 route
publication. Batch 68 stopped before its second model call. The saved first
response has one Investigation focus Object handle shortened by its final
character. The full handle was in the issued Object catalog. The host's
pre-admission Investigation lookup returned a generic unissued-focus error
without a row target, selecting a full proposal rewrite.

An isolated V12 replay corrected that focus with zero model calls and exposed
the same shortened handle in a State contextual link. No route published.
At initial-State binding, complete a one-character-short opaque Object handle
across Investigation focus, State contextual and Goal Object references only
if exactly one Object in the current issued catalog has that prefix.
Accepted creation references continue to use their exact source-qualified
mapping. For any other unissued reference, report its exact opening, State or
Goal row so the existing local reviewer can edit it; keep canonical admission
checks. Never use names, fuzzy similarity, unseen Objects or ambiguous
prefixes to infer identity.

Lifecycle: modify the initial-State binder and its focused tests; supersede
this avoidable model repair and generic Investigation focus feedback. Retire
no runtime path. No schema, migration, configuration, model setting,
persistence writer or public API changes. Preserve V11, failed V12 and all earlier
bundles, databases, prompts, responses and receipts. Prove the binder with
focused tests, merge to local main, then replay V11's saved first response on
an isolated database clone with zero new calls. Continue the frozen plan under
the one-call stop rule only if publication is exact.

Closeout: V13 revalidated the saved first proposal with zero model calls and
published the exact 15/15 batch-68 routes. It advanced to batch 69 under the
one-call stop rule. V11, V12 and the diagnostic clone remain preserved.
