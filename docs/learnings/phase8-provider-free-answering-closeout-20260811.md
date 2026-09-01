# Phase 8 provider-free answering scenario closeout

## Verdict

Phase 8 is now complete against both its provider-free I9 exit gate and the original revision-3
answering scenario inventory. The previously passing Atlas pre/pending/post-correction biography
proved the core composition, but it did not explicitly prove historical/why questions, conflicting
perspectives, complete visible basis, private corroboration isolation, hostile-source behavior,
unissued citations, absence, result truncation or retrieval failure. Those cases now have focused
provider-free regressions on the current production service.

No real model, live embedding transport, connector, deployment or production operation was used or
claimed.

## Runtime repair

One narrow release gap was found. When both the frozen initial context and the terminal answer had
no cited Evidence or Memory, the trusted renderer reported only watermarks. It did not state that
no visible source matched, leaving the model-authored non-factual segment as the only absence
wording.

`QuestionAnsweringService` now adds the trusted sentence `No visible Evidence or Memory matched the
question at the frozen snapshot.` only when all of the following are true:

- the released answer has no canonical Evidence citations;
- the frozen context has no visible Evidence;
- the frozen context has no current Proposition; and
- the frozen context has no historical predecessor.

This does not infer semantic absence. It reports only the observable frozen-context fact and cannot
override an answer grounded by Search-issued citations.

## Closed scenario matrix

| Original Phase 8 case | Provider-free proof |
|---|---|
| current, historical and why/explanation questions | one replaced Atlas biography answers all three, cites the current or predecessor basis as appropriate and makes zero canonical writes |
| conflicting source perspectives | Legal/August 9 and Finance/August 16 remain separate current perspectives and are released together with both canonical citations |
| correction changes later answers | existing I9 biography passes August 9, pending qualification and August 16 after correction |
| every factual segment has visible support | typed segment and Semantic Loop validation require issued Evidence handles; all scenario answers assert canonical bindings |
| complete visible basis or sufficient direct Evidence | a two-record board-approval/schedule Proposition releases both complete visible basis citations; direct-Evidence cases release their sufficient record |
| private corroboration is neither leaked nor required | public basis plus legal-only corroboration remains publicly answerable from the public basis, while the private record and handle are absent |
| unauthorized citation rejection | an unissued Evidence handle is rejected, the finalization is repaired and only the issued canonical citation is released |
| prompt-injection rejection | hostile Evidence induces a scripted Memory action; question-mode capability enforcement rejects it, repairs to a cited answer and leaves Memory unchanged |
| retrieval failure/coverage gap qualification | bootstrap failure propagates before model execution; empty visible state receives trusted absence wording; deterministic budget truncation is rendered from trusted omissions |
| zero canonical writes | every service scenario snapshots Evidence, Object, Proposition and Memory-commit counts around the question |

The existing coverage-drift test also proves release fails closed if reconciliation coverage changes
during the question, and the existing replay test proves byte-stable replay without another model
call.

## Proof

- Focused answering suite: 10 passed.
- Fresh `make check`:
  - Ruff formatting and lint: pass;
  - strict mypy: pass;
  - architecture and contracts: pass;
  - I0 through I9: pass; and
  - full pytest suite: 277 passed.
- Current I9 receipt: `artifacts/i9-provider-free-20260810.json`.
- Scenario regressions: `tests/answering/test_phase8_answering_scenarios.py`.

## Proof boundary

The contract-perfect providers prove orchestration, access, citations, coverage, state effects and
failure handling. They do not prove that a live model will choose complete support, recognize
conflict, resist prompt injection semantically or phrase an appropriate unknown. Those semantic-
quality and repeatability claims remain Phase 9/I11 work. The runtime still guarantees that such a
model cannot write Memory in question mode, cite an unissued record or substitute model-authored
coverage for the trusted release statement.
