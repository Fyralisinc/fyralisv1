# Localized State proposal repair — 2026-09-24

The current staging tool can amend a State belief, but Goal and Investigation
rejections ask for a complete envelope, and malformed response fields can be
rejected before a repair digest exists. A model can therefore repeat a large
proposal instead of changing the affected row. The core gate is one rejected
proposal followed by a small edit, canonical revalidation, and the same final
publication authority as a fresh proposal.

Lifecycle: modify the existing State review session and unpublished draft editor
to accept bounded, digest-checked path replacements anywhere within the response
or historical source-review rows. Preserve the legacy belief amendment shape for
saved conversations. Change validation feedback and tool guidance to name local
edits; retain one complete first submission, full canonical validation after
every edit, context-bound digests, commit-time authorization, and recovery.
Supersede same-session complete restaging after rejection; permit restaging only
when recovering a saved pending proposal or when no proposal is pending. Add
focused direct-tool and MCP tests for State, Goal, Investigation, malformed
fields, stale digests, recovery and rejection without publication. No schema,
migration, model, provider transport, configuration flag or live run changes.
Preserve all failed Alpen receipts and the paused v114 database.

The feature is mechanically complete when each captured rejection class can be
corrected with a path edit and unrelated proposal rows remain byte-for-byte
unchanged. A live frozen case must separately show that the model uses the edit
path, retains semantic quality, and reduces repair calls and whole-batch time.

Implementation closeout: path edits cover individual response/source-review
fields and, if that branch itself has the wrong type, its root. They cannot
rewrite identity decisions; identity must be applied through its issued tool.
Malformed submissions with no response or source-review envelope still receive
the existing actionable envelope error because there is no proposal branch to
patch. The full proposal is revalidated after each edit and only a settled
digest can finalize; a pending rejection also blocks finalization of an older
accepted draft. Focused provider-free tests cover Goal plus Investigation
in one repair, State, malformed fields, stale digests, same-session restage
refusal, accepted-draft edits and saved-draft recovery. No live call was made;
the paused Alpen run and historical receipts remain unchanged.

Adjacent verification: the targeted provider suite passes with one unrelated
scientific Learning prompt assertion excluded; that assertion expects text no
longer present in the active Learning prompt. The shared identity app suite
currently fails before this staging path because its synthetic terminal
fixtures still emit `investigation_assessment` and
`no_change_evidence_handles`, fields removed from the current sparse response
schema. These existing test-fixture mismatches do not establish live behavior
for this repair and are not a reason to resume Alpen.

## 2026-09-24 follow-through: prevent the captured v126 loop

The saved v126 first stage rejected a non-null question on an existing State
entry even when it exactly repeated the issued question. Its later grounding
errors named a moving call ordinal and `add_1`/`add_2` without the draft path
or offending phrase. Two attributed company-fallback entries explicitly kept
the bridge identity unresolved but disappeared during repair.

Added/modified: the existing-belief parser derives the question from its
issued handle when the repeated question matches, while still rejecting a
different question. Canonical admission carries each independent addition's
grounding spans into rejection feedback; the native review adapter locates the
draft row, owner, cited Evidence and source excerpt and returns a bounded path
for amendment. Company fallback accepts only an attributed phrase explicitly
marked `(identity unresolved)` that actually occurs in cited Evidence and has
no cited competing Object binding. The owner remains the company information
holder, never the unresolved referent. Sparse output fixture fields were
updated in the adjacent shared-identity app tests.

Superseded/retired: the mechanical repair for an unchanged issued question,
opaque add-only grounding feedback, and the unconditional veto on this narrow
attributed unresolved fallback wording. Preserved: full canonical revalidation,
actual source/identity admission, the legacy amendment reader, historical
receipts and failed calls, paused v114 production, and all unrelated workspace
changes. No schema, migration, provider, model, transport or config flag was
added. A versioned isolated first-four-batch replay measures native identity
timing and material State/Goal outcomes; it does not authorize bulk resume.

The replay completed all 84 exact routes with four semantic successes, 42
State effects and four Goal versions. The fourth call used local edits rather
than full restaging and retained the reported unresolved bridge data split on
the company. It still made one malformed amendment: deleting an earlier Object
row shifted a later row path. Original-index multi-edit application now fixes
that captured input, and direct State revisions get a unique saved-row
diagnostic. A separate identity rejection counted `Morpho` inside `Morphos`;
whole-token filtering before ordinal selection now fixes that contract. These
three repairs followed the frozen runtime snapshot and have focused tests and
saved-amendment replay, not a live latency effect. Identity windows remained
56–171s while identity callbacks occupied only 11–20s each; one later State
interval included provider websocket retries. See the
[report](../reports/alpen-grounding-repair-identity-timing-20260924.md).

Final lifecycle for this increment: modified the existing parser, admission,
feedback, identity converter/prompt, and path editor; added tests and a
versioned report; superseded substring-counted identity ordinals and
order-sensitive amendment addresses. No schema, migration, model, transport,
configuration, dual-write or production run changed. Preserve old receipts,
saved recovery formats and the operator-paused v114 database. Defer a matched
post-fix live gate and fact-level source adjudication before bulk promotion;
legacy amendment removal still waits on saved-recovery compatibility proof.
