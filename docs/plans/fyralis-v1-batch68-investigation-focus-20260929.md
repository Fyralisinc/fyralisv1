# Batch 68: Investigation focus handle truncation

2026-09-29. V11 completed batch 67 in one call with exact 16/16 route
publication. Batch 68 stopped before its second model call. The saved first
response has one Investigation focus Object handle shortened by its final
character. The full handle was in the issued Object catalog. The host's
pre-admission Investigation lookup returned a generic unissued-focus error
without a row target, selecting a full proposal rewrite.

At initial-State binding, complete a one-character-short opaque Object handle
only if exactly one Object in the current issued catalog has that prefix.
Accepted creation references continue to use their exact source-qualified
mapping. For any other unissued focus, report the exact opening row so the
existing local reviewer can edit it; keep the usual canonical admission
checks. Never use names, fuzzy similarity, unseen Objects or ambiguous
prefixes to infer identity.

Lifecycle: modify the initial-State binder and its focused tests; supersede
this avoidable model repair and generic Investigation focus feedback. Retire
no runtime path. No schema, migration, configuration, model setting,
persistence writer or public API changes. Preserve V11 and all earlier
bundles, databases, prompts, responses and receipts. Prove the binder with
focused tests, merge to local main, then replay V11's saved first response on
an isolated database clone with zero new calls. Continue the frozen plan under
the one-call stop rule only if publication is exact.
