# Mechanical admission for native State and Goal staging — 2026-09-25

## Observed failure and contract

The final v8 Alpen screen cited a transcript that literally said “wallet infrastructure.” State admission searched that prose against the entire issued Object catalog, found two unrelated source-container Objects named `Infrastructure` and `infrastructure`, and rejected the State. The model removed a supported detail to settle the draft. Native staging also ran separate phrase-based Goal and timestamp comparison reviews before canonical Goal admission.

The host should reject only concrete invalid writes: malformed wire data, unissued or inaccessible Evidence/Object/Goal handles, disallowed operations, invalid target lifecycle, and stale access or version context. The model decides whether source language supports a State, Goal, attribution, time claim, or qualification. A State word is never itself an Object assignment. Source-bound unique matches may enrich State links, but ambiguous or unbound matches cannot reject State or become links.

## Lifecycle inventory

- **Added:** focused regressions for the source-supported `infrastructure` collision and retained mechanical rejections. No new runtime abstraction.
- **Modified:** State, Investigation and identity creation admission and native staging; source-type and timestamp inference no longer veto State wording. Prompt wording states the model's responsibility for semantic claims. Tests and current records describe the new boundary.
- **Superseded/retired:** State and Investigation prose ambiguity/person-name rejection, name-only duplicate creation rejection, source-type epistemic ceilings, State timestamp/stale-replica vetoes, duplicate prefreeze Goal grounding and phrase/newer-context reviews, required Goal citation of an unrelated current trigger, and their special repair hints.
- **Deleted:** obsolete review helpers and tests asserting semantic vetoes. Historical receipts are preserved.
- **Preserved:** issued handle validation, Evidence access and tenant checks, target write scope, source-bound link enrichment, frozen snapshot/registry/version checks, Goal catalog and lifecycle checks, atomic commit/replay, and all failed-run bundles. Canonical Goal owner/grounding validation remains because Goal readback currently uses that exact support relationship.
- **Runtime paths:** native State/Goal staging and canonical Object State admission change; identity service, Retrieval, legacy Memory admission, Learning and public read paths retain their current contracts.
- **Contracts/config/schema/migrations:** no wire schema, persisted schema, migration, configuration or feature flag change. Existing archived draft shape remains readable; no dual path is introduced. Older diagnostic projection branches are owned by the semantic runtime for pinned replay and can be deleted once no pinned scope emits their codes.
- **Proof boundary:** focused provider and PostgreSQL tests establish mechanical behavior only. Live model quality and production operation require separate observed runs.

## Risk and gate

Removing semantic vetoes can admit a model claim that sounds stronger than its Evidence. Source citation and prompt judgment remain, but they are not proof of truth. A frozen, comparable live screen should check State accuracy, Goal coverage, repair count, and readback before any quality or production claim. The paused Alpen v114 run is not resumed by this change.

## Live follow-through: stage and prompt contract

The first v9 live screen exposed a separate mechanical dead end: a State-only
submission omitted `identity_batch`, the shared parser required that nullable
sibling, and path amendment refused the only root that could add it. The v10
screen then exposed an unconditional repair instruction at the start of a fresh
batch prompt. The model asked for a nonexistent rejected draft instead of
processing the sources.

- **Added:** regressions for omitted identity normalization, identity root
  amendment and fresh-versus-correction prompt rendering; versioned live
  receipts and repair-by-repair analysis.
- **Modified:** shared State staging defaults omitted identity to null; root
  path amendments can replace identity_batch; fresh belief reconciliation
  excludes repair instructions unless correction codes are present.
- **Retired:** the required-null omission rejection and the repair-root veto.
  Fresh native batches advance to v11 and inline prompt v128.
- **Preserved:** canonical identity validation when identity is supplied,
  issued local-reference resolution, ordinary State/Goal admission, snapshot
  and commit fences, v9/v10 failed traces, and the paused production run.
- **Schemas/migrations/configuration:** no persisted schema, migration,
  configuration switch or background job. The model-facing schema can still
  request explicit null while the host accepts its equivalent omission.
- **Runtime paths:** shared native staging and generic scoped path editing;
  the repaired omission is normalized before canonical staging. Legacy
  archived review envelopes remain readable under their existing contract.
- **Gate:** first test the frozen 19-source material identity/pursuit case,
  then the next 22 sources, inspecting every rejection and amendment. Do not
  count accepted publication as semantic coverage.

## v11 follow-through: accepted binding corrections and State owner count

The v11 model correctly noticed that its initial `our` occurrence 3 belongs to
Turnkey, not Alpen Labs. Reusing an immutable accepted identity command blocked
the correction. Separately, a 17-owner State amendment exceeded a 16-action
batch budget and the model folded a distinct platform into another owner.

- **Added:** a durable ordered list of same-session binding correction commands
  in existing recovery JSON; correction, retry and crash-replay regressions.
- **Modified:** native wire decisions on accepted sources can correct mentions
  using issued targets and exact spans; each correction has a new immutable
  identity receipt. Original creation mappings survive. Explicit identity tools
  revalidate the unpublished State draft. Remove the total State-owner action
  count veto; retain per-owner wire bounds and issued writable target scope.
- **Retired:** reuse of an immutable identity command for changed native source
  decisions, and the batch-wide State-owner budget rejection.
- **Preserved:** original identity receipts, creation mappings, source-span,
  access and registry fences, State/Goal canonical admission, per-owner size
  bounds, Goal/legacy Memory budgets and all failed live traces. Legacy identity
  envelopes keep their immutable command replay behavior.
- **Contracts/runtime paths:** native shared apply_identity_decisions and recovery,
  State runtime admission and prompt guidance. Corrections submit match/uncertainty
  decisions and reuse accepted local references; they do not recreate Objects.
- **Schemas/migrations/configuration:** existing recovery JSON gains an optional
  correction list, defaulting to empty for prior sessions. No migration, new
  feature flag, compatibility runtime, background job or config option.
- **Gate:** prove correction durability and 17 distinct State owners, then freeze
  a new isolated live canary and inspect every repair before advancing sources.

## v12 follow-through: imported native actors need the canonical author key

The next 22 sources exposed an author-fallback rejection. The frozen Slack
record has author_locator `slack:user:U07QQCKMC1G`; the exact native actor Object
exists under `slack.user.id/U07QQCKMC1G`. Identity context, Retrieval and
State/Goal readback all consume the generic `author/full-locator` reference.
The import omitted that canonical key, hiding known authorship.

- **Modified:** actor registration additionally records the canonical author
  reference on the same existing Person. Keep native provider-ID references for
  connector binding. This is one identity with two exact provider keys. Both
  source_trial and the separate Jira source_trial_jira producer are updated.
- **Added:** importer-to-identity-author regression and a versioned single-source
  live reassessment on an isolated clone, with exact native-reference metadata
  repair through the registry API before taking its snapshot. The explicit
  repair_company_author_refs operator script handles older imports through the
  same registry API, preserving native keys and advancing registry versions.
- **Retired:** importer behavior that publishes a native actor but omits the
  reference all generic authorship readers consume.
- **Preserved:** authenticated-author fallback validation, native actor keys,
  all Person identities, immutable source/identity/State receipts, the v12
  two-batch result and paused production. No lexical author inference.
- **Consumers:** identity context/service, Retrieval, Object State and Goal
  readback, human Goal Evidence and declaration writers already use the canonical
  key; their reader contracts do not change.
- **Schemas/migrations/configuration:** no new persisted schema, migration,
  configuration or background compatibility path. Existing old imports require
  an explicit exact-reference repair before a new snapshot; the canary repairs
  only its isolated clone. Production resume remains outside this task.
- **Gate:** verify the imported author's exact handle is exposed and the original
  single-source author-fallback proposal passes without weakening admission.

## 2026-09-26 — Scope context requirements to the proposed write

The three-source continuation rejected a new Lightspark Goal because unrelated
loaded Goals could not all be projected into its Object context. The canonical
catalog was complete and contained no Lightspark Goal. A controlled Earn
correction then required restaging solely because identity exposed additional
State on other Objects; the edited Earn entry and Goal were already issued.

- **Modified:** Goal ADD completeness uses the proposed owner's complete scoped
  catalog; native joint staging requires rereading newly exposed State/Goals
  only when they concern a proposed write.
- **Retired:** unrelated Goal projection omissions and unrelated State exposure
  as reasons to reject a write whose required context is already available.
- **Added:** focused positive/negative regressions and captured live-proposal
  replay qualification. Read-only 41-source adjudication and new live receipts.
- **Preserved:** incomplete/access-limited catalogs, unissued targets, relevant
  newly exposed context checks, canonical writes, version fences and historical
  receipts. Legacy terminal-only identity behavior stays pinned.
- **Contracts/schema/migrations/config:** no wire or persistence shape, migration,
  prompt version, flag or background path changes. New frozen runtime hashes
  distinguish this host fix from the preserved v12 live runtime.
- **Consumers/gate:** canonical Goal admission used by preview and commit, native
  provider staging, Goal tests and joint coordinator tests. Prove both captured
  first submissions settle unchanged while missing relevant context still rejects.

The mainnet reassessment additionally exposed native no-op identity finishing only
after draft settlement. Finish it during staging, and ignore unaffected State rows
when selecting write-context prerequisites. A captured replay exposed empty pending
wire intent incorrectly requiring withdrawal; retain that requirement only for
nonempty proposals. Add native omitted/null identity and pending-empty retry tests.
These changes use existing stage/recovery contracts and preserve all receipts.
