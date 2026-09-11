# Identity eligibility sequences v3

18 released source records in one shared company registry. The records contrast maintained and
incidental artifacts, scope as an attribute versus an independently maintained specification,
first-introduction people/prospect/project/system identities, renames, independent forks, ownership
changes, ambiguity/collectives and late discovery from an explicitly linked parent.

The source files and evaluator expectations are frozen by manifest hashes. Gold never enters the
model request. These are authored development controls, not an independently unseen company sample.
The last two controls were authored after the initial policy text; that is not independent held-out
qualification. A draft accidentally mentioned a potentially eligible review team outside the intended
inventory; source review removed that distraction before this fixture was frozen. The draft is
preserved under artifacts/identity-qualification/20260907-eligibility-v1/fixture-draft-v3/.

Expected mentions contain accepted source spans, allowed actions, entity equivalence classes, kinds
and source-based justifications. Negative ordinary-language decisions may be omitted. All positive
identity decisions and uncertain binding decisions are scored or explicitly unadjudicated. Unexpected
identities prevent a complete pass; an adjudication must be a separate artifact, never an edit to gold.
Every release snapshot is evaluated, including the historical uncertain notebook before its later
introduction. A correct final graph cannot hide an earlier error. Gold entity names are only used
by a clearly marked fake in provider-free harness tests.

Run via scripts/check_identity_sequences.py --live only under the approved gate. The run has at most
24 physical provider calls including reconsideration, a 240-second timeout and no automatic retries.
It records exact policy, scoped runtime bytes/digests, source-only inputs, outputs, per-release
observations and a SQL export. Failed runs retain their database; a passed run exports then drops it.
No assimilation or embeddings. Frozen v1/v2 remain historical evidence; no active selector uses them.
